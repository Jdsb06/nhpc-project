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
from summarize import aggregate, compare, intersect, quantiles, timing_metrics, union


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

    def test_independent_launch_statistics(self):
        self.assertEqual(union([(6, 10), (1, 5), (4, 9), (12, 13)]), [(1, 10), (12, 13)])
        self.assertEqual(intersect([(1, 4), (5, 6)], [(2, 5), (5, 8)]), 3)
        self.assertEqual(quantiles(range(6)), {"median_us": 2.5})
        self.assertEqual(quantiles(range(101))["p99_us"], 99)
        rows = [dict(case="fixture", library="lci", kind="synth", layout=layout, block=block,
                     tensor_a=1024, tensor_g=1024, mb=8, compute="0/0/0/0",
                     schedule="1f1b", step_mean_us=duration)
                for block, shared, dedicated in ((1, 10, 5), (2, 30, 20))
                for layout, duration in (("shared", shared), ("dedicated", dedicated))]
        _, summaries = compare(rows)
        self.assertEqual(summaries[0]["step_mean_us_shared_over_dedicated_mean"], 1.75)
        self.assertEqual(summaries[0]["step_mean_us_shared_minus_dedicated_favorable_blocks"], 2)
        shared = next(row for row in aggregate(rows) if row["layout"] == "shared")
        self.assertEqual(shared["step_mean_us_mean"], 20)
        self.assertAlmostEqual(shared["step_mean_us_sd"], 2 ** 0.5 * 10)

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
