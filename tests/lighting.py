# SPDX-License-Identifier: GPL-3.0-or-later
"""Render the mobile Stage fixture in stock CPU first, then in a separate desktop host."""
import sys
from pathlib import Path

import bpy
import numpy as np

device, folder = sys.argv[-2:]
root = Path(folder)
out = root/device
out.mkdir(parents=True, exist_ok=False)
s = bpy.context.scene
assert s.cycles.device == 'CPU' and s.render.engine == 'CYCLES'
assert device in ('CPU', 'GPU')
if device == 'GPU':
    preferences = bpy.context.preferences.addons['cycles'].preferences
    preferences.compute_device_type = 'MC_VULKAN'
    gpu, = preferences.get_devices_for_type('MC_VULKAN')
    assert gpu.id == 'VK_LOCAL'
    gpu.use = True
s.cycles.device = device
s.render.use_persistent_data = True
s.cycles.samples = 16
s.cycles.max_bounces = s.cycles.diffuse_bounces = s.cycles.min_light_bounces = 3
s.render.resolution_x, s.render.resolution_y = 157, 93
s.camera.data.shift_y = .018
s.camera.data.lens = 49
s.cycles.seed = 197
s.render.image_settings.file_format = 'OPEN_EXR'
s.render.image_settings.color_depth = '32'
s.render.image_settings.color_mode = 'RGBA'
sky = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
sky.inputs['Strength'].default_value = 0
lamp = next(o for o in s.objects if o.type == 'LIGHT')
block = s.objects['Blue']
block.location.x += .19
block.rotation_euler.z += .23
block.scale.x = 1.42
lamp.data.energy = 256


def frame(name):
    path = out/(name+'.exr')
    s.render.filepath = str(path)
    print('VARIANT', name, flush=True)
    assert 'FINISHED' in bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path), check_existing=False)
    pixels = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(pixels)
    assert np.isfinite(pixels).all() and np.all(pixels[3::4] == 1)
    rgb = pixels.reshape(image.size[1], image.size[0], 4)[:, :, :3]
    bpy.data.images.remove(image)
    assert rgb.shape == (93, 157, 3)
    np.save(path.with_suffix('.npy'), rgb)
    return rgb


base = frame('base')
lamp.data.energy = 512
twice = frame('double')
lamp.data.energy = 256
s.cycles.max_bounces = s.cycles.diffuse_bounces = 0
direct = frame('direct')
s.cycles.max_bounces = s.cycles.diffuse_bounces = 3
assert np.max(base) > .1 and np.min(base) >= 0
assert np.allclose(2*base, twice, rtol=1e-6, atol=1e-7)
assert np.mean(base-direct) > .002

# An opaque closed shell around the only light in a black world must extinguish all RGB.
bpy.ops.mesh.primitive_cube_add(size=.08, location=lamp.location)
shell = bpy.context.object
shell.data.materials.append(s.objects['Stage'].data.materials[0])
assert not np.any(frame('blocked')), 'Light escaped the axis-aligned shell'
for i in range(18):
    shell.rotation_euler.x = i*.197
    shell.rotation_euler.z = i*.301
    shell.scale.xyz = (1.0, .42+.07*i, .5+.15*i)
    s.cycles.seed = 197*(i+2)
    assert not np.any(frame(f'cover-{i:02d}')), f'Light escaped shell {i}'
bpy.data.objects.remove(shell, do_unlink=True)
s.cycles.seed = 197

nodes = [node for obj in s.objects if obj.type == 'MESH' for mat in obj.data.materials
         for node in mat.node_tree.nodes if node.type == 'BSDF_DIFFUSE']
colors = [tuple(n.inputs['Color'].default_value) for n in nodes]
for node in nodes:
    node.inputs['Color'].default_value = (.8, 0, 0, 1)
red = frame('red')
for node in nodes:
    node.inputs['Color'].default_value = (0, 0, .8, 1)
blue = frame('blue')
assert np.all(red[:, :, 1:] == 0) and np.all(blue[:, :, :2] == 0)
assert np.array_equal(red[:, :, 0], blue[:, :, 2]) and np.max(red) > .1
for node, color in zip(nodes, colors, strict=True):
    node.inputs['Color'].default_value = color
assert np.array_equal(frame('restore'), base)
if device == 'GPU':
    # Read comparison data only after all GPU frames have been rendered.
    paths = sorted(out.glob('*.npy'))
    assert len(paths) == 25
    for path in paths:
        cpu = np.load(root/'CPU'/path.name, allow_pickle=False)
        error = np.abs(cpu.astype('d')-np.load(path, allow_pickle=False))
        assert error.mean() < .04
        print(path.stem, 'MAE', error.mean(), 'peak', error.max())
print('PASS 25 variants, energy, occlusion, material, continuation and restoration', device)
