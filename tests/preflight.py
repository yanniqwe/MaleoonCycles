# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside a clean, installed Blender. No connection or file export."""
from pathlib import Path

import bpy
from cycles.maleoon.scene import pack

scene = bpy.context.scene
prefs = bpy.context.preferences.addons["cycles"].preferences
op = bpy.ops.cycles.maleoon_check
preset = bpy.ops.cycles.maleoon_preset
assert scene.cycles.device == "CPU" and not op.poll() and not preset.poll()
scene.cycles.device = "MALEOON"
assert op.poll() and op() == {"FINISHED"}
prefs.compute_device_type = "MC_APP"
scene.cycles.device = "GPU"
assert op.poll() and op() == {"FINISHED"}


def reject(reason):
    try:
        op()
    except RuntimeError as exc:
        assert reason in str(exc), exc
    else:
        raise RuntimeError("Unexpected preflight success")


scene.cycles.samples = 17
reject("16 samples")
scene.cycles.samples = 4
scene.render.resolution_x = 257
reject("256x144")
scene.render.resolution_x = 128
bpy.data.objects["Blue"].data.polygons[0].use_smooth = True
reject("Smooth shading")
bpy.data.objects["Blue"].data.polygons[0].use_smooth = False
assert op() == {"FINISHED"}
prefs.compute_device_type = "MC_VULKAN"
assert not op.poll() and not preset.poll()
scene.cycles.device = "MALEOON"
assert op() == {"FINISHED"} and preset.poll()
original = pack(bpy.context.evaluated_depsgraph_get(), bytes(16))
r = scene.render
r.resolution_x, r.resolution_y = 1920, 1080
r.resolution_percentage = 50
scene.cycles.samples = 100
scene.cycles.use_denoising = r.use_compositing = True
assert preset(samples=4) == {"FINISHED"}
assert (r.resolution_x, r.resolution_y, r.resolution_percentage) == (256, 144, 100)
assert not scene.cycles.use_denoising and not r.use_compositing
assert scene.cycles.device == "MALEOON" and op() == {"FINISHED"}
r.resolution_x, r.resolution_y = 128, 72
assert preset(samples=4, fit_output=False) == {"FINISHED"}
assert op() == {"FINISHED"}
assert original == pack(bpy.context.evaluated_depsgraph_get(), bytes(16))
for x, y, aspect, resize in [(1921, 1080, 1, True), (128, 72, 2, True),
                              (1920, 1080, 1, False), (1024, 4, 1, True)]:
    r.resolution_x, r.resolution_y, r.pixel_aspect_x = x, y, aspect
    scene.cycles.samples = 100
    try:
        preset(fit_output=resize)
    except RuntimeError as exc:
        assert 'aspect ratio' in str(exc)
    else:
        raise AssertionError("Unexpected preset success")
    assert (r.resolution_x, r.resolution_y, scene.cycles.samples) == (x, y, 100)
print("PASS film preset, unchanged scene payload, four unsafe size changes rejected")
assert Path(bpy.data.filepath).suffix == ".blend"
print("PASS preflight on both tablet selections, scene corrections, CPU and desktop isolation")
