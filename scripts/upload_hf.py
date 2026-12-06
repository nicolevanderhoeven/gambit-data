# /// script
# requires-python = ">=3.10"
# dependencies = ["huggingface_hub>=0.25"]
# ///
"""Upload the curated hf/ folder to a Hugging Face dataset repo.

Dry run by default: it checks the folder and prints what would be uploaded,
without a token and without contacting Hugging Face. Nothing is created or
uploaded unless --execute is given.

  uv run scripts/upload_hf.py --repo-id <owner>/<name>              # dry run
  HF_TOKEN=... uv run scripts/upload_hf.py --repo-id <owner>/<name> --execute

The token is read only from the HF_TOKEN environment variable; there is no
command-line option for it. With --execute the dataset repo is created private
unless --public is given, so it can be reviewed on the Hub before it is shown.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
from pathlib import Path

# The only files that may leave this machine. Anything else in the folder
# (a stray trace, a notes file) stops the upload.
ALLOWED = ("README.md", "LICENSE", "moves/*.parquet", "games/*.parquet", "positions/*.parquet")
REQUIRED = ("README.md", "LICENSE", "positions/difficulty.parquet")


def check_folder(folder: Path) -> list[Path]:
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    rel = [p.relative_to(folder).as_posix() for p in files]
    problems = [f"not allowed: {r}" for r in rel if not any(fnmatch.fnmatch(r, pat) for pat in ALLOWED)]
    problems += [f"missing: {r}" for r in REQUIRED if r not in rel]
    for sub in ("moves", "games"):
        if not any(r.startswith(f"{sub}/") for r in rel):
            problems.append(f"missing: {sub}/*.parquet")
    card = (folder / "README.md").read_text(encoding="utf-8") if (folder / "README.md").exists() else ""
    front = re.match(r"^---\n(.*?)\n---\n", card, re.S)
    if not front:
        problems.append("README.md has no YAML front matter")
    elif not re.search(r"^license:\s*cc-by-4\.0\s*$", front.group(1), re.M):
        problems.append("README.md front matter does not say license: cc-by-4.0")
    if "TODO" in card:
        problems.append("README.md still contains TODO")
    if problems:
        raise SystemExit("refusing to upload:\n  " + "\n  ".join(problems))
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo-id", required=True, help="Hugging Face dataset repo, <owner>/<name>")
    ap.add_argument("--folder", type=Path, default=Path("hf"))
    ap.add_argument("--execute", action="store_true", help="really create the repo and upload (default: dry run)")
    ap.add_argument("--public", action="store_true", help="create the dataset repo public (default: private)")
    ap.add_argument("--message", default="Upload Observability Gambit dataset (moves, games, positions)")
    args = ap.parse_args()

    files = check_folder(args.folder)
    total = sum(p.stat().st_size for p in files)
    mode = "EXECUTE" if args.execute else "DRY RUN"
    print(f"{mode}: {len(files)} files, {total / 1e6:.1f} MB -> https://huggingface.co/datasets/{args.repo_id}"
          f" ({'public' if args.public else 'private'} if created)")
    for p in files:
        print(f"  {p.relative_to(args.folder).as_posix():32} {p.stat().st_size:>12,} bytes")
    if not args.execute:
        print("Dry run only: nothing was created or uploaded. Add --execute (with HF_TOKEN set) to upload.")
        return 0

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN is not set; refusing to upload")
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    api.create_repo(args.repo_id, repo_type="dataset", private=not args.public, exist_ok=True)
    commit = api.upload_folder(
        repo_id=args.repo_id,
        repo_type="dataset",
        folder_path=args.folder,
        allow_patterns=list(ALLOWED),
        commit_message=args.message,
    )
    print(f"uploaded: {commit}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
