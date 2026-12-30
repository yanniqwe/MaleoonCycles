# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a private, single-tile slice of Cycles. No objects cross the C ABI."""
from pathlib import Path

from overlay import once

here = Path(__file__).resolve().parent


def generate_host(src, out, *, mobile):
    def write(name, text):
        path = out/name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")

    def read(name):
        return (src/name).read_text("utf-8")

    # Buffer metadata is never serialized as nodes or EXR tiles in this build.
    h = read("session/buffers.h")
    for cls in ("BufferPass", "BufferParams"):
        h = once(h, f"class {cls} : public Node", f"class {cls}")
        h = once(h, f"~{cls}() override", f"~{cls}()")
    write("session/buffers.h", h.replace("  NODE_DECLARE", ""))
    b = read("session/buffers.cpp")
    p = read("scene/pass.cpp")
    info = p[p.index("PassInfo Pass::get_info(const PassType"):p.index("bool Pass::contains")]
    write("session/buffers.cpp", '#include "util/time.h"\n' +
          b[:b.index("NODE_DEFINE(BufferPass)")] + info +
          "BufferPass::BufferPass() = default;\n" +
          b[b.index("PassInfo BufferPass::get_info"):b.index("NODE_DEFINE(BufferParams)")] +
          "BufferParams::BufferParams() { reset_pass_offset(); }\n" +
          b[b.index("void BufferParams::update_passes()"):b.index("void BufferParams::update_passes(const")] +
          b[b.index("void BufferParams::reset_pass_offset"):b.index("void RenderBuffers::zero")] +
          "CCL_NAMESPACE_END\n")

    w = read("integrator/path_trace_work.cpp")
    w = w[:w.index('#include "integrator/path_trace_display.h"')] + (
        '#include "integrator/path_trace_work.h"\n\nCCL_NAMESPACE_BEGIN\n'
        'unique_ptr<PathTraceWork> mc_work(Device *, const bool *);\n') + w[w.index("unique_ptr<PathTraceWork> PathTraceWork::create"):]
    w = w[:w.index("  if (device->info.type")] + """
#ifdef MALEOON_ONLY
  constexpr DeviceType target = DEVICE_MALEOON;
#else
  constexpr DeviceType target = DEVICE_VK_LOCAL;
#endif
  if (film || device_scene || device->info.type != target) return nullptr;
  return mc_work(device, cancel_requested_flag);
}

""" + w[w.index("PathTraceWork::PathTraceWork"):w.index("void PathTraceWork::copy_to_render_buffers")]
    write("integrator/path_trace_work.cpp", w+"CCL_NAMESPACE_END\n")

    # Keep the upstream scheduler logic, pin its tile queries to one full frame.
    h = once(read("device/denoise.h"), "class DenoiseParams : public Node", "class DenoiseParams")
    write("device/denoise.h", once(once(h, "  NODE_DECLARE", ""), "DenoiseParams();",
                                   "DenoiseParams() = default;"))
    d = read("device/denoise.cpp")
    s = read("integrator/render_scheduler.cpp") + "\nCCL_NAMESPACE_BEGIN\n" + (
        d[d.index("const char *denoiserTypeToHumanReadable"):d.index("const NodeEnum *")]) + "CCL_NAMESPACE_END\n"
    s = once(s, "TileManager &tile_manager, ", "")
    s = once(s, "      tile_manager_(tile_manager),", "")
    s = s.replace("tile_manager_.has_multiple_tiles()", "false").replace("tile_manager_.done()", "true")
    write("integrator/render_scheduler.cpp", s)
    h = once(read("integrator/render_scheduler.h"), "TileManager &tile_manager, ", "")
    write("integrator/render_scheduler.h", once(h, "  TileManager &tile_manager_;", ""))

    d = (here/"mc_device.cpp").read_text("utf-8")
    d = once(d, "static int schedule(MCJob *job)", """
int mc_frame(Device *, MCJob *);
#ifndef MALEOON_ONLY
extern "C" int mc_enumerate_local() {
  return Device::available_devices(DEVICE_MASK_VK_LOCAL).size() == 1;
}
#endif
static int schedule(MCJob *job)""")
    write("mc_device.cpp", d[:d.index("  auto queue = device->gpu_queue_create();")] +
          "  if (!mc_frame(device.get(), job)) return 0;\n" + d[d.index('  std::fprintf(stderr, "MC_DEVICE'):])

    # Keep the signed mobile ABI and its small input limits independent.
    lib = (here/"library.cpp").read_text("utf-8")
    if mobile:
        write("library.cpp", lib + '\nextern "C" int mc_progress(uint32_t) { return 0; }\n')
    else:
        desktop_library(out, lib)
    gpu_dispatch(write)


def desktop_library(out, lib):
    for old, new in [("mc_cycles_v1", "mc_host_render"), ("131102", "3200030"),
                     ("1,256)", "1,2048)"), ("1,144)", "1,2048)"), ("1,16)", "1,1024)"),
                     ("1,4096)", "1,100000)"), ("if (capacity !=", "if (w*h > 2097152 || capacity !=")]:
        lib = once(lib, old, new)
    lib = once(lib, "size_t capacity)", "size_t capacity, int (*progress)(uint32_t))")
    lib = once(lib, "namespace {", """
static thread_local int (*callback)(uint32_t) = nullptr;
extern "C" int mc_progress(uint32_t done) { return callback && callback(done); }
namespace {""")
    lib = once(lib, "    if (!mc_schedule(&job)) return 8;", """
    callback = progress;
    struct Clear { ~Clear() { callback = nullptr; } } clear;
    if (!mc_schedule(&job)) return 8;""")
    (out/"library.cpp").write_text(lib + """
extern "C" int mc_enumerate_local();
extern "C" MC_EXPORT int mc_host_probe() {
  if (active.test_and_set(std::memory_order_acquire)) return -1;
  Reset reset;
  try { return mc_enumerate_local(); } catch (...) { return 0; }
}
""", encoding="utf-8")


def gpu_dispatch(write):
    c = (here.parent/"native/main.c").read_text("utf-8")
    # Enumerate without creating a logical device on every preference redraw.
    c = once(c, "select_gpu(int maleoon)", "select_gpu(int maleoon, int probe)")
    c = once(c, "if (!select_gpu(target))", "if (!select_gpu(target,1))")
    c = once(c, "instance=select_gpu(target);", "instance=select_gpu(target,0);")
    c = once(c, "    float priority=", "    if (probe) return instance;\n    float priority=")
    c = once(c, "        VK(vkQueueWaitIdle(queue));", """
        VK(vkQueueWaitIdle(queue));
        CHECK(mc_report(now()-start_batch),"Cycles timing report failed");""")
    write("dispatch.c", once(c, """    for (uint32_t first=0;first<spp;first+=8) {
        uint32_t batch[2]={first,spp-first<8?spp-first:8};""", """
    extern uint32_t mc_batch(uint32_t first);
    extern int mc_report(double elapsed);
    for (uint32_t first=0;first<spp;) {
        uint32_t count=mc_batch(first);
        CHECK(count && count<=8 && count<=spp-first,"Cancelled or invalid Cycles sample range");
        uint32_t batch[2]={first,count};
        first+=count;
        double start_batch=now();"""))
