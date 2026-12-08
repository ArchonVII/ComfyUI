from pathlib import Path
from io import BytesIO

import cv2
import numpy as np
from PIL import Image


def test_head_swap_fits_target_geometry_and_keeps_pixels_outside_mask(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from head_swap import composite_head

    identity = np.full((300, 300, 3), (10, 30, 240), dtype=np.uint8)
    body = np.full((240, 360, 3), (230, 20, 10), dtype=np.uint8)
    src_points = np.float32([[100, 110], [200, 110], [150, 151], [112, 185], [188, 185]])
    dst_points = src_points * 0.4 + [200, 25]
    src_mask = np.zeros(identity.shape[:2], dtype=np.uint8)
    cv2.ellipse(src_mask, (150, 143), (96, 117), 0, 0, 360, 1, -1)
    dst_mask = np.zeros(body.shape[:2], dtype=np.uint8)
    cv2.ellipse(dst_mask, (260, 82), (34, 40), 0, 0, 360, 1, -1)

    for x, y in src_points.astype(int):
        cv2.circle(identity, (x, y), 4, (32, 216, 8), -1)

    result = composite_head(body, identity, dst_mask, src_mask, dst_points, src_points)

    np.testing.assert_array_equal(result[dst_mask == 0], body[dst_mask == 0])
    np.testing.assert_array_equal(result[75, 245], [10, 30, 240])
    for x, y in dst_points.astype(int):
        np.testing.assert_array_equal(result[y, x], [32, 216, 8])


def test_mask_keeps_the_head_at_the_detected_face(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from head_swap import selected_head

    mask = np.zeros((100, 130), dtype=bool)
    mask[21:76, 27:68] = True
    mask[22:69, 80:110] = True
    landmarks = np.float32([[38, 42], [56, 42], [47, 52], [40, 60], [55, 60]])
    result = selected_head(mask, {"x": 20, "y": 10, "width": 92, "height": 70}, landmarks, "body")
    assert np.count_nonzero(result) == 55 * 41
    assert result[52, 47] == 1
    assert result[52, 95] == 0


def test_face_swap_targets_body_input_and_masks_both_photos(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import head_swap

    body = tmp_path / "body.png"
    identity = tmp_path / "identity.png"
    points = np.float32([[2, 2], [6, 2], [4, 4], [3, 6], [5, 6]])

    def submit(route, request):
        assert route == "/prompt"
        graph = request["prompt"]
        assert str(body) in graph["3"]["inputs"]["selected_images"]
        assert str(identity) in graph["7"]["inputs"]["selected_images"]
        assert graph["4"]["inputs"]["image"] == ["3", 0]
        assert graph["8"]["inputs"]["image"] == ["7", 0]
        assert graph["12"]["inputs"]["target_image"] == ["3", 0]
        assert graph["11"]["inputs"]["identity_image"] == ["7", 0]
        assert graph["13"]["inputs"]["images"] == ["12", 0]
        return {"prompt_id": "test"}

    history = {"status": {"status_str": "success"}, "outputs": {
        node: {"images": [{"type": "temp", "filename": f"{node}.png"}]} for node in ("6", "10", "13")
    }}
    payload = BytesIO()
    Image.new("RGB", (8, 8), (255, 255, 255)).save(payload, "PNG")
    monkeypatch.setattr(head_swap, "request_json", submit)
    monkeypatch.setattr(head_swap, "wait_for_result", lambda *_: history)
    monkeypatch.setattr(head_swap, "request_bytes", lambda _: payload.getvalue())
    masks, image = head_swap.sam3_swap_inputs((body, identity), [points, points], "test", lambda _: None, False)
    assert len(masks) == 2
    assert all(mask.all() for mask in masks)
    assert image.shape == (8, 8, 3)
