# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a live library result against the exact job and compare linear RGB."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(packet, film, cpu, *, desktop=False):
    require(packet[:8] == b"MCINPUT1" and len(packet) >= 248, "packet")
    w, h, spp, depth = struct.unpack_from("<4f", packet, 24)
    triangles, = struct.unpack_from("<f", packet, 24+15*4)
    require(all(x.is_integer() for x in (w, h, spp, depth, triangles)), "fractional shape")
    w, h, spp, depth, triangles = map(int, (w, h, spp, depth, triangles))
    require(1 <= w <= 256 and 1 <= h <= 144 and 1 <= spp <= 16 and
            0 <= depth <= 6 and 1 <= triangles <= 4096, "input bounds")
    count = 4*(30+32*triangles)
    require(len(packet) == count or (len(packet) == count+8 and packet[-8:] == bytes(8)),
            "packet length or padding")
    require(len(film) == 4*(32+4*w*h), "film length")
    f = np.frombuffer(film, "<f4")
    require(np.isfinite(f).all() and f[7] >= 0, "nonfinite or invalid seconds")
    require(f[:7].tolist() == [5101, int(not desktop), w, h, spp, depth, triangles],
            "wrong route, job shape or ABI")
    require(f[8:16].tolist() == list(struct.unpack_from("<8H", packet, 8)), "job token")
    counts = {}
    for i, key in enumerate("samples boxes triangles diffuse shadows blocked continuations secondary".split()):
        lo, hi = map(float, f[16+2*i:18+2*i])
        require(lo.is_integer() and hi.is_integer() and 0 <= lo < 65536 and 0 <= hi < 2**24, key)
        counts[key] = int(lo)+65536*int(hi)
    require(counts["samples"] == w*h*spp and counts["boxes"] >= counts["samples"],
            "coverage")
    require(counts["secondary"] <= counts["continuations"] and counts["blocked"] <= counts["shadows"],
            "counter consistency")
    image = f[32:].reshape(h, w, 4)
    require(np.all(image[:, :, 3] == 1), "alpha")
    require(cpu.shape == (h, w, 3) and np.isfinite(cpu).all(), "reference")
    diff = np.abs(image[:, :, :3].astype(np.float64)-cpu)
    worst = [int(n) for n in np.unravel_index(diff.argmax(), diff.shape)]
    return dict(worst_yxc=worst, rmse=float(np.sqrt(np.mean(diff**2))),
                over_1e5=int((diff.max(2) > 1e-5).sum()), route="desktop" if desktop else "maleoon", worker_s=float(f[7]),
                packet_sha256=hashlib.sha256(packet).hexdigest(),
                film_sha256=hashlib.sha256(film).hexdigest(), **counts,
                mae=float(diff.mean()), peak=float(diff.max()),
                above=int(np.sum(diff.max(2) > .1)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("packet", "film", "cpu"):
        p.add_argument(name, type=Path)
    p.add_argument("--desktop", action="store_true", help="Require desktop route, never accept Maleoon")
    p.add_argument("--local-reference", type=Path, help="Also report error against desktop Vulkan RGB")
    p.add_argument("--strict", action="store_true", help="Fail when any RGB component differs from CPU by more than 1e-5")
    p.add_argument("--library-sha256", help="Required for standalone application responses")
    args = p.parse_args()
    packet = args.packet.read_bytes()
    film = args.film.read_bytes()
    app = {}
    if film.startswith(b"MCAPP001") or args.library_sha256:
        import sys
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from bridge import KEYS
        from bridge.application import ENVELOPE, unpack_response
        require(args.library_sha256 and not args.desktop, "Expected pinned Maleoon app library")
        _, stats = unpack_response(packet, film, args.library_sha256, KEYS)
        app = {key: stats[key] for key in ("application_status", "library_us", "library_sha256")}
        film = film[ENVELOPE.size:]
    metrics = compare(packet, film, np.load(args.cpu, allow_pickle=False), desktop=args.desktop)
    metrics.update(app)
    metrics["strict_cpu_pass"] = metrics["over_1e5"] == 0
    if args.local_reference:
        control = compare(packet, film, np.load(args.local_reference, allow_pickle=False), desktop=args.desktop)
        metrics.update({"local_"+name: control[name] for name in ("mae", "peak", "above", "over_1e5", "worst_yxc", "rmse")})
    print(json.dumps(metrics, indent=2))
    if args.strict and not metrics["strict_cpu_pass"]:
        raise SystemExit("Strict CPU comparison failed")
