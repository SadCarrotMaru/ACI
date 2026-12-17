"""Generate original synthetic fixtures and run a paired reconstruction benchmark."""

import csv
import hashlib
import html
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import matplotlib
import numpy as np
from PIL import Image, ImageDraw

from clarity import metrics, quantize, reconstruct

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
MAIN_IDS = ["bilinear", "bicubic", "lanczos4", "usm050", "adaptive050"]


def synthetic(category: str, variant: int, width: int, height: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed + variant)
    s = 2
    w, h = width * s, height * s
    if category == "texture":
        yy, xx = np.mgrid[:h, :w].astype(np.float32)
        x, y = xx / s, yy / s
        f = 0.025 + variant * 0.012
        waves = np.sin(2 * np.pi * (f * x + 0.000035 * x * x + 0.035 * y))
        fine = np.sin(x * 1.2) * np.cos(y * 0.9)
        noise = cv2.GaussianBlur(rng.random((h, w), dtype=np.float32), (0, 0), 2)
        z = np.clip(0.45 + 0.22 * waves + 0.10 * fine + 0.20 * (noise - 0.5), 0, 1)
        rgb = np.stack([z * 0.7, z, z * 0.8], axis=-1)
        image = Image.fromarray(quantize(rgb))
        d = ImageDraw.Draw(image)
        for i in range(24):
            x0 = int(rng.integers(30, w - 80))
            y0 = int(rng.integers(30, h - 80))
            d.ellipse((x0, y0, x0 + 45, y0 + 18), outline=(25, 45, 28), width=2 + i % 4)
    else:
        image = Image.new("RGB", (w, h), (225, 232, 238))
        d = ImageDraw.Draw(image)
        if category == "edges":
            d.rectangle((0, h // 2, w, h), fill=(52, 60, 70))
            for i in range(18):
                x0 = 25 * s + i * 48 * s
                d.line((x0, 20 * s, x0 + (70 + variant * 13) * s, h - 20 * s),
                       fill=(245, 194, 80) if i % 2 else (12, 20, 32), width=(1 + i % 4) * s)
            for i in range(7):
                r = (12 + 11 * i) * s
                cx, cy = int(w * .70), int(h * .42)
                d.ellipse((cx-r, cy-r, cx+r, cy+r), outline=(180, 65, 45), width=2*s)
            d.rectangle((15*s, 20*s, 300*s, 68*s), fill=(245, 245, 245))
            d.text((25*s, 30*s), f"EDGE TEST {variant} 0123456789", fill=(15, 15, 15),
                   font_size=25*s)
        else:
            horizon = int(h * .42)
            d.rectangle((0, horizon, w, h), fill=(102, 112, 115))
            vanish = (int(w * (.46 + variant * .025)), horizon)
            for i in range(-10, 21):
                d.line((*vanish, i * w // 10, h), fill=(170, 179, 176), width=2*s)
            for fraction in (.12, .23, .38, .58, .85):
                y0 = horizon + int((h - horizon) * fraction)
                d.line((0, y0, w, y0), fill=(170, 179, 176), width=2*s)
            d.polygon([(90*s, 130*s), (280*s, 100*s), (280*s, 360*s), (90*s, 395*s)],
                      fill=(154, 91, 65))
            d.polygon([(280*s, 100*s), (390*s, 160*s), (390*s, 340*s), (280*s, 360*s)],
                      fill=(110, 63, 53))
            for row in range(7):
                for col in range(5):
                    x0, y0 = (100 + 35 * col) * s, (140 + 31 * row) * s
                    d.rectangle((x0, y0, x0+18*s, y0+18*s), fill=(34, 48, 62))
            for i in range(18):
                x0 = (470 + i * 23) * s
                d.line((x0, 220*s, x0, 445*s), fill=(28, 36, 40), width=2*s)
            d.line((465*s, 250*s, 900*s, 250*s), fill=(28,36,40), width=3*s)
            d.line((465*s, 390*s, 900*s, 390*s), fill=(28,36,40), width=3*s)
            d.rectangle((18*s, 18*s, 280*s, 64*s), fill=(32, 45, 58))
            d.text((28*s, 25*s), f"SCENE {variant} | 100 HP", fill=(245,245,245), font_size=23*s)
    pixels = cv2.resize(np.asarray(image), (width, height), interpolation=cv2.INTER_AREA)
    return Image.fromarray(pixels)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build_demo(config: dict, summary: list[dict], image_names: list[str]) -> None:
    labels = {m["id"]: m["label"] for m in config["methods"]}
    options = "".join(f'<option value="{name}">{name}</option>' for name in image_names)
    methods = "".join(f'<option value="{m}">{html.escape(labels[m])}</option>' for m in MAIN_IDS)
    data = json.dumps(summary, ensure_ascii=False)
    page = """<!doctype html><html lang="ro"><meta charset="utf-8"><title>ClarityLab — proiect</title>
<style>body{font:17px Arial,sans-serif;max-width:1450px;margin:32px auto;padding:0 24px;color:#17212b;background:#fafafa}
h1{font-size:30px}select,button{padding:8px;margin:8px}main{display:grid;grid-template-columns:1fr 1fr;gap:22px}
img{width:100%;border:1px solid #ccc}canvas{width:100%;border:1px solid #ccc;image-rendering:pixelated}
p{line-height:1.55}.note{color:#555}#numbers{padding:15px;background:#eee}label{white-space:nowrap}
@media(max-width:750px){main{grid-template-columns:1fr}}</style>
<h1>ClarityLab — demonstrator</h1>
<p>Comparație spațială pe imagini sintetice. Se afișează rezultate precalculate, nu FPS de joc și nu procesare live.</p>
<label>Imagine <select id="scene">OPTIONS</select></label>
<label>Scară <select id="scale"><option value="50">50%</option><option value="67">66,7%</option></select></label>
<label>Metodă <select id="method">METHODS</select></label>
<main><section><h2>Referință HR</h2><img id="reference" alt="Referință originală"><h3>Detaliu central, fără netezire</h3><canvas id="crop1" width="240" height="135"></canvas></section>
<section><h2>Reconstrucție</h2><img id="output" alt="Imagine reconstruită"><h3>Același detaliu</h3><canvas id="crop2" width="240" height="135"></canvas></section></main>
<p id="numbers"></p><p class="note">Metricile de mai sus sunt medii pe cele 12 imagini, nu scorul imaginii selectate.
Scorurile individuale sunt în results/metrics.csv. Mai mare este mai bine pentru PSNR/SSIM; mai mic pentru eroare și timp.</p>
<script>const rows=DATA;
const scene=document.querySelector('#scene'),scale=document.querySelector('#scale'),method=document.querySelector('#method');
function crop(img,id){img.onload=()=>{const c=document.querySelector(id),ctx=c.getContext('2d');ctx.imageSmoothingEnabled=false;
ctx.drawImage(img,360,202,240,135,0,0,240,135)}}
const ref=document.querySelector('#reference'),out=document.querySelector('#output');crop(ref,'#crop1');crop(out,'#crop2');
function show(){ref.src='data/hr/'+scene.value+'.png';out.src='results/images/'+scene.value+'_'+scale.value+'_'+method.value+'.png';
const r=rows.find(x=>x.method===method.value&&x.scale_tag===scale.value);
document.querySelector('#numbers').textContent=`Media pe set: PSNR ${r.psnr_db.toFixed(2)} dB | SSIM Y′ ${r.ssim_y.toFixed(4)} | timp median ${r.time_median_ms.toFixed(2)} ms (CPU)`;}
[scene,scale,method].forEach(x=>x.addEventListener('change',show));show();</script></html>"""
    (ROOT / "demo.html").write_text(
        page.replace("OPTIONS", options).replace("METHODS", methods).replace("DATA", data),
        encoding="utf-8",
    )


def main() -> None:
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    config = json.loads((ROOT / "config.json").read_text())
    output = ROOT / "results"
    for path in (ROOT / "data" / "hr", ROOT / "data" / "lr", output / "images", output / "figures"):
        path.mkdir(parents=True, exist_ok=True)
    manifest, cases = [], []
    for category in ("edges", "texture", "scene"):
        for variant in range(config["variants_per_category"]):
            name = f"{category}_{variant:02d}"
            image = synthetic(category, variant, config["width"], config["height"], config["seed"])
            path = ROOT / "data" / "hr" / f"{name}.png"
            image.save(path)
            reference = np.asarray(image).astype(np.float32) / 255
            manifest.append({"image": name, "category": category, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            for scale in config["scales"]:
                tag = str(round(scale * 100))
                size = (round(config["width"] * scale), round(config["height"] * scale))
                low8 = quantize(cv2.resize(reference, size, interpolation=cv2.INTER_AREA))
                Image.fromarray(low8).save(ROOT / "data" / "lr" / f"{name}_{tag}.png")
                cases.append((name, category, scale, tag, reference, low8.astype(np.float32) / 255))
    (ROOT / "data" / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rng = np.random.default_rng(config["seed"])
    records, timings = [], []
    for name, category, scale, tag, reference, low in cases:
        for index in rng.permutation(len(config["methods"])):
            method = config["methods"][index]
            args = (low, (config["width"], config["height"]), method["kind"], method["amount"])
            for _ in range(config["warmups"]):
                reconstruct(*args)
            elapsed = []
            for repetition in range(config["repetitions"]):
                start = time.perf_counter_ns()
                reconstructed = reconstruct(*args)
                ms = (time.perf_counter_ns() - start) / 1e6
                elapsed.append(ms)
                timings.append({"image": name, "scale_tag": tag, "method": method["id"], "repeat": repetition, "time_ms": ms})
            pixels = quantize(reconstructed)
            score = metrics(reference, pixels.astype(np.float32) / 255)
            records.append({"image": name, "category": category, "scale": scale, "scale_tag": tag,
                            "method": method["id"], **score, "time_median_ms": float(np.median(elapsed))})
            if method["id"] in MAIN_IDS:
                Image.fromarray(pixels).save(output / "images" / f"{name}_{tag}_{method['id']}.png")
        print(f"Evaluated {name}, scale {tag}%", flush=True)
    write_csv(output / "metrics.csv", records)
    write_csv(output / "timings.csv", timings)
    summary = []
    for scale in config["scales"]:
        tag = str(round(scale * 100))
        for method in config["methods"]:
            group = [r for r in records if r["scale_tag"] == tag and r["method"] == method["id"]]
            times = [r["time_ms"] for r in timings if r["scale_tag"] == tag and r["method"] == method["id"]]
            summary.append({
                "scale_tag": tag, "method": method["id"], "label": method["label"],
                "n_images": len(group),
                **{key: float(np.mean([r[key] for r in group])) for key in ("psnr_db", "ssim_y", "edge_mae")},
                "psnr_std": float(np.std([r["psnr_db"] for r in group], ddof=1)),
                "time_median_ms": float(np.median([r["time_median_ms"] for r in group])),
                "time_p95_ms": float(np.percentile(times, 95)),
            })
    write_csv(output / "summary.csv", summary)
    info = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0], "numpy": np.__version__, "opencv": cv2.__version__,
        "pillow": Image.__version__, "platform": platform.platform(),
        "processor": platform.processor(), "opencv_threads": cv2.getNumThreads(),
        "gpu_used": False, "config": config,
        "protocol": "RGB PSNR; Gaussian single-scale SSIM on encoded BT.709 luma, valid 11x11, sigma 1.5; reconstruction-only CPU timing",
    }
    (output / "environment.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    selected = [next(r for r in summary if r["method"] == key and r["scale_tag"] == "50") for key in MAIN_IDS]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
    labels = ["Biliniar", "Bicubic", "Lanczos-4", "USM 0,50", "Adaptiv"]
    axes[0].bar(labels, [r["psnr_db"] for r in selected], color="#647588")
    axes[0].set_ylabel("PSNR RGB (dB)")
    axes[0].set_title("Calitate la 50% din rezoluția pe axă")
    axes[1].bar(labels, [r["time_median_ms"] for r in selected], color="#647588")
    axes[1].set_ylabel("Timp median (ms, CPU)")
    axes[1].set_title("Costul reconstrucției, nu timpul de joc")
    for ax in axes:
        ax.tick_params(axis="x", labelrotation=15)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output / "figures" / "quality_cost.png", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(2, 3, figsize=(12, 5.3), layout="constrained")
    crop = (360, 202, 600, 337)
    paths = [ROOT / "data" / "hr" / "scene_00.png"] + [output / "images" / f"scene_00_50_{key}.png" for key in MAIN_IDS]
    for ax, path, title in zip(axes.flat, paths, ["Referință HR"] + labels):
        ax.imshow(Image.open(path).crop(crop), interpolation="nearest")
        ax.set_title(title)
        ax.axis("off")
    fig.savefig(output / "figures" / "comparison.png", dpi=180)
    plt.close(fig)
    build_demo(config, summary, [m["image"] for m in manifest])
    print(json.dumps(selected, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
