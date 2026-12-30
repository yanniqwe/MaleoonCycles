# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the paired transport with ephemeral loopback certificates and a real desktop GPU."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tools.pair import create
from bridge.application import ENVELOPE
from bridge.link import exchange
from bridge.scene import require


def receive(conn, size):
    raw = bytearray()
    while len(raw) < size:
        chunk = conn.recv(min(size-len(raw), 8192))
        require(chunk, "unexpected EOF at server")
        raw.extend(chunk)
    return bytes(raw)


def context(root):
    pair = json.loads((root/"tablet.json").read_text())
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(cadata=pair["ca"])
    for key in ("key", "cert"):
        (root/key).write_text(pair[key], encoding="ascii")
    ctx.load_cert_chain(root/"cert", root/"key")
    return ctx, bytes.fromhex(pair["token"]+pair["library"])


def listen():
    s = socket.socket()
    s.settimeout(20)
    import ipaddress
    s.bind((str(ipaddress.IPv4Address(0x7f000001)), 0))
    s.listen(1)
    return s


def server(listener, ctx, expected, submit, cases):
    result = []
    for case in cases:
        raw, _ = listener.accept()
        with raw:
            raw.settimeout(12)
            with ctx.wrap_socket(raw, server_side=True) as conn:
                conn.sendall(b"MCOPEN01")
                head = receive(conn, 76)
                require(head[:72] == b"MCLINK01"+expected, "wrong peer")
                n, = struct.unpack_from("<I", head, 72)
                require(248 <= n <= 524408 and (n-120) % 128 == 0, "size")
                if case == "bad_pin":
                    conn.sendall(b"MCREADY1"+bytes(32))
                    require(not conn.recv(1), "client leaked a scene before checking library")
                    continue
                conn.sendall(b"MCREADY1"+expected[-32:])
                packet = receive(conn, n)
                require(packet[:8] == b"MCINPUT1", "bad request")
                if case == "drop":
                    continue
                if case == "stall":
                    time.sleep(1.3)
                    continue
                w, h = map(int, struct.unpack_from("<ff", packet, 24))
                pixels = np.full(32+4*w*h, np.nan, dtype="<f4")
                if case == "error":
                    rc, film = 8, b""
                else:
                    rc = submit(packet, n//4, pixels.ctypes.data, pixels.size)
                    require(rc == 0 and pixels[1] == 0 and np.isfinite(pixels).all(), "desktop render")
                    film = pixels.tobytes()
                digest = sha256(film).digest() if film else bytes(32)
                header = ENVELOPE.pack(b"MCAPP001", rc, len(film)//4, 1, 0, expected[-32:],
                                       sha256(packet).digest(), digest, 0)
                for buf in (header[:3], header[3:47], header[47:], film[:31], film[31:]):
                    if buf:
                        conn.sendall(buf)
                require(receive(conn, 8) == b"MCGOT001", "missing delivery acknowledgement")
                result.append((packet, pixels[32:]))
    return result


class Engine:
    def __init__(self, cancel=False):
        self.cancel, self.waiting = cancel, False

    def update_stats(self, title, label):
        self.waiting = "Waiting" in label

    def test_break(self):
        return self.waiting and self.cancel


def test(a, folder, listener, pool):
    pair = folder/"pair"
    ip, port = listener.getsockname()
    create(pair, ip, port, sha256(a.desktop.read_bytes()).digest())
    tls, expected = context(pair)
    submit = ct.CDLL(str(a.desktop.resolve())).mc_cycles_v1
    submit.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
    submit.restype = ct.c_int
    env = {k:v for k,v in os.environ.items() if not k.startswith("MC_")}
    env.update(MC_PAIR_DIR=str(pair), MC_APP_TIMEOUT="15")
    cmd = [a.blender, "-b", "--factory-startup", "--disable-autoexec", "-t", "4", a.scene,
           "--python-exit-code", "9", "-P"]

    def invoke(script, *args):
        p = subprocess.run([*cmd, HERE/script, "--", *args], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60, env=env,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return p.returncode, p.stdout.decode(errors="replace")

    task = pool.submit(server, listener, tls, expected, submit, ["initial", "edited"])
    code, log = invoke("loop_render.py", folder)
    require(code == 0 and log.count("MC_STATS ") == 2 and log.count("desktop-loopback") == 2, log[-1500:])
    rows = task.result()
    for (packet, rgba), name in zip(rows, ["initial", "edited"], strict=True):
        require(np.array_equal(np.load(folder/(name+".npy")), rgba), "Combined changed returned pixels")
    require(rows[0][0][8:24] != rows[1][0][8:24] and rows[0][0][24:] != rows[1][0][24:] and
            np.abs(rows[0][1]-rows[1][1]).mean() > .001, "stale or reused frame")
    print("PASS two desktop TLS frames, live geometry edit, exact float EXR")
    for case, route, reason in [("desktop", "MALEOON", "Stale or misrouted film"),
                                ("error", "GPU", "Maleoon returned status 8")]:
        task = pool.submit(server, listener, tls, expected, submit, [case])
        dest = folder/case
        code, log = invoke("render.py", route, dest, "app_tls")
        require(code != 0 and reason in log and "MC_STATS" not in log and
                not dest.with_suffix(".exr").exists(), log[-1500:])
        task.result()
        print("Blender rejected", reason)
    with patch.dict(os.environ, env, clear=True):
        for case, cancel, reason in [("bad_pin", False, "declined"), ("drop", False, "disconnect"),
                                     ("stall", True, "cancelled"), ("stall", False, "timed out")]:
            task = pool.submit(server, listener, tls, expected, submit, [case])
            try:
                exchange(rows[0][0], Engine(cancel), 1)
            except (OSError, ValueError) as exc:
                require(reason in str(exc) or (case == "drop" and isinstance(exc, OSError)), str(exc))
                print("Rejected", reason)
            else:
                raise RuntimeError("unexpected transport success")
            task.result()
        peer = pair/"peer.json"
        info = json.loads(peer.read_text())
        info["certificate"] = "0"*64
        peer.write_text(json.dumps(info))

        def no_packet():
            raw, _ = listener.accept()
            try:
                with raw, tls.wrap_socket(raw, server_side=True) as conn:
                    conn.settimeout(2)
                    require(not conn.recv(1), "untrusted certificate received data")
            except (ConnectionAbortedError, ConnectionResetError, ssl.SSLEOFError):
                # Windows can reset the session during the server's last handshake write.
                # The client must still report the exact certificate pin failure below.
                pass

        task = pool.submit(no_packet)
        try:
            exchange(rows[0][0], Engine(), 2)
        except ValueError as exc:
            require("certificate" in str(exc), str(exc))
        else:
            raise RuntimeError("wrong certificate accepted")
        task.result()
        print("PASS wrong certificate received no job")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("blender", "scene", "desktop"):
        parser.add_argument("--"+arg, type=Path, required=True)
    with tempfile.TemporaryDirectory() as folder, listen() as listener, ThreadPoolExecutor(1) as pool:
        test(parser.parse_args(), Path(folder), listener, pool)
