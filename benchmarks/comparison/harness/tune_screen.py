import argparse
import csv
import json
import queue
import random
import statistics
import subprocess
import threading
import time
from pathlib import Path

from run_suite import DATA, IMAGES, ROOT, docker_path, environment, now

DEFAULT = {"PACKER_T0": 0.5, "PACKER_T_END": 0.001, "PACKER_PHASE_PER_ITEM": 500}
ROUND1 = [
    ("release", None),
    ("default", DEFAULT),
    ("t0-0.15", {**DEFAULT, "PACKER_T0": 0.15}),
    ("t0-1.5", {**DEFAULT, "PACKER_T0": 1.5}),
    ("t0-5", {**DEFAULT, "PACKER_T0": 5.0}),
    ("tend-0.01", {**DEFAULT, "PACKER_T_END": 0.01}),
    ("tend-0.0001", {**DEFAULT, "PACKER_T_END": 0.0001}),
    ("phase-100", {**DEFAULT, "PACKER_PHASE_PER_ITEM": 100}),
    ("phase-2000", {**DEFAULT, "PACKER_PHASE_PER_ITEM": 2000}),
    ("phase-8000", {**DEFAULT, "PACKER_PHASE_PER_ITEM": 8000}),
]
INSTANCES = ["STOYAN_2005_EX3", "EGEBLAD_2009_MERGED3", "LIU_2015_EX1", "STOYAN_2004_EX4", "LAMAS_2022_CHESS"]


def config_name(config):
    if config is None:
        return "release"
    if config == DEFAULT:
        return "default"
    return "t0-{PACKER_T0:g}_tend-{PACKER_T_END:g}_phase-{PACKER_PHASE_PER_ITEM:g}".format(**config)


def reference_heights(names):
    out = {}
    for name in names:
        heights = []
        for path in (ROOT / "results" / "strip" / "packer" / name).glob("seed*/summary.json"):
            height = json.loads(path.read_text()).get("best_height")
            if height:
                heights.append(height)
        out[name] = min(heights)
    return out


def run(args):
    suite = ROOT / "results" / args.suite
    suite.mkdir(parents=True, exist_ok=True)
    catalog = {i["name"]: i for i in json.loads((DATA / "catalog.json").read_text())["instances"]}
    if args.configs_file:
        configs = [(c["name"], c["env"]) for c in json.loads(Path(args.configs_file).read_text())]
    else:
        configs = [(n, c) for n, c in ROUND1 if not args.configs or n in args.configs]
    refs = reference_heights(args.instances)
    targets = {n: refs[n] * args.target_factor for n in args.instances}
    meta = {"started": now(), "args": vars(args), "configs": [{"name": n, "env": c} for n, c in configs],
            "reference_heights": refs, "targets": targets, "environment": environment()}
    (suite / f"meta-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(meta, indent=2), newline="\n")
    jobs = [(name, env, inst, seed) for name, env in configs for inst in args.instances for seed in args.seeds]
    random.Random(args.order_seed).shuffle(jobs)
    pending = queue.Queue()
    for job in jobs:
        pending.put(job)
    lock = threading.Lock()

    def log(message):
        with lock:
            print(message, flush=True)
            with open(suite / "run.log", "a", encoding="utf-8") as f:
                f.write(message + "\n")

    def execute(job, lane):
        name, env, inst, seed = job
        spec = catalog[inst]
        run_dir = suite / name / inst / f"seed{seed}"
        if (run_dir / "summary.json").exists():
            return
        run_dir.mkdir(parents=True, exist_ok=True)
        gap = 1e-5 * max(spec["width"], spec["length"])
        flags = [f for k, v in (env or {}).items() for f in ("-e", f"{k}={v:g}")]
        image = IMAGES.get(args.image, args.image) if args.image else IMAGES["runner"] if env is None else IMAGES["tune"]
        cmd = (["docker", "run", "--rm", "--log-driver", "none", "--cpuset-cpus", lane,
                "-v", f"{docker_path(DATA)}:/data:ro", "-v", f"{docker_path(ROOT / 'harness')}:/opt/harness:ro",
                "-v", f"{docker_path(run_dir)}:/out"] + flags +
               [image, "python3", "/opt/harness/probe_once.py", "--instance", f"/data/{spec['instance']}",
                "--height", repr(targets[inst]), "--seconds", str(args.seconds), "--seed", str(seed), "--out", "/out",
                "--gap", repr(gap)])
        started = time.monotonic()
        with open(run_dir / "stderr.log", "wb") as err:
            code = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=err).returncode
        record = {"config": name, "env": env, "instance": inst, "seed": seed, "lane": lane, "command": cmd,
                  "exit": code, "wall_s": round(time.monotonic() - started, 3), "finished": now()}
        (run_dir / "job.json").write_text(json.dumps(record, indent=2), newline="\n")
        summary = json.loads((run_dir / "summary.json").read_text()) if (run_dir / "summary.json").exists() else {}
        log(f"{record['finished']} lane={lane} {name} {inst} seed={seed} exit={code} success={summary.get('success')} "
            f"t={summary.get('search_seconds')}")

    def worker(lane):
        while True:
            try:
                job = pending.get_nowait()
            except queue.Empty:
                return
            try:
                execute(job, lane)
            except Exception as exc:
                log(f"{now()} lane={lane} {job} failed: {exc!r}")

    log(f"{now()} start {args.suite} jobs={len(jobs)} lanes={args.lanes}")
    threads = [threading.Thread(target=worker, args=(lane,)) for lane in args.lanes]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    log(f"{now()} done {args.suite}")


def collect(suite):
    rows = []
    for path in sorted((ROOT / "results" / suite).glob("*/*/seed*/summary.json")):
        s = json.loads(path.read_text())
        job = json.loads((path.parent / "job.json").read_text())
        rows.append({"config": job["config"], "env": job["env"], "instance": job["instance"], "seed": s["seed"],
                     "success": bool(s["success"]), "search_seconds": s["search_seconds"], "iterations": s["iterations"],
                     "restarts": s["restarts"], "exit": s["exit"]})
    return rows


def table(rows):
    configs = {}
    for r in rows:
        configs.setdefault(r["config"], {"env": r["env"], "by_instance": {}})
        configs[r["config"]]["by_instance"].setdefault(r["instance"], []).append(r)
    out = []
    for name, c in configs.items():
        per = {}
        for inst, rs in c["by_instance"].items():
            times = [r["search_seconds"] for r in rs if r["success"]]
            rate_its = [r["iterations"] / r["search_seconds"] for r in rs if r["iterations"] and r["search_seconds"]]
            per[inst] = {"trials": len(rs), "successes": len(times), "rate": len(times) / len(rs),
                         "mean_time_to_fit": statistics.mean(times) if times else None,
                         "iterations_per_s": statistics.mean(rate_its) if rate_its else None}
        score = statistics.mean(p["rate"] for p in per.values())
        fit_times = [p["mean_time_to_fit"] for p in per.values() if p["mean_time_to_fit"] is not None]
        out.append({"config": name, "env": c["env"], "score": score, "mean_time_to_fit": statistics.mean(fit_times) if fit_times else None,
                    "trials": sum(p["trials"] for p in per.values()), "per_instance": per})
    out.sort(key=lambda r: (-r["score"], r["mean_time_to_fit"] or 1e9))
    return out


def write_table(result, path):
    instances = sorted({i for r in result for i in r["per_instance"]})
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["config", "env", "score", "mean_time_to_fit"] + [f"{i} fits/trials" for i in instances]
                        + [f"{i} mean_s" for i in instances])
        for r in result:
            per = r["per_instance"]
            writer.writerow([r["config"], json.dumps(r["env"]), f"{r['score']:.4f}",
                             f"{r['mean_time_to_fit']:.2f}" if r["mean_time_to_fit"] else ""]
                            + [f"{per[i]['successes']}/{per[i]['trials']}" if i in per else "" for i in instances]
                            + [f"{per[i]['mean_time_to_fit']:.1f}" if i in per and per[i]["mean_time_to_fit"] else "" for i in instances])


def propose(args):
    result = table(collect(args.suite))
    write_table(result, ROOT / "results" / args.suite / "screen.csv")
    by_name = {r["config"]: r for r in result}
    best = {}
    for knob in DEFAULT:
        candidates = [r for r in result if r["env"] and all(r["env"][k] == DEFAULT[k] for k in DEFAULT if k != knob)]
        best[knob] = max(candidates, key=lambda r: (r["score"], -(r["mean_time_to_fit"] or 1e9)))["env"][knob]
    chosen = [("default", DEFAULT)]
    combined = dict(best)
    if combined != DEFAULT:
        chosen.append((config_name(combined), combined))
    for r in result:
        if len(chosen) >= args.count:
            break
        if r["env"] and r["env"] not in [c for _, c in chosen] and r["score"] > by_name["default"]["score"]:
            chosen.append((r["config"], r["env"]))
    Path(args.output).write_text(json.dumps([{"name": n, "env": c} for n, c in chosen], indent=2), newline="\n")
    print(json.dumps({"best_per_knob": best, "round2": [n for n, _ in chosen]}, indent=2))


def select(args):
    result = table(collect(args.suite))
    write_table(result, ROOT / "results" / args.suite / "screen.csv")
    by_name = {r["config"]: r for r in result}
    winner = result[0]
    if winner["config"] != "default" and winner["score"] <= by_name["default"]["score"]:
        winner = by_name["default"]
    selection = {"selected": winner["config"], "env": winner["env"], "score": winner["score"],
                 "default_score": by_name["default"]["score"], "ranking": [(r["config"], r["score"], r["mean_time_to_fit"]) for r in result]}
    Path(args.output).write_text(json.dumps(selection, indent=2), newline="\n")
    print(json.dumps(selection, indent=2))


def summarize(args):
    result = table(collect(args.suite))
    write_table(result, ROOT / "results" / args.suite / "screen.csv")
    for r in result:
        fit = f"{r['mean_time_to_fit']:.1f}s" if r["mean_time_to_fit"] else "-"
        per = " ".join(f"{i}={p['successes']}/{p['trials']}" for i, p in sorted(r["per_instance"].items()))
        print(f"{r['config']:12} score={r['score']:.2f} mean_time_to_fit={fit} {per}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("suite")
    r.add_argument("--configs", nargs="*")
    r.add_argument("--configs-file")
    r.add_argument("--instances", nargs="+", default=INSTANCES)
    r.add_argument("--seeds", nargs="+", type=int, required=True)
    r.add_argument("--seconds", type=float, default=90.0)
    r.add_argument("--target-factor", type=float, default=1.02)
    r.add_argument("--lanes", nargs="+", required=True)
    r.add_argument("--order-seed", type=int, default=12345)
    r.add_argument("--image")
    p = sub.add_parser("propose")
    p.add_argument("suite")
    p.add_argument("--output", required=True)
    p.add_argument("--count", type=int, default=5)
    s = sub.add_parser("select")
    s.add_argument("suite")
    s.add_argument("--output", required=True)
    t = sub.add_parser("table")
    t.add_argument("suite")
    args = parser.parse_args()
    {"run": run, "propose": propose, "select": select, "table": summarize}[args.command](args)


if __name__ == "__main__":
    main()
