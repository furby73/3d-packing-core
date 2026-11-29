import json
import os
import platform
import queue
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

NAME = "__NAME__"
JOBS = json.loads(r"""__JOBS__""")

root = Path("/tmp/bench")
root.mkdir(exist_ok=True)
bundle = next(Path("/kaggle/input").rglob("bundle.tar.gz"), None)
if bundle is not None:
    with tarfile.open(bundle) as tar:
        tar.extractall(root)
else:
    source = next(Path("/kaggle/input").rglob("probe_once.py")).parent.parent
    subprocess.run(["cp", "-r", f"{source}/.", str(root)], check=True)
os.chmod(root / "glibc" / "ld-linux-x86-64.so.2", 0o755)
for name, binary in (("release", "packer-linux"), ("tune", "packer-tune-linux")):
    os.chmod(root / "bin" / binary, 0o755)
    folder = root / f"bin-{name}"
    folder.mkdir(exist_ok=True)
    wrapper = folder / "packer"
    wrapper.write_text(f'#!/bin/sh\nexec {root}/glibc/ld-linux-x86-64.so.2 --library-path {root}/glibc {root}/bin/{binary} "$@"\n')
    os.chmod(wrapper, 0o755)

out = Path("/kaggle/working/results")
out.mkdir(parents=True, exist_ok=True)


def core_of(cpu):
    base = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
    try:
        return (base / "physical_package_id").read_text().strip(), (base / "core_id").read_text().strip()
    except OSError:
        return ("?", str(cpu))


allowed = sorted(os.sched_getaffinity(0))
cores = {}
for cpu in allowed:
    cores.setdefault(core_of(cpu), []).append(cpu)
lanes = [cpus[0] for cpus in cores.values()]


def shell(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout
    except Exception as exc:
        return repr(exc)


hardware = {"kernel": NAME, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "platform": platform.platform(),
            "python": sys.version, "allowed_cpus": allowed, "cores": {f"{k[0]}:{k[1]}": v for k, v in cores.items()},
            "lanes": lanes, "lscpu": shell("lscpu"), "meminfo": shell("head -3 /proc/meminfo"),
            "nproc": shell("nproc").strip(), "loadavg": shell("cat /proc/loadavg").strip(),
            "packer_release": shell(f"{root}/bin-release/packer --version").strip(),
            "packer_tune": shell(f"{root}/bin-tune/packer --version").strip(), "jobs": len(JOBS),
            "binaries_sha256": shell(f"sha256sum {root}/bin/*")}
(out / f"hardware-{NAME}.json").write_text(json.dumps(hardware, indent=2))
print(json.dumps({k: hardware[k] for k in ("allowed_cpus", "lanes", "packer_release", "packer_tune", "jobs")}), flush=True)

pending = queue.Queue()
for job in JOBS:
    pending.put(job)


def run(job, cpu):
    folder = out / job["id"]
    folder.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PATH"] = f"{root}/bin-{job['binary']}:" + env.get("PATH", "")
    for key, value in (job.get("env") or {}).items():
        env[key] = str(value)
    args = [a.replace("{data}", str(root / "data")).replace("{out}", str(folder)) for a in job["args"]]
    cmd = [sys.executable, str(root / "harness" / job["script"])] + args
    started = time.time()
    with open(folder / "stdout.log", "wb") as so, open(folder / "stderr.log", "wb") as se:
        code = subprocess.run(cmd, stdout=so, stderr=se, env=env, preexec_fn=lambda: os.sched_setaffinity(0, {cpu})).returncode
    record = {**job, "cpu": cpu, "exit": code, "wall_s": round(time.time() - started, 3), "kernel": NAME,
              "started": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(started)),
              "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (folder / "kaggle_job.json").write_text(json.dumps(record, indent=2))
    print(f"{record['finished']} cpu={cpu} {job['id']} exit={code} wall={record['wall_s']}", flush=True)


def worker(cpu):
    while True:
        try:
            job = pending.get_nowait()
        except queue.Empty:
            return
        try:
            run(job, cpu)
        except Exception as exc:
            print(f"cpu={cpu} {job['id']} failed: {exc!r}", flush=True)


threads = [threading.Thread(target=worker, args=(cpu,)) for cpu in lanes]
for t in threads:
    t.start()
for t in threads:
    t.join()

with tarfile.open("/kaggle/working/results.tar.gz", "w:gz") as tar:
    tar.add(out, arcname="results")
subprocess.run(["rm", "-rf", str(out)])
print("done", NAME, flush=True)
