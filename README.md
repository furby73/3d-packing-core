# 3D Packing Solver

Packs OBJ meshes into fixed-size containers (fewest containers) or onto a fixed base
(lowest height). Parts rotate and translate only; geometry is never scaled or simplified.
The required gap is a distance between part surfaces, checked on the original triangles.

## Algorithm

1. **Poses.** Each part gets the 24 right-angle rotations that fit; if none fits, one
   random free rotation.
2. **Greedy start.** Shelf packing (rows, then layers, then containers), then an
   empty-space greedy: largest parts first, each into the lowest free cuboid. The better
   of the two is the start.
3. **Search** (`--algorithm`):
   - `anneal` (default): simulated annealing that slides parts, re-poses them and drops
     them into empty space, possibly in another container. Overlaps are allowed while
     searching with a growing penalty; only feasible layouts are kept.
   - `constructive`: randomized insertion with bounded backtracking. Bins: tries 1, 2, …
     containers. Height: lowers the ceiling after each complete layout.

The result is the best feasible layout found in the time budget, not a proven optimum.

## Build and test

Needs CMake 3.14+, a C++17 compiler and, for the CLI tests, Python 3.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release -j
ctest --test-dir build -C Release --output-on-failure
```

## Usage

```sh
./build/packer --width 200 --length 200 --height 150 --gap 2 -t 30 -o packed.obj a.obj b.obj b.obj
./build/packer --objective height --width 210 --length 220 --gap 1 -t 60 -o packed.obj *.obj
```

| Option | |
|---|---|
| `-w`, `--width` / `-l`, `--length` | container X / Y |
| `-H`, `--height` | container Z (bins objective only) |
| `-g`, `--gap` | minimum surface distance between parts, default 0 |
| `-t` | search time in seconds, default 60 (loading and output are extra) |
| `--objective` | `bins` (default) or `height` |
| `--algorithm` | `anneal` (default) or `constructive` |
| `--rotations` | `free` (default) or `orthogonal` |
| `--seed` | random seed, default 42 |
| `--start-temperature`, `--end-temperature` | annealing temperatures; defaults scale with the parts |
| `-o` | preview OBJ; with several containers also `<name>-bin-001.obj`, … |
| `-m` | transforms file, one 12-value row per input |
| `--manifest` | JSON manifest, default `<output>.json` |

Sizes are in the OBJ's units. Parts may touch the walls. At zero gap, box faces may touch.
Closed meshes are also checked for one part inside another.

## Output

`packed.obj.json` (schema version 1) has `bin_count`, `bins` and one entry per input in
`placements` with `input_index`, `bin` and a row-major 3×4 `matrix` `[R | t]`:

```text
local = R * original_vertex + t
preview = local + bins[bin].display_offset
```

The `-m` rows already include the display offset. A nonzero exit code means invalid input,
no fitting orientation or an I/O error; nothing should be used in that case.

The [Blender add-on](https://github.com/furby73/3d-packing-extension) runs the release
binaries: the option names, the manifest and the `Prog: N%` lines are its interface.

## FDM tools

`tools/` has two Python helpers for filament printers (`pip install -r tools/requirements.txt`):

- `fdm_anneal.py recipe.json --plate W L H --gap G --output layout.json` keeps every part
  on the bed and picks orientations that need less support.
- `fdm_stack_refine.py recipe.json start.json out.json --size W L H` lowers the support
  needed by a stacked single-container layout.

A recipe is `[{"name": "body", "path": "body.stl", "copies": 1}]`; `"up_axes": [[0, 0, 1]]`
fixes which way a part may face up.

## Benchmarks

See [benchmarks/README.md](benchmarks/README.md).
