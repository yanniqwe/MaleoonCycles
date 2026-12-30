# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the compiled Windows worker, not an emulated renderer."""
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import decode, HEADER


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected rejection")


def main(worker, tmp):
    token = secrets.token_bytes(16)
    src, dst = tmp/"场景 input.mc", tmp/"渲染 film.bin"
    # Single, front-facing triangle, a blue sky and a point light.
    header = [13, 9, 9, 1, 0, 0, 0, .01, -1, -1, -1, 100, 2, 0, 0, 1,
              0, 2, 0, 17, .02, .08, .24, 0, 0, 0, 0, 0, 70, 70, 70, 0]
    node = [-1, -1, -2, 1, 1, 1, -2, 0]
    triangle = [-1, -1, -2, 0, 2, 0, 0, 0, 1, 2, 0, 0, .8, .1, .1, 0]

    def packet():
        return b"MCINPUT1"+token+struct.pack("<56f", *header, *node, *triangle)

    def run(data, route="local", reason=None):
        if dst.exists():
            dst.unlink()
        src.write_bytes(data)
        p = subprocess.run([worker, route, src, dst], timeout=30, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if reason:
            if not (p.returncode and reason in p.stderr and not dst.exists()):
                raise RuntimeError(p.stderr)
        elif p.returncode:
            raise RuntimeError(p.stderr)
        else:
            return dst.read_bytes()

    run(packet()[:-4], reason=b"Bad payload length")
    node[3] = 0
    run(packet(), reason=b"Bad packet integer")
    node[3] = 1
    node[-1] = 1
    run(packet(), reason=b"Bad packet integer")
    node[-1] = 0
    run(packet(), "cpu", b"Unknown target")
    run(packet(), "maleoon", b"NO_MALEOON")

    def read(data, nonce=token, route=False):
        return decode(data, nonce, route, 13, 9, 9)

    film = run(packet())
    rgba, stats = read(film)
    duplicate = subprocess.run([worker, "local", src, dst], capture_output=True, timeout=60,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not duplicate.returncode or b"Film write failed" not in duplicate.stderr or dst.read_bytes() != film:
        raise AssertionError("Existing film was overwritten or not explicitly refused")
    if not stats["diffuse"] or not stats["shadows"]:
        raise AssertionError(stats)
    rejected(lambda: read(film, secrets.token_bytes(16)))
    rejected(lambda: read(film, route=True))
    rejected(lambda: read(film[:-1]))
    rejected(lambda: read(film[:HEADER.size] + struct.pack("<f", float("nan")) + film[HEADER.size+4:]))
    triangle[-4:-1] = [.1, .8, .1]
    changed, _ = read(run(packet()))
    i = 4*(4*13+6)
    if not (rgba[i] > rgba[i+1] and changed[i] < changed[i+1] and changed[:4] == rgba[:4]):
        raise AssertionError("No localized material response")
    print("PASS: GPU material change, framing, BVH bounds, route, stale and invalid results")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        main(Path(sys.argv[1]).resolve(), Path(temp))
