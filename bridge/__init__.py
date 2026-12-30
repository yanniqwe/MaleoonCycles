# SPDX-License-Identifier: GPL-3.0-or-later
"""Final-frame entry called by the patched Cycles render engine."""
from array import array
import json
import math
import os
from pathlib import Path
import re
import secrets
import struct
import subprocess
import tempfile

from .scene import pack, require
from .link import directory

ROOT = Path(__file__).resolve().parent
DEVICES = {'MALEOON', 'VK_LOCAL'}
KEYS = "samples boxes triangles diffuse shadows blocked continuations secondary".split()
HEADER = struct.Struct("<8s16sId8Q")


def selected(graph):
    device = graph.scene_eval.cycles.device
    if device == 'GPU':
        import bpy
        return bpy.context.preferences.addons["cycles"].preferences.compute_device_type in {"MC_VULKAN", "MC_APP"}
    return device in DEVICES


def run(*args):
    result = subprocess.run(args, capture_output=True, timeout=600,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).decode(errors="replace")[-512:]
                           or f"Worker exited {result.returncode}")
    return result


def remote(src, dst, token):
    exe, target = os.getenv("MC_HDC"), os.getenv("MC_TARGET")
    require(exe and Path(exe).is_absolute() and Path(exe).is_file() and target
            and re.fullmatch(r"[A-Za-z0-9_.:]+", target), "Set MC_HDC and MC_TARGET for Maleoon")
    require((ROOT / "worker").is_file(), "Missing ARM64 worker")
    job = "/data/local/tmp/mc_" + token.hex()

    def hdc(*args):
        return run(exe, "-t", target, *args)

    def shell(command):
        response = hdc("shell", command + " && echo MC_OK")
        require(response.stdout.strip().endswith(b"MC_OK"),
                "HDC operation failed: " + (response.stderr+response.stdout).decode(errors="replace")[-256:])

    shell(f"umask 077 && mkdir {job}")
    try:
        hdc("file", "send", ROOT / "worker", job + "/worker")
        hdc("file", "send", src, job + "/input")
        shell(f"cd {job} && chmod 700 worker && ./worker maleoon input film")
        hdc("file", "recv", job + "/film", dst)
    finally:
        shell(f"cd {job} && rm -f worker input film && rmdir {job}")


def decode(data, token, maleoon, width, height, spp):
    require(len(data) == HEADER.size+width*height*16, "Bad film length")
    magic, nonce, route, elapsed, *values = HEADER.unpack_from(data)
    require(magic == b"MCFILM01" and nonce == token and route == int(maleoon),
            "Stale or misrouted film")
    require(values[0] == width*height*spp and values[1] >= values[0]
            and math.isfinite(elapsed) and elapsed >= 0, "Incomplete work")
    rgba = array('f', data[HEADER.size:])
    require(all(math.isfinite(x) for x in rgba) and all(x == 1 for x in rgba[3::4]),
            "Invalid film")
    return rgba, dict(zip(KEYS, values), worker_s=elapsed, route="maleoon" if maleoon else "local")


def render(engine, graph):
    scene = graph.scene_eval
    w, h = scene.render.resolution_x, scene.render.resolution_y
    maleoon = scene.cycles.device == 'MALEOON'
    token = secrets.token_bytes(16)
    try:
        require(not engine.is_preview and selected(graph), "Only final frames are supported")
        if maleoon and ("MC_APP_DIR" in os.environ or directory() is not None):
            from . import application
            rgba, stats = application.render(pack(graph, token), KEYS, engine)
        elif maleoon and (ROOT / "host.py").is_file():
            raise ValueError("Maleoon is not paired. Configure the portable tablet connection or MC_APP_DIR")
        elif scene.cycles.device == 'GPU':
            import bpy
            from . import host
            preferences = bpy.context.preferences.addons["cycles"].preferences
            if preferences.compute_device_type == "MC_APP":
                from . import application
                entries = preferences.get_devices_for_type("MC_APP")
                require(len(entries) == 1 and entries[0].id in ("MC_FILE", "MC_TLS"),
                        "Configure MC_APP_DIR and MC_APP_LIBRARY_SHA256 or MC_PAIR_DIR for Maleoon")
                require(entries[0].use, "Maleoon disabled in Cycles preferences")
                rgba, stats = application.render(pack(graph, token), KEYS, engine)
            else:
                rgba, stats = host.render(pack(graph, token), preferences, KEYS, engine)
        else:
            rgba, stats = external(graph, token, maleoon, w, h)
        out = engine.begin_result(0, 0, w, h)
        try:
            import numpy as np
            out.layers[0].passes["Combined"].rect = np.frombuffer(rgba, dtype=np.float32).reshape(-1, 4)
        except Exception:
            engine.end_result(out, cancel=True)
            raise
        engine.end_result(out)
        print("MC_STATS", json.dumps(stats), flush=True)
    except Exception as exc:
        print("MC_ERROR", str(exc), flush=True)
        engine.report({'ERROR'}, f"Vulkan: {exc}")


def external(graph, token, maleoon, w, h):
    with tempfile.TemporaryDirectory(prefix="mc-") as temp:
        src, dst = Path(temp)/"input", Path(temp)/"film"
        src.write_bytes(pack(graph, token))
        if maleoon:
            remote(src, dst, token)
        else:
            worker = ROOT / "worker.exe"
            require(worker.is_file(), "Missing local Vulkan test worker")
            result = run(worker, "local", src, dst)
            print(result.stderr.decode(errors="replace"), flush=True)
        return decode(dst.read_bytes(), token, maleoon, w, h, graph.scene_eval.cycles.samples)
