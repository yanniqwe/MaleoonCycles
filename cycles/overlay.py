# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a worker-only overlay against Blender 5.1.2. Never edit upstream."""
from pathlib import Path


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected one Blender 5.1.2 anchor: {before}")
    return text.replace(before, after)


def generate(src: Path, out: Path):
    def write(name, data):
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data, encoding="utf-8")

    def read(name):
        return (src/name).read_text("utf-8")

    h = once(read("device/device.h"), "  DEVICE_DUMMY,",
             "  DEVICE_DUMMY,\n  DEVICE_MALEOON,\n  DEVICE_VK_LOCAL,")
    h = once(h, "  DEVICE_MASK_ALL =", """  DEVICE_MASK_MALEOON = 1 << DEVICE_MALEOON,
  DEVICE_MASK_VK_LOCAL = 1 << DEVICE_VK_LOCAL,
  DEVICE_MASK_ALL =""")
    write("device/device.h", h)
    write("kernel/types.h", once(read("kernel/types.h"), "  DEVICE_KERNEL_NUM,",
                                 "  DEVICE_KERNEL_MC_TRACE,\n  DEVICE_KERNEL_NUM,"))
    write("device/kernel.cpp", once(read("device/kernel.cpp"), "    case DEVICE_KERNEL_NUM:",
                                     '    case DEVICE_KERNEL_MC_TRACE: return "mc_trace";\n'
                                     '    case DEVICE_KERNEL_NUM:'))
    cc = read("device/device.cpp")
    cc = once(cc, "bool Device::need_types_update = true;", """void mc_devices(vector<DeviceInfo> &, uint);
unique_ptr<Device> mc_create(const DeviceInfo &, Stats &, Profiler &, bool);
bool Device::need_types_update = true;""")
    # The executable accepts a host-built threaded BVH only. No upstream CPU,
    # dummy or multi-device factory is linked into it.
    i = cc.index("  assert(bvh->params.bvh_layout", cc.index("void Device::build_bvh("))
    j = cc.index("\n}", i)
    cc = cc[:i] + '  set_error("Expected a prebuilt MC scene");' + cc[j:]
    cc = once(cc, "    return device_multi_create(info, stats, profiler, headless);",
              "    return nullptr;")
    cc = once(cc, """    case DEVICE_CPU:
      device = device_cpu_create(info, stats, profiler, headless);
      break;""", """    case DEVICE_MALEOON:
    case DEVICE_VK_LOCAL:
      return mc_create(info, stats, profiler, headless);""")
    cc = once(cc, "    device = device_dummy_create(info, stats, profiler, headless);",
              "    return nullptr;")
    cc = once(cc, '  if (strcmp(name, "CPU") == 0) {', """  if (strcmp(name, "MALEOON") == 0) return DEVICE_MALEOON;
  if (strcmp(name, "VK_LOCAL") == 0) return DEVICE_VK_LOCAL;
  if (strcmp(name, "CPU") == 0) {""")
    cc = once(cc, "  if (type == DEVICE_CPU) {", """  if (type == DEVICE_MALEOON) return "MALEOON";
  if (type == DEVICE_VK_LOCAL) return "VK_LOCAL";
  if (type == DEVICE_CPU) {""")
    cc = once(cc, "  types.push_back(DEVICE_CPU);", """  types.push_back(DEVICE_MALEOON);
#ifndef MALEOON_ONLY
  types.push_back(DEVICE_VK_LOCAL);
#endif""")
    i = cc.index("  if (mask & DEVICE_MASK_CPU) {", cc.index("vector<DeviceInfo> Device::available_devices"))
    j = cc.index("#ifdef WITH_METAL", i)
    cc = cc[:i] + "  mc_devices(devices, mask);\n" + cc[j:]
    cc = once(cc, '    capabilities += device_cpu_capabilities() + "\\n";',
              '    capabilities = "CPU disabled";')
    # Exclude unused helpers that reference the CPU kernels, multi-device
    # scheduler and generic texture allocator even in a Windows static link.
    i = cc.index("DeviceInfo Device::get_multi_device(")
    cc = cc[:i] + cc[cc.index("void Device::tag_update()", i):]
    i = cc.index("const CPUKernels &Device::get_cpu_kernels()")
    cc = cc[:i] + cc[cc.index("void Device::get_cpu_kernel_thread_globals(", i):]
    cc = cc[:cc.index("GPUDevice::~GPUDevice()")] + "CCL_NAMESPACE_END\n"
    write("device/device.cpp", cc)
