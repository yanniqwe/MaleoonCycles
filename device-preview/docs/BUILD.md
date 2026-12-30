# Reproduction · 构建和验证

Run from the root of this source kit on Windows x64. Use new output folders. Commands do not install an application. 在源码目录运行，使用新的输出目录。这些命令不安装应用。

## 1. CPU reference and EXR comparison · 原版 CPU 对照

Use the [official Blender 4.5.16 release](https://download.blender.org/release/Blender4.5/). The tested revision was 3f6797307da5. Use only the supplied procedural test generator for these measurements.

```powershell
python -I -B tests/test_guards.py
blender -b -t 3 --factory-startup --disable-autoexec --python-exit-code 7 -P tests/arcade.py -- scene
blender -b -t 3 --factory-startup --disable-autoexec --python-exit-code 7 -P tests/compare.py -- scene/Arcade.blend tablet.exr report
```

The third command needs the actual 32-bit RGBA EXR saved on the tablet. It writes a new CPU EXR and comparison.json, then exits 7 on a failed comparison. The tested tablet EXR fails at two pixels. The script never obtains a GPU image from the CPU result.

第三条命令要求平板实测回图。保存时选择 32 位 RGBA OpenEXR。脚本重新渲染 CPU 参考图并写入 comparison.json，超过阈值时以状态 7 退出。当前 Arcade 样本预期有两个超差像素。

## 2. Vulkan compute programs · 着色器

Use Python 3.13.15 with assertions enabled. Supply a trusted folder with matching Windows x64 shaderc and SPIRV-Tools DLLs and their dependencies. Library hashes and expected output hashes are in [the build manifest](BUILD_INPUTS.json).

```powershell
python -I -B -X utf8 ohos/shader/compile_shaders.py $VulkanBin build-shaders
```

The script compiles 27 stage entries across three profiles, validates SPIR-V, enforces separate rounding and checks the resulting kernel header and manifest. There are 14 distinct programs. The result is input to a separate Session runtime build.

使用自备的 shaderc.dll 和 SPIRV-Tools-shared.dll 及所需依赖。脚本编译三个配置的 27 个阶段项，去重后为 14 个程序，校验 SPIR-V 和内核头文件。生成的头文件仍需编入配套 Session 库。

## 3. ARM64 extension · 原生扩展

The Windows build used Python 3.13.15, Zig 0.14.1, DevEco Studio 26.0.1.450 and its OHOS Clang 15.0.4. The target uses CPython 3.11.11, AArch64 OHOS and Vulkan 1.1 or newer. Use a short local build path with adequate storage.

- `$Archives` contains [Blender source](https://download.blender.org/source/) archives blender-4.5.12.tar.xz and blender-4.5.16.tar.xz plus [Python-3.11.11.tar.xz](https://www.python.org/ftp/python/3.11.11/Python-3.11.11.tar.xz). `$Port` is the [Yiyan platform source archive](https://projects.blender.org/Yiyan/blender/archive/a60a8f6717331f7a567c6c24f72303e8e96970eb.tar.gz). See [archive hashes](../ohos/build/source-hashes.json). Repacked archives may fail verification.
- `$Ndk` is the SDK native folder with llvm and sysroot. `$Zig` is the Zig executable. `$Prefix` supplies matching dependency headers under include. `$HostLib` contains the compatible ARM64 shared libraries listed in [BUILD_INPUTS.json](BUILD_INPUTS.json). `$Config` is the target CPython _sysconfigdata Python source. Do not substitute the host Python configuration.
- The matching third-party dependency prefix, OHOS host libraries and the Cycles 5.1.2 runtime are external prerequisites. This preview does not provide a public recipe for rebuilding all three.

```powershell
python -I -B -X utf8 ohos/build_module.py --archives $Archives --port $Port --ndk $Ndk --prefix $Prefix --host-lib $HostLib --sysconfig $Config --zig $Zig --out build-device
```

The builder applies the 4.5.12 port delta to 4.5.16, checks for conflicts, generates DNA and RNA, stages the Cycles device changes and links lib_cycles.so. It creates the add-on overlay under scripts. The two host registration translation units are compile checks only.

在 Windows x64 上使用上述版本。Archives 放置三份源码包，Port 指向移植源码压缩包。Ndk 是带 llvm 和 sysroot 的 native 目录，Prefix 指向含依赖头文件的前缀，HostLib 提供宿主同版 ARM64 库，Config 使用目标 Python 的 _sysconfigdata 源文件，Zig 指向可执行文件。构建会核对源码摘要、移植差异，生成 DNA、RNA、原生扩展和脚本覆盖层。宿主注册的两个编译单元只做编译检查。完整依赖前缀、宿主和 Session 仍需另备。

## 4. Host integration · 宿主接入

A compatible host must expose the matching Blender and Python symbols. Put lib_cycles.so and the matching libstandalone51.so exporting xml_cycles51 in its ARM64 native library directory. Merge the generated scripts into the matching Blender resource archive before packing. The host must set MC51_APP_CACHE to its own writable cache directory. Use your own application identifier, local signing and a separate test installation. Do not reuse another application's signature.

宿主需导出同版 Blender 和 Python 符号，随包放入 ARM64 的 lib_cycles.so 与提供 xml_cycles51 的 libstandalone51.so。将生成的 scripts 合入宿主资源，设置 MC51_APP_CACHE 指向应用自己的可写缓存。使用自己的包名与调试签名，独立安装。缺少运行库时无法完成实机渲染。实测用应用私有目录中的工程，尚未验证系统文档选择器导入。
