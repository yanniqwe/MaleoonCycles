# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural orbit sculpture. Run in Blender with an unused output blend path."""
import bpy
import sys
from pathlib import Path
from math import sin, cos, pi
from mathutils import Vector


dest = Path(sys.argv[-1])
if dest.exists() or dest.suffix != '.blend':
    raise RuntimeError('Choose a new scene path')
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
r, c = (s.render, s.cycles)
r.engine = 'CYCLES'
r.resolution_x = 240
r.resolution_y = 136
r.resolution_percentage = 100
r.use_sequencer = r.use_compositing = False
r.image_settings.file_format = 'OPEN_EXR'
r.image_settings.color_depth = '32'
r.image_settings.color_mode = 'RGBA'
r.filepath = '//orbit.exr'
c.device = 'CPU'
c.samples = 16
c.seed = 41
c.pixel_filter_type = 'BOX'
c.use_light_tree = c.use_denoising = c.use_adaptive_sampling = False
c.max_bounces = c.diffuse_bounces = c.min_light_bounces = 3
c.sample_clamp_direct = c.sample_clamp_indirect = 0


def material(label, rgb):
    m = bpy.data.materials.new(label)
    if bpy.app.version < (5, 0, 0):
        m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    bs = t.nodes.new('ShaderNodeBsdfDiffuse')
    bs.inputs['Color'].default_value = (*rgb, 1)
    bs.inputs['Roughness'].default_value = 0
    end = t.nodes.new('ShaderNodeOutputMaterial')
    end.location.x = 250
    t.links.new(bs.outputs[0], end.inputs[0])
    return m


sand = material('Porcelain', (0.77, 0.72, 0.55))
green = material('Jade', (0.025, 0.52, 0.44))
red = material('Clay', (0.74, 0.126, 0.036))
gold = material('Amber', (0.98, 0.48, 0.045))
ground = material('Stone', (0.22, 0.25, 0.32))
wall = material('Slate', (0.075, 0.095, 0.16))


def create(label, verts, faces, materials, pattern):
    m = bpy.data.meshes.new(label)
    m.from_pydata(verts, [], faces)
    for mat in materials:
        m.materials.append(mat)
    for i, poly in enumerate(m.polygons):
        poly.material_index = pattern(i)
    o = bpy.data.objects.new(label, m)
    s.collection.objects.link(o)
    return o


def ring(label, R, t, n, k, z, angle, tilt, materials):
    verts = []
    faces = []
    for i in range(n):
        u = 2 * pi * i / n
        for j in range(k):
            v = 2 * pi * j / k
            p = R + t * cos(v)
            verts.append((p * cos(u), p * sin(u), t * sin(v)))
            a = i * k + j
            b = (i + 1) % n * k + j
            faces.append((a, b, (i + 1) % n * k + (j + 1) % k, i * k + (j + 1) % k))
    ob = create(label, verts, faces, materials, lambda i: 1 if i // k % n in (0, 1, 2, n // 2, n // 2 + 1) else 0)
    ob.rotation_euler = (tilt, 0, angle)
    ob.location.z = z


ring('Ecliptic', 1.24, 0.123, 46, 10, 1.54, -0.23, 1.35, [green, sand])
ring('Meridian', 0.91, 0.093, 38, 9, 1.54, 1.08, 1.46, [red, gold])
ring('Equator', 0.6, 0.064, 34, 8, 1.54, 0.75, 0.31, [sand, gold])
ring('Base', 0.91, 0.145, 32, 8, 0.15, 0.22, 0, [sand, red])
for label, pos, rad, mat in [('Sun', (0, 0, 1.54), 0.348, gold),
                             ('Moon', (-1.42, -0.89, 0.35), 0.347, red),
                             ('Satellite', (1.36, -0.7, 0.22), 0.215, green)]:
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rad, location=pos)
    ob = bpy.context.object
    ob.name = label
    ob.data.materials.append(mat)
for label, pos, scale, mat in [('Plinth', (0, 0, 0.08), (1.62, 1.62, 0.16), wall),
                               ('Floor', (0, 0, -0.1), (15, 14, 0.2), ground),
                               ('Backdrop', (0, 3.8, 3.6), (15, 0.3, 7.2), wall)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    ob = bpy.context.object
    ob.scale = scale
    ob.data.materials.append(mat)
    ob.name = label
s.world = bpy.data.worlds.new('Dusk')
if bpy.app.version < (5, 0, 0):
    s.world.use_nodes = True
s.world.node_tree.nodes.get('Background').inputs[0].default_value = (0.105, 0.15, 0.25, 1)
s.world.cycles.sampling_method = 'NONE'
bpy.ops.object.light_add(type='POINT', location=(-2.1, -2.7, 5.2))
lamp = bpy.context.object.data
if bpy.app.version < (5, 0, 0):
    lamp.use_nodes = True
lamp.energy = 820
lamp.shadow_soft_size = 0
bpy.ops.object.camera_add(location=(2.85, -7.7, 3.76))
cam = s.camera = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 1.32)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 43
print('ORBIT_TRIANGLES', sum((len(ob.data.loop_triangles) for ob in s.objects if ob.type == 'MESH')))
bpy.ops.wm.save_as_mainfile(filepath=str(dest), copy=True, compress=True)
