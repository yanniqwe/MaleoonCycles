# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in background Blender on a small scene, after loading the blend file."""
from pathlib import Path
import secrets
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.scene import pack

scene = bpy.context.scene
if sys.argv[-2] != "--preserve-samples":
    scene.cycles.samples = 4
graph = bpy.context.evaluated_depsgraph_get()
packet = pack(graph, secrets.token_bytes(16))
with Path(sys.argv[-1]).open("xb") as stream:
    stream.write(packet)
