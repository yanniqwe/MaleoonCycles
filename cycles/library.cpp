// SPDX-License-Identifier: GPL-3.0-or-later
#include "mc_job.h"
#include <atomic>
#include <cmath>
#include <cstring>
#include <vector>

#ifdef _WIN32
#  define MC_EXPORT __declspec(dllexport)
#else
#  define MC_EXPORT __attribute__((visibility("default")))
#endif

namespace {
std::atomic_flag active = ATOMIC_FLAG_INIT;
struct Reset {
  ~Reset() { active.clear(std::memory_order_release); }
};
bool integer(float f, int lo, int hi) {
  return f >= lo && f <= hi && float(int(f)) == f;
}
}  // namespace

// Size arguments count float32 words. On failure the caller must discard the output.
// The raw input includes a byte magic and 16 opaque bytes before the scene header.
extern "C" MC_EXPORT int mc_cycles_v1(const void *input, size_t words, float *out, size_t capacity)
{
  if (active.test_and_set(std::memory_order_acquire)) return 1;
  Reset reset;
  try {
    if (!input || !out || words < 62 || words > 131102 || std::memcmp(input, "MCINPUT1", 8))
      return 2;
    auto raw = static_cast<const unsigned char *>(input);
    std::vector<float> data(words-6);
    std::memcpy(data.data(), raw+24, data.size()*4);
    for (float value : data)
      if (!std::isfinite(value) || std::fabs(value) > 16777216.f) return 3;
    if (!integer(data[0],1,256) || !integer(data[1],1,144) || !integer(data[2],1,16) ||
        !integer(data[3],0,6) || !integer(data[15],1,4096) || !integer(data[19],0,16777215) ||
        !(data[7] > 0 && data[11] > data[7])) return 4;
    const uint32_t w=data[0], h=data[1], spp=data[2], triangles=data[15];
    if (capacity != 32+4*w*h || words != 30+32*triangles) return 5;
    const uint32_t nodes=2*triangles-1;
    for (uint32_t i=0; i<nodes; ++i) {
      const float *n=data.data()+32+8*i;
      if (!integer(n[3],i+1,nodes) || !integer(n[7],-1,triangles-1) ||
          (n[7] == -1 ? n[3] < i+3 : n[3] != i+1) ||
          n[0]>n[4] || n[1]>n[5] || n[2]>n[6]) return 6;
    }
    for (uint32_t i=0; i<triangles; ++i) {
      const float *rgb=data.data()+32+8*nodes+16*i+12;
      for (int c=0;c<3;c++) if (rgb[c]<0 || rgb[c]>1) return 7;
    }
#ifdef MALEOON_ONLY
    constexpr uint32_t target=1;
#else
    constexpr uint32_t target=0;
#endif
    std::vector<float> pixels(4*w*h);
    uint64_t stats[8]={};
    MCJob job={target,w,h,spp,data.data(),data.size()*4,pixels.data(),stats,0};
    if (!mc_schedule(&job)) return 8;
    if (!std::isfinite(job.seconds) || job.seconds < 0 || stats[0] != uint64_t(w)*h*spp ||
        stats[1] < stats[0]) return 9;
    float header[32]={5101.f,float(target),float(w),float(h),float(spp),data[3],
                      float(triangles),float(job.seconds)};
    for (int i=0; i<8; ++i) {
      if (stats[i] >> 40) return 10;
      header[8+i]=raw[8+2*i]+256*raw[9+2*i];
      header[16+2*i]=float(stats[i] & 65535);
      header[17+2*i]=float(stats[i] >> 16);
    }
    std::memcpy(out,header,sizeof(header));
    std::memcpy(out+32,pixels.data(),pixels.size()*4);
    return 0;
  } catch (...) {
    return 11;
  }
}
