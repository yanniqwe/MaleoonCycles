# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the Blender-facing objects and perform a relocatable link with a matching core."""
import argparse
import os
from pathlib import Path
import subprocess as sp


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "core", "ohos", "prefix", "rna", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--python-include", action="append", type=Path, required=True,
                   help="Target CPython headers. Repeat for a separate target pyconfig.h directory")
    a = p.parse_args()
    root, sdk, deps, rna, core, out = (x.resolve() for x in (
        a.source, a.ohos, a.prefix, a.rna, a.core, a.out))
    if any(x in (out, *out.parents) for x in (root, sdk, core, deps, rna, Path(__file__).resolve().parents[1])):
        p.error("Use a new output directory outside the source and dependency trees")
    cycles = root/"intern/cycles"
    blender = root/"source/blender"
    objects = sorted(core.glob("*.o"))
    if not (core/"libmc_core.so").is_file() or not objects or not (cycles/"blender/mc_python.h").is_file():
        p.error("Use the same generated source and completed check_core.py output")
    if not (rna/"RNA_prototypes.hh").is_file():
        p.error("Point --rna at the output of the matching makesrna")
    out.mkdir(parents=True, exist_ok=False)
    tools = sdk/"llvm/bin"
    suffix = ".exe" if os.name == "nt" else ""
    inc = [cycles, rna, rna/"intern", *a.python_include, deps/"include", root/"intern/atomic",
           root/"intern/atomic/intern", root/"intern/guardedalloc", root/"intern/clog", root/"extern",
           root/"extern/fast_float", root/"extern/libc_compat", blender/"python/intern"]
    inc += [blender/x for x in ("blenlib blenkernel makesrna makesdna render depsgraph imbuf gpu gpu/intern "
                               "geometry nodes windowmanager blentranslation draw blenfont animrig editors/include").split()]
    cc = [tools/("clang++"+suffix), "--target=aarch64-linux-ohos", "--sysroot="+str(sdk/"sysroot"),
          "-std=c++20", "-O1", "-ffp-contract=off", "-fno-fast-math", "-fPIC", "-fexceptions",
          "-DNDEBUG", "-DCCL_NAMESPACE_BEGIN=namespace ccl {", "-DCCL_NAMESPACE_END=}",
          "-DCCL_NAMESPACE=::ccl", "-include", "arm_neon.h", *["-I"+str(x) for x in inc]]
    cc += [f"-ffile-prefix-map={path.resolve()}=dep{i}"
           for i, path in enumerate((root, sdk, deps, rna, *a.python_include))]
    flags = getattr(sp, "CREATE_NO_WINDOW", 0) | getattr(sp, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    for name in ("device", "python"):
        obj = out/(name+".o")
        with obj.with_suffix(".log").open("wb") as log:
            sp.run([*cc, "-c", cycles/"blender"/(name+".cpp"), "-o", obj], stdout=log,
                   stderr=sp.STDOUT, check=True, creationflags=flags)
        objects.append(obj)
    partial = out/"cycles_blender.o"
    sp.run([tools/("ld.lld"+suffix), "-r", *objects, "-o", partial], check=True, creationflags=flags)
    symbols = sp.check_output([tools/("llvm-nm"+suffix), "-C", partial], creationflags=flags).decode()
    for symbol in ("mc_render_for_scene(", "blender_device_info(", "mc_cycles_v1", "mc_schedule",
                   "mc_frame(", "mc_devices(", "mc_create(", "mc_submit", "mc_probe"):
        lines = [line for line in symbols.splitlines() if symbol in line]
        if not lines or any(" U " in line for line in lines):
            raise RuntimeError("Missing or unresolved Cycles symbol: "+symbol)
    print("Relocatable ARM64 link passed. Blender and Python runtime linkage still required.")


if __name__ == "__main__":
    main()
