# /// script
# requires-python = ">=3.10"
# dependencies = ["pyarrow>=15"]
# ///
"""Build the Hugging Face release of the Observability Gambit dataset.

Reads only data/moves.jsonl and data/games.jsonl from each run's release
archive (never data/traces/ or out/), adds run, batch, effort, max_tokens and
contested, drops the empty human-play fields, and writes Parquet files into
hf/ (moves/, games/, positions/).

Usage:
  gh release download <tag> --repo nicolevanderhoeven/gambit-data -D archives/<tag>   # once per run in RUNS
  uv run scripts/build_hf_dataset.py --archives archives --difficulty difficulty_table_all.csv --out hf

--archives holds one folder per run tag with that run's <tag>.tar.gz inside.
--difficulty is the Stockfish 15.1 difficulty table for every unique contested
position (one row per FEN; produced with results/difficulty-real-1/code/difficulty.py).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tarfile
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

# Release tag -> (batch, effort requested, --max-tokens). Effort "" means the
# client sent none (real-1 OpenAI-compatible routes); gpt-5.4-mini real-1 ran
# effort "none". Settings come from runs/*.md and the release notes.
RUNS: dict[str, tuple[str, str, int]] = {
    "real-1-claude-haiku-4-5": ("real-1", "", 2048),
    "real-1-gpt-5.4-mini": ("real-1", "none", 2048),
    "real-1-claude-sonnet-5-5": ("real-1", "", 4096),
    "real-1-claude-haiku-5-5": ("real-1", "", 4096),
    "real-1-qwen3-14b-awq": ("real-1", "", 2048),
    "real-2-claude-haiku-5-5": ("real-2", "medium", 8192),
    "real-2-gpt-5.4-mini": ("real-2", "low", 8192),
    "real-3-claude-haiku-5-5-low": ("real-3", "low", 8192),
    "real-3-claude-haiku-5-5-high": ("real-3", "high", 8192),
    "real-3-claude-sonnet-5-5-medium": ("real-3", "medium", 8192),
    "real-3-claude-opus-5-5-medium": ("real-3", "medium", 8192),
    "real-3-gpt-6-luna-low": ("real-3", "low", 8192),
    "real-3-gpt-6-luna-medium": ("real-3", "medium", 8192),
    "real-3-gpt-6-luna-high": ("real-3", "high", 8192),
}

# Fields that only live games with a human set. They are empty in every batch
# row; the build fails if one is not, so no human data can slip through.
HUMAN_FIELDS = ("mode", "player", "timed_out")
CONTESTED_CP = 400

MOVE_FIELDS = [
    ("run", pa.string()), ("batch", pa.string()), ("effort", pa.string()), ("max_tokens", pa.int32()),
    ("game_id", pa.string()), ("ply", pa.int32()), ("move_number", pa.int32()), ("color", pa.string()),
    ("provider", pa.string()), ("model", pa.string()), ("trace_id", pa.string()),
    ("fen_before", pa.string()), ("san", pa.string()), ("uci", pa.string()),
    ("legal_move_count", pa.int32()), ("in_check", pa.bool_()), ("material_balance", pa.int32()),
    ("latency_ms", pa.float64()), ("chat_calls", pa.int32()), ("input_tokens", pa.int64()),
    ("output_tokens", pa.int64()), ("reasoning_tokens", pa.int64()), ("tool_calls", pa.int32()),
    ("illegal_attempts", pa.int32()), ("finish_length", pa.bool_()), ("fallback", pa.bool_()),
    ("llm_errors", pa.int32()), ("reasoning", pa.string()),
    ("eval_before_cp", pa.int32()), ("eval_after_cp", pa.int32()), ("cp_loss", pa.int32()),
    ("win_chance_drop", pa.float64()), ("class", pa.string()), ("best_move", pa.string()),
    ("contested", pa.bool_()),
]
GAME_FIELDS = [
    ("run", pa.string()), ("batch", pa.string()), ("effort", pa.string()), ("max_tokens", pa.int32()),
    ("game_id", pa.string()), ("provider", pa.string()), ("model", pa.string()), ("agent_color", pa.string()),
    ("opponent_elo", pa.int32()), ("result", pa.string()), ("method", pa.string()), ("plies", pa.int32()),
    ("pgn", pa.string()), ("started_at", pa.string()), ("blunders", pa.int32()), ("mistakes", pa.int32()),
]
INT_POSITION_FIELDS = {
    "legal_moves", "n_near_25", "n_near_50", "n_near_100", "gap_top2_cp", "d4_cp", "d8_cp", "d14_cp",
    "swing_8_14_cp", "swing_4_14_cp", "n_ok_wc10", "n_safe_wc30",
}
BOOL_POSITION_FIELDS = {
    "n_near_25_saturated", "n_near_50_saturated", "n_near_100_saturated", "best_changed_8_14", "best_changed_4_14",
}


def read_jsonl(archive: Path, member: str) -> list[dict]:
    with tarfile.open(archive, "r:gz") as tar:
        for info in tar.getmembers():
            if info.name.lstrip("./") == member:
                f = tar.extractfile(info)
                assert f is not None
                return [json.loads(line) for line in f if line.strip()]
    raise SystemExit(f"{archive}: no {member}")


def check_no_human_data(run: str, kind: str, rows: list[dict]) -> None:
    for row in rows:
        for field in HUMAN_FIELDS:
            if row.get(field):
                raise SystemExit(f"{run} {kind}: field {field!r} is set in game {row.get('game_id')}; refusing to build")


def table(rows: list[dict], fields: list[tuple[str, pa.DataType]]) -> pa.Table:
    schema = pa.schema(fields)
    return pa.Table.from_pylist([{name: row.get(name) for name, _ in fields} for row in rows], schema=schema)


def position_value(name: str, value: str):
    if name == "fen":
        return value
    if value == "":
        return None
    if name in BOOL_POSITION_FIELDS:
        return value not in ("0", "False", "false")
    if name in INT_POSITION_FIELDS:
        return int(float(value))
    return float(value)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archives", type=Path, required=True)
    ap.add_argument("--difficulty", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("hf"))
    args = ap.parse_args()

    moves_by_batch: dict[str, list[dict]] = {}
    games_by_batch: dict[str, list[dict]] = {}
    for run, (batch, effort, max_tokens) in RUNS.items():
        archive = args.archives / run / f"{run}.tar.gz"
        extra = {"run": run, "batch": batch, "effort": effort, "max_tokens": max_tokens}
        moves = read_jsonl(archive, "data/moves.jsonl")
        games = read_jsonl(archive, "data/games.jsonl")
        check_no_human_data(run, "moves", moves)
        check_no_human_data(run, "games", games)
        for m in moves:
            m.update(extra, contested=abs(m["eval_before_cp"]) <= CONTESTED_CP)
        for g in games:
            g.update(extra)
        moves_by_batch.setdefault(batch, []).extend(moves)
        games_by_batch.setdefault(batch, []).extend(games)
        print(f"{run}: {len(games)} games, {len(moves)} moves")

    with args.difficulty.open(newline="") as f:
        reader = csv.DictReader(f)
        positions = [{k: position_value(k, v) for k, v in row.items()} for row in reader]
        position_fields = reader.fieldnames or []

    for sub in ("moves", "games", "positions"):
        (args.out / sub).mkdir(parents=True, exist_ok=True)
    for batch, rows in moves_by_batch.items():
        pq.write_table(table(rows, MOVE_FIELDS), args.out / "moves" / f"{batch}.parquet", compression="zstd")
    for batch, rows in games_by_batch.items():
        pq.write_table(table(rows, GAME_FIELDS), args.out / "games" / f"{batch}.parquet", compression="zstd")
    pq.write_table(pa.Table.from_pylist(positions), args.out / "positions" / "difficulty.parquet", compression="zstd")

    all_moves = [m for rows in moves_by_batch.values() for m in rows]
    contested = [m for m in all_moves if m["contested"]]
    fens = {m["fen_before"] for m in contested}
    known = {p["fen"] for p in positions}
    keys = Counter((m["run"], m["game_id"]) for m in all_moves)
    games = sum(len(rows) for rows in games_by_batch.values())
    print(f"total: {games} games, {len(all_moves)} moves, {len(contested)} contested, "
          f"{sum(m['class'] == 'blunder' for m in contested)} contested blunders, {len(positions)} positions")
    print(f"contested FENs without a difficulty row: {len(fens - known)}; position columns: {len(position_fields)}")
    print(f"(run, game_id) pairs: {len(keys)}")
    return 0 if not (fens - known) else 1


if __name__ == "__main__":
    sys.exit(main())
