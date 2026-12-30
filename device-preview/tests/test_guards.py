# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the Python-side safety checks without Blender or a physical device."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ohos' / 'addon'))
import mc_session as m
import mc_transport as tr


class TestGuards(unittest.TestCase):
    def frame(self, **fields):
        h = [51, 34, 0, 2, 1, 0, 111, 1, 0, 576, 0, 0, 1, 1, 1]
        for i, value in fields.items():
            h[int(i)] = value
        return struct.pack("<15f", *h) + bytes(4 * (2080 - 15)) + struct.pack("<4f", .1, .2, .3, 1)

    def test_header(self):
        _, stats = m.validate_film(self.frame(), 34, 1, 1, 1, False)
        self.assertEqual(stats["samples"], 1)
        for slot, bad in [(1, 33), (1, 35), (2, 1), (3, 3), (4, 0), (6, 0), (7, 0), (8, 1),
                          (9, 575), (12, 2), (13, 2), (14, 2), (7, float("nan"))]:
            with self.subTest(slot=slot), self.assertRaises(RuntimeError):
                m.validate_film(self.frame(**{str(slot): bad}), 34, 1, 1, 1, False)

    def test_truncation_and_nan(self):
        for raw in [self.frame()[:-4], self.frame()[:-4] + struct.pack("<f", float("nan"))]:
            with self.assertRaises(RuntimeError):
                m.validate_film(raw, 34, 1, 1, 1, False)

    def test_no_mixed_device(self):
        self.assertEqual(m.MODES, {"MALEOON": 34})
        for mode in (33, 35, 0):
            with self.assertRaisesRegex(RuntimeError, "Maleoon alone"):
                tr.submit(mode, b"", 1, 1, 1)

    def test_stale_scene(self):
        data = struct.pack("<8s6I", b"CY51XML1", 1, 1, 1, 224, 0, 0) + bytes(224)
        info = dict(width=1, height=1, spp=1, sha=hashlib.sha256(data).hexdigest())
        self.assertEqual(m.validate_input(data, info), (1, 1, 1))
        with self.assertRaisesRegex(RuntimeError, "Stale scene"):
            m.validate_input(data[:-1] + b"x", info)


if __name__ == "__main__":
    unittest.main()
