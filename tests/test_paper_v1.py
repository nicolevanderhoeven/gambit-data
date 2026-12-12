"""Offline checks for results/paper-v1 (standard library only). Run: python3 -m unittest discover -s tests"""

import ast
import csv
import gzip
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PV1 = ROOT / "results" / "paper-v1"
KAGGLE = ROOT / "results" / "kaggle-replication" / "code" / "analysis.py"
LICHESS = ROOT / "results" / "lichess-human-baseline" / "code" / "analysis.py"


def functions(path):
    src = path.read_text()
    return {n.name: ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef)}


class EstimatorIsVerbatim(unittest.TestCase):
    """The frozen numbers must use the published estimator, not a re-implementation of it."""

    def test_functions_match_kaggle_replication(self):
        ours, theirs = functions(PV1 / "code" / "estimators.py"), functions(KAGGLE)
        for name in ["material", "auc", "pooled", "game_groups", "boot", "qbin", "mbin", "fit_pred", "oof"]:
            with self.subTest(name=name):
                self.assertEqual(ours[name], theirs[name])

    def test_groups_of_matches_lichess_baseline(self):
        self.assertEqual(functions(PV1 / "code" / "estimators.py")["groups_of"], functions(LICHESS)["groups_of"])

    def test_constants_match(self):
        tree = ast.parse(KAGGLE.read_text())
        consts = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
                  if isinstance(t, ast.Name) and t.id in ("MED", "DIFF", "VAL")}
        ours = {t.id: ast.literal_eval(n.value) for n in ast.parse((PV1 / "code" / "estimators.py").read_text()).body
                if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name) and t.id in ("MED", "DIFF", "VAL")}
        self.assertEqual(ours, consts)


class PublicInputs(unittest.TestCase):
    """The committed judge inputs carry numbers only, and only the public judges."""

    def read(self, name):
        with gzip.open(PV1 / "raw" / name, "rt", newline="") as f:
            return list(csv.DictReader(f))

    def test_judge_scores_are_public_judges_numbers_only(self):
        rows = self.read("judge_scores.csv.gz")
        self.assertEqual(set(rows[0]), {"trace_id", "judge", "question", "read", "level", "p_pass"})
        self.assertEqual({r["judge"] for r in rows}, {"sonnet", "haiku", "luna"})
        for r in rows[:2000]:
            self.assertTrue(0.0 <= float(r["p_pass"]) <= 1.0)

    def test_judge_moves(self):
        rows = self.read("judge_moves.csv.gz")
        self.assertEqual(len(rows), 2002)
        self.assertEqual(sum(r["class"] == "blunder" for r in rows), 672)
        self.assertEqual(sum(r["class"] in ("best", "good") for r in rows), 630)
        self.assertEqual(sum(r["fu_order"] != "" for r in rows), 200)


class Table(unittest.TestCase):
    def test_table_ids_unique_and_rendered(self):
        with open(PV1 / "paper_numbers.csv", newline="") as f:
            rows = list(csv.DictReader(f))
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        md = (PV1 / "paper_numbers.md").read_text()
        for i in ids:
            self.assertIn(f"`{i}`", md)

    def test_headline_numbers(self):
        with open(PV1 / "paper_numbers.csv", newline="") as f:
            v = {r["id"]: r["value"] for r in csv.DictReader(f)}
        self.assertEqual(round(float(v["kg.log_latency.m11xdiff"]), 3), 0.666)
        self.assertEqual(round(float(v["li.time"]), 3), 0.610)
        self.assertEqual(round(float(v["og.real-3-claude-opus-5-5-medium.lat"]), 3), 0.666)
        self.assertEqual(round(float(v["og.real-3-claude-opus-5-5-medium.lat_m11"]), 2), 0.70)


if __name__ == "__main__":
    unittest.main()
