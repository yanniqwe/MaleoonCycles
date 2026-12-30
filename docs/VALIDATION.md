# Validation · 验证记录

## Scope

The tests build one shader from source. Two original scenes are generated in stock Blender, saved with CPU selected and reopened by separate processes. The test selects the custom Cycles device through RNA before rendering. Neither the stock EXR nor a precomputed ray list is an input to the worker. The signed application runs below are reported separately. Historic fixed-layout experiments are excluded.

电脑测试重新生成场景，分别启动原版和专用 Blender 进程。GPU 不读取 CPU 参考图。下方分开记录首次应用测试与两次 Blender 实机往返。

## Windows x64 · Blender 5.1.2 · Vulkan discrete laptop GPU

One clean export, four Blender CPU threads, desktop RTX 5080 Laptop GPU. Times are single observations in seconds, with no speedup claim. CPU and GPU columns time the render operator including writing a 32-bit EXR, excluding Blender startup and file loading. The worker interval includes pipeline creation, submissions, waits and pipeline teardown. It excludes process startup, device discovery, initial buffer allocation, final readback checks and transfer. It is a host interval, not a GPU timestamp.

| Scene | Pixels | SPP | Continuations | CPU s | GPU s | Worker s | MAE | Max | Pixels > 0.1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stage | 160 × 96 | 128 | 3 | 0.377 | 0.526 | 0.055 | 0.005523 | 0.073327 | 0 |
| Shift | 127 × 89 | 65 | 2 | 0.121 | 0.416 | 0.009 | 0.004107 | 0.143929 | 1 |
| Stage direct | 160 × 96 | 128 | 0 | 0.357 | 0.572 | 0.060 | 0.001239 | 0.077993 | 0 |

Stage has 60 triangles. Shift moves the camera framing, changes a block and the lamp, and adds a sixth mesh for 72 triangles. Its odd dimensions and sample count exercise partial work groups and a one-sample tail. Stage direct disables continuation but keeps a visibility ray for the constant sky at the final diffuse vertex.

MAE is mean absolute difference over all scene-linear RGB components, without clipping or masking. Max is the largest component error. The last column counts pixels with any component error above 0.1. Independent sampling, floating-point edge decisions and a different integrator preclude bitwise CPU equivalence. These are regression thresholds chosen for these scenes after development, not general accuracy bounds. Require MAE below 0.012 for full renders and 0.004 for direct, max below 0.25, finite opaque output and valid stage counts. Compare on the same machine before drawing performance conclusions.

原版 CPU 与桌面 Vulkan 计时均包括写 EXR，不含启动 Blender 和加载工程。Worker 包括创建管线、提交、等待和销毁管线。误差按未裁剪的线性 RGB 统计。Shift 有一个像素的至少一个分量误差超过 0.1。两个采样器不同，未达到逐位一致。小图端到端耗时也未显示稳定加速。

## Blender 5.1.2 in-process build

A clean source export with the host option used the desktop GPU above. All three linear RGB arrays matched the corresponding native Device worker byte for byte. The desktop device was selected through the Cycles preferences list and GPU Compute. Each frame produced one queue receipt and a checked batch count.

| Scene | Vulkan batches | CPU s | GPU s | Dispatch interval s | MAE | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stage | 17 | 0.476 | 0.333 | 0.028 | 0.005523 | 0.073327 |
| Shift | 9 | 0.213 | 0.333 | 0.011 | 0.004107 | 0.143929 |
| Stage direct | 17 | 0.365 | 0.306 | 0.026 | 0.001239 | 0.077993 |

A separate process rendered a scene, moved a mesh, rendered the change, restored the mesh, switched to stock CPU, then back to Vulkan. The final GPU film matched the first. The host suite adds disabled GPU, missing Vulkan driver and application timeout to the six rejection cases. The DLL test cancels after the first sample, checks the untouched output, repeats the job twice and rejects stale or misrouted readback. Timings are single measurements. Batch counts can change with measured device time.

进程内路线在电脑上通过三组图像对照、同进程物体移动与设备切换、九项失败测试及批间取消测试。主场景从未反馈耗时的每采样一次提交降至 17 批。实测仅覆盖本机驱动。鸿蒙侧普通库和带调度器的库是两个不同构建，需分别验收。

### Low sample counts

For a separate desktop check set Stage to 128 × 72, seed 0, minimum light bounces 3, Tabulated Sobol for the CPU, and three diffuse continuations. Render each sample count independently on each device. Both run in Blender 5.1.2. The GPU uses its own random sequence.

| Samples per pixel | Linear RGB MAE | Max | Pixels > 0.1 |
| ---: | ---: | ---: | ---: |
| 4 | 0.033024 | 0.524965 | 1255 |
| 16 | 0.016170 | 0.194372 | 62 |
| 64 | 0.007767 | 0.103996 | 1 |
| 256 | 0.003724 | 0.064823 | 0 |

A four-sample run can check delivery and coverage. It fails the higher-sample image thresholds. Compare the same kernel on the desktop as well as the stock CPU. Do not infer production quality from successful dispatch.

### Orbit · larger procedural scene

The optional Orbit test builds four rings with two material slots each, three faceted spheres and a plinth, floor and wall. Its 2,936 triangles yield an unpadded 375,928-byte packet. At 240 × 136, 16 samples and three diffuse continuations the Windows host processed 522,240 primary paths, 212,176,073 box tests and 4,311,119 triangle tests. One run took 0.127 s on the stock CPU and 0.490 s on the desktop Vulkan route including EXR output. Worker time was 0.020 s. Linear RGB MAE was 0.004318, maximum 0.349334 and 67 pixels exceeded 0.1. The peak fails the higher-sample ceiling. A second source generation reproduced the scene payload apart from its token and both reference arrays exactly. This is a desktop-only comparison.

Orbit 使用四个双色圆环、三个平面着色的球体和底座、地面、背景墙。原始场景包 375,928 字节，2,936 个三角形。低采样下峰值误差超过高采样标准。这项检查不会向平板发送数据。

### Shadow edges and light controls

A black world with an opaque box enclosing the only point source should have no radiance. The earlier shader missed some shared edges. With 157 × 93 pixels and 16 samples it left two lit pixels in the first case (peak 0.0110724), thirteen across nineteen enclosures. The default shader now rechecks rejected shadow candidates with a ray-aligned projection and signed edge products. This keeps a pair of edge tests from losing a blocker to independent rounding. It does not guarantee robustness for all scene scales or primary rays.

Both stock CPU and the updated Windows host produced exactly zero RGB across the nineteen closed shells. Six more frames exercised an open light, doubled energy, direct-only light, two pure color materials and a return to the initial state. The light response doubled within tolerance, red and blue changed channels, and the restored image matched the initial image. Open light RGB MAE was 0.0126805 against CPU. Direct-only MAE was 0.00067665. All 25 GPU frames used the native queue. Reproduce with the [lighting controls](DIRECT.md#verification--复验).

关闭环境光，用不透明盒子将唯一的点光源完全封住。旧着色器的阴影射线在三角形接缝处可能同时错过两个面，第一组有 2 个像素漏光，19 组共 13 个。默认着色器会在沿射线方向投影的平面上复查漏判的阴影候选。修复后原版 CPU 和 Windows Vulkan 的 19 组封闭光源全部为零。另 6 组验证加倍光强、关闭反弹、红蓝材质和还原画面。此修复尚未在平板验证。

To reproduce the older device measurements only, add **--reference-shadows** to the shader build in a separate directory and pass that directory as --shader to the ARM64 **--library** build. This restores the earlier shader, including the known edge issue. The reference SPIR-V and the unscheduled ARM library reproduced the test package bytes. Do not use this option for normal builds or pair the wrong library.

若需核对下方旧版实机记录，在新的输出目录运行着色器构建时加入 **--reference-shadows**，将该目录作为 --shader 参数编译 ARM64 的 **--library** 版本。此选项保留旧版接缝问题，仅供复核。当前默认版本与实机旧版本必须分开统计。

## MatePad Edge · HarmonyOS · initial application run

One signed test application loaded the ARM64 `--library` build and called mc_cycles_v1 on a Stage packet. It used the 128 × 72, four-sample setup described above. The packet contained scene geometry, camera, light, material and BVH data. A new source export reproduced the scene payload apart from its random token. Independent builds reproduced the packaged library and its embedded SPIR-V. That signed test harness and its transfer tools are external to this repository.

| Check | Observed |
| --- | --- |
| Primary samples / box tests / triangle tests | 36,864 / 7,795,040 / 313,451 |
| Diffuse evaluations / shadow queries / blocked | 63,199 / 62,012 / 7,500 |
| Continuations / secondary hits | 58,284 / 28,129 |
| Desktop Vulkan RGB MAE / peak | 0.0000000271 / 0.00000170 |
| Stock Cycles CPU RGB MAE / peak | 0.033024 / 0.524965 |
| CPU comparison RMSE / pixels above 0.00001 | 0.050676 / 8,738 of 9,216 |
| Desktop Vulkan comparison pixels above 0.00001 | 0 of 9,216 |
| CPU comparison pixels above 0.1 | 1,255 of 9,216 |
| Dispatch interval / library call / application run with startup and readback | 0.148 s / 0.219 s / 1.972 s |

All eight shader counters matched the desktop Vulkan run. The packet token, returned route, hashes, dimensions, finite values and opaque alpha were checked. The returned RGBA data round-tripped through a 32-bit EXR without a bit change. The application code rejects nonzero library returns before publishing a film. Its receipt omitted the numeric return code and a separate NPU invocation count. Neither is inferred as a recorded zero. The GPU-only build, Vulkan selection, entry point, shader and counters provide software evidence. No hardware profiler was used.

The four-sample image fails the higher-sample CPU quality limits. This first experiment established one application-level render. The separate Blender tests follow below. The paired TLS connection, ARM `--host` scheduler, sustained performance and full Cycles Session integration remain unverified.

鸿蒙实机在签名应用内完成一次自建场景渲染。八项计数与桌面 Vulkan 相同，着色器负责 BVH 遍历、求交、漫反射、阴影和反弹。每像素仅采样 4 次，画面可见噪点，未达到高采样图像的误差门槛。回执没有单独列出返回码和 NPU 调用次数，已通过应用源码和成像结果交叉核对。证据限于软件路径，不能据此宣称整套 Cycles 或全部场景已经支持。

The supplemental event confirmed the timing and closure of the job. The original numeric status was unavailable. The strict CPU check failed. A pixel exceeds the limit when any linear RGB channel does. The largest difference was in red at x = 83, y = 24 in the bottom-up film. The CPU and GPU integrators use different sampling sequences. A close desktop GPU match does not demonstrate CPU equivalence.

补充事件和原始图像交叉核验一致。原始状态码未留。原版 CPU 对照中有 8,738 个像素至少一个线性 RGB 通道误差超过 0.00001，其中 1,255 个超过 0.1。严格比对未通过。两条 GPU 路线接近，不能推断与原版 CPU 等效。

## Blender to tablet and back

Two fresh Blender 5.1.2 render requests were processed in sequence by the signed test application on MatePad Edge. Stage was reopened with Maleoon selected in the saved scene. Shift selected Maleoon in the preferences and GPU Compute in the scene. These background tests invoked the render operator bound to F12. No foreground keyboard interaction was tested. The render calls were waiting concurrently while the external queue serialized the two jobs.

The external test adapter required an agreed slot, one submission per approved scene, and a separate notification of the two input digests. It automatically handed the received films back to the waiting Blender processes. This route does not provide a general listening service. The paired application in this repository uses a different transport and the scheduled ARM library. Its on-device operation is pending.

| Test | Stage | Shift |
| --- | ---: | ---: |
| Image / samples / triangles | 128 × 72 / 4 / 60 | 127 × 89 / 16 / 72 |
| Primary samples | 36,864 | 180,848 |
| Box / triangle tests | 7,795,040 / 313,451 | 32,432,620 / 1,343,027 |
| Diffuse evaluations | 63,199 | 267,924 |
| Shadow queries / blocked | 62,012 / 7,500 | 270,137 / 63,971 |
| Continuations / secondary hits | 58,284 / 28,129 | 231,129 / 102,780 |
| Dispatch interval, seconds | 0.128541 | 0.159669 |
| Library call, seconds | 0.198872 | 0.231489 |
| Application elapsed, seconds | 2.050 | 4.126 |
| Blender render including wait, transfer and EXR, seconds | 182.778 | 193.660 |
| Desktop Vulkan RGB MAE / max | 2.712e-8 / 1.699e-6 | 1.512e-8 / 2.176e-6 |
| Stock CPU RGB MAE / max | 0.033024 / 0.524965 | 0.008406 / 0.265688 |
| Stock CPU RMSE | 0.050676 | 0.014419 |
| Pixels over 0.00001 vs CPU | 8,738 / 9,216 | 10,350 / 11,303 |
| Pixels over 0.1 vs CPU | 1,255 | 24 |

The real terminal success, selected GPU route, package, library, shader, input and output digests and fresh tokens were checked. Stock Blender independently reopened both Combined EXRs. Every scene-linear RGBA float matched the corresponding returned film, including alpha. All eight counters matched desktop Vulkan, and no pixel differed from desktop Vulkan by more than 0.00001. The original library return code and independent NPU call count were unavailable. These tests used the earlier unscheduled library and reference shadow kernel. The times are host intervals from different scopes and must not be added together. The end-to-end numbers include coordination delays. No throughput or speedup claim follows.

两次后台 Blender 调用均执行了 F12 绑定的整帧渲染操作。Stage 使用工程中保存的 Maleoon 选择。Shift 改变了相机、几何和灯光，通过偏好设置和 GPU 计算选择平板。外部测试通道限定两次输入，需要协调时段及单独通知摘要。平板按顺序执行，结果自动回到各自等待的 Blender 进程。未模拟前台按键。两次都由原版 Blender 重新打开 EXR，线性 RGBA 与对应回传逐字节一致。八项计数与桌面 Vulkan 一致，严格原版 CPU 对照均未通过。应用没有独立提供库返回码及 NPU 调用次数。等待时间计入 Blender 端，不能把调度时间当作用户等待时间。上述结果限于旧版内核和既有测试通道，不代表独立配对应用或任意工程已获真机验证。

### Investigating the CPU difference

On the same two camera setups, two independent desktop seeds (0 and 113) were used per renderer. With seed 0 the CPU versus desktop Vulkan MAE fell from 0.033024 to 0.001832 on Stage and from 0.008406 to 0.000944 on Shift when raising the respective sample counts from 4 and 16 to 1,024. At the original low sample counts, changing only the seed changed desktop Vulkan by MAE 0.036486 and 0.009471 respectively. At 1,024 samples with continuations disabled, CPU versus desktop Vulkan MAE was 0.000457 and 0.000391. This points to sampling variance as a substantial contributor. Different integrators can also introduce systematic error. The high sample counts were tested only on Windows.

两组场景的电脑端对照共渲染 48 帧。仅改变采样种子时，桌面 Vulkan 低采样图像之间的差异与原版 CPU 对照处于同一量级。增加到每像素 1,024 次后，两场景平均误差分别降至 0.001832 和 0.000944。结果支持采样噪声是重要原因，仍无法排除积分器偏差。平板测试不包含高采样。

## Independent tablet application

The [file client](NATIVE.md#application-handoff-for-restricted-devices) built offline as an unsigned ARM64 HAP. Its two native libraries matched the input files byte for byte. For each of Stage and Shift, background Blender rejected a simulated status 8 on the direct path and a genuine desktop Vulkan film on the Maleoon preferences path. Missing configuration and a disabled file endpoint each failed before any job was written. No rejected job wrote a successful render. The parser rejected eleven invalid cases and the receiver refused to overwrite a delivered response. No new hardware result is claimed.

新版独立应用完成离线打包，两份原生库和打包前逐字节一致。两个场景的后台 Blender 均拒绝模拟错误码和真实桌面 GPU 图像，未配置或禁用平板时均未写出任务。回执解析拒绝十一种异常，重复提交无法覆盖结果。仍待平板上验证签装、文件选择、原生调用和回传。

### Paired F12 checks

The direct build adds explicit, time-limited TLS reception. Its two native libraries were unchanged by packaging. Two Windows desktop renders with a live geometry edit were sent through a loopback TLS test harness and read back through Blender's Combined pass. Float RGBA in both EXRs matched the actual desktop Vulkan replies byte for byte. The production Maleoon code rejected that desktop route and a simulated driver failure. A pin mismatch, disconnection, cancellation, timeout and wrong server certificate also failed. The ArkTS event test used simulated callbacks. No mobile success was synthesized.

直连应用支持限时接收。桌面回环中改动模型后产生不同图像，两帧 EXR 均与桌面 GPU 实际回传的浮点 RGBA 逐字节相同。正式 Maleoon 入口拒绝桌面图像及模拟错误。库不匹配、断线、取消、超时和证书不一致均触发失败。接收事件在模拟环境验证。此处没有实机直连成绩。

### Receiver and desktop interoperation

The Windows interop test compiles the unmodified Direct.ets session logic using the SDK's TypeScript compiler. Node provides local TLS sockets with temporary mutual authentication. A Python binding calls the Windows C ABI in place of the N-API adapter. Blender's frame command sent 7,800, 9,336 and 375,928 bytes for Stage, Shift and Orbit. The receiver rejected all three desktop films. Blender exited with an error and saved no frame. An invalid sample count, invalid BVH jump and invalid albedo returned actual library codes 4, 6 and 7 through the same protocol, with no pixels. HarmonyOS sockets, the mobile N-API adapter and a successful mobile frame are outside this test.

将未修改的 Direct.ets 会话逻辑与本机 Node TLS、Windows 原生 Vulkan 库连接，用后台 Blender 按帧渲染。三个场景各自完整送达，均因返回桌面路由被拒绝，未保存误导性图片。另测采样、BVH 跳转和材质越界，真实错误码 4、6、7 均传回。此项未运行鸿蒙系统套接字和移动 N-API 适配器。

## Windows paths and clean Python environment

The Windows test used a new Python 3.13 virtual environment with user packages disabled and the four pinned wheels from the README installed offline. A separate source and output tree included Chinese characters and spaces. The compiler and SPIR-V validator read bytes from pipes. The Windows workers use wide command-line arguments and file names. Both refused overwriting an existing output. An independent ASCII project directory was used for Hvigor. The SPIR-V, both DLLs, ARM64 host library and normalized unsigned HAP matched the first build byte for byte. This used the same Windows machine and installed SDK.

新建 Python 虚拟环境，从本地四个固定版本的 wheel 离线安装。含中文和空格的目录完成构建与运行测试。着色器通过管道编译，两个 Windows 程序使用宽字符文件名。鸿蒙工程在单独的英文目录构建，未签名包输出到中文目录。两次着色器、两份 DLL、ARM 调度库和归一化的未签名包一致。仍需第二台电脑复验。

## Second Blender version

With Blender 5.3.1 on the same desktop, Stage, Shift and Stage direct gave MAE 0.005533, 0.004209 and 0.001237 against that version's own CPU. Maximum component differences were 0.061875, 0.124098 and 0.078193. The GPU images matched the corresponding 5.1.2 GPU RGB arrays exactly on this machine. This is a cross-version check of the bridge. It provides no evidence for other drivers.

## Evidence and failure tests

For Stage the shader returned 1,966,080 samples, 409,538,840 box tests, 16,348,960 triangle tests, 3,321,113 diffuse evaluations, 3,258,073 shadow queries including sky visibility, 370,354 blocked queries, 3,073,035 continuations and 1,448,653 secondary hits. The direct control returned zero continuations and secondary hits. A separate one-triangle dispatch changes only the albedo and verifies the dominant center channel swaps while background stays unchanged.

The host validates per-pixel sample counts before summing counters. The shader is the only writer of radiance and traversal counts. Device type, queue selection and buffer readback are software evidence. They cannot certify silicon activity. Per-pixel diagnostic counters are 32-bit and can wrap on pathological workloads. The demonstration scenes are far below this limit.

- tests/check.py rejects smooth geometry, depth of field, a linked color, an area light, adaptive sampling and a missing remote configuration. No failed test may save a frame.
- tests/protocol.py runs on a non-Maleoon Windows GPU. It rejects a truncated input, invalid subtree skip, out-of-range triangle, CPU request, Maleoon request on a different GPU, mismatched nonce, wrong route, truncated output and a nonfinite pixel.
- Reopen a saved VK_LOCAL scene in the patched installation to confirm device persistence. Never infer the render route from the filename alone.
- Both ARM64 libraries passed compilation, SPIR-V validation and ELF inspection. Dynamic dependencies are libvulkan.so and libc.so. The target denied shell execution. The device tests used the non-scheduled library.

## Wire format v1

Little-endian, trusted paired hosts only. Do not accept arbitrary network inputs. Bump both magic strings for incompatible changes. The job token prevents accidental stale film reuse and supplies no authentication.

1. Input starts with eight ASCII bytes MCINPUT1 and 16 fresh bytes. Then eight float32 vectors with four components each encode dimensions / samples / depth, eye / near, lower-left direction / far, horizontal span / triangle count, vertical span / seed, world, point position and lamp RGB power.
2. For N triangles, 2N−1 tree nodes follow in depth-first order. Each node stores min.xyz with the first index beyond the subtree and max.xyz with a triangle index or −1. Each triangle stores four vectors for origin, two edges and albedo. Unused components are zero. Indices are exact small integers represented as floats.
3. Each 8 × 8 work group advances at most eight samples per pixel per dispatch. The shader uses slab tests, double-sided Möller–Trumbore intersection, inverse-square point lighting and cosine-weighted Lambertian continuation. The next batch reads the prior pixel state after a compute memory barrier.
4. Output starts with MCFILM01, the job token, a uint32 route (0 local, 1 Maleoon), float64 worker seconds, eight uint64 totals in the order listed above and bottom-up float32 RGBA. The bridge rejects wrong length, route, token, invalid alpha, nonfinite values and incomplete totals.
