from pathlib import Path

import pytest


def test_api_routes_the_transfer_score_and_sam3_to_the_selected_base(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from build_flux9b_local_identity_i2i_workflow import build_artifacts
    from update_agent_sam3_swaps import LOCK_TITLE, update_api

    original = build_artifacts()["api"]
    graph = update_api(original)
    lock = next(key for key, node in graph.items() if node.get("_meta", {}).get("title") == LOCK_TITLE)
    transfer = graph["55"]["inputs"]
    base = transfer["target_image"]
    assert graph[base[0]]["inputs"]["on_true"] == ["1", 0]
    assert graph[base[0]]["inputs"]["on_false"] == ["52", 0]
    mode = graph[graph[base[0]]["inputs"]["switch"][0]]["inputs"]
    assert mode["switch"] == ["8", 0]
    assert graph[mode["on_true"][0]]["inputs"]["switch"] == ["6", 0]
    assert graph[mode["on_true"][0]]["inputs"]["on_true"] == [lock, 0]
    composite = next(node for node in graph.values() if node["class_type"] == "ImageCompositeMasked")
    assert composite["inputs"]["destination"] == base
    assert graph[composite["inputs"]["mask"][0]]["inputs"]["image"] == base
    assert graph["58"]["inputs"]["base_image"] == base
    assert graph["58"]["inputs"]["generated_image"] == graph["59"]["inputs"]["image"]
    assert graph["61"]["inputs"] == original["61"]["inputs"]
    assert update_api(graph) == graph


def test_editor_preserves_photo_widgets_and_serializes_the_original_target(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from build_flux9b_local_identity_i2i_workflow import api_from_editor, build_editor
    from update_agent_sam3_swaps import LOCK_TITLE, update_editor

    original = build_editor()
    updated = update_editor(original)
    assert update_editor(updated) == updated
    for origin in original["nodes"]:
        if origin["type"] == "RandomReferenceImageSource":
            node = next(item for item in updated["nodes"] if item["id"] == origin["id"])
            assert node["widgets_values"] == origin["widgets_values"]
    assert next(node for node in updated["nodes"] if node.get("title") == LOCK_TITLE)["widgets_values"] == [True]
    graph = api_from_editor(updated)
    original_target = graph["55"]["inputs"]["target_image"]
    assert graph[original_target[0]]["inputs"]["on_true"] == ["1", 0]
    assert next(node for node in graph.values() if node["class_type"] == "SAM3_Detect")["inputs"]["image"] == original_target


def test_failed_install_restores_the_files_already_replaced(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from build_flux9b_local_identity_i2i_workflow import build_artifacts, serialize
    import update_agent_sam3_swaps as migration

    user, stage, backup = (tmp_path / name for name in ("user", "stage", "backup"))
    artifacts = build_artifacts()
    paths = {Path("workflows/agent") / name: artifacts["editor"] for name in migration.EDITOR_NAMES}
    paths[Path("api_workflows/agent") / migration.API_NAME] = artifacts["api"]
    for relative, payload in paths.items():
        file = user / "default" / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(serialize(payload), encoding="utf-8")

    migration.stage_workflows(user, stage)
    original_replace = migration.os.replace

    def fail_second_file(source, destination):
        if Path(destination).name == "54 - change clothes.json":
            raise OSError("simulated write failure")
        return original_replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(migration.os, "replace", fail_second_file)
        with pytest.raises(OSError, match="simulated write failure"):
            migration.install_workflows(user, stage, backup)

    for relative in paths:
        assert (user / "default" / relative).read_bytes() == (backup / relative).read_bytes()
    assert not list(user.rglob("*.sam3.tmp"))
