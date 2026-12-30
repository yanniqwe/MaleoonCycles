# Maleoon Cycles · 鸿蒙 Blender 开发者预览

[English](README.md) · [构建说明](docs/BUILD.md) · [实机验收](docs/RESULTS.md) · [贡献范围与第三方](THIRD_PARTY.md) · [署名与引用](#署名与引用) · [技术里程碑](../docs/MILESTONES.md#中文)

在 MatePad Edge 的鸿蒙 Blender 4.5.16 图形界面中，已实测 **打开可编辑的 .blend → Cycles → Device → Maleoon GPU → F12 → Render Result**。正常启动的验证轮次没有加载一次性测试脚本。通过鸿蒙调试输入实际操作界面，设备选择从 CPU 改为 Maleoon GPU。

这是实验性源码预览。可独立编译着色器、生成场景、检查结果。提供指定的头文件与宿主依赖后可编译原生扩展。**尚未提供可从公开依赖完整构建的鸿蒙应用**。测试宿主和 ARM64 Cycles Session 动态库需要另行构建，仓库不含安装包、厂商 SDK、签名材料或个人工程。

## 实现

4.5.16 的 Cycles 插件通过渲染依赖图取得当前场景。原生 `_cycles` 扩展中的 C++ 设备工厂创建 Maleoon Device，通过 DeviceQueue 把一帧交给 ARM64 Cycles 5.1.2 Session。模式 34 限定 Maleoon Vulkan。着色器负责 BVH 遍历、求交、材质、阴影和反弹，宿主 CPU 处理场景转换、提交与回填。应用检查设备枚举、队列计数和结果头。设备缺失、设备混用、采样数不符或不支持的设置会报错。宿主原主库的静态 Cycles 开关仍关闭。

## 支持范围

- 最终帧、单视层 Combined、固定采样。已实测两个自建工程，含平面、实体网格、漫反射、默认材质、点光和透视相机。未保存的物体移动和变焦能影响画面，保存并重开后回图相同。
- 上限为宽 1920、高 1080、256 spp、15 万三角形、512 网格和 4 MiB 场景包。上限是校验条件，未对所有极限组合做实测。
- 禁用自适应、降噪、运动模糊、合成及序列编辑器。视口渲染、烘焙、任意节点树和多设备联合渲染均不在本次验收范围内。此预览仅包含 GPU 路径。
- 结果回写 Blender 的 Combined 通道。原版 4.5.16 CPU 三次小图对照通过，另一个工程有 **2 / 6144 个像素超过 1e-5**。完整数据与复现方法见[验收记录](docs/RESULTS.md)。

## 从测试开始

```powershell
python -I -B tests/test_guards.py
blender -b --factory-startup --disable-autoexec --python-exit-code 7 -P tests/arcade.py -- scene
```

使用 Blender 4.5.16。生成的 `scene/Arcade.blend` 默认选择 CPU，不需要外部模型或贴图。在具备配套运行库的测试宿主中打开它，使用渲染属性中的 **Maleoon GPU**，按 F12。设备窗口可能很小，因为工程只有 96 × 64 像素。使用 32 位浮点 RGBA OpenEXR 保存结果，按[构建说明](docs/BUILD.md)与官方 CPU 对照。

## 署名与引用

欢迎使用、研究和改进 MaleoonCycles。如果你的项目、论文、文章或产品使用了本项目的代码，或借鉴了设备接入方案、实现思路或实验结果，请在文档、致谢或参考文献中注明 [MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles) 并附上仓库链接。请说明参考了哪些工作，区分已有成果和自己的新增贡献。

分发原版或修改版代码时，请遵守[各文件适用的许可证](THIRD_PARTY.md)，按要求保留版权、许可和署名声明，并注明修改。上述引用请求不增加额外的许可条件。

引用示例如下，请按实际使用的版本或提交调整。也可使用 [CITATION.cff](../CITATION.cff)。

> Maleoon Cycles Contributors (2026). *[MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles)* ([v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2)).
