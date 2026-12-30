// SPDX-License-Identifier: GPL-3.0-or-later
#include "device/device.h"
#include "device/queue.h"
#include "integrator/path_trace_work.h"
#include "session/session.h"
#include "mc_job.h"
#include <cstdio>
#include <cstring>

CCL_NAMESPACE_BEGIN

// A queue submission retains its Vulkan film. Each completed batch reports
// wall time before Cycles chooses the next range. No exceptions cross C.
struct Stream {
  RenderScheduler &scheduler;
  RenderWork current = {};
  uint32_t next = 0, batches = 0;
};
static thread_local Stream *stream = nullptr;
extern "C" int mc_progress(uint32_t);

extern "C" uint32_t mc_batch(uint32_t first)
{
  if (!stream || stream->next != first || mc_progress(first)) return 0;
  try {
    auto &s = *stream;
    s.current = s.scheduler.get_render_work();
    const auto range = s.current.path_trace;
    if (range.start_sample != int(first) || range.sample_offset ||
        s.current.resolution_divider != 1 || range.num_samples <= 0) return 0;
    s.scheduler.report_work_begin(s.current);
    return range.num_samples;
  } catch (...) { return 0; }
}

extern "C" int mc_report(double elapsed)
{
  if (!stream || !(elapsed >= 0)) return 0;
  try {
    auto &s = *stream;
    s.scheduler.report_path_trace_time(s.current, elapsed, false);
    s.next += s.current.path_trace.num_samples;
    ++s.batches;
    return 1;
  } catch (...) { return 0; }
}
class MCWork final : public PathTraceWork {
  unique_ptr<DeviceQueue> queue;
  MCJob *job = nullptr;
  bool ready = false;
  void reject() { device_->set_error("Unsupported MC path trace operation"); }

 public:
  MCWork(Device *device, const bool *cancel) : PathTraceWork(device, nullptr, nullptr, cancel) {}
  void bind(MCJob *packet) { job = packet; }
  void init_execution() override {
    queue = device_->gpu_queue_create();
    if (queue) queue->init_execution();
    else reject();
  }
  void render_samples(RenderStatistics &, int first, int count, int offset) override {
    if (!job || !queue || ready || is_cancel_requested() || has_multiple_works() ||
        offset || first || count != int(job->spp) || !stream) return reject();
    MCJob submission = *job;
    submission.rgba = buffers_->buffer.data();
    const device_ptr ptr = reinterpret_cast<device_ptr>(&submission);
    const DeviceKernelArguments args(&ptr);
    if (!queue->enqueue(DEVICE_KERNEL_MC_TRACE, job->w*job->h, args) ||
        !queue->synchronize() || stream->next != job->spp) return reject();
    job->seconds = submission.seconds;
    ready = true;
  }
  bool copy_render_buffers_from_device() override { return ready; }
  bool copy_render_buffers_to_device() override { reject(); return false; }
  bool zero_render_buffers() override { reject(); return false; }
  void copy_to_display(PathTraceDisplay *, PassMode, int) override { reject(); }
  void destroy_gpu_resources(PathTraceDisplay *) override {}
  int adaptive_sampling_converge_filter_count_active(float, bool) override { reject(); return -1; }
  void denoise_volume_guiding_buffers() override { reject(); }
  void cryptomatte_postproces() override { reject(); }
};

unique_ptr<PathTraceWork> mc_work(Device *device, const bool *cancel)
{
  return make_unique<MCWork>(device, cancel);
}

int mc_frame(Device *device, MCJob *job)
{
  SessionParams params;
  params.device = device->info;
  params.headless = params.background = true;
  params.use_auto_tile = params.use_resolution_divider = false;
  params.samples = job->spp;
  BufferParams frame;
  frame.width = frame.window_width = frame.full_width = job->w;
  frame.height = frame.window_height = frame.full_height = job->h;
  frame.samples = params.samples;
  BufferPass pass;
  pass.type = PASS_COMBINED;
  pass.offset = 0;
  frame.passes.push_back(pass);
  frame.update_passes();
  if (frame.pass_stride != 4 || frame.get_pass_offset(PASS_COMBINED) != 0) return 0;

  bool cancel = false;
  auto work = PathTraceWork::create(device, nullptr, nullptr, &cancel);
  if (!work) return 0;
  static_cast<MCWork *>(work.get())->bind(job);
  RenderBuffers *buffers = work->get_render_buffers();
  buffers->reset(frame);
  if (!buffers->buffer.data()) return 0;
  work->set_effective_buffer_params(frame, frame, frame);
  work->init_execution();

  RenderScheduler scheduler(params);
  scheduler.set_sample_params(params.samples, false, 0, 0);
  scheduler.set_limit_samples_per_update(8);
  scheduler.reset(frame);
  PathTraceWork::RenderStatistics stats;
  Stream frame_stream{scheduler};
  if (stream || device->have_error()) return 0;
  stream = &frame_stream;
  struct ClearStream {
    ~ClearStream() { stream = nullptr; }
  } clear;
  work->render_samples(stats, 0, params.samples, 0);
  if (device->have_error() || frame_stream.next != job->spp || mc_progress(job->spp)) return 0;
  if (!work->copy_render_buffers_from_device() ||
      scheduler.get_num_rendered_samples() != params.samples) return 0;
  std::memcpy(job->rgba, buffers->buffer.data(), job->w*job->h*4*sizeof(float));
  std::fprintf(stderr, "MC_HOST RenderScheduler PathTraceWork RenderBuffers %u %u\n",
               frame_stream.batches, frame_stream.next);
  return 1;
}
CCL_NAMESPACE_END
