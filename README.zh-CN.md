# Maleoon Cycles

[English](README.md) · [署名与引用](#署名与引用) · [技术里程碑](docs/MILESTONES.md#中文) · [原创范围与第三方声明](THIRD_PARTY.md) · [alpha.1 构建](docs/BUILTIN.md) · [发布清单](docs/RELEASE.md)

**[v0.1.0-alpha.2 · 鸿蒙 Blender 实机预览](device-preview/README.zh-CN.md)**　在 MatePad Edge 上用鸿蒙 Blender 4.5.16 打开可编辑的 .blend，单选 Maleoon GPU 并按 F12，已在界面中看到渲染结果。[实测范围与误差](device-preview/docs/RESULTS.md) · [构建依赖](device-preview/docs/BUILD.md)

**v0.1.0-alpha.1 · 实验性源码预览**　面向希望在鸿蒙 Blender 中单独选择 Maleoon GPU 的开发者。当前可在 Windows 上编译验证扩展，用自己的受支持场景测试 Vulkan 渲染。仓库不提供可安装的鸿蒙 Blender，也没有本版内置设备的平板实测结果。

## 原创范围

本项目的贡献包括受限场景格式与校验、Vulkan 路径追踪着色器和调度代码、Cycles 设备接入补丁、构建与对照测试，以及用脚本生成的 Stage、Shift 和 Orbit 场景。项目沿用了前期后端实验和协作验证的成果。

Blender、Cycles、鸿蒙移植、Vulkan 和硬件驱动归各自上游。补丁使用了 Cycles 的接口和部分源码片段。BVH、射线求交、路径追踪等已有方法不在原创声明范围内。本项目独立维护，未获华为、Blender 基金会或 Khronos 官方背书。项目新增内容采用 [GPL-3.0-or-later](LICENSE)，上游片段保留[原有署名与许可](THIRD_PARTY.md)。

## 署名与引用

欢迎使用、研究和改进 MaleoonCycles。如果你的项目、论文、文章或产品使用了本项目的代码，或借鉴了设备接入方案、实现思路或实验结果，请在文档、致谢或参考文献中注明 [MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles) 并附上仓库链接。请说明参考了哪些工作，区分已有成果和自己的新增贡献。

分发原版或修改版代码时，请遵守[各文件适用的许可证](THIRD_PARTY.md)，按要求保留版权、许可和署名声明，并注明修改。上述引用请求不增加额外的许可条件。

引用示例如下，请按实际使用的版本或提交调整。也可使用 [CITATION.cff](CITATION.cff)。

> Maleoon Cycles Contributors (2026). *[MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles)* ([v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2)).

## alpha.1 内置设备实验

**鸿蒙 Blender 内置设备开发分支**　见[源码接入、复现和验收表](docs/BUILTIN.md)。本分支可在独立的 Blender 源码副本中注册 Maleoon，提供本机单 GPU 渲染入口。已在开发机交叉编译鸿蒙分支 4.5.12 和上游 5.1.2 的 ARM64 Cycles 核心，完成 Blender 接口的可重定位链接。完整鸿蒙 Blender 应用尚未链接、安装或在平板验收。Windows 便携版可用独立测试扩展重现两种设备选择方式。低采样图有明显噪声，严格 CPU 对照未通过。

## 早期实验路线

下列旧版桌面和外接平板流程单独保留，不能与内置设备补丁叠装。外接平板的旧测试只用于[专项验证](docs/VALIDATION.md)，不计入本版内置设备验收。

**Blender 5.1.2 进程内实验版**　先看[原生构建和测试步骤](docs/NATIVE.md)。用 `--host` 构建和安装，在「偏好设置 → 系统 → Cycles 渲染设备」选择 Vulkan，勾选本机 GPU，再选择「Cycles → GPU 计算」。此路线验证电脑端的 C++ 设备、采样调度和成像缓冲。目标平板禁止直接运行 shell 程序，需单独接入获授权的应用。请跳过该机的 HDC 命令行测试。

下文介绍默认的独立进程构建。两种构建均使用 Python 获取求值场景并写回 Combined。

**[配对平板并使用 F12](docs/DIRECT.md)**。独立应用支持经 TLS 自动收发，也保留[手动文件交换](docs/NATIVE.md#application-handoff-for-restricted-devices)。配对后在平板开启接收，在 Blender 选「Maleoon GPU (HarmonyOS)」，可按需点「Maleoon Film Settings」设置采样、成像和等比缩小尺寸，再点「Check Maleoon Scene」在本机检查，再按 F12。独立版已完成无签名打包、桌面回环与模拟接收测试，仍待真机验收。下文的真机结果来自另一款使用[旧版阴影着色器](docs/VALIDATION.md#shadow-edges-and-light-controls)的测试应用，原始状态码未留，严格对照原版 CPU 的画质未过。

**实验性后端。** 可以在 Blender 的「Cycles → 设备」里单选 Vulkan GPU，加载符合下述范围的自有场景，渲染到 Combined 通道。目标设备是华为 MatePad Edge 的鸿蒙 Maleoon GPU。**两个不同的自建场景已从 Blender 发往 MatePad Edge，并返回 Combined。** 分别使用工程内选项与偏好设置，两张 EXR 与各自回传的浮点像素完全一致。实测使用受限的外部队列、旧版 ARM64 Device 库和后台渲染操作。详见[耗时、误差及限制](docs/VALIDATION.md#blender-to-tablet-and-back)。新版着色器、ARM 调度库和独立配对应用待实机核验。

默认安装器在独立的便携版 Blender 副本里修改 Cycles 的 Python 最终帧入口，给 `scene.cycles.device` 增加两个选项。新选项使用独立的场景转换和路径积分实现，绕过原版 Cycles Session。默认构建尚未接入原版二进制内部的 C++ Device 工厂、偏好设置设备列表、SVM 或完整积分内核。

| 设备选项 | 执行位置 |
| --- | --- |
| Maleoon GPU (HarmonyOS) · `MALEOON` | 配对直连、显式应用传输适配器或兼容的 HDC 目标。ARM64 仅接受报告为 Maleoon 的硬件 Vulkan GPU |
| Vulkan GPU (local test) · `VK_LOCAL` | 本机 Windows 硬件 GPU，优先独显 |
| CPU、GPU Compute | 保留原版 Cycles 入口 |

缺少程序、场景校验失败、设备不可用、传输失败或回读异常都会报错。两条实验路线均无 CPU 或 NPU 补算。主机负责求值、三角化、构建 BVH 和文件传输。着色器负责相机采样、BVH 遍历、三角形求交、漫反射材质、直接光照、阴影、间接反弹和线性 RGBA 累积。

## 在 Windows x64 从源码构建

从干净的 Blender 便携压缩包解压一份原版供 CPU 对照。所有输出都放在仓库外的新目录。以下是实测环境，依赖须自行安装。

| 依赖 | 版本 |
| --- | --- |
| Blender 便携版 | 5.1.2、5.3.1，含自带 Python 和 NumPy |
| 外部 Python 和 NumPy | 3.13.15、2.5.1，用于对照测试 |
| PATH 中的 glslc、spirv-val | shaderc 2026.5-rc1、SPIRV-Tools 2026.5，目标 Vulkan 1.1 |
| Windows 测试程序 | Zig 0.14.1，含 cc 和 dlltool |
| 鸿蒙目标 | OpenHarmony native SDK 26.0.1 (build 130)，Clang 15.0.4，API 26，Vulkan 头文件 1.4.309 |
| 运行环境 | 支持 Vulkan 1.1 计算队列及主机可见的一致性存储的硬件 GPU 和驱动。仅远端需要 SDK 的 HDC |

在仓库根目录新开 PowerShell，使用 Python 3.13。后续原生版本和配对测试共用下方环境。虚拟环境须用新目录，PATH 修改只对当前窗口有效。仅测试本地渲染可省略后三个配对依赖。若已有对应的安装包，可在 pip install 后加 `--no-index --find-links ../wheelhouse` 离线安装。Git 白名单检查仅在仓库中运行。示例中的相对目录可替换，`$stock` 指向含 blender.exe 的目录，`$ndk` 指向含 llvm 和 sysroot 的目录。

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
python -X utf8 -m venv ../mc-env
$env:Path = (Resolve-Path ../mc-env/Scripts).Path + ";" + $env:Path
python -X utf8 -m pip install numpy==2.5.1 cryptography==50.0.0 cffi==2.1.1 pycparser==3.0
python -m pip check
$stock = (Resolve-Path ../blender).Path
$ndk = (Resolve-Path ../native).Path
$zig = (Get-Command zig).Source
python tools/build.py --out ../build --ohos "$ndk" --zig "$zig"
python tests/protocol.py ../build/worker.exe
python tools/install.py --blender "$stock" --build ../build --dest ../portable
python tests/check.py --stock "$stock/blender.exe" --installed ../portable/blender.exe --out ../results
if (Test-Path .git) { python tools/audit.py }
```

只验证桌面时省去 NDK 变量，并把 `--ohos "$ndk"` 换成 `--headers ../Vulkan-Headers/include`，该目录要有 vulkan 和 vk_video。只编译 ARM64 时省去 `--zig` 及其参数，跳过 protocol.py，使用下方真机测试命令。构建会从 native/trace.comp 编译、校验并嵌入 SPIR-V。每次复测换新目录，构建产物、复制的头文件、便携安装、测试场景与日志均留在仓库外。

## 渲染自己的场景

1. 启动新便携副本，先打开测试结果目录中的 stage.blend 或 shift.blend，也可打开自己的工程副本。在 Blender 文本编辑器运行 tools/profile.py 可设置采样与成像参数。它不会保存文件、替换材质、改动几何或选择设备。
2. 使用透视针孔相机、一个视图层、仅 Combined 通道、正方形像素、100% 分辨率。静态平面着色网格的每个材质槽使用常量 Diffuse BSDF，粗糙度为零，反照率在 [0,1] 内。只留一盏半径为零、开启阴影、使用默认发光节点的点光源。世界环境使用常量 Background 直连输出。桌面建议先试 160 × 96、64 采样。先选择平板设备再运行预设可自动设为 16 采样，分辨率上限为 256 × 144，最多 4096 个三角形。
3. 渲染属性选择 Cycles，再选 **Vulkan GPU (local test)**，或配置下方真机目标后选 **Maleoon GPU (HarmonyOS)**。按 F12 渲染。用 MC_STATS 核对实际路线与阶段计数。保存实验设备选择后请使用配套副本打开，交给原版 Blender 前先切回 CPU。
4. 用原版 Blender 独立进程渲染 CPU 对照，比较 32 位线性 EXR。卸载时移除专用副本即可。

最多 10 万个非退化三角形，单边不超过 2048 像素，总像素不超过 2,097,152。支持 1–1024 采样、24 位非负种子和 0–6 次漫反射延续，漫反射上限须覆盖总反弹数。采用 Box 像素滤波和独立随机序列，末次命中仍检测天空光可见性。光线偏移固定为 0.00005，应避免极端场景尺度。输入上限不保证相应性能。

不支持纹理、任意材质节点图、实例、粒子、平滑或自定义法线、体积、运动模糊、景深、多视图、覆盖材质、灯光链接、自适应采样、降噪、合成、烘焙及视口渲染。常见越界配置会被拒绝。少见属性和修改器仍可能造成差异，几何按渲染时的求值网格读取。

## 可选的鸿蒙实测

仅在已获授权的自有开发设备上执行。HDC 需能在 shell 下运行原生程序和访问 Vulkan。设备限制可能使此路径不可用。该命令行路线与无签名应用分开，不提供签名或绕过系统限制的操作。以下流程尚未在真机验证。

```powershell
$env:MC_HDC = (Get-Command hdc).Source
$env:MC_TARGET = Read-Host "输入明确的 HDC 目标"
python tests/check.py --stock "$stock/blender.exe" --installed ../portable/blender.exe --out ../remote-results --maleoon
```

交互使用时从同一环境启动专用 Blender。远端选项会把执行程序、求值后的几何、相机和颜色发往目标的临时任务目录，取回成像后尝试清理本次文件。断线可能留下临时数据。不要全局设置目标，也不要在该环境打开不可信工程。工具不会自动选设备或配对。

原创代码和场景生成器采用 [GPL-3.0-or-later](LICENSE)。详见[第三方声明](THIRD_PARTY.md)。本项目独立开发，未获厂商背书。
