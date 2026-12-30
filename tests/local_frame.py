# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender. Each negative case must enter the renderer and fail."""
from pathlib import Path
import sys
import time

import bpy
import numpy as np

target, case, dest = sys.argv[-3:]
s = bpy.context.scene
c = s.cycles
assert s.render.engine == "CYCLES"
if target == "CPU":
    c.device = "CPU"
else:
    from cycles import mc_local
    assert mc_local.KIND == target
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if case == "reopen":
        assert c.device == target
    elif case in {"scene", "edited"}:
        c.device = target
    else:
        c.device = "GPU"
        if case != "unset":
            prefs.compute_device_type = target
            assert prefs.compute_device_type == target
            if case != "unavailable":
                devices = prefs.get_devices_for_type(target)
                assert len(devices) == 1 and devices[0].type == devices[0].id == target
                devices[0].use = case != "disabled"
                assert not prefs.has_multi_device()
                assert prefs.has_active_device() == (case != "disabled")
    assert c.device in {target, "GPU"}

if case == "edited":
    bpy.data.objects["Blue"].location.x += .42
    node = next(n for n in bpy.data.materials["Blue"].node_tree.nodes if n.type == "BSDF_DIFFUSE")
    node.inputs["Color"].default_value = (.91, .06, .17, 1)
    if target != "CPU":
        bpy.ops.wm.save_as_mainfile(filepath=dest+".blend", copy=True)
elif case == "zero":
    c.max_bounces = c.diffuse_bounces = 0
elif case == "dof":
    s.camera.data.dof.use_dof = True
elif case == "limit":
    c.samples = 17
elif case == "adaptive":
    c.use_adaptive_sampling = True

s.render.filepath = dest+".exr"
start = time.perf_counter()
result = bpy.ops.render.render(write_still=True)
elapsed = time.perf_counter()-start
assert "FINISHED" in result and Path(dest+".exr").is_file()
img = bpy.data.images.load(dest+".exr", check_existing=False)
a = np.empty(len(img.pixels), dtype="<f4")
img.pixels.foreach_get(a)
assert np.isfinite(a).all() and np.all(a[3::4] == 1)
np.save(dest+".npy", a.reshape(img.size[1], img.size[0], 4)[:, :, :3])
print("MC_TIME", elapsed)
