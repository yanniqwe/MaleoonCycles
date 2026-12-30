# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare a separate Blender source copy for a single local Vulkan backend."""
import argparse
import ast
from pathlib import Path
import shutil

from overlay import once
from host_overlay import gpu_dispatch

HERE = Path(__file__).resolve().parent


def registry(read, write, mobile):
    # Keep all upstream device factories and device masks intact. Reserve the same
    # pair of internal enum values in all translation units of either build.
    target = "MALEOON" if mobile else "VK_LOCAL"
    h = once(read("device/device.h"), "  DEVICE_DUMMY,",
             "  DEVICE_DUMMY,\n  DEVICE_MALEOON,\n  DEVICE_VK_LOCAL,")
    write("device/device.h", once(h, "  DEVICE_MASK_ALL =", """  DEVICE_MASK_MALEOON = 1 << DEVICE_MALEOON,
  DEVICE_MASK_VK_LOCAL = 1 << DEVICE_VK_LOCAL,
  DEVICE_MASK_ALL ="""))
    write("kernel/types.h", once(read("kernel/types.h"), "  DEVICE_KERNEL_NUM,",
                                "  DEVICE_KERNEL_MC_TRACE,\n  DEVICE_KERNEL_NUM,"))
    write("device/kernel.cpp", once(read("device/kernel.cpp"), "    case DEVICE_KERNEL_NUM:",
                                     '    case DEVICE_KERNEL_MC_TRACE: return "mc_trace";\n'
                                     '    case DEVICE_KERNEL_NUM:'))
    f = read("device/device.cpp")
    f = once(f, "bool Device::need_types_update = true;", """void mc_devices(vector<DeviceInfo> &, uint);
unique_ptr<Device> mc_create(const DeviceInfo &, Stats &, Profiler &, bool);
bool Device::need_types_update = true;""")
    f = once(f, "  if (!info.multi_devices.empty()) {", f"""  if (!info.multi_devices.empty()) {{
    for (const auto &entry : info.multi_devices) {{
      if (info.type == DEVICE_{target} || entry.type == DEVICE_{target}) {{
        return device_dummy_create(dummy_device("Mixed Vulkan requests are disabled"), stats, profiler, headless);
      }}
    }}""")
    f = once(f, "    case DEVICE_CPU:", f"""    case DEVICE_{target}:
      device = mc_create(info, stats, profiler, headless);
      if (!device) {{
        return device_dummy_create(dummy_device("Invalid local Vulkan request"), stats, profiler, headless);
      }}
      break;
    case DEVICE_CPU:""")
    f = once(f, '  if (strcmp(name, "CPU") == 0) {',
             f'  if (strcmp(name, "{target}") == 0) return DEVICE_{target};\n  if (strcmp(name, "CPU") == 0) {{')
    f = once(f, "  if (type == DEVICE_CPU) {",
             f'  if (type == DEVICE_{target}) return "{target}";\n  if (type == DEVICE_CPU) {{')
    f = once(f, "  types.push_back(DEVICE_CPU);",
             f"  types.push_back(DEVICE_CPU);\n  types.push_back(DEVICE_{target});")
    f = once(f, "  vector<DeviceInfo> devices;\n", f"""  vector<DeviceInfo> devices;
  if (mask & DEVICE_MASK_{target}) mc_devices(devices, DEVICE_MASK_{target});
""")
    f = once(f, "  assert(!subdevices.empty());", f"""  assert(!subdevices.empty());
  if (subdevices.size() > 1) {{
    for (const auto &entry : subdevices) {{
      if (entry.type == DEVICE_{target}) return dummy_device("Local Vulkan requires a single GPU");
    }}
  }}""")
    write("device/device.cpp", f)


def native(read, write, shader, mobile):
    registry(read, write, mobile)
    target = "MALEOON" if mobile else "VK_LOCAL"
    base = "device/maleoon/"

    def source(name):
        return (HERE/name).read_text("utf-8")

    write(base+"mc_job.h", source("mc_job.h"))
    write(base+"spirv.h", (shader/"spirv.h").read_text("ascii"))
    gpu_dispatch(lambda name, code: write(base+name, code))
    write(base+"library.cpp", source("library.cpp") +
          '\nextern "C" int mc_progress(uint32_t) { return 0; }\n')
    dev = source("mc_device.cpp")
    # Listing devices in another thread can overlap a render. The C driver
    # owns one set of handles and one non-local error boundary.
    dev = once(dev, "#include <cstdio>", "#include <cstdio>\n#include <mutex>")
    dev = once(dev, "void mc_devices(", "static std::mutex mc_driver;\n\nvoid mc_devices(")
    dev = once(dev, "  for (DeviceType t : {DEVICE_MALEOON, DEVICE_VK_LOCAL}) {",
               f"""  std::lock_guard<std::mutex> lock(mc_driver);
  for (DeviceType t : {{DEVICE_{target}}}) {{""")
    dev = once(dev, "    if (!mc_submit(pending))", """    std::lock_guard<std::mutex> lock(mc_driver);
    if (!mc_submit(pending))""")
    dev = once(dev, "static int schedule(MCJob *job)", "int mc_frame(Device *, MCJob *);\nstatic int schedule(MCJob *job)")
    dev = dev[:dev.index("  auto queue = device->gpu_queue_create();")] + (
        "  if (!mc_frame(device.get(), job)) return 0;\n") + dev[dev.index('  std::fprintf(stderr, "MC_DEVICE'):]
    write(base+"mc_device.cpp", dev)
    work = once(source("mc_work.cpp"), '#include "session/session.h"',
                '#include "session/session.h"\n#include "session/tile.h"')
    if "denoise_volume_guiding_buffers" not in read("integrator/path_trace_work.h"):
        work = once(work, "  void denoise_volume_guiding_buffers() override { reject(); }\n", "")
    work = once(work, "  RenderScheduler scheduler(params);", """  TileManager tiles;
  tiles.reset_scheduling(frame, make_int2(frame.width, frame.height));
  if (tiles.get_num_tiles() != 1) return 0;
  tiles.update(frame, nullptr);
  if (!tiles.next() || !tiles.done()) return 0;
  RenderScheduler scheduler(tiles, params);""")
    write(base+"mc_work.cpp", work)
    path = read("integrator/path_trace_work.cpp")
    path = once(path, "CCL_NAMESPACE_BEGIN", """CCL_NAMESPACE_BEGIN
unique_ptr<PathTraceWork> mc_work(Device *device, const bool *cancel);""")
    path = once(path, "  if (device->info.type == DEVICE_CPU) {", f"""  if (device->info.type == DEVICE_{target}) {{
    if (film || device_scene) {{
      device->set_error("Only the local Vulkan packet adapter is supported");
      return nullptr;
    }}
    return mc_work(device, cancel_requested_flag);
  }}
  if (device->info.type == DEVICE_CPU) {{""")
    write("integrator/path_trace_work.cpp", path)
    defines = "MC_LIBRARY;MC_CYCLES" + (";MALEOON_ONLY" if mobile else "")
    cmake = once(read("device/CMakeLists.txt"), "include_directories(${INC})", """
list(APPEND SRC maleoon/mc_device.cpp maleoon/mc_work.cpp maleoon/library.cpp maleoon/dispatch.c)
set_source_files_properties(maleoon/mc_device.cpp maleoon/mc_work.cpp maleoon/library.cpp
  maleoon/dispatch.c PROPERTIES COMPILE_DEFINITIONS "DEFINES")
if(WIN32)
  find_package(Vulkan REQUIRED)
  list(APPEND LIB Vulkan::Vulkan)
else()
  list(APPEND LIB vulkan)
endif()
include_directories(${INC})""".replace('"DEFINES"', '"'+defines+'"'))
    write("device/CMakeLists.txt", cmake)


def addon(read, write, mobile, verify=False):
    """Use the same add-on in a source build and a separate Windows binding test."""
    kind, index, title, direct = (("MALEOON", 11, "Maleoon", 2) if mobile else
                                  ("VK_LOCAL", 12, "Vulkan test", 3))
    package = "blender/addon/"
    bridge = HERE.parent/"bridge"
    scene = (bridge/"scene.py").read_text("utf-8")
    write(package+"mc_scene.py", scene)
    module = (bridge/"local.py").read_text("utf-8")
    module = once(module, 'KIND = "MALEOON"', f'KIND = "{kind}"')
    if verify:
        module = once(module, "import _cycles as backend", "from . import _mc_verify as backend")
        module = once(module, "api().mc_render(bpy.context.preferences, scene, packet)", "api().mc_render(packet)")
    write(package+"mc_local.py", module)

    def script(name):
        return read(package+name)

    init = once(script("__init__.py"), "class CyclesRender(",
                "from . import mc_local\n\n\nclass CyclesRender(")
    init = once(init, "    def update(self, data, depsgraph):", """    def update(self, data, depsgraph):
        if mc_local.selected(depsgraph):
            if self.session:
                engine.free(self)
                self.session = None
            return""")
    init = once(init, "        engine.render(self, depsgraph)", """        if mc_local.selected(depsgraph):
            return mc_local.render(self, depsgraph)
        engine.render(self, depsgraph)""")
    for sig in ("bake(self, depsgraph, obj, pass_type, pass_filter, width, height)",
                "view_update(self, context, depsgraph)", "view_draw(self, context, depsgraph)"):
        anchor = f"    def {sig}:"
        init = once(init, anchor, anchor+"""
        if mc_local.selected(depsgraph):
            return self.report({'ERROR'}, "Local Vulkan supports final frames only")""")
    write(package+"__init__.py", init)
    props = script("properties.py")
    if "MALEOON" in props or "VK_LOCAL" in props:
        raise ValueError("Use unmodified Cycles sources")
    label = f"('{kind}', \"{title}\", \"Experimental local GPU only\", {index})"
    props = once(props, "enum_device_type = (", "enum_device_type = (\n    "+label+",")
    start = props.index("enum_devices = (")
    end = props.index("\n)", start)
    group = props[start:end]
    if group.count("('CPU',") != 1 or group.count("('GPU',") != 1 or not group.endswith(","):
        raise ValueError("Unexpected Cycles scene device list")
    props = props[:end] + f'\n    (\'{kind}\', "{title} GPU", "Only the local GPU", {direct}),' + props[end:]
    props = once(props, "        return list\n\n    compute_device_type:",
                 "        list.append("+label+")\n        return list\n\n    compute_device_type:")
    props = once(props, "if not device[1] in {'CUDA',", f"if not device[1] in {{'{kind}', 'CUDA',")
    props = once(props, "for device_type in ('CUDA',", f"for device_type in ('{kind}', 'CUDA',")
    props = once(props, "        device_list = _cycles.available_devices(compute_device_type)",
                 f"""        if compute_device_type == '{kind}':
            from . import mc_local
            device_list = mc_local.devices()
        else:
            device_list = _cycles.available_devices(compute_device_type)""")
    write(package+"properties.py", props)
    ui = once(script("ui.py"), "        col.active = show_device_active(context)",
              f"        col.active = cscene.device == '{kind}' or get_device_type(context) == '{kind}' or show_device_active(context)")
    write(package+"ui.py", ui)
    engine = once(script("engine.py"), "def _parse_command_line():", """mc_override = None


def _parse_command_line():
    global mc_override""")
    engine = once(engine, "    if args.cycles_device:", """    mc_override = args.cycles_device
    if args.cycles_device:""")
    write(package+"engine.py", engine)


def blender(read, write, mobile):
    kind, index = ("MALEOON", 11) if mobile else ("VK_LOCAL", 12)
    direct = 2 if mobile else 3
    addon(read, write, mobile)
    write("blender/mc_python.h", (HERE/"mc_python.h").read_text("utf-8"))
    cpp = once(read("blender/python.cpp"), "#include <Python.h>", '#include <Python.h>\n#include "mc_python.h"')
    cpp = once(cpp, "  mask |= DEVICE_MASK_CPU;", f"  if (type != DEVICE_{kind}) mask |= DEVICE_MASK_CPU;")
    cpp = once(cpp, '#include "blender/util.h"', '''#include "blender/util.h"
#include "RNA_prototypes.hh"
#include "bpy_rna.hh"''')
    cpp = once(cpp, "static PyObject *available_devices_func(", """
static PyObject *mc_render_for_scene(PyObject *self, PyObject *args)
{
  PyObject *preferences_object, *scene_object, *packet;
  if (!PyArg_ParseTuple(args, "OOO", &preferences_object, &scene_object, &packet)) return nullptr;
  const auto *prefs = blender::pyrna_struct_as_ptr(preferences_object, blender::RNA_Preferences);
  if (!prefs) return nullptr;
  const auto *scene = blender::pyrna_struct_as_ptr(scene_object, blender::RNA_Scene);
  if (!scene) return nullptr;
  if (!prefs->data || !scene->data || BlenderSession::device_override != DEVICE_MASK_ALL) {
    return PyErr_Format(PyExc_RuntimeError, "Invalid scene or conflicting device override");
  }
  try {
    DeviceInfo preference;
    const DeviceInfo info = blender_device_info(*static_cast<blender::UserDef *>(prefs->data),
                                               *static_cast<blender::Scene *>(scene->data),
                                               true, false, preference, true);
    if (info.type != DEVICE_KIND || info.id != "KIND" || !info.has_gpu_queue ||
        !info.multi_devices.empty() || !info.error_msg.empty()) {
      return PyErr_Format(PyExc_RuntimeError, "Local Vulkan GPU missing, disabled or not selected");
    }
  }
  catch (...) {
    return PyErr_Format(PyExc_RuntimeError, "Local Vulkan device selection failed");
  }
  return mc_render_packet(self, packet);
}

static PyObject *available_devices_func(""".replace("KIND", kind))
    if "BL::Preferences &b_preferences" in read("blender/device.h"):
        # 4.5 uses generated RNA C++ wrappers and global StructRNA objects.
        cpp = once(cpp, '#include "RNA_prototypes.hh"\n', '')
        cpp = once(cpp, "blender::pyrna_struct_as_ptr(preferences_object, blender::RNA_Preferences)",
                   "pyrna_struct_as_ptr(preferences_object, &RNA_Preferences)")
        cpp = once(cpp, "blender::pyrna_struct_as_ptr(scene_object, blender::RNA_Scene)",
                   "pyrna_struct_as_ptr(scene_object, &RNA_Scene)")
        cpp = once(cpp, """    const DeviceInfo info = blender_device_info(*static_cast<blender::UserDef *>(prefs->data),
                                               *static_cast<blender::Scene *>(scene->data),
                                               true, false, preference, true);""", """    BL::Preferences preferences(*prefs);
    BL::Scene evaluated_scene(*scene);
    const DeviceInfo info = blender_device_info(preferences, evaluated_scene, true, false, preference, true);""")
    cpp = once(cpp, '    {"available_devices", available_devices_func, METH_VARARGS, ""},',
               '    {"mc_render", mc_render_for_scene, METH_VARARGS, ""},\n'
               '    {"available_devices", available_devices_func, METH_VARARGS, ""},')
    write("blender/python.cpp", cpp)
    write("blender/device.h", once(read("blender/device.h"), "DeviceInfo &preferences_device);",
                                   "DeviceInfo &preferences_device, bool mc_packet = false);"))
    device = once(read("blender/device.cpp"), "  COMPUTE_DEVICE_ONEAPI = 6,",
                  f"  COMPUTE_DEVICE_ONEAPI = 6,\n  COMPUTE_DEVICE_{kind} = {index},")
    device = once(device, "DeviceInfo &preferences_device)", "DeviceInfo &preferences_device, bool mc_packet)")
    device = once(device, "  DeviceInfo cpu_device = Device::available_devices(DEVICE_MASK_CPU).front();",
                  """  DeviceInfo cpu_device = mc_packet ? Device::dummy_device("CPU disabled for local Vulkan") :
                                      Device::available_devices(DEVICE_MASK_CPU).front();""")
    device = once(device, "  const ComputeDevice compute_device = (ComputeDevice)get_enum(",
                  f"""  const bool direct_gpu = get_enum(cscene, "device") == {direct};
  const ComputeDevice compute_device = direct_gpu ? COMPUTE_DEVICE_{kind} : (ComputeDevice)get_enum(""")
    device = once(device, "  if (compute_device != COMPUTE_DEVICE_CPU) {", f"""  if (mc_packet && compute_device != COMPUTE_DEVICE_{kind}) {{
    return Device::dummy_device("Select the local Vulkan GPU");
  }}
  if (compute_device != COMPUTE_DEVICE_CPU) {{""")
    device = once(device, "    const vector<DeviceInfo> devices = Device::available_devices(mask);",
                  f"""    const bool local_vulkan = compute_device == COMPUTE_DEVICE_{kind};
    if (local_vulkan) mask = DEVICE_MASK_{kind};
    const vector<DeviceInfo> devices = Device::available_devices(mask);""")
    device = once(device, "    if (!used_devices.empty()) {", f"""    if (local_vulkan) {{
      if (used_devices.size() == 1 && used_devices.front().type == DEVICE_{kind} &&
          used_devices.front().multi_devices.empty()) {{
        preferences_device = used_devices.front();
      }}
      else {{
        preferences_device = Device::dummy_device("Local Vulkan GPU unavailable or disabled");
      }}
    }}
    else if (!used_devices.empty()) {{""")
    # The standard Session cannot consume MC packets. Reject accidental entry via
    # a non-final render or scripts that bypass the add-on's final-frame callback.
    device = once(device, '    if (get_enum(cscene, "device") == 1) {',
                  '    if (direct_gpu || get_enum(cscene, "device") == 1) {')
    device = once(device, "  return device;", f"""  if (!mc_packet && (device.type == DEVICE_{kind} || direct_gpu)) {{
    return Device::dummy_device("Use the local Vulkan final-frame adapter");
  }}
  return device;""")
    write("blender/device.cpp", device)
    cmake = once(read("blender/CMakeLists.txt"), "set(INC\n", "set(INC\n  ../../../source/blender/python/intern\n")
    write("blender/CMakeLists.txt", once(cmake, "set(ADDON_FILES",
                                        "set(ADDON_FILES\n  addon/mc_local.py\n  addon/mc_scene.py"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("blender", "out"):
        p.add_argument("--"+k, type=Path, required=True)
    p.add_argument("--shader", type=Path)
    p.add_argument("--verify-extension", type=Path, help="Install the test extension in a fresh Windows portable copy")
    p.add_argument("--desktop-test", action="store_true")
    p.add_argument("--overlay-only", action="store_true", help="Emit changed files only for cross-compilation checks")
    args = p.parse_args()
    root, out = args.blender.resolve(), args.out.resolve()
    if out.exists() or any(x in (out, *out.parents) for x in (root, HERE.parent)) or (
            args.shader and args.shader.resolve() in (out, *out.parents)):
        p.error("Use a new output directory outside all source trees")
    if args.verify_extension:
        if args.shader or args.desktop_test or args.overlay_only or args.verify_extension.name != "_mc_verify.pyd":
            p.error("Supply only the verification extension, portable Blender and destination")
        versions = [v for v in ("4.5", "5.1") if (root/v/"scripts/addons_core/cycles").is_dir()]
        if len(versions) != 1:
            p.error("Expected one portable 4.5.12 or 5.1.2 installation")
        scripts = Path(versions[0])/"scripts/addons_core/cycles"
        clean = root/scripts
        if (not (root/"blender.exe").is_file() or (clean/"maleoon").exists() or
                (clean/"mc_local.py").exists() or not args.verify_extension.is_file()):
            p.error("Use the original portable archive and a compiled binding")
        files = {}

        def read_script(name):
            return (clean/Path(name).name).read_text("utf-8")

        def save_script(name, text):
            ast.parse(text, name)
            files[Path(name).name] = text

        addon(read_script, save_script, False, verify=True)
        shutil.copytree(root, out, ignore=shutil.ignore_patterns("*.pdb", "__pycache__", "config"))
        for name, text in files.items():
            (out/scripts/name).write_text(text, encoding="utf-8", newline="\n")
        shutil.copyfile(args.verify_extension, out/scripts/args.verify_extension.name)
        (out/versions[0]/"config").mkdir()
        print(out/"blender.exe")
        return
    if not args.shader:
        p.error("Source builds require --shader")
    version = (root/"source/blender/blenkernel/BKE_blender_version.h").read_text("utf-8")
    import re
    values = dict(re.findall(r"^#define\s+(BLENDER_VERSION(?:_PATCH)?)\s+(\d+)\b", version, re.M))
    if (values.get("BLENDER_VERSION"), values.get("BLENDER_VERSION_PATCH")) not in {
            ("501", "2"), ("405", "12")}:
        p.error("Expected Blender 5.1.2 or the supported HarmonyOS 4.5.12 tree")
    src = root/"intern/cycles"
    files = {}

    def read(name):
        return (src/name).read_text("utf-8")

    def write(name, text):
        if name.endswith(".py"):
            ast.parse(text, name)
        files[name] = text

    native(read, write, args.shader, not args.desktop_test)
    blender(read, write, not args.desktop_test)
    if not args.overlay_only:
        if (root/".git").exists():
            p.error("Use a clean unpacked release archive")
        shutil.copytree(root, out)
    for name, text in files.items():
        path = out/"intern/cycles"/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print("Generated", len(files), "files for", "VK_LOCAL" if args.desktop_test else "MALEOON")


if __name__ == "__main__":
    main()
