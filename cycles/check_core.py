# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-link a standalone OHOS Cycles core with the built-in device, without Blender UI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess as sp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "ohos", "prefix", "out"):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2, choices=range(1, 9))
    args = parser.parse_args()
    root, sdk, deps, out = (path.resolve() for path in (args.source, args.ohos, args.prefix, args.out))
    if any(p in (out, *out.parents) for p in (root, sdk, deps, Path(__file__).resolve().parents[1])):
        parser.error("Keep output outside the source and dependency trees")
    src = root/"intern/cycles"
    if not (src/"device/maleoon/mc_work.cpp").is_file() or (
            "MALEOON_ONLY" not in (src/"device/CMakeLists.txt").read_text("utf-8")):
        parser.error("Run builtin.py on the supported Blender source archive in mobile mode first")
    out.mkdir(parents=True, exist_ok=False)
    (out/"compat.h").write_text("typedef unsigned int uint;\n")
    folders = ("device/maleoon device integrator session device/cpu device/dummy device/multi "
               "kernel/device/cpu bvh scene graph subd util").split()
    files = [p for d in folders for p in sorted((src/d).glob("*.cpp"))
             if p.stem not in {"windows", "hiprt", "embree", "optix"}]
    files += sorted((root/"intern/sky/source").glob("*.cpp"))
    files.append(src/"device/maleoon/dispatch.c")
    bin_dir = sdk/"llvm/bin"
    cc, cpp = (bin_dir/(name+(".exe" if hasattr(sp, "CREATE_NO_WINDOW") else ""))
               for name in ("clang", "clang++"))
    target = ["--target=aarch64-linux-ohos", "--sysroot="+str(sdk/"sysroot")]
    flags = [*target, "-O1", "-DNDEBUG", "-ffp-contract=off", "-fno-fast-math", "-fPIC",
             "-fvisibility=hidden", "-DMC_CYCLES", "-DMC_LIBRARY", "-DMALEOON_ONLY",
             "-ffile-prefix-map="+str(root)+"=blender", "-ffile-prefix-map="+str(deps)+"=deps",
             "-ffile-prefix-map="+str(sdk)+"=sdk", "-ffile-prefix-map="+str(out)+"=build"]
    inc = [src, deps/"include", root/"intern/sky/include", root/"intern/mikktspace",
           root/"intern/atomic", root/"intern/atomic/intern", root/"intern/guardedalloc",
           root/"source/blender/blenlib", root/"source/blender/imbuf", root/"extern",
           root/"extern/libc_compat", root/"extern/fast_float"]
    cxx = ["-std=c++20", "-fexceptions", "-include", "arm_neon.h", "-DWITH_OCIO",
           "-DWITH_SYSTEM_PUGIXML", "-DWITH_PUGIXML", "-DCCL_NAMESPACE_BEGIN=namespace ccl {",
           "-DCCL_NAMESPACE_END=}", "-DCCL_NAMESPACE=::ccl", *["-I"+str(x) for x in inc]]
    objects = [out/("_".join(f.relative_to(root).parts)+".o") for f in files]

    def run(cmd, log):
        with log.open("wb") as output:
            result = sp.run(cmd, stdout=output, stderr=sp.STDOUT,
                            creationflags=getattr(sp, "CREATE_NO_WINDOW", 0) |
                            getattr(sp, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        if result.returncode:
            lines = log.read_text(errors="replace").splitlines()
            print(log.name, next((s for s in lines if "error:" in s), str(lines[-2:])), flush=True)
        return result.returncode == 0

    def compile_one(pair):
        file, obj = pair
        cmd = [cc, "-std=c11"] if file.suffix == ".c" else [cpp, *cxx]
        if file == src/"scene/mesh.cpp":
            cmd.extend(["-include", out/"compat.h"])
        return run([*cmd, *flags, "-c", file, "-o", obj], obj.with_suffix(".log"))

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(compile_one, zip(files, objects)))
    print("Compiled", sum(results), "of", len(results), flush=True)
    if not all(results):
        raise SystemExit(1)
    libs = "OpenImageIO OpenImageIO_Util OpenColorIO tbb pugixml zstd fmt Imath-3_2 jpeg z vulkan m"
    if not run([cpp, *target, "-shared", "-Wl,-z,defs", "-Wl,-soname,libmc_core.so",
                *objects, "-L"+str(deps/"lib"), *["-l"+lib for lib in libs.split()],
                "-o", out/"libmc_core.so"], out/"link.log"):
        raise SystemExit(1)
    print(out/"libmc_core.so")


if __name__ == "__main__":
    main()
