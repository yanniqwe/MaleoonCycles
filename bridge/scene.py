# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluated mesh to a small, versioned, little-endian GPU scene."""
import math
import struct


def require(test, message):
    if not test:
        raise ValueError(message)


def constant(node, name):
    port = node.inputs[name]
    require(not port.is_linked, f"Linked {name} is unsupported")
    return port.default_value


def surface(block, output_type, shader_type):
    require(getattr(block, "use_nodes", True), "Enable nodes on materials, lights and the world")
    tree = block.node_tree
    require(tree is not None, "A node tree is required")
    outputs = [n for n in tree.nodes if n.type == output_type and n.is_active_output
               and n.target in {'ALL', 'CYCLES'}]
    require(len(outputs) == 1, "Expected one active output")
    output = outputs[0]
    require(all(not p.is_linked for p in output.inputs if p.name != "Surface"),
            "Volume, displacement and other output links are unsupported")
    links = output.inputs["Surface"].links
    require(len(links) == 1 and links[0].is_valid and not links[0].is_muted,
            "Expected one surface link")
    shader = links[0].from_node
    require(shader.type == shader_type and not shader.mute, f"Expected {shader_type}")
    return shader


def albedo(material):
    require(material is not None, "Missing material")
    node = surface(material, 'OUTPUT_MATERIAL', 'BSDF_DIFFUSE')
    require(not node.inputs["Normal"].is_linked and constant(node, "Roughness") == 0,
            "Only flat Diffuse BSDF with roughness 0 is supported")
    rgb = tuple(constant(node, "Color")[:3])
    require(all(0 <= v <= 1 for v in rgb), "Albedo outside [0,1]")
    return rgb


def validate(scene):
    r, c = scene.render, scene.cycles
    require(r.engine == 'CYCLES', "Select Cycles")
    require(not (r.use_border or r.use_motion_blur or r.film_transparent or r.use_multiview
                 or r.use_freestyle or r.use_sequencer or r.use_compositing),
            "Disable border, motion blur, transparency, multiview, Freestyle, sequencer and compositor")
    require(r.pixel_aspect_x == r.pixel_aspect_y and r.resolution_percentage == 100,
            "Require square pixels and 100% resolution")
    require(1 <= r.resolution_x <= 2048 and 1 <= r.resolution_y <= 2048
            and r.resolution_x*r.resolution_y <= 2097152, "Resolution exceeds limits")
    require(not (c.use_fast_gi or c.use_camera_cull or c.use_distance_cull or r.use_simplify),
            "Disable Fast GI, culling and Simplify")
    require(len(scene.view_layers) == 1, "Require one view layer")
    layer = scene.view_layers[0]
    require(layer.use_sky and layer.use_solid, "Require sky and solid rendering")
    require(layer.use_pass_combined and not layer.material_override and not layer.samples
            and not layer.use_pass_cryptomatte_object and not layer.use_pass_cryptomatte_asset
            and not layer.use_pass_cryptomatte_material and not layer.aovs and not layer.lightgroups
            and not any(getattr(layer, k) for k in dir(layer)
                        if k.startswith("use_pass_") and k not in {"use_pass_combined", "use_pass_cryptomatte_accurate"})
            and not any(getattr(layer.cycles, k) for k in dir(layer.cycles)
                        if k.startswith(("use_pass_", "pass_", "denoising_store_passes"))),
            "Combined only, without view layer overrides")
    require(not (c.use_denoising or c.use_adaptive_sampling or c.use_animated_seed
                 or c.sample_clamp_direct or c.sample_clamp_indirect or c.time_limit
                 or c.use_guiding or c.use_sample_subset or c.shading_system),
            "Disable denoise, adaptive sampling, animated seed, clamping, time limit, guiding, subset and OSL")
    require(c.pixel_filter_type == 'BOX' and c.film_exposure == 1,
            "Require Box pixel filter and unit film exposure")
    require(1 <= c.samples <= 1024 and 0 <= c.seed < 2**24 and
            0 <= c.max_bounces <= 6 and c.diffuse_bounces >= c.max_bounces,
            "Samples, seed or bounce limits unsupported")


def gather(graph):
    triangles = []
    light = None
    for inst in graph.object_instances:
        ob = inst.object
        if ob.hide_render:
            continue
        require(not ob.particle_systems, "Particles unsupported")
        require(not inst.is_instance and not ob.is_instancer, "Instances unsupported")
        if ob.type in {'CAMERA', 'EMPTY'}:
            continue
        require(not (ob.is_holdout or ob.indirect_only_get(view_layer=graph.view_layer))
                and (ob.type == 'LIGHT' or (not ob.is_shadow_catcher and ob.visible_camera))
                and ob.visible_shadow and ob.visible_diffuse,
                "Unsupported ray visibility or holdout")
        require(not ob.light_linking.blocker_collection and not ob.light_linking.receiver_collection,
                "Light linking unsupported")
        tr = inst.matrix_world.copy()
        if ob.type == 'LIGHT':
            lamp = ob.data
            require(light is None and lamp.type == 'POINT' and lamp.shadow_soft_size == 0
                    and lamp.use_shadow and not getattr(lamp, "use_temperature", False) and not lamp.use_custom_distance
                    and lamp.diffuse_factor == 1 and lamp.energy > 0, "Require one unmodified point light of radius 0")
            require(lamp.cycles.max_bounces >= graph.scene_eval.cycles.max_bounces,
                    "Light bounce restriction unsupported")
            emission = surface(lamp, 'OUTPUT_LIGHT', 'EMISSION')
            require(tuple(constant(emission, "Color")[:3]) == (1, 1, 1)
                    and constant(emission, "Strength") == 1, "Require default lamp emission")
            power = lamp.energy * 2 ** getattr(lamp, "exposure", 0)
            light = (tuple(tr.translation), tuple(power*x for x in lamp.color))
            continue
        require(ob.type == 'MESH', f"Unsupported object type {ob.type}")
        mesh = ob.data
        require(not mesh.has_custom_normals and not any(p.use_smooth for p in mesh.polygons),
                "Smooth shading and custom normals unsupported")
        require(len(triangles)+len(mesh.loop_triangles) <= 100000, "Too many triangles")
        colors = [albedo(s.material) for s in ob.material_slots]
        verts = [tr @ v.co for v in mesh.vertices]
        for face in mesh.loop_triangles:
            require(face.material_index < len(colors), "Missing material slot")
            a, b, c = (verts[i] for i in face.vertices)
            require((b-a).cross(c-a).length > 1e-8, "Degenerate triangle")
            triangles.append((a, b, c, colors[face.material_index]))
    require(triangles and light, "Require mesh geometry and a point light")
    return triangles, light


def bvh(triangles):
    nodes = []
    centers = [(a+b+c)/3 for a, b, c, _ in triangles]

    def build(ids):
        index = len(nodes)
        nodes.append(None)
        if len(ids) == 1:
            leaf = ids[0]
            points = triangles[leaf][:3]
            lo = [min(p[k] for p in points)-1e-5 for k in range(3)]
            hi = [max(p[k] for p in points)+1e-5 for k in range(3)]
        else:
            leaf = -1
            axis = max(range(3), key=lambda k: max(centers[i][k] for i in ids)
                       - min(centers[i][k] for i in ids))
            ids.sort(key=lambda i: centers[i][axis])
            mid = len(ids)//2
            l0, l1 = build(ids[:mid])
            r0, r1 = build(ids[mid:])
            lo = list(map(min, l0, r0))
            hi = list(map(max, l1, r1))
        nodes[index] = (*lo, len(nodes), *hi, leaf)
        return lo, hi

    build(list(range(len(triangles))))
    return nodes


def pack(graph, token):
    scene = graph.scene_eval
    validate(scene)
    r, c = scene.render, scene.cycles
    cam = scene.camera
    require(cam and cam.type == 'CAMERA' and cam.data.type == 'PERSP' and not cam.data.dof.use_dof,
            "Require perspective camera without depth of field")
    rot = cam.matrix_world.to_3x3().normalized()
    require(rot.is_orthogonal and rot.determinant() > 0, "Camera shear or reflection")
    # view_frame returns top-right, bottom-right, bottom-left, top-left.
    _, br, bl, tl = [rot @ (v / -v.z) for v in cam.data.view_frame(scene=scene)]
    require(scene.world is not None, "Set a constant World background")
    require(scene.world.cycles_visibility.camera and scene.world.cycles_visibility.diffuse,
            "World must be visible to camera and diffuse rays")
    sky = surface(scene.world, 'OUTPUT_WORLD', 'BACKGROUND')
    world = tuple(x*constant(sky, "Strength") for x in constant(sky, "Color")[:3])
    tris, (pos, power) = gather(graph)
    result = bytearray(b"MCINPUT1" + token)

    def put(*values):
        require(all(math.isfinite(x) and abs(x) <= 2**24 for x in values),
                "Invalid input or scene scale")
        result.extend(struct.pack(f"<{len(values)}f", *values))

    put(r.resolution_x, r.resolution_y, c.samples, c.max_bounces,
        *cam.matrix_world.translation, cam.data.clip_start, *bl, cam.data.clip_end,
        *(br-bl), len(tris), *(tl-bl), c.seed, *world, 0, *pos, 0, *power, 0)
    for node in bvh(tris):
        put(*node)
    for a, b, d, rgb in tris:
        put(*a, 0, *(b-a), 0, *(d-a), 0, *rgb, 0)
    return result


def decode(packet, out, keys, *, mobile):
    import numpy as np
    w, h, spp, depth = map(int, struct.unpack_from("<4f", packet, 24))
    triangles, = struct.unpack_from("<f", packet, 84)
    require(out.shape == (32+4*w*h,) and np.isfinite(out).all() and out[7] >= 0
            and np.all(out[35::4] == 1), "Invalid film")
    require(out[:7].tolist() == [5101, int(mobile), w, h, spp, depth, triangles] and
            out[8:16].tolist() == list(struct.unpack_from("<8H", packet, 8)), "Stale or misrouted film")
    counts = {}
    for name, (lo, hi) in zip(keys, out[16:32].reshape(8, 2), strict=True):
        require(0 <= lo < 65536 and 0 <= hi < 2**24 and int(lo) == lo and int(hi) == hi,
                "Invalid Vulkan counter")
        counts[name] = int(lo)+65536*int(hi)
    require(counts["samples"] == w*h*spp and counts["boxes"] >= counts["samples"]
            and counts["secondary"] <= counts["continuations"]
            and counts["blocked"] <= counts["shadows"], "Incomplete work")
    return out[32:], dict(counts, worker_s=float(out[7]), route="maleoon" if mobile else "local",
                          in_process=not mobile)
