# SPDX-License-Identifier: GPL-3.0-or-later
"""In-process Windows Vulkan verification. No external renderer or CPU fallback."""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import struct

from .scene import require


Progress = ct.CFUNCTYPE(ct.c_int, ct.c_uint32)


@lru_cache(maxsize=1)
def library():
    path = Path(__file__).resolve().with_name("mc_host.dll")
    require(path.is_file(), "Missing Vulkan host library")
    lib = ct.CDLL(str(path))
    lib.mc_host_probe.argtypes = []
    lib.mc_host_probe.restype = ct.c_int
    lib.mc_host_render.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, Progress]
    lib.mc_host_render.restype = ct.c_int
    return lib


def devices():
    try:
        if library().mc_host_probe() == 1:
            return [("Local Vulkan GPU (experimental)", "MC_VULKAN", "VK_LOCAL",
                     False, False, False, False, False)]
    except (OSError, RuntimeError, ValueError, AttributeError):
        pass
    return []


def render(packet, preferences, keys, engine):
    import numpy as np
    lib = library()
    entries = preferences.get_devices_for_type("MC_VULKAN")
    require(len(entries) == 1 and entries[0].id == "VK_LOCAL", "Vulkan GPU unavailable or busy")
    require(entries[0].use, "Vulkan GPU disabled in Cycles preferences")
    w, h, spp = map(int, struct.unpack_from("<3f", packet, 24))
    from .application import decode
    out = np.full(32+4*w*h, np.nan, dtype="<f4")
    aborted = []

    @Progress
    def progress(done):
        try:
            engine.update_progress(done / spp)
            if not engine.test_break():
                return 0
            aborted.append("Vulkan render cancelled")
        except BaseException as exc:
            aborted.append(f"Progress callback failed: {exc}")
        return 1

    rc = lib.mc_host_render(bytes(packet), len(packet)//4, out.ctypes.data, out.size, progress)
    if aborted:
        raise RuntimeError(aborted[0])
    require(rc == 0, f"Native Vulkan render failed ({rc})")
    return decode(packet, out, keys, mobile=False)
