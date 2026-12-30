# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile Cycles Device and DeviceQueue directly from a 5.1.2 source tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess as sp
import sys
import struct

from overlay import generate

here = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ["blender", "headers", "deps", "out", "shader"]:
        p.add_argument("--"+arg, type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--ohos", type=Path)
    g.add_argument("--zig", type=Path)
    p.add_argument("--library", action="store_true", help="Build the in-process C ABI")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--host", action="store_true", help="In-process Cycles work and scheduler")
    p.add_argument("--verify-python", type=Path, help="Windows CPython 3.13 root for desktop binding tests")
    a = p.parse_args()
    if a.verify_python:
        if a.ohos or a.host or a.library:
            p.error("--verify-python is a separate Windows test target")
        a.host = True
    if a.host:
        a.library = True
    out = a.out.resolve()
    src = a.blender.resolve()/"intern/cycles"
    if any(directory.resolve() in (out, *out.parents) for directory in
           (a.blender, here.parent, a.headers, a.deps)):
        p.error("Keep build trees outside the repository and upstream sources")
    if not 1 <= a.jobs <= 16:
        p.error("Use 1 to 16 compiler jobs")
    out.mkdir(exist_ok=False, parents=True)
    generate(src, out)
    if a.ohos:
        ndk = a.ohos.resolve()
        base = ["--target=aarch64-linux-ohos", "--sysroot="+str(ndk/"sysroot"), "-DMALEOON_ONLY"]
        c = [ndk/"llvm/bin/clang.exe", *base]
        cpp = [ndk/"llvm/bin/clang++.exe", *base]
        libs = ["-static-libstdc++", "-lvulkan", "-lm", "-Wl,--gc-sections"]
        exe = "worker"
    else:
        base = ["-target", "x86_64-windows-gnu", "-DFREE_WINDOWS", "-I", a.shader/"include"]
        c = [a.zig, "cc", *base]
        cpp = [a.zig, "c++", *base]
        libs = [a.shader/"loader.lib", "-s", "-Wl,--gc-sections"]
        if not a.library:
            libs.append("-municode")
        exe = "worker.exe"
    if a.library:
        c.extend(["-DMC_LIBRARY", "-fvisibility=hidden"])
        cpp.append("-DMC_LIBRARY")
        libs.append("-shared")
        if a.ohos:
            c.append("-fPIC")
            cpp.append("-fPIC")
            script = out/"exports.map"
            script.write_text("{ global: mc_cycles_v1; local: *; };\n")
            libs += ["-Wl,--version-script="+str(script), "-Wl,-z,defs", "-Wl,-soname,libmc_cycles.so", "-s"]
            exe = "libmc_cycles.so"
        else:
            exe = "mc_cycles.dll"
    inc = [out, src, a.deps]
    for prefix in (a.blender, a.headers):
        inc.extend(prefix/k for k in ("intern/atomic", "intern/atomic/intern",
                                      "intern/guardedalloc", "intern/libc_compat",
                                      "source/blender/blenlib", "source/blender/imbuf",
                                      "extern", "extern/libc_compat", "extern/fast_float"))
    flags = ["-std=c++20", "-DNDEBUG", "-DFMT_HEADER_ONLY", "-DCCL_NAMESPACE_BEGIN=namespace ccl {",
             "-DCCL_NAMESPACE_END=}", "-DCCL_NAMESPACE=::ccl", "-Wno-deprecated-declarations",
             "-ffunction-sections", "-fdata-sections", "-fvisibility=hidden", "-fexceptions",
             *["-I"+str(d) for d in inc]]
    # Upstream logging embeds __FILE__ even in stripped release binaries.
    for path, label in ((out, "generated"), (src, "cycles"), (here.parent, "mc"),
                        (a.deps.resolve(), "dependencies"), (a.shader.resolve(), "shader")):
        for prefix in sorted({str(path), path.as_posix()}):
            mapping = f"-ffile-prefix-map={prefix}={label}"
            flags.append(mapping)
            c.append(mapping)
    if a.ohos:
        flags.extend(["-include", "arm_neon.h"])
    files = ["device/device", "device/queue", "device/memory", "device/kernel",
             "util/aligned_malloc", "util/guarded_allocator", "util/thread", "util/log", "util/time", "util/string", "util/profiling",
             "mc_device", "vulkan"]
    if a.library:
        files.append("library")

    if a.host:
        from host_overlay import generate_host
        generate_host(src, out, mobile=bool(a.ohos or a.verify_python))
        flags.append("-I"+str(here))
        if not a.ohos:
            exe = "mc_host.dll"
        files.extend(["session/buffers", "integrator/path_trace_work", "integrator/render_scheduler",
                      "integrator/adaptive_sampling", "mc_work"])
        if a.verify_python:
            exe = "_mc_verify.pyd"
            files.append("mc_extension")
            flags.extend(["-DMC_EXTENSION", "-DPy_LIMITED_API=0x030B0000", "-I"+str(a.verify_python/"include")])
            libs.append(a.verify_python/"libs/python3.lib")

    def run(cmd, name):
        log = out/(name+".log")
        result = sp.run([str(arg) for arg in cmd], stdout=sp.PIPE, stderr=sp.STDOUT,
                        creationflags=getattr(sp, "CREATE_NO_WINDOW", 0) |
                        getattr(sp, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        log.write_bytes(result.stdout)
        if result.returncode:
            errors = [line for line in result.stdout.decode(errors="replace").splitlines()
                      if "error:" in line or "undefined" in line]
            why = errors[0] if errors else result.stdout.decode(errors="replace")
            print(name, why[:320], flush=True)
            return False
        return True

    def obj(name):
        return out/(name.replace("/", "_")+".o")

    def compile_one(name):
        if name == "vulkan":
            cmd = [*c, "-std=c11", "-DMC_CYCLES", "-I", here, "-I", a.shader,
                   out/"dispatch.c" if a.host else here.parent/"native/main.c"]
        else:
            source = next(f for d in (out, here, src) if (f := d/(name+".cpp")).exists())
            cmd = [*cpp, *flags, source]
        return run([*cmd, "-O2", "-c", "-o", obj(name)], obj(name).stem)
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        results = list(pool.map(compile_one, files))
    if not all(results):
        sys.exit(1)
    if not run([*cpp, *map(obj, files), *libs, "-o", out/exe], "link"):
        sys.exit(1)
    if (a.host or a.library) and a.zig:
        # Zig 0.14 embeds the current time even for stripped DLLs. Normalize
        # just that field on the unsigned PE32+ file created by this build.
        image = (out/exe).read_bytes()
        pe, = struct.unpack_from("<I", image, 60)
        if (image[:2] != b"MZ" or pe < 64 or image[pe:pe+4] != b"PE\0\0" or
                struct.unpack_from("<H", image, pe+24)[0] != 0x20b or
                image[pe+24+64:pe+24+68] != bytes(4) or
                image[pe+24+144:pe+24+152] != bytes(8)):
            sys.exit("Expected a new unsigned x64 DLL without a PE checksum")
        with (out/exe).open("r+b") as stream:
            stream.seek(pe+8)
            stream.write(bytes(4))
    print(out/exe)


if __name__ == "__main__":
    main()
