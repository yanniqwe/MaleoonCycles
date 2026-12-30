# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import time
from pathlib import Path

import bpy
import numpy as np

target, output, case = sys.argv[-3:]
scene = bpy.context.scene
assert scene.render.engine == 'CYCLES' and scene.cycles.device == 'CPU'
if target == "GPU":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    app = case.startswith("app_")
    prefs.compute_device_type = "MC_APP" if app else "MC_VULKAN"
    assert prefs.compute_device_type == ("MC_APP" if app else "MC_VULKAN")
    devices = prefs.get_devices_for_type(prefs.compute_device_type)
    if app:
        assert not prefs.has_multi_device()
        if case == "app_offline":
            assert not devices and not prefs.has_active_device()
        else:
            assert len(devices) == 1 and devices[0].type == "MC_APP" and devices[0].id == (
                "MC_TLS" if case.startswith("app_tls") else "MC_FILE")
            devices[0].use = case != "app_disabled"
            assert prefs.has_active_device() == (case != "app_disabled")
        print("MC_APP_PREF", prefs.compute_device_type, len(devices), flush=True)
    elif case not in ("missing", "unavailable"):
        assert len(devices) == 1 and devices[0].type == "MC_VULKAN"
        devices[0].use = case != "disabled"
        assert prefs.has_active_device() == (case != "disabled")
scene.cycles.device = target
assert scene.cycles.device == target
if case == "noapp":
    scene.cycles.samples = 4
elif case == "smooth":
    bpy.data.objects["Blue"].data.polygons[0].use_smooth = True
elif case == "dof":
    scene.camera.data.dof.use_dof = True
elif case == "shader":
    mat = bpy.data.materials["Blue"]
    node = mat.node_tree.nodes.new("ShaderNodeTexNoise")
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_DIFFUSE')
    mat.node_tree.links.new(node.outputs[0], bsdf.inputs["Color"])
elif case == "area":
    bpy.data.lights[0].type = 'AREA'
elif case == "adaptive":
    scene.cycles.use_adaptive_sampling = True
elif case == "direct":
    scene.cycles.max_bounces = scene.cycles.diffuse_bounces = 0
scene.render.filepath = output+".exr"
start = time.perf_counter()
result = bpy.ops.render.render(write_still=True)
elapsed = time.perf_counter()-start
assert 'FINISHED' in result and Path(output+".exr").is_file()
image = bpy.data.images.load(output+".exr", check_existing=False)
rgba = np.empty(len(image.pixels), np.float32)
image.pixels.foreach_get(rgba)
assert np.isfinite(rgba).all() and np.all(rgba[3::4] == 1)
np.save(output+".npy", rgba.reshape(image.size[1], image.size[0], 4)[:, :, :3])
if case == "app_tls":
    from hashlib import sha256
    print("MC_EXR", sha256(rgba.tobytes()).hexdigest(), flush=True)
print("MC_TIME", elapsed)
