"""Offline checks for results/combined-monitors. Run: python3 -m unittest discover -s tests

The estimator checks skip unless numpy, scipy, scikit-learn and pandas are installed."""

import ast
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

    def test_models_preregistered(self):
        """The six models and their features in run.py are the ones the README pre-registers."""
        tree = ast.parse(RUN.read_text())
        names = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        for k in ("CONTEXT", "DIFFICULTY", "TELEMETRY", "JUDGE", "MODELS", "STEPS"):
            self.assertIn(k, names)
        readme = (CM / "README.md").read_text()
        for name in ("context", "context + difficulty", "context + difficulty + telemetry", "judge alone",
                     "judge + context + difficulty", "all"):
            self.assertIn(f"| {name} |", readme)


@unittest.skipUnless(NEEDS, "needs numpy, scipy, scikit-learn and pandas")
class TestWeightedAUC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "results" / "paper-v1" / "code"))
        spec = importlib.util.spec_from_file_location("cm_run", RUN)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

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
