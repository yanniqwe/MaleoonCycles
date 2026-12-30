# 技术里程碑 · Technical milestones

[中文](#中文) · [English](#english) · [CITATION.cff](../CITATION.cff)

## 中文

下表按 GitHub 预发布的 UTC 时间排列，记录本项目首次公开的版本和对应源码。时间只表示本项目的发布顺序，不主张行业首创。

| 公开时间（UTC） | 版本 | 源码提交 | 公开成果 |
| --- | --- | --- | --- |
| 2026-12-30 07:33:24 | [v0.1.0-alpha.1](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.1) | [27e6c07](https://github.com/yanniqwe/MaleoonCycles/commit/27e6c076784a152451d34f4e9770d0e8b2bd7c4e) | 首次开发者预览，公开 Vulkan 路径追踪、Cycles 设备注册补丁和桌面验证工具。 |
| 2026-12-30 16:59:39 | [v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2) | [3ad9bf4](https://github.com/yanniqwe/MaleoonCycles/commit/3ad9bf46a6fec746041dccca1288a937b743db9b) | 首次公开鸿蒙 Blender 图形界面单选 Maleoon GPU 的 F12 实机结果和对应设备接入源码。 |

**alpha.1 的验证范围**　在 Windows 上用可编辑场景验证 Vulkan 渲染。鸿蒙 ARM64 构建验证了 Cycles 核心和部分宿主接口的链接。早期外接平板实验单独记录，未作为内置设备验收。[构建记录](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.1/docs/BUILTIN.md) · [对照数据](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.1/docs/VALIDATION.md)

**alpha.2 的实机结果**　在 MatePad Edge 上正常启动鸿蒙 Blender 4.5.16，通过文件菜单打开 Arcade.blend，将 Cycles 设备从 CPU 切换为 Maleoon GPU，按 F12 后显示渲染结果。该轮没有加载临时验收脚本。另一组测试用脚本辅助打开、编辑和保存 StudioScene。编辑后有 1,872 个像素中的 1,772 个变化超过 1e-5，重开后的线性 RGBA 与编辑帧逐字节相同。

此版本通过动态加载的原生 `_cycles` 扩展和 C++ 设备队列调用 ARM64 Cycles 5.1.2 Session。三个小图帧均通过原版 4.5.16 CPU 对照。Arcade 有 2 / 6144 个像素超过 1e-5，最大绝对误差 1.5384e-4。只验收了固定采样、单视层最终帧。完整宿主和配套运行库需另备。[实测数据](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.2/device-preview/docs/RESULTS.md) · [构建说明](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.2/device-preview/docs/BUILD.md)

## English

Dates below are GitHub prerelease times in UTC. They document this project's release history and make no claim of priority over other projects.

| Published (UTC) | Release | Source commit | Milestone |
| --- | --- | --- | --- |
| 2026-12-30 07:33:24 | [v0.1.0-alpha.1](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.1) | [27e6c07](https://github.com/yanniqwe/MaleoonCycles/commit/27e6c076784a152451d34f4e9770d0e8b2bd7c4e) | First developer preview with a Vulkan path tracer, Cycles registration patches and desktop tests. |
| 2026-12-30 16:59:39 | [v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2) | [3ad9bf4](https://github.com/yanniqwe/MaleoonCycles/commit/3ad9bf46a6fec746041dccca1288a937b743db9b) | First project release documenting F12 rendering on Maleoon alone in the HarmonyOS Blender UI, with device integration source. |

**alpha.1** tested editable scenes on Windows and linked the ARM64 Cycles core and parts of the Blender interface. The external tablet experiments were separate from built-in device validation. [Build record](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.1/docs/BUILTIN.md) · [Measurements](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.1/docs/VALIDATION.md)

**alpha.2** tested a normal launch of HarmonyOS Blender 4.5.16 on a MatePad Edge. We opened Arcade.blend from the File menu, changed the Cycles device from CPU to Maleoon GPU and pressed F12. Blender showed the Render Result without a temporary test script. A separate test used a script to open, edit and save StudioScene. The unsaved edit changed 1,772 of 1,872 pixels by more than 1e-5. The reopened image matched the edited frame byte for byte in linear RGBA.

The loadable native `_cycles` extension submits work through a C++ device queue to an ARM64 Cycles 5.1.2 Session. Three small frames passed the stock Blender 4.5.16 CPU comparison. Arcade had 2 of 6,144 pixels above 1e-5, with a maximum absolute error of 1.5384e-4. Coverage is limited to fixed-sample, single-layer final frames. The host and matching runtime remain external dependencies. [Measurements](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.2/device-preview/docs/RESULTS.md) · [Build notes](https://github.com/yanniqwe/MaleoonCycles/blob/v0.1.0-alpha.2/device-preview/docs/BUILD.md)
