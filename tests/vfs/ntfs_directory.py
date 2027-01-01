#!/usr/bin/env python3
"""Tests for the directory implementation using pyfsntfs."""

import types
import unittest

from dfvfs.lib import definitions
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import ntfs_directory
from dfvfs.vfs import ntfs_file_system

from tests import test_lib as shared_test_lib


class NTFSDirectoryTest(shared_test_lib.BaseTestCase):
    """Tests the NTFS directory."""

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["ntfs.raw"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._raw_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=test_os_path_spec
        )
        self._ntfs_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_NTFS, location="\\", parent=self._raw_path_spec
        )

        self._file_system = ntfs_file_system.NTFSFileSystem(
            self._resolver_context, self._ntfs_path_spec
        )
        self._file_system.Open()

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testInitialize(self):
        """Tests the __init__ function."""
        fsntfs_file_entry = self._file_system.GetNTFSFileEntryByPathSpec(
            self._ntfs_path_spec
        )

        directory = ntfs_directory.NTFSDirectory(
            self._file_system, self._ntfs_path_spec, fsntfs_file_entry
        )

        self.assertIsNotNone(directory)

    def testEntriesGenerator(self):
        """Tests the _EntriesGenerator function."""
        fsntfs_file_entry = self._file_system.GetNTFSFileEntryByPathSpec(
            self._ntfs_path_spec
        )

        directory = ntfs_directory.NTFSDirectory(
            self._file_system, self._ntfs_path_spec, fsntfs_file_entry
        )

        self.assertIsNotNone(directory)

        entries = list(directory.entries)
        self.assertEqual(len(entries), 14)

    def testEntriesGeneratorWithoutLocation(self):
        """Tests _EntriesGenerator on a directory without a location."""
        sub_file_entries = [
            types.SimpleNamespace(
                file_reference=(1 << 48) | 64, name=name, name_attribute_index=None
            )
            for name in ("", None, ".", "..", "file")
        ]
        fsntfs_file_entry = types.SimpleNamespace(sub_file_entries=sub_file_entries)
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_NTFS,
            mft_entry=42,
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_FAKE, location="/"
            ),
        )
        file_system = ntfs_file_system.NTFSFileSystem(context.Context(), path_spec)
        directory = ntfs_directory.NTFSDirectory(
            file_system, path_spec, fsntfs_file_entry
        )

        entries = list(directory.entries)

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].mft_entry, 64)
        self.assertIsNone(getattr(entries[0], "location", None))


if __name__ == "__main__":
    unittest.main()
