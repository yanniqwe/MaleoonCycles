# SPDX-License-Identifier: GPL-3.0-or-later
"""One authenticated request per connection. No retries or proxy lookups."""
import errno
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import select
import socket
import ssl
import struct
import time

from .scene import require


def directory():
    if os.environ.get("MC_NO_PAIR") == "1":
        return None
    if "MC_PAIR_DIR" in os.environ:
        return Path(os.environ["MC_PAIR_DIR"])
    # Only a dedicated portable installation may activate implicit pairing.
    module = Path(__file__).resolve().parent
    if (module.name == "maleoon" and module.parent.name == "cycles" and
            module.parents[1].name == "addons_core"):
        root = module.parents[3]/"config"/"maleoon"
        if root.exists():
            return root
    return None


def exchange(packet, engine, timeout):
    from .application import ENVELOPE, read
    root = directory()
    require(root and root.is_absolute() and root.is_dir() and not root.is_symlink(),
            "Choose a valid private pairing directory")
    info = json.loads(read(root/"peer.json", 4096))
    ip = ipaddress.IPv4Address(info["address"])
    port = info["port"]
    secret = bytes.fromhex(info["token"])
    pin = bytes.fromhex(info["library"])
    require(info["version"] == 1 and not (ip.is_multicast or ip.is_unspecified or ip.is_reserved)
            and type(port) is int and 1024 <= port <= 65535 and len(secret) == len(pin) == 32,
            "Invalid Maleoon pairing")
    require(all(not (root/n).is_symlink() for n in ("ca.pem", "client.pem", "client-key.pem")),
            "Invalid pairing files")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=str(root/"ca.pem"))
    ctx.load_cert_chain(str(root/"client.pem"), str(root/"client-key.pem"))
    start = time.monotonic()
    end = start+timeout
    w, h = map(int, struct.unpack_from("<ff", packet, 24))
    maximum = 32+4*w*h

    def check():
        require(not engine.test_break(), "Maleoon render cancelled")
        require(time.monotonic() < end, "Maleoon connection timed out")

    def wait(s, writing):
        while True:
            check()
            r, w, errors = select.select([] if writing else [s], [s] if writing else [], [s], .1)
            require(not errors, "Maleoon connection refused")
            if r or w:
                return

    def io(fn, *args):
        while True:
            check()
            try:
                return fn(*args)
            except ssl.SSLWantReadError:
                wait(tls, False)
            except ssl.SSLWantWriteError:
                wait(tls, True)

    def send(buf):
        remaining = memoryview(buf)
        while remaining:
            n = io(tls.send, remaining)
            require(n, "Maleoon disconnected while sending")
            remaining = remaining[n:]

    def receive(size):
        buf = bytearray()
        while len(buf) < size:
            chunk = io(tls.recv, size-len(buf))
            require(chunk, "Maleoon disconnected before completing the frame")
            buf.extend(chunk)
        return bytes(buf)

    engine.update_stats("Maleoon", "Connecting to paired tablet")
    check()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
        raw.setblocking(False)
        status = raw.connect_ex((str(ip), port))
        if status:
            require(status in {errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY, 10035},
                    "Cannot reach the paired tablet")
            wait(raw, True)
            require(raw.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0, "Cannot connect to Maleoon")
        with ctx.wrap_socket(raw, server_hostname=str(ip), do_handshake_on_connect=False) as tls:
            io(tls.do_handshake)
            require(hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest() == info["certificate"],
                    "Unexpected tablet certificate")
            require(receive(8) == b"MCOPEN01", "Tablet unavailable or busy")
            send(b"MCLINK01"+secret+pin+struct.pack("<I", len(packet)))
            require(receive(40) == b"MCREADY1"+pin, "Tablet declined the paired renderer")
            engine.update_stats("Maleoon", "Sending evaluated scene")
            send(packet)
            engine.update_stats("Maleoon", "Waiting for Vulkan film")
            header = receive(ENVELOPE.size)
            magic, rc, words = ENVELOPE.unpack(header)[:3]
            require(magic == b"MCAPP001" and words == (0 if rc else maximum),
                    "Unexpected Maleoon response size")
            payload = receive(words*4)
            # Acknowledge receipt of all bytes only. The caller separately validates the film.
            send(b"MCGOT001")
            check()
            return header+payload, pin.hex(), time.monotonic()-start
