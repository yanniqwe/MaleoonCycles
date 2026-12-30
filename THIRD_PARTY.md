# Origins, license and third-party notices · 原创范围与第三方声明

The original code, documentation and procedural scene definitions in this source release use [GPL-3.0-or-later](LICENSE). Upstream material retains its existing license and attribution.

项目新增代码、文档和程序生成的测试场景采用 GPL-3.0-or-later。项目延续了早期后端实验和协作测试。以下按文件说明贡献边界，不主张个人独占、算法首创或官方授权。

| Area · 范围 | Contribution and provenance · 贡献与来源 |
| --- | --- |
| [Scene export](bridge/scene.py) · 场景转换 | The project validates a subset of evaluated Blender scenes, builds a BVH and packs data for the shader. Blender supplies the scene API. 项目实现校验、构建 BVH 与场景打包，场景求值依赖 Blender。 |
| [Shader](native/trace.comp) and [dispatch](native/main.c) · GPU 实现 | The project implements a limited Vulkan integrator. It uses established techniques including threaded BVH traversal, Möller–Trumbore intersection, ray-space edge tests and a PCG-style random number generator. 项目的贡献在于这些方法的具体实现与组合，算法本身已有先例。 |
| [Device](cycles/mc_device.cpp), [registration](cycles/builtin.py) and [installation](tools/install.py) · 设备适配 | The project adds a Vulkan device and integration logic. The generators adapt existing Cycles interfaces and match upstream code fragments. 本项目编写设备适配与补丁生成逻辑，沿用上游设备工厂、队列、调度及缓冲区接口，未独立开发 Blender、Cycles 或其鸿蒙移植。 |
| [Stage and Shift](tests/scene.py), [Orbit](tests/orbit.py) · 场景与复现 | The project provides the scene generators, build scripts and comparison tests. These scenes require no external models, textures or reference images. 三个测试场景均由项目脚本生成，无需私人工程、外部模型、贴图或预渲染图。 |

## Cycles source fragments · 上游源码片段

Copyright 2011–2022 Blender Foundation. The Cycles source fragments used in [builtin.py](cycles/builtin.py), [overlay.py](cycles/overlay.py), [host_overlay.py](cycles/host_overlay.py) and [install.py](tools/install.py) retain the [Apache License 2.0](LICENSES/Apache-2.0.txt). The scripts add device registration, selection, dispatch and error handling to local copies. Keep the original source notices and identify modifications when redistributing those copies.

上述脚本含 Cycles 源码定位片段及适配修改。上游片段保留 Blender Foundation 署名及 Apache-2.0 许可。目标源码版本见[内置设备说明](docs/BUILTIN.md)。华为、Blender 基金会和 Khronos 均未为本项目背书。

## External components · 外部组件

| Component | Relation to this tree |
| --- | --- |
| [Blender](https://www.blender.org/) | External user-provided portable installation. See its COPYING and bundled license directory. No Blender archive, binary, Python runtime or compiled add-on is distributed. |
| [Cycles](https://projects.blender.org/blender/blender/src/branch/main/intern/cycles) | Blender Foundation and contributors. The Cycles Python scripts touched by tools/install.py carry Apache-2.0 headers. The installer matches small code anchors and modifies a local copy. The default installer adds two device choices. The host variant adds preferences for local Vulkan and the Maleoon file endpoint. Both add final-frame dispatch and viewport and bake guards. The C++ build generates local changes to upstream device, kernel, pass, buffer, scheduler and path work sources. The original Cycles notices and Apache-2.0 terms apply to those upstream portions. Preserve original notices and document changes if redistributing modified upstream files. |
| [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers), [Vulkan-Loader](https://github.com/KhronosGroup/Vulkan-Loader) | External Khronos headers and runtime. See upstream license files. Header copies and loader import libraries are local build intermediates. |
| [Shaderc](https://github.com/google/shaderc), [SPIRV-Tools](https://github.com/KhronosGroup/SPIRV-Tools), [Zig](https://ziglang.org/), [NumPy](https://numpy.org/) | External build and test dependencies. Their sources, tools and runtimes are excluded. |
| OpenImageIO, oneTBB, fmt | External source headers. The local staging helper configures OpenImageIO version declarations and copies headers into a build directory. See [build dependencies](docs/NATIVE.md) and the respective upstream notices before distributing binaries. |
| Python ssl, cryptography 50.0.0 | The optional pairing tool uses the external cryptography package. The desktop connection uses Python ssl. Neither dependencies nor generated pairing credentials are bundled. |
| DevEco Studio, Hvigor, ArkTS, Core File Kit, Ability Kit, Node-API, Crypto Architecture Kit, Network Kit, ArkTS utilities | External build tools and platform APIs used by the optional application. Obtain them separately under the applicable developer terms. The repository excludes SDK files, signing materials, compiled modules and app packages. |
| OpenHarmony native SDK, HDC, HarmonyOS GPU driver | Separately obtained under their respective terms. No SDK, driver, credential or signing material is included. |
| [Blender HarmonyOS source branch](https://projects.blender.org/Yiyan/blender/src/branch/blender-v4.5-release) | External source input to the built-in generator. Modifications target Blender and Cycles interfaces. Keep upstream attribution, source and license files with any separately distributed derivatives. |
| CPython | External development headers and stable Windows import library for the test extension. See the [Python license](https://docs.python.org/3/license.html). No interpreter or generated Blender headers are bundled. |
| ARM64 core dependencies | OpenImageIO, OpenColorIO, oneTBB, pugixml, zstd, fmt, Imath, JPEG, zlib and the C++ runtime are external. Check their individual licenses before any runtime distribution. |

This notice covers the source-only layout. Review runtime, compiler support libraries, SDK terms and source obligations separately before distributing any executable or modified Blender package. Names and trademarks remain with their respective owners. There is no affiliation with Huawei, the Blender Foundation or Khronos.
