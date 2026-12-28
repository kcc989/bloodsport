"""Fast negative cases for a checker that must reject matching but invalid runs."""
import struct
import unittest

from check import compare


class Contract(unittest.TestCase):
    def test_rejects_drift(self):
        valid = bytes(64)
        self.assertEqual(compare(valid, valid, 1, [[0, 0, 0, 0]]), 0)
        with self.assertRaisesRegex(ValueError, "packet count"):
            compare(valid, b"", 1, [])
        with self.assertRaisesRegex(ValueError, "outside"):
            compare(valid, valid, 1, [[0, 0, 1, 2]])
        with self.assertRaisesRegex(ValueError, "ink"):
            compare(valid, valid[:24] + bytes([1]) + valid[25:], 1, [])
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            compare(valid, struct.pack("<f", float("nan")) + valid[4:], 1, [])
        with self.assertRaisesRegex(ValueError, "position"):
            compare(valid, struct.pack("<f", 0.01) + valid[4:], 1, [])


if __name__ == "__main__":
    unittest.main()
