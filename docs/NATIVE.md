# Native Cycles Device · 原生设备开发记录

For the newer source-integrated renderer, use the [built-in device guide](BUILTIN.md). The worker and host builds described below have separate registries.

## What is native

The worker compiles the Blender 5.1.2 Cycles device factory, DeviceQueue, kernel registry, memory and utility sources. The build generates an overlay outside the upstream tree. The ARM64 build registers MALEOON as its sole available type. The Windows build also exposes VK_LOCAL to exercise the same scheduler with a different Vulkan driver.

The worker calls Device::type_from_string, Device::available_devices with one mask, Device::create, load_kernels and gpu_queue_create. MCQueue takes a typed pointer to one validated packet. The dedicated DEVICE_KERNEL_MC_TRACE operation runs when the queue synchronizes. It emits a receipt only after submission, vkQueueWaitIdle, readback and a full sample-count check. One queue serves one frame. Vulkan initialization runs once for discovery and again for rendering. These are two device opens, one queue submission at the Cycles layer and one or more Vulkan batches.

This overlay intentionally removes the CPU, dummy and multi-device factories, unused CPU helpers and generic texture allocation from this worker build. Standard Cycles scene allocations are rejected. The host builds its own BVH. Kernel execution uses the project shader, not the upstream SVM or wavefront kernels. No Blender executable was relinked. The patched Python final-frame entry still exports the evaluated scene. The optional host build below adds preferences, PathTraceWork and the sample scheduler. A full Cycles Session and DeviceScene integration remain open.

原生部分位于独立执行程序和应用内库。注册、工厂创建、队列提交、同步和错误处理使用上游 Cycles 的 C++ 接口。主机仍负责场景求值和 BVH 构建。没有把原版 Blender 的 Session 或完整设备数组接到这条路上。旧应用的外部 XML 对照与此库必须分开验收。

## Build and test

Use a matching unpacked Blender 5.1.2 source archive. The source root must include intern/cycles, atomic and guardedalloc under intern, and the corresponding Blender and external headers. Unpack three upstream releases into sibling folders. Use OpenImageIO 3.1.7 (tweak 0) in ../oiio, oneTBB 2022.3.0 in ../oneTBB and fmt 12.1.0 in ../fmt. The helper reads the OpenImageIO version template and stages headers for this isolated C++ subset only. It does not download files or link those libraries. Do not use this include directory as a general OpenImageIO installation.

准备 Blender 5.1.2 的源码和便携版，再解压上面三个指定版本的源码包。下列脚本生成独立头文件目录，不依赖本机其他工程的构建结果。所有输出目录都必须是新目录。

Use the PowerShell variables from the main README and choose unused output directories. Supply the source root for both --blender and --headers when using a full upstream archive. The latter can point to a separate matching header extraction. This example runs only on the development PC.

```powershell
$src = (Resolve-Path ../blender-5.1.2).Path
python tools/headers.py --oiio ../oiio --tbb ../oneTBB --fmt ../fmt --out ../deps/include
$deps = (Resolve-Path ../deps/include).Path
python tools/build.py --out ../shader --ohos "$ndk" --zig "$zig"
$common = @('cycles/build_device.py','--blender',$src,'--headers',$src,'--deps',$deps,'--shader','../shader')
python @common --out ../desktop --zig "$zig"
python @common --out ../desktop-lib --zig "$zig" --library
python @common --out ../arm-lib --ohos "$ndk" --library
python tools/install.py --blender "$stock" --build ../desktop --dest ../native-blender
python tests/protocol.py ../desktop/worker.exe
python tests/check.py --stock "$stock/blender.exe" --installed ../native-blender/blender.exe --out ../native-test --native
& "$stock/blender.exe" -b --factory-startup --disable-autoexec ../native-test/stage.blend --python-exit-code 9 -P tests/packet.py -- ../stage.mc
python tests/library.py ../desktop-lib/mc_cycles.dll ../desktop/worker.exe ../stage.mc
```

Repeated local builds using separately staged headers produced identical ARM64 libraries within each build mode. Both Windows library builds zero the timestamp of the new, unsigned DLL to avoid a time-dependent digest. Two builds with separate output and header paths matched. This does not establish cross-toolchain reproducibility.

The desktop check requires exactly one native queue receipt per positive case. The library test calls the DLL twice, checks invalid requests leave the destination unchanged, and compares every RGBA bit and all counters with the C++ CLI. Compiler warnings on the Windows test toolchain concern a macro redefinition and a dllimport attribute in dependency headers. The same tests must be repeated on the target before claiming hardware support.

## Blender 5.1.2 host build

Use the same source, dependencies and shader variables as above. The library comparison needs the desktop worker and stage.mc from the preceding steps. Use fresh output directories.

```powershell
python @common --out ../host --zig "$zig" --host
python tools/install.py --host --blender "$stock" --build ../host --dest ../blender-host
python tests/check.py --host --stock "$stock/blender.exe" --installed ../blender-host/blender.exe --out ../host-results
python tests/library.py --host ../host/mc_host.dll ../desktop/worker.exe ../stage.mc
python @common --out ../arm-host --ohos "$ndk" --host
```

Open the new portable copy. Choose Vulkan in Preferences → System → Cycles Render Devices and enable the single local GPU. Set Cycles → Device to GPU Compute, open a supported scene, check the selection again and render a final frame. CPU remains available through the stock engine. Preferences are local to this copy. A scene saved with GPU Compute cannot convey those preferences to another installation.

For this option the installer places a DLL and Python adapter beside the Cycles scripts. The adapter reads the real preferences and queries the C++ device registry. Only integrated or discrete Vulkan compute GPUs qualify. This desktop test chooses a discrete GPU when present and offers no physical adapter picker. Disabling the entry or losing the device fails the render. Selecting Maleoon uses the explicit application transport below. This installation has no command-line worker.

The DLL compiles a single-tile subset of Cycles. The generated overlay omits node serialization, tile files and display paths. A custom PathTraceWork receives one complete frame from the packet adapter. RenderBuffers allocates a four-channel Combined pass. During DeviceQueue synchronization, RenderScheduler produces contiguous sample ranges of at most eight samples, using measured batch times. GPU memory retains the partial sums and counters. Blender receives progress and can cancel between batches. The DLL returns a normalized film through its private C interface. No C++ objects cross DLL boundaries.

This still bypasses the stock Session. The DLL has its own registry and uses SessionParams, with no stock Film or DeviceScene attached. It does not register a device in the prebuilt _cycles binary. The Windows and ARM builds have separate entry points. The ARM host variant retains the restricted mc_cycles_v1 ABI. Do not infer device results for one library from a different build.

在独立便携版中选择「偏好设置 → 系统 → Cycles 渲染设备 → Vulkan」，勾选本机 GPU，再在渲染属性中选「GPU 计算」。桌面版由 Blender 进程直接加载 DLL。C++ 侧使用上游采样调度器、路径工作对象和四通道缓冲，分批执行自建着色器。仍由 Python 导出场景、构建 BVH 和写回结果。原版程序内部的 Session、场景同步及完整内核尚未接通。使用原版或其他副本打开工程时应重新检查偏好设置。

## Reproduce the small mobile inputs

The command below uses the stock CPU and the installed desktop Vulkan host. It only prepares fresh jobs and references. It neither sends a job nor applies the high-sample image thresholds to these low-sample runs.

```powershell
python tests/check.py --prepare-mobile --stock "$stock/blender.exe" --installed ../blender-host/blender.exe --out ../mobile
```

The output contains stage.mc (128 × 72, 4 samples, seed 0, 60 triangles) and shift.mc (127 × 89, 16 samples, 72 triangles), corresponding blend files and independent references. The two requests have distinct fresh tokens. Pass only the requested .mc file to the authorized host. Keep references on the development machine. Once the matching raw response is available, verify it against both controls. The following example expects the response for that exact stage.mc.

```powershell
python tests/readback.py ../mobile/stage.mc ../mobile/stage.f32 ../mobile/stage-full-CPU.npy --local-reference ../mobile/stage-full-GPU.npy
```

The local_ fields describe differences from desktop Vulkan. This command validates coverage and reports errors. It does not certify device identity or decide image quality. Regenerating a packet invalidates earlier responses.

使用 `--prepare-mobile` 可在本机生成两组小场景、全新的应用输入包、原版 CPU 和桌面 GPU 对照图。工具不会派单。应用回传后须使用同一次生成的输入包核验，重新生成的令牌与旧图不匹配。低采样输出只用于检查路径和误差。

## Application handoff for restricted devices

For automatic transfer follow [paired rendering](DIRECT.md). This section describes the manual alternative. Keep the two configurations separate.

自动传输请按[平板直连](DIRECT.md)操作。下文是手动交换方案，两种配置分开使用。

The repository includes source for an independent tablet app. The Windows build uses DevEco Studio's bundled Node, JBR, Hvigor 6.26.22 and SDK 26.0.1. Supply the Studio installation root as $studio. Run after the ARM host build above. Use a private local NTFS directory outside the checkout.

独立平板应用使用系统文件选择器和异步原生接口。先按上文构建 ARM 调度库。将 $studio 指向本机 DevEco Studio 安装根目录。以下命令在仓库外生成无签名 HAP 和本机私有交换目录。不要把测试数据放进公开仓库。

```powershell
# For non-ASCII output paths see the separate --project option in DIRECT.md.
python tools/harmony.py --studio "$studio" --lib ../arm-host/libmc_cycles.so --out ../app
$env:MC_APP_LIBRARY_SHA256 = (Get-FileHash ../arm-host/libmc_cycles.so -Algorithm SHA256).Hash.ToLowerInvariant()
$env:MC_APP_DIR = (New-Item -ItemType Directory ../jobs).FullName
$env:MC_APP_TIMEOUT = '900'
```

The build prints the unsigned HAP path. It checks both native libraries against the inputs and verifies the app identity and the single requested Internet permission. Device signing and installation require a separate authorized test slot. This independent app has its own bundle name. Do not replace a running installation. The app starts a listener only for an explicitly enabled pairing session. Hardware verification is pending.

The host build offers two explicit ways to select the tablet. For the preferences path choose **Preferences → System → Cycles Render Devices → Maleoon**, enable the single file endpoint and set **Cycles → Device → GPU Compute**. This path rejects an unconfigured or disabled endpoint. The checkbox signals configuration only. The direct scene option below selects the transfer independently. Start with fresh portable preferences. The file endpoint uses preference value 9 and desktop Vulkan uses 10.

在进程内版中也可以在「偏好设置 → 系统 → Cycles 渲染设备」选择 Maleoon，勾选唯一的文件传输项，再在场景里选择「GPU 计算」。未配置或未勾选会报错。此项仅表明已配置传输，不保证平板在线。请用全新的便携版偏好设置。下方直接在场景选择 Maleoon 的入口独立于该勾选项。

1. Start the installed portable Blender from the configured environment. Open a supported scene such as ../mobile/stage.blend, choose **Cycles → Device → Maleoon GPU (HarmonyOS)** and press F12. Keep the settings within 256 × 144, 16 samples, six continuations and 4096 triangles. A fresh random token names each job directory under MC_APP_DIR. The timeout defaults to 120 seconds and accepts 1–3600.
2. Transfer only the new request.mc from that directory through a trusted file channel. In the authorized application choose the request, render once and save the resulting .mcf file. Copy it to a separate private staging directory on the PC. Leave the Blender job directory untouched.
3. In a shell with the same environment run the following command on the completed file. The example assumes the file was renamed to result.mcf. The helper matches the actual request digest, validates the response and publishes it by atomic hard link. It also relays explicit driver errors without pixels. Invalid or duplicate files fail. Blender independently checks the result before updating Combined. Cancelling Blender stops local waiting only. Remove private files after testing.

```powershell
python tools/receive.py ../incoming/result.mcf
```

平板需由获授权的测试人员在独立时段签装。不要覆盖现有应用。脚本不会联网、连接设备或派单。在上面的环境中启动便携版 Blender，打开受支持的场景，选「Cycles → 设备 → Maleoon GPU (HarmonyOS)」，按 F12。把本次新目录中的 request.mc 通过可信通道送到平板，用应用选择文件并渲染，保存 .mcf 后完整传回电脑单独的暂存目录。使用上面的接收工具按请求摘要匹配任务，并在同一 NTFS 卷内原子写入回执。驱动错误会原样报告。等待超时、取消、摘要不匹配或收到桌面图像都不能生成成功结果。取消仅停止电脑端等待。测试结束后自行清理私有输入和结果。此流程尚未实机联调。

### Response format and tests

MCAPP001 uses a 128-byte little-endian header. The eight magic bytes precede four uint32 values (raw library status, payload length in float32 words, call count 1, reserved zero), three 32-byte SHA-256 digests (build-time library pin, exact unpadded request, entire returned film) and one uint64 library duration in microseconds. A nonzero status requires zero payload length and an all-zero film digest. A successful payload uses the ABI below. These checks detect mismatches and stale data. They do not authenticate a sender or attest hardware. Verify the signed package independently.

For a separate offline comparison, select the exact ../mobile/stage.mc in the app and save its response as ../incoming/stage.mcf. Never reuse this result for a live render. The first command checks a device result and fails if any RGB difference from the stock CPU exceeds 0.00001. The second command needs only desktop hardware and tests rejection of malformed data and wrong routes.

```powershell
python tests/readback.py ../mobile/stage.mc ../incoming/stage.mcf ../mobile/stage-full-CPU.npy --local-reference ../mobile/stage-full-GPU.npy --library-sha256 $env:MC_APP_LIBRARY_SHA256 --strict
python tests/exchange.py --blender ../blender-host/blender.exe --scene ../mobile/stage.blend --desktop ../desktop-lib/mc_cycles.dll --arm ../arm-host/libmc_cycles.so
```

旧版回执缺失的状态码不能推断为成功。新版保留实际返回码、调用次数、库和输入输出摘要及调用耗时。摘要只能核对一致性。离线比对须使用原请求和对应回执，不能把旧图作为 F12 的回传。第一条命令严格比对原版 CPU，第二条只在电脑上测试拒绝错误结果。

A trusted external adapter may still use the separate two-file format. Write raw film.f32 under the token directory and publish receipt.json atomically last with status 0, route "maleoon", npu_calls 0 and lowercase hexadecimal library_sha256, input_sha256 and output_sha256. Do not supply both formats for one request.

An external integration that measures only an authenticated terminal result may opt into MC_APP_RECEIPT=terminal. Its adapter must validate the original success message, package, job, device-only route and payload independently. It records terminal as "OK", gpu_only as true, fallback as false and both unmeasured fields status and npu_calls as null, with the same route and hashes. This option requires a trusted external application and does not apply to paired TLS.

## In-process ABI

Only the exported C function below is needed by an authorized host. No installation, signing, target discovery or deployment is performed by the build.

```c
int mc_cycles_v1(const void *packet, size_t input_words, float *out, size_t output_words);
```

Input is MCINPUT1 as in [the wire format](VALIDATION.md). Sizes count 32-bit words. For T triangles pass exactly 30 + 32T input words. If transport requires alignment, strip transport padding first. Width is at most 256, height 144, samples 16, diffuse depth 6, triangles 4096. A host must provide a trusted buffer and serialize calls. The function refuses concurrent use. It takes no path or command. Never substitute the desktop build on a device.

Output is 32 + 4 × width × height float32 words, valid only on status zero. Indices 0–7 contain 5101, hardware route (1 Maleoon, 0 desktop), width, height, samples, depth, triangle count and worker seconds. Indices 8–15 echo the job token as eight numeric little-endian uint16 values. Indices 16–31 hold the eight counters in wire order, each as low + 65536 × high. The remaining floats are bottom-up RGBA. Use `python tests/readback.py input.mc film.f32 reference.npy` for the Maleoon route. It checks the token, route, coverage and linear error. Independently verify the application's signed build, embedded library and transfer hashes.

Return codes cover busy (1), envelope (2), nonfinite or out-of-range input (3), dimensions or settings (4), lengths (5), BVH (6), albedo (7), scheduling or Vulkan failure (8), timing or sample count (9), counter range (10) and C++ exception (11). Normal Vulkan errors return through C-local error boundaries, without unwinding across Cycles frames. GPU hangs, device loss and host process isolation still need device tests.

鸿蒙侧须在已授权的签名应用中按上述接口加载。输入长度按 32 位字计算，线路附加的对齐填充须先剥离。输出只在返回 0 时有效，必须复核目标、令牌、完整样本数、输出摘要及对照图。现有命令行路径在目标设备被拒绝，不尝试绕过系统执行限制。
