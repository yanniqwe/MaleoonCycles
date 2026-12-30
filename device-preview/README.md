# Maleoon Cycles for HarmonyOS Blender

[简体中文](README.zh-CN.md) · [Build](docs/BUILD.md) · [Measurements](docs/RESULTS.md) · [Origins](THIRD_PARTY.md) · [Attribution and citation](#attribution-and-citation) · [Technical milestones](../docs/MILESTONES.md#english)

On a physical MatePad Edge, we opened an editable .blend in HarmonyOS Blender 4.5.16, selected **Cycles → Device → Maleoon GPU**, pressed F12 and saw the Render Result window. The normal launch test used UI input through the platform debugger, with no temporary acceptance script in Blender.

This experimental source preview includes a loadable Cycles device, the add-on changes, Vulkan shader sources and a procedural scene. **A complete HarmonyOS app build from public inputs remains open.** The module requires a matching Blender host, headers and a separately built ARM64 Cycles Session runtime. No app binaries, SDKs, signing material or personal projects are distributed.

## How it works

Blender evaluates the render dependency graph. The modified Cycles add-on serializes supported scene data. Its native 4.5.16 `_cycles` extension creates the C++ Maleoon Device and submits a frame through DeviceQueue. The ARM64 Cycles 5.1.2 Session uses mode 34 for Maleoon Vulkan. The shaders contain BVH traversal, intersections, shading, shadows and bounces. The host CPU prepares the scene, submits work and writes Combined. The original host's static Cycles build flag remains off.

Device enumeration, queue counters, film dimensions and sample counts are checked. The Maleoon route rejects unavailability or mixed device results. No CPU or NPU fallback is enabled.

## Scope

- Final frames with one Combined view layer and fixed samples. Tested inputs include editable meshes, diffuse and default materials, a point light and a perspective camera. Unsaved changes affected the render and survived a save and reopen.
- Hard limits include 1920 × 1080, 256 spp, 150,000 triangles, 512 meshes and a 4 MiB scene packet. Testing did not cover every combination at those limits.
- Disable adaptive sampling, denoising, motion blur, compositing and sequencing. No support claim for viewport rendering, baking, arbitrary shader graphs or multiple devices. This preview targets the GPU only.
- Three small frames passed the 4.5.16 CPU comparison. A second project had **2 of 6,144 pixels above 1e-5**. See [measurements and limits](docs/RESULTS.md).

## Try the tests

```powershell
python -I -B tests/test_guards.py
blender -b --factory-startup --disable-autoexec --python-exit-code 7 -P tests/arcade.py -- scene
```

Use stock Blender 4.5.16. The generated `scene/Arcade.blend` starts on CPU and has no external assets. Open it in a compatible test host, select **Maleoon GPU** in Render Properties and press F12. At 96 × 64 pixels the result window can be small. Save a full-float RGBA OpenEXR for the [stock CPU check](docs/BUILD.md).

## Attribution and citation

We welcome contributions and reuse. If your project, paper, article or product uses our code or draws on our device integration, implementation techniques or experimental results, please credit [MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles) and link to this repository in your documentation, acknowledgments or references. Identify the work you drew on and describe your own contributions separately.

When redistributing original or modified code, follow the [licenses applicable to each file](THIRD_PARTY.md). Retain copyright, license and attribution notices and identify changes as required. This citation request adds no license conditions.

Please adapt this example to the version or commit you used, or see [CITATION.cff](../CITATION.cff).

> Maleoon Cycles Contributors (2026). *[MaleoonCycles](https://github.com/yanniqwe/MaleoonCycles)* ([v0.1.0-alpha.2](https://github.com/yanniqwe/MaleoonCycles/releases/tag/v0.1.0-alpha.2)).
