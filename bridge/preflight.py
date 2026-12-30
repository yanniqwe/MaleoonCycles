# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline application preflight for a dedicated portable Blender."""
from math import gcd

import bpy

from .profile import apply_film

from .application import devices, dimensions
from .scene import pack


def chosen(context):
    scene = context.scene
    if scene is None or scene.render.engine != 'CYCLES':
        return False
    device = scene.cycles.device
    return (device == 'MALEOON' or
            (device == 'GPU' and context.preferences.addons["cycles"].preferences.compute_device_type == 'MC_APP'))


def fit(render):
    """Only downsize when a whole number of aspect-ratio units fit."""
    x, y = render.resolution_x, render.resolution_y
    unit = gcd(x, y)
    x, y = x // unit, y // unit
    scale = min(unit, 256 // x, 144 // y)
    if any(n*scale < render.bl_rna.properties[prop].hard_min
           for n, prop in ((x, 'resolution_x'), (y, 'resolution_y'))):
        return None
    return x*scale, y*scale


class CYCLES_OT_maleoon_preset(bpy.types.Operator):
    bl_idname = 'cycles.maleoon_preset'
    bl_label = 'Maleoon Film Settings'
    bl_description = 'Choose a low-resolution test preset for this scene. No save, connection or render'
    bl_options = {'REGISTER', 'UNDO'}

    samples: bpy.props.IntProperty(name="Samples", default=16, min=1, max=16)
    fit_output: bpy.props.BoolProperty(name="Fit within 256 × 144", default=True)

    @classmethod
    def poll(cls, context):
        return chosen(context) and context.scene.is_editable

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        layout = self.layout
        r = context.scene.render
        layout.prop(self, "samples")
        layout.prop(self, "fit_output")
        size = fit(r) if self.fit_output else (r.resolution_x, r.resolution_y)
        if size and r.pixel_aspect_x == r.pixel_aspect_y:
            layout.label(text=f"Output at 100% • {size[0]} × {size[1]} • 3 bounces • Box filter")
        else:
            layout.label(text="Check aspect ratio and resolution before applying", icon='ERROR')
        layout.label(text="Resets sampling, exposure, clamping and time limits")
        layout.label(text="Disables denoising, compositor, sequencer, motion blur,")
        layout.label(text="transparency, OSL, culling, borders and other effects")
        layout.label(text="Keeps materials, camera, objects and lights unchanged")

    def execute(self, context):
        r = context.scene.render
        size = fit(r) if self.fit_output else (r.resolution_x, r.resolution_y)
        if r.pixel_aspect_x != r.pixel_aspect_y or not size or size[0] > 256 or size[1] > 144:
            self.report({'ERROR'}, "Set square pixels and a size that fits 256 × 144 at the same aspect ratio")
            return {'CANCELLED'}
        apply_film(context.scene, self.samples)
        r.resolution_x, r.resolution_y = size
        self.report({'INFO'}, f"Applied {size[0]} × {size[1]}. Run Check Maleoon Scene before rendering")
        return {'FINISHED'}


class CYCLES_OT_maleoon_check(bpy.types.Operator):
    bl_idname = 'cycles.maleoon_check'
    bl_label = 'Check Maleoon Scene'
    bl_description = 'Check the evaluated scene locally without opening a connection or sending a job'

    @classmethod
    def poll(cls, context):
        return chosen(context)

    def execute(self, context):
        try:
            # Sampling and output properties can change without invalidating a
            # viewport dependency graph. Re-evaluate before inspecting the copy.
            context.scene.update_tag()
            context.view_layer.update()
            packet = pack(context.evaluated_depsgraph_get(), bytes(16))
            width, height, spp, triangles = dimensions(packet)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, f"Local check only. {width} × {height}, {spp} spp, {triangles} triangles")
        return {'FINISHED'}


def draw(layout, context):
    if not chosen(context):
        return
    box = layout.box()
    box.use_property_split = False
    box.label(text="Maleoon • Experimental", icon='INFO')
    entries = devices()
    if not entries:
        box.label(text="Configure the tablet connection", icon='ERROR')
    elif entries[0][2] == "MC_TLS":
        box.label(text="Paired TLS • Checked at render time")
    else:
        box.label(text="Application file transfer")
    box.label(text="256 × 144 max • 16 spp • 4096 triangles")
    box.operator('cycles.maleoon_preset', icon='PRESET')
    box.operator('cycles.maleoon_check', icon='CHECKMARK')
