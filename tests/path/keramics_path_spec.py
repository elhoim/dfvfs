#!/usr/bin/env python3
"""Tests for the Keramics path specification implementation."""

import types
import unittest

from dfvfs.path import keramics_path_spec

from tests.path import test_lib


class KeramicsPathSpecTest(test_lib.PathSpecTestCase):
    """Tests for the Keramics path specification implementation."""

    # pylint: disable=attribute-defined-outside-init

    def testInitialize(self):
        """Tests the path specification initialization."""
        path_spec = keramics_path_spec.KeramicsPathSpec(location="/test", parent=None)

        self.assertIsNotNone(path_spec)
        self.assertTrue(path_spec.IsFileSystem())

        with self.assertRaises(ValueError):
            keramics_path_spec.KeramicsPathSpec(parent=None)

        with self.assertRaises(ValueError):
            keramics_path_spec.KeramicsPathSpec(bogus="BOGUS", parent=None)

    def testComparable(self):
        """Tests the path specification comparable property."""
        path_spec = keramics_path_spec.KeramicsPathSpec(location="/test", parent=None)

        self.assertIsNotNone(path_spec)
        self.assertTrue(path_spec.IsFileSystem())

        expected_comparable = "\n".join(["type: KERAMICS, location: /test", ""])

        self.assertEqual(path_spec.comparable, expected_comparable)

        # Empty data_stream normalizes to None in GetOwnComparableKey.
        empty_stream_spec = keramics_path_spec.KeramicsPathSpec(
            data_stream="", location="/test", parent=None
        )
        self.assertEqual(path_spec, empty_stream_spec)
        self.assertEqual(hash(path_spec), hash(empty_stream_spec))

    def testComparableWithDataStream(self):
        """Tests the comparable property with a data stream."""
        path_spec = keramics_path_spec.KeramicsPathSpec(
            data_stream="stream", location="/file"
        )
        self.assertEqual(
            path_spec.comparable,
            "type: KERAMICS, location: /file, data stream: stream\n",
        )

    def testGetRootLocationString(self):
        """Tests the GetRootLocationString function."""

        class _Location:
            """Location without a to_string function."""

            # pylint: disable=invalid-name

            def __init__(self, path, name):
                """Initializes a location."""
                self.name = name
                self.path = path

            def __str__(self):
                """Retrieves the string representation."""
                return self.name

            def new_with_parent(self, path):
                """Creates a location with the path."""
                return _Location(path, "root")

        # A path of which the parent is itself, without being the root.
        path = types.SimpleNamespace(is_root=lambda: False)
        path.new_with_parent_directory = lambda: path

        location = _Location(path, "location")
        self.assertEqual(
            keramics_path_spec.KeramicsPathSpec.GetRootLocationString(location), "root"
        )

        # A path that fails to provide its parent.
        def _RaiseRuntimeError():
            """Raises a RuntimeError."""
            raise RuntimeError("damaged")

        path = types.SimpleNamespace(
            is_root=lambda: False, new_with_parent_directory=_RaiseRuntimeError
        )
        location = _Location(path, "location")
        self.assertEqual(
            keramics_path_spec.KeramicsPathSpec.GetRootLocationString(location),
            "location",
        )

        location.to_string = lambda: "string"
        self.assertEqual(
            keramics_path_spec.KeramicsPathSpec.GetRootLocationString(location),
            "string",
        )


if __name__ == "__main__":
    unittest.main()
