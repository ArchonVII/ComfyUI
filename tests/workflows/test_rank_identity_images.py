import csv
import importlib.util
import json
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "rank_identity_images.py"


def load_script(monkeypatch):
    spec = importlib.util.spec_from_file_location("rank_identity_images", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_shortlist_preserves_originals_and_marks_missing_scores(tmp_path, monkeypatch):
    script = load_script(monkeypatch)
    weaker = tmp_path / "a.png"
    strongest = tmp_path / "b.png"
    missing = tmp_path / "c.png"
    for path in (weaker, strongest, missing):
        path.write_bytes(path.name.encode())

    results = [
        script.Candidate(weaker, 0.524, seed=101),
        script.Candidate(strongest, 0.839, seed=102),
        script.Candidate(missing, issue="generated face not detected", seed=103),
    ]
    folder = tmp_path / "ranked"
    script.write_ranking(results, folder, top=1)

    assert sorted(path.name for path in folder.iterdir()) == ["01__face-0.839__seed-102.png", "ranking.csv"]
    assert (folder / "01__face-0.839__seed-102.png").read_bytes() == strongest.read_bytes() == b"b.png"
    assert weaker.exists() and missing.exists()
    with (folder / "ranking.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["rank"] for row in rows] == ["1", "2", ""]
    assert [row["face_similarity"] for row in rows] == ["0.839000", "0.524000", ""]
    assert rows[-1]["issue"] == "generated face not detected"


def test_seed_sweep_uses_its_own_saved_scores_and_originals(tmp_path, monkeypatch):
    script = load_script(monkeypatch)
    runtime = tmp_path / "runtime"
    user = runtime / "user" / "default"
    exports = user / "api_workflows" / "agent"
    exports.mkdir(parents=True)
    reference = tmp_path / "source, face.png"
    reference.touch()
    workflow = {
        "1": {"class_type": "RandomReferenceImageSource", "inputs": {}},
        "16": {"class_type": "Power Lora Loader (rgthree)", "inputs": {"model": ["15", 0], "lora_9": {}}},
        "46": {"class_type": "RandomNoise", "inputs": {"noise_seed": 0}},
        "50": {"class_type": "EmptyFlux2LatentImage", "inputs": {"batch_size": 7}},
        "53": {"class_type": "SaveImage", "inputs": {}},
        "58": {"class_type": "DualIdentityScore", "inputs": {"write_manifest": False}},
        "65": {"class_type": "ReferencePromptCompose", "inputs": {"text": "default"}},
    }
    export = exports / script.WORKFLOW
    export.write_text(json.dumps(workflow), encoding="utf-8")
    unrelated = user / "identity_score_runs" / "old-batch"
    unrelated.mkdir(parents=True)
    (unrelated / "20261208-130000-seed-103.json").write_text(
        json.dumps({"identity_report": {"rankable": True, "active_score": {"cosine_similarity": 1.0}}}),
        encoding="utf-8",
    )

    queued = []
    history = {}
    loras = (("Flux/first.safetensors", 0.7), ("Flux/second.safetensors", -0.25))

    def request(route, body=None):
        if route == "/object_info/LoraLoader":
            return {"LoraLoader": {"input": {"required": {"lora_name": [[name for name, _ in loras]]}}}}
        if route.startswith("/history/"):
            prompt_id = route.rsplit("/", 1)[1]
            return {prompt_id: history[prompt_id]}

        assert route == "/prompt"
        graph = body["prompt"]
        seed = graph["46"]["inputs"]["noise_seed"]
        queued.append(seed)
        assert graph["50"]["inputs"]["batch_size"] == 1
        assert graph["65"]["inputs"]["text"] == "Change the shirt."
        assert graph["16"]["inputs"] == {
            "model": ["15", 0],
            "lora_1": {"on": True, "lora": "Flux/first.safetensors", "strength": 0.7},
            "lora_2": {"on": True, "lora": "Flux/second.safetensors", "strength": -0.25},
        }
        assert next(csv.reader([graph["1"]["inputs"]["selected_images"]])) == [str(reference)]
        prefix = Path(graph["53"]["inputs"]["filename_prefix"])
        subfolder = prefix.parent.as_posix()
        original = runtime / "output" / subfolder / f"{prefix.name}_00001_.png"
        original.parent.mkdir(parents=True, exist_ok=True)
        original.write_bytes(str(seed).encode())
        score_settings = graph["58"]["inputs"]
        assert score_settings["write_manifest"] is True
        manifest_folder = runtime / "user" / score_settings["manifest_dir"]
        manifest_folder.mkdir(parents=True, exist_ok=True)
        if seed != 103:
            score = 0.801 if seed == 101 else 0.909
            (manifest_folder / f"20261208-140000-{score_settings['run_label']}.json").write_text(
                json.dumps({"identity_report": {"rankable": True, "active_score": {"cosine_similarity": score}}}),
                encoding="utf-8",
            )
        prompt_id = f"prompt-{seed}"
        history[prompt_id] = {"outputs": {"53": {"images": [
            {"filename": original.name, "subfolder": subfolder, "type": "output"},
        ]}}, "status": {"status_str": "success"}}
        return {"prompt_id": prompt_id}

    monkeypatch.setattr(script, "request_json", request)
    result = script.run_batch(tmp_path, reference, count=3, seed=101, top=1, instruction="Change the shirt.",
                              progress=lambda _: None, loras=loras)
    assert (result.scored, result.attempted, result.total) == (2, 3, 3)
    assert queued == [101, 102, 103]
    assert json.loads(export.read_text(encoding="utf-8")) == workflow
    (folder,) = (runtime / "output" / "identity-ranking").glob("*/shortlist")
    assert result.folder == folder
    assert (folder / "01__face-0.909__seed-102.png").read_bytes() == b"102"
    with (folder / "ranking.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["seed"] for row in rows] == ["102", "101", "103"]
    assert rows[-1]["issue"] == "expected one saved face score for this seed"
    assert all(Path(row["original_file"]).is_file() for row in rows)
