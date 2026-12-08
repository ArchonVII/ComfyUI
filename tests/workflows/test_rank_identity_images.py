import csv
import importlib.util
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
