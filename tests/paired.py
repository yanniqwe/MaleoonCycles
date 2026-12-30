# SPDX-License-Identifier: GPL-3.0-or-later
"""Create two fresh controls and, only with --pair, send those scenes to the paired tablet."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from check import check, field, flags, here


def errors(image, reference):
    ref = np.load(reference, allow_pickle=False)
    check(image.shape == ref.shape and np.isfinite(ref).all() and np.isfinite(image).all(), "Bad film")
    diff = np.abs(image.astype('d')-ref)
    return dict(mae=float(diff.mean()), peak=float(diff.max()), rmse=float(np.sqrt((diff**2).mean())),
                over_1e5=int(np.sum(diff.max(axis=2) > .00001)),
                worst_yxc=list(map(int, np.unravel_index(diff.argmax(), diff.shape))))


def render(a, name, device, desktop):
    prefix = a.out/(name+"-tablet")
    cmd = [a.installed, "-b", "--factory-startup", "--disable-autoexec", "-t", "4", a.out/(name+".blend"),
           "--python-exit-code", "9", "-P", here/"render.py", "--", device, prefix, "app_tls"]
    env = {k:v for k,v in os.environ.items() if not k.startswith("MC_")}
    env.update(MC_PAIR_DIR=str(a.pair.resolve()))
    p = subprocess.run(cmd, creationflags=flags, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=180, env=env)
    text = p.stdout.decode(errors="replace")
    check(p.returncode == 0 and text.count("MC_STATS ") == 1 and "MC_ERROR" not in text, text[-1400:])
    stats = json.loads(field(text, "MC_STATS "))
    check(stats["route"] == "maleoon" and stats["transport"] == "tls" and stats["application_status"] == 0,
          "No confirmed Maleoon response")
    check(field(text, "MC_EXR ") == stats["rgba_sha256"], "Combined EXR differs from returned film")
    check(stats["samples"] == desktop["samples"], "Sample count mismatch")
    for key in ("boxes", "triangles", "diffuse", "shadows", "blocked", "continuations", "secondary"):
        check(stats[key] > 0, "Missing stage "+key)
    image = np.load(str(prefix)+".npy", allow_pickle=False)
    row = dict(scene=name, seconds=float(field(text, "MC_TIME ")), **stats,
               cpu=errors(image, a.out/(name+"-full-CPU.npy")),
               desktop=errors(image, a.out/(name+"-full-GPU.npy")))
    row["strict_cpu_pass"] = row["cpu"]["over_1e5"] == 0
    (a.out/(name+"-tablet.json")).write_text(json.dumps(row, indent=2), encoding="utf-8")
    print(json.dumps(row), flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("stock", "installed", "out"):
        parser.add_argument("--"+key, required=True, type=Path)
    parser.add_argument("--pair", type=Path, help="Send exactly two public scenes to this paired endpoint")
    parser.add_argument("--strict", action="store_true", help="Fail if any CPU channel error exceeds 0.00001")
    a = parser.parse_args()
    if a.strict and not a.pair:
        parser.error("--strict needs a real device run")
    if a.pair and not (a.pair/"peer.json").is_file():
        parser.error("Missing pairing directory")
    subprocess.run([sys.executable, "-B", here/"check.py", "--prepare-mobile", "--stock", a.stock,
                    "--installed", a.installed, "--out", a.out], creationflags=flags, check=True)
    if not a.pair:
        return
    controls = json.loads((a.out/"desktop.json").read_text())
    rows = [render(a, row["name"], device, row) for row, device in zip(controls, ("MALEOON", "GPU"), strict=True)]
    check(len({row["input_sha256"] for row in rows}) == 2 and
          len({row["output_sha256"] for row in rows}) == 2, "Repeated response")
    if a.strict and not all(r["strict_cpu_pass"] for r in rows):
        raise SystemExit("Strict CPU comparison failed. See the individual measurements.")


if __name__ == "__main__":
    main()
