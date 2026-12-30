# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise fresh Blender requests. Never send a job or accept desktop pixels as Maleoon."""
import argparse
import ctypes as ct
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import time

import numpy as np

sys.dont_write_bytecode = True
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from bridge.application import ENVELOPE, unpack_response
from bridge import KEYS
from tools.receive import deliver


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def response(packet, pin, rc=0, film=b""):
    image_id = sha256(film).digest() if film else bytes(32)
    return ENVELOPE.pack(b"MCAPP001", rc, len(film)//4, 1, 0, pin, sha256(packet).digest(),
                         image_id, 1) + film


def negative_tests(packet, pin, film):
    failure = response(packet, pin, rc=8)
    desktop = response(packet, pin, film=film)
    cases = [
        (failure[:127], "Short"), (failure, "status 8"), (b"Z"+failure[1:], "protocol"),
        (failure[:16]+bytes(4)+failure[20:], "protocol"),
        (failure[:24]+bytes(32)+failure[56:], "Wrong application"),
        (failure[:56]+bytes(32)+failure[88:], "Wrong application"),
        (response(packet, pin, rc=2, film=film), "returned pixels"),
        (desktop[:-4], "length"), (desktop+b"x", "length"),
        (desktop[:-1]+bytes([desktop[-1]^1]), "hash mismatch"),
        (desktop, "misrouted"),
    ]
    for data, reason in cases:
        try:
            unpack_response(packet, data, pin.hex(), KEYS)
        except (RuntimeError, ValueError) as exc:
            check(reason in str(exc), f"{reason} expected, received {exc}")
        else:
            raise RuntimeError("Invalid application response accepted")
    print("Rejected", len(cases), "invalid or wrong-route envelopes")


def test(args, root):
    pin = sha256(args.arm.read_bytes()).digest()
    dll = ct.CDLL(str(args.desktop.resolve()))
    submit = dll.mc_cycles_v1
    submit.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
    submit.restype = ct.c_int
    issued = []
    cases = [("driver", "Maleoon returned status 8"), ("desktop", "Stale or misrouted film"),
             ("app_disabled", "Maleoon disabled in Cycles preferences"),
             ("app_offline", "Configure MC_APP_DIR and MC_APP_LIBRARY_SHA256")]
    for case, reason in cases:
        spool = root/case
        spool.mkdir()
        output = root/("render-"+case)
        env = dict(os.environ, MC_NO_PAIR="1", MC_APP_DIR=str(spool.resolve()), MC_APP_LIBRARY_SHA256=pin.hex(),
                   MC_APP_TIMEOUT="30")
        for key in ("MC_HDC", "MC_TARGET", "MC_PAIR_DIR", "MC_APP_RECEIPT"):
            env.pop(key, None)
        if case == "app_offline":
            env.pop("MC_APP_DIR")
        preference = case != "driver"
        expect_request = case in ("driver", "desktop")
        cmd = [args.blender, "-b", "--factory-startup", "--disable-autoexec", "-t", "4", args.scene,
               "--python-exit-code", "9", "-P", here/"render.py", "--", "GPU" if preference else "MALEOON",
               output, ("app_live" if case == "desktop" else case)]
        with (root/(case+".log")).open("wb") as log:
            process = sp.Popen(cmd, stdout=log, stderr=sp.STDOUT, env=env,
                               creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
            try:
                deadline = time.monotonic()+60
                while process.poll() is None and time.monotonic() < deadline:
                    requests = list(spool.glob("*/request.mc"))
                    if requests:
                        check(expect_request, "Disabled or unavailable device sent a request")
                        request, = requests
                        tag = request.parent.name
                        packet = request.read_bytes()
                        check(packet[:8] == b"MCINPUT1" and tag == packet[8:24].hex(), "Request mismatch")
                        check(tag not in issued, "Reused job")
                        issued.append(tag)
                        if case == "desktop":
                            w, h = map(int, struct.unpack_from("<ff", packet, 24))
                            out = np.full(32+4*w*h, np.nan, dtype="<f4")
                            check(submit(packet, len(packet)//4, out.ctypes.data, out.size) == 0, "Desktop job")
                            check(out[1] == 0 and np.isfinite(out).all(), "Expected actual desktop rendering")
                            negative_tests(packet, pin, out.tobytes())
                            data = response(packet, pin, film=out.tobytes())
                        else:
                            data = response(packet, pin, rc=8)
                        tmp = spool/"return.part"
                        tmp.write_bytes(data)
                        dest = spool/(tag+".mcf")
                        try:
                            deliver(spool, pin.hex(), tmp)
                        except (RuntimeError, ValueError) as exc:
                            check(reason in str(exc), str(exc))
                        else:
                            raise RuntimeError("Unexpected delivery success")
                        if case == "desktop":
                            check(not dest.exists(), "Desktop film forwarded")
                            tmp.rename(dest)  # Bypass the receiver to exercise Blender's own guard.
                        else:
                            check(dest.read_bytes() == data, "Failure response not relayed")
                            try:
                                deliver(spool, pin.hex(), tmp)
                            except FileExistsError:
                                pass
                            else:
                                raise RuntimeError("Duplicate delivery allowed")
                        check(not [p for p in spool.glob("*.part") if p != tmp], "Temporary files left behind")
                        break
                    time.sleep(.05)
                process.wait(timeout=60)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        result = (root/(case+".log")).read_text(errors="replace")
        check(("MC_APP_PREF MC_APP" in result) == preference and
              bool(list(spool.glob("*/request.mc"))) == expect_request and
              process.returncode != 0 and ("MC_REQUEST" in result) == expect_request and reason in result and
              "MC_STATS" not in result and not output.with_suffix(".exr").exists(), result[-1500:])
        print("Blender rejected:", reason)
    check(len(issued) == 2, "Missing live request")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["blender", "scene", "desktop", "arm"]:
        p.add_argument("--"+name, type=Path, required=True)
    with tempfile.TemporaryDirectory() as directory:
        test(p.parse_args(), Path(directory))
