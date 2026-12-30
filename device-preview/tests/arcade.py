# SPDX-License-Identifier: GPL-3.0-or-later
"""Create an independent editable CPU project for a manual device selection test."""
from pathlib import Path
import math
import sys

import bpy
from mathutils import Vector

folder = Path(sys.argv[-1])
folder.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
r = s.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y, r.resolution_percentage = 96, 64, 100
r.image_settings.file_format = 'OPEN_EXR'
r.image_settings.color_depth = '32'
r.image_settings.color_mode = 'RGBA'
r.filepath = '//Arcade.exr'
r.use_sequencer = r.use_compositing = r.use_motion_blur = False
cy = s.cycles
cy.device = 'CPU'
cy.use_adaptive_sampling = cy.use_denoising = cy.use_light_tree = False
cy.pixel_filter_type, cy.sampling_pattern = 'BOX', 'TABULATED_SOBOL'
cy.seed, cy.samples = 0, 4
cy.max_bounces = cy.diffuse_bounces = cy.min_light_bounces = 3
cy.sample_clamp_direct = cy.sample_clamp_indirect = 0


def surface(block, rgb, world=False):
    block.use_nodes = True
    tree = block.node_tree
    tree.nodes.clear()
    shader = tree.nodes.new('ShaderNodeBackground' if world else 'ShaderNodeBsdfDiffuse')
    shader.inputs['Color'].default_value = (*rgb, 1)
    output = tree.nodes.new('ShaderNodeOutputWorld' if world else 'ShaderNodeOutputMaterial')
    tree.links.new(shader.outputs[0], output.inputs['Surface'])
    return block


s.world = surface(bpy.data.worlds.new('Dusk'), (.12, .17, .25), True)
s.world.cycles.sampling_method = 'NONE'
sand = surface(bpy.data.materials.new('Sandstone'), (.74, .57, .38))
blue = surface(bpy.data.materials.new('Lagoon'), (.028, .29, .38))
rust = surface(bpy.data.materials.new('Terracotta'), (.72, .18, .075))
gold = surface(bpy.data.materials.new('Saffron'), (.86, .47, .046))


def slab(name, xyz, dims, mat, tilt=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=xyz, rotation=(0, tilt, 0))
    ob = bpy.context.object
    ob.name, ob.scale = name, dims
    if mat:
        ob.data.materials.append(mat)


slab('Courtyard', (0, 0, -.12), (14, 10, .24), sand)
slab('Backdrop', (0, 3.2, 3), (14, .2, 6), blue)
for k, x in enumerate((-1.36, 1.36)):
    color = (rust, sand)[k]
    for side in (-1, 1):
        slab('Pier', (x + side, .68, .8), (.38, .65, 1.6), color)
    for n in range(11):
        a = math.pi * (n + .5) / 11
        slab('Voussoir', (x + math.cos(a), .68, 1.6 + math.sin(a)), (.38, .65, .284),
             gold if n == 5 else color, -a)
for i in range(4):
    slab('Steps', (.93 + i * .42, -.88, .12 * (i + 1)), (.418, .93, .24 * (i + 1)), rust)
slab('Plinth', (-.85, -1.04, .24), (.9, .87, .48), None)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=.48, location=(-.85, -1.04, .96))
bpy.context.object.data.materials.append(gold)
bpy.ops.object.light_add(type='POINT', location=(-2.15, -2.8, 4.7))
lamp = bpy.context.object.data
lamp.use_nodes = True
lamp.energy, lamp.shadow_soft_size = 780, 0
bpy.ops.object.camera_add(location=(3.35, -9.6, 3.9))
cam = s.camera = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 1.2)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 51
assert not bpy.data.texts and not bpy.data.libraries
assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(folder / 'Arcade.blend'), copy=True)
