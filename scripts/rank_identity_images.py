"""Rank local ComfyUI edits by face similarity and copy a named shortlist."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import secrets
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from uuid import uuid4


WORKFLOW = "55 - Flux 9B Image Editing API.json"


@dataclass
class Candidate:
    image: Path | None
    score: float | None = None
    seed: int | None = None
    issue: str = ""


@dataclass(frozen=True)
class BatchResult:
    folder: Path
    scored: int
    attempted: int
    total: int


def write_ranking(candidates: list[Candidate], folder: Path, top: int) -> int:
    folder.mkdir(parents=True)
    scored = sorted((item for item in candidates if item.score is not None), key=lambda item: -item.score)
    unscored = [item for item in candidates if item.score is None]
    columns = ["rank", "face_similarity", "seed", "shortlist_file", "original_file", "issue"]
    width = max(2, len(str(min(top, len(scored)))))
    with (folder / "ranking.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for rank, item in enumerate(scored, 1):
            shortlist_name = ""
            if rank <= top:
                assert item.image is not None
                seed_text = f"__seed-{item.seed}" if item.seed is not None else ""
                shortlist_name = f"{rank:0{width}d}__face-{item.score:.3f}{seed_text}{item.image.suffix.lower()}"
                shutil.copyfile(item.image, folder / shortlist_name)
            writer.writerow([rank, f"{item.score:.6f}", item.seed, shortlist_name, item.image, item.issue])
        for item in unscored:
            writer.writerow([None, None, item.seed, None, item.image, item.issue])
    return len(scored)


def load_identity_scorer(install: Path):
    scorer_dir = install / "custom_nodes" / "comfyui_identity_score"
    if not (scorer_dir / "identity_core.py").is_file():
        raise ValueError(f"Local Identity Score extension not found at {scorer_dir}")
    if str(scorer_dir) not in sys.path:
        sys.path.insert(0, str(scorer_dir))
    import identity_core as scorer

    return scorer, scorer.default_model_paths(scorer_dir)


def score_directory(reference: Path, images: Path, install: Path) -> list[Candidate]:
    scorer, models = load_identity_scorer(install)
    files = [path for path in scorer.iter_image_files(images, False) if path.resolve() != reference.resolve()]
    if not files:
        raise ValueError(f"No candidate images in {images}")

    # Match the detector settings in the Flux 9B Image Editing workflow.
    source = scorer.detect_best_face(scorer.load_image_bgr(reference), models, 0.7, "largest")
    if source is None:
        raise ValueError(f"No face detected in reference image {reference}")

    candidates = []
    for path in files:
        try:
            frame = scorer.load_image_bgr(path)
        except OSError:
            candidates.append(Candidate(path, issue="image could not be read"))
            continue
        face = scorer.detect_best_face(frame, models, 0.7, "largest")
        if face is None:
            candidates.append(Candidate(path, issue="generated face not detected"))
        else:
            score = scorer.score_embeddings(source, face)["cosine_similarity"]
            candidates.append(Candidate(path, score))
    return candidates


def image_selection(path: Path) -> dict:
    selection = io.StringIO()
    csv.writer(selection, quoting=csv.QUOTE_ALL).writerow([str(path)])
    return dict(source_mode="selection", favorite="None", folder=str(path.parent),
                selected_images=selection.getvalue().rstrip(), favorite_prompt="")


def request_bytes(route: str, body: dict | None = None) -> bytes:
    connection = HTTPConnection("127.0.0.1", 8192, timeout=15)
    try:
        if body is None:
            connection.request("GET", route)
        else:
            connection.request("POST", route, json.dumps(body), {"Content-Type": "application/json"})
        response = connection.getresponse()
        data = response.read()
        if response.status != 200:
            try:
                error = json.loads(data).get("error", {})
            except (ValueError, AttributeError):
                error = {}
            message = error.get("message", response.reason) if isinstance(error, dict) else error
            raise RuntimeError(f"ComfyUI {route} returned {response.status}: {message}")
        return data
    except HTTPException as error:
        raise RuntimeError(f"ComfyUI {route}: {error}") from error
    finally:
        connection.close()


def request_json(route: str, body: dict | None = None) -> dict:
    return json.loads(request_bytes(route, body))


def available_loras() -> list[str]:
    schema = request_json("/object_info/LoraLoader")
    return sorted(schema["LoraLoader"]["input"]["required"]["lora_name"][0], key=str.casefold)


def wait_for_result(prompt_id: str, timeout: int, progress: Callable[[str], None]) -> dict:
    deadline = time.monotonic() + timeout
    next_update = time.monotonic() + 60
    while True:
        history = request_json(f"/history/{prompt_id}")
        if prompt_id in history:
            return history[prompt_id]
        now = time.monotonic()
        if now >= deadline:
            raise TimeoutError(f"Still waiting for ComfyUI prompt {prompt_id}. The job was left in ComfyUI.")
        if now >= next_update:
            progress("Waiting for ComfyUI to finish the current image.")
            next_update = now + 60
        time.sleep(min(2, deadline - now))


def read_generated_candidate(history: dict, seed: int, output: Path, manifests: Path) -> Candidate:
    if history.get("status", {}).get("status_str") != "success":
        messages = history.get("status", {}).get("messages", [])
        error = next((data.get("exception_message") for kind, data in messages if kind == "execution_error"), None)
        return Candidate(None, seed=seed, issue=error or "ComfyUI did not complete the generation")

    images = history.get("outputs", {}).get("53", {}).get("images", [])
    if len(images) != 1 or images[0].get("type") != "output":
        return Candidate(None, seed=seed, issue="expected one saved image from Flux save node")
    image = (output / images[0]["filename"]).resolve()
    if image.parent != output or not image.is_file():
        return Candidate(None, seed=seed, issue="saved image file could not be located")

    files = list(manifests.glob(f"*-seed-{seed}.json"))
    if len(files) != 1:
        return Candidate(image, seed=seed, issue="expected one saved face score for this seed")
    try:
        report = json.loads(files[0].read_text(encoding="utf-8"))["identity_report"]
    except (OSError, ValueError, KeyError):
        return Candidate(image, seed=seed, issue="saved face score could not be read")
    score = report.get("active_score", {}).get("cosine_similarity")
    if report.get("rankable") and isinstance(score, (int, float)) and math.isfinite(score):
        return Candidate(image, score, seed=seed)
    return Candidate(image, seed=seed, issue="; ".join(report.get("issues", [])) or "face score unavailable")


def generate_candidates(install: Path, run: str, reference: Path, instruction: str,
                        count: int, first_seed: int, timeout: int,
                        progress: Callable[[str], None], loras: tuple[tuple[str, float], ...]) -> list[Candidate]:
    if not reference.is_file():
        raise ValueError(f"Reference image does not exist: {reference}")
    runtime = install / "runtime"
    workflow = runtime / "user" / "default" / "api_workflows" / "agent" / WORKFLOW
    graph = json.loads(workflow.read_text(encoding="utf-8-sig"))
    expected_nodes = {"1": "RandomReferenceImageSource", "46": "RandomNoise", "50": "EmptyFlux2LatentImage",
                      "53": "SaveImage", "58": "DualIdentityScore", "65": "ReferencePromptCompose"}
    if any(graph.get(key, {}).get("class_type") != node for key, node in expected_nodes.items()):
        raise ValueError(f"Unexpected node layout in {workflow}")
    if loras:
        loader = graph.get("16", {})
        if loader.get("class_type") != "Power Lora Loader (rgthree)":
            raise ValueError(f"Expected the Flux LoRA loader in {workflow}")
        installed = set(available_loras())
        for name, strength in loras:
            if name not in installed or not math.isfinite(strength):
                raise ValueError(f"LoRA is unavailable or has an invalid strength: {name}")
        loader["inputs"] = {key: value for key, value in loader["inputs"].items() if not key.lower().startswith("lora_")}
        for index, (name, strength) in enumerate(loras, 1):
            loader["inputs"][f"lora_{index}"] = {"on": True, "lora": name, "strength": strength}

    graph["1"]["inputs"].update(image_selection(reference))
    graph["65"]["inputs"]["text"] = instruction
    graph["50"]["inputs"]["batch_size"] = 1
    save_subfolder = f"identity-ranking/{run}/candidates"
    output = (runtime / "output" / save_subfolder).resolve()
    manifest_subfolder = f"default/identity_score_runs/{run}"
    manifests = runtime / "user" / manifest_subfolder
    graph["58"]["inputs"].update(write_manifest=True, manifest_dir=manifest_subfolder)

    candidates = []
    for index, seed in enumerate(range(first_seed, first_seed + count), 1):
        progress(f"Queueing {index} of {count}, seed {seed}")
        graph["46"]["inputs"]["noise_seed"] = seed
        graph["53"]["inputs"]["filename_prefix"] = f"{save_subfolder}/seed-{seed}"
        graph["58"]["inputs"]["run_label"] = f"seed-{seed}"
        try:
            submission = request_json("/prompt", {"prompt": graph, "client_id": run})
            history = wait_for_result(submission["prompt_id"], timeout, progress)
        except (OSError, RuntimeError, ValueError) as error:
            candidates.append(Candidate(None, seed=seed, issue=str(error)))
            progress(f"Stopped after seed {seed}. {error}")
            break
        candidates.append(read_generated_candidate(history, seed, output, manifests))
    return candidates


def run_batch(install: Path, reference: Path, *, progress: Callable[[str], None],
              images: Path | None = None, instruction: str = "", count: int = 1,
              top: int = 3, seed: int | None = None, timeout: int = 900,
              loras: tuple[tuple[str, float], ...] = ()) -> BatchResult:
    run = uuid4().hex[:12]
    if images is not None:
        progress("Scoring saved images against the reference.")
        candidates = score_directory(reference, images, install)
        folder = images / f"ranked-{run}"
        total = len(candidates)
    else:
        seed = seed if seed is not None else secrets.randbits(48)
        if not 0 <= seed <= (1 << 64) - count:
            raise ValueError("The seed range must fit in ComfyUI's unsigned 64-bit seed input.")
        candidates = generate_candidates(install, run, reference, instruction, count, seed, timeout, progress, loras)
        folder = install / "runtime" / "output" / "identity-ranking" / run / "shortlist"
        total = count
    scored = write_ranking(candidates, folder, top)
    return BatchResult(folder, scored, len(candidates), total)


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Path to the local 8192 ComfyUI installation (default: parent of scripts/).")
    commands = parser.add_subparsers(dest="command", required=True)
    rank = commands.add_parser("rank", help="Score images in an existing folder against a reference photo.")
    rank.add_argument("--images", type=Path, required=True)
    generate = commands.add_parser("generate", help="Run a Flux 9B seed sweep on ComfyUI 8192 and rank the edits.")
    generate.add_argument("--prompt", required=True, help="Edit instruction to use for every seed.")
    generate.add_argument("--count", type=positive_int, required=True, help="Number of images to generate.")
    generate.add_argument("--seed", type=int, default=None, help="First seed (default: choose a random starting seed).")
    generate.add_argument("--timeout", type=positive_int, default=900, help="Seconds to wait per prompt (default: 900).")
    for command in (rank, generate):
        command.add_argument("--reference", type=Path, required=True, help="Photo of the face to preserve.")
        command.add_argument("--top", type=positive_int, default=3, help="Number of shortlist copies (default: 3).")
    args = parser.parse_args(argv)

    install = args.install.resolve()
    reference = args.reference.resolve()

    def progress(message: str) -> None:
        sys.stdout.write(f"{message}\n")
        sys.stdout.flush()

    try:
        if args.command == "rank":
            result = run_batch(install, reference, progress=progress, images=args.images.resolve(), top=args.top)
        else:
            result = run_batch(install, reference, progress=progress, instruction=args.prompt, count=args.count,
                               top=args.top, seed=args.seed, timeout=args.timeout)
    except (OSError, ValueError, ImportError, RuntimeError) as error:
        sys.stderr.write(f"Error: {error}\n")
        return 1
    sys.stdout.write(f"Scored {result.scored} of {result.total} images. Results: {result.folder}\n")
    return 0 if result.scored and result.attempted == result.total else 1


if __name__ == "__main__":
    raise SystemExit(main())
