# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage headers for the standalone Cycles subset from three upstream source releases."""
import argparse
from pathlib import Path
import re
import shutil


def read(path):
    return path.read_text(encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("oiio", "tbb", "fmt", "out"):
        p.add_argument("--"+key, required=True, type=Path)
    a = p.parse_args()
    oi, tbb, fmt, out = (path.resolve() for path in (a.oiio, a.tbb, a.fmt, a.out))
    for root in (oi, tbb, fmt, Path(__file__).resolve().parents[1]):
        if root == out or root in out.parents:
            p.error("Use a new directory outside all source trees")
    release = (3, 1, 7, 0)
    expected = ".".join(map(str, release))
    if f'OpenImageIO_VERSION "{expected}"' not in read(oi/"CMakeLists.txt"):
        p.error("Use OpenImageIO 3.1.7 (tweak 0)")
    versions = read(tbb/"include/oneapi/tbb/version.h")
    for name, value in zip(("MAJOR", "MINOR", "PATCH"), (2022, 3, 0)):
        if not re.search(rf"(?m)^#define TBB_VERSION_{name}\s+{value}$", versions):
            p.error("Use oneTBB 2022.3.0")
    if not re.search(r"(?m)^#define FMT_VERSION\s+120100$", read(fmt/"include/fmt/base.h")):
        p.error("Use fmt 12.1.0")

    # Header-only configuration. These declarations do not describe a linked
    # OpenImageIO or Imath runtime. No image file operations cross this ABI.
    src = oi/"src/include/OpenImageIO"
    version = read(src/"oiioversion.h.in")
    values = dict(PROJECT_VERSION_MAJOR=release[0], PROJECT_VERSION_MINOR=release[1],
                  PROJECT_VERSION_PATCH=release[2], PROJECT_VERSION_TWEAK=release[3],
                  PROJECT_VERSION_RELEASE_TYPE="",
                  PROJ_NAMESPACE="OpenImageIO", PROJ_VERSION_NAMESPACE="v3_1",
                  Imath_VERSION_MAJOR=3, Imath_VERSION_MINOR=2, CMAKE_CXX_STANDARD=17)
    for name, value in values.items():
        token = f"@{name}@"
        if token not in version:
            p.error(f"Missing OpenImageIO template variable {name}")
        version = version.replace(token, str(value))
    version = version.replace("#cmakedefine01 OIIO_TBB", "#define OIIO_TBB 1")
    if re.search(r"@\w+@|#cmakedefine", version):
        p.error("Unhandled OpenImageIO configuration")
    out.mkdir(parents=True, exist_ok=False)

    def stage(source, dest):
        for path in sorted(source.rglob("*.h")):
            target = out/dest/path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)

    stage(src, "OpenImageIO")
    stage(fmt/"include/fmt", "OpenImageIO/detail/fmt")
    stage(tbb/"include/tbb", "tbb")
    stage(tbb/"include/oneapi", "oneapi")
    (out/"OpenImageIO/oiioversion.h").write_text(version, encoding="utf-8", newline="\n")
    print(out)


if __name__ == "__main__":
    main()
