import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import trimesh

STRIP_SUITE = [
    {"name": "STOYAN_2005_EX1", "source": "Stoyan et al. 2005/Example1.json", "lit_fixed": 17.51, "rotations": 4, "lit_rotation": 16.0},
    {"name": "STOYAN_2005_EX2", "source": "Stoyan et al. 2005/Example2.json", "lit_fixed": 19.01, "rotations": 4, "lit_rotation": 16.0},
    {"name": "STOYAN_2005_EX3", "source": "Stoyan et al. 2005/Example3.json", "lit_fixed": 28.83, "rotations": 4, "lit_rotation": 24.91},
    {"name": "EGEBLAD_2009_MERGED1", "source": "Egeblad et al. 2009/Merged1.json", "lit_fixed": 16.99, "rotations": 4, "lit_rotation": 16.0},
    {"name": "EGEBLAD_2009_MERGED2", "source": "Egeblad et al. 2009/Merged2.json", "lit_fixed": 21.97, "rotations": 4, "lit_rotation": 19.81},
    {"name": "EGEBLAD_2009_MERGED3", "source": "Egeblad et al. 2009/Merged3.json", "lit_fixed": 24.04, "rotations": 4, "lit_rotation": 25.19},
    {"name": "EGEBLAD_2009_MERGED4", "source": "Egeblad et al. 2009/Merged4.json", "lit_fixed": 26.47, "rotations": 4, "lit_rotation": 30.41},
    {"name": "EGEBLAD_2009_MERGED5", "source": "Egeblad et al. 2009/Merged5.json", "lit_fixed": 29.24, "rotations": 4, "lit_rotation": 38.31},
    {"name": "LIU_2015_EX1", "source": "Liu et al. 2015/Experiment1.json", "lit_fixed": 34.13, "rotations": 8, "lit_rotation": 34.13},
    {"name": "LAMAS_2022_CHESS", "source": "Lamas-Fernandez, C. et al. 2022/Chess.json", "lit_fixed": 131.0, "rotations": 4, "lit_rotation": None},
    {"name": "LAMAS_2022_ENGINE", "source": "Lamas-Fernandez, C. et al. 2022/Engine.json", "lit_fixed": None, "rotations": 4, "lit_rotation": None},
    {"name": "STOYAN_2004_EX1", "source": "Stoyan et al. 2004/Example1.json", "lit_fixed": 56.01, "rotations": None, "lit_rotation": None},
    {"name": "STOYAN_2004_EX2", "source": "Stoyan et al. 2004/Example2.json", "lit_fixed": 28.47, "rotations": 4, "lit_rotation": 31.0},
    {"name": "STOYAN_2004_EX3", "source": "Stoyan et al. 2004/Example3.json", "lit_fixed": 41.30, "rotations": 4, "lit_rotation": 46.0},
    {"name": "STOYAN_2004_EX4", "source": "Stoyan et al. 2004/Example4.json", "lit_fixed": 54.83, "rotations": 4, "lit_rotation": 59.0},
    {"name": "STOYAN_2004_EX5", "source": "Stoyan et al. 2004/Example5.json", "lit_fixed": 72.33, "rotations": 4, "lit_rotation": 73.6},
]


CHESS = "items/Lamas-Fernandez, C. et al. 2022/Chess/"
PRINT_SUITE = [
    {"name": "FUSE_CHESS_2SETS", "machine": "Fuse 1", "width": 165.0, "length": 165.0,
     "types": [(CHESS + "classic_bishop.obj", 8), (CHESS + "classic_king.obj", 4), (CHESS + "classic_knight.obj", 8),
               (CHESS + "classic_pawn.obj", 32), (CHESS + "classic_queen.obj", 4), (CHESS + "classic_rook.obj", 8)]},
    {"name": "FUSE_CHESS_6SETS", "machine": "Fuse 1", "width": 165.0, "length": 165.0,
     "types": [(CHESS + "classic_bishop.obj", 24), (CHESS + "classic_king.obj", 12), (CHESS + "classic_knight.obj", 24),
               (CHESS + "classic_pawn.obj", 96), (CHESS + "classic_queen.obj", 12), (CHESS + "classic_rook.obj", 24)]},
    {"name": "FUSE_FIGURINES", "machine": "Fuse 1", "width": 165.0, "length": 165.0,
     "samples": [("horse.obj", 90.0, 8), ("spot.obj", 60.0, 8), ("stanford-bunny.obj", 60.0, 8)]},
    {"name": "FUSEX1_ENGINE", "machine": "Fuse X1", "width": 330.0, "length": 330.0, "copy_of": "Lamas-Fernandez, C. et al. 2022/Engine.json"},
]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packer_degenerate(vertices, faces):
    a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    aa = (a * a).sum(1)
    bb = (b * b).sum(1)
    c = np.cross(a, b)
    cc = (c * c).sum(1)
    return (aa == 0) | (bb == 0) | (cc <= 1e-28 * aa * bb)


def split_t_junctions(vertices, faces):
    faces = [list(f) for f in faces]
    splits = 0
    while True:
        uses = {}
        for index, f in enumerate(faces):
            for k in range(3):
                u, v = f[k], f[(k + 1) % 3]
                uses.setdefault((min(u, v), max(u, v)), []).append((index, k))
        boundary = [(key, owners[0]) for key, owners in uses.items() if len(owners) == 1]
        done = True
        for _, (index, k) in boundary:
            f = faces[index]
            u, v, x = f[k], f[(k + 1) % 3], f[(k + 2) % 3]
            p, q = vertices[u], vertices[v]
            d = q - p
            length2 = float(d @ d)
            t = (vertices - p) @ d / length2
            off = np.linalg.norm(vertices - (p + np.outer(t, d)), axis=1)
            candidates = np.where((t > 1e-6) & (t < 1 - 1e-6) & (off <= 1e-6 * np.sqrt(length2)))[0]
            if len(candidates) == 0:
                continue
            w = int(candidates[np.argmin(t[candidates])])
            faces[index] = [u, w, x]
            faces.append([w, v, x])
            splits += 1
            done = False
            break
        if done:
            return np.asarray(faces, dtype=np.int64), splits


def normalize(source, target, longest=None):
    loaded = trimesh.load(source, force="mesh", process=False)
    original_faces = len(loaded.faces)
    mesh = trimesh.Trimesh(np.asarray(loaded.vertices, dtype=np.float64), np.asarray(loaded.faces), process=False)
    mesh.merge_vertices()
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    scale = 1.0
    if longest is not None:
        scale = longest / float(np.ptp(vertices, axis=0).max())
        vertices = vertices * scale
    faces = np.asarray(mesh.faces, dtype=np.int64)
    repeated = (faces[:, 0] == faces[:, 1]) | (faces[:, 1] == faces[:, 2]) | (faces[:, 0] == faces[:, 2])
    faces = faces[~repeated]
    faces = faces[~packer_degenerate(vertices, faces)]
    faces, splits = split_t_junctions(vertices, faces)
    used = np.unique(faces)
    remap = np.full(len(vertices), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    vertices = vertices[used]
    faces = remap[faces]
    vertices = vertices - vertices.min(axis=0)
    clean = trimesh.Trimesh(vertices, faces, process=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", newline="\n") as out:
        for v in vertices:
            out.write("v %r %r %r\n" % (float(v[0]), float(v[1]), float(v[2])))
        for f in faces:
            out.write("f %d %d %d\n" % (f[0] + 1, f[1] + 1, f[2] + 1))
    volume = float(clean.volume)
    return {
        "source": str(source.as_posix()),
        "source_sha256": sha256(source),
        "obj_sha256": sha256(target),
        "source_faces": original_faces,
        "scale": scale,
        "vertices": int(len(vertices)),
        "faces": int(len(faces)),
        "dropped_faces": int(original_faces + splits - len(faces)),
        "t_junction_splits": int(splits),
        "watertight": bool(clean.is_watertight),
        "winding_consistent": bool(clean.is_winding_consistent),
        "volume": abs(volume),
        "inverted": volume < 0,
        "extents": [float(x) for x in clean.extents],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--esicup", default="data/esicup/3d_irregular")
    parser.add_argument("--out", default="data/normalized")
    parser.add_argument("--samples", default="third_party/samples")
    args = parser.parse_args()
    root = Path(args.esicup)
    out = Path(args.out)
    items = {}
    instances = []
    for spec in STRIP_SUITE:
        source = root / spec["source"]
        data = json.loads(source.read_text())
        item_types = []
        for item in data["item-types"]:
            rel = Path(item["path"])
            target_rel = Path("items") / rel.with_suffix(".obj")
            key = target_rel.as_posix()
            if key not in items:
                items[key] = normalize(root / rel, out / target_rel)
            item_types.append({"demand": item["demand"], "path": key})
        width = float(data["container"]["size-x"])
        length = float(data["container"]["size-y"])
        total_volume = sum(items[t["path"]]["volume"] * t["demand"] for t in item_types)
        count = sum(t["demand"] for t in item_types)
        instance = {"container": {"size-x": width, "size-y": length}, "item-types": item_types, "name": spec["name"]}
        path = out / "strip" / f"{spec['name']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(instance, indent=2), newline="\n")
        instances.append({**spec, "instance": f"strip/{spec['name']}.json", "source_sha256": sha256(source),
                          "width": width, "length": length, "items": count, "item_types": len(item_types),
                          "total_volume": total_volume, "volume_lower_bound_height": total_volume / (width * length)})
    for spec in PRINT_SUITE:
        item_types = []
        if "types" in spec:
            item_types = [{"demand": d, "path": p} for p, d in spec["types"]]
        elif "samples" in spec:
            for file, longest, demand in spec["samples"]:
                key = f"items/print/{Path(file).stem}-{longest:g}mm.obj"
                if key not in items:
                    items[key] = normalize(Path(args.samples) / file, out / key, longest)
                item_types.append({"demand": demand, "path": key})
        else:
            data = json.loads((root / spec["copy_of"]).read_text())
            item_types = [{"demand": t["demand"], "path": (Path("items") / Path(t["path"]).with_suffix(".obj")).as_posix()} for t in data["item-types"]]
        total_volume = sum(items[t["path"]]["volume"] * t["demand"] for t in item_types)
        count = sum(t["demand"] for t in item_types)
        instance = {"container": {"size-x": spec["width"], "size-y": spec["length"]}, "item-types": item_types, "name": spec["name"]}
        path = out / "print" / f"{spec['name']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(instance, indent=2), newline="\n")
        instances.append({"name": spec["name"], "machine": spec["machine"], "suite": "print", "rotations": 4,
                          "instance": f"print/{spec['name']}.json", "width": spec["width"], "length": spec["length"],
                          "items": count, "item_types": len(item_types), "total_volume": total_volume,
                          "volume_lower_bound_height": total_volume / (spec["width"] * spec["length"])})
    catalog = {"items": items, "instances": instances}
    (out / "catalog.json").write_text(json.dumps(catalog, indent=2), newline="\n")
    for inst in instances:
        bad = [t["path"] for t in json.loads((out / inst["instance"]).read_text())["item-types"] if not items[t["path"]]["watertight"]]
        print(f"{inst['name']:22s} W={inst['width']:7.2f} L={inst['length']:7.2f} n={inst['items']:3d} types={inst['item_types']:2d} "
              f"vol={inst['total_volume']:10.2f} lbH={inst['volume_lower_bound_height']:7.2f} open={len(bad)}")
    dropped = {k: v["dropped_faces"] for k, v in items.items() if v["dropped_faces"]}
    print("items:", len(items), "with dropped faces:", dropped)
    print("non-watertight:", [k for k, v in items.items() if not v["watertight"]])
    print("inverted:", [k for k, v in items.items() if v["inverted"]])


if __name__ == "__main__":
    main()
