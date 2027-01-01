#!/usr/bin/env python3
"""Tests for the data range path specification implementation."""

import unittest

from dfvfs.path import data_range_path_spec

from tests.path import test_lib


class DataRangePathSpecTest(test_lib.PathSpecTestCase):
    """Tests for the data range path specification implementation."""

    def testInitialize(self):
        """Tests the path specification initialization."""
        path_spec = data_range_path_spec.DataRangePathSpec(
            range_offset=0x2000, range_size=0x1000, parent=self._path_spec
        )

        self.assertIsNotNone(path_spec)

        zero_path_spec = data_range_path_spec.DataRangePathSpec(
            range_offset=0, range_size=0, parent=self._path_spec
        )
        self.assertEqual(zero_path_spec.range_offset, 0)
        self.assertEqual(zero_path_spec.range_size, 0)

        with self.assertRaises(ValueError):
            data_range_path_spec.DataRangePathSpec(
                range_offset=0x2000, range_size=0x1000, parent=None
            )

        with self.assertRaises(ValueError):
            data_range_path_spec.DataRangePathSpec(
                range_offset=0x2000, range_size=None, parent=self._path_spec
            )

        with self.assertRaises(ValueError):
            data_range_path_spec.DataRangePathSpec(
                range_offset=None, range_size=0x1000, parent=self._path_spec
            )

        with self.assertRaises(ValueError):
            data_range_path_spec.DataRangePathSpec(
                range_offset=None,
                range_size=0x1000,
                parent=self._path_spec,
                bogus="BOGUS",
            )

    def testComparable(self):
        """Tests the path specification comparable property."""
        path_spec = data_range_path_spec.DataRangePathSpec(
            range_offset=0x2000, range_size=0x1000, parent=self._path_spec
        )

        self.assertIsNotNone(path_spec)

        zero_path_spec = data_range_path_spec.DataRangePathSpec(
            range_offset=0, range_size=0, parent=self._path_spec
        )
        self.assertEqual(zero_path_spec.range_offset, 0)
        self.assertEqual(zero_path_spec.range_size, 0)

        expected_comparable = "\n".join(
            [
                "type: TEST",
                "type: DATA_RANGE, range_offset: 0x00002000, range_size: 0x00001000",
                "",
            ]
        )

        self.assertEqual(path_spec.comparable, expected_comparable)

    def testInitializeWithInvalidRange(self):
        """Tests the initialization with a range value that is not allowed."""
        for value in (-1, True, "1"):
            with self.assertRaisesRegex(ValueError, "Invalid range offset"):
                data_range_path_spec.DataRangePathSpec(
                    parent=self._path_spec, range_offset=value, range_size=1
                )

            with self.assertRaisesRegex(ValueError, "Invalid range size"):
                data_range_path_spec.DataRangePathSpec(
                    parent=self._path_spec, range_offset=1, range_size=value
                )


if __name__ == "__main__":
    unittest.main()
