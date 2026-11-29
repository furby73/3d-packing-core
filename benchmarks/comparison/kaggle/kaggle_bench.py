import argparse
import json
import random
import shutil
import statistics
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "harness"))

from tune_screen import DEFAULT, INSTANCES, ROUND1, reference_heights  # noqa: E402

DATA = ROOT / "data" / "normalized"
WORK = Path("D:/tmp/kaggle")
KAGGLE = str(ROOT / ".venv" / "Scripts" / "kaggle")
USER = "pechenko"
DATASET = f"{USER}/packer-bench-bundle"
PLANS = HERE / "plans"
LONG = ["STOYAN_2005_EX3", "EGEBLAD_2009_MERGED3", "EGEBLAD_2009_MERGED5", "LIU_2015_EX1", "LAMAS_2022_CHESS",
        "STOYAN_2004_EX2", "STOYAN_2004_EX4", "STOYAN_2004_EX5"]
LOCAL_ITS = json.loads((HERE / "local_iterations_per_s.json").read_text())


def catalog():
    return {i["name"]: i for i in json.loads((DATA / "catalog.json").read_text())["instances"]}


def gap(spec):
    return 1e-5 * max(spec["width"], spec["length"])


def probe_job(job_id, config_env, inst, seed, height, seconds, spec):
    return {"id": job_id, "binary": "release" if config_env is None else "tune", "env": config_env or {},
            "script": "probe_once.py",
            "args": ["--instance", f"{{data}}/{spec['instance']}", "--data-root", "{data}", "--height", repr(height),
                     "--seconds", f"{seconds:.3f}", "--seed", str(seed), "--out", "{out}", "--gap", repr(gap(spec))],
            "meta": {"instance": inst, "seed": seed, "env": config_env, "target_height": height, "seconds": seconds}}


def plan(args):
    specs = catalog()
    refs = reference_heights(INSTANCES)
    jobs = []
    if args.kind == "calibrate":
        for inst in INSTANCES:
            for name, env in (("release", None), ("default", DEFAULT)):
                jobs.append({**probe_job(f"calibrate/{name}/{inst}", env, inst, 999, refs[inst] * 1.02, 40.0, specs[inst]),
                             "config": name})
    elif args.kind in ("round1", "round2", "round3"):
        if args.kind == "round1":
            configs = ROUND1
            seeds = range(1, 11)
        else:
            configs = [(c["name"], c["env"]) for c in json.loads(Path(args.configs).read_text())]
            seeds = range(101, 121) if args.kind == "round2" else range(201, 221)
        for name, env in configs:
            for inst in INSTANCES:
                for seed in seeds:
                    job = probe_job(f"tune/{args.kind}/{name}/{inst}/seed{seed}", env, inst, seed, refs[inst] * 1.02,
                                    90.0 * args.ratio, specs[inst])
                    job["config"] = name
                    jobs.append(job)
    elif args.kind == "long":
        selected = json.loads(Path(args.selected).read_text())
        env = selected["env"] if selected["selected"] != "default" else None
        for inst in LONG:
            for seed in (0, 1):
                spec = specs[inst]
                jobs.append({"id": f"strip-long/packer-long/{inst}/seed{seed}", "binary": "release" if env is None else "tune",
                             "env": env or {}, "script": "strip_packer.py",
                             "args": ["--instance", f"{{data}}/{spec['instance']}", "--data-root", "{data}",
                                      "--budget", f"{3600 * args.ratio:.1f}", "--seed", str(seed), "--out", "{out}",
                                      "--algorithm", "anneal", "--probe-fraction", "0.15",
                                      "--max-probe", f"{120 * args.ratio:.1f}", "--min-probe", f"{5 * args.ratio:.2f}",
                                      "--kill-grace", "60", "--gap", repr(gap(spec))],
                             "meta": {"instance": inst, "seed": seed, "env": env, "selected": selected["selected"]}})
    random.Random(12345).shuffle(jobs)
    PLANS.mkdir(exist_ok=True)
    path = PLANS / f"{args.name}.json"
    path.write_text(json.dumps({"name": args.name, "kind": args.kind, "ratio": args.ratio, "jobs": jobs}, indent=1), newline="\n")
    print(f"{path}: {len(jobs)} jobs")


def slug(name, shard):
    return f"packer-bench-{name}-{shard}".replace("_", "-").lower()


def push(args):
    data = json.loads((PLANS / f"{args.name}.json").read_text())
    template = (HERE / "runner_template.py").read_text()
    for shard in range(args.shards):
        if args.only is not None and shard not in args.only:
            continue
        jobs = data["jobs"][shard::args.shards]
        folder = WORK / "kernels" / slug(args.name, shard)
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        code = template.replace("__NAME__", slug(args.name, shard)).replace("__JOBS__", json.dumps(jobs))
        (folder / "run.py").write_text(code, newline="\n")
        meta = {"id": f"{USER}/{slug(args.name, shard)}", "title": slug(args.name, shard), "code_file": "run.py",
                "language": "python", "kernel_type": "script", "is_private": "true", "enable_gpu": "false",
                "enable_tpu": "false", "enable_internet": "false", "dataset_sources": [DATASET],
                "competition_sources": [], "kernel_sources": [], "model_sources": []}
        (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), newline="\n")
        result = subprocess.run([KAGGLE, "kernels", "push", "-p", "."], capture_output=True, text=True, cwd=folder)
        print(slug(args.name, shard), len(jobs), "jobs:", (result.stdout + result.stderr).strip())


def status(args):
    states = {}
    for shard in range(args.shards):
        result = subprocess.run([KAGGLE, "kernels", "status", f"{USER}/{slug(args.name, shard)}"], capture_output=True, text=True)
        text = (result.stdout + result.stderr).strip()
        states[slug(args.name, shard)] = text
        print(text)
    return states


def fetch(args):
    data = json.loads((PLANS / f"{args.name}.json").read_text())
    by_id = {j["id"]: j for j in data["jobs"]}
    for shard in range(args.shards):
        target = WORK / "out" / args.name / slug(args.name, shard)
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        result = subprocess.run([KAGGLE, "kernels", "output", f"{USER}/{slug(args.name, shard)}", "-p", "."],
                                capture_output=True, text=True, cwd=target)
        print(slug(args.name, shard), (result.stdout + result.stderr).strip()[-300:])
        archive = target / "results.tar.gz"
        if not archive.exists():
            print("  no results.tar.gz")
            continue
        with tarfile.open(archive) as tar:
            tar.extractall(target)
        for hardware in (target / "results").glob("hardware-*.json"):
            dest = ROOT / "results" / "kaggle" / args.name
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy(hardware, dest / hardware.name)
        log = next(target.glob("*.log"), None)
        if log:
            shutil.copy(log, ROOT / "results" / "kaggle" / args.name / f"{slug(args.name, shard)}.log")
        for job_file in (target / "results").rglob("kaggle_job.json"):
            record = json.loads(job_file.read_text())
            job = by_id[record["id"]]
            if data["kind"] == "calibrate":
                dest = ROOT / "results" / "kaggle" / args.name / record["id"]
            else:
                dest = ROOT / "results" / record["id"]
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(job_file.parent, dest)
            common = {"host": "kaggle", "kernel": record["kernel"], "cpu": record["cpu"], "exit": record["exit"],
                      "wall_s": record["wall_s"], "started": record["started"], "finished": record["finished"],
                      "speed_ratio": data["ratio"], "binary": job["binary"], "args": job["args"], "env": job["meta"]["env"],
                      "instance": job["meta"]["instance"], "seed": job["meta"]["seed"]}
            if data["kind"] == "long":
                common.update({"solver": "packer-long", "budget_s": 3600.0, "kaggle_budget_s": 3600.0 * data["ratio"]})
                manifest = dest / "best_manifest.json"
                if manifest.exists():
                    manifest.write_text(manifest.read_text().replace("/tmp/bench/data/", "/data/"), newline="\n")
            else:
                common["config"] = job.get("config")
            (dest / "job.json").write_text(json.dumps(common, indent=2), newline="\n")
    if data["kind"] == "calibrate":
        ratio(args)


def ratio(args):
    base = ROOT / "results" / "kaggle" / args.name / "calibrate"
    rows = {}
    for path in base.glob("*/*/summary.json"):
        s = json.loads(path.read_text())
        config, inst = path.parent.parent.name, path.parent.name
        rows[(config, inst)] = s["iterations"] / s["search_seconds"] if s.get("iterations") and s.get("search_seconds") else None
    ratios = {inst: LOCAL_ITS[inst] / rows[("release", inst)] for inst in INSTANCES if rows.get(("release", inst))}
    parity = {inst: rows[("default", inst)] / rows[("release", inst)] for inst in INSTANCES
              if rows.get(("default", inst)) and rows.get(("release", inst))}
    summary = {"local_iterations_per_s": LOCAL_ITS, "kaggle_iterations_per_s": {f"{c}/{i}": v for (c, i), v in rows.items()},
               "local_over_kaggle": ratios, "median_ratio": statistics.median(ratios.values()) if ratios else None,
               "tunable_over_release_on_kaggle": parity}
    (ROOT / "results" / "kaggle" / args.name / "speed.json").write_text(json.dumps(summary, indent=2), newline="\n")
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("kind", choices=["calibrate", "round1", "round2", "round3", "long"])
    p.add_argument("name")
    p.add_argument("--ratio", type=float, default=1.0)
    p.add_argument("--configs")
    p.add_argument("--selected")
    for cmd in ("push", "status", "fetch", "ratio"):
        q = sub.add_parser(cmd)
        q.add_argument("name")
        q.add_argument("--shards", type=int, default=1)
        q.add_argument("--only", type=int, nargs="*")
    args = parser.parse_args()
    {"plan": plan, "push": push, "status": status, "fetch": fetch, "ratio": ratio}[args.command](args)


if __name__ == "__main__":
    main()
