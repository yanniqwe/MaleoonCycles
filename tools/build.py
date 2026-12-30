# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the HarmonyOS worker, a Windows verification worker, or both."""
import argparse
import re
import shutil
import struct
import subprocess
from pathlib import Path

src = Path(__file__).resolve().parents[1] / "native"


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ohos", type=Path, help="OpenHarmony native SDK directory")
    parser.add_argument("--zig", help="Zig executable for the Windows x64 test worker")
    parser.add_argument("--headers", type=Path, help="Vulkan-Headers include directory")
    parser.add_argument("--reference-shadows", action="store_true",
                        help="Rebuild the earlier test kernel with known edge leaks for comparison only")
    a = parser.parse_args()
    if not (a.ohos or (a.zig and a.headers)):
        parser.error("specify --ohos or both --zig and --headers")
    out = a.out.resolve()
    if out == src.parent or src.parent in out.parents:
        parser.error("Choose a build directory outside the repository")
    out.mkdir(parents=True, exist_ok=False)
    spv = out / "trace.spv"
    defines = ["-DMC_REFERENCE_SHADOWS=1"] if a.reference_shadows else []
    # Some Windows shader tools decode file names through the system code page.
    # Pass bytes through pipes so paths with non-ASCII characters survive the build.
    code = subprocess.run(["glslc", "--target-env=vulkan1.1", "-O", "-fshader-stage=compute",
                           *defines, "-o", "-", "-"], input=(src/"trace.comp").read_bytes(),
                          stdout=subprocess.PIPE, check=True).stdout
    subprocess.run(["spirv-val", "--target-env", "vulkan1.1", "-"], input=code, check=True)
    spv.write_bytes(code)
    words = [f"0x{x:08x}" for x, in struct.iter_unpack("<I", spv.read_bytes())]
    (out / "spirv.h").write_text("static const uint32_t spirv[]={\n" +
                                 ",\n".join(words) + "};\n", encoding="ascii")
    source = src / "main.c"
    flags = ["-std=c11", "-O2", "-Wall", "-Wextra", "-I", out, source]
    if a.ohos:
        root = a.ohos.resolve()
        run(root / "llvm/bin/clang", "--target=aarch64-linux-ohos",
            f"--sysroot={root / 'sysroot'}", "-DMALEOON_ONLY", "-fPIE", "-pie",
            *flags, "-lvulkan", "-lm", "-o", out / "worker")
    if a.zig:
        headers = a.headers or root / "sysroot/usr/include"
        for folder in ("vulkan", "vk_video"):
            shutil.copytree(headers / folder, out / "include" / folder, dirs_exist_ok=True)
        symbols = sorted(set(re.findall(r"\bvk[A-Z]\w+(?=\()", source.read_text("utf-8"))))
        exports = out / "loader.def"
        exports.write_text("LIBRARY vulkan-1.dll\nEXPORTS\n" + "\n".join(symbols) + "\n")
        lib = out / "loader.lib"
        run(a.zig, "dlltool", "-m", "i386:x86-64", "-d", exports, "-l", lib)
        run(a.zig, "cc", "-s", "-target", "x86_64-windows-gnu", "-municode", "-I", out / "include",
            *flags, lib, "-o", out / "worker.exe")


if __name__ == "__main__":
    build()
