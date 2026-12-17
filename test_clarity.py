import math
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from clarity import luma, metrics, reconstruct
from unity_eval import benchmark_rows, quality_summary, timing_summary


class ReconstructionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.image = np.random.default_rng(42).random((32, 48, 3), dtype=np.float32)

    def test_identity_metrics(self) -> None:
        result = metrics(self.image, self.image)
        self.assertTrue(math.isinf(result["psnr_db"]))
        self.assertAlmostEqual(result["ssim_y"], 1.0, places=10)
        self.assertEqual(result["edge_mae"], 0)

    def test_known_constant_error_and_ssim(self) -> None:
        a = np.full((32, 32, 3), 0.2, dtype=np.float32)
        b = np.full_like(a, 0.3)
        result = metrics(a, b)
        self.assertAlmostEqual(result["psnr_db"], 20.0, places=5)
        expected = (2 * 0.2 * 0.3 + 0.01**2) / (0.2**2 + 0.3**2 + 0.01**2)
        self.assertAlmostEqual(result["ssim_y"], expected, places=6)
        self.assertTrue(math.isnan(result["edge_mae"]))

    def test_zero_amount_is_exact_bicubic_ablation(self) -> None:
        baseline = reconstruct(self.image, (96, 64), "bicubic")
        for kind in ("usm", "adaptive", "adaptive_no_clip"):
            np.testing.assert_array_equal(baseline, reconstruct(self.image, (96, 64), kind, 0))

    def test_adaptive_obeys_local_luma_bounds_on_gray_input(self) -> None:
        gray = np.repeat(self.image[:, :, :1], 3, axis=2)
        base = reconstruct(gray, (96, 64), "bicubic")
        output = reconstruct(gray, (96, 64), "adaptive", 4)
        y = luma(base)
        kernel = np.ones((3, 3), np.uint8)
        lo = cv2.erode(y, kernel, borderType=cv2.BORDER_REFLECT_101)
        hi = cv2.dilate(y, kernel, borderType=cv2.BORDER_REFLECT_101)
        self.assertTrue(np.all(luma(output) >= lo - 1e-6))
        self.assertTrue(np.all(luma(output) <= hi + 1e-6))

    def test_all_methods_shape_range_and_finite(self) -> None:
        for kind in ("bilinear", "bicubic", "lanczos4", "usm", "adaptive", "adaptive_no_clip"):
            out = reconstruct(self.image, (96, 64), kind)
            self.assertEqual(out.shape, (64, 96, 3))
            self.assertEqual(out.dtype, np.float32)
            self.assertTrue(np.isfinite(out).all())
            self.assertGreaterEqual(out.min(), 0)
            self.assertLessEqual(out.max(), 1)

    def test_invalid_inputs_are_explicit(self) -> None:
        with self.assertRaises(ValueError):
            reconstruct(self.image, (96, 64), "unknown")
        with self.assertRaises(ValueError):
            reconstruct(self.image, (96, 64), "usm", -1)
        with self.assertRaises(ValueError):
            metrics(self.image, self.image[:, :-1])
        invalid = self.image.copy()
        invalid[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            metrics(self.image, invalid)


class UnityComparisonTests(unittest.TestCase):
    @patch("unity_eval.VIEWS", [("Yard", "0")])
    @patch("unity_eval.SCENE_LABELS", {"Yard": "Port industrial", "all": "Total"})
    def test_fps_uses_elapsed_time_and_pairs_only_unity_scores(self):
        rows = [dict(scene="Yard", view="0", run=str(run), mode=mode, frame=str(i),
                     interval_ms="10" if mode == "native" else ("4" if i % 2 else "12"),
                     cpu_ms="4", main_ms="2", render_ms="1", gpu_ms="")
                for mode in ("native", "linear25", "linear50", "linear67")
                for run in range(3) for i in range(120)]
        quality = quality_summary([
            dict(scene="Yard", engine=engine, method="linear", scale=scale, psnr_db=db, ssim_y=.9, edge_mae=.1)
            for engine, db in [("URP", 30), ("Python", 20)] for scale in ("25", "50", "67")
        ])
        results = benchmark_rows(timing_summary(rows, ("linear",)), quality, ("linear",))
        native, quarter, small, large = results[:4]
        self.assertEqual(native["fps_avg"], 100)
        self.assertEqual(native["psnr_db"], "")
        self.assertEqual(small["fps_avg"], 125)
        self.assertEqual(small["fps_delta_pct"], 25)
        self.assertAlmostEqual(small["fps_low_1pct"], 1000 / 12)
        self.assertEqual(small["psnr_db"], 30)
        self.assertEqual((quarter["render_width"], quarter["render_height"]), (480, 270))
        self.assertEqual((quarter["output_width"], quarter["output_height"]), (1920, 1080))
        self.assertEqual((small["render_width"], large["render_width"], native["render_width"]),
                         (960, 1280, 1920))

    def test_quality_separates_engines_and_scales(self):
        rows = [dict(scene=scene, scale=scale, engine=engine, method="linear",
                     psnr_db=value, ssim_y=.9, edge_mae=.1)
                for scene, scale, engine, value in [
                    ("Yard", "50", "URP", 20), ("Square", "50", "URP", 30),
                    ("Yard", "67", "URP", 40), ("Yard", "50", "Python", 35)]]
        result = {(r["engine"], r["scale"]): r["psnr_db"]
                  for r in quality_summary(rows) if r["scene"] == "all"}
        self.assertEqual(result, {("URP", "50"): 25, ("URP", "67"): 40, ("Python", "50"): 35})

    @patch("unity_eval.VIEWS", [("Yard", "0")])
    def test_missing_gpu_samples_are_not_zero_and_incomplete_runs_fail(self):
        rows = [dict(scene="Yard", view="0", run=str(run), mode="native", frame=str(i),
                     interval_ms="4", cpu_ms="4", main_ms="2", render_ms="1",
                     gpu_ms="3" if i == 0 else "") for run in range(3) for i in range(120)]
        result = timing_summary(rows, ())[0]
        self.assertEqual(result["gpu_ms_count"], 3)
        self.assertEqual(result["gpu_ms_median"], 3)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            timing_summary(rows[:-1], ())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            timing_summary(rows + rows[:1], ())

    @patch("unity_eval.VIEWS", [("Yard", "0")])
    def test_extended_profile_requires_quarter_scale_for_each_filter(self):
        rows = [dict(scene="Yard", view="0", run=str(run), mode=mode, frame=str(i),
                     interval_ms="4", cpu_ms="4", main_ms="2", render_ms="1", gpu_ms="3")
                for mode in ("native", "bicubic50", "bicubic67", "usm05050", "usm05067", "bicubic25", "usm05025")
                for run in range(3) for i in range(120)]
        filters = ("bicubic", "usm050")
        summary = timing_summary(rows, filters)
        self.assertEqual(len([r for r in summary if r["scene"] == "all"]), 7)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            timing_summary(rows[:-360], filters)


if __name__ == "__main__":
    unittest.main()
