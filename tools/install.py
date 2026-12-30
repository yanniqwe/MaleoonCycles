# SPDX-License-Identifier: GPL-3.0-or-later
"""Create an isolated Windows Blender installation from a clean portable ZIP."""
import argparse
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]


def edit(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f"Incompatible Cycles scripts: {anchor}")
    return text.replace(anchor, replacement)


def patch(cycles, host=False):
    init = (cycles / "__init__.py").read_text("utf-8")
    init = edit(init, "class CyclesRender(", "from . import maleoon\n\n\nclass CyclesRender(")
    init = edit(init, "    def update(self, data, depsgraph):", """    def update(self, data, depsgraph):
        if maleoon.selected(depsgraph):
            if self.session:
                engine.free(self)
                self.session = None
            return""")
    init = edit(init, "        engine.render(self, depsgraph)", """        if maleoon.selected(depsgraph):
            return maleoon.render(self, depsgraph)
        engine.render(self, depsgraph)""")
    for signature in ["bake(self, depsgraph, obj, pass_type, pass_filter, width, height)",
                      "view_update(self, context, depsgraph)", "view_draw(self, context, depsgraph)"]:
        anchor = f"    def {signature}:"
        init = edit(init, anchor, anchor + """
        if maleoon.selected(depsgraph):
            return self.report({'ERROR'}, "Vulkan supports final frames only")""")
    props = (cycles / "properties.py").read_text("utf-8")
    props = edit(props, "\n)\n\nenum_bvh_layouts", """
    ('MALEOON', "Maleoon GPU (HarmonyOS)", "Only the configured remote Maleoon GPU"),
    ('VK_LOCAL', "Vulkan GPU (local test)", "Only a local physical GPU for verification"),
)\n\nenum_bvh_layouts""")
    if host:
        # Reserve 7 and 8 for other experimental ports. Never patch a second backend in place.
        if "MALEOON" in (cycles / "properties.py").read_text("utf-8"):
            raise ValueError("Expected a clean Cycles installation")
        props = edit(props, """    ('VK_LOCAL', "Vulkan GPU (local test)", "Only a local physical GPU for verification"),\n""", "")
        props = edit(props, "enum_device_type = (", """enum_device_type = (
    ('MC_VULKAN', "Vulkan", "Experimental local GPU", 10),
    ('MC_APP', "Maleoon", "Paired tablet or file transfer", 9),""")
        props = edit(props, "        return list\n\n    compute_device_type:", """        list.append(('MC_VULKAN', "Vulkan", "Experimental local GPU only", 10))
        list.append(('MC_APP', "Maleoon", "Render on a configured Maleoon tablet", 9))
        return list

    compute_device_type:""")
        props = edit(props, "        device_list = _cycles.available_devices(compute_device_type)",
                     """        if compute_device_type == 'MC_VULKAN':
            from .maleoon import host
            device_list = host.devices()
        elif compute_device_type == 'MC_APP':
            from .maleoon import application
            device_list = application.devices()
        else:
            device_list = _cycles.available_devices(compute_device_type)""")
        props = edit(props, "if not device[1] in {'CUDA',", "if not device[1] in {'MC_VULKAN', 'MC_APP', 'CUDA',")
        props = edit(props, "for device_type in ('CUDA',", "for device_type in ('MC_VULKAN', 'MC_APP', 'CUDA',")
    ui = (cycles / "ui.py").read_text("utf-8")
    ui = edit(ui, "        col.active = show_device_active(context)",
              "        col.active = True  # allow choosing a standalone GPU")
    if host:
        ui = edit(ui, "\nclasses = (\n", "\nfrom .maleoon import preflight\n\nclasses = (\n"
                  "    preflight.CYCLES_OT_maleoon_preset,\n    preflight.CYCLES_OT_maleoon_check,\n")
        ui = edit(ui, '        col.prop(cscene, "device")',
                  '        col.prop(cscene, "device")\n        preflight.draw(layout, context)')
    return {"__init__.py": init, "properties.py": props, "ui.py": ui}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("blender", "build", "dest"):
        p.add_argument("--"+key, type=Path, required=True)
    p.add_argument("--host", action="store_true", help="Use the 5.1 in-process desktop backend")
    a = p.parse_args()
    source, build, dest = [x.resolve() for x in (a.blender, a.build, a.dest)]
    if dest.exists() or source in dest.parents or root == dest or root in dest.parents:
        p.error("Use a new directory outside the portable Blender and source trees")
    files = [build / x for x in ("worker", "worker.exe") if (build / x).is_file()]
    if a.host:
        if not (build/"mc_host.dll").is_file():
            p.error("Missing mc_host.dll")
        files = [build/"mc_host.dll", root/"bridge/host.py", root/"bridge/preflight.py", root/"tools/profile.py"]
    if not files or not (source/"blender.exe").is_file():
        p.error("Missing worker or portable Blender")
    cycles, = source.glob("5.*/scripts/addons_core/cycles")
    if cycles.parents[2].name not in {"5.1", "5.3"} or (cycles / "maleoon").exists():
        p.error("Expected an unmodified portable Blender 5.1 or 5.3")
    if a.host and cycles.parents[2].name != "5.1":
        p.error("The host adapter requires Blender 5.1.2")
    scripts = patch(cycles, a.host)
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("*.pdb", "__pycache__", "config"))
    target = dest / cycles.relative_to(source)
    for name, text in scripts.items():
        (target / name).write_text(text, encoding="utf-8")
    mod = target / "maleoon"
    mod.mkdir()
    for path in [root/"bridge"/"__init__.py", root/"bridge"/"scene.py", root/"bridge"/"application.py",
                 root/"bridge"/"link.py", *files]:
        shutil.copyfile(path, mod / path.name)
    (target.parents[2] / "config").mkdir(exist_ok=True)
    print(dest / "blender.exe")


if __name__ == "__main__":
    main()
