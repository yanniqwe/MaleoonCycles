# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit local handoff to a separately authorized application transport."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import time

from .scene import decode, require
from .link import directory


def read(path, limit):
    require(path.is_file() and not path.is_symlink(), "Missing or invalid application response")
    with path.open("rb") as f:
        data = f.read(limit+1)
    require(len(data) <= limit, "Oversized application response")
    return data


ENVELOPE = struct.Struct("<8sIIII32s32s32sQ")


class ApplicationError(RuntimeError):
    """The matching application returned an explicit nonzero status."""


def unpack_response(packet, data, library, keys):
    """Validate the standalone application's binary response before exposing any pixels."""
    import numpy as np
    require(len(data) >= ENVELOPE.size, "Short application response")
    magic, rc, words, calls, reserved, lib_id, src_id, image_id, elapsed = ENVELOPE.unpack_from(data)
    require(magic == b"MCAPP001" and calls == 1 and reserved == 0, "Unexpected application protocol")
    require(lib_id.hex() == library and src_id == sha256(packet).digest(), "Wrong application or job")
    film = data[ENVELOPE.size:]
    require(len(film) == 4*words, "Application payload length mismatch")
    if rc:
        require(not film and image_id == bytes(32), "Failed application returned pixels")
        raise ApplicationError(f"Maleoon returned status {rc}")
    require(sha256(film).digest() == image_id, "Application film hash mismatch")
    pixels, stats = decode(packet, np.frombuffer(film, "<f4"), keys, mobile=True)
    stats.update(application_status=rc, library_us=elapsed, library_sha256=library,
                 input_sha256=src_id.hex(), output_sha256=image_id.hex(),
                 rgba_sha256=sha256(film[128:]).hexdigest())
    return pixels, stats


def devices():
    """List configured endpoints without connecting during preferences refresh."""
    if directory() is not None:
        root = directory()
        if ("MC_APP_DIR" not in os.environ and root.is_absolute() and
                all((root / name).is_file() for name in
                    ("peer.json", "ca.pem", "client.pem", "client-key.pem"))):
            return [("Maleoon direct (paired)", "MC_APP", "MC_TLS",
                     False, False, False, False, False)]
        return []
    root = Path(os.environ.get("MC_APP_DIR", ""))
    pin = os.environ.get("MC_APP_LIBRARY_SHA256", "")
    if root.is_absolute() and root.is_dir() and re.fullmatch("[a-f0-9]{64}", pin):
        return [("Maleoon file transfer (unverified)", "MC_APP", "MC_FILE",
                 False, False, False, False, False)]
    return []


def dimensions(packet):
    width, height, spp = map(int, struct.unpack_from("<3f", packet, 24))
    triangles, = struct.unpack_from("<f", packet, 84)
    require(1 <= width <= 256 and 1 <= height <= 144 and 1 <= spp <= 16 and 1 <= triangles <= 4096,
            "Application limits are 256x144, 16 samples and 4096 triangles")
    return width, height, spp, int(triangles)


def render(packet, keys, engine):
    import numpy as np
    timeout = int(os.environ.get("MC_APP_TIMEOUT", "120"))
    require(1 <= timeout <= 3600, "Check MC_APP_TIMEOUT")
    width, height, _, _ = dimensions(packet)
    if directory() is not None:
        require("MC_APP_DIR" not in os.environ, "Choose one Maleoon transport")
        from .link import exchange
        data, pin, seconds = exchange(packet, engine, timeout)
        pixels, stats = unpack_response(packet, data, pin, keys)
        require(not engine.test_break(), "Maleoon render cancelled")
        stats.update(transport="tls", transfer_and_render_s=seconds)
        return pixels, stats
    root = Path(os.environ["MC_APP_DIR"])
    library = os.environ.get("MC_APP_LIBRARY_SHA256", "")
    require(root.is_absolute() and root.is_dir() and re.fullmatch("[a-f0-9]{64}", library),
            "Check MC_APP_DIR and MC_APP_LIBRARY_SHA256")
    job = root/packet[8:24].hex()
    job.mkdir(mode=0o700)
    request = job/"request.mc"
    response = job/"receipt.json"
    tmp = job/"request.part"
    with tmp.open("xb") as f:
        f.write(packet)
    tmp.rename(request)
    if hasattr(engine, "update_stats"):
        engine.update_stats("Maleoon", f"Waiting for {job.name}.mcf")
    print("MC_REQUEST", job.name, flush=True)
    end = time.monotonic()+timeout
    binary = root/(job.name+".mcf")
    while not response.is_file() and not binary.is_file():
        require(not engine.test_break(), "Application wait cancelled")
        require(time.monotonic() < end, "No response from the Maleoon application")
        time.sleep(.1)
    require(not engine.test_break(), "Application wait cancelled")
    if binary.is_file():
        require(not response.exists(), "Conflicting application responses")
        data = read(binary, ENVELOPE.size+4*(32+4*width*height))
        return unpack_response(packet, data, library, keys)
    meta = json.loads(read(response, 4096))
    require(isinstance(meta, dict) and meta.get("route") == "maleoon" and
            meta.get("library_sha256") == library and
            meta.get("input_sha256") == sha256(packet).hexdigest(), "Application receipt mismatch")
    if os.environ.get("MC_APP_RECEIPT") == "terminal":
        # An explicitly selected, trusted external host can report protocol completion
        # without inventing an unobserved library status or secondary-device counter.
        require(meta.get("terminal") == "OK" and meta.get("gpu_only") is True and
                meta.get("fallback") is False and "status" in meta and meta["status"] is None and
                "npu_calls" in meta and meta["npu_calls"] is None, "Application terminal failure")
    else:
        require(type(meta.get("status")) is int and meta["status"] == 0 and
                type(meta.get("npu_calls")) is int and meta["npu_calls"] == 0,
                "Application receipt mismatch")
    film = read(job/"film.f32", 4*(32+4*width*height))
    require(meta.get("output_sha256") == sha256(film).hexdigest(), "Application film hash mismatch")
    require(not engine.test_break(), "Application wait cancelled")
    pixels, stats = decode(packet, np.frombuffer(film, "<f4"), keys, mobile=True)
    stats.update(transport="external", application_status=meta.get("status"),
                 npu_calls=meta.get("npu_calls"), terminal=meta.get("terminal"),
                 input_sha256=meta["input_sha256"], output_sha256=meta["output_sha256"],
                 library_sha256=library)
    return pixels, stats
