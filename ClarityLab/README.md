# ClarityLab — claritate vizuală în Unity

Brabete Marius și Cranganu Denisa

Aplicația compară în timp real nouă metode de reconstrucție cu randarea nativă. Toate rulează pe GPU, inclusiv în timpul mișcării camerei. Evaluatorul Python aplică separat metodele spațiale pe imaginile randate direct la rezoluție redusă.

## Demonstrație pe Windows

Proiectul se poate rula în Unity Editor sau ca aplicație Windows după [compilare](#deschiderea-și-compilarea-proiectului). Executabilul se generează local în `ClarityLab\Build\ClarityLab.exe`. Pentru FSR 1 este necesar suport Shader Model 4.5.

| Tastă | Acțiune |
|---|---|
| Tab | Schimbă scena: port industrial, piață pavată, bulevard |
| V | Alege una dintre cele patru poziții de cameră |
| M / Shift+M | Metoda următoare / anterioară la aceeași scară |
| S | Schimbă scara internă: 50% → 66,7% → 25% → 50% |
| R, ținut apăsat | Arată randarea nativă, cu camera fixă |
| C | Blochează camera și afișează comparația. Mișcă mouse-ul pe orizontală: în stânga este referința nativă, în dreapta metoda selectată. Apasă din nou pentru a închide comparația. |
| Spațiu | Pornește sau oprește deplasarea camerei |
| H / Esc | Ascunde sau arată comenzile / închide aplicația |

La pornire este selectat **FSR 1 la 50%**. Cu **M** treci în ordine prin **Bicubic → Lanczos-4 → USM 0,25 → USM 0,50 → USM 1,00 → Adaptiv 0,50 → Adaptiv fără limitare → Biliniar → FSR 1**. Scara se păstrează când schimbi metoda, iar **S** păstrează metoda când schimbi scara.

Pentru a vedea **480 × 270**, pornește [ClarityLab-1080p.cmd](ClarityLab-1080p.cmd) sau alege 1920 × 1080 în fereastra Game din Editor, apoi apasă **S de două ori**.

Bara de sus indică dimensiunile interne calculate pentru fereastra curentă. La 1080p, scara de 25% înseamnă jumătate din lățimea și înălțimea intrării de 960 × 540, deci un sfert din pixelii ei. Reconstrucția de la 480 × 270 mărește imaginea de patru ori pe fiecare axă. Aceasta este o probă de solicitare pentru filtre, inclusiv pentru FSR 1.

Apasă **Spațiu** și schimbă metoda în timp ce camera se mișcă. Pentru un detaliu fix, apasă **C** și deplasează linia de comparație peste barele metalice. Cu **M** schimbi doar rezultatul din dreapta. **Tab** schimbă scena și închide comparația. Scorurile provin din poziții fixe.

### Filtrele pe GPU

URP aplică biliniarul și FSR 1. Pentru celelalte metode, `ReconstructionPass.cs` interceptează culoarea camerei după postprocesare, înainte de afișarea interfeței. `Resources/Reconstruction.shader` convertește intrarea în RGB8 codificat, apoi reconstruiește la rezoluția de afișare. Bicubicul folosește 4 × 4 eșantioane (coeficient −0,75), iar Lanczos-4 folosește 8 × 8 eșantioane cu ponderi normalizate.

Variantele USM și adaptive folosesc rezultatul bicubic intermediar în precizie de 16 biți în virgulă mobilă pe canal. Detaliul este diferența dintre componenta Y′ și media gaussiană locală (5 × 5, σ = 1). USM aplică intensitatea selectată; variantele adaptive folosesc câștigul `0,50 / (1 + 8 × contrast local)`. Ambele calculează contrastul pe 3 × 3, iar prima limitează și Y′ la intervalul vecinătății. Conversia de culoare și precizia GPU pot introduce mici diferențe față de versiunea Python.

## Rezultatele cu toate filtrele active pe rând

[Raport FPS și calitate (PDF)](../results/unity-gpu/analysis/benchmark.pdf) · [Tabel complet (CSV)](../results/unity-gpu/analysis/benchmark.csv) · [Calitate pe scene](../results/unity-gpu/analysis/quality.csv) · [Timpi CPU și GPU](../results/unity-gpu/analysis/performance.csv) · [Scoruri pe poziții](../results/unity-gpu/analysis/metrics.csv)

Pe RTX 4070 și Ryzen 5 7600, randarea nativă la **1920 × 1080** a atins în medie **1.997,7 cadre/s**. Pentru fiecare filtru Unity a randat scena direct la **480 × 270**, **960 × 540** sau **1280 × 720**, apoi a reconstruit imaginea la 1920 × 1080. Măsurarea include randarea și reconstrucția. Raportul compară numai metodele executate în Unity, întâi pe întregul set, apoi separat pentru fiecare scenă.

Biliniarul a oferit cel mai mare câștig de FPS față de nativ: 9,6% la 270p, 7,9% la 540p și 7,7% la 720p. FSR 1 a obținut cele mai mari medii PSNR și SSIM dintre reconstrucții la toate cele trei scări. Cu FSR 1, trecerea de la 540p la 270p a crescut FPS-ul mediu cu doar 0,9%, iar PSNR a scăzut de la 32,02 la 28,90 dB. Diferențele mici de performanță trebuie interpretate prudent. Cele 252 de imagini comune cu rularea anterioară au fost identice octet cu octet.

Aplicația randează scene simple, cu camera fixă în fiecare poziție și fără plafon de cadre. Valorile descriu ritmul de procesare al aplicației pe acest sistem; monitorul poate afișa doar câte cadre permite rata sa de reîmprospătare. Dintre cele 120.960 de intervale de cadru, 99.263 au avut și o măsurătoare GPU validă. Calculul FPS folosește toate intervalele.

Într-o verificare separată, pe aceeași intrare RGB8 din prima vedere a pieței, diferența maximă față de implementarea Python a fost de un nivel din 255 pe canal, pentru cele șapte variante noi la 540p și 720p. În experimentul complet, Unity poate selecta niveluri diferite de detaliu ale texturilor la schimbarea scării interne față de randarea directă într-o imagine mică. Scorurile celor două fluxuri se interpretează separat.

Directorul `results\unity-gpu` include [toate cele 372 de imagini](../results/unity-gpu/captures), tabelele, configurația, pozițiile camerei și timpii bruți.

## Rezultatele rulării inițiale pe cele 12 poziții de cameră

Unity 6000.3.28f1, Windows 11, RTX 4070, Ryzen 5 7600. Scorurile sunt medii, iar timpii sunt mediane în milisecunde. Referința nativă servește drept etalon pentru scoruri.

| Mod Unity | PSNR (dB) | SSIM | Interval cadre | CPU | GPU | Cadre cu timp GPU |
|---|---:|---:|---:|---:|---:|---:|
| Nativ | — | — | 0,455 | 0,444 | 0,376 | 3213 |
| Biliniar 50% | 31,54 | 0,9282 | 0,436 | 0,432 | 0,238 | 3924 |
| FSR 1 la 50% | 32,02 | 0,9362 | 0,450 | 0,441 | 0,315 | 3595 |
| Biliniar 66,7% | 33,13 | 0,9531 | 0,437 | 0,431 | 0,273 | 3837 |
| FSR 1 la 66,7% | 33,55 | 0,9574 | 0,459 | 0,449 | 0,356 | 3231 |

**FSR 1 sau biliniar?** La ambele scări, FSR 1 a obținut un PSNR superior în toate cele 12 poziții, cu un câștig mediu de 0,47 dB la 50% și 0,41 dB la 66,7%. SSIM mediu a crescut, iar eroarea pe muchii a scăzut. FSR a consumat mai mult timp GPU decât filtrul biliniar. Intervalele mediane între cadre au fost apropiate de cel nativ. Scenele sunt ușoare pentru acest sistem; avantajul de timp GPU față de nativ nu implică un câștig similar în ritmul întregii aplicații.

**Se păstrează concluzia despre USM?** Pe intrările randate direct, în comparația Python, USM cu α = 0,50 a redus PSNR față de bicubic în toate pozițiile: în medie cu 0,50 dB la 50% și 0,86 dB la 66,7%. Rezultatul diferă de cel obținut pe imaginile sintetice micșorate. S-au schimbat atât conținutul, cât și modelul de degradare și rezoluția finală, deci nu putem atribui diferența unei singure cauze.

**Verificare:** a doua execuție de captură pe același calculator a produs 84 de PNG-uri identice octet cu octet și aceleași transformări ale camerei. Timpii variază între execuții. Sunt disponibile 4.320 de intervale de cadru pentru fiecare mod; placa video a raportat timpi valizi pentru 17.800 din 21.600 de cadre. Statisticile GPU folosesc numai aceste valori. Pozițiile din aceeași scenă sunt corelate, iar concluziile sunt descriptive.

[Comparație vizuală](../results/unity/analysis/comparison.png) · [Calitate pe scene](../results/unity/analysis/quality.csv) · [Timpi și percentile](../results/unity/analysis/performance.csv)

## Reproducerea experimentului

Comenzile PowerShell pornesc din directorul care conține `run_unity.ps1`. O rulare nouă necesită [compilarea aplicației Windows](#deschiderea-și-compilarea-proiectului). Pentru teste și evaluare s-a folosit Python 3.13.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lab.txt
.\.venv\Scripts\python.exe -m unittest -v test_clarity
.\run_unity.ps1 -Python ".\.venv\Scripts\python.exe"
```

Aplicația pornește de două ori: prima dată salvează imaginile, apoi măsoară cadrele fără interfață și fără capturi. Las-o în prim-plan și evită alte aplicații care folosesc placa video. Urmează analiza Python. Fiecare execuție scrie într-un director nou `unity-runs\<data-ora>`. Pentru un nume ales explicit, adaugă `-OutputDir .\unity-runs\test1`. Scriptul refuză să suprascrie un director existent.

Rezultatele inițiale (nativ, biliniar și FSR 1) sunt în `results\unity`. Pentru recalcularea scorurilor din PNG-uri și a statisticilor din măsurătorile existente, fără Unity, folosește `.\.venv\Scripts\python.exe unity_eval.py .\results\unity`. Această comandă rescrie numai subdirectorul `analysis`.

O rulare nouă include toate cele nouă filtre la fiecare dintre cele trei scări și referința nativă. Sunt 372 de imagini, inclusiv intrările reduse, și 120.960 de intervale de cadru. În coloana `mode`, ultimele două cifre indică scara: de exemplu `usm05025` este USM cu α = 0,50 la 25%. Evaluatorul recunoaște și rulările anterioare cu două scări.

### Deschiderea și compilarea proiectului

În Unity Hub deschide directorul `ClarityLab` cu Unity **6000.3.28f1**, URP **17.3.0**. Deschide `Assets\Scenes\Yard.unity` și apasă Play. Dacă pornești din `SampleScene`, aplicația încarcă automat `Yard` în Play Mode. Cele trei scene sunt deja salvate și incluse în lista de compilare. Comanda din meniu `ClarityLab → Rebuild benchmark scenes` reconstruiește scenele din modelele importate și înlocuiește compoziția lor; folosește-o numai pentru regenerare.

Compilarea din terminal folosește Unity CLI, cu editorul acestui proiect închis:

```powershell
unity run (Resolve-Path .\ClarityLab).Path --timeout 1200 -- -executeMethod LabBuilder.Build
```

Pentru verificarea automată a comenzilor, rulează aplicația cu argumentul `-labCheck`. Aceasta simulează tastele în propriul sistem de intrare și se închide. Imaginile `split.png` și `reference.png` apar în `%USERPROFILE%\AppData\LocalLow\ClarityLab\ClarityLab\Check`.

## Cum se compară imaginile

- **Aceeași scenă, aceeași cameră.** Trei scene cu patru poziții fixe fiecare. `captures\views.csv` păstrează poziția, rotația și câmpul vizual. Configurația comună folosește lumină fixă, fără netezire temporală, MSAA sau expunere automată. Am dezactivat ocluzia ambientală în spațiul ecranului (SSAO), deoarece modelul de zgomot al filtrului varia între cadre statice.
- **Referință:** 1920 × 1080, scară unitară, FSR dezactivat explicit. Este randarea nativă din acest experiment, care poate conține ea însăși muchii zimțate.
- **Intrări Python:** Unity randează separat la 480 × 270, 960 × 540 și 1280 × 720. Programul aplică cele opt configurații din `config.json` și reconstruiește la 1920 × 1080. Din configurația inițială sunt reutilizate metodele și intensitățile, nu rezoluția țintă a experimentului sintetic.
- **Metode Unity:** URP randează la aceleași scări interne și aplică metoda selectată. Intensitatea accentuării FSR 1 este fixată la 0,5. Valorile pentru `URP` descriu întregul flux de imagine al motorului, cele pentru `Python` descriu reconstrucția din fișiere RGB8. Spațiul de lucru, filtrarea și momentul cuantizării pot diferi. Compară în primul rând metodele din aceeași familie.
- **Scoruri:** PSNR pe RGB, SSIM pe componenta de luminozitate codificată și eroarea absolută medie pe muchiile referinței. Se folosesc aceleași definiții din `clarity.py`. Pentru fiecare combinație de metodă și scară, rapoartele conțin media pe poziții, separat pe scenă și pe întregul set. Mai mare este preferabil pentru PSNR și SSIM, mai mic pentru eroare și timp.

## Măsurarea performanței

Aplicația Windows rulează la 1920 × 1080, Direct3D 11, sincronizare verticală dezactivată, fără limită de cadre. Pentru fiecare poziție se compară randarea nativă și toate combinațiile metodă–scară. Ordinea lor se rotește între repetări. Fiecare bloc începe cu 60 de cadre de încălzire, apoi sunt înregistrate 120 de intervale, în trei rulări pe configurație. Datele se scriu după fiecare bloc. Profilarea se desfășoară separat de salvarea imaginilor și de calculele Python.

`interval_ms` măsoară timpul între două finaluri consecutive de cadru în aplicație. `FrameTimingManager` furnizează separat timpul CPU total, inclusiv așteptările (`cpu_ms`), timpul firului principal (`main_ms`), al firului de randare (`render_ms`) și timpul GPU (`gpu_ms`). Aceste intervale se pot suprapune. **Nu se adună.** Datele Unity pot sosi cu întârziere. O valoare absentă sau nereportată rămâne goală; câmpurile `*_count` arată numărul de valori valide.

Pentru fiecare mod sunt raportate mediana și percentila 95 pe cadrele disponibile. Mediana descrie o valoare tipică, iar percentila 95 evidențiază cadrele lente. Rezultatele descriu aceste scene și acest sistem. Costul reconstrucției CPU măsurat în experimentul sintetic are altă semnificație decât timpul total pe cadru în Unity.

`fps_avg` se calculează ca număr de cadre împărțit la suma intervalelor, exprimată în secunde. `fps_delta` și `fps_delta_pct` compară fiecare metodă cu nativul din aceeași scenă sau, pentru `all`, cu nativul agregat. `fps_low_1pct` este inversul duratei medii în secunde a celor mai lente 1% dintre cadre, cu numărul de cadre rotunjit în sus. Un rezultat mai mare indică un ritm mai bun inclusiv în cadrele lente. PSNR-ul referinței față de ea însăși este infinit și apare ca „—”.

| Fișier în directorul rulării | Conținut |
|---|---|
| `captures\*.png` | Referințe, intrări la rezoluție mică și rezultate URP |
| `captures\environment.txt`, `profile\environment.txt` | Versiune, dispozitive și configurație |
| `profile\frames.csv` | Măsurători brute pe cadru, cu scena, poziția, repetarea și modul |
| `analysis\metrics.csv`, `analysis\quality.csv` | Scoruri individuale și medii |
| `analysis\performance.csv` | Mediane, percentile și numere de eșantioane |
| `analysis\benchmark.csv`, `analysis\benchmark.pdf` | FPS, diferența față de nativ, timpi și fidelitate pentru fiecare rezoluție și metodă |
| `analysis\comparison.png` | Decupaje aliniate pentru cele trei scene |

## Modele, texturi și licențe

Toate obiectele 3D provin din arhivele **Kenney**, sub [licență CC0](https://creativecommons.org/publicdomain/zero/1.0/). Modelele OBJ, fișierele MTL, paletele și licențele pachetelor sunt în `Assets\Models`. Scenele combină instanțe ale acestor modele prin poziționare, rotire și scalare.

- [City Kit — Industrial](https://kenney.nl/assets/city-kit-industrial) — clădiri industriale, turn de apă și containere.
- [City Kit — Commercial](https://kenney.nl/assets/city-kit-commercial) — fațade, turnuri și umbrele.
- [City Kit — Roads](https://kenney.nl/assets/city-kit-roads) — drumuri, dale, semnalizare, stâlpi și bariere.
- [Nature Kit](https://kenney.nl/assets/nature-kit) — copaci, iarbă, gard și piatră.
- [Cobblestone Floor 01](https://polyhaven.com/a/cobblestone_floor_01), Poly Haven, [CC0](https://polyhaven.com/license) — textura difuză de 1K proiectată pe dala importată.
- Source Sans 3, Adobe, SIL OFL 1.1 — licența în `Assets\Resources`. Resursele TextMesh Pro includ licența Liberation Sans.

Referințe: [filtrele de reconstrucție URP](https://docs.unity3d.com/6000.3/Documentation/Manual/urp/universalrp-asset.html#quality), [FSR 1](https://gpuopen.com/fidelityfx-superresolution/), [FrameTimingManager](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/FrameTimingManager.html), [SSIM](https://www.cns.nyu.edu/~lcv/ssim/).
