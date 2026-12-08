"""Rank local ComfyUI edits by face similarity and copy a named shortlist."""

import argparse
import csv
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


@dataclass
class Candidate:
    image: Path | None
    score: float | None = None
    seed: int | None = None
    issue: str = ""


def write_ranking(candidates: list[Candidate], folder: Path, top: int) -> int:
    folder.mkdir(parents=True)
    scored = sorted((item for item in candidates if item.score is not None), key=lambda item: -item.score)
    unscored = [item for item in candidates if item.score is None]
    columns = ["rank", "face_similarity", "seed", "shortlist_file", "original_file", "issue"]
    with (folder / "ranking.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for rank, item in enumerate(scored, 1):
            shortlist_name = ""
            if rank <= top:
                width = max(2, len(str(min(top, len(scored)))))
                seed_text = f"__seed-{item.seed}" if item.seed is not None else ""
                shortlist_name = f"{rank:0{width}d}__face-{item.score:.3f}{seed_text}{item.image.suffix.lower()}"
                shutil.copyfile(item.image, folder / shortlist_name)
            writer.writerow([rank, f"{item.score:.6f}", item.seed, shortlist_name, item.image, item.issue])
        for item in unscored:
            writer.writerow([None, None, item.seed, None, item.image, item.issue])
    return len(scored)


def score_directory(reference: Path, images: Path, install: Path) -> list[Candidate]:
    scorer_dir = install / "custom_nodes" / "comfyui_identity_score"
    if not (scorer_dir / "identity_core.py").is_file():
        raise ValueError(f"Local Identity Score extension not found at {scorer_dir}")
    sys.path.insert(0, str(scorer_dir))
    import identity_core as scorer

    files = [path for path in scorer.iter_image_files(images, False) if path.resolve() != reference.resolve()]
    if not files:
        raise ValueError(f"No candidate images in {images}")

    models = scorer.default_model_paths(scorer_dir)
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
    rank.add_argument("--reference", type=Path, required=True)
    rank.add_argument("--images", type=Path, required=True)
    rank.add_argument("--top", type=positive_int, default=3, help="Number of shortlist copies (default: 3).")
    args = parser.parse_args(argv)

    try:
        candidates = score_directory(args.reference.resolve(), args.images.resolve(), args.install.resolve())
        folder = args.images.resolve() / f"ranked-{uuid4().hex[:12]}"
        scored = write_ranking(candidates, folder, args.top)
    except (OSError, ValueError, ImportError) as error:
        sys.stderr.write(f"Error: {error}\n")
        return 1
    sys.stdout.write(f"Scored {scored} of {len(candidates)} images. Results: {folder}\n")
    return 0 if scored else 1


if __name__ == "__main__":
    raise SystemExit(main())
