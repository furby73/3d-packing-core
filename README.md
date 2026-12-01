# 3D Packing Solver

Pack OBJ meshes into as few containers as possible, with a configurable minimum
surface distance between parts. Every container has the requested maximum width,
length and height. Parts may rotate and translate; their geometry is never scaled,
inflated or simplified.

Select the search with `--algorithm` (also available in Blender).

- `anneal` (default) starts from the greedy layout and runs one search. For fixed
  bins, all greedy bins stay available throughout the run. A move can empty or
  reopen a bin. Both objectives use the same temperature, collision penalty and
  two equally likely moves. A nudge keeps the orientation and moves along one
  random axis by up to the part’s extent, favoring short distances. A reinsertion
  within a bin holds X or Y fixed and looks for the lowest fitting space. In
  open-height mode its ceiling is the previous top of the part. A transfer to
  another bin uses the greedy placement routine across that bin’s available
  space and prepared orientations, with the proposed pose as a fallback.
  The walk favors the highest part for height, or the highest part among the
  least populated occupied bins for bin count. It also prioritizes conflicting
  parts. After 12 iterations per part without an improved feasible layout, it
  resumes from the best layout at the current temperature.
- `constructive`: randomized insertion with bounded backtracking. Each prefix
  satisfies all constraints. It varies insertion order, tries wall/face coordinates
  and nearby jittered positions, and searches both axis and free rotations. On a
  dead end it undoes up to three insertions (at most 32 backtracks per restart),
  then starts a new order. It has no temperature or overlap-acceptance rule.

A shelf layout supplies a feasible fallback. The greedy initializer makes one
pass, placing parts into empty cuboids in descending order of bounding-box volume.
For fixed bins, constructive search tries one bin, then two, up to the greedy
count, sharing its time among the smaller targets. Annealing uses the whole
remaining budget to minimize the occupied bin count. Both return a validated
feasible placement. The search budget limits what can be inferred about optimality.

## Build and test

Requires CMake 3.14+, a C++17 compiler, Git and, for the CLI and extension-protocol
tests, Python 3. CMake downloads tinyobjloader on the first build.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release -j
ctest --test-dir build -C Release --output-on-failure
```

On Linux/macOS the executable is `build/packer`. With Visual Studio it is
`build/Release/packer.exe`.

## Fixed-size packing

```sh
./build/packer --width 200 --length 200 --height 150 --gap 2 \
    -t 30 -o packed.obj model-a.obj model-b.obj model-b.obj
```

- `--width` / `-w`: X dimension of each container, required and positive.
- `--length` / `-l`: Y dimension, required and positive.
- `--height` / `-H`: Z dimension, required and positive. `-h` remains help.
- `--gap` / `-g`: minimum distance between part surfaces, nonnegative; default 0.
- `-t`: improvement budget in seconds; default 60. Loading, orientation preparation,
  final validation and output are additional. A single geometry query may finish
  after the budget expires.
- `--algorithm`: `anneal` (default) or `constructive`.
- `--start-temperature` sets the initial annealing temperature for either objective.
  The default is 0.025 times the characteristic part size. Set the final temperature
  with `--end-temperature`. It defaults to the smaller of the requested start and
  the default start divided by 20 times the part count.
- Both objectives use geometric cooling over the full annealing budget by default.
  `--cooling reciprocal` interpolates inverse temperature instead. Both schedules
  accept improvements and ties throughout, and accept a score increase of Δ
  with probability `exp(-Δ/T)`.
- `--rotations`: `free` (default) or `orthogonal` (the 24 right-angle orientations), for either objective.
- `--seed`: unsigned 32-bit random seed; default 42. Wall-clock scheduling means the
  same seed does not guarantee identical results on different runs or machines.
- `-o`: combined preview OBJ, default `output.obj` unless `-m` is given.
- `-m`: optional text file with one row-major 3x4 display transform per input.
- `--manifest`: JSON output path; default `<transforms-file>.json` when `-m` is used,
  otherwise `<output-obj>.json`.
- `-h` / `--help` and `-v` / `--version`: help and version.

All sizes use the OBJ coordinate units. For models expressed in millimetres, the
example requests a 200 x 200 x 150 mm container and 2 mm between parts. The gap is
between **surfaces**, not centres or bounding boxes. There is no additional wall
clearance: each part must lie inside `[0,width] x [0,length] x [0,height]`.

At zero gap, face contact between solid bounding boxes is permitted. Other ambiguous
surface contact is conservatively treated as a collision. Comparisons use double
precision with a relative tolerance of about 1e-9 of the part size. Solid containment
requires closed meshes; open meshes can be packed as surfaces, but their interior is
not well-defined. Degenerate triangles and empty meshes are rejected.

The initial fit search considers the 24 axis-aligned rotations, then samples free
rotations if necessary. Both search algorithms also try free rotations. Failure to find a fitting
orientation reports an error; it is not a mathematical proof that no orientation fits.
No colliding fallback is exported.

## Minimum-height packing

Use `--objective height` to place all parts in one box with a fixed XY footprint
and an open top. Omit `--height`. For a 210 × 220 mm base and 2 mm between parts:

```sh
./build/packer --objective height --algorithm anneal --width 210 --length 220 --gap 2 \
    -t 600 --seed 42 -m layout.txt model-a.obj model-b.obj
```

The height objective ranks feasible layouts by the highest transformed vertex. Its
annealing energy uses that maximum plus the mean height of the parts’ tops.
Each pair of parts that overlaps or violates the requested gap contributes one
conflict. The cost per conflict rises along a sigmoid from zero to the cube
root of the mean part bounding-box volume. A layout is
feasible only when the mesh collision check finds zero conflicting pairs.
Fixed-bin annealing uses the same conflict penalty. It ranks feasible layouts
by occupied bin count. Its geometric energy is the characteristic part size
times the sum of that count and the fraction of all parts in the least populated
occupied bin (zero at one bin). Moving a piece out of that bin improves the
score before the bin becomes empty. To reproduce a right-angle benchmark, pass
`--rotations orthogonal` explicitly.

Constructive search prioritizes low placements, backtracks, and uses part of its
budget to lower individual pieces. Both algorithms validate the final layout.
This geometry objective permits suspended parts.

In the JSON manifest, `objective` is `height`, `height` is the final occupied
height in input units, and `baseline_height` is the starting shelf height.
`used_fallback` records when the shelf height remains the best result above the
search lower bound. To run the constructive solver, replace
`--algorithm anneal` with `--algorithm constructive`.

## Output containers and transforms

For one container, `packed.obj` is in container-local coordinates. For multiple
containers, the solver writes:

- `packed.obj`: a preview of all containers arranged beside one another along X.
- `packed-bin-001.obj`, `packed-bin-002.obj`, etc.: individual container contents,
  each in its own local coordinates, suitable for importing separately into a slicer.
- `packed.obj.json`: container assignments and local transforms for all inputs.

The preview's offset is for display only and is not part of the individual print jobs.
Input meshes are never overwritten. A nonzero exit code indicates invalid input,
no fitting orientation, or an I/O failure; clients must check it before using outputs.

The JSON schema is version 1. It includes `width`, `length`, `height`, `gap`,
`bin_count`, `attempted_bin_counts`, `used_fallback`, `bins` and `placements`.
Additional diagnostics include `algorithm`, `baseline_bin_count`,
`baseline_timed_out`, `baseline_seconds`, `search_seconds`, `preparation_seconds`,
`iterations` and `restarts`. Search time includes baseline construction but excludes
orientation preparation, final validation and I/O. Iterations count annealing
proposals or constructive candidate checks; these are different work units.
For fixed bins, `attempted_bin_counts` records the greedy bin limit for a direct
annealing run or the successive bin limits for constructive attempts. If the
budget expires before a multi-bin annealing run can start, the list is empty
and `used_fallback` is true. Bin IDs and input indexes
are zero-based.
Each placement has `input_index`, `input`, `bin` and `matrix` (12 numbers, row-major
`[R | t]`), mapping an original input vertex to **bin-local** coordinates:

```text
local_vertex = R * original_vertex + t
preview_vertex = local_vertex + bins[bin].display_offset
```

`bins[].obj` is the absolute path of the corresponding local OBJ, or null when mesh
output is disabled. The `-m` text matrices already include the display offset and
retain one line per input in the original order. An OBJ client applies the matrix
to file coordinates. A Blender client that exported world-space coordinates
left-multiplies the original object world matrix by the display matrix.

## Clearance calculation

Clearance uses triangle-to-triangle distance on the original geometry, accelerated
by BVH distance bounds and early exit. It includes vertex-to-face and edge-to-edge
distances, surface intersections and connected-component containment checks. This
avoids an offset/remeshing stage and preserves concavities and small details. The
BVHs are built once and queried in relative local coordinates.

## Blender extension

Install the matching `mesh_packer` ZIP via **Edit > Preferences > Get Extensions >
Install from Disk**. In the 3D Viewport sidebar (`N`), open **Packing**:

1. Set **Width (X)**, **Length (Y)**, **Height (Z)** and **Part Gap**.
2. Choose the algorithm, set the improvement time budget and click **Pack All Meshes**.
3. Inspect the container outlines and packed models. Containers are displayed beside
   one another; each model's `mesh_packer_bin` property identifies its container
   (one-based). Outlines are empties in a new **Packing Containers** collection, so
   they are not included in subsequent packing runs.

The add-on exports evaluated meshes in world coordinates using Blender's scene
units, passes those same units to the solver, and applies only rigid transforms.
Original mesh data, parent relationships and modifiers remain in place. Progress is
shown in the status bar together with the current bin limit; Esc
cancels the background process. Ctrl+Z undoes the result.
A failed run does not apply placements. Moving or renaming an object while a job is
running causes its result to be rejected. Update the executable and add-on together;
old solvers do not support the required container arguments and output manifest.

Build a local installable ZIP:

```sh
python blender/build_extension.py --binary build/packer --version 0.1.0 \
    --platform linux-x64 --output-dir dist
```

Run the integration smoke test with an installed Blender executable:

```sh
blender --background --factory-startup --python-exit-code 1 \
    --python tests/blender_smoke.py -- /absolute/path/to/build/packer
```

## Downloaded-model benchmarks

See [benchmarks/README.md](benchmarks/README.md) for source attribution, normalization,
independent validation, reproduction commands and the measured comparison.
