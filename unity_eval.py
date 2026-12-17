"""Evaluate registered Unity renders separately from full-frame player timings."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image

from benchmark import ROOT, plt, write_csv
from clarity import metrics, quantize, reconstruct

SCENES = ("Yard", "Square", "Avenue")
VIEWS = [(scene, str(i)) for scene in SCENES for i in range(4)]
PREVIOUS_SCALES = {"50": (960, 540), "67": (1280, 720)}
SCALES = {"25": (480, 270), **PREVIOUS_SCALES}
ORIGINAL_FILTERS = ("linear", "fsr")
GPU_FILTERS = ORIGINAL_FILTERS + (
    "bicubic", "lanczos4", "usm025", "usm050", "usm100", "adaptive050", "adaptive_no_clip"
)
OUTPUT = (1920, 1080)
SCORES = ("psnr_db", "ssim_y", "edge_mae")
CLOCKS = ("interval_ms", "cpu_ms", "main_ms", "render_ms", "gpu_ms")
SCENE_LABELS = {"all": "Toate scenele", "Yard": "Port industrial",
                "Square": "Piață pavată", "Avenue": "Bulevard"}
FILTER_LABELS = {
    "native": "Nativ", "linear": "Biliniar", "fsr": "FSR 1", "bicubic": "Bicubic",
    "lanczos4": "Lanczos-4", "usm025": "USM 0,25", "usm050": "USM 0,50",
    "usm100": "USM 1,00", "adaptive050": "Adaptiv 0,50", "adaptive_no_clip": "Adaptiv fără limitare",
}


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def pixels(path, expected):
    with Image.open(path) as image:
        if image.size != expected or image.mode != "RGB":
            raise ValueError(f"{path}: expected RGB {expected}, got {image.mode} {image.size}")
        result = np.asarray(image, dtype=np.float32) / 255
    if np.ptp(result) < .05:
        raise ValueError(f"Blank render: {path}")
    return result


def compare(folder, methods, filters, scales):
    views = read_rows(folder / "views.csv")
    if sorted((v["scene"], v["view"]) for v in views) != sorted(VIEWS):
        raise ValueError("Missing, unknown or duplicate camera views")
    rows = []
    for scene, view in VIEWS:
        prefix = f"{scene}_{view}_"
        reference = pixels(folder / (prefix + "native.png"), OUTPUT)
        for scale, size in scales.items():
            low = pixels(folder / f"{prefix}lr{scale}.png", size)
            linear = pixels(folder / f"{prefix}linear{scale}.png", OUTPUT)
            for name in filters:
                image = linear if name == "linear" else pixels(folder / f"{prefix}{name}{scale}.png", OUTPUT)
                if name != "linear" and np.array_equal(linear, image):
                    raise ValueError(f"{name} matches bilinear exactly: {prefix}{scale}")
                rows.append(dict(scene=scene, view=view, scale=scale, engine="URP",
                                 method=name, **metrics(reference, image)))
            for method in methods:
                image = reconstruct(low, OUTPUT, method["kind"], method["amount"])
                result = quantize(image).astype(np.float32) / 255
                rows.append(dict(scene=scene, view=view, scale=scale, engine="Python",
                                 method=method["id"], **metrics(reference, result)))
        print(f"Measured {scene} / {view}", flush=True)
    if not all(np.isfinite(r[k]) for r in rows for k in SCORES):
        raise ValueError("Non-finite quality measurements")
    return rows


def quality_summary(rows):
    groups = defaultdict(list)
    for row in rows:
        for scene in (row["scene"], "all"):
            groups[scene, row["scale"], row["engine"], row["method"]].append(row)
    return [dict(scene=s, scale=z, engine=e, method=m, views=len(group),
                 **{k: np.mean([r[k] for r in group]) for k in SCORES})
            for (s, z, e, m), group in groups.items()]


def timing_summary(rows, filters=GPU_FILTERS, scales=SCALES):
    groups = defaultdict(list)
    blocks = defaultdict(set)
    for row in rows:
        key = (row["scene"], row["view"], row["run"], row["mode"])
        index = int(row["frame"])
        if index in blocks[key]:
            raise ValueError(f"Duplicate timing sample {key} / {index}")
        blocks[key].add(index)
        for scene in (row["scene"], "all"):
            groups[scene, row["mode"]].append(row)
    modes = ["native"] + [name + scale for scale in scales for name in filters]
    expected = {(s, v, str(run), m) for s, v in VIEWS for run in range(3) for m in modes}
    if set(blocks) != expected or any(indices != set(range(120)) for indices in blocks.values()):
        raise ValueError("Incomplete or unexpected standalone timing blocks")
    summary = []
    for (scene, mode), group in groups.items():
        result = {"scene": scene, "mode": mode, "frames": len(group)}
        for key in CLOCKS:
            values = [float(r[key]) for r in group if r[key]]
            if key == "interval_ms" and len(values) != len(group):
                raise ValueError("Missing frame interval")
            if any(not np.isfinite(v) or v <= 0 for v in values):
                raise ValueError(f"Invalid {key} samples")
            result[key + "_count"] = len(values)
            result[key + "_median"] = np.median(values) if values else ""
            result[key + "_p95"] = np.percentile(values, 95) if values else ""
            if key == "interval_ms":
                # Throughput uses elapsed time, not the average of instantaneous frame rates.
                result["frame_ms_mean"] = float(np.mean(values))
                result["fps_avg"] = 1000 / result["frame_ms_mean"]
                slowest = sorted(values, reverse=True)[:math.ceil(len(values) / 100)]
                result["fps_low_1pct"] = 1000 / float(np.mean(slowest))
        summary.append(result)
    return summary


def benchmark_rows(perf, quality, filters, scales=SCALES):
    timings = {(r["scene"], r["mode"]): r for r in perf}
    scores = {(r["scene"], r["method"], r["scale"]): r for r in quality if r["engine"] == "URP"}
    configs = [("native", "", OUTPUT)] + [
        (method, scale, size) for scale, size in scales.items() for method in filters
    ]
    rows = []
    for scene in SCENE_LABELS:
        native = timings[scene, "native"]["fps_avg"]
        for method, scale, (width, height) in configs:
            t = timings[scene, method + scale]
            q = scores[scene, method, scale] if scale else {"psnr_db": "", "ssim_y": 1, "edge_mae": 0}
            rows.append(dict(
                scene=scene, method=method, render_width=width, render_height=height,
                output_width=OUTPUT[0], output_height=OUTPUT[1], frames=t["frames"],
                fps_avg=t["fps_avg"], fps_delta=t["fps_avg"] - native,
                fps_delta_pct=100 * (t["fps_avg"] / native - 1), fps_low_1pct=t["fps_low_1pct"],
                frame_ms_mean=t["frame_ms_mean"], frame_ms_p95=t["interval_ms_p95"],
                cpu_ms_median=t["cpu_ms_median"], gpu_ms_median=t["gpu_ms_median"],
                gpu_samples=t["gpu_ms_count"], **{key: q[key] for key in SCORES}
            ))
    return rows


def benchmark_pdf(path, rows, environment):
    def number(value, digits):
        return "—" if value == "" else f"{value:.{digits}f}".replace(".", ",")

    headers = ["Randare", "Metodă", "FPS mediu", "Δ FPS (%)", "FPS 1%¹", "ms/cadru",
               "P95 ms", "GPU ms", "PSNR dB", "SSIM", "MAE muchii"]
    with PdfPages(path, metadata={"Title": "ClarityLab — fidelitate și performanță la 1080p"}) as pdf:
        for scene, label in SCENE_LABELS.items():
            group = [r for r in rows if r["scene"] == scene]
            data = []
            for r in group:
                delta = round(r["fps_delta_pct"], 1)
                change = f"{delta:+.1f}%".replace(".", ",") if delta else "0,0%"
                data.append([
                    f'{r["render_width"]}×{r["render_height"]}', FILTER_LABELS[r["method"]],
                    number(r["fps_avg"], 1), "reper" if r["method"] == "native" else change,
                    number(r["fps_low_1pct"], 1), number(r["frame_ms_mean"], 3),
                    number(r["frame_ms_p95"], 3), number(r["gpu_ms_median"], 3),
                    number(r["psnr_db"], 2), number(r["ssim_y"], 4), number(r["edge_mae"], 4)
                ])
            fig, ax = plt.subplots(figsize=(11.69, 8.27))
            fig.subplots_adjust(left=.04, right=.96, top=.97, bottom=.03)
            ax.axis("off")
            ax.text(0, .95, f"ClarityLab   /   {label}", fontsize=18, weight="bold")
            ax.text(0, .906, f"{environment[0]}   ·   {environment[1]}   ·   {environment[3].strip()}   ·   {environment[2]}",
                    fontsize=9)
            ax.text(0, .86, f"Țintă: 1920×1080   ·   {group[0]['frames']} cadre pe configurație   ·   "
                    "3 repetări pe poziție   ·   VSync dezactivat", fontsize=10)
            table = ax.table(cellText=data, colLabels=headers, colWidths=[
                .099, .164, .087, .086, .079, .082, .067, .072, .079, .075, .09
            ], bbox=(0, .155, 1, .674), cellLoc="right", colLoc="right")
            table.auto_set_font_size(False)
            table.set_fontsize(8.6)
            for (i, j), cell in table.get_celld().items():
                cell.set_linewidth(0)
                if j < 2:
                    cell.get_text().set_ha("left")
                if i == 0:
                    cell.set_facecolor("#23394a")
                    cell.set_text_props(color="white", weight="bold")
                elif i == 1:
                    cell.set_facecolor("#d5e8ed")
                    cell.set_text_props(weight="bold")
                else:
                    shades = {480: ("#f9eee5", "#fff9f5"), 960: ("#eff5f7", "#ffffff"),
                              1280: ("#f1f3ee", "#fafbf8")}[group[i-1]["render_width"]]
                    cell.set_facecolor(shades[i % 2])
            ax.text(0, .106, "FPS mediu = cadre / timp total. Δ FPS compară cu randarea nativă din aceeași pagină. "
                    "¹ FPS 1% = 1000 / durata medie în ms a celor mai lente 1% dintre cadre.", fontsize=8.2)
            ax.text(0, .069, "P95: percentila 95 a intervalelor între cadre. GPU: mediana timpilor valizi. "
                    "PSNR și SSIM mai mari, MAE pe muchii mai mic indică fidelitate mai bună.", fontsize=8.2)
            ax.text(0, .032, "Camera este fixă în fiecare poziție. FPS descrie ritmul aplicației, independent de rata de "
                    "reîmprospătare a monitorului. Capturile se fac separat de cronometrare.", fontsize=8.2)
            pdf.savefig(fig)
            plt.close(fig)


def plot(captures, output, scales):
    columns = [("native", "Referință")]
    if "25" in scales:
        columns.extend([("linear25", "Biliniar 25%"), ("fsr25", "FSR 1 la 25%")])
    columns.extend([("linear50", "Biliniar 50%"), ("fsr50", "FSR 1 la 50%"), ("fsr67", "FSR 1 la 66,7%")])
    fig, axes = plt.subplots(3, len(columns), figsize=(3.5 * len(columns), 7), layout="constrained")
    for i, scene in enumerate(SCENES):
        for j, (name, title) in enumerate(columns):
            with Image.open(captures / f"{scene}_0_{name}.png") as image:
                region = image.crop((720, 470, 1200, 750))
                axes[i, j].imshow(region, interpolation="nearest")
            axes[i, j].set_xticks([])
            axes[i, j].set_yticks([])
            if not i:
                axes[i, j].set_title(title)
            if not j:
                axes[i, j].set_ylabel(("Port industrial", "Piață", "Bulevard")[i])
    fig.savefig(output / "comparison.png", dpi=160)
    plt.close(fig)


def run_layout(frames, captures):
    # Recognize both archived two-scale protocols. Mixed runs must fail validation.
    modes = {row["mode"] for row in frames}
    has_quarter = any(m.endswith("25") for m in modes) or any(captures.glob("*_lr25.png"))
    scales = SCALES if has_quarter else PREVIOUS_SCALES
    legacy = {"native"} | {name + z for z in PREVIOUS_SCALES for name in ORIGINAL_FILTERS}
    filters = ORIGINAL_FILTERS if modes == legacy else GPU_FILTERS
    if filters == ORIGINAL_FILTERS and any(captures.glob("*_bicubic50.png")):
        raise ValueError("Extended captures require the matching GPU profile")
    return filters, scales


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Directory containing captures and profile")
    folder = parser.parse_args().run
    captures = folder / "captures"
    profile = folder / "profile"
    environment = (profile / "environment.txt").read_text(encoding="utf-8").splitlines()
    if (captures / "environment.txt").read_text(encoding="utf-8").splitlines()[:6] != environment[:6]:
        raise ValueError("Capture and profiling settings differ")
    frames = read_rows(profile / "frames.csv")
    filters, scales = run_layout(frames, captures)
    perf = timing_summary(frames, filters, scales)
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    rows = compare(captures, config["methods"], filters, scales)
    output = folder / "analysis"
    output.mkdir(exist_ok=True)
    write_csv(output / "metrics.csv", rows)
    quality = quality_summary(rows)
    write_csv(output / "quality.csv", quality)
    write_csv(output / "performance.csv", perf)
    report = benchmark_rows(perf, quality, filters, scales)
    write_csv(output / "benchmark.csv", report)
    benchmark_pdf(output / "benchmark.pdf", report, environment)
    plot(captures, output, scales)
    for row in perf:
        if row["scene"] == "all":
            print(row["mode"], "FPS:", round(row["fps_avg"], 1), "frame (ms):", row["frame_ms_mean"],
                  "GPU (ms):", row["gpu_ms_median"] or "unavailable")


if __name__ == "__main__":
    main()
