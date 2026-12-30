# Maleoon Cycles

[简体中文](README.zh-CN.md) · [Attribution and citation](#attribution-and-citation) · [Technical milestones](docs/MILESTONES.md#english) · [Origins and notices](THIRD_PARTY.md) · [Build alpha.1](docs/BUILTIN.md) · [Release checklist](docs/RELEASE.md)

**[v0.1.0-alpha.2 · HarmonyOS Blender device preview](device-preview/README.md)** On a MatePad Edge, we opened an editable .blend in HarmonyOS Blender 4.5.16, selected Maleoon GPU alone and pressed F12 to display the Render Result. [Measurements and limits](device-preview/docs/RESULTS.md) · [Build dependencies](device-preview/docs/BUILD.md)

**v0.1.0-alpha.1 · Experimental source preview** for developers working on single-GPU rendering with Maleoon in Blender on HarmonyOS. On Windows you can build a verification extension and render supported scenes of your own using Vulkan. There is no installable HarmonyOS Blender package or on-device result for this built-in version.

## Project contributions

This project contributes the restricted scene format and validation, Vulkan path-tracing shader and dispatch code, Cycles integration patches, build and comparison tools, and the procedural Stage, Shift and Orbit scenes. It builds on earlier backend experiments and shared validation work.

Blender, Cycles, the HarmonyOS port, Vulkan and the drivers belong to their respective upstream projects. The patches use Cycles interfaces and include upstream source fragments. We claim no invention of BVHs, ray intersection methods or path tracing. This is an independent project without endorsement from Huawei, the Blender Foundation or Khronos. New project material uses [GPL-3.0-or-later](LICENSE). Upstream portions retain [their attribution and terms](THIRD_PARTY.md).

## Attribution and citation

We welcome contributions and reuse. If your project, paper, article or product uses our code or draws on our device integration, implementation techniques or experimental results, please credit [MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles) and link to this repository in your documentation, acknowledgments or references. Identify the work you drew on and describe your own contributions separately.

When redistributing original or modified code, follow the [licenses applicable to each file](THIRD_PARTY.md). Retain copyright, license and attribution notices and identify changes as required. This citation request adds no license conditions.

Please adapt this example to the version or commit you used, or see [CITATION.cff](CITATION.cff).

> Maleoon Cycles Contributors (2026). *[MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles)* ([v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2)).

## Built-in device experiment in alpha.1

**Experimental built-in device branch.** See the [integration guide and evidence](docs/BUILTIN.md). The generator registers a local Maleoon device in a separate Blender source tree. The ARM64 Cycles cores for the 4.5.12 HarmonyOS fork and upstream 5.1.2 cross-linked successfully. Blender integration reached a relocatable link. The complete HarmonyOS application has yet to be linked, installed or tested. A separate Windows verification extension exercises both selection paths. Low-sample images show noise and fail strict stock CPU comparison.

## Earlier experiments

The previous desktop and external tablet workflows below require separate installations. Do not combine these patches. The [earlier tablet measurements](docs/VALIDATION.md) cover only those specific experiments and cannot establish built-in device support.

**Blender 5.1.2 in-process experiment.** Follow the [native build and test guide](docs/NATIVE.md). Build and install with `--host`. In Preferences → System → Cycles Render Devices choose Vulkan and enable the local GPU. Set Cycles → Device to GPU Compute. This exercises the C++ device, scheduler and buffers on Windows. HarmonyOS requires a separate authorized application on devices that prohibit shell execution.

The default build below uses a separate process. Both builds use Python for evaluated scene export and Combined output.

**[Pair the tablet and use F12](docs/DIRECT.md)**. The standalone app supports automatic transfer over a paired TLS connection and [manual file exchange](docs/NATIVE.md#application-handoff-for-restricted-devices). After pairing, enable reception in the app, choose **Maleoon GPU (HarmonyOS)**, optionally apply **Maleoon Film Settings** for the sampling and exact-aspect size limits, use **Check Maleoon Scene** for a local check and press **F12**. The unsigned build, desktop loopback and simulated receiver tests passed. On-device verification of this standalone app is pending. The device results below came from a different application with the [older shadow kernel](docs/VALIDATION.md#shadow-edges-and-light-controls). Its original status was missing and its strict CPU image check failed.

**Experimental.** Render a small static scene from Blender's **Cycles → Device** selector with a Vulkan compute path tracer. The target is a Maleoon GPU on a HarmonyOS device such as MatePad Edge. **Two fresh Blender renders returned from a signed test application on MatePad Edge.** Stage and Shift used different geometry and both selection methods. Each Combined EXR matched the returned RGBA film exactly. The tests used a restricted external queue, the earlier ARM64 Device library and background render commands. See [timings, errors and limits](docs/VALIDATION.md#blender-to-tablet-and-back). The standalone paired app, current shader and scheduled ARM build still need on-device verification.

The default worker installer patches the Python final-frame entry of a separate portable Blender. It adds two values to `scene.cycles.device` and writes the Combined pass through Blender's render API. These routes bypass the stock Cycles session. This is a custom integrator with a limited scene translator. The stock Blender binary, SVM and full Cycles kernel remain unchanged. The separate `--host` installer adds the Vulkan and Maleoon options to Cycles preferences in its own portable copy.

| Selection | Execution |
| --- | --- |
| Maleoon GPU (HarmonyOS) · `MALEOON` | Paired TLS, explicit application adapter or compatible HDC target. ARM64 accepts only Vulkan hardware reporting Maleoon |
| Vulkan GPU (local test) · `VK_LOCAL` | Windows hardware GPU, preferring a discrete GPU |
| CPU or GPU Compute | Unchanged stock Cycles path |

A missing worker, rejected scene, unavailable device, transfer error or invalid film fails the render. Neither custom route dispatches CPU or NPU tracing. The host evaluates the dependency graph, triangulates, builds a threaded BVH and handles I/O. The shader generates camera samples, traverses the tree, intersects triangles, evaluates diffuse color and lighting, traces shadow and bounce rays and accumulates linear RGBA.

## Build on Windows x64

Use **new directories outside the checkout**. Obtain a clean portable Blender ZIP, extract it, and keep it for the CPU reference. Tools are external. The versions below describe the tested environment.

| Component | Version |
| --- | --- |
| Blender portable | 5.1.2 or 5.3.1, bundled Python and NumPy |
| Host Python, NumPy | 3.13.15 and 2.5.1 for the comparison suite |
| glslc, spirv-val on PATH | shaderc 2026.5-rc1 and SPIRV-Tools 2026.5, target Vulkan 1.1 |
| Zig for Windows test worker | 0.14.1, includes cc and dlltool |
| HarmonyOS target | OpenHarmony native SDK 26.0.1 (build 130), Clang 15.0.4, API 26, Vulkan headers 1.4.309 |
| Runtime | Vulkan 1.1 compute, coherent host-visible storage, installed GPU driver. HDC from the SDK for remote use only |

Start a new PowerShell session from the repository root with Python 3.13. Use the environment setup below for the native and paired workflows too. The last three packages support pairing and TLS tests. They are unnecessary for the local-only renderer. Use a new virtual environment directory. The PATH change lasts for this shell only. For a local wheelhouse add `--no-index --find-links ../wheelhouse` to the install command. Audit the Git index from a checkout. Point `$stock` at the directory containing blender.exe and `$ndk` at the SDK directory containing llvm and sysroot. Replace the example relative paths as needed.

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

For a **desktop-only** run, replace `--ohos "$ndk"` with `--headers ../Vulkan-Headers/include` and skip the NDK assignment. Both vulkan and vk_video headers are needed. For an **ARM64-only** build omit `--zig`, skip protocol.py and use the remote check below. The build compiles native/trace.comp, validates SPIR-V and embeds the generated words in the workers. Use fresh output directories on every retry. Keep all build products, copied headers, portable installs, generated scenes and logs private.

## Render your own scene

1. Launch the new portable copy. Open the generated stage.blend or shift.blend in the results directory, or open a copy of your own file. Use **Cycles**. The optional tools/profile.py script in Blender's Text Editor applies the film and sampling settings to the current scene without saving. It leaves geometry, materials and device choice to you.
2. Use one perspective pinhole camera, a single view layer, Combined only, square pixels and 100% resolution. Use static flat-shaded meshes with one constant Diffuse BSDF per used slot, roughness zero, albedo in [0,1]. Use one point light with radius zero, shadows enabled and the default emission shader. Connect a constant Background to World Output. On desktop start at 160 × 96 and 64 samples. For the tablet select Maleoon before applying the 16-sample preset. Stay within 256 × 144 and 4096 triangles.
3. In Render Properties choose **Vulkan GPU (local test)** or configure the remote target and choose **Maleoon GPU (HarmonyOS)**. Render with F12. Check the route and counters in MC_STATS. Use the patched installation for saved custom selections. Revert to CPU before sharing a blend with stock Blender.
4. For comparison use linear 32-bit EXR. CPU references must come from the original portable executable. Remove the dedicated copy to uninstall.

**Limits.** Up to 100,000 nondegenerate triangles, 2048 per axis and 2,097,152 pixels in total, 1–1024 samples, 24-bit nonnegative seed and 0–6 diffuse continuations. The diffuse limit must cover the total. Fixed box jitter and a separate random sequence are used. World visibility is sampled at the final vertex. Use ordinary scene units, with a fixed ray bias of 0.00005. Limits are input guards, not performance guarantees.

Textures, arbitrary node graphs, instances, particles, smooth or custom normals, volumes, motion blur, depth of field, multiview, overrides, light linking, adaptive sampling, denoising, compositing, baking and rendered viewport work are unsupported. Use only the stated subset. Validation covers common violations, but uncommon Blender properties or modifiers may still affect equivalence. The evaluated render mesh is authoritative.

## Optional HarmonyOS run

Only use a trusted development device you control. HDC must already be authorized and able to run a native executable with Vulkan access under the shell account. A locked-down device may reject this. This HDC path is separate from the unsigned application build. No signing or permission bypass is provided. These instructions are unverified on hardware.

```powershell
$env:MC_HDC = (Get-Command hdc).Source
$env:MC_TARGET = Read-Host "Explicit HDC target"
python tests/check.py --stock "$stock/blender.exe" --installed ../portable/blender.exe --out ../remote-results --maleoon
```

For interactive use launch the patched Blender from that same process environment. The remote selection transfers the worker and evaluated scene including geometry, camera and colors into a random per-job directory in the device's temporary area. It retrieves one film and attempts to remove only that job's files. A disconnect may leave temporary data. Never set the variables globally or open untrusted scenes in this environment. No automatic device discovery or pairing is performed.

Original code and scene generator are offered under [GPL-3.0-or-later](LICENSE). See [third-party notices](THIRD_PARTY.md). Independent project without vendor endorsement.
