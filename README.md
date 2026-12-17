# ClarityLab — claritate vizuală la rezoluție redusă

**Brabete Marius și Cranganu Denisa** · Analiza conținutului imaginilor

Proiectul compară fidelitatea și viteza a nouă metode de reconstrucție în Unity. Referința este randarea nativă la 1920 × 1080. Pentru fiecare metodă, motorul randează scena la 480 × 270, 960 × 540 sau 1280 × 720 și reconstruiește imaginea la 1080p.

[Raport pe scene (PDF)](results/unity-gpu/analysis/benchmark.pdf) · [Rezultate complete (CSV)](results/unity-gpu/analysis/benchmark.csv) · [Aplicația Unity](ClarityLab/README.md) · [Prezentarea proiectului](docs/Prezentare_M3.pptx)

![Decupaje aliniate ale celor trei scene, la rezoluție nativă și după reconstrucție](results/unity-gpu/analysis/comparison.png)

## Reproducere

Comenzile PowerShell se execută din rădăcina repository-ului. Mediul de referință folosește Python 3.13, Unity 6000.3.28f1 și URP 17.3.0.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lab.txt
.\.venv\Scripts\python.exe -m unittest -v test_clarity
```

**Analiza capturilor existente**, fără Unity:

```powershell
.\.venv\Scripts\python.exe unity_eval.py .\results\unity-gpu
```

Evaluatorul recalculează scorurile din capturile PNG și statisticile din timpii salvați. Comanda rescrie fișierele din `results\unity-gpu\analysis`.

**O nouă măsurare în Unity**, pe Windows, cu Unity CLI și editorul proiectului închis:

```powershell
unity run (Resolve-Path .\ClarityLab).Path --timeout 1200 -- -executeMethod LabBuilder.Build
.\run_unity.ps1 -Python ".\.venv\Scripts\python.exe"
```

Compilarea produce executabilul în `ClarityLab\Build`. Rulările noi se salvează separat în `unity-runs`. [Ghidul Unity](ClarityLab/README.md) descrie comenzile interactive, configurația hardware și interpretarea rezultatelor.

**Experimentul inițial în Python:** `.\.venv\Scripts\python.exe benchmark.py` regenerează imaginile sintetice din [data](data), scorurile și timpii CPU din [results](results). Parametrii sunt în [config.json](config.json). Timpii măsoară reconstrucția pe CPU, separat de testele pe cadre complete din Unity.

## Date și rezultate

| Experiment | Date disponibile |
|---|---|
| Imagini sintetice | [Scoruri individuale](results/metrics.csv), [timpi](results/timings.csv), [rezultate agregate](results/summary.csv) |
| Prima evaluare în Unity | [Randare nativă, biliniar și FSR 1](results/unity) |
| Evaluări intermediare la 540p și 720p | [Prima rulare cu toate filtrele](results/history/gpu), [comparație FPS](results/history/fps-1080p/analysis/benchmark.pdf) |
| Evaluarea completă la 270p, 540p și 720p | [Capturi și poziții de cameră](results/unity-gpu/captures), [timpi pe cadru](results/unity-gpu/profile/frames.csv), [rapoarte](results/unity-gpu/analysis) |

Capturile comune rulărilor intermediare sunt identice cu cele din setul complet. Diferențele dintre rulări se referă la măsurătorile de performanță.

## Documentație și surse

- [Studiul inițial](docs/Documentatie_M2.pdf) · [Sursa LaTeX](docs/Documentatie_M2.tex) · [Prezentarea inițială](docs/Prezentare_M2.pptx)
- [Prezentarea Unity cu filme încorporate](docs/Prezentare_M3.pptx) · [Varianta statică](docs/Prezentare_M3.pdf)
- [Inventarul modelelor și texturilor, cu surse și amprente SHA-256](ClarityLab/Surse_asseturi_M3.csv) · [Licențe și referințe tehnice](ClarityLab/README.md#modele-texturi-și-licențe)
