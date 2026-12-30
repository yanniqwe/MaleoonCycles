// SPDX-License-Identifier: GPL-3.0-or-later
#include "device/device.h"
#include "device/queue.h"
#include "mc_job.h"
#include <cstdio>
#include <cstring>

CCL_NAMESPACE_BEGIN

static const char *identifier(DeviceType t)
{
  return t == DEVICE_MALEOON ? "MALEOON" : "VK_LOCAL";
}

void mc_devices(vector<DeviceInfo> &list, uint mask)
{
  for (DeviceType t : {DEVICE_MALEOON, DEVICE_VK_LOCAL}) {
#ifdef MALEOON_ONLY
    if (t != DEVICE_MALEOON) continue;
#endif
    if (!(mask & DEVICE_MASK(t)) || !mc_probe(t == DEVICE_MALEOON)) continue;
    DeviceInfo info;
    info.type = t;
    info.id = identifier(t);
    info.description = t == DEVICE_MALEOON ? "Maleoon Vulkan" : "Desktop Vulkan verification";
    info.has_gpu_queue = true;
    info.has_mnee = false;
    list.push_back(info);
  }
}

// The validated host packet is borrowed until synchronize returns. Only
// this queue can dispatch the monolithic kernel, which owns Vulkan memory.
class MCQueue final : public DeviceQueue {
  enum class State { New, Ready, Pending, Complete };
  State state = State::New;
  MCJob *pending = nullptr;
  bool reject(const char *reason) {
    device->set_error(reason);
    return false;
  }

 public:
  explicit MCQueue(Device *owner) : DeviceQueue(owner) {}
  int num_concurrent_states(size_t) const override { return 2097152; }
  int num_concurrent_busy_states(size_t) const override { return 64; }
  void init_execution() override {
    if (state != State::New || device->have_error()) {
      reject("Invalid queue initialization");
      return;
    }
    debug_init_execution();
    state = State::Ready;
  }

  bool enqueue(DeviceKernel kernel, int size, const DeviceKernelArguments &args) override {
    if (device->have_error() || state != State::Ready || kernel != DEVICE_KERNEL_MC_TRACE ||
        size <= 0 || size > num_concurrent_states(0) || args.count != 1 ||
        args.types[0] != DeviceKernelArguments::POINTER || !args.values[0] ||
        args.sizes[0] != sizeof(device_ptr)) return reject("Unsupported Cycles submission");
    device_ptr address;
    std::memcpy(&address, args.values[0], sizeof(address));
    MCJob *job = reinterpret_cast<MCJob *>(address);
    if (!job || !job->data || !job->rgba || !job->stats || job->bytes < 128 ||
        job->target != uint32_t(device->info.type == DEVICE_MALEOON) ||
        uint64_t(job->w)*job->h != uint32_t(size) || !job->spp || job->spp > 1024)
      return reject("Invalid job or mismatched Cycles device");
    debug_enqueue_begin(kernel, size);
    pending = job;
    state = State::Pending;
    debug_enqueue_end();
    return true;
  }

  bool synchronize() override {
    if (state != State::Pending || !pending || device->have_error())
      return reject("No valid pending kernel");
    if (!mc_submit(pending)) return reject("Vulkan dispatch failed");
    if (pending->stats[0] != uint64_t(pending->w)*pending->h*pending->spp)
      return reject("Vulkan sample count mismatch");
    pending = nullptr;
    state = State::Complete;
    debug_synchronize();
    return true;
  }

  void zero_to_device(device_memory &) override { reject("Unexpected queue zero"); }
  void copy_to_device(device_memory &) override { reject("Unexpected queue upload"); }
  void copy_from_device(device_memory &) override { reject("Unexpected queue readback"); }
};

class MCDevice final : public Device {
  bool loaded = false;
  void unsupported() { set_error("Only an MC scene packet is supported"); }

 public:
  MCDevice(const DeviceInfo &i, Stats &s, Profiler &p) : Device(i, s, p, true) {}
  BVHLayoutMask get_bvh_layout_mask(uint) const override { return BVH_LAYOUT_NONE; }
  bool load_kernels(uint features) override {
    if (features != 0 || have_error()) {
      unsupported();
      return false;
    }
    loaded = true;
    return true;
  }
  unique_ptr<DeviceQueue> gpu_queue_create() override {
    if (!loaded || have_error()) {
      set_error("MC kernel unavailable");
      return nullptr;
    }
    return unique_ptr<DeviceQueue>(new MCQueue(this));
  }
  void const_copy_to(const char *, void *, size_t) override { unsupported(); }
 protected:
  void mem_alloc(device_memory &) override { unsupported(); }
  void mem_copy_to(device_memory &) override { unsupported(); }
  void mem_move_to_host(device_memory &) override { unsupported(); }
  void mem_copy_from(device_memory &, size_t, size_t, size_t, size_t) override { unsupported(); }
  void mem_zero(device_memory &) override { unsupported(); }
  void mem_free(device_memory &) override { unsupported(); }
};

unique_ptr<Device> mc_create(const DeviceInfo &i, Stats &s, Profiler &p, bool headless)
{
#ifdef MALEOON_ONLY
  if (i.type != DEVICE_MALEOON) return nullptr;
#endif
  if (!headless || i.id != identifier(i.type) || !i.has_gpu_queue || !i.multi_devices.empty())
    return nullptr;
  return unique_ptr<Device>(new MCDevice(i, s, p));
}

static int schedule(MCJob *job)
{
  const char *name = job->target ? "MALEOON" : "VK_LOCAL";
  const DeviceType t = Device::type_from_string(name);
  if (t == DEVICE_NONE || Device::string_from_type(t) != name) return 0;
  auto devices = Device::available_devices(DEVICE_MASK(t));
  if (devices.size() != 1 || devices.front().type != t) {
    std::fprintf(stderr, "%s\n", job->target ? "NO_MALEOON" : "NO_HARDWARE_GPU");
    return 0;
  }
  Stats stats;
  Profiler profiler;
  auto device = Device::create(devices.front(), stats, profiler, true);
  if (!device || device->have_error() || !device->load_kernels(0)) return 0;
  auto queue = device->gpu_queue_create();
  if (!queue) return 0;
  queue->init_execution();
  const device_ptr address = reinterpret_cast<device_ptr>(job);
  const DeviceKernelArguments args(&address);
  if (!queue->enqueue(DEVICE_KERNEL_MC_TRACE, job->w*job->h, args) ||
      !queue->synchronize() || device->have_error()) return 0;
  std::fprintf(stderr, "MC_DEVICE %s Device::create DeviceQueue::enqueue mc_trace synchronized\n", name);
  return 1;
}

CCL_NAMESPACE_END

extern "C" int mc_schedule(MCJob *job)
{
  if (!job || job->target > 1) return 0;
  try {
    return ccl::schedule(job);
  } catch (...) {
    std::fprintf(stderr, "Cycles C++ exception\n");
    return 0;
  }
}
