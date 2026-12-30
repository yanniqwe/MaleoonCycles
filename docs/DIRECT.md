# Blender F12 · Paired Maleoon rendering

**Experimental.** This is the standalone app route. The unsigned package builds. The desktop TLS harness and simulated receiver events pass. The standalone app still needs an authorized on-device test. Separate results from a shared test harness do not verify this app.

**实验性。** 本文介绍独立应用。无签名包可以构建，电脑已通过加密回环及模拟接收事件测试。独立应用仍待签装和实机验收。其他测试应用的结果不能替代本项验证。

## Build once · 首次构建

Use the [5.1.2 host build](NATIVE.md#blender-512-host-build) to produce the dedicated portable Blender, desktop test library and ARM64 scheduler library. Prepare two original scenes as described in [mobile inputs](NATIVE.md#reproduce-the-small-mobile-inputs). PowerShell examples assume the source root as the working directory. Set $studio to the locally installed DevEco Studio root. The build uses its bundled Node, JBR, Hvigor 6.26.22 and SDK 26.0.1. Use a private local directory outside source control and cloud synchronization.

按[原生构建步骤](NATIVE.md#blender-512-host-build)准备独立便携版 Blender、桌面测试库和带调度的 ARM64 库。按[生成移动场景](NATIVE.md#reproduce-the-small-mobile-inputs)准备测试工程。以下命令从仓库根目录运行。将 $studio 设为本机 DevEco Studio 的根目录。输出放在仓库和云同步之外的私有位置。

```powershell
python tools/harmony.py --studio "$studio" --lib ../arm-host/libmc_cycles.so --out ../app
```

Hvigor checks the entire generated project path. For a non-ASCII checkout or destination, add `--project "$project"` with a separate new absolute directory whose components use ASCII letters, digits, spaces or the characters `_.-()@`. The SDK project and logs remain in that directory, and --out receives the normalized unsigned HAP. Without --project the two share --out. The input source and library may reside in a Unicode path.

鸿蒙构建工具会校验生成的工程路径。输出路径含中文时，另加 `--project "$project"`，指定独立的新工程目录，完整路径的文件夹名限英文字母、数字、空格及 `_.-()@`。SDK 工程及日志留在该目录，--out 接收归一化的无签名包。未指定 --project 时两者都使用 --out。源码及动态库可以放在中文目录。

Use the printed MaleoonCycles-unsigned.hap. The build preserves the SDK output and writes a second unsigned package with normalized ZIP timestamps. Every member is rechecked. Rebuild after any source change. Do not modify signed packages.

使用脚本输出的 MaleoonCycles-unsigned.hap。原始 SDK 输出单独保留。脚本只在新生成的未签名副本上统一 ZIP 时间字段，并逐项验证内容。

The tool checks both native payloads, the distinct application identifier and its single requested permission, ohos.permission.INTERNET. It does not sign, install, authorize a device or change network settings. Follow the platform's normal development signing process for your own tablet and the generated application project. Verify that the signed HAP contains the same renderer and adapter bytes before installing it in a free test slot. No signing data belongs in this checkout.

构建工具核验两个原生库的字节、独立应用标识以及唯一申请的网络权限。需使用自己的开发环境和获授权的测试设备完成正常开发签名，核对签名包内两份动态库一致后独立安装。不要覆盖已有应用。签名、安装和授权不由脚本执行。

## Pair · 建立配对

The two machines need a trusted network route to the tablet. The tablet listens only after an explicit action in the app. Use its current unicast IPv4 address. The default port is 48261. Pass --port for a different unprivileged port. Use an isolated Python environment with the [dependencies](../README.md) and cryptography 50.0.0 on the PC. Blender uses its bundled ssl module.

```powershell
$address = Read-Host 'Tablet IPv4'
python tools/pair.py --out ../blender-host/5.1/config/maleoon --lib ../arm-host/libmc_cycles.so --ip "$address"
```

1. The output directory must be new. Files are sensitive. Transfer **only tablet.json** to the tablet over a trusted private channel. This file contains the tablet's key. The client key stays on the PC. Keep the original directory and both machines private. Never distribute the paired Blender folder. The issuer key stays in memory during generation.
2. On the tablet open **Maleoon Cycles → 连接 Blender**, select the matching tablet.json and keep the app available to the OS. One session lasts up to 30 minutes. Tap **停止接收** to stop. The app can be suspended by the OS. It does not claim a background exemption.
3. Open the portable Blender, load ../mobile/stage.blend, select **Cycles → Device → Maleoon GPU (HarmonyOS)** and press **F12**. Alternatively select **Preferences → System → Cycles Render Devices → Maleoon**, enable the paired entry, then select **GPU Compute** in the scene. The checkbox indicates configuration only. Verify the image in Render Result → Combined and the fresh route in MC_STATS. Change a mesh and repeat. A saved scene using GPU Compute depends on the active preferences.
4. A different address, new library, expired pair or lost key requires new pairing files on both sides. Stop the old listener first. Credentials are valid for seven days by default, adjustable with --days from 1 to 30. No runtime secrets are bundled in the HAP.

两机需在能互访的可信网络内。输入平板当前 IPv4 地址，默认端口 48261。电脑端使用独立 Python 环境及 cryptography 50.0.0。Blender 使用自带的 ssl。

1. 输出目录必须是新目录。**只把 tablet.json 安全送到平板**。它含平板私钥，电脑私钥留在电脑。配对目录、便携版副本、配置和测试回执都不可公开。
2. 在平板选择「连接 Blender」并打开配对文件。只在明确开启后监听指定地址，每次最多 30 分钟，可点击「停止接收」。系统挂起应用会导致中断，未申请后台常驻特权。
3. 打开独立便携版，加载 stage.blend 或支持范围内的工程，选择「Cycles → 设备 → Maleoon GPU (HarmonyOS)」，按 F12。也可以在「偏好设置 → 系统 → Cycles 渲染设备」选择 Maleoon，勾选已配对项，再在场景中选择「GPU 计算」。勾选状态只说明已配置。检查渲染结果的 Combined 通道，再改动模型重渲。每帧自动送出当前求值后的几何、相机、灯光和材质，无需手动搬运文件。
4. 默认配对有效期 7 天。地址或库版本改变、过期或密钥丢失时，停止旧监听后重新生成并更换两端的配对文件。配对目录可用 MC_PAIR_DIR 指定为其他私有绝对路径。请勿同时设置手动交换目录 MC_APP_DIR。

### Check a scene locally · 在本机检查场景

Select the tablet on a **copy** of your scene. The optional **Maleoon Film Settings** dialog in the host build applies 1–16 samples, three bounces, Box filtering and 100% scale. It resets clamping, exposure and time limits and disables denoising, adaptive sampling, compositing, sequencer, motion blur, OSL and other unsupported effects. Review [all settings](../tools/profile.py) before use. It can downsize to the largest exact integer fit within 256 × 144. Non-square pixels and sizes without an exact fit fail before any edit. It leaves geometry, lights, camera, materials and device unchanged. You can undo the preset. It never runs automatically on F12.

The host installer adds **Check Maleoon Scene** below the device selector. With either tablet selection it checks the current evaluated scene, triangle count, camera, materials, lights, render settings and mobile limits. It sends no data and does not query the device. A render validates its own evaluated dependency graph again. Objects with different render and viewport settings can still fail at render time.

先打开自己的工程副本并选择平板。进程内版可点 **Maleoon Film Settings**，在对话框中确认采样和分辨率。可选 1–16 采样，固定 3 次反弹、方框滤镜和 100% 比例，重设曝光、限幅和时间限制，关闭降噪、自适应采样、合成、序列编辑器、运动模糊、OSL 等效果。修改项见[预设源码](../tools/profile.py)。默认等比缩小到 256 × 144 以内，保留已经符合尺寸的画面。非方形像素或找不到整数尺寸时会在修改前报错。可撤销，不保存，不改几何、材质、灯光、相机及所选设备。F12 不自动调整工程。

在便携版中选择平板设备后，可点击设备下方的 **Check Maleoon Scene**。它在本机检查当前求值场景，不连接平板、不生成订单。根据具体报错修正设置后可再次检查。视口和最终渲染的修改器可能不同，F12 会再次校验。若需使用 tools/profile.py，请先选好平板。移动预设使用 16 采样并保留原分辨率，过大时需自行调整。

### Limits and failure handling · 限制与失败处理

One frame per connection. The tablet accepts one client at a time. Use at most 256 × 144, 16 samples, 6 diffuse continuations and 4096 triangles. The [scene restrictions](../README.md) still apply. The paired path uses no HDC, remote shell, shared job folder or external service. Do not combine MC_APP_DIR and pairing. MC_APP_TIMEOUT limits PC waiting to 1–3600 seconds, default 120. MC_NO_PAIR=1 disables pairing for isolated tests. The receiver times out an incomplete request after 15 seconds and a render after 120 seconds. Cancelling closes the PC connection. A submitted Vulkan command can still finish remotely. There is no automatic retry, device substitution or image cache.

每次连接只接收一帧，平板同时只接待一个客户端。最多 256 × 144、16 采样、6 次漫反射延续和 4096 个三角形，其他限制见[场景要求](../README.zh-CN.md)。电脑取消后关闭连接，已提交的 GPU 工作可能继续执行。断线、超时、库不匹配和设备错误都中止本帧，不自动重试，不换设备，不使用缓存图像。

The client verifies the certificate chain, IP address and paired certificate digest. The receiver requests a client certificate from the private issuer. The application checks its per-pair random token and build digest before accepting geometry. TLS uses version 1.2 or later. The wire sequence is MCOPEN01, MCLINK01 with token, library digest and little-endian byte count, MCREADY1 with the library digest, raw MCINPUT1, then [MCAPP001](NATIVE.md#response-format-and-tests). MCGOT001 acknowledges byte delivery only. Blender verifies the job digest, actual status, film digest, nonce, route, sample coverage, alpha and counters before writing Combined. This protocol checks software evidence. It cannot attest the physical GPU.

## Verification · 复验

The following desktop checks use only local data. The loopback harness installs a temporary desktop-only callback in the test process. Its images keep the desktop route marker. The production Maleoon path must reject them. The event test uses simulated sockets and a failed native call. Neither check certifies tablet rendering.

```powershell
& "../blender-host/blender.exe" -b --factory-startup --disable-autoexec ../mobile/stage.blend --python-exit-code 9 -P tests/preflight.py
python tests/link.py --blender ../blender-host/blender.exe --scene ../mobile/stage.blend --desktop ../desktop-lib/mc_cycles.dll
& "$studio/tools/node/node.exe" tests/receiver.cjs "$studio"
python tests/paired.py --stock "$stock/blender.exe" --installed ../blender-host/blender.exe --out ../offline
python tests/check.py --orbit --stock "$stock/blender.exe" --installed ../blender-host/blender.exe --out ../orbit
& "$stock/blender.exe" -b --factory-startup --disable-autoexec -t 4 ../offline/stage.blend --python-exit-code 9 -P tests/lighting.py -- CPU ../lighting
& "../blender-host/blender.exe" -b --factory-startup --disable-autoexec -t 4 ../offline/stage.blend --python-exit-code 9 -P tests/lighting.py -- GPU ../lighting
python tests/interop.py --studio "$studio" --blender ../blender-host/blender.exe --mobile ../offline --orbit ../orbit --desktop ../desktop-lib/mc_cycles.dll
```

The optional Orbit command creates ../orbit/orbit.blend and two desktop references for a 2,936-triangle, multi-material sculpture. See [measurements](VALIDATION.md). Orbit 单独生成含 2,936 个三角形、多材质槽的自建场景和两份桌面对照。

Run both lighting commands in order with a fresh output folder. The two runs cover 25 variants each, including 19 fully enclosed lights. 两条 lighting 命令依次使用原版 CPU 和独立安装的桌面 Vulkan，分别渲染 25 个变体。使用新输出目录。

The final command uses the mobile and Orbit desktop outputs. It runs the real Blender frame command and the unchanged Direct.ets state machine with Node TLS on loopback and a Windows Vulkan DLL. It expects three rejections and three native validation errors. It never uses a tablet or a configured pairing directory.

最后一条命令使用前面生成的小场景与 Orbit。它让 Blender 发起三次真实帧请求，用本机 Node TLS 代替鸿蒙套接字接口，接收逻辑来自原始 Direct.ets。Windows Vulkan 库产生的三幅画面都应被拒收。另三次非法输入应返回真实错误码且无画面。不会访问平板或使用已有配对。

**Only in your authorized tablet slot**, the following command sends two newly generated scenes after computing separate local controls. It tests both selection methods, compares the Combined EXR bytes with the returned film digest and measures the differences from original CPU and desktop Vulkan. Add --strict to fail on any CPU RGB error over 0.00001. This strict check is expected to fail for different sampling sequences. Do not use the CPU controls as inputs to the tablet.

上面的命令为离线测试。**仅在已获准使用平板的时段运行下条命令**。它通过两种设备选择入口发送两组全新自建场景，分别核对 EXR 像素、原版 CPU 与桌面 Vulkan。加 --strict 可在任一通道误差超过 0.00001 时返回失败。采样序列不同会导致明显误差。测试资料保留在本机。

```powershell
python tests/paired.py --stock "$stock/blender.exe" --installed ../blender-host/blender.exe --out ../hardware --pair ../blender-host/5.1/config/maleoon
```
