# SPDX-License-Identifier: GPL-3.0-or-later
"""Adapt the Maleoon registration from the project Cycles generator."""
def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected one Blender 4.5.16 anchor: {before}")
    return text.replace(before, after)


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


