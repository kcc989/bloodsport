"""Fast negative cases for a checker that must reject matching but invalid runs."""
import struct
import unittest
from functools import partial

from check import compare


class Contract(unittest.TestCase):
    def test_rejects_drift(self):
        triangle = partial(compare, indexed=False)
        valid = bytes(64)
        self.assertEqual(triangle(valid, valid, 1, [[0, 0, 0, 0]]), 0)
        with self.assertRaisesRegex(ValueError, "packet count"):
            triangle(valid, b"", 1, [])
        with self.assertRaisesRegex(ValueError, "outside"):
            triangle(valid, valid, 1, [[0, 0, 1, 2]])
        with self.assertRaisesRegex(ValueError, "record bytes"):
            triangle(valid, valid[:24] + bytes([1]) + valid[25:], 1, [])
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            triangle(valid, struct.pack("<f", float("nan")) + valid[4:], 1, [])
        with self.assertRaisesRegex(ValueError, "packet disagreement"):
            triangle(valid, struct.pack("<f", 0.01) + valid[4:], 1, [])

    def test_indexed(self):
        indexed = partial(compare, indexed=True)
        valid = bytearray(504)
        for start in (96, 160, 224):
            struct.pack_into("<4I", valid, start, 0, 0, 0, 24)
        self.assertEqual(indexed(valid, valid, 1, [[0, 47, 0, 0]]), 0)
        with self.assertRaisesRegex(ValueError, "invalid sample index"):
            indexed(valid, valid, 1, [[0, 16, 0, 0]])
        for offset, value, reason in ((108, 25, "draw range"), (164, 3, "draw range"),
                                      (232, 1, "draw range"), (500, 6, "bad index"),
                                      (404, 0x7fc00000, "nonfinite")):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, reason):
                invalid = valid.copy()
                struct.pack_into("<I", invalid, offset, value)
                indexed(invalid, invalid, 1, [])


if __name__ == "__main__":
    unittest.main()
