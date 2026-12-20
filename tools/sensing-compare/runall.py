#!/usr/bin/env python3
"""The whole second sensing comparison from one command (analysis/sensing-comparison-2.md).

    v/bin/python runall.py --eeprom <the Hybrid's data EEPROM dump, 6 KiB> [--jobs 10]

Defaults expect the sibling checkouts next to openhhkb (../ikarosu, ../ikarosu-rc1) and the vendor images in their
usual git-ignored places; every path can be given instead:

    --hhkb-hfb      PFU's HHKB820_FW_JP_A249.hfb                  (default ../../firmware/)
    --ikarosu-hfb   ikarosu's main image, newest firmware/build/ikarosu-fw-main-*.hfb in ../ikarosu
    --readings      dmk's rest and bottom-out readings of the same Hybrid (ikarosu docs/data/)
    --stock-rfb     Topre's C1HJ_verA012.rfb                       (default ../ikarosu-rc1/vendor/)
    --ikarosu-rc1   newest ikarosu-rc1-*-c1hj.rfb in ../ikarosu-rc1/firmware/build/

What it does:
1. Copies tools/rc1-emu and tools/hybrid-emu to a work directory and records the state they were copied in
   (git HEAD, SHA-256 of `git diff` and of every untracked file, and a hash of the copied tree), so a run is not
   disturbed by edits made while it runs and can be traced to the emulator it used.
2. Runs every (configuration x curve x job) in its own process, at most --jobs at a time. Configurations: HHKB A2.49,
   ikarosu (Hybrid), RC1 A0.12 at APC 3.0 and 2.2 mm with the current timer clock (4 ms scan) and with the clock
   before 3ff9d84 (2 ms scan), and ikarosu-rc1 at 3.0 mm. Curves: linear and convex. Jobs: scenarios2.py.
3. Writes results/run2/<config>-<curve>/<job>.json and results/run2/manifest.json, then report2.py writes
   results/run2/tables.md.

`runall.py job ...` runs one job (used by step 2). Nothing here talks to a real keyboard. No vendor bytes, dumps or
serial numbers are written to the results: only hashes of the inputs.
"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
PROJECTS = os.path.dirname(REPO)
OUT = os.path.join(HERE, "results", "run2")

CONFIGS = {
    "hhkb": {"fw": "hhkb", "label": "HHKB A2.49"},
    "ikarosu": {"fw": "ikarosu", "label": "ikarosu (Hybrid)"},
    "a012-3.0": {"fw": "a012", "apc": 3, "label": "RC1 A0.12, 3.0 mm, 4 ms"},
    "a012-2.2": {"fw": "a012", "apc": 2, "label": "RC1 A0.12, 2.2 mm, 4 ms"},
    "a012-3.0-2ms": {"fw": "a012", "apc": 3, "legacy": True, "label": "RC1 A0.12, 3.0 mm, 2 ms (old clock)"},
    "a012-2.2-2ms": {"fw": "a012", "apc": 2, "legacy": True, "label": "RC1 A0.12, 2.2 mm, 2 ms (old clock)"},
    "ikarosu-rc1": {"fw": "ikarosu-rc1", "apc": 3, "label": "ikarosu-rc1, 3.0 mm"},
}
CURVES = ("linear", "convex")
JOBS = {"corpus": 2, "sigma": 3, "spike": 4, "base": 1, "cold": 5}     # job -> seed
COST = {"ikarosu-rc1": 4.6, "a012-3.0-2ms": 3.3, "a012-2.2-2ms": 3.3, "a012-3.0": 2.7, "a012-2.2": 2.7,
        "ikarosu": 2.6, "hhkb": 0.8}                                    # wall s per emulated s (for ordering)
JOB_LEN = {"corpus": 390, "sigma": 330, "spike": 260, "base": 125, "cold": 60}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hash(root):
    h = hashlib.sha256()
    for dp, dn, fn in sorted(os.walk(root)):
        dn[:] = sorted(d for d in dn if d != "__pycache__")
        for f in sorted(fn):
            if f.endswith(".pyc"):
                continue
            p = os.path.join(dp, f)
            h.update(os.path.relpath(p, root).encode() + b"\0" + sha256(p).encode() + b"\n")
    return h.hexdigest()


def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, check=True).stdout


def emulator_state(sub):
    rel = f"tools/{sub}"
    untracked = git("ls-files", "--others", "--exclude-standard", "--", rel).decode().split()
    return {"head": git("rev-parse", "HEAD").decode().strip(),
            "diff_sha256": hashlib.sha256(git("diff", "HEAD", "--", rel)).hexdigest(),
            "diff_stat": git("diff", "HEAD", "--stat", "--", rel).decode().strip().splitlines()[-1:] or [],
            "untracked": {u: sha256(os.path.join(REPO, u)) for u in untracked},
            "tree_sha256": tree_hash(os.path.join(TOOLS, sub))}


def snapshot(sub, work):
    """Copy tools/<sub> and return its recorded state; retry if it changed while it was copied."""
    for _ in range(5):
        before = emulator_state(sub)
        dst = os.path.join(work, sub)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(os.path.join(TOOLS, sub), dst, ignore=shutil.ignore_patterns("__pycache__"))
        if tree_hash(dst) == before["tree_sha256"] == emulator_state(sub)["tree_sha256"]:
            return dst, before
        time.sleep(2)
    raise RuntimeError(f"tools/{sub} kept changing while it was copied")


def newest(pattern):
    c = sorted(glob.glob(pattern), key=os.path.getmtime)
    return c[-1] if c else None


def image_version(path):
    data = open(path, "rb").read()
    import re
    m = re.search(rb"(\d+\.\d+\.\d+-[0-9a-f]{7}(?:-dirty)?)\0", data)
    return m.group(1).decode() if m else os.path.basename(path)


# ---- one job ----------------------------------------------------------------------------------------------------
def make_board(a, cfg, curve, pre=None):
    import drivers
    c = CONFIGS[cfg]
    if c["fw"] in ("hhkb", "ikarosu"):
        ika = c["fw"] == "ikarosu"
        b = drivers.HybridBoard(a.ikarosu_hfb if ika else a.hhkb_hfb, a.eeprom, a.readings, name=c["label"],
                                curve=curve, sigma=a.hhkb_sigma, rtos=ika)
        if ika:
            b.period_ms = 1.25
    else:
        settings = drivers.rc1_settings_with_apc(a.stock_rfb, c["apc"])
        rfb = a.stock_rfb if c["fw"] == "a012" else a.ikarosu_rc1
        b = drivers.RC1Board(rfb, c["label"], curve=curve, settings=settings, legacy_timer=c.get("legacy", False))
        b.period_ms = 2.0 if c.get("legacy") or c["fw"] == "ikarosu-rc1" else 4.0
    if pre:
        b.paths, b.noise, b.t0 = pre, None, 0.0
    b.boot()
    if c["fw"] not in ("hhkb", "ikarosu"):
        b.learn_usage_offset("Q")
    return b


def run_job(a):
    import scenarios2 as S
    t = time.time()
    seed = JOBS[a.job]
    if a.job == "cold":
        res = S.job_cold(lambda pre: make_board(a, a.cfg, a.curve, pre))
    else:
        b = make_board(a, a.cfg, a.curve)
        res = {"base": S.job_base, "corpus": S.job_corpus, "sigma": S.job_sigma, "spike": S.job_spike}[a.job](b, seed)
    res.update({"cfg": a.cfg, "curve": a.curve, "job": a.job, "seed": seed, "label": CONFIGS[a.cfg]["label"],
                "job_wall_s": round(time.time() - t, 1)})
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + ".tmp"
    json.dump(res, open(tmp, "w"), indent=1, default=str)
    os.replace(tmp, a.out)


# ---- everything ---------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="all", choices=["all", "job", "report"])
    ap.add_argument("--eeprom", help="the Hybrid's 6 KiB data EEPROM dump (factory thresholds)")
    ap.add_argument("--hhkb-hfb", default=os.path.join(REPO, "firmware", "HHKB820_FW_JP_A249.hfb"))
    ap.add_argument("--ikarosu-hfb", default=newest(os.path.join(PROJECTS, "ikarosu", "firmware", "build",
                                                                 "ikarosu-fw-main-*.hfb")))
    ap.add_argument("--readings", default=os.path.join(PROJECTS, "ikarosu", "docs", "data",
                                                       "2026-11-27-dmk-readings-bottom-out.txt"))
    ap.add_argument("--stock-rfb", default=os.path.join(PROJECTS, "ikarosu-rc1", "vendor", "C1HJ_verA012.rfb"))
    ap.add_argument("--ikarosu-rc1", default=newest(os.path.join(PROJECTS, "ikarosu-rc1", "firmware", "build",
                                                                 "ikarosu-rc1-*-c1hj.rfb")))
    ap.add_argument("--hhkb-sigma", type=float, default=4.0)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    ap.add_argument("--only", help="comma-separated configurations (default: all)")
    ap.add_argument("--only-jobs", help="comma-separated jobs (default: all)")
    ap.add_argument("--work", default=os.path.join(tempfile.gettempdir(), "openhhkb-sensing-compare"),
                    help="emulator snapshots and job logs (outside the repository)")
    ap.add_argument("--keep", action="store_true", help="skip jobs whose result file exists")
    ap.add_argument("--cfg")
    ap.add_argument("--curve")
    ap.add_argument("--job")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "job":
        sys.path.insert(0, HERE)
        run_job(a)
        return
    if a.cmd == "report":
        import report2
        report2.main(OUT)
        return
    if not a.eeprom:
        ap.error("--eeprom is required")
    os.makedirs(a.work, exist_ok=True)
    rc1_dir, rc1_state = snapshot("rc1-emu", a.work)
    hyb_dir, hyb_state = snapshot("hybrid-emu", a.work)
    inputs = {"hhkb_hfb": a.hhkb_hfb, "ikarosu_hfb": a.ikarosu_hfb, "eeprom": a.eeprom, "readings": a.readings,
              "stock_rfb": a.stock_rfb, "ikarosu_rc1": a.ikarosu_rc1}
    manifest = {
        "started": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "emulators": {"rc1-emu": rc1_state, "hybrid-emu": hyb_state},
        "sensing_compare_tree_sha256": tree_hash(HERE),
        "inputs": {k: {"sha256": sha256(v), "name": os.path.basename(v) if k != "eeprom" else "eeprom (6 KiB)"}
                   for k, v in inputs.items()},
        "versions": {"ikarosu": image_version(a.ikarosu_hfb), "ikarosu-rc1": os.path.basename(a.ikarosu_rc1)},
        "configs": CONFIGS, "curves": CURVES, "jobs": JOBS, "hhkb_sigma": a.hhkb_sigma,
        "python": sys.version.split()[0],
    }
    os.makedirs(OUT, exist_ok=True)
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    cfgs = a.only.split(",") if a.only else list(CONFIGS)
    jobs = a.only_jobs.split(",") if a.only_jobs else list(JOBS)
    todo = [(c, cv, j) for c in cfgs for cv in CURVES for j in jobs]
    todo.sort(key=lambda x: -COST[x[0]] * JOB_LEN[x[2]])
    env = dict(os.environ, OPENHHKB_RC1_EMU=rc1_dir, OPENHHKB_HYBRID_EMU=hyb_dir, PYTHONHASHSEED="0")
    logs = os.path.join(a.work, "logs")
    os.makedirs(logs, exist_ok=True)

    def one(item):
        c, cv, j = item
        out = os.path.join(OUT, f"{c}-{cv}", f"{j}.json")
        if a.keep and os.path.exists(out):
            return item, 0, 0.0
        t = time.time()
        cmd = [sys.executable, os.path.abspath(__file__), "job", "--cfg", c, "--curve", cv, "--job", j, "--out", out,
               "--eeprom", a.eeprom, "--hhkb-hfb", a.hhkb_hfb, "--ikarosu-hfb", a.ikarosu_hfb,
               "--readings", a.readings, "--stock-rfb", a.stock_rfb, "--ikarosu-rc1", a.ikarosu_rc1,
               "--hhkb-sigma", str(a.hhkb_sigma)]
        with open(os.path.join(logs, f"{c}-{cv}-{j}.log"), "w") as lf:
            rc = subprocess.run(cmd, env=env, stdout=lf, stderr=subprocess.STDOUT, cwd=HERE).returncode
        dt = time.time() - t
        print(f"{'ok ' if rc == 0 else 'ERR'} {c}-{cv}/{j} {dt / 60:.1f} min", flush=True)
        return item, rc, dt

    with ThreadPoolExecutor(a.jobs) as ex:
        done = list(ex.map(one, todo))
    manifest["finished"] = time.strftime("%Y-%m-%d %H:%M:%S %z")
    manifest["failed"] = [f"{c}-{cv}/{j}" for (c, cv, j), rc, _ in done if rc]
    # the emulators must not have been edited under us: the snapshot was used, but say if the tree moved on
    manifest["emulators_at_end"] = {s: emulator_state(s)["tree_sha256"] for s in ("rc1-emu", "hybrid-emu")}
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    sys.path.insert(0, HERE)
    import report2
    report2.main(OUT)


if __name__ == "__main__":
    main()
