# SPDX-License-Identifier: GPL-3.0-or-later
"""Run both real Blender processes. Never contacts a tablet unless --maleoon is set."""
import argparse
import json
import os
from pathlib import Path
import subprocess

import numpy as np

here = Path(__file__).resolve().parent
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def invoke(exe, script, *args, scene=None, failure=None, remote=False):
    cmd = [exe, "-b", "-t", "4", "--factory-startup", "--disable-autoexec"]
    if scene:
        cmd.append(scene)
    cmd.extend(["--python-exit-code", "9", "-P", here/script, "--", *args])
    env = dict(os.environ, MC_NO_PAIR="1")
    for key in ("MC_APP_DIR", "MC_APP_TIMEOUT", "MC_APP_LIBRARY_SHA256", "MC_PAIR_DIR", "MC_APP_RECEIPT"):
        env.pop(key, None)
    if not remote:
        for key in ("MC_HDC", "MC_TARGET"):
            env.pop(key, None)
    if failure and args[-1] == "noapp":
        spool = Path(args[1]).resolve()
        spool.mkdir()
        env.update(MC_APP_DIR=str(spool), MC_APP_TIMEOUT="1", MC_APP_LIBRARY_SHA256="0"*64)
    if failure and "unavailable" in args:
        missing = str(Path(args[-1] if script == "local_frame.py" else args[1]).resolve().with_suffix(".json"))
        check(not Path(missing).exists(), "Driver override path must not exist")
        env.update(VK_DRIVER_FILES=missing, VK_ICD_FILENAMES=missing)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=750,
                       env=env, creationflags=flags)
    text = p.stdout.decode(errors="replace")
    if failure:
        check(p.returncode != 0 and "MC_ERROR" in text and failure in text and
              "MC_STATS" not in text and not Path(str(args[1])+".exr").exists(), text[-1600:])
        print("Rejected:", failure, flush=True)
    else:
        check(p.returncode == 0, text[-1800:])
    return text


def field(text, prefix):
    value, = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
    return value


def compare(a, name, case):
    results = []
    stats = None
    for device, exe in (("CPU", a.stock), ("MALEOON" if a.maleoon else "GPU" if a.host else "VK_LOCAL", a.installed)):
        output = a.out / f"{name}-{case}-{device}"
        log = invoke(exe, "render.py", device, output, case, scene=a.out/(name+".blend"),
                     remote=a.maleoon and device == "MALEOON")
        results.append((np.load(str(output)+".npy"), float(field(log, "MC_TIME "))))
        if device != "CPU":
            stats = json.loads(field(log, "MC_STATS "))
            check(stats["route"] == ("maleoon" if a.maleoon else "local"), "Unexpected route")
            for key in ("samples", "boxes", "triangles", "diffuse", "shadows", "blocked"):
                check(stats[key] > 0, key)
            for key in ("continuations", "secondary"):
                check((stats[key] == 0) == (case == "direct"), key)
            if a.host:
                batches, samples = map(int, field(log, "MC_HOST RenderScheduler PathTraceWork RenderBuffers ").split())
                check(stats["in_process"] and 1 <= batches <= samples <= 8*batches
                      and samples*np.prod(results[-1][0].shape[:2]) == stats["samples"], "Scheduler coverage")
                stats["batches"] = batches
            if a.native or a.host:
                receipt = "MC_DEVICE VK_LOCAL Device::create DeviceQueue::enqueue mc_trace synchronized"
                check(log.count(receipt) == 1, "Missing or duplicate native submission")
                stats["native_queue"] = True
            print(*[s for s in log.splitlines() if "Vulkan GPU:" in s])
        else:
            check("MC_STATS" not in log, "Invalid CPU reference")
    (cpu, cpu_s), (gpu, gpu_s) = results
    diff = np.abs(cpu-gpu)
    row = dict(name=name, case=case, cpu_s=cpu_s, gpu_s=gpu_s, **stats,
               mae=float(diff.mean()), peak=float(diff.max()),
               above=int((diff.max(axis=2) > .1).sum()))
    print(json.dumps(row), flush=True)
    check(cpu.shape == gpu.shape and cpu.mean() > .02 and gpu.mean() > .02, "Empty or invalid image")
    if not a.prepare_mobile:
        check(diff.mean() < (.004 if case == "direct" else .012) and diff.max() < .25,
              "Reference tolerance exceeded")
    return row, gpu


def host_switch(installed, out):
    log = invoke(installed, "switch.py", out, scene=out/"stage.blend")
    check("MC_SWITCH_OK" in log and log.count("MC_STATS ") == 3 and
          log.count("MC_HOST RenderScheduler PathTraceWork RenderBuffers ") == 3, "Switch receipts")
    cpu = log.split("MC_BEGIN stock", 1)[1].split("MC_END stock", 1)[0]
    check("MC_STATS" not in cpu and "MC_HOST" not in cpu, "CPU choice did not isolate Cycles")
    print("PASS live edit, CPU switch and restored GPU film", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("stock", "installed", "out"):
        p.add_argument("--"+arg, type=Path, required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--maleoon", action="store_true", help="Send generated scenes to MC_TARGET")
    mode.add_argument("--native", action="store_true", help="Require one C++ desktop queue receipt per render")
    mode.add_argument("--host", action="store_true", help="Require Cycles GPU preferences and in-process scheduler")
    mode.add_argument("--prepare-mobile", action="store_true",
                      help="Generate two fresh app packets and desktop references only")
    mode.add_argument("--orbit", action="store_true",
                      help="Check a larger procedural scene on the desktop without contacting a tablet")
    a = p.parse_args()
    if a.orbit:
        a.prepare_mobile = True
    if a.prepare_mobile:
        a.host = True
    check(not a.stock.samefile(a.installed), "Supply separate Blender executables")
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=False)
    if a.prepare_mobile:
        if a.orbit:
            log = invoke(a.stock, "orbit.py", a.out/"orbit.blend")
            check(field(log, "ORBIT_TRIANGLES ") == "2936", "Unexpected Orbit geometry")
        else:
            invoke(a.stock, "scene.py", "--mobile", a.out)
        rows = []
        for name in (("orbit",) if a.orbit else ("stage", "shift")):
            packet = a.out/(name+".mc")
            invoke(a.stock, "packet.py", "--preserve-samples", packet, scene=a.out/(name+".blend"))
            row, _ = compare(a, name, "full")
            rows.append(row)
        (a.out/"desktop.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print("Prepared low-sample requests and desktop controls only. No device contacted.")
        return
    invoke(a.stock, "scene.py", a.out)
    rows = []
    for name, case in [("stage", "full"), ("shift", "full"), ("stage", "direct")]:
        row, image = compare(a, name, case)
        rows.append(row)
        if name == "stage" and case == "full":
            stage = image
        elif case == "direct":
            check(np.abs(stage-image).mean() > .005, "Bounce control ineffective")
    failures = [
        ("VK_LOCAL", "smooth", "Smooth shading"),
        ("VK_LOCAL", "dof", "perspective camera"),
        ("VK_LOCAL", "shader", "Linked Color"),
        ("VK_LOCAL", "area", "point light"),
        ("VK_LOCAL", "adaptive", "adaptive sampling"),
        ("MALEOON", "offline", "Maleoon is not paired" if a.host else "MC_HDC and MC_TARGET")
    ]
    if a.host:
        failures.append(("MALEOON", "noapp", "No response from the Maleoon application"))
        failures.append(("GPU", "disabled", "Vulkan GPU disabled"))
        failures.append(("GPU", "unavailable", "Vulkan GPU unavailable"))
        host_switch(a.installed, a.out)
    for device, case, reason in failures:
        if a.host and device == "VK_LOCAL":
            device = "GPU"
        invoke(a.installed, "render.py", device, a.out/case, case,
               scene=a.out/"stage.blend", failure=reason)
    (a.out/"summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print("PASS")


if __name__ == "__main__":
    main()
