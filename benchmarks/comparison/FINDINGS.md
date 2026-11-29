# Findings

Results tables and layout images are in `results/report/RESULTS.md`. This file covers
what they mean and anything found along the way.

## Summary

Heights are the "strip" measure: every solver gets the same container footprint and
the lowest total height wins. "+30 %" means packer's layout is 30 % taller than
sparrow-3d's. Each solver's best seed is compared, as a geometric mean over instances.
packer had 5 seeds and sparrow-3d 3, which, if anything, favours packer.

- **sparrow-3d packs much tighter than packer.** Over the 15 ESICUP strip instances
  (10 minutes, engine excluded) packer's best layout is +36 % taller than sparrow-3d's.
  The gap runs from +3 % (Stoyan 2005 Ex1, 7 parts) to +58 % (Egeblad Merged5) and
  grows with the number and complexity of parts. The release binary is behind on
  every instance. The best of all packer variants is level with sparrow-3d only on Stoyan
  2005 Ex1 (16.06 against 16.00).
- **On the 97-part engine packer fails outright.** Its first greedy pass runs out of
  time and then starves the one-container attempt (see the section below). It found
  no single-container layout in the strip suite and ended at 1.5–5.4 m in the print
  suite, against about 0.11 m for sparrow-3d and PreForm.
- **Against PreForm, packer is level on small print jobs and fails on large ones.** It
  matches PreForm on 2 chess sets (64 parts) and the figurines (24) at gap 0, and is
  5–11 % taller with 2 mm spacing. On 6 chess sets (192 parts) it is 4.7× taller, on
  the engine 15×. Both are about 25 % taller than sparrow-3d on the small jobs.
  Several PreForm layouts overlap slightly or break the requested spacing (see the
  PreForm section below).
- **packer beats pack3d clearly on the smallest-box variant.** Its bounding box is
  smaller on all 8 instances: 1.2× on the figurines, 1.5× on the chess set and
  2.8–5× on the other ESICUP sets. pack3d
  packs each part's bounding box, so concave parts cannot nest.
- **A lower annealing temperature helps a single run but moves the final result
  little.** It doubles how often one run reaches a tight target (section below).
  Over a whole 10-minute run the best height improves by 2.5 % (better on 11 of 15
  instances).
- **Four cores help a little.** Four packer processes with the lower temperature beat one
  process with the lower temperature by 1.4 % on the best seed and 3.1 % on the mean (better on 14 of 15
  instances). At equal core counts sparrow-3d is still +30 % ahead.
- **Six times longer helps more, but nowhere near enough.** On the 8 instances given
  60 minutes, packer with the lower temperature closes from +40 % (10 minutes) to +36 % of sparrow-3d's
  10-minute result. Most of the gain comes in the first 30 minutes.
- **packer's constructive mode is as good as its annealer overall** (0 % difference in
  geometric mean). It wins on the larger Stoyan 2004 sets and the chess set and loses
  on the small ones.

Two handicaps should be kept in mind. sparrow-3d used 4 threads in every strip and print
run, while packer used one except in `packer-par4`. The tuned packer build is about 12 %
slower per step than the release binary (`METHODOLOGY.md` §7.1), so its gains are
understated slightly.

## packer v0.0.5 aborts at gap 0 on flat-faced parts

With `--gap 0`, packer sometimes exits with

```
Error: Internal error: output violates mesh clearance
```

within a fraction of a second, writing no result. During the gap-0 run
(`results/findings-gap0`, 120 s per instance, seed 0, the same height search as the main
runs) this happened in:

| Instance | packer runs | aborted |
|---|---|---|
| STOYAN_2004_EX3 | 14 | 2 |
| STOYAN_2004_EX4 | 324 | 320 |
| STOYAN_2004_EX5 | 234 | 233 |
| the other 13 instances | 9–19 each | 0 |

On EX4 and EX5 every container height below about 85 (EX4) aborts, so at gap 0 packer
cannot get below that height at all. Any positive gap avoids it (`1e-4` was enough);
the comparison therefore runs packer at a gap of `1e-5 × container width`, which has
no measurable effect on density.

Reproduce (inside `bench-runner`, from `data/normalized`):

```sh
packer -w 35 -l 30 -H 84 -g 0 -t 3 --seed 1 -m t.txt --manifest m.json <the 40 items of strip/STOYAN_2004_EX4.json>
```

Likely cause: the first-fit-decreasing baseline places parts face to face (its
candidate coordinates are other parts' box faces) and accepts them with `conflict()`
on the incrementally built `State` from `place()`. `validatePacking()` rebuilds the
state from the exported transforms with `makeState()` and calls the same `conflict()`
(`src/Packing.cpp:574–586`);
at gap 0 a rounding difference in the rebuilt boxes and matrices can turn exact face
contact into a reported overlap. The abort is visible as "Prog: 2% | Trying: 1 |
BestBins: 1" followed by the error: the greedy layout already fitted and was rejected
by validation. Two separate problems follow from it: zero-gap contact is classified
inconsistently, and a failed final validation throws away the whole run instead of
falling back to the last layout that passed.

Since gap 0 is the platform's default (`parameters.gap` in input schema v2), real jobs
with flat-faced CAD parts can hit this.

## PreForm's layouts are approximate

PreFormServer 3.65.1 auto-pack, checked against the exact meshes (`results/print-gap0`,
`results/print-gap2`, three seeds each):

- **Spacing 0:** both chess instances and the figurines are clean. The 97-part engine
  in the Fuse X1 chamber has real interpenetrations in 2 of 3 seeds: 0.46 mm
  (`compressor_mount` into `22RE_block_no_support`) and 0.27 mm (`head_ported` into
  `stand`) in seed 0, and 0.61 mm (`throttle_linkage` into `head_scaled`) in seed 2.
  PreForm's own `/interferences/` endpoint reports nothing for any of these runs.
- **Spacing 2 mm:** most layouts keep 2.1–2.9 mm between parts, more than asked, but 3
  of 12 come closer than requested: 0.92 mm (figurines, seed 0), 0.04 mm and 0.41 mm
  (engine, seeds 1 and 2).

Both point to PreForm packing against a coarse stand-in of each part (probably
voxels around a millimetre), not the triangles. It leaves margin where the stand-in
is conservative and lets thin features slip where it is not. The transforms are
reconstructed from PreForm's own boxes to within 0.005 mm (`orientation_convention`
in each `summary.json`), so these are not measurement errors. They are reported
separately from height: a PreForm height comes with "overlap-free: yes/no" and the
minimum distance actually achieved.

PreForm is fast: 3.4–14.9 s of packing per job (import of the meshes is separate and
took up to 7 minutes for the 2.2 M-triangle engine).

## sparrow-3d flags its own clean layouts as infeasible

sparrow-3d's separator decides a layout is overlap-free from its own collision metric,
then MeshCore's `isFeasible()` checks the result again in single precision. In 19 of
the first 42 strip runs the two disagreed: the separator reported "Found feasible
solution" and the final `isFeasible()` returned false (exit code 2 of the headless
runner). Checked independently, those layouts have no overlapping pairs and the worst
wall violation is 2e-6, which is float rounding of parts touching the container wall.
They are counted as valid. This is a quirk of the reference solver, not a weakness of
packer, but anyone rerunning sparrow-3d should not take its flag at face value.

## packer's built-in annealing temperature is too high

packer v0.0.5 starts every annealing phase at temperature 0.5. At that temperature a
move that adds one more overlapping pair is accepted about one time in seven, so much
of each phase is spent undoing damage. Three screening rounds on Kaggle, 1,500
single runs in total (`METHODOLOGY.md` §7.1, `results/tune/`), measured how often one
run fits a target 2 % below packer's best 10-minute height within 90 s:

- Any starting temperature from 0.03 to 0.25 roughly doubles the success rate:
  0.52–0.60, against 0.21–0.32 for the built-in 0.5, over three independent seed
  sets. Successful runs also fit about a third sooner (31–34 s mean against 47–57 s).
  Within 0.03–0.25 the differences are inside the noise, so the exact value hardly
  matters as long as it is well below 0.5.
- Higher temperatures make it much worse (1.5: 0.08, 5: 0.04).
- Phase length and end temperature matter less. Shorter phases (100 proposals per item
  instead of 500) help a little. Combining the best value of every knob was worse than
  lowering the start temperature alone.
- The gain depends on the instance. Egeblad Merged3 went from 2–5/20 to 18–20/20 and
  Stoyan 2005 Ex3 from 1–3/20 to 13–16/20. Stoyan 2004 Ex4 and the chess set did not
  improve, and some low values did worse there than the release (Ex4: 0/20 at 0.03
  and 0.15 against 6/20 in round 3).

This is a one-line change in `src/Packing.cpp:546` (`0.5` → `0.15` in the temperature
formula). The later runs use 0.15 through the patched build. The tables and the
chart are in the "Annealing schedule screen" section of `results/report/RESULTS.md`.

## packer gives the one-container attempt almost no time when its first pass runs out of time

packer v0.0.5 works in two stages (`src/Packing.cpp`, lines 338–386 and 420):

1. A greedy first pass places the parts one by one, largest first, and may use at most
   20 % of the time limit. When the time runs out, every part not yet placed gets a
   container of its own.
2. The annealer then tries one container, then two, and so on, up to the number the
   first pass used. The remaining time is shared out as it goes: the attempt at `k`
   containers gets `remaining / (first-pass containers − k)`.

If the first pass finishes, it usually needs two containers at the heights the harness
asks for, and the one-container attempt gets all the remaining time. If it runs out of
time, the container count is inflated by the parts it never reached, and the
one-container attempt, the only one that matters for a single print plate, gets a
small slice. Across the 10-minute strip probes (`results/strip/packer/*/probes.csv`):

| Instance | first pass ran out of time | containers after the first pass (median) | share of the remaining time for one container (median) |
|---|---|---|---|
| LAMAS_2022_ENGINE (97 parts) | 100 % | 85 | 1 % |
| EGEBLAD_2009_MERGED4 | 71 % | 18 | 6 % |
| STOYAN_2004_EX1 | 74 % | 12 | 9 % |
| EGEBLAD_2009_MERGED5 | 100 % | 8 | 14 % |
| LAMAS_2022_CHESS | 94 % | 4 | 33 % |
| the other 11 instances | 0–37 % | 2 | 100 % |

The print suite (`results/print-gap0` and `print-gap2`, packer probes of both) has the
same pattern:

| Instance | first pass ran out of time | containers after the first pass (median) | share for one container (median) | packer best height, gap 0 | sparrow-3d | PreForm |
|---|---|---|---|---|---|---|
| FUSE_CHESS_6SETS (192 parts) | 100 % | 111 | 1 % | 417.6 mm | 62.4 mm | 89.4 mm |
| FUSEX1_ENGINE (97 parts) | 100 % | 79 | 1 % | 1,775.6 mm | 104.7 mm | 116.9 mm |
| FUSE_CHESS_2SETS (64 parts) | 77 % | 8 | 14 % | 32.7 mm | 25.8 mm | 32.7 mm |
| FUSE_FIGURINES (24 parts) | 71 % | 3 | 50 % | 129.3 mm | 103.3 mm | 127.9 mm |

On the two large jobs packer is 4.7× and 15× taller than PreForm. On the two small
ones it matches PreForm.

The engine shows it most clearly. In 116 probes across the strip and print suites, the
first pass left 68–91 containers, and the one-container attempt ran a median of 4 s and
137 annealing steps, whatever the time limit was. Probes given 300–600 s ended after
75–96 s: one container failed after a few seconds, then two containers succeeded
almost immediately. A layout in two containers does not count, because the strip and
print variants need everything on one plate. So packer found no single-container layout
of the engine at all in the 10-minute strip runs, even with the probe length doubled
after every failure (`results/strip-growprobe`, 12 probes per seed, up to 600 s each).
On the slightly larger print plate (330 × 330 mm instead of 300 × 300 mm) it did find
one-plate layouts, first at the harness's starting height (1.05 × the sum of every
part's largest dimension, 5,365 mm), and ended at 1,553–5,365 mm. sparrow-3d reached
105–113 mm and PreForm 111–119 mm on the same 97 parts.

Possible fixes, not tested here: size the split from a lower bound instead of the
first pass's count (`ceil(total part volume / container volume)`), give the
one-container attempt a fixed large share (say half) of the remaining time, or let the
first pass finish placing every part into existing containers before opening new ones.
The same split applies in production, where a job may use several containers: when the
first pass runs out of time, every attempt at fewer containers is starved the same way.
