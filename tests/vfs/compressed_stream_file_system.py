#!/usr/bin/env python3
"""Tests for the compressed stream file system implementation."""

import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import compressed_stream_file_system

from tests import test_lib as shared_test_lib


class CompressedStreamFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the compressed stream file system."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["syslog.bz2"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._compressed_stream_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_COMPRESSED_STREAM,
            compression_method=definitions.COMPRESSION_METHOD_BZIP2,
            parent=test_os_path_spec,
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = compressed_stream_file_system.CompressedStreamFileSystem(
            self._resolver_context, self._compressed_stream_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = compressed_stream_file_system.CompressedStreamFileSystem(
            self._resolver_context, self._compressed_stream_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        self.assertTrue(
            file_system.FileEntryExistsByPathSpec(self._compressed_stream_path_spec)
        )

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = compressed_stream_file_system.CompressedStreamFileSystem(
            self._resolver_context, self._compressed_stream_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetFileEntryByPathSpec(
            self._compressed_stream_path_spec
        )

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = compressed_stream_file_system.CompressedStreamFileSystem(
            self._resolver_context, self._compressed_stream_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    def testOpenWithIncompletePathSpec(self):
        """Tests the Open function on an incomplete path specification."""
        fake_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_cases = (
            ("parent", "without parent"),
            ("compression_method", "compression method"),
        )
        for attribute_name, expected_message in test_cases:
            path_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_COMPRESSED_STREAM,
                compression_method=definitions.COMPRESSION_METHOD_BZIP2,
                parent=fake_path_spec,
            )
            setattr(path_spec, attribute_name, None)

            file_system = compressed_stream_file_system.CompressedStreamFileSystem(
                context.Context(), path_spec
            )
            with self.assertRaisesRegex(errors.PathSpecError, expected_message):
                file_system.Open()

            self.assertFalse(file_system._is_open)


if __name__ == "__main__":
    unittest.main()
