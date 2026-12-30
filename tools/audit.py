# SPDX-License-Identifier: GPL-3.0-or-later
"""Check staged blobs only. Review the diff and history separately."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ALLOW = frozenset("""
.gitignore
.gitattributes
LICENSE
LICENSES/Apache-2.0.txt
README.md
README.zh-CN.md
THIRD_PARTY.md
docs/VALIDATION.md
docs/RELEASE.md
bridge/__init__.py
bridge/scene.py
bridge/local.py
native/main.c
native/trace.comp
tests/check.py
tests/builtin.py
tests/local_frame.py
tests/protocol.py
tests/scene.py
tests/render.py
tools/build.py
harmony/adapter.c
harmony/EntryAbility.ets
harmony/Index.ets
tools/harmony.py
tools/receive.py
tests/exchange.py
tools/pair.py
tests/link.py
tests/loop_render.py
tests/paired.py
tests/receiver.cjs
tests/interop.cjs
tests/interop.py
tests/lighting.py
harmony/Direct.ets
bridge/link.py
docs/DIRECT.md
bridge/preflight.py
tests/preflight.py
tests/orbit.py
tools/headers.py
tools/install.py
tools/profile.py
tools/audit.py
cycles/overlay.py
cycles/build_device.py
cycles/builtin.py
cycles/check_core.py
cycles/check_binding.py
cycles/mc_extension.cpp
cycles/mc_python.h
cycles/mc_device.cpp
cycles/mc_job.h
cycles/library.cpp
tests/packet.py
tests/readback.py
tests/library.py
docs/NATIVE.md
docs/BUILTIN.md
bridge/application.py
bridge/host.py
cycles/host_overlay.py
cycles/mc_work.cpp
tests/switch.py
""".split())

PATTERNS = {
    "host path": r"(?i)(?:\b[a-z]:[\\/]|/(?:home|Users)/[^/ ]+|\\\\[a-z0-9_.-]+\\)",
    "local account": r"(?i)\b(?:APP[D]ATA|USER[P]ROFILE|COMPUTER[N]AME)\b",
    "credential": r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[\w]{24,}|github_pat_[a-z0-9_]{10,}|sk-[\w-]{20,}|Bearer\s+\S{15,}|AKIA[A-Z0-9]{16})",
    "network address": r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}",
    "contact": r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    "opaque data": r"[A-Za-z0-9+/=_-]{100,}",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    entries = git("ls-files", "--stage", "-z").decode().split("\0")[:-1]
    staged = {}
    for entry in entries:
        info, name = entry.split("\t", 1)
        mode, oid, stage = info.split()
        if mode != "100644" or stage != "0" or name not in ALLOW:
            raise SystemExit(f"Unexpected index entry: {name}")
        staged[name] = oid
    if set(staged) != ALLOW:
        raise SystemExit(f"Missing {ALLOW-set(staged)}")
    issues = []
    for name, oid in staged.items():
        content = git("cat-file", "blob", oid)
        if len(content) > 100000 or b"\0" in content or not content:
            issues.append((name, "file size or binary"))
            continue
        for lineno, line in enumerate(content.decode("utf-8").splitlines(), 1):
            for label, pattern in PATTERNS.items():
                if re.search(pattern, line):
                    issues.append((name, lineno, label))
    if issues:
        raise SystemExit(str(issues))
    print(f"PASS: {len(staged)} allowlisted UTF-8 blobs")


if __name__ == "__main__":
    main()
