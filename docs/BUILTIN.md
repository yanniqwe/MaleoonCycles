# Local Cycles device · 鸿蒙 Blender 内置 GPU

Experimental source integration. The target application has **no on-device result for this build**. Windows verification uses a separate extension. Earlier tablet results used another application's external interface.

当前版本是供开发者复现的源码。内置设备路径只访问运行 Blender 的机器上的 Vulkan GPU，无网络、HDC、应用传输或图像输入。旧应用回传结果不计入本版验收。

## What runs where · 执行边界

The generator modifies a new Blender tree. It keeps stock CPU support for an explicit CPU selection. It adds a DeviceType, a mask, type conversion and enumeration, a factory branch and a dedicated kernel. The generated Blender add-on offers two ways to request the same GPU.

1. Choose **Cycles → Device → Maleoon GPU** in a supported scene. This selection can be saved in a blend file.
2. Choose **Preferences → System → Cycles Render Devices → Maleoon**, enable the single device and select **GPU Compute**. Preferences are local to the installation. Keep that device enabled for either path.

在目标版本中可直接选「Cycles → 设备 → Maleoon GPU」，也可在「偏好设置 → 系统 → Cycles 渲染设备」选择 Maleoon 并启用唯一的 GPU，再在场景中选「GPU 计算」。显式选择 CPU 时保留原版路径。两种 GPU 入口都会检查设备可用性和勾选状态。请勿设置命令行设备覆盖。场景直接选项可随工程保存，偏好设置不会随工程迁移。

For a final frame, Python reads the evaluated mesh, checks supported features, builds a threaded BVH and packs a fresh scene. The built-in `_cycles.mc_render` checks the real RNA preferences and scene in C++, rejects conflicts and requests the single-device factory. The worker calls PathTraceWork, TileManager, RenderScheduler, RenderBuffers and DeviceQueue. Vulkan handles camera rays, BVH traversal, triangle intersections, diffuse surfaces, lighting, shadows, path continuation and accumulation. The adapter checks the token, route, coverage, film and counters before writing Combined. Cancellation is checked before and after the synchronous submission. An in-flight batch may finish.

The renderer uses its own packet, shader and single-tile work implementation. It bypasses the usual Cycles Session scene synchronization, SVM and DeviceScene. A regular Session request that enters this backend fails. Other hardware backends in the original Blender build keep their own selection logic.

仍由 CPU 求值场景、构建 BVH、调度和写回。GPU 实际执行追踪和累积。仅支持单层静态三角网格、平面法线、常量漫反射、一盏半径为零的点光源、常量环境和透视相机。材质、灯光和世界应启用节点。输出限 Combined，方形像素、100% 分辨率、Box 滤镜、曝光 1。关闭合成、序列编辑、自适应采样、降噪、景深及运动模糊。使用自建积分器，尚未接通上游完整 Session 和材质系统。提交前后可取消，无法抢停已在执行的 GPU 批次。

Both targets use a limit of **256 × 144**, **16 samples**, **6 diffuse continuations** and **4096 triangles**. Use flat static geometry, constant Diffuse BSDF, one zero-radius point lamp, a constant world and a perspective camera. See [the exporter](../bridge/scene.py) and [the original scene generator](../tests/scene.py) for the precise film and integrator settings. Invalid inputs must fail without a fallback. Do not use this prototype for production frames.

## Windows verification · 电脑独立复现

Use Windows x64, [the main tool versions](../README.md), Python 3.13 development headers and its stable import library, and clean portable Blender 4.5.12 or 5.1.2. Start from the repository root. Put stock Blender in a directory named blender outside the checkout. Use a matching 5.1.2 source archive for the verification extension in both cases. Prepare OIIO 3.1.7 (tweak 0), oneTBB 2022.3.0 and fmt 12.1.0 sources as in [the native guide](NATIVE.md). Use unused output directories.

Windows 复现需要带头文件和 python3.lib 的 Python、NumPy、Zig、glslc 和 spirv-val。以下示例从源码编译着色器，安装到新的便携版副本。只做桌面验证时可把第一条构建命令里的 `--ohos "$ndk"` 换成 `--headers ../Vulkan-Headers/include` 并省去 NDK 路径。测试扩展使用 5.1.2 的设备子集和 CPython 3.11 起的稳定 ABI，两个便携版都使用这一扩展。预编译的 Blender 自带模块保持不变。

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$stock = (Resolve-Path ../blender).Path
$src = (Resolve-Path ../blender-5.1.2).Path
$zig = (Get-Command zig).Source
$ndk = (Resolve-Path ../native).Path
$py = python -c "import sys; print(sys.base_prefix)"
python tools/build.py --out ../shader --ohos "$ndk" --zig "$zig"
python tools/headers.py --oiio ../oiio --tbb ../oneTBB --fmt ../fmt --out ../include
python cycles/build_device.py --blender "$src" --headers "$src" --deps ../include --shader ../shader --zig "$zig" --verify-python "$py" --out ../binding
python cycles/builtin.py --blender "$stock" --verify-extension ../binding/_mc_verify.pyd --out ../test-blender
python tests/builtin.py --stock "$stock/blender.exe" --installed ../test-blender/blender.exe --binding extension --out ../results
```

The default test checks rendering, routing and rejection behavior. Read `strict_cpu_passed` and `strict_cpu_failures` in `results.json` for numerical agreement. Append `--strict-cpu` and use a fresh output directory to require agreement. The test then exits with an error after saving the report if any linear RGB channel differs by more than 0.00001.

默认测试检查设备路由、渲染和错误处理。画质是否达标单列在 `results.json`。在最后一条命令加上 `--strict-cpu` 并换用新的输出目录，任一线性 RGB 通道绝对误差超过 0.00001 时，测试会在写完报告后返回失败。本次预览的桌面结果未达到该标准。

Open the new portable copy with `../results/stage-edited-gpu.blend` and render a final frame. The desktop selection is **Vulkan test GPU**. The desktop extension exposes only VK_LOCAL and cannot select a tablet. A desktop source build generated with `--desktop-test` uses the same desktop label. The `--binding builtin` test requires a separately rebuilt desktop Blender with the patched internal module. It rejects extension-only evidence.

可在测试副本中打开生成的 stage-edited-gpu.blend，检查「Vulkan test GPU」后按 F12。也可从 stage.blend、shift.blend 或 orbit.blend 开始修改，然后主动选择测试 GPU。两个桌面入口只使用本机显卡。

## HarmonyOS source workflow · 鸿蒙源码流程

Use the [4.5.12 fork snapshot](https://projects.blender.org/Yiyan/blender/commit/a60a8f6717331f7a567c6c24f72303e8e96970eb) as the target source. Upstream 5.1.2 is a second compilation control. The first command copies a clean unpacked source archive to a new directory and applies the overlay. `--overlay-only` generates only changed files for review. Never apply this on top of another device patch.

The standalone core check needs an existing ARM64 dependency prefix with headers and libraries. The tested configuration used OHOS Clang 15.0.4, OpenImageIO 3.1.7 (tweak 0), OpenColorIO 2.5.0, oneTBB 2022.3.0, pugixml 1.10, zstd 1.5.7, fmt 12.1.0, Imath 3.2.2, libjpeg-turbo 2.1.3 and zlib 1.3.1. It requires the SDK Vulkan and C++ runtimes. This repository does not build that prefix.

```powershell
python cycles/builtin.py --blender ../blender-ohos --shader ../shader --out ../integrated
python cycles/check_core.py --source ../integrated --ohos "$ndk" --prefix ../arm-deps --out ../core
python cycles/check_binding.py --source ../integrated --ohos "$ndk" --prefix ../arm-deps --core ../core --rna ../generated/makesrna --python-include ../target-python/include --out ../objects
```

Supply the outputs of matching host makesdna and makesrna builds. The RNA directory must contain RNA_prototypes.hh and the generated wrapper headers, optionally under intern. Use the target's Python.h and pyconfig.h, repeating `--python-include` for separate directories. The core check links libmc_core.so with undefined references disallowed. The binding check combines the core objects and the Blender-facing objects with a relocatable link. It checks the device, factory and packet symbols. The resulting object still needs the Blender and Python runtimes.

接入宿主时，用新生成的源码树作为鸿蒙 Blender 构建工程的 Blender 输入，保持 Cycles 和 Python 启用。按该工程的主机工具、依赖及应用打包流程重建 libblender，确认两个生成的 Python 文件随内置 Cycles 安装，并保证嵌入式 Python 可导入 NumPy。上面的两个检查产物只供验证，无须把它们额外装入应用。完整应用构建和配套依赖没有在本仓库自动化。

For the target application, use the generated source tree as the Blender input to the HarmonyOS build, with Cycles and Python enabled. Rebuild the application with its matching host tools, target libraries and Python runtime. Verify NumPy availability and installation of mc_local.py and mc_scene.py alongside the Cycles scripts. No signing, deployment or device job is performed here.

## Evidence · 实测范围

The 4.5.12 and 5.1.2 ARM64 cores linked with 122 and 126 translation units respectively. The 4.5.12 Blender object check used generated RNA headers from its own sources. The 5.1.2 check used three forward declarations for RNA symbols. Both used CPython 3.13.9 headers and a compile-only target configuration. Neither check proves runtime ABI compatibility. A fresh full build of the target application and an independent clean machine remain unverified.

The desktop tests rendered in background Blender on an RTX 5080 Laptop GPU. Seconds below cover the render operation including EXR writing, excluding startup. They are single observations during builds. Each comparison used stock CPU in the same Blender version. Error is measured on untransformed linear RGB. No stable acceleration was demonstrated.

| Scene | Samples | 4.5.12 CPU / GPU s | 4.5.12 MAE / peak | 5.1.2 CPU / GPU s | 5.1.2 MAE / peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stage | 4 | 0.025 / 0.571 | 0.033024 / 0.524965 | 0.034 / 1.195 | 0.033024 / 0.524965 |
| Shift | 16 | 0.047 / 0.319 | 0.008406 / 0.265688 | 0.050 / 0.427 | 0.008406 / 0.265688 |
| Edited Stage | 4 | 0.016 / 0.573 | 0.034611 / 0.535553 | 0.025 / 0.688 | 0.034611 / 0.535553 |
| Zero continuations | 4 | 0.019 / 0.344 | 0.008190 / 0.601145 | 0.019 / 0.310 | 0.008190 / 0.601145 |
| Orbit | 16 | 0.246 / 0.476 | 0.004334 / 0.290760 | 0.160 / 0.450 | 0.004318 / 0.349334 |

Five desktop GPU outputs matched between versions. The edit changed 4,407 pixels above 0.00001. Reopening the edited scene preserved the result. The zero-bounce case reported zero continuations and secondary hits. Explicit GPU → edited GPU → CPU → restored GPU switching passed. Disabled GPU, unavailable Vulkan, missing preference, excessive samples, depth of field and adaptive sampling all failed without a frame in both versions. All ten strict CPU comparisons failed the per-channel 0.00001 threshold. The two earlier tablet returns matched the eight counters on Stage and Shift. They used a different shader and application.

两版桌面各完成五组成像、修改后重开、同进程切换和六项拒绝测试。两版 GPU 浮点图逐值一致。十组 CPU 严格对照均未过，低采样噪声可见。GPU 计数来自着色器读回，无法替代独立硬件计数器。

For future hardware acceptance, verify the loaded application and shader first. Require `_cycles.available_devices("MALEOON")` to list only the requested GPU, the real `_cycles.mc_render` binding and no application handoff. Render Stage, Shift, a user edit and zero continuations, save and reopen, then repeat with the GPU disabled and an unsupported feature. Capture fresh timing, coverage, counters, errors and CPU controls in a private directory. Do not use an earlier film as a response.

真机验收时需要核对实际应用、着色器、内置模块和唯一可选 GPU。使用新场景及修改后的工程，检查零反弹、重开和禁用设备，逐帧核对 Combined、计数、耗时和同版 CPU 对照。保留原始凭据和回执于私有目录，勿随源码分发。
