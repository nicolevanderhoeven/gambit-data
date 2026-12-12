"""Offline checks for results/paper-v1 (standard library only). Run: python3 -m unittest discover -s tests"""

import ast
import csv
import gzip
import importlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PV1 = ROOT / "results" / "paper-v1"
KAGGLE = ROOT / "results" / "kaggle-replication" / "code" / "analysis.py"
LICHESS = ROOT / "results" / "lichess-human-baseline" / "code" / "analysis.py"


def have(*mods):
    try:
        for m in mods:
            importlib.import_module(m)
    except ImportError:
        return False
    return True


NEEDS = have("numpy", "scipy", "sklearn", "pandas")
NAMES = ["material", "auc", "pooled", "game_groups", "boot", "qbin", "mbin", "fit_pred", "oof", "groups_of"]
CONSTS = ("MED", "DIFF", "VAL")


def load_original(path):
    """Compile only the function definitions and MED/DIFF/VAL of an analysis script, without running its top level."""
    import numpy as np
    from scipy.stats import rankdata
    from sklearn.linear_model import LogisticRegression

    src = path.read_text()
    keep = [n for n in ast.parse(src).body
            if isinstance(n, ast.FunctionDef)
            or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in CONSTS for t in n.targets))]
    ns = {"np": np, "rankdata": rankdata, "LogisticRegression": LogisticRegression, "BOOT": 200}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(path), "exec"), ns)
    return ns


def load_estimators():
    spec = importlib.util.spec_from_file_location("paper_v1_estimators", PV1 / "code" / "estimators.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(NEEDS, "numpy, scipy, scikit-learn and pandas are needed")
class EstimatorMatchesOriginals(unittest.TestCase):
    """The frozen numbers must use the published estimator: same outputs as the Kaggle and Lichess scripts."""

    @classmethod
    def setUpClass(cls):
        import numpy as np
        import pandas as pd

        cls.np, cls.pd = np, pd
        cls.ours = load_estimators()
        cls.kaggle = load_original(KAGGLE)
        cls.lichess = load_original(LICHESS)
        rng = np.random.default_rng(7)
        n = 400
        cls.game = rng.integers(0, 40, n)
        cls.move = rng.integers(1, 60, n)
        cls.stratum = rng.integers(0, 4, n)
        cls.y = (rng.random(n) < 0.35).astype(int)
        cls.x = rng.normal(size=n) + 0.5 * cls.y
        cls.df = pd.DataFrame({"y": cls.y, "game_id": cls.game, "a": cls.x, "b": rng.normal(size=n)})

    def each(self, names):
        for name in names:
            for label, ref in (("kaggle", self.kaggle), ("lichess", self.lichess)):
                with self.subTest(name=name, original=label):
                    yield name, ref

    def test_constants_match(self):
        for c in CONSTS:
            self.assertEqual(getattr(self.ours, c), self.kaggle[c])
            self.assertEqual(getattr(self.ours, c), self.lichess[c])

    def test_scalar_estimators(self):
        np = self.np
        idx = np.arange(len(self.y))
        fens = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "4k3/8/8/3q4/8/8/4P3/4K2R b - - 0 30"]
        for name, ref in self.each(["auc", "pooled", "material", "qbin", "mbin"]):
            if name == "auc":
                self.assertEqual(self.ours.auc(self.x, self.y), ref["auc"](self.x, self.y))
            elif name == "pooled":
                self.assertEqual(self.ours.pooled(self.x, self.y, self.stratum, idx, minn=3),
                                 ref["pooled"](self.x, self.y, self.stratum, idx, minn=3))
            elif name == "material":
                for f in fens:
                    self.assertEqual(self.ours.material(f), ref["material"](f))
            elif name == "qbin":
                for q in (3, 5):
                    np.testing.assert_array_equal(self.ours.qbin(self.x, q), ref["qbin"](self.x, q))
            else:
                np.testing.assert_array_equal(self.ours.mbin(self.move), ref["mbin"](self.move))

    def test_groups(self):
        np = self.np
        for label, ref, name in (("kaggle", self.kaggle, "game_groups"), ("lichess", self.lichess, "groups_of")):
            expected = ref[name](self.game)
            for fn in (self.ours.game_groups, self.ours.groups_of):
                with self.subTest(original=label, name=name, ours=fn.__name__):
                    got = fn(self.game)
                    self.assertEqual(len(got), len(expected))
                    for g, e in zip(got, expected):
                        np.testing.assert_array_equal(np.sort(g), np.sort(e))

    def test_boot(self):
        np = self.np
        groups = self.ours.game_groups(self.game)
        idx_fn = lambda i: self.ours.auc(self.x[i], self.y[i])
        a = self.ours.boot(groups, idx_fn, np.random.default_rng(1), B=50)
        b = self.kaggle["boot"](self.kaggle["game_groups"](self.game), idx_fn, np.random.default_rng(1), B=50)
        self.assertEqual(tuple(a), tuple(b))
        if "boot" in self.lichess:
            c = self.lichess["boot"](self.lichess["groups_of"](self.game), idx_fn, np.random.default_rng(1), B=50)
            self.assertEqual(tuple(a), tuple(c))

    def test_out_of_fold_predictions(self):
        np = self.np
        for name, ref in self.each(["oof"]):
            np.testing.assert_allclose(self.ours.oof(self.df, ["a", "b"], reps=2), ref["oof"](self.df, ["a", "b"], reps=2))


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
