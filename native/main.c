// SPDX-License-Identifier: GPL-3.0-or-later
#include <vulkan/vulkan.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "spirv.h"

// The CLI exits on failure. In a shared library all error boundaries are
// inside individual C calls and never unwind across a C++ stack frame.
#ifdef MC_LIBRARY
#include <setjmp.h>
static jmp_buf failure;
#define FAIL() longjmp(failure, 1)
#else
#define FAIL() exit(1)
#endif
#define CHECK(test, why) do { if (!(test)) { fprintf(stderr, "%s\n", why); FAIL(); } } while (0)
#define VK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) { \
    fprintf(stderr, "%s returned %d\n", #call, r_); FAIL(); } } while (0)
typedef struct { VkBuffer buffer; VkDeviceMemory mem; void *ptr; } Storage;
typedef struct { float rgba[4]; uint32_t stats[8]; } Pixel;
static VkPhysicalDevice gpu;
static VkPhysicalDeviceProperties props;
static VkDevice device;
static uint32_t family;
// One active job per worker. mc_cycles_v1 serializes use inside an application.
static struct {
    VkInstance instance;
    VkDescriptorSetLayout sl;
    VkDescriptorPool pool;
    VkPipelineLayout layout;
    VkShaderModule shader;
    VkPipeline pipeline;
    VkCommandPool cp;
    Storage buf[2];
} live;

static void release_gpu(void) {
    if (device) {
        vkDeviceWaitIdle(device);
        vkDestroyCommandPool(device,live.cp,NULL);
        vkDestroyPipeline(device,live.pipeline,NULL);
        vkDestroyShaderModule(device,live.shader,NULL);
        vkDestroyPipelineLayout(device,live.layout,NULL);
        vkDestroyDescriptorPool(device,live.pool,NULL);
        vkDestroyDescriptorSetLayout(device,live.sl,NULL);
        for (int i=0;i<2;i++) {
            Storage b=live.buf[i];
            if (b.ptr) vkUnmapMemory(device,b.mem);
            vkDestroyBuffer(device,b.buffer,NULL);
            vkFreeMemory(device,b.mem,NULL);
        }
        vkDestroyDevice(device,NULL);
    }
    if (live.instance) vkDestroyInstance(live.instance,NULL);
    memset(&live,0,sizeof(live));
    device=VK_NULL_HANDLE;
    gpu=VK_NULL_HANDLE;
}

static double now(void) {
    struct timespec t;
    CHECK(timespec_get(&t, TIME_UTC)==TIME_UTC,"Timer unavailable");
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static VkInstance select_gpu(int maleoon) {
    gpu = VK_NULL_HANDLE;
    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName="Maleoon Cycles", .apiVersion=VK_API_VERSION_1_1};
    VkInstanceCreateInfo ci = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&app};
    VkInstance instance;
    VK(vkCreateInstance(&ci,NULL,&instance));
    live.instance=instance;
    uint32_t count = 32;
    VkPhysicalDevice list[32];
    VK(vkEnumeratePhysicalDevices(instance,&count,list));
    for (uint32_t i=0; i<count; ++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(list[i],&p);
        int discrete = p.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
        if ((!discrete && p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU) ||
            p.apiVersion<VK_API_VERSION_1_1 || (maleoon && !strstr(p.deviceName,"Maleoon"))) continue;
        VkQueueFamilyProperties q[64];
        uint32_t n=64;
        vkGetPhysicalDeviceQueueFamilyProperties(list[i],&n,q);
        for (uint32_t k=0; k<n; ++k) {
            if (!q[k].queueCount || !(q[k].queueFlags & VK_QUEUE_COMPUTE_BIT)) continue;
            if (!gpu || discrete) { gpu=list[i]; props=p; family=k; }
            break;
        }
    }
    if (!gpu) {
        release_gpu();
        return VK_NULL_HANDLE;
    }
    float priority=0.5f;
    VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family,.queueCount=1,.pQueuePriorities=&priority};
    VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1,.pQueueCreateInfos=&qi};
    VkDevice selected;
    VK(vkCreateDevice(gpu,&di,NULL,&selected));
    device=selected;
    fprintf(stderr,"Vulkan GPU: %s (%s)\n",props.deviceName,maleoon?"Maleoon":"local test");
    return instance;
}

static void storage(int slot, size_t n) {
    CHECK(n<=props.limits.maxStorageBufferRange,"Storage limit");
    VkBufferCreateInfo ci={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=n,.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    Storage b;
    VK(vkCreateBuffer(device,&ci,NULL,&b.buffer));
    live.buf[slot].buffer=b.buffer;
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(device,b.buffer,&req);
    VkPhysicalDeviceMemoryProperties mp;
    vkGetPhysicalDeviceMemoryProperties(gpu,&mp);
    VkMemoryPropertyFlags flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    uint32_t i=0;
    for (; i<mp.memoryTypeCount; ++i)
        if ((req.memoryTypeBits & (1u<<i)) && (mp.memoryTypes[i].propertyFlags&flags)==flags) break;
    CHECK(i<mp.memoryTypeCount,"Coherent memory required");
    VkMemoryAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=req.size,.memoryTypeIndex=i};
    VK(vkAllocateMemory(device,&ai,NULL,&b.mem));
    live.buf[slot].mem=b.mem;
    VK(vkBindBufferMemory(device,b.buffer,b.mem,0));
    VK(vkMapMemory(device,b.mem,0,n,0,&b.ptr));
    live.buf[slot].ptr=b.ptr;
}

static void dispatch(Storage *buf, uint32_t w, uint32_t h, uint32_t spp) {
    VkDescriptorSetLayoutBinding bindings[2];
    for (int i=0;i<2;++i) bindings[i]=(VkDescriptorSetLayoutBinding){
        i,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,NULL};
    VkDescriptorSetLayoutCreateInfo si={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=2,.pBindings=bindings};
    VkDescriptorSetLayout sl;
    VK(vkCreateDescriptorSetLayout(device,&si,NULL,&sl));
    live.sl=sl;
    VkDescriptorPoolSize size={VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,2};
    VkDescriptorPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=1,.poolSizeCount=1,.pPoolSizes=&size};
    VkDescriptorPool pool;
    VK(vkCreateDescriptorPool(device,&pi,NULL,&pool));
    live.pool=pool;
    VkDescriptorSetAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=pool,.descriptorSetCount=1,.pSetLayouts=&sl};
    VkDescriptorSet set;
    VK(vkAllocateDescriptorSets(device,&ai,&set));
    for (int i=0;i<2;++i) {
        VkDescriptorBufferInfo bi={buf[i].buffer,0,VK_WHOLE_SIZE};
        VkWriteDescriptorSet write={.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,.dstSet=set,
            .dstBinding=i,.descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,.pBufferInfo=&bi};
        vkUpdateDescriptorSets(device,1,&write,0,NULL);
    }
    VkPushConstantRange pc={VK_SHADER_STAGE_COMPUTE_BIT,0,8};
    VkPipelineLayoutCreateInfo li={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1,.pSetLayouts=&sl,.pushConstantRangeCount=1,.pPushConstantRanges=&pc};
    VkPipelineLayout layout;
    VK(vkCreatePipelineLayout(device,&li,NULL,&layout));
    live.layout=layout;
    VkShaderModuleCreateInfo mi={.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize=sizeof(spirv),.pCode=spirv};
    VkShaderModule shader;
    VK(vkCreateShaderModule(device,&mi,NULL,&shader));
    live.shader=shader;
    VkComputePipelineCreateInfo ci={.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,.layout=layout,
        .stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
            .stage=VK_SHADER_STAGE_COMPUTE_BIT,.module=shader,.pName="main"}};
    VkPipeline pipeline;
    VK(vkCreateComputePipelines(device,VK_NULL_HANDLE,1,&ci,NULL,&pipeline));
    live.pipeline=pipeline;
    VkCommandPoolCreateInfo cpi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex=family,.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VkCommandPool cp;
    VK(vkCreateCommandPool(device,&cpi,NULL,&cp));
    live.cp=cp;
    VkCommandBufferAllocateInfo cai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=cp,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
    VkCommandBuffer cmd;
    VK(vkAllocateCommandBuffers(device,&cai,&cmd));
    VkQueue queue;
    vkGetDeviceQueue(device,family,0,&queue);
    VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cmd};
    for (uint32_t first=0;first<spp;first+=8) {
        uint32_t batch[2]={first,spp-first<8?spp-first:8};
        VK(vkBeginCommandBuffer(cmd,&begin));
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
        vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,layout,0,1,&set,0,NULL);
        vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(batch),batch);
        vkCmdDispatch(cmd,(w+7)/8,(h+7)/8,1);
        VkMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
            .dstAccessMask=VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT|VK_ACCESS_HOST_READ_BIT};
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
            VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT|VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,NULL,0,NULL);
        VK(vkEndCommandBuffer(cmd));
        VK(vkQueueSubmit(queue,1,&submit,VK_NULL_HANDLE));
        VK(vkQueueWaitIdle(queue));
    }

}

#ifndef MC_LIBRARY
static uint32_t integer(float f, uint32_t lo, uint32_t hi) {
    CHECK(f>=lo && f<=hi && (uint32_t)f==f,"Bad packet integer");
    return (uint32_t)f;
}

#endif

#ifdef MC_CYCLES
#include "mc_job.h"

int mc_probe(int target) {
#ifdef MC_LIBRARY
    if (setjmp(failure)) { release_gpu(); return 0; }
#endif
    if (!select_gpu(target)) return 0;
    release_gpu();
    return 1;
}
#endif

static void render_gpu(uint32_t target, float *data, size_t bytes, uint32_t w, uint32_t h,
                       uint32_t spp, float *rgba, uint64_t *stats, double *seconds);

#ifdef MC_CYCLES
int mc_submit(MCJob *j) {
#ifdef MC_LIBRARY
    if (setjmp(failure)) { release_gpu(); return 0; }
#endif
    render_gpu(j->target,j->data,j->bytes,j->w,j->h,j->spp,j->rgba,j->stats,&j->seconds);
    return 1;
}
#endif

#ifndef MC_LIBRARY
#ifdef _WIN32
#include <wchar.h>
#define ARG_EQ(arg, text) (wcscmp(arg, L##text) == 0)
#define OPEN_FILE(path, mode) _wfopen(path, L##mode)
int wmain(int argc, wchar_t **argv) {
#else
#define ARG_EQ(arg, text) (strcmp(arg, text) == 0)
#define OPEN_FILE(path, mode) fopen(path, mode)
int main(int argc, char **argv) {
#endif
    CHECK(argc==4,"usage: worker maleoon|local SCENE FILM");
    uint32_t target=ARG_EQ(argv[1],"maleoon");
#ifdef MALEOON_ONLY
    CHECK(target,"Only Maleoon is enabled");
#else
    CHECK(target || ARG_EQ(argv[1],"local"),"Unknown target");
#endif
    FILE *in=OPEN_FILE(argv[2],"rb");
    CHECK(in,"Cannot open input packet");
    unsigned char id[24];
    float head[32];
    CHECK(fread(id,1,24,in)==24 && !memcmp(id,"MCINPUT1",8) &&
          fread(head,1,sizeof(head),in)==sizeof(head),"Bad packet header");
    uint32_t w=integer(head[0],1,2048), h=integer(head[1],1,2048);
    uint32_t spp=integer(head[2],1,1024), tris=integer(head[15],1,100000);
    integer(head[3],0,6);
    integer(head[19],0,16777215);
    CHECK(w*h<=2097152,"Film too large");
    size_t bytes=sizeof(head)+(2*(2*tris-1)+4*tris)*16;
    float *data=malloc(bytes);
    CHECK(data,"Allocation failed");
    memcpy(data,head,sizeof(head));
    CHECK(fread(data+32,1,bytes-sizeof(head),in)==bytes-sizeof(head) &&
          fgetc(in)==EOF && !ferror(in),"Bad payload length");
    fclose(in);
    for (size_t i=0;i<bytes/4;i++) CHECK(isfinite(data[i]),"Nonfinite input");
    for (uint32_t i=0;i<2*tris-1;i++) {
        const float *node=data+32+i*8;
        integer(node[3],i+1,2*tris-1);
        if (node[7]!=-1) integer(node[7],0,tris-1);
    }
    double elapsed=0;
    uint64_t stats[8]={0};
    float *rgba=malloc(w*h*16);
    CHECK(rgba,"Film allocation failed");
#ifdef MC_CYCLES
    MCJob job={target,w,h,spp,data,bytes,rgba,stats,0};
    CHECK(mc_schedule(&job),"Cycles device submission failed");
    elapsed=job.seconds;
#else
    render_gpu(target,data,bytes,w,h,spp,rgba,stats,&elapsed);
#endif
    free(data);
    memcpy(id,"MCFILM01",8);
    FILE *out=OPEN_FILE(argv[3],"wbx");
    CHECK(out && fwrite(id,1,24,out)==24 && fwrite(&target,4,1,out)==1 &&
          fwrite(&elapsed,8,1,out)==1 && fwrite(stats,8,8,out)==8 &&
          fwrite(rgba,16,w*h,out)==w*h && !fclose(out),"Film write failed");
    free(rgba);
    return 0;
}
#endif

static void render_gpu(uint32_t target, float *data, size_t bytes, uint32_t w, uint32_t h,
                       uint32_t spp, float *rgba, uint64_t *stats, double *seconds) {
    VkInstance instance=select_gpu(target);
    CHECK(instance, target ? "NO_MALEOON: Vulkan 1.1 compute required" : "NO_HARDWARE_GPU");
    storage(0,bytes);
    storage(1,w*h*sizeof(Pixel));
    Storage *buf=live.buf;
    memcpy(buf[0].ptr,data,bytes);
    memset(buf[1].ptr,0,w*h*sizeof(Pixel));
    double start=now();
    dispatch(buf,w,h,spp);
    *seconds=now()-start;
    Pixel *film=buf[1].ptr;
    for (uint32_t i=0;i<w*h;++i) {
        CHECK(film[i].stats[0]==spp && film[i].stats[1]>=spp && film[i].rgba[3]==1,"Incomplete dispatch");
        for (int j=0;j<8;++j) stats[j]+=film[i].stats[j];
        for (int j=0;j<4;++j) {
            CHECK(isfinite(film[i].rgba[j]),"Nonfinite GPU result");
            rgba[4*i+j]=film[i].rgba[j];
        }
    }
    release_gpu();
}
