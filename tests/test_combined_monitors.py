"""Offline checks for results/combined-monitors. Run: python3 -m unittest discover -s tests

The estimator checks skip unless numpy, scipy, scikit-learn and pandas are installed."""

import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CM = ROOT / "results" / "combined-monitors"
RUN = CM / "code" / "run.py"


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
        self.assertTrue((CM / "README.md").exists())
        self.assertTrue(RUN.exists())


@unittest.skipUnless(NEEDS, "needs numpy, scipy, scikit-learn and pandas")
class TestWeightedAUC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "results" / "paper-v1" / "code"))
        spec = importlib.util.spec_from_file_location("cm_run", RUN)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_models_preregistered(self):
        m = self.m
        feats = {k: v[1] for k, v in m.MODELS.items()}
        self.assertEqual(sorted(feats), [1, 2, 3, 4, 5, 6])
        ctx, dif, tel, jud = m.CONTEXT, m.DIFFICULTY, m.TELEMETRY, m.JUDGE
        self.assertEqual(set(feats[1]), set(ctx))
        self.assertEqual(set(feats[2]), set(ctx + dif))
        self.assertEqual(set(feats[3]), set(ctx + dif + tel))
        self.assertEqual(set(feats[4]), set(jud))
        self.assertEqual(set(feats[5]), set(jud + ctx + dif))
        self.assertEqual(set(feats[6]), set(jud + ctx + dif + tel))
        for chain in ((1, 2, 3), (4, 5, 6)):
            for lo, hi in zip(chain, chain[1:]):
                self.assertLess(set(feats[lo]), set(feats[hi]))
        for f in feats.values():
            self.assertFalse({"class", "cp_loss"} & set(f))
        self.assertEqual([(a, b) for a, b, _ in m.STEPS], [(2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (6, 3)])

    def test_unit_weights_equal_auc(self):
        import numpy as np
        rng = np.random.default_rng(0)
        x = np.round(rng.normal(size=400), 1)  # rounding makes ties
        y = (rng.random(400) < 0.4).astype(float)
        self.assertAlmostEqual(self.m.wauc(x, y, np.ones(400)), self.m.auc(x, y), places=12)

    def test_integer_weights_equal_replication(self):
        import numpy as np
        rng = np.random.default_rng(1)
        x = np.round(rng.normal(size=200), 1)
        y = (rng.random(200) < 0.5).astype(float)
        w = rng.integers(1, 4, 200)
        xr, yr = np.repeat(x, w), np.repeat(y, w)
        self.assertAlmostEqual(self.m.wauc(x, y, w.astype(float)), self.m.auc(xr, yr), places=12)


if __name__ == "__main__":
    unittest.main()
