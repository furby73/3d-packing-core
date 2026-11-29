import argparse
import colorsys
import csv
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pyvista as pv
import trimesh
from PIL import Image, ImageDraw, ImageFont

from evaluate import DATA, LOADERS, instance_items, load_packer, load_sparrow
from report import LABELS

ROOT = Path(__file__).resolve().parent.parent
MAX_FACES = 6000


@lru_cache(maxsize=None)
def display_mesh(path):
    mesh = trimesh.load(str(path), force="mesh", process=False)
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if len(faces) > MAX_FACES:
        import fast_simplification
        vertices, faces = fast_simplification.simplify(vertices.astype(np.float32), faces.astype(np.int32),
                                                       target_reduction=1.0 - MAX_FACES / len(faces))
        vertices = vertices.astype(np.float64)
    return vertices, faces


def color_for(name, palette):
    if name not in palette:
        h = (len(palette) * 0.618033988749895) % 1.0
        palette[name] = colorsys.hsv_to_rgb(h, 0.55, 0.95)
    return palette[name]


def load_placements(run_dir, solver, instance_rel):
    if solver.startswith("sparrow"):
        instance, _ = instance_items(instance_rel)
        return load_sparrow(run_dir, instance)
    if solver.startswith("packer"):
        return load_packer(run_dir)
    return LOADERS[solver](run_dir)


def render_layout(placements, width, length, frame_height, view, size, palette):
    plotter = pv.Plotter(off_screen=True, window_size=size)
    plotter.set_background("white")
    for path, m, _ in placements:
        v, f = display_mesh(str(path))
        w = v @ m[:, :3].T + m[:, 3]
        cells = np.hstack([np.full((len(f), 1), 3), f]).astype(np.int64).ravel()
        plotter.add_mesh(pv.PolyData(w, cells), color=color_for(Path(path).stem, palette), smooth_shading=False,
                         specular=0.2, ambient=0.25)
    box = pv.Box(bounds=(0, width, 0, length, 0, frame_height))
    plotter.add_mesh(box, style="wireframe", color="black", line_width=1.5)
    floor = pv.Plane(center=(width / 2, length / 2, 0), direction=(0, 0, 1), i_size=width, j_size=length)
    plotter.add_mesh(floor, color="#dddddd", opacity=0.6)
    center = np.array([width / 2, length / 2, frame_height / 2])
    span = max(width, length, frame_height)
    if view == "iso":
        plotter.camera.position = tuple(center + np.array([1.6, -2.2, 1.4]) * span)
    else:
        plotter.camera.position = tuple(center + np.array([0.0, -3.0, 0.0]) * span)
        plotter.enable_parallel_projection()
    plotter.camera.focal_point = tuple(center)
    plotter.camera.up = (0, 0, 1)
    plotter.reset_camera(bounds=(0, width, 0, length, 0, frame_height))
    plotter.camera.zoom(1.05)
    image = plotter.screenshot(return_img=True)
    plotter.close()
    return Image.fromarray(image)


def label(image, lines):
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    y = 6
    for text in lines:
        draw.text((8, y), text, fill="black", font=font)
        y += 22
    return image


def best_runs(suite_dir, metric, solvers=None):
    rows = list(csv.DictReader(open(suite_dir / "evaluated.csv", newline="")))
    best = {}
    for r in rows:
        if r["valid"] != "True" or (solvers and r["solver"] not in solvers):
            continue
        value = float(r[metric])
        key = (r["instance"], r["solver"])
        if key not in best or value < best[key][0]:
            best[key] = (value, {**r, "run_dir": suite_dir / r["solver"] / r["instance"] / f"seed{r['seed']}"})
    return best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite")
    parser.add_argument("--mode", choices=["strip", "box"], default="strip")
    parser.add_argument("--solvers", nargs="+")
    parser.add_argument("--instances", nargs="*")
    parser.add_argument("--include", nargs="*", default=[], help="other_suite/solver, added next to this suite's solvers")
    parser.add_argument("--size", type=int, nargs=2, default=[640, 640])
    args = parser.parse_args()
    suite_dir = ROOT / "results" / args.suite
    catalog = {i["name"]: i for i in json.loads((DATA / "catalog.json").read_text())["instances"]}
    metric = "height" if args.mode == "strip" else "box_volume"
    best = best_runs(suite_dir, metric)
    for extra in args.include:
        other, solver = extra.split("/")
        best.update(best_runs(ROOT / "results" / other, metric, {solver}))
    out_dir = ROOT / "results" / "report" / "layouts" / args.suite
    out_dir.mkdir(parents=True, exist_ok=True)
    instances = args.instances or sorted({k[0] for k in best}, key=list(catalog).index)
    for name in instances:
        spec = catalog[name]
        wanted = (args.solvers or sorted({k[1] for k in best if k[0] == name})) + [e.split("/")[1] for e in args.include]
        solvers = [s for s in dict.fromkeys(wanted) if (name, s) in best]
        if not solvers:
            continue
        palette = {}
        layouts = []
        for s in solvers:
            value, row = best[(name, s)]
            placements = load_placements(row["run_dir"], s, spec["instance"])
            if args.mode == "box":
                lo = np.full(3, np.inf)
                for path, m, _ in placements:
                    v, _ = display_mesh(str(path))
                    lo = np.minimum(lo, (v @ m[:, :3].T + m[:, 3]).min(axis=0))
                placements = [(p, np.hstack([m[:, :3], (m[:, 3] - lo)[:, None]]), b) for p, m, b in placements]
            layouts.append((s, row, placements))
        if args.mode == "strip":
            width, length = spec["width"], spec["length"]
            frame = max(float(r["height"]) for _, r, _ in layouts)
        else:
            ext = np.array([[float(x) for x in r["extents"].split()] for _, r, _ in layouts])
            width, length, frame = ext.max(axis=0)
        panels = []
        for s, row, placements in layouts:
            if args.mode == "strip":
                text = [f"{LABELS.get(s, s)}  (seed {row['seed']})", f"height {float(row['height']):.2f}", f"density {float(row['strip_density']) * 100:.1f}%"]
            else:
                text = [f"{LABELS.get(s, s)}  (seed {row['seed']})", f"box {row['extents']}", f"density {float(row['box_density']) * 100:.1f}%"]
            iso = label(render_layout(placements, width, length, frame, "iso", tuple(args.size), palette), text)
            front = label(render_layout(placements, width, length, frame, "front", tuple(args.size), palette), ["front view (X–Z)"])
            panel = Image.new("RGB", (iso.width, iso.height + front.height), "white")
            panel.paste(iso, (0, 0))
            panel.paste(front, (0, iso.height))
            panels.append(panel)
        header = 34
        sheet = Image.new("RGB", (sum(p.width for p in panels), max(p.height for p in panels) + header), "white")
        x = 0
        for p in panels:
            sheet.paste(p, (x, header))
            x += p.width
        title = (f"{name}   footprint {spec['width']:g} x {spec['length']:g}   items {spec['items']}" if args.mode == "strip"
                 else f"{name}   items {spec['items']}   (smallest bounding box)")
        sheet = label(sheet, [title])
        sheet.save(out_dir / f"{name}.png", optimize=True)
        print(out_dir / f"{name}.png")


if __name__ == "__main__":
    main()
