import argparse
import datetime
import gzip
import hashlib
import json
import platform
import queue
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "normalized"
IMAGES = {"sparrow": "bench-sparrow:local", "runner": "bench-runner:local", "tune": "bench-packer-tune:local"}


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def docker_path(path):
    return str(Path(path).resolve()).replace("\\", "/")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_head(path):
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return None


def environment():
    info = {"recorded": now(), "host": platform.platform(), "python": platform.python_version()}
    cpu = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_Processor).Name; (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"],
                         capture_output=True, text=True).stdout.split("\n")
    info["cpu"] = cpu[0].strip() if cpu else None
    info["memory_bytes"] = cpu[1].strip() if len(cpu) > 1 else None
    info["docker"] = subprocess.run(["docker", "version", "--format", "{{json .}}"], capture_output=True, text=True).stdout.strip()
    info["docker_info"] = subprocess.run(["docker", "info", "--format", "{{.KernelVersion}} | {{.OperatingSystem}} | CPUs {{.NCPU}} | Mem {{.MemTotal}}"],
                                         capture_output=True, text=True).stdout.strip()
    info["images"] = {k: subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", v], capture_output=True, text=True).stdout.strip()
                      for k, v in IMAGES.items()}
    info["packer_sha256"] = sha256(ROOT / "bin" / "packer-linux")
    info["sources"] = {name: git_head(ROOT / "third_party" / name) for name in ("sparrow-3d", "MeshCore")}
    info["pack3d_upstream"] = "4c6f72b19a7688cfc90e933fd7d4a5c3ed30a5a0"
    info["engine_repo_head"] = git_head(ROOT)
    info["harness"] = {p.name: sha256(p) for p in sorted((ROOT / "harness").glob("*.py"))}
    return info


def sparrow_command(job, run_dir, lane, spec):
    rotations = 0 if job["solver"] == "sparrow-fixed" else (spec["rotations"] or 4)
    explore = job["budget_s"] * 0.8
    compress = job["budget_s"] - explore
    job["rotations"] = rotations
    job["workers"] = job.get("workers", 4)
    return ["docker", "run", "--rm", "--log-driver", "none", "--cpuset-cpus", lane,
            "-v", f"{docker_path(DATA)}:/opt/src/MeshCore/datasets:ro", "-v", f"{docker_path(run_dir)}:/out",
            IMAGES["sparrow"], spec["instance"], str(rotations), str(job["seed"]), f"{explore:g}", f"{compress:g}",
            str(job["workers"]), "/out/result.json", "/out/trace.csv"]


def runner_command(job, run_dir, lane, spec, script_args):
    env = [flag for pair in job.get("env") or [] for flag in ("-e", pair)]
    return ["docker", "run", "--rm", "--log-driver", "none", "--cpuset-cpus", lane,
            "-v", f"{docker_path(DATA)}:/data:ro", "-v", f"{docker_path(ROOT / 'harness')}:/opt/harness:ro",
            "-v", f"{docker_path(run_dir)}:/out"] + env + [job.get("image") or IMAGES["runner"], "python3"] + script_args


def build_command(job, run_dir, lane, spec):
    cmd = _build_command(job, run_dir, lane, spec) + list(job.get("extra") or [])
    if job.get("gap_rel") is not None and not job["solver"].startswith("sparrow") and job["solver"] not in ("pack3d", "preform"):
        job["gap"] = job["gap_rel"] * max(spec["width"], spec["length"])
        cmd += ["--gap", repr(job["gap"])]
    return cmd


def _build_command(job, run_dir, lane, spec):
    if job["solver"].startswith("sparrow"):
        return sparrow_command(job, run_dir, lane, spec)
    if job["solver"].startswith("packer-par"):
        return runner_command(job, run_dir, lane, spec, ["/opt/harness/parallel_strip.py", "--instance", f"/data/{spec['instance']}",
                                                         "--budget", str(job["budget_s"]), "--seed", str(job["seed"]), "--out", "/out",
                                                         "--workers", str(job["workers"])])
    if job["solver"] in ("packer", "packer-constructive") or job["solver"].startswith(("packer-tuned", "packer-long")):
        return runner_command(job, run_dir, lane, spec, ["/opt/harness/strip_packer.py", "--instance", f"/data/{spec['instance']}",
                                                         "--budget", str(job["budget_s"]), "--seed", str(job["seed"]), "--out", "/out"])
    if job["solver"] == "packer-box":
        return runner_command(job, run_dir, lane, spec, ["/opt/harness/box_packer.py", "--instance", f"/data/{spec['instance']}",
                                                         "--budget", str(job["budget_s"]), "--seed", str(job["seed"]), "--out", "/out"])
    if job["solver"] == "preform":
        return [sys.executable, str(ROOT / "harness" / "preform_run.py"), "--instance", spec["instance"],
                "--machine", spec.get("machine", "Fuse 1"), "--seed", str(job["seed"]), "--out", str(run_dir)]
    if job["solver"] == "pack3d":
        return runner_command(job, run_dir, lane, spec, ["/opt/harness/run_pack3d.py", "--instance", f"/data/{spec['instance']}",
                                                         "--budget", str(job["budget_s"]), "--seed", str(job["seed"]), "--out", "/out"])
    raise ValueError(job["solver"])


def run_job(job, lane, suite_dir, specs, log):
    spec = specs[job["instance"]]
    run_dir = suite_dir / job["solver"] / job["instance"] / f"seed{job['seed']}"
    if (run_dir / "job.json").exists():
        done = json.loads((run_dir / "job.json").read_text())
        if done.get("exit") == 0:
            return
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = build_command(job, run_dir, lane, spec)
    record = {**job, "lane": lane, "command": cmd, "started": now()}
    started = time.monotonic()
    with open(run_dir / "stdout.log", "wb") as out, open(run_dir / "stderr.log", "wb") as err:
        code = subprocess.run(cmd, stdout=out, stderr=err).returncode
    record["wall_s"] = round(time.monotonic() - started, 3)
    record["finished"] = now()
    record["exit"] = code
    raw = run_dir / "stdout.log"
    if raw.stat().st_size > 1_000_000:
        with open(raw, "rb") as src, gzip.open(str(raw) + ".gz", "wb") as dst:
            shutil.copyfileobj(src, dst)
        raw.unlink()
    (run_dir / "job.json").write_text(json.dumps(record, indent=2), newline="\n")
    log(f"{record['finished']} lane={lane} {job['solver']} {job['instance']} seed={job['seed']} exit={code} wall={record['wall_s']}s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite")
    parser.add_argument("--solver", required=True)
    parser.add_argument("--instances", nargs="*")
    parser.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--lanes", nargs="+", required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--catalog", default=str(DATA / "catalog.json"))
    parser.add_argument("--order-seed", type=int, default=12345)
    parser.add_argument("--extra", default="")
    parser.add_argument("--gap-rel", type=float)
    parser.add_argument("--image")
    parser.add_argument("--env", nargs="*", default=[])
    args = parser.parse_args()
    suite_dir = ROOT / "results" / args.suite
    suite_dir.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(Path(args.catalog).read_text())
    specs = {i["name"]: i for i in catalog["instances"]}
    names = args.instances or list(specs)
    jobs = [{"solver": args.solver, "instance": n, "seed": s, "budget_s": args.budget, "workers": args.workers, "extra": args.extra.split(), "gap_rel": args.gap_rel,
             "image": IMAGES.get(args.image, args.image) if args.image else None, "env": args.env}
            for n in names for s in args.seeds]
    random.Random(args.order_seed).shuffle(jobs)
    env_path = suite_dir / f"environment-{args.solver}-{datetime.datetime.now():%Y%m%d-%H%M%S}.json"
    env_path.write_text(json.dumps({**environment(), "args": vars(args), "jobs": len(jobs)}, indent=2), newline="\n")
    lock = threading.Lock()
    log_path = suite_dir / "run.log"

    def log(message):
        with lock:
            print(message, flush=True)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(message + "\n")

    log(f"{now()} start {args.solver} jobs={len(jobs)} lanes={args.lanes} budget={args.budget}")
    pending = queue.Queue()
    for job in jobs:
        pending.put(job)

    def worker(lane):
        while True:
            try:
                job = pending.get_nowait()
            except queue.Empty:
                return
            try:
                run_job(job, lane, suite_dir, specs, log)
            except Exception as exc:
                log(f"{now()} lane={lane} {job} failed: {exc!r}")

    threads = [threading.Thread(target=worker, args=(lane,)) for lane in args.lanes]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    log(f"{now()} done {args.solver}")


if __name__ == "__main__":
    main()
