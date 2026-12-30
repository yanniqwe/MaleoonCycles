# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Blender tests only. No remote devices, external queues or network adapters."""
import argparse
import json
from pathlib import Path

import numpy as np

from check import check, field, invoke

RGB_TOLERANCE = 1e-5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stock", "installed", "out"):
        parser.add_argument("--"+name, required=True, type=Path)
    parser.add_argument("--binding", required=True, choices=("extension", "builtin"))
    parser.add_argument("--strict-cpu", action="store_true",
                        help="Fail after writing results if any linear RGB channel differs by more than 1e-5")
    a = parser.parse_args()
    check(a.stock.resolve() != a.installed.resolve(), "Use separate installations")
    out = a.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    invoke(a.stock, "scene.py", "--mobile", out)
    invoke(a.stock, "orbit.py", out/"orbit.blend")
    rows = []
    binding = "_cycles" if a.binding == "builtin" else "cycles._mc_verify"
    for name, case in [("stage", "scene"), ("shift", "prefs"), ("stage", "edited"),
                       ("stage", "zero"), ("orbit", "prefs")]:
        src = out/(name+".blend")
        label = name+"-"+case
        cpu = out/(label+"-cpu")
        gpu = out/(label+"-gpu")
        control = invoke(a.stock, "local_frame.py", "CPU", case, cpu, scene=src)
        actual = invoke(a.installed, "local_frame.py", "VK_LOCAL", case, gpu, scene=src)
        check("MC_STATS" not in control and "MC_DEVICE" not in control, "Bad CPU control")
        stats = json.loads(field(actual, "MC_STATS "))
        check(stats["binding"] == binding and stats["device"] == "VK_LOCAL" and
              stats["in_process"] and stats["route"] == "local", "Wrong device or binding")
        check(actual.count("MC_DEVICE VK_LOCAL ") == 1 and actual.count("MC_HOST ") == 1,
              "Expected one native work item per frame")
        check(min(stats[k] for k in ("samples", "boxes", "triangles", "diffuse", "shadows", "blocked")) > 0,
              "Missing GPU work")
        for k in ("continuations", "secondary"):
            check((stats[k] == 0) == (case == "zero"), "Incorrect bounce control")
        cpu_pixels = np.load(cpu.with_suffix(".npy"))
        gpu_pixels = np.load(gpu.with_suffix(".npy"))
        check(cpu_pixels.shape == gpu_pixels.shape and cpu_pixels.ndim == 3 and cpu_pixels.shape[2] == 3,
              "Expected matching RGB frames")
        check(np.isfinite(cpu_pixels).all() and np.isfinite(gpu_pixels).all(), "Non-finite frame")
        check(stats["samples"] == np.prod(gpu_pixels.shape[:2]) * (4 if name == "stage" else 16),
              "Incomplete sample count")
        diff = np.abs(cpu_pixels.astype(np.float64)-gpu_pixels)
        row = dict(case=label, cpu_s=float(field(control, "MC_TIME ")), gpu_s=float(field(actual, "MC_TIME ")),
                   mae=float(diff.mean()), peak=float(diff.max()),
                   over_1e5=int((diff.max(2) > RGB_TOLERANCE).sum()), **stats)
        print(json.dumps(row), flush=True)
        rows.append(row)
        if case == "edited":
            check(not np.array_equal(gpu_pixels, np.load(out/"stage-scene-gpu.npy")), "Stale pixels")
            log = invoke(a.installed, "local_frame.py", "VK_LOCAL", "reopen", out/"reopen",
                         scene=gpu.with_suffix(".blend"))
            check(json.loads(field(log, "MC_STATS "))["binding"] == binding and
                  np.array_equal(gpu_pixels, np.load(out/"reopen.npy")), "Saved scene mismatch")
    failures = {"disabled": "GPU disabled", "dof": "camera", "adaptive": "Disable denoise",
                "limit": "Local GPU limit", "unset": "Choose a GPU", "unavailable": "GPU unavailable"}
    for test, why in failures.items():
        log = invoke(a.installed, "local_frame.py", "VK_LOCAL", test, out/test,
                     scene=out/"stage.blend", failure=why)
        check("MC_DEVICE " not in log, "Unexpected queue on a rejected request")
    live = out/"switch"
    live.mkdir()
    log = invoke(a.installed, "switch.py", "VK_LOCAL", live, scene=out/"stage.blend")
    check("MC_SWITCH_OK" in log and log.count("MC_DEVICE VK_LOCAL ") == 3 and
          log.count("MC_STATS ") == 3 and "MC_ERROR" not in log, "Live scene or device switch failed")
    cpu_only = log.split("MC_BEGIN stock", 1)[1].split("MC_END stock", 1)[0]
    check("MC_DEVICE" not in cpu_only and "MC_STATS" not in cpu_only, "CPU control was misrouted")
    mismatches = [row["case"] for row in rows if row["over_1e5"]]
    report = dict(frames=rows, rejected=list(failures), switched=True, saved_edit_reopened=True,
                  cpu_rgb_tolerance=RGB_TOLERANCE, strict_cpu_passed=not mismatches,
                  strict_cpu_failures=mismatches)
    (out/"results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Verified live edits, explicit CPU/GPU switching and reopening a saved GPU scene")
    print(f"Strict CPU comparison at {RGB_TOLERANCE:g} failed for {len(mismatches)}/{len(rows)} frames")
    if a.strict_cpu and mismatches:
        raise SystemExit("Strict CPU comparison failed for " + ", ".join(mismatches))


if __name__ == "__main__":
    main()
