# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the shared-library path against a native Device/Queue executable."""
from pathlib import Path
import ctypes as ct
import hashlib
import struct
import subprocess
import sys
import tempfile

import numpy as np


def check(ok, label):
    if not ok:
        raise ValueError(label)


def test(lib, exe, packet, host=False):
    dll = ct.CDLL(str(lib.resolve()))
    if host:
        check(dll.mc_host_probe() == 1, "missing desktop device")
    code = dll.mc_host_render if host else dll.mc_cycles_v1
    code.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
    code.restype = ct.c_int
    updates = []
    abort_at = [1]
    if host:
        callback = ct.CFUNCTYPE(ct.c_int, ct.c_uint32)
        code.argtypes += [callback]
        native = code

        @callback
        def progress(done):
            updates.append(done)
            return int(done == abort_at[0])

        def code(*args):
            return native(*args, progress)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from bridge import KEYS
    from bridge.application import decode
    raw = packet.read_bytes()
    w, h, spp, depth = map(int, struct.unpack_from("<4f", raw, 24))
    out = np.full(32+4*w*h, np.nan, dtype="<f4")
    size = len(raw)//4
    check(code(raw, size-1, out.ctypes.data, out.size) == 5, "bad length")
    check(code(raw, size, out.ctypes.data, out.size-1) == 5, "short output")
    check(code(b"X"+raw[1:], size, out.ctypes.data, out.size) == 2, "wrong magic")
    check(code(raw[:24]+struct.pack("<f", float("inf"))+raw[28:], size,
               out.ctypes.data, out.size) == 3, "infinite input")
    if host:
        check(code(raw, size, out.ctypes.data, out.size) == 8 and updates == [0, 1], "cancel after first sample")
        abort_at[0] = -1
    check(np.isnan(out).all(), "output modified on failure")
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp)/"out"
        p = subprocess.run([exe, "local", packet, dst], capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
        check(b"MC_DEVICE VK_LOCAL Device::create DeviceQueue::enqueue mc_trace synchronized" in p.stderr,
              "missing queue receipt")
        film = dst.read_bytes()
    check(film[8:24] == raw[8:24], "film token")
    for _ in range(2):
        updates.clear()
        out[:] = np.nan
        check(code(raw, size, out.ctypes.data, out.size) == 0, "library render")
        if host:
            check(updates[0] == 0 and updates[-1] == spp and
                  all(1 <= b-a <= 8 for a, b in zip(updates, updates[1:])), "sample ranges")
        check(np.isfinite(out).all() and out[:6].tolist() == [5101, 0, w, h, spp, depth], "header")
        check(out[8:16].tolist() == list(struct.unpack_from("<8H", raw, 8)), "nonce")
        counts = tuple(int(lo)+65536*int(hi) for lo, hi in out[16:32].reshape(8, 2))
        check(counts == struct.unpack_from("<8Q", film, 36), "counts differ")
        check(out[32:].tobytes() == film[100:], "film differs")
        decode(raw, out, KEYS, mobile=False)
        stale = bytearray(raw)
        stale[8] ^= 1
        for request, mobile in ((raw, True), (stale, False)):
            try:
                decode(request, out, KEYS, mobile=mobile)
            except ValueError as error:
                check("misrouted" in str(error), "wrong failure")
            else:
                raise ValueError("accepted a wrong device or stale result")
    print("PASS", counts, hashlib.sha256(film[100:]).hexdigest())


if __name__ == "__main__":
    host = sys.argv[1] == "--host"
    test(*map(Path, sys.argv[2 if host else 1:]), host=host)
