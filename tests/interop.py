# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows loopback. A real desktop Vulkan response must never become a Maleoon image."""
import argparse
import ctypes as ct
from hashlib import sha256
from ipaddress import IPv4Address
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from bridge import KEYS
from bridge.application import ApplicationError, ENVELOPE, unpack_response
from bridge.link import exchange
from bridge.scene import require
from tools.pair import create


def reply(library):
    # The actual desktop ABI supplies all status codes and films. Keep its route unchanged.
    packet = sys.stdin.buffer.read(524409)
    w, h = map(int, struct.unpack_from('<ff', packet, 24))
    require(packet[:8] == b'MCINPUT1' and 1 <= w <= 256 and 1 <= h <= 144, 'bad request')
    fn = ct.CDLL(str(library)).mc_cycles_v1
    fn.argtypes = ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t
    fn.restype = ct.c_int
    out = np.full(32+w*h*4, np.nan, dtype='<f4')
    start = time.perf_counter_ns()
    rc = fn(packet, len(packet)//4, out.ctypes.data, out.size)
    elapsed = (time.perf_counter_ns()-start)//1000
    if rc:
        require(np.isnan(out).all(), 'failure wrote output')
        film = b''
    else:
        require(np.isfinite(out).all() and out[1] == 0 and np.all(out[35::4] == 1), 'expected desktop GPU')
        film = out.tobytes()
    head = ENVELOPE.pack(b'MCAPP001', rc, len(film)//4, 1, 0, sha256(library.read_bytes()).digest(),
                         sha256(packet).digest(), sha256(film).digest() if film else bytes(32), elapsed)
    sys.stdout.buffer.write(head+film)


class Engine:
    def test_break(self):
        return False

    def update_stats(self, *args):
        pass


def frames(args, folder):
    for i, name in enumerate(['stage', 'shift', 'orbit'], 1):
        src = args.orbit if i == 3 else args.mobile
        cmd = [args.blender, '-b', '--factory-startup', '--disable-autoexec', '-t', '4',
               src/(name+'.blend'), '--python-exit-code', '9', '--python-expr',
               "import bpy; bpy.context.scene.cycles.device = 'MALEOON'",
               '-o', folder/(name+'-####'), '-F', 'OPEN_EXR', '-f', '1']
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        text = p.stdout.decode('utf8', errors='replace')
        require(p.returncode != 0 and 'MC_ERROR' in text and 'MC_STATS' not in text and
                'MC_DEVICE' not in text and not list(folder.glob('*.exr')), text[-600:])
        ref = (src/(name+'.mc')).read_bytes()
        received = (folder/f'{i}.mc').read_bytes()
        require(received[:8] == ref[:8] and received[8:24] != ref[8:24] and received[24:] == ref[24:],
                'wrong evaluated scene')
        print(name, len(received), 'bytes, desktop rejected, no film')

    # Invalid sample count, subtree jump and albedo. No GPU submissions expected here.
    for i, (offset, value, code) in enumerate([(32, 17, 4), (164, 0, 6), (-16, 2, 7)], 4):
        bad = bytearray(ref)
        bad[8:24] = secrets.token_bytes(16)
        struct.pack_into('<f', bad, offset, value)
        response, pin, _ = exchange(bytes(bad), Engine(), 15)
        try:
            unpack_response(bad, response, pin, KEYS)
        except ApplicationError as exc:
            require(str(exc).endswith('status '+str(code)), str(exc))
        else:
            raise RuntimeError('accepted invalid scene')
        require(len(response) == ENVELOPE.size and (folder/f'{i}.mc').read_bytes() == bad,
                'bad error response')
        print('Native status', code, 'returned without pixels')
    deadline = time.monotonic()+5
    while True:
        lines = (folder/'events.txt').read_text('utf8').splitlines()
        if sum('已回传' in x for x in lines) == 3:
            break
        require(time.monotonic() < deadline, 'missing acknowledgements')
        time.sleep(.05)
    require(sum('非平板 GPU' in x for x in lines) == 3, 'wrong route handling')
    require([int(s.split()[2]) for s in lines if s.startswith('native ')] == [0, 0, 0, 4, 6, 7],
            'wrong native results')


def run(args, root):
    ip = str(IPv4Address(0x7f000001))
    with socket.socket() as listener:
        listener.bind((ip, 0))
        port = listener.getsockname()[1]
    pair = root/'pair'
    create(pair, ip, port, sha256(args.desktop.read_bytes()).digest())
    env = {k: v for k, v in os.environ.items() if not k.startswith('MC_')}
    env.update(MC_PAIR_DIR=str(pair), MC_APP_TIMEOUT='15')
    with patch.dict(os.environ, env, clear=True):
        cmd = [args.studio/'tools/node/node.exe', HERE/'interop.cjs',
               args.studio/'sdk/default/openharmony', sys.executable, root, args.desktop.resolve()]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic()+15
            while not (root/'ready').is_file():
                require(proc.poll() is None and time.monotonic() < deadline, 'receiver startup failed')
                time.sleep(.05)
            frames(args, root)
        finally:
            try:
                proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        require(proc.returncode == 0, 'receiver did not stop cleanly')
        print('PASS local TLS, unchanged ArkTS state machine, desktop GPU refusal and native errors')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--reply':
        reply(Path(sys.argv[2]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for key in ('blender', 'studio', 'desktop', 'mobile', 'orbit'):
            parser.add_argument('--'+key, type=Path, required=True)
        with tempfile.TemporaryDirectory() as folder:
            run(parser.parse_args(), Path(folder))
