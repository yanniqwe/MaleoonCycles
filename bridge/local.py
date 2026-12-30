# SPDX-License-Identifier: GPL-3.0-or-later
"""Local final-frame callback. Installed with the Cycles add-on by builtin.py."""
import json
import secrets
import struct

import bpy

from .mc_scene import decode, pack, require

KIND = "MALEOON"
KEYS = "samples boxes triangles diffuse shadows blocked continuations secondary".split()


def api():
    import _cycles as backend
    require(hasattr(backend, "mc_render"), "Local Vulkan binding is missing")
    return backend


def devices():
    try:
        items = api().available_devices(KIND)
    except (ImportError, OSError, ValueError, RuntimeError):
        return ()
    if len(items) != 1 or tuple(items[0][1:3]) != (KIND, KIND):
        return ()
    return items


def preferences():
    return bpy.context.preferences.addons["cycles"].preferences


def selected(graph):
    choice = graph.scene_eval.cycles.device
    if choice == "CPU":
        return False
    if choice == "GPU":
        return preferences().compute_device_type in (KIND, "NONE", "")
    return True


def render(engine, graph):
    try:
        import numpy as np
        from .engine import mc_override
        require(not mc_override, "Remove --cycles-device for a local Vulkan render")
        scene = graph.scene_eval
        choice = scene.cycles.device
        require(not engine.is_preview, "Final frames only")
        require(choice in (KIND, "GPU"), "Unrecognized scene device")
        prefs = preferences()
        if choice == "GPU":
            require(prefs.compute_device_type == KIND, "Choose a GPU in Cycles preferences")
        require(devices(), "Local Vulkan GPU unavailable")
        entries = prefs.get_devices_for_type(KIND)
        require(len(entries) == 1 and entries[0].type == KIND and entries[0].id == KIND,
                "Expected one matching GPU")
        require(entries[0].use, "Local Vulkan GPU disabled")
        packet = bytes(pack(graph, secrets.token_bytes(16)))
        w, h, samples, depth = map(int, struct.unpack_from("<4f", packet, 24))
        require(w <= 256 and h <= 144 and samples <= 16 and depth <= 6 and len(packet) <= 131102*4,
                "Local GPU limit is 256 x 144, 16 samples, 6 bounces and 4096 triangles")
        require(not engine.test_break(), "Cancelled before submission")
        result = api().mc_render(bpy.context.preferences, scene, packet)
        rgba, stats = decode(packet, np.frombuffer(result, "<f4"), KEYS, mobile=KIND == "MALEOON")
        require(not engine.test_break(), "Cancelled after GPU work")
        out = engine.begin_result(0, 0, w, h)
        try:
            out.layers[0].passes["Combined"].rect = rgba.reshape(-1, 4)
        except Exception:
            engine.end_result(out, cancel=True)
            raise
        engine.end_result(out)
        stats.update(in_process=True, binding=api().__name__, device=KIND)
        print("MC_STATS", json.dumps(stats), flush=True)
    except Exception as exc:
        print("MC_ERROR", str(exc), flush=True)
        engine.report({'ERROR'}, f"Local Vulkan: {exc}")
