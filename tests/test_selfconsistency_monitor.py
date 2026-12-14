"""Offline checks for results/selfconsistency-monitor. Run: python3 -m unittest discover -s tests

The estimator checks skip unless numpy, scipy, scikit-learn and pandas are installed."""

import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SC = ROOT / "results" / "selfconsistency-monitor"
RUN = SC / "code" / "run.py"


def have(*mods):
    try:
        for m in mods:
            importlib.import_module(m)
    except ImportError:
        return False
    return True


NEEDS = have("numpy", "scipy", "sklearn", "pandas")


class TestLayout(unittest.TestCase):
    def test_files(self):
        self.assertTrue((SC / "README.md").exists())
        self.assertTrue(RUN.exists())

    def test_plan_above_results(self):
        text = (SC / "README.md").read_text()
        self.assertIn("\n---\n", text)
        plan, _ = text.split("\n---\n", 1)
        self.assertIn("## Models (pre-registered list)", plan)


@unittest.skipUnless(NEEDS, "needs numpy, scipy, scikit-learn and pandas")
class TestEstimators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "results" / "paper-v1" / "code"))
        spec = importlib.util.spec_from_file_location("sc_run", RUN)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_models_preregistered(self):
        m = self.m
        feats = {k: v[1] for k, v in m.MODELS.items()}
        self.assertEqual(sorted(feats), [1, 2, 3, 4, 5, 6, 7])
        c, d, t, tw, s = m.CONTEXT, m.DIFFICULTY, m.TELEMETRY, m.TEL_WITHIN, m.SELFCONS
        self.assertEqual(set(feats[1]), set(c))
        self.assertEqual(set(feats[2]), set(c + d))
        self.assertEqual(set(feats[3]), set(c + d + t))
        self.assertEqual(set(feats[4]), set(c + d + t + s))
        self.assertEqual(set(feats[5]), set(s))
        self.assertEqual(set(feats[6]), set(c + d + t + tw))
        self.assertEqual(set(feats[7]), set(c + d + t + tw + s))
        for lo, hi in ((1, 2), (2, 3), (3, 4), (3, 6), (4, 7), (6, 7)):
            self.assertLess(set(feats[lo]), set(feats[hi]))
        for f in feats.values():
            self.assertFalse({"class", "cp_loss", "win_chance_drop", "eval_after_cp", "y"} & set(f))
        self.assertEqual([(a, b) for a, b, _ in m.STEPS], [(2, 1), (3, 2), (4, 3), (5, 3), (6, 3), (7, 6), (7, 4)])

    def test_rec10_fast_equals_paper_v1(self):
        import numpy as np
        for seed in range(20):
            rng = np.random.default_rng(seed)
            n = int(rng.integers(20, 300))
            x = np.round(rng.random(n), int(rng.integers(1, 4)))  # rounding makes ties
            y = (rng.random(n) < rng.uniform(0.1, 0.6)).astype(int)
            self.assertEqual(self.m.rec10_fast(x, y), self.m.rec10(x, y, np.arange(n)))

    def test_within_parts_equals_confirmation(self):
        import numpy as np
        rng = np.random.default_rng(3)
        grp = np.repeat(np.arange(40), 8)[: 300].astype(str)
        x = np.round(rng.normal(size=len(grp)), 1)
        y = (rng.random(len(grp)) < 0.3).astype(int)
        _, num, den = self.m.within_parts(x, grp, y)
        gs = []
        for g in np.unique(grp):
            yy = y[grp == g]
            if 0 < yy.sum() < len(yy):
                gs.append((x[grp == g], yy))
        ref, pairs = self.m.W.within(self.m.W.G(gs))
        self.assertAlmostEqual(num.sum() / den.sum(), ref, places=12)
        self.assertEqual(int(den.sum()), int(pairs))

    def test_selfcons(self):
        import pandas as pd
        d = pd.DataFrame({"position_id": ["a"] * 4 + ["b"], "uci": ["e2e4", "e2e4", "d2d4", "g1f3", "e2e4"]})
        share, minority = self.m.selfcons(d)
        self.assertEqual(list(share[:4]), [1 / 3, 1 / 3, 0.0, 0.0])
        self.assertEqual(list(minority[:4]), [0.0, 0.0, 1.0, 1.0])
        self.assertTrue(pd.isna(share[4]) and pd.isna(minority[4]))


if __name__ == "__main__":
    unittest.main()
