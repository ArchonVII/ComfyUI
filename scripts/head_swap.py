"""Fit a SAM3-masked head to the landmarks and outline of a body photo."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import cv2
import numpy as np
from PIL import Image

from rank_identity_images import (
    BatchResult, Candidate, image_selection, load_identity_scorer, request_bytes, request_json, wait_for_result, write_ranking,
)


SAM3_CHECKPOINT = "sam3.1_multiplex_fp16.safetensors"


def head_bounds(face: tuple[int, int, int, int], shape: tuple[int, ...]) -> dict[str, int]:
    x, y, width, height = face
    # A face detector covers the features. Allow room for hair and ears around them.
    left = max(0, x - width // 2)
    right = min(shape[1], x + width + width // 2)
    top = max(0, y - height)
    bottom = min(shape[0], y + height + height // 4)
    return dict(x=left, y=top, width=right - left, height=bottom - top)


def sam3_swap_inputs(photos: tuple[Path, Path], landmarks: list[np.ndarray], run: str,
                     progress: Callable[[str], None], whole_head: bool) -> tuple[list[np.ndarray], np.ndarray | None]:
    graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": SAM3_CHECKPOINT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {
            "clip": ["1", 1], "text": "human head, hair, ear:2" if whole_head else "human face",
        }},
    }
    previews = []
    for index, (path, points) in enumerate(zip(photos, landmarks)):
        source, detect, mask, preview = (str(3 + 4 * index + offset) for offset in range(4))
        graph[source] = {"class_type": "RandomReferenceImageSource", "inputs": {
            **image_selection(path), "lane": "generic", "selection_policy": "seeded", "seed": 1, "include_subfolders": False,
        }}
        graph[detect] = {"class_type": "SAM3_Detect", "inputs": {
            "model": ["1", 0], "image": [source, 0], "conditioning": ["2", 0],
            "positive_coords": json.dumps([dict(x=float(x), y=float(y)) for x, y in points]),
            "threshold": 0.5, "refine_iterations": 2, "individual_masks": False,
        }}
        graph[mask] = {"class_type": "MaskToImage", "inputs": {"mask": [detect, 0]}}
        graph[preview] = {"class_type": "PreviewImage", "inputs": {"images": [mask, 0]}}
        previews.append(preview)

    if not whole_head:
        # The face transfer's target is the original body image, so the pose and scale never come from a diffusion edit.
        eye_spacing = float(np.linalg.norm(landmarks[0][0] - landmarks[0][1]))
        graph["11"] = {"class_type": "ArchFaceIdentityPreflight", "inputs": {
            "main_image": ["3", 0], "identity_image": ["7", 0], "enabled": True, "face_selection": "largest",
            "source_face_index": 0, "face_threshold": 0.7, "mask_mode": "Landmark feather", "sam_model": "sam_vit_b_01ec64.pth",
        }}
        graph["12"] = {"class_type": "ArchLocalFaceIdentityTransfer", "inputs": {
            "target_image": ["3", 0], "identity": ["11", 0], "enabled": True, "target_face_selection": "largest",
            "target_face_index": 0, "mask_mode": ["11", 4], "sam_model": "sam_vit_b_01ec64.pth",
            "sam_device": "Auto (unload models)", "face_threshold": 0.7,
            "feather": max(2, min(64, round(eye_spacing * 0.08))), "iterations": 1,
        }}
        graph["13"] = {"class_type": "PreviewImage", "inputs": {"images": ["12", 0]}}

    progress("Masking both photos with SAM3 on ComfyUI 8192.")
    submitted = request_json("/prompt", {"prompt": graph, "client_id": run})
    history = wait_for_result(submitted["prompt_id"], 900, progress)
    if history.get("status", {}).get("status_str") != "success":
        messages = history.get("status", {}).get("messages", [])
        error = next((data.get("exception_message") for kind, data in messages if kind == "execution_error"), None)
        raise RuntimeError(error or "SAM3 did not produce head masks.")

    def preview_pixels(preview: str, mode: str) -> np.ndarray:
        images = history.get("outputs", {}).get(preview, {}).get("images", [])
        if len(images) != 1 or images[0].get("type") != "temp":
            raise RuntimeError("ComfyUI did not return the required mask or preview.")
        preview_image = images[0]
        query = urlencode(dict(type="temp", filename=preview_image["filename"], subfolder=preview_image.get("subfolder", "")))
        with Image.open(BytesIO(request_bytes(f"/view?{query}"))) as image:
            return np.asarray(image.convert(mode))

    masks = [preview_pixels(preview, "L") > 127 for preview in previews]
    transferred = None if whole_head else cv2.cvtColor(preview_pixels("13", "RGB"), cv2.COLOR_RGB2BGR)
    return masks, transferred


def selected_head(mask: np.ndarray, bounds: dict[str, int], landmarks: np.ndarray, label: str) -> np.ndarray:
    x, y, width, height = (bounds[key] for key in ("x", "y", "width", "height"))
    cropped = np.ascontiguousarray(mask[y:y + height, x:x + width], dtype=np.uint8)
    _, components = cv2.connectedComponents(cropped)
    nose_x, nose_y = np.rint(landmarks[2] - [x, y]).astype(int)
    if not (0 <= nose_x < width and 0 <= nose_y < height) or (component := components[nose_y, nose_x]) == 0:
        raise ValueError(f"SAM3 could not mask the detected face in the {label} photo. Try a clearer view of the head.")
    head = np.zeros(mask.shape, dtype=np.uint8)
    region = (components == component).astype(np.uint8)
    # Fill holes between separate SAM3 concepts so the original face cannot show through the new one.
    contours, _ = cv2.findContours(region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(region, contours, -1, 1, cv2.FILLED)
    head[y:y + height, x:x + width] = region
    return head


def composite_head(body: np.ndarray, identity: np.ndarray, body_head: np.ndarray, identity_head: np.ndarray,
                   body_points: np.ndarray, identity_points: np.ndarray) -> np.ndarray:
    alignment, _ = cv2.estimateAffinePartial2D(identity_points, body_points, method=cv2.LMEDS)
    if alignment is None or not np.isfinite(alignment).all():
        raise ValueError("The faces could not be aligned. Try photos with a similar head angle.")
    x, y, width, height = cv2.boundingRect(body_head)
    alignment[:, 2] -= [x, y]
    region = body_head[y:y + height, x:x + width]
    # Warp the masked pixels and their weight separately so donor background cannot bleed into the seam.
    source_weight = identity_head.astype(np.float32)
    warped_weight = cv2.warpAffine(source_weight, alignment, (width, height))
    warped = cv2.warpAffine(identity.astype(np.float32) * source_weight[:, :, None], alignment, (width, height))
    valid = ((region > 0) & (warped_weight > 0.5)).astype(np.uint8)
    distance = cv2.distanceTransform(np.pad(valid, 1), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
    # Keep the seam width proportional to the face, with donor pixels across the core.
    feather = max(1.0, float(np.linalg.norm(body_points[0] - body_points[1])) * 0.08)
    face = np.rint(body_points - [x, y]).astype(int)
    if any(not (0 <= px < width and 0 <= py < height) or distance[py, px] < feather for px, py in face):
        raise ValueError("The aligned head mask did not cover the target face. Try photos with a similar head angle.")

    replacement = warped / np.maximum(warped_weight[:, :, None], 1e-6)
    alpha = np.minimum(1.0, distance / feather)[:, :, None]
    result = body.copy()
    result[y:y + height, x:x + width] = np.rint(
        replacement * alpha + body[y:y + height, x:x + width] * (1.0 - alpha)
    ).clip(0, 255).astype(np.uint8)
    return result


def swap_head(install: Path, body_path: Path, identity_path: Path, progress: Callable[[str], None], *,
              whole_head: bool = False) -> BatchResult:
    scorer, models = load_identity_scorer(install)
    body, identity = (scorer.load_image_bgr(path) for path in (body_path, identity_path))
    detected = []
    for label, image in (("body", body), ("identity", identity)):
        face = scorer.detect_best_face(image, models, 0.7, "largest")
        if face is None:
            raise ValueError(f"No face detected in the {label} photo. Try a larger or clearer face.")
        detected.append(face)
    bounds = [head_bounds(face.box, image.shape) for face, image in zip(detected, (body, identity))]
    landmarks = [np.float32(face.face[4:14]).reshape(5, 2) for face in detected]
    run = uuid4().hex[:12]
    masks, transferred = sam3_swap_inputs((body_path, identity_path), landmarks, run, progress, whole_head)
    heads = []
    for label, mask, box, points, image in zip(("body", "identity"), masks, bounds, landmarks, (body, identity)):
        if mask.shape != image.shape[:2]:
            raise RuntimeError(f"SAM3 returned a mask of the wrong size for the {label} photo.")
        heads.append(selected_head(mask, box, points, label))
    progress("Aligning the replacement to the body photo and scoring the face.")
    if transferred is None:
        output = composite_head(body, identity, *heads, *landmarks)
    else:
        if transferred.shape != body.shape:
            raise RuntimeError("The face transfer returned an image of the wrong size.")
        output = np.where(heads[0][:, :, None], transferred, body)
    generated_face = scorer.detect_best_face(output, models, 0.7, "largest")
    score = scorer.score_embeddings(detected[1], generated_face)["cosine_similarity"] if generated_face is not None else None
    score = score if score is not None and math.isfinite(score) else None

    folder = install / "runtime" / "output" / "identity-ranking" / run
    candidates = folder / "candidates"
    candidates.mkdir(parents=True)
    path = candidates / ("head-swap.png" if whole_head else "face-swap.png")
    Image.fromarray(cv2.cvtColor(output, cv2.COLOR_BGR2RGB)).save(path)
    mask_folder = folder / "masks"
    mask_folder.mkdir()
    for label, mask in zip(("body", "identity"), heads):
        Image.fromarray(mask * 255).save(mask_folder / f"{label}-{'head' if whole_head else 'face'}-mask.png")
    shortlist = folder / "shortlist"
    scored = write_ranking([Candidate(path, score, issue="Face score unavailable." if score is None else "")], shortlist, 1)
    return BatchResult(shortlist, scored, 1, 1)
