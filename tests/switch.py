# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise a live scene and CPU/GPU changes in a single installed Blender."""
from pathlib import Path
import sys

import bpy
import numpy as np

folder = Path(sys.argv[-1])
scene = bpy.context.scene
prefs = bpy.context.preferences.addons["cycles"].preferences
kind = sys.argv[-2] if sys.argv[-2] in ("MALEOON", "VK_LOCAL") else "MC_VULKAN"
prefs.compute_device_type = kind
gpu, = prefs.get_devices_for_type(kind)
assert gpu.use and gpu.type == kind and not prefs.has_multi_device()
scene.cycles.samples = 9
scene.render.use_persistent_data = True


def frame(device, name):
    path = folder/(name+".exr")
    scene.cycles.device = device
    scene.render.filepath = str(path)
    print("MC_BEGIN", name, flush=True)
    assert 'FINISHED' in bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path), check_existing=False)
    pixels = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(pixels)
    assert np.isfinite(pixels).all() and (pixels[3::4] == 1).all()
    print("MC_END", name, flush=True)
    return pixels


first = frame("GPU", "initial")
blue = bpy.data.objects["Blue"]
x = blue.location.x
blue.location.x += 1.5
changed = frame("GPU", "edited")
assert np.abs(changed-first).mean() > .005
blue.location.x = x
cpu = frame("CPU", "stock")
again = frame("GPU", "restored")
assert np.array_equal(first, again)
assert 0 < np.abs(cpu-first).mean() < .05
print("MC_SWITCH_OK", flush=True)
