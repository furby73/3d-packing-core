# Results

How every number was produced: `METHODOLOGY.md`. Exact commands: `results/COMMANDS.md`. Problems found along the way: `FINDINGS.md`.

## Strip suite (ESICUP, fixed footprint, lowest height)

Best and mean height over seeds, and the density of the best layout (part volume / (W × L × height)). `valid` counts the runs whose final layout passed the independent check (§6 of `METHODOLOGY.md`).

| Instance | W×L | items | packer (1 core): best / mean (density) | sparrow-3d (4 threads): best / mean (density) | packer, T0 0.15 (1 core): best / mean (density) | packer, T0 0.15 (4 cores): best / mean (density) | packer constructive (1 core): best / mean (density) | valid |
|---|---|---|---|---|---|---|---|---|
| STOYAN_2005_EX1 | 12×10 | 7 | 16.42 / 16.81 (48.2%) | 16.00 / 16.00 (49.5%) | 16.06 / 16.88 (49.3%) | 16.20 / 16.31 (48.9%) | 17.80 / 17.91 (44.5%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2005_EX2 | 15×14 | 12 | 18.38 / 19.06 (44.4%) | 16.00 / 16.00 (51.0%) | 18.48 / 18.80 (44.1%) | 17.72 / 17.89 (46.0%) | 19.85 / 20.04 (41.1%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2005_EX3 | 15×16 | 25 | 30.20 / 31.19 (44.1%) | 23.74 / 23.87 (56.0%) | 29.26 / 29.73 (45.5%) | 28.51 / 28.83 (46.7%) | 33.89 / 34.46 (39.2%) | 5/5 3/3 5/5 3/3 3/3 |
| EGEBLAD_2009_MERGED1 | 14.9995×14.9995 | 15 | 18.43 / 18.82 (40.7%) | 16.00 / 16.00 (46.9%) | 17.10 / 17.76 (43.9%) | 16.81 / 17.25 (44.6%) | 18.34 / 18.68 (40.9%) | 5/5 3/3 5/5 3/3 3/3 |
| EGEBLAD_2009_MERGED2 | 18.8982×18.8982 | 30 | 22.44 / 23.22 (42.1%) | 16.61 / 17.38 (56.9%) | 21.75 / 22.07 (43.5%) | 21.38 / 21.73 (44.2%) | 24.09 / 24.32 (39.2%) | 5/5 3/3 5/5 3/3 3/3 |
| EGEBLAD_2009_MERGED3 | 21.633×21.633 | 45 | 25.85 / 26.47 (41.8%) | 20.01 / 20.67 (54.1%) | 25.13 / 25.35 (43.0%) | 25.01 / 25.03 (43.3%) | 26.79 / 26.79 (40.4%) | 5/5 3/3 5/5 3/3 3/3 |
| EGEBLAD_2009_MERGED4 | 23.8102×23.8102 | 60 | 30.00 / 30.00 (39.7%) | 22.00 / 22.31 (54.1%) | 30.00 / 30.00 (39.7%) | 30.00 / 30.00 (39.7%) | 30.00 / 30.00 (39.7%) | 5/5 3/3 5/5 3/3 3/3 |
| EGEBLAD_2009_MERGED5 | 25.6488×25.6488 | 75 | 38.00 / 38.53 (33.7%) | 24.00 / 24.51 (53.4%) | 34.00 / 36.94 (37.7%) | 35.68 / 36.01 (35.9%) | 39.59 / 40.40 (32.4%) | 5/5 3/3 5/5 3/3 3/3 |
| LIU_2015_EX1 | 20×20 | 36 | 34.46 / 35.21 (28.5%) | 22.00 / 23.00 (44.7%) | 32.94 / 34.17 (29.8%) | 30.99 / 31.53 (31.7%) | 35.34 / 36.43 (27.8%) | 5/5 3/3 5/5 3/3 3/3 |
| LAMAS_2022_CHESS | 50×50 | 32 | 156.66 / 158.63 (24.4%) | 111.45 / 114.22 (34.3%) | 155.95 / 159.08 (24.5%) | 152.53 / 153.72 (25.1%) | 148.10 / 151.24 (25.8%) | 5/5 3/3 5/5 3/3 3/3 |
| LAMAS_2022_ENGINE | 300×300 | 97 | — / — (—%) | 131.70 / 132.02 (22.5%) | — / — (—%) | — / — (—%) | — / — (—%) | 0/3 2/3 0/0 0/0 0/3 |
| STOYAN_2004_EX1 | 45×45 | 80 | 64.67 / 64.84 (37.8%) | 44.01 / 44.27 (55.5%) | 62.53 / 64.12 (39.1%) | 63.04 / 63.44 (38.8%) | 63.66 / 64.15 (38.4%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2004_EX2 | 35×30 | 20 | 33.24 / 34.13 (23.2%) | 24.11 / 24.49 (31.9%) | 33.20 / 35.15 (23.2%) | 32.08 / 32.33 (24.0%) | 30.73 / 31.17 (25.1%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2004_EX3 | 35×30 | 30 | 52.14 / 52.32 (22.2%) | 36.00 / 36.36 (32.1%) | 51.28 / 51.89 (22.5%) | 50.25 / 50.81 (23.0%) | 46.51 / 47.14 (24.8%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2004_EX4 | 35×30 | 40 | 68.87 / 71.67 (22.4%) | 46.03 / 48.27 (33.5%) | 68.87 / 71.76 (22.4%) | 70.39 / 71.41 (21.9%) | 61.73 / 63.28 (25.0%) | 5/5 3/3 5/5 3/3 3/3 |
| STOYAN_2004_EX5 | 35×30 | 50 | 85.57 / 87.97 (22.5%) | 56.05 / 58.42 (34.4%) | 86.66 / 87.50 (22.2%) | 82.70 / 84.47 (23.3%) | 79.80 / 80.96 (24.1%) | 5/5 3/3 5/5 3/3 3/3 |

### Best height reached by time (mean over valid seeds)

| Instance | packer @60s | packer @300s | packer @600s | sparrow @60s | sparrow @300s | sparrow @600s | packer-tuned @60s | packer-tuned @300s | packer-tuned @600s | packer-par4 @60s | packer-par4 @300s | packer-par4 @600s | packer-constructive @60s | packer-constructive @300s | packer-constructive @600s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| STOYAN_2005_EX1 | 17.85 | 17.11 | 16.81 | 16.05 | 16.00 | 16.00 | 17.93 | 17.04 | 16.88 | 17.23 | 16.41 | 16.31 | 19.39 | 18.27 | 17.91 |
| STOYAN_2005_EX2 | 20.57 | 19.16 | 19.06 | 16.00 | 16.00 | 16.00 | 20.16 | 19.06 | 18.80 | 19.19 | 18.08 | 17.89 | 20.71 | 20.19 | 20.04 |
| STOYAN_2005_EX3 | 33.10 | 31.71 | 31.19 | 24.96 | 24.13 | 23.87 | 32.45 | 30.27 | 29.73 | 31.18 | 29.52 | 28.83 | 35.20 | 34.80 | 34.46 |
| EGEBLAD_2009_MERGED1 | 20.32 | 19.11 | 18.82 | 16.00 | 16.00 | 16.00 | 19.40 | 17.96 | 17.76 | 18.26 | 17.64 | 17.25 | 20.08 | 19.22 | 18.68 |
| EGEBLAD_2009_MERGED2 | 24.66 | 23.28 | 23.22 | 19.42 | 17.88 | 17.38 | 23.38 | 22.39 | 22.07 | 22.38 | 21.89 | 21.73 | 25.76 | 24.61 | 24.32 |
| EGEBLAD_2009_MERGED3 | 28.00 | 26.69 | 26.47 | 22.05 | 20.90 | 20.67 | 26.60 | 25.59 | 25.35 | 25.68 | 25.03 | 25.03 | 28.00 | 26.96 | 26.79 |
| EGEBLAD_2009_MERGED4 | 35.74 | 32.57 | 30.00 | 25.62 | 23.41 | 22.31 | 35.74 | 32.19 | 30.00 | 35.61 | 31.79 | 30.00 | 35.50 | 32.76 | 30.00 |
| EGEBLAD_2009_MERGED5 | 210.78 | 42.52 | 38.53 | 27.97 | 25.09 | 24.51 | 105.96 | 41.58 | 36.94 | 89.13 | 37.59 | 36.01 | 141.65 | 58.39 | 40.40 |
| LIU_2015_EX1 | 38.31 | 35.84 | 35.21 | 24.74 | 23.80 | 23.00 | 36.41 | 34.94 | 34.17 | 34.78 | 32.35 | 31.53 | 39.24 | 37.28 | 36.43 |
| LAMAS_2022_CHESS | 172.44 | 162.81 | 158.63 | 126.36 | 116.43 | 114.22 | 170.70 | 163.04 | 159.08 | 164.94 | 155.31 | 153.72 | 174.18 | 152.20 | 151.24 |
| LAMAS_2022_ENGINE | — | — | — | 822.29 | 138.83 | 132.02 | — | — | — | — | — | — | — | — | — |
| STOYAN_2004_EX1 | 71.00 | 68.75 | 64.84 | 49.67 | 45.16 | 44.27 | 70.29 | 65.64 | 64.12 | 70.11 | 64.62 | 63.44 | 71.00 | 66.80 | 64.15 |
| STOYAN_2004_EX2 | 36.97 | 34.61 | 34.13 | 26.29 | 25.01 | 24.49 | 37.01 | 35.58 | 35.15 | 34.29 | 32.63 | 32.33 | 33.30 | 31.37 | 31.17 |
| STOYAN_2004_EX3 | 55.86 | 53.01 | 52.32 | 39.32 | 37.31 | 36.36 | 56.43 | 52.42 | 51.89 | 55.14 | 51.28 | 50.81 | 51.10 | 47.69 | 47.14 |
| STOYAN_2004_EX4 | 76.35 | 72.36 | 71.67 | 52.08 | 49.38 | 48.28 | 76.35 | 72.55 | 71.76 | 74.85 | 72.71 | 71.41 | 71.13 | 64.22 | 63.28 |
| STOYAN_2004_EX5 | 93.00 | 88.66 | 87.97 | 69.56 | 60.99 | 58.42 | 92.07 | 88.11 | 87.50 | 89.10 | 86.23 | 84.47 | 86.48 | 81.81 | 80.96 |

### How much taller than sparrow-3d (best height / sparrow-3d best height − 1)

| Instance | packer (1 core) | packer, T0 0.15 (1 core) | packer, T0 0.15 (4 cores) | packer constructive (1 core) |
|---|---|---|---|---|
| STOYAN_2005_EX1 | +3% | +0% | +1% | +11% |
| STOYAN_2005_EX2 | +15% | +16% | +11% | +24% |
| STOYAN_2005_EX3 | +27% | +23% | +20% | +43% |
| EGEBLAD_2009_MERGED1 | +15% | +7% | +5% | +15% |
| EGEBLAD_2009_MERGED2 | +35% | +31% | +29% | +45% |
| EGEBLAD_2009_MERGED3 | +29% | +26% | +25% | +34% |
| EGEBLAD_2009_MERGED4 | +36% | +36% | +36% | +36% |
| EGEBLAD_2009_MERGED5 | +58% | +42% | +49% | +65% |
| LIU_2015_EX1 | +57% | +50% | +41% | +61% |
| LAMAS_2022_CHESS | +41% | +40% | +37% | +33% |
| LAMAS_2022_ENGINE | — | — | — | — |
| STOYAN_2004_EX1 | +47% | +42% | +43% | +45% |
| STOYAN_2004_EX2 | +38% | +38% | +33% | +27% |
| STOYAN_2004_EX3 | +45% | +42% | +40% | +29% |
| STOYAN_2004_EX4 | +50% | +50% | +53% | +34% |
| STOYAN_2004_EX5 | +53% | +55% | +48% | +42% |
| **geometric mean** | **+36%** | **+32%** | **+30%** | **+36%** |

### Published sparrow-3d (Apple M5, 15 seeds, best / mean at 10 min) and literature

| Instance | literature fixed | sparrow fixed (pub.) | literature rot. | sparrow rot. (pub.) |
|---|---|---|---|---|
| STOYAN_2005_EX1 | 17.51 | 17.46 / 17.46 | 16.00 | 16.00 / 16.00 |
| STOYAN_2005_EX2 | 19.01 | 19.00 / 19.00 | 16.00 | 16.00 / 16.00 |
| STOYAN_2005_EX3 | 28.83 | 26.87 / 27.52 | 24.91 | 22.73 / 23.06 |
| EGEBLAD_2009_MERGED1 | 16.99 | 16.16 / 16.55 | 16.00 | 16.00 / 16.00 |
| EGEBLAD_2009_MERGED2 | 21.97 | 20.38 / 20.97 | 19.81 | 16.01 / 17.00 |
| EGEBLAD_2009_MERGED3 | 24.04 | 22.00 / 22.00 | 25.19 | 20.00 / 20.07 |
| EGEBLAD_2009_MERGED4 | 26.47 | 23.01 / 23.84 | 30.41 | 21.00 / 21.97 |
| EGEBLAD_2009_MERGED5 | 29.24 | 24.64 / 26.14 | 38.31 | 23.01 / 23.86 |
| LIU_2015_EX1 | 34.13 | 30.15 / 30.55 | 34.13 | 22.00 / 22.74 |
| LAMAS_2022_CHESS | 131.00 | 127.91 / 131.36 | — | 99.45 / 103.81 |
| LAMAS_2022_ENGINE | — | 132.33 / 149.59 | — | 116.64 / 125.74 |
| STOYAN_2004_EX1 | 56.01 | 50.37 / 51.54 | — | — / — |
| STOYAN_2004_EX2 | 28.47 | 29.00 / 29.00 | 31.00 | 23.82 / 23.88 |
| STOYAN_2004_EX3 | 41.30 | 38.67 / 40.07 | 46.00 | 34.00 / 34.98 |
| STOYAN_2004_EX4 | 54.83 | 52.00 / 54.21 | 59.00 | 43.04 / 45.91 |
| STOYAN_2004_EX5 | 72.33 | 65.10 / 68.02 | 73.60 | 54.43 / 57.79 |

![strip density](strip-density.png)

![strip anytime](strip-anytime.png)

### Layouts

The best valid layout of each solver, at the same scale within an instance. Top: perspective view. Bottom: front view along Y. Images from `harness/render.py`.

![strip STOYAN_2005_EX1](layouts/strip/STOYAN_2005_EX1.png)

![strip STOYAN_2005_EX2](layouts/strip/STOYAN_2005_EX2.png)

![strip STOYAN_2005_EX3](layouts/strip/STOYAN_2005_EX3.png)

![strip EGEBLAD_2009_MERGED1](layouts/strip/EGEBLAD_2009_MERGED1.png)

![strip EGEBLAD_2009_MERGED2](layouts/strip/EGEBLAD_2009_MERGED2.png)

![strip EGEBLAD_2009_MERGED3](layouts/strip/EGEBLAD_2009_MERGED3.png)

![strip EGEBLAD_2009_MERGED4](layouts/strip/EGEBLAD_2009_MERGED4.png)

![strip EGEBLAD_2009_MERGED5](layouts/strip/EGEBLAD_2009_MERGED5.png)

![strip LIU_2015_EX1](layouts/strip/LIU_2015_EX1.png)

![strip LAMAS_2022_CHESS](layouts/strip/LAMAS_2022_CHESS.png)

![strip LAMAS_2022_ENGINE](layouts/strip/LAMAS_2022_ENGINE.png)

![strip STOYAN_2004_EX1](layouts/strip/STOYAN_2004_EX1.png)

![strip STOYAN_2004_EX2](layouts/strip/STOYAN_2004_EX2.png)

![strip STOYAN_2004_EX3](layouts/strip/STOYAN_2004_EX3.png)

![strip STOYAN_2004_EX4](layouts/strip/STOYAN_2004_EX4.png)

![strip STOYAN_2004_EX5](layouts/strip/STOYAN_2004_EX5.png)

## Annealing schedule screen

How often one packer run fits the target height (1.02 × packer's best 10-minute height) within 90 s. Score = success rate averaged over the five instances. `release` is the published binary, `default` the tunable build at the release values; every other row changes the listed knob(s) from `default`. Setup and reading in `METHODOLOGY.md` §7.1; rounds 2 and 3 use fresh seeds.

### Round 1

| Setting | T0 | T_END | phase per item | score | EGEBLAD_2009_MERGED3 | LAMAS_2022_CHESS | LIU_2015_EX1 | STOYAN_2004_EX4 | STOYAN_2005_EX3 | mean time to fit |
|---|---|---|---|---|---|---|---|---|---|---|
| t0-0.15 | 0.15 | 0.001 | 500 | 0.60 | 10/10 | 4/10 | 6/10 | 3/10 | 7/10 | 24 s |
| phase-100 | 0.5 | 0.001 | 100 | 0.48 | 10/10 | 1/10 | 6/10 | 2/10 | 5/10 | 35 s |
| tend-0.0001 | 0.5 | 0.0001 | 500 | 0.44 | 4/10 | 2/10 | 7/10 | 3/10 | 6/10 | 42 s |
| phase-8000 | 0.5 | 0.001 | 8000 | 0.38 | 0/10 | 0/10 | 7/10 | 2/10 | 10/10 | 44 s |
| release | 0.5 | 0.001 | 500 | 0.32 | 2/10 | 4/10 | 6/10 | 3/10 | 1/10 | 46 s |
| phase-2000 | 0.5 | 0.001 | 2000 | 0.32 | 0/10 | 4/10 | 9/10 | 0/10 | 3/10 | 48 s |
| default | 0.5 | 0.001 | 500 | 0.30 | 1/10 | 2/10 | 7/10 | 4/10 | 1/10 | 57 s |
| tend-0.01 | 0.5 | 0.01 | 500 | 0.18 | 4/10 | 1/10 | 3/10 | 0/10 | 1/10 | 63 s |
| t0-1.5 | 1.5 | 0.001 | 500 | 0.08 | 0/10 | 4/10 | 0/10 | 0/10 | 0/10 | 34 s |
| t0-5 | 5 | 0.001 | 500 | 0.04 | 0/10 | 2/10 | 0/10 | 0/10 | 0/10 | 45 s |

### Round 2

| Setting | T0 | T_END | phase per item | score | EGEBLAD_2009_MERGED3 | LAMAS_2022_CHESS | LIU_2015_EX1 | STOYAN_2004_EX4 | STOYAN_2005_EX3 | mean time to fit |
|---|---|---|---|---|---|---|---|---|---|---|
| t0-0.15 | 0.15 | 0.001 | 500 | 0.56 | 19/20 | 2/20 | 18/20 | 4/20 | 13/20 | 31 s |
| t0-0.15_tend-0.0001_phase-100 | 0.15 | 0.0001 | 100 | 0.48 | 18/20 | 9/20 | 10/20 | 1/20 | 10/20 | 34 s |
| phase-100 | 0.5 | 0.001 | 100 | 0.45 | 15/20 | 1/20 | 12/20 | 8/20 | 9/20 | 39 s |
| default | 0.5 | 0.001 | 500 | 0.32 | 5/20 | 8/20 | 13/20 | 5/20 | 1/20 | 53 s |

### Round 3

| Setting | T0 | T_END | phase per item | score | EGEBLAD_2009_MERGED3 | LAMAS_2022_CHESS | LIU_2015_EX1 | STOYAN_2004_EX4 | STOYAN_2005_EX3 | mean time to fit |
|---|---|---|---|---|---|---|---|---|---|---|
| t0-0.25 | 0.25 | 0.001 | 500 | 0.59 | 20/20 | 4/20 | 13/20 | 6/20 | 16/20 | 32 s |
| t0-0.1 | 0.1 | 0.001 | 500 | 0.55 | 19/20 | 4/20 | 13/20 | 3/20 | 16/20 | 42 s |
| t0-0.15 | 0.15 | 0.001 | 500 | 0.53 | 19/20 | 5/20 | 15/20 | 0/20 | 14/20 | 34 s |
| t0-0.03 | 0.03 | 0.001 | 500 | 0.52 | 20/20 | 4/20 | 12/20 | 0/20 | 16/20 | 34 s |
| t0-0.06 | 0.06 | 0.001 | 500 | 0.52 | 18/20 | 6/20 | 13/20 | 1/20 | 14/20 | 34 s |
| default | 0.5 | 0.001 | 500 | 0.21 | 2/20 | 2/20 | 8/20 | 6/20 | 3/20 | 47 s |

![schedule screen](tune-screen.png)

## Sixty-minute runs

packer with the selected schedule (`T0` 0.15) for 60 minutes, two seeds per instance, on Kaggle with the budget scaled by the measured speed ratio (1.1) and times reported in local-equivalent minutes (§7.4–7.5). The 10-minute columns come from the strip suite on the local machine. Heights at 10 and 30 minutes are read from the 60-minute trace; those runs use 120 s probes from the start, so they are not 10-minute runs.

| Instance | sparrow-3d 10 min best | packer 10 min best | packer T0 0.15 10 min best | packer 4 cores 10 min best | 60-min run @10 / @30 / @60 min (mean) | 60-min run best | best 60 min / sparrow-3d best |
|---|---|---|---|---|---|---|---|
| STOYAN_2005_EX3 | 23.74 | 30.20 | 29.26 | 28.51 | 29.72 / 29.15 / 28.86 | 28.32 | +19% |
| EGEBLAD_2009_MERGED3 | 20.01 | 25.85 | 25.13 | 25.01 | 25.20 / 25.07 / 25.04 | 25.03 | +25% |
| EGEBLAD_2009_MERGED5 | 24.00 | 38.00 | 34.00 | 35.68 | 36.77 / 32.01 / 32.01 | 32.00 | +33% |
| LIU_2015_EX1 | 22.00 | 34.46 | 32.94 | 30.99 | 34.36 / 32.71 / 31.61 | 31.35 | +43% |
| LAMAS_2022_CHESS | 111.45 | 156.66 | 155.95 | 152.53 | 154.11 / 151.80 / 147.64 | 147.23 | +32% |
| STOYAN_2004_EX2 | 24.11 | 33.24 | 33.20 | 32.08 | 34.42 / 34.42 / 33.80 | 33.03 | +37% |
| STOYAN_2004_EX4 | 46.03 | 68.87 | 68.87 | 70.39 | 70.45 / 70.25 / 69.46 | 68.01 | +48% |
| STOYAN_2004_EX5 | 56.05 | 85.57 | 86.66 | 82.70 | 87.92 / 84.88 / 84.88 | 84.25 | +50% |

![sixty-minute runs](long-anytime.png)

## Engine rerun (probes grow until the first fit)

Best and mean height over seeds, and the density of the best layout (part volume / (W × L × height)). `valid` counts the runs whose final layout passed the independent check (§6 of `METHODOLOGY.md`).

| Instance | W×L | items | packer (1 core): best / mean (density) | valid |
|---|---|---|---|---|
| LAMAS_2022_ENGINE | 300×300 | 97 | — / — (—%) | 0/3 |

## Print suite, gap 0

Best and mean height over seeds, and the density of the best layout (part volume / (W × L × height)). `valid` counts the runs whose final layout passed the independent check (§6 of `METHODOLOGY.md`).

| Instance | W×L | items | packer (1 core): best / mean (density) | sparrow-3d (4 threads): best / mean (density) | PreForm: best / mean (density) | valid |
|---|---|---|---|---|---|---|
| FUSE_CHESS_2SETS | 165×165 | 64 | 32.66 / 32.96 (21.5%) | 25.84 / 26.05 (27.2%) | 32.72 / 32.72 (21.5%) | 3/3 3/3 3/3 |
| FUSE_CHESS_6SETS | 165×165 | 192 | 417.56 / 669.39 (5.0%) | 62.39 / 62.96 (33.8%) | 89.40 / 89.42 (23.6%) | 3/3 3/3 3/3 |
| FUSE_FIGURINES | 165×165 | 24 | 129.33 / 133.26 (23.7%) | 103.25 / 103.62 (29.7%) | 127.86 / 128.93 (24.0%) | 3/3 3/3 3/3 |
| FUSEX1_ENGINE | 330×330 | 97 | 1775.56 / 3414.67 (1.4%) | 104.69 / 108.11 (23.4%) | 116.94 / 116.94 (21.0%) | 3/3 3/3 1/3 |

### Best height reached by time (mean over valid seeds)

| Instance | packer @10s | packer @60s | packer @600s | sparrow @10s | sparrow @60s | sparrow @600s | preform @10s | preform @60s | preform @600s |
|---|---|---|---|---|---|---|---|---|---|
| FUSE_CHESS_2SETS | — | 35.59 | 32.96 | 53.56 | 26.88 | 26.05 | — | — | — |
| FUSE_CHESS_6SETS | — | 5528.38 | 669.39 | 1307.72 | 101.96 | 62.96 | — | — | — |
| FUSE_FIGURINES | 181.53 | 147.86 | 133.26 | 423.10 | 141.01 | 103.62 | — | — | — |
| FUSEX1_ENGINE | — | — | 3414.67 | — | 806.47 | 108.11 | — | — | — |

![print-gap0](print-gap0-density.png)

### Layouts

The best valid layout of each solver, at the same scale within an instance. Top: perspective view. Bottom: front view along Y. Images from `harness/render.py`.

![print-gap0 FUSE_CHESS_2SETS](layouts/print-gap0/FUSE_CHESS_2SETS.png)

![print-gap0 FUSE_CHESS_6SETS](layouts/print-gap0/FUSE_CHESS_6SETS.png)

![print-gap0 FUSE_FIGURINES](layouts/print-gap0/FUSE_FIGURINES.png)

![print-gap0 FUSEX1_ENGINE](layouts/print-gap0/FUSEX1_ENGINE.png)

## Print suite, 2 mm spacing

Best and mean height over seeds, and the density of the best layout (part volume / (W × L × height)). `valid` counts the runs whose final layout passed the independent check (§6 of `METHODOLOGY.md`).

| Instance | W×L | items | packer (1 core): best / mean (density) | PreForm: best / mean (density) | valid |
|---|---|---|---|---|---|
| FUSE_CHESS_2SETS | 165×165 | 64 | 39.56 / 40.94 (17.8%) | 37.71 / 37.72 (18.6%) | 3/3 3/3 |
| FUSE_CHESS_6SETS | 165×165 | 192 | 481.97 / 498.81 (4.4%) | 104.32 / 104.36 (20.2%) | 3/3 3/3 |
| FUSE_FIGURINES | 165×165 | 24 | 153.16 / 155.05 (20.0%) | 137.51 / 137.96 (22.3%) | 3/3 2/3 |
| FUSEX1_ENGINE | 330×330 | 97 | 1552.50 / 2681.15 (1.6%) | 116.93 / 116.93 (21.0%) | 3/3 1/3 |

### Best height reached by time (mean over valid seeds)

| Instance | packer @10s | packer @60s | packer @600s | preform @10s | preform @60s | preform @600s |
|---|---|---|---|---|---|---|
| FUSE_CHESS_2SETS | — | 48.44 | 40.94 | — | — | — |
| FUSE_CHESS_6SETS | — | 4157.93 | 498.81 | — | — | — |
| FUSE_FIGURINES | 199.03 | 170.64 | 155.05 | — | — | — |
| FUSEX1_ENGINE | — | — | 2681.15 | — | — | — |

![print-gap2](print-gap2-density.png)

### Layouts

The best valid layout of each solver, at the same scale within an instance. Top: perspective view. Bottom: front view along Y. Images from `harness/render.py`.

![print-gap2 FUSE_CHESS_2SETS](layouts/print-gap2/FUSE_CHESS_2SETS.png)

![print-gap2 FUSE_CHESS_6SETS](layouts/print-gap2/FUSE_CHESS_6SETS.png)

![print-gap2 FUSE_FIGURINES](layouts/print-gap2/FUSE_FIGURINES.png)

![print-gap2 FUSEX1_ENGINE](layouts/print-gap2/FUSEX1_ENGINE.png)

## Box suite (smallest bounding box)

| Instance | items | packer (1 core): best / mean box volume (density) | pack3d (1 core): best / mean box volume (density) | valid |
|---|---|---|---|---|
| STOYAN_2005_EX3 | 25 | 7476.6 / 7560.7 (42.7%) | 34471.5 / 34780.1 (9.3%) | 3/3 3/3 |
| EGEBLAD_2009_MERGED1 | 15 | 3986.9 / 4025.1 (42.3%) | 15734.0 / 15892.3 (10.7%) | 3/3 3/3 |
| EGEBLAD_2009_MERGED3 | 45 | 12215.2 / 12215.2 (41.4%) | 60509.7 / 61331.9 (8.4%) | 3/3 3/3 |
| LIU_2015_EX1 | 36 | 13438.0 / 13657.0 (29.3%) | 65394.7 / 65808.5 (6.0%) | 3/3 3/3 |
| LAMAS_2022_CHESS | 32 | 378271.3 / 381896.7 (25.3%) | 584507.1 / 590500.0 (16.4%) | 3/3 3/3 |
| STOYAN_2004_EX2 | 20 | 34082.1 / 34972.4 (23.7%) | 95720.2 / 100538.1 (8.4%) | 3/3 3/3 |
| STOYAN_2004_EX4 | 40 | 71354.0 / 72440.0 (22.7%) | 230903.1 / 231966.0 (7.0%) | 3/3 3/3 |
| FUSE_FIGURINES | 24 | 3446789.1 / 3560880.8 (24.2%) | 4025029.7 / 4045510.5 (20.8%) | 3/3 3/3 |

![box density](box-density.png)

### Layouts

The best valid layout of each solver, at the same scale within an instance. Top: perspective view. Bottom: front view along Y. Images from `harness/render.py`.

![box STOYAN_2005_EX3](layouts/box/STOYAN_2005_EX3.png)

![box EGEBLAD_2009_MERGED1](layouts/box/EGEBLAD_2009_MERGED1.png)

![box EGEBLAD_2009_MERGED3](layouts/box/EGEBLAD_2009_MERGED3.png)

![box LIU_2015_EX1](layouts/box/LIU_2015_EX1.png)

![box LAMAS_2022_CHESS](layouts/box/LAMAS_2022_CHESS.png)

![box STOYAN_2004_EX2](layouts/box/STOYAN_2004_EX2.png)

![box STOYAN_2004_EX4](layouts/box/STOYAN_2004_EX4.png)

![box FUSE_FIGURINES](layouts/box/FUSE_FIGURINES.png)

