# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop-only test harness. The production Maleoon path must reject these frames."""
import hashlib
import sys
from pathlib import Path

import bpy
import numpy as np
from cycles.maleoon import application, host, link

folder = Path(sys.argv[-1])
scene = bpy.context.scene
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = 'MC_VULKAN'
gpu, = prefs.get_devices_for_type('MC_VULKAN')
assert gpu.id == 'VK_LOCAL' and gpu.use
scene.cycles.device = 'GPU'


def local_link(packet, preferences, keys, engine):
    assert preferences.compute_device_type == 'MC_VULKAN'
    data, pin, seconds = link.exchange(packet, engine, 15)
    magic, rc, size, calls, reserved, lib, src, dst, elapsed = application.ENVELOPE.unpack_from(data)
    film = data[application.ENVELOPE.size:]
    assert (magic, rc, size*4, calls, reserved) == (b'MCAPP001', 0, len(film), 1, 0)
    assert lib.hex() == pin and hashlib.sha256(packet).digest() == src and hashlib.sha256(film).digest() == dst
    pixels, stats = application.decode(packet, np.frombuffer(film, "<f4"), keys, mobile=False)
    stats.update(in_process=False, transport="desktop-loopback", transfer_and_render_s=seconds)
    return pixels, stats


# Override the desktop test callback for this process only. Do not change the
# installed scripts, the mobile path, the route tag or the response validator.
original = host.render
try:
    host.render = local_link
    for label in ("initial", "edited"):
        if label == "edited":
            bpy.data.objects["Blue"].location.x += 1.2
        scene.render.filepath = str(folder/(label+".exr"))
        assert "FINISHED" in bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(scene.render.filepath, check_existing=False)
        rgba = np.empty(len(im.pixels), np.float32)
        im.pixels.foreach_get(rgba)
        np.save(folder/(label+".npy"), rgba)
finally:
    host.render = original
