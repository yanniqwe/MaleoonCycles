# Origins and licenses · 原创范围与第三方声明

Project additions use [GPL-3.0-or-later](LICENSE) unless the file carries another license. The Cycles-derived shader, compiler and shared scene exporter retain [Apache-2.0](LICENSES/Apache-2.0.txt). Their authorship notices remain in the sources. The compiler combines the existing project stage compiler and rounding transform. Source headers are retained for the Blender Foundation and contributors, NVIDIA Corporation and Intel Corporation.

本项目的贡献包括鸿蒙端设备注册与队列适配、设备互斥检查、场景导出与回填、着色器适配、构建与验收工具、自建 Arcade 场景和实机验证。项目延续了此前的后端研究与协作成果。着色器含移植自 Cycles 的代码，场景导出器来自本项目的共享实现。保留各文件现有署名和许可。此处不主张算法首创、单人独占或全球首发。

- [Blender](https://projects.blender.org/blender/blender) supplies the host, Cycles interfaces, upstream algorithms and source fragments matched by the patch generators. Blender Foundation and contributors retain their rights. Blender 源码片段与接口来自上游，随原许可使用。
- [Yiyan's Blender port](https://projects.blender.org/Yiyan/blender/commit/a60a8f6717331f7a567c6c24f72303e8e96970eb) supplies platform changes used in the source build. [chenchen-008's HarmonyOS build](https://github.com/chenchen-008/blender-harmonyos/releases/tag/v4.5.16-ohos) supplied the 4.5.16 host libraries used for local verification. The port and binaries are external. 鸿蒙移植和预编译宿主归上游，不随本预览分发。
- Python, Zig, LLVM, the HarmonyOS toolchain, shaderc, SPIRV-Tools, Vulkan, GPU drivers and the separately built Cycles Session runtime remain external dependencies. 本预览不分发上述依赖、硬件驱动或安装包。
- The procedural Arcade test contains no external assets. The Blender, Huawei, Maleoon and Vulkan names identify compatibility targets. No official endorsement is claimed. 测试模型由脚本生成，无外部资产。相关名称只用于标识兼容对象。
