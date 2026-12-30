# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a loadable 4.5.16 _cycles module and add-on patch from user-provided inputs."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE / "build"
sys.path.insert(0, str(TOOLS))
from registry import registry
from overlay import emit


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archives", "port", "ndk", "prefix", "host-lib", "sysconfig", "zig", "out"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    if os.name != "nt" or not __debug__:
        parser.error("Use Windows Python with assertions enabled")
    expected = json.loads((TOOLS / "source-hashes.json").read_bytes())
    archives = dict(expected["archives"])
    archives["Python-3.11.11.tar.xz"] = "2a9920c7a0cd236de33644ed980a13cbbc21058bfdc528febb6081575ed73be3"
    sources = {}
    for name, sha in archives.items():
        path = args.port if name == "upstream-ohos.tar.gz" else args.archives / name
        if not path.is_file() or digest(path) != sha:
            parser.error("Missing or mismatched source archive " + name)
        sources[name] = path
    for path in (args.zig, args.sysconfig, args.host_lib / "libblender.so",
                 args.host_lib / "libpython3.11.so.1.0", args.ndk / "llvm/bin/clang++.exe"):
        if not path.is_file():
            parser.error("Missing input " + path.name)
    if not (args.prefix / "include").is_dir():
        parser.error("Missing dependency headers")
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    cache = out / "cache"
    cache.mkdir()
    for name, path in sources.items():
        shutil.copyfile(path, (out if path == args.port else cache) / name)
    with tarfile.open(cache / "Python-3.11.11.tar.xz", "r:xz") as archive:
        headers = [i for i in archive if i.isfile() and (
            i.name.startswith("Python-3.11.11/Include/") or i.name == "Python-3.11.11/pyconfig.h.in")]
        archive.extractall(cache, members=headers, filter="data")
    shutil.copyfile(args.sysconfig, out / "sysconf.py.txt")
    for name in ("stage", "headers", "compile", "link"):
        shutil.copyfile(TOOLS / (name + ".py"), out / (name + ".py"))
    (out / "temp").mkdir()
    env = dict(os.environ, MC_NDK=str(args.ndk), MC_PREFIX=str(args.prefix), MC_HOST_LIB=str(args.host_lib),
               TMP=str(out / "temp"), TEMP=str(out / "temp"), ZIG_LOCAL_CACHE_DIR=str(out / "zigcache"))

    def run(script, *params):
        print("Building", script, flush=True)
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", out / (script + ".py"), *params],
                       cwd=out, env=env, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)

    run("stage")
    if json.loads((out / "stage.json").read_bytes()) != expected:
        raise RuntimeError("Unexpected source merge")
    cycles = out / "blender/intern/cycles"

    def read(name):
        return (cycles / name).read_text("utf8")

    def write(name, text):
        (cycles / name).write_text(text, encoding="utf8")

    registry(read, write, True)
    key = "blender/python.cpp"
    line = "  mask |= DEVICE_MASK_CPU;"
    if read(key).count(line) != 1:
        raise RuntimeError("Unexpected Cycles Python binding")
    write(key, read(key).replace(line, "  if (type != DEVICE_MALEOON) mask |= DEVICE_MASK_CPU;"))
    device = cycles / "device/maleoon"
    device.mkdir()
    for name in ("dispatch.cpp", "extension.cpp", "session_maleoon.h"):
        shutil.copyfile(HERE / "device" / name, device / name)
    addon = out / "scripts/addons_core/cycles"
    emit(cycles / "blender/addon", addon)
    for name in ("mc_transport.py", "mc_session.py", "mc_export.py"):
        path = HERE / "addon" / name
        ast.parse(path.read_text("utf8"))
        shutil.copyfile(path, addon / name)
    startup = out / "scripts/startup/mc51_native"
    startup.mkdir(parents=True)
    shutil.copyfile(HERE / "addon/bootstrap.py", startup / "__init__.py")
    run("headers", args.zig)
    run("compile", "entry")
    run("link")
    print("Unstripped extension SHA-256", digest(out / "lib_cycles.so"))
    print("Overlay files are in scripts. This command does not build the host application or Session library.")


if __name__ == "__main__":
    main()
