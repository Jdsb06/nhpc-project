"""Portable pipeline, real training, timing, matrix, and failure-path tests."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.extend([str(ROOT / "scripts"), str(ROOT / "analysis")])
from local import launch
from run import matrix
from summarize import timing_metrics


class PipelineTests(unittest.TestCase):
    executable = Path(sys.argv.pop(1))

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="pipeline-validation-")
        cls.root = Path(cls.temp.name)
        cls.config = json.loads((ROOT / "configs/matrix.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_matrix_pairs(self):
        for phase in self.config:
            if not isinstance(self.config[phase], dict):
                continue
            rows = list(matrix(self.config, phase))
            self.assertEqual(len(rows), len({(x["block"], x["case"], x["library"], x["layout"]) for x in rows}))
            self.assertEqual(rows, list(matrix(self.config, phase)))
            self.assertEqual(rows[-1]["block"], self.config[phase]["repetitions"])

    def test_schedules_training_and_outputs(self):
        cases = [row for row in matrix(self.config, "pilot") if row["library"] == "lci"]
        cases += [dict(row, steps=5, warmup=1, validate=1) for row in matrix(self.config, "mlp")
                  if row["library"] == "lci" and row["layout"] == "shared" and row["block"] == 1]
        cases += [row for row in matrix(self.config, "background-pilot") if row["library"] == "lci"]
        for trial in cases:
            with self.subTest(case=trial["case"], layout=trial["layout"]):
                output = self.root / ("{}-{}".format(trial["case"], trial["layout"]))
                launch(self.executable, output, trial)
                for rank in range(2):
                    elapsed, metrics, loss, training = timing_metrics(output, trial, rank)
                    self.assertTrue(all(a <= b for a, b in zip(training, elapsed)))
                    self.assertEqual(len(elapsed), trial["steps"])
                    rank_log = (output / ("rank{}.log".format(rank))).read_text()
                    self.assertIn("checked=1", rank_log)
                    if rank == 1 and trial["kind"] == "mlp":
                        self.assertTrue(all(value > 0 for value in loss))

    def test_invalid_input(self):
        output = subprocess.run([str(self.executable), "invalid"], capture_output=True, text=True)
        self.assertNotEqual(output.returncode, 0)
        self.assertIn("usage:", output.stderr)
        trial = next(matrix(self.config, "pilot"))
        with self.assertRaises(RuntimeError):
            launch(self.executable, self.root / "bad-tensor", dict(trial, tensor=[77, 77]))

    def test_timeout(self):
        trial = next(matrix(self.config, "pilot"))
        with self.assertRaises(subprocess.TimeoutExpired):
            launch(self.executable, self.root / "timeout", trial, timeout=0)


if __name__ == "__main__":
    unittest.main()
