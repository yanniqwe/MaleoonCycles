# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a separate, unsigned ARM64 app. No credentials, network, device or signing steps."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import struct
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/"harmony"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def stable_package(hap, destination):
    """Normalize only ZIP dates on a copy of this build's unsigned Hvigor output."""
    buf = bytearray(hap.read_bytes())
    with zipfile.ZipFile(hap) as z:
        contents = {i.filename: z.read(i) for i in z.infolist()}
        offset = z.start_dir
        for entry in z.infolist():
            local = entry.header_offset
            if (buf[local:local+4] != b"PK\x03\x04" or buf[offset:offset+4] != b"PK\x01\x02"
                    or struct.unpack_from("<I", buf, offset+42)[0] != local):
                raise ValueError("Unexpected Hvigor ZIP layout")
            name, extra, comment = struct.unpack_from("<HHH", buf, offset+28)
            # DOS epoch, midnight on the first day of 1980.
            struct.pack_into("<HH", buf, local+10, 0, 33)
            struct.pack_into("<HH", buf, offset+12, 0, 33)
            offset += 46+name+extra+comment
        if buf[offset:offset+4] != b"PK\x05\x06":
            raise ValueError("Expected a small single-volume HAP")
    with destination.open("xb") as f:
        f.write(buf)
    with zipfile.ZipFile(destination) as z:
        if contents != {i.filename: z.read(i) for i in z.infolist()}:
            raise ValueError("Package contents changed")
    return destination


def project(out, library, adapter):
    def write(path, content):
        p = out/path
        p.parent.mkdir(exist_ok=True, parents=True)
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, indent=2)
        p.write_text(content+"\n", encoding="utf-8")

    version = "1.0.0"  # Hvigor module metadata requires a nonzero major.
    model = "5.0.5"
    app = "AppScope/"
    mod = "entry/src/main/"
    write("oh-package.json5", dict(modelVersion=model, name="maleooncycles", version=version, dependencies={}))
    write("hvigor/hvigor-config.json5", dict(modelVersion=model, dependencies={}))
    for folder, task in (("", "appTasks"), ("entry/", "hapTasks")):
        write(folder+"hvigorfile.ts", f"import {{ {task} }} from '@ohos/hvigor-ohos-plugin';\n"
              f"export default {{ system: {task}, plugins: [] }};")
    product = dict(name="default", compatibleSdkVersion="6.0.0(20)", targetSdkVersion="26.0.1", runtimeOS="HarmonyOS")
    write("build-profile.json5", dict(app=dict(products=[product], buildModeSet=[dict(name="release")]),
          modules=[dict(name="entry", srcPath="./entry", targets=[dict(name="default", applyToProducts=["default"])])]))
    write("entry/build-profile.json5", dict(apiType="stageMode",
          buildOption=dict(nativeLib=dict(debugSymbol=dict(strip=False))), targets=[dict(name="default")]))
    write(app+"app.json5", dict(app=dict(bundleName="org.maleooncycles.viewer", vendor="Independent",
          versionCode=10002, versionName="0.2.0", icon="$media:mark", label="$string:app_name")))
    write(app+"resources/base/element/string.json", dict(string=[dict(name="app_name", value="Maleoon Cycles")]))
    write(app+"resources/base/media/mark.svg",
          '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">'
          '<rect width="128" height="128" fill="#101F31"/>'
          '<path fill="#76DDD0" d="M22 90V38L64 65L106 38V90H90V67L64 84L38 67V90Z"/></svg>')
    write(mod+"resources/base/element/color.json", dict(color=[dict(name="background", value="#101F31")]))
    write(mod+"module.json5", dict(module=dict(name="entry", type="entry", mainElement="EntryAbility",
          deviceTypes=["tablet"], deliveryWithInstall=True, installationFree=False, pages="$profile:main_pages",
          requestPermissions=[dict(name="ohos.permission.INTERNET")],
          abilities=[dict(name="EntryAbility", srcEntry="./ets/entryability/EntryAbility.ets",
          icon="$media:mark", label="$string:app_name", exported=True,
          startWindowIcon="$media:mark", startWindowBackground="$color:background",
          skills=[dict(entities=["entity.system.home"], actions=["ohos.want.action.home"])])])))
    write(mod+"resources/base/profile/main_pages.json", dict(src=["pages/Index"]))
    write(mod+"ets/entryability/EntryAbility.ets", (SRC/"EntryAbility.ets").read_text("utf-8"))
    write(mod+"ets/pages/Index.ets", (SRC/"Index.ets").read_text("utf-8"))
    write(mod+"ets/pages/Direct.ets", (SRC/"Direct.ets").read_text("utf-8"))
    write(mod+"ets/pages/Build.ets", f"export const LIBRARY_ID: string = '{digest(library.read_bytes())}';")
    write("entry/oh-package.json5", dict(name="entry", version=version,
          dependencies={"libmc_app.so": "file:./src/main/cpp/types/libmc_app"}))
    for d in (mod+"cpp/types/libmc_app/", "entry/oh_modules/libmc_app.so/"):
        write(d+"oh-package.json5", dict(name="libmc_app.so", version=version, types="./index.d.ts"))
        write(d+"index.d.ts", "export const render: (request: ArrayBuffer) => Promise<ArrayBuffer>;")
    dest = out/"entry/libs/arm64-v8a"
    dest.mkdir(exist_ok=False, parents=True)
    for f in [library, adapter]:
        shutil.copyfile(f, dest/f.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("studio", "lib", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--project", type=Path,
                        help="Optional separate new project directory with an Hvigor-compatible path")
    args = parser.parse_args()
    destination, studio, library = args.out.resolve(), args.studio.resolve(), args.lib.resolve()
    out = args.project.resolve() if args.project else destination
    for folder in {out, destination}:
        if folder.exists() or any(p in (folder, *folder.parents) for p in (ROOT, studio, library.parent)):
            parser.error("Use a new directory outside the source, SDK and library trees")
    if out in destination.parents or destination in out.parents:
        parser.error("Keep the project and output directories separate")
    if any(not re.fullmatch(r"[A-Za-z0-9_.() @-]+", part) for part in out.parts[1:]):
        parser.error("Hvigor requires a compatible project path. Set --project to a new directory "
                     "using ASCII letters, numbers, spaces or _.-()@ in all folder names")
    raw = library.read_bytes()
    if (library.name != "libmc_cycles.so" or raw[:5] != b"\x7fELF\x02" or raw[18:20] != b"\xb7\x00"
            or any(s not in raw for s in (b"mc_cycles_v1", b"libvulkan.so", b"NO_MALEOON"))
            or b"libneural_network" in raw):
        parser.error("Supply the ARM64 Maleoon-only library built from this checkout")
    out.mkdir(parents=True, exist_ok=False)
    ndk = studio/"sdk/default/openharmony/native"
    tools = studio/"tools"
    env = os.environ.copy()
    env.update(DEVECO_SDK_HOME=str(studio/"sdk"), JAVA_HOME=str(studio/"jbr"),
               OHOS_SDK_HOME=str(ndk.parent), NODE_HOME=str(tools/"node"),
               PATH=os.pathsep.join([str(tools/"node"), str(studio/"jbr/bin"), str(tools/"ohpm/bin"), env["PATH"]]))
    def run(label, cmd):
        with (out/(label+".log")).open("wb") as log:
            result = subprocess.run(list(map(str, cmd)), cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise SystemExit(f"{label} failed. See {out/(label+'.log')}")
    values = ",".join(map(str, hashlib.sha256(raw).digest()))
    (out/"library_id.h").write_text("static const unsigned char mc_library_id[32]={"+values+"};\n")
    adapter = out/"libmc_app.so"
    run("native", [ndk/"llvm/bin/clang.exe", "--target=aarch64-linux-ohos", "--sysroot="+str(ndk/"sysroot"),
                   "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-O2", "-fPIC", "-shared", "-s",
                   "-I", out, SRC/"adapter.c", "-L", library.parent, "-lmc_cycles", "-lace_napi.z", "-lohcrypto",
                   "-Wl,-z,defs", "-Wl,-soname,libmc_app.so", "-o", adapter])
    project(out, library, adapter)
    run("assemble", [tools/"node/node.exe", tools/"hvigor/bin/hvigorw.js", "--mode", "module",
                     "-p", "product=default", "-p", "module=entry@default", "-p", "buildMode=release",
                     "assembleHap", "--no-daemon", "--offline"])
    hap, = (out/"entry/build").rglob("*-unsigned.hap")
    with zipfile.ZipFile(hap) as z:
        module = json.loads(z.read("module.json"))
        if (module["app"]["bundleName"] != "org.maleooncycles.viewer" or
                [p["name"] for p in module["module"].get("requestPermissions", [])] != ["ohos.permission.INTERNET"]
                or len(z.namelist()) != len(set(z.namelist()))):
            raise ValueError("Unexpected application identity, permissions or duplicate entries")
        names = [n for n in z.namelist() if n.endswith(".so")]
        if sorted(names) != ["libs/arm64-v8a/libmc_app.so", "libs/arm64-v8a/libmc_cycles.so"]:
            raise ValueError("Unexpected native payload")
        for f in [library, adapter]:
            if z.read("libs/arm64-v8a/"+f.name) != f.read_bytes():
                raise ValueError(f"Native payload changed: {f.name}")
    if hashlib.sha256(raw).digest() not in adapter.read_bytes():
        raise ValueError("Renderer digest missing from adapter")
    if out != destination:
        destination.mkdir(parents=True, exist_ok=False)
    result = stable_package(hap, destination/"MaleoonCycles-unsigned.hap")
    print(result)
    print("HAP SHA-256", digest(result.read_bytes()))
    print("Library SHA-256", digest(raw))


if __name__ == "__main__":
    main()
