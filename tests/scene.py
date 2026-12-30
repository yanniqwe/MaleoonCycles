# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate original geometry, save a CPU scene and exit."""
import sys
from pathlib import Path

import bpy
from mathutils import Vector

folder = Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
r, c = s.render, s.cycles
r.engine = 'CYCLES'
r.resolution_percentage = 100
r.use_sequencer = r.use_compositing = False
r.image_settings.file_format = 'OPEN_EXR'
r.image_settings.color_depth = '32'
r.image_settings.color_mode = 'RGBA'
c.device = 'CPU'
c.samples = 128
c.seed = 7
c.use_denoising = c.use_adaptive_sampling = False
c.pixel_filter_type = 'BOX'
c.max_bounces = c.diffuse_bounces = 3
c.sample_clamp_indirect = c.sample_clamp_direct = 0
c.use_light_tree = False


def nodes(block, shader, output, color):
    block.use_nodes = True
    tree = block.node_tree
    tree.nodes.clear()
    surf = tree.nodes.new(shader)
    surf.inputs["Color"].default_value = (*color, 1)
    tree.links.new(surf.outputs[0], tree.nodes.new(output).inputs["Surface"])
    return surf


def box(name, pos, size, color, z=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos, rotation=(0, 0, z))
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    mat = bpy.data.materials.new(name)
    nodes(mat, "ShaderNodeBsdfDiffuse", "ShaderNodeOutputMaterial", color)
    obj.data.materials.append(mat)
    return obj


s.world = bpy.data.worlds.new("Sky")
nodes(s.world, "ShaderNodeBackground", "ShaderNodeOutputWorld", (.04, .055, .09))
s.world.cycles.sampling_method = 'NONE'
box("Stage", (0, 0, -.1), (8, 7, .2), (.67, .67, .67))
box("Wall", (0, 2, 1.5), (8, .15, 3), (.62, .65, .69))
box("Wing", (-2, .4, 1.5), (.16, 3, 3), (.68, .11, .05))
block = box("Blue", (-.64, .4, .82), (1.1, 1, 1.64), (.11, .31, .7), -.27)
box("Ochre", (.8, -.3, .39), (1.1, 1.2, .78), (.85, .44, .08), .38)
bpy.ops.object.light_add(type='POINT', location=(1.5, -.8, 3.7))
light = bpy.context.object
if bpy.app.version < (5, 0, 0):
    light.data.use_nodes = True
light.data.energy = 330
light.data.shadow_soft_size = 0
bpy.ops.object.camera_add(location=(3.4, -6.3, 3.0))
cam = s.camera = bpy.context.object
cam.rotation_euler = (Vector((0, .1, .85))-cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 45


def save(name, w, h):
    r.resolution_x, r.resolution_y = w, h
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / (name+".blend")), copy=True)


mobile = sys.argv[-2] == "--mobile"
if mobile:
    c.samples = 4
    c.seed = 0
    c.min_light_bounces = 3
    c.sampling_pattern = 'TABULATED_SOBOL'
    save("stage", 128, 72)
else:
    save("stage", 160, 96)
light.location = (-.6, -1.2, 2.6)
light.data.energy = 120
block.location.x = -.25
cam.data.shift_x = -.07
box("Pillar", (1.35, 1, 1.15), (.5, .5, 2.3), (.08, .55, .34), .24)
c.samples = 16 if mobile else 65
c.max_bounces = c.diffuse_bounces = 2
save("shift", 127, 89)
