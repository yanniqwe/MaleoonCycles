# SPDX-License-Identifier: GPL-3.0-or-later
"""Inside official Blender 4.5.16, render the generated Arcade scene and compare a tablet EXR."""
from array import array
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy

if bpy.app.version[:3] != (4, 5, 16) or not bpy.app.background:
    raise RuntimeError("Use unmodified Blender 4.5.16 in background mode")
scene, tablet, out = (Path(v).resolve() for v in sys.argv[sys.argv.index("--") + 1:])
if not scene.is_file() or not tablet.is_file():
    raise RuntimeError("Supply the generated project and the tablet's 32-bit RGBA EXR")
out.mkdir(parents=True, exist_ok=False)
bpy.ops.wm.open_mainfile(filepath=str(scene), load_ui=False, use_scripts=False)
s = bpy.context.scene
s.render.engine = 'CYCLES'
s.cycles.device = 'CPU'
if (s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage, s.cycles.samples) != (96, 64, 100, 4):
    raise RuntimeError("Unexpected Arcade dimensions or sample count")
if s.cycles.use_adaptive_sampling or s.cycles.use_denoising or bpy.data.texts or bpy.data.libraries:
    raise RuntimeError("Expected standalone Arcade with fixed samples and no denoising")
cpu = out / 'cpu.exr'
s.render.filepath = str(cpu)
s.render.image_settings.file_format = 'OPEN_EXR'
s.render.image_settings.color_depth = '32'
s.render.image_settings.color_mode = 'RGBA'
if 'FINISHED' not in bpy.ops.render.render(write_still=True):
    raise RuntimeError("CPU render failed")


def load(file):
    image = bpy.data.images.load(str(file), check_existing=False)
    if tuple(image.size) != (96, 64) or image.channels != 4 or not image.is_float:
        raise RuntimeError("Expected 96 x 64 floating-point RGBA")
    values = array("f", [0]) * len(image.pixels)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    if not all(map(math.isfinite, values)) or any(a != 1 for a in values[3::4]):
        raise RuntimeError("Invalid RGBA values")
    return values


ref, gpu = load(cpu), load(tablet)
threshold = 1e-5
peak = total = over = 0
examples = []
for i in range(96 * 64):
    delta = [abs(gpu[4 * i + j] - ref[4 * i + j]) for j in range(3)]
    peak = max(peak, *delta)
    total += sum(delta)
    if max(delta) > threshold:
        over += 1
        if len(examples) < 16:
            examples.append([i % 96, i // 96, max(delta)])
report = dict(engine="CYCLES", cpu_version=list(bpy.app.version[:3]), threshold=threshold, passed=over == 0,
              max_abs=peak, mean_abs=total / (96 * 64 * 3), over_threshold=over, first_points_bottom_left=examples,
              rgba_sha256=hashlib.sha256(gpu.tobytes()).hexdigest())
(out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
print(json.dumps(report))
if over:
    raise RuntimeError(f"{over} pixels exceeded the strict RGB threshold")
