// SPDX-License-Identifier: GPL-3.0-or-later
#include <vulkan/vulkan.h>
#include <mutex>
#include <atomic>
#include <dlfcn.h>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include "device/device.h"
#include "device/queue.h"
#include "util/profiling.h"
#include "util/stats.h"

namespace {
std::atomic<unsigned long long> created{0},submitted{0},completed{0};
using SessionEntry=int (*)(int,const char *,float *,size_t,const void *,size_t);
SessionEntry arm_session()
{
  static void *handle=dlopen("libstandalone51.so",RTLD_LOCAL|RTLD_NOW);
  static auto fn=handle?reinterpret_cast<SessionEntry>(dlsym(handle,"xml_cycles51")):nullptr;
  return fn;
}
bool maleoon_available()
{
  if(!arm_session()) return false;
  VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
  app.pApplicationName="Cycles";
  app.apiVersion=VK_API_VERSION_1_1;
  VkInstanceCreateInfo create{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
  create.pApplicationInfo=&app;
  VkInstance instance=VK_NULL_HANDLE;
  if(vkCreateInstance(&create,nullptr,&instance)!=VK_SUCCESS)return false;
  VkPhysicalDevice physical[16]{};
  uint32_t count=16;
  bool ok=false;
  if(vkEnumeratePhysicalDevices(instance,&count,physical)==VK_SUCCESS){
    for(uint32_t i=0;i<count&&!ok;++i) {
      VkPhysicalDeviceProperties p{};
      vkGetPhysicalDeviceProperties(physical[i],&p);
      if(p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU||p.apiVersion<VK_API_VERSION_1_1||
         !std::strstr(p.deviceName,"Maleoon"))continue;
      VkQueueFamilyProperties q[64]{};
      uint32_t nf=64;
      vkGetPhysicalDeviceQueueFamilyProperties(physical[i],&nf,q);
      for(uint32_t j=0;j<nf;++j)
        if(q[j].queueCount&&(q[j].queueFlags&VK_QUEUE_COMPUTE_BIT))ok=true;
    }
  }
  vkDestroyInstance(instance,nullptr);
  return ok;
}
struct MCJob {
  const char *base;
  float *rgba;
  size_t words;
  const void *data;
  size_t bytes;
  uint32_t w,h,spp;
};
bool mc_submit(MCJob *job)
{
  const auto fn=arm_session();
  if(!fn)return false;
  int status=fn(34,job->base,job->rgba,job->words,job->data,job->bytes);
  const float *a=job->rgba;
  return status==0 && a[0]==51 && a[1]==34 && a[2]==0 && a[3]==2 && a[4]==1 &&
     a[6]==111 && a[7]>0 && a[8]==0 && a[9]==float(((job->w*job->h+575)/576)*576*job->spp)
     && a[12]==job->w && a[13]==job->h && a[14]==job->spp;
}
}
CCL_NAMESPACE_BEGIN
void mc_devices(vector<DeviceInfo> &devices,uint mask) {
  if(!(mask & DEVICE_MASK_MALEOON)||!maleoon_available())return;
  DeviceInfo d;
  d.type=DEVICE_MALEOON;
  d.id="MALEOON";
  d.description="Maleoon GPU (Vulkan)";
  d.has_gpu_queue=true;
  d.has_mnee=false;
  devices.push_back(d);
}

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
    if (!job || !job->base || !job->data || !job->rgba || job->bytes < 256 ||
        job->words!=2080u+4u*job->w*job->h || device->info.type!=DEVICE_MALEOON ||
        uint64_t(job->w)*job->h != uint32_t(size) || !job->spp || job->spp > 256)
      return reject("Invalid job or mismatched Cycles device");
    debug_enqueue_begin(kernel, size);
    pending = job;
    ++submitted;
    state = State::Pending;
    debug_enqueue_end();
    return true;
  }

  bool synchronize() override {
    if (state != State::Pending || !pending || device->have_error())
      return reject("No valid pending kernel");
    if (!mc_submit(pending)) return reject("Vulkan dispatch failed");
    pending = nullptr;
    state = State::Complete;
    ++completed;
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
  if (i.type != DEVICE_MALEOON) return nullptr;
  if (!headless || i.id != "MALEOON" || !i.has_gpu_queue || !i.multi_devices.empty())
    return nullptr;
  auto dev=unique_ptr<Device>(new MCDevice(i, s, p));
  ++created;
  return dev;
}

static int schedule(MCJob *job)
{
  const char *name = "MALEOON";
  const DeviceType t = Device::type_from_string(name);
  if (t == DEVICE_NONE || Device::string_from_type(t) != name) return 0;
  auto devices = Device::available_devices(DEVICE_MASK(t));
  if (devices.size() != 1 || devices.front().type != t) {
    std::fprintf(stderr, "%s\n", "NO_MALEOON");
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


extern "C" void mc_queue_counters(unsigned long long *a)
{
  a[0]=created.load();a[1]=submitted.load();a[2]=completed.load();
}
extern "C" int mc_dispatch(int mode, const char *base,float *out,size_t words,const void *data,size_t bytes)
{
  if(mode!=34||!base||base[0]!='/'||!data||!out||bytes<256||bytes>4194304||std::memcmp(data,"CY51XML1",8))return 1;
  uint32_t h[3];std::memcpy(h,static_cast<const unsigned char*>(data)+8,sizeof(h));
  if(!h[0]||!h[1]||!h[2]||h[0]>1920||h[1]>1080||h[2]>256||words!=2080+4*h[0]*h[1])return 2;
  static std::mutex mutex;
  try {
    std::lock_guard<std::mutex> lock(mutex);
    MCJob job{base,out,words,data,bytes,h[0],h[1],h[2]};
    return ccl::schedule(&job)?0:3;
  }catch(...){return 4;}
}
