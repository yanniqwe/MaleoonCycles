# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver a completed application response to a waiting Blender instance."""
import argparse
import os
from pathlib import Path
import re
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import KEYS
from bridge.application import ApplicationError, ENVELOPE, read, unpack_response
from bridge.scene import require


def deliver(root, library, source):
    require(root.is_absolute() and root.is_dir() and re.fullmatch("[a-f0-9]{64}", library),
            "Set MC_APP_DIR and MC_APP_LIBRARY_SHA256 as for Blender")
    data = read(source, ENVELOPE.size+4*(32+4*256*144))
    require(len(data) >= ENVELOPE.size, "Short response")
    # The filename is untrusted. Find the job by its full request digest.
    from hashlib import sha256
    source_id = ENVELOPE.unpack_from(data)[6]
    match = []
    for d in root.iterdir():
        if not re.fullmatch("[a-f0-9]{32}", d.name) or d.is_symlink() or not d.is_dir():
            continue
        request = d/"request.mc"
        if not request.is_file():
            continue
        packet = read(request, 524408)
        if sha256(packet).digest() == source_id:
            require(packet[:8] == b"MCINPUT1" and packet[8:24].hex() == d.name, "Wrong request directory")
            match.append((d, packet))
    require(len(match) == 1, "Expected one matching Blender request")
    job, packet = match[0]
    require(not (job/"receipt.json").exists(), "Conflicting receipt")
    failure = None
    try:
        unpack_response(packet, data, library, KEYS)
    except ApplicationError as exc:
        failure = exc  # Publish genuine errors too, so Blender need not time out.
    dest = root/(job.name+".mcf")
    tmp = tempfile.NamedTemporaryFile(dir=root, suffix=".part", delete=False)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.link(tmp.name, dest)  # Atomic create, never overwrite another response.
    finally:
        Path(tmp.name).unlink()
    if failure:
        raise failure
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    try:
        print(deliver(Path(os.environ.get("MC_APP_DIR", "")),
                      os.environ.get("MC_APP_LIBRARY_SHA256", ""), args.response))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
