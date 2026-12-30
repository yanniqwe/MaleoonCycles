# Device results · 真机结果

MatePad Edge · HarmonyOS Blender 4.5.16 · native loadable _cycles · ARM64 Cycles 5.1.2 Session · Maleoon Vulkan

| Scene / 场景 | W × H × spp | GPU / NPU calls | Tablet callback s | CPU s | Peak absolute RGB | Pixels > 1e-5 |
|---|---|---|---:|---:|---:|---:|
| StudioScene | 52 × 36 × 2 | 2 / 0 | 30.6687 | 0.0672 | 1.2517e-6 | 0 |
| Unsaved edit / 未保存修改 | 52 × 36 × 2 | 2 / 0 | 0.1346 | 0.0085 | 7.4506e-7 | 0 |
| Reopen / 重开 | 52 × 36 × 2 | 2 / 0 | 0.1021 | 0.0071 | 7.4506e-7 | 0 |
| Arcade | 96 × 64 × 4 | 4 / 0 | 0.2245 | 0.0313 | 1.5384e-4 | **2** |

The first three renders used a temporary driver to open, edit and save the scene. F12 events went to the focused Blender window. The edit changed 1,772 of 1,872 pixels by more than 1e-5. The saved project restored the selected device. Reopening reproduced the edited scene packet and linear RGBA exactly.

Arcade has 34 meshes, 476 triangles and a plinth with no material assigned. The first test used Blender's file selector and device dropdown with an observer. A second launch used no temporary driver. File → Open, Cycles → Maleoon GPU and F12 opened a visible result window. The scene and output hashes matched the observed run. Enabling adaptive sampling produced a visible rejection without another successful submission.

The CPU comparison uses stock Windows Blender 4.5.16, three threads and 32-bit linear RGBA OpenEXR. Each EXR matched device readback after decoding. The threshold applies to the largest RGB channel error in each pixel. The two Arcade outliers are (25, 46) and (13, 59) from bottom left. The mean absolute RGB error is 4.4517e-8. CPU timings include the EXR write. Tablet callback times include export and readback. The first run includes cold initialization. No speed comparison is inferred.

前三帧通过临时脚本控制打开、编辑和保存，渲染通过窗口 F12 触发。编辑改变 1772 个像素，重开后场景包和线性图像与编辑帧相同。Arcade 包含 34 个网格、476 个三角形和一个无材质底座。观察脚本轮次和移除脚本后普通启动的界面操作均完成。普通启动时显示渲染结果窗口，启用自适应采样后 F12 明确报错。

主对照采用官方 4.5.16 CPU、三线程、32 位浮点 RGBA。四帧 EXR 解码后均与回图一致。Arcade 左下原点坐标 (25, 46)、(13, 59) 超差，平均绝对误差 4.4517e-8。默认复跑、BVH2、关闭 AVX2 和同时切换均有两点超差。显式指定同版默认漫反射材质也没有消除差异。另用 5.1.2 CPU 匹配该材质后峰差 4.0531e-6，仅作定位。首帧含初始化，原版 CPU 含写盘，平板回调含导出和回填，不能推导加速倍数。

Queue evidence comes from the device factory and runtime counters. Source inspection and shader byte comparisons do not constitute a hardware trace of every stage. 设备工厂与运行库提供计数。未做硬件逐阶段追踪。
