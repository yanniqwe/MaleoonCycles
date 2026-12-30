# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in film and sampling preset. Affects the open scene only. Does not save or render."""
import bpy


def apply_film(scene, samples):
    r, c = scene.render, scene.cycles
    r.engine = 'CYCLES'
    r.use_sequencer = r.use_compositing = r.use_border = r.use_multiview = False
    r.use_motion_blur = r.film_transparent = r.use_freestyle = r.use_simplify = False
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    c.samples = samples
    c.max_bounces = c.diffuse_bounces = 3
    c.pixel_filter_type = 'BOX'
    c.use_denoising = c.use_adaptive_sampling = c.use_animated_seed = False
    c.sample_clamp_direct = c.sample_clamp_indirect = c.time_limit = 0
    c.use_guiding = c.use_sample_subset = c.use_fast_gi = c.shading_system = False
    c.use_camera_cull = c.use_distance_cull = False
    c.film_exposure = 1


if __name__ == "__main__":
    scene = bpy.context.scene
    prefs = bpy.context.preferences.addons["cycles"].preferences
    device = scene.cycles.device
    mobile = device == 'MALEOON' or (device == 'GPU' and prefs.compute_device_type == 'MC_APP')
    apply_film(scene, 16 if mobile else 64)
    if mobile and (scene.render.resolution_x > 256 or scene.render.resolution_y > 144):
        print("Set the output size within 256 × 144. This script preserves the output dimensions.")
    print("Film settings applied. Check geometry, world, materials and light before rendering.")
