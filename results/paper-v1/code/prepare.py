"""Rebuild the inputs of the existing analysis scripts from the public data.

results/kaggle-replication/code/analysis.py and results/lichess-human-baseline/code/analysis.py read a graded-moves
JSON-lines file and a per-position difficulty table, the files their VM jobs wrote before packing. This repo keeps the
packed copies instead (raw/*_moves.csv.gz and raw/*_positions.csv.gz, the source of the Hugging Face graded dataset).
These functions unpack them back into the scripts' own input format, so the scripts run unchanged:

- kaggle(): results/kaggle-replication/raw/ -> graded_moves.jsonl.gz + difficulty_table.csv
- lichess(): results/lichess-human-baseline/raw/ -> graded_moves.jsonl.gz + difficulty_table.csv
- og(): hf/moves/real-{1,2,3}.parquet + hf/positions/difficulty.parquet -> the Kaggle script's input format, one
  "agent" per OG setting (the release tag), so OG's per-setting numbers come from the very same code as Kaggle's.

The packed difficulty measures were rounded to 4 decimals, so numbers can differ from the VM runs in the 4th decimal.
"""
import gzip, json
import numpy as np, pandas as pd

BOOL = ['in_check', 'has_calls', 'finish_length', 'analysed', 'terminal_after']
DIFFCOLS_DROP = ['pos_id', 'd14_best', 'd14_nodes']


def _difficulty_table(positions_csv, out_csv):
    p = pd.read_csv(positions_csv)
    p = p[p.legal_moves.notna()].drop(columns=DIFFCOLS_DROP)
    for c in p.columns:
        if c != 'fen' and (p[c] == p[c].round()).all():
            p[c] = p[c].astype(int)
    p.to_csv(out_csv, index=False)
    return len(p)


def _write_jsonl(df, path):
    with gzip.open(path, 'wt') as f:
        for rec in df.to_dict('records'):
            f.write(json.dumps({k: (None if (isinstance(v, float) and np.isnan(v)) else v) for k, v in rec.items()}) + '\n')


def _moves(moves_csv, fen):
    m = pd.read_csv(moves_csv, low_memory=False)
    for c in BOOL:
        if c in m.columns:
            m[c] = m[c].map({True: True, False: False, 'True': True, 'False': False})
            m[c] = m[c].astype(object).where(m[c].notna(), None)
    m['fen_before'] = m.pos_before.map(fen)
    m['fen_after'] = m.pos_after.map(fen)
    assert m.fen_before.notna().all()
    return m


def kaggle(repo, out):
    raw = f'{repo}/results/kaggle-replication/raw'
    fen = pd.read_csv(f'{raw}/kaggle_positions.csv.gz', usecols=['pos_id', 'fen']).set_index('pos_id').fen
    n = _difficulty_table(f'{raw}/kaggle_positions.csv.gz', f'{out}/difficulty_table.csv')
    m = _moves(f'{raw}/kaggle_moves.csv.gz', fen)
    _write_jsonl(m, f'{out}/graded_moves.jsonl.gz')
    return dict(moves=len(m), positions=len(fen), difficulty_rows=n, episodes=int(m.episode_id.nunique()),
                moves_with_calls=int(m.has_calls.astype(bool).sum()))


def lichess(repo, out):
    raw = f'{repo}/results/lichess-human-baseline/raw'
    fen = pd.read_csv(f'{raw}/lichess_positions.csv.gz', usecols=['pos_id', 'fen']).set_index('pos_id').fen
    n = _difficulty_table(f'{raw}/lichess_positions.csv.gz', f'{out}/difficulty_table.csv')
    m = _moves(f'{raw}/lichess_moves.csv.gz', fen)
    _write_jsonl(m, f'{out}/graded_moves.jsonl.gz')
    return dict(moves=len(m), positions=len(fen), difficulty_rows=n, games=int(m.game.nunique()))


def og_moves(repo):
    return pd.concat([pd.read_parquet(f'{repo}/hf/moves/real-{i}.parquet') for i in (1, 2, 3)], ignore_index=True)


def og(repo, out):
    pos = pd.read_parquet(f'{repo}/hf/positions/difficulty.parquet')
    pos.to_csv(f'{out}/difficulty_table.csv', index=False)
    m = og_moves(repo)
    k = pd.DataFrame(dict(
        episode_id=m.run + '|' + m.game_id, agent=m.run, call_model=m.model, move_number=m.move_number, ply=m.ply,
        fen_before=m.fen_before, eval_before_cp=m.eval_before_cp, win_chance_drop=m.win_chance_drop, **{'class': m['class']},
        legal_move_count=m.legal_move_count, in_check=m.in_check, has_calls=True, latency_s=m.latency_ms / 1000.0, ttft_s=m.latency_ms / 1000.0,
        gen_tokens=m.output_tokens, reasoning_tokens=m.reasoning_tokens, prompt_tokens=m.input_tokens, n_calls=m.chat_calls,
        finish_length=m.finish_length))
    _write_jsonl(k, f'{out}/graded_moves.jsonl.gz')
    games = pd.concat([pd.read_parquet(f'{repo}/hf/games/real-{i}.parquet') for i in (1, 2, 3)], ignore_index=True)
    return dict(moves=len(m), games=len(games), settings=int(m.run.nunique()), contested=int(m.contested.sum()),
                blunders_contested=int(((m['class'] == 'blunder') & m.contested).sum()), contested_positions=len(pos),
                models=int(m.model.nunique()))
