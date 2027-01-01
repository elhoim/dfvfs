#!/usr/bin/env python3
"""Tests for the file-like object implementation using pyvsapm."""

import os
import unittest

from dfvfs.file_io import apm_file_io
from dfvfs.file_io import fake_file_io
from dfvfs.file_io import hfs_file_io
from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.path import fake_path_spec
from dfvfs.resolver import resolver

from tests.file_io import test_lib


class APMImageFileTest(test_lib.HFSImageFileTestCase):
    """Tests the Apple Partition Map (APM) file-like object."""

    # pylint: disable=protected-access

    _IDENTIFIER_ANOTHER_FILE = 22
    _IDENTIFIER_PASSWORDS_TXT = 21

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        super().setUp()
        test_path = self._GetTestFilePath(["apm.dmg"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        test_modi_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_MODI, parent=test_os_path_spec
        )
        self._apm_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, entry_index=0, parent=test_modi_path_spec
        )

    def testOpenCloseIdentifier(self):
        """Test the open and close functionality using an identifier."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_HFS,
            identifier=self._IDENTIFIER_PASSWORDS_TXT,
            parent=self._apm_path_spec,
        )
        file_object = hfs_file_io.HFSFile(self._resolver_context, path_spec)

        self._TestOpenCloseIdentifier(file_object)

    def testOpenCloseLocation(self):
        """Test the open and close functionality using a location."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_HFS,
            identifier=self._IDENTIFIER_PASSWORDS_TXT,
            location="/passwords.txt",
            parent=self._apm_path_spec,
        )
        file_object = hfs_file_io.HFSFile(self._resolver_context, path_spec)

        self._TestOpenCloseLocation(file_object)

        # Try open with a path specification that has no parent.
        path_spec.parent = None
        file_object = hfs_file_io.HFSFile(self._resolver_context, path_spec)

        with self.assertRaises(errors.PathSpecError):
            self._TestOpenCloseLocation(file_object)

    def testSeek(self):
        """Test the seek functionality."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_HFS,
            identifier=self._IDENTIFIER_ANOTHER_FILE,
            location="/a_directory/another_file",
            parent=self._apm_path_spec,
        )
        file_object = hfs_file_io.HFSFile(self._resolver_context, path_spec)

        self._TestSeek(file_object)

    def testRead(self):
        """Test the read functionality."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_HFS,
            identifier=self._IDENTIFIER_PASSWORDS_TXT,
            location="/passwords.txt",
            parent=self._apm_path_spec,
        )
        file_object = hfs_file_io.HFSFile(self._resolver_context, path_spec)

        self._TestRead(file_object)

    def testAPMFileDirectAndErrors(self):
        """Tests APMFile directly including seek, read, and error paths."""
        # Missing entry index raises PathSpecError.
        root_apm_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM,
            location="/",
            parent=self._apm_path_spec.parent,
        )
        with self.assertRaises(errors.PathSpecError):
            apm_file_io.APMFile(self._resolver_context, root_apm_path_spec).Open()

        # Out-of-bounds entry index raises PathSpecError.
        out_of_bounds_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM,
            entry_index=99,
            parent=self._apm_path_spec.parent,
        )
        with self.assertRaises(errors.PathSpecError):
            apm_file_io.APMFile(self._resolver_context, out_of_bounds_path_spec).Open()

        apm_file = apm_file_io.APMFile(self._resolver_context, self._apm_path_spec)
        with self.assertRaises(OSError):
            apm_file.read()
        with self.assertRaises(OSError):
            apm_file.seek(0)
        with self.assertRaises(OSError):
            apm_file.get_offset()
        with self.assertRaises(OSError):
            apm_file.get_size()

        apm_file.Open()
        try:
            size = apm_file.get_size()
            self.assertGreater(size, 0)
            self.assertEqual(apm_file.get_offset(), 0)

            apm_file.seek(16, os.SEEK_SET)
            apm_file.seek(4, os.SEEK_CUR)
            self.assertEqual(apm_file.get_offset(), 20)
            apm_file.seek(-4, os.SEEK_END)
            self.assertEqual(len(apm_file.read()), 4)
            self.assertEqual(apm_file.read(4), b"")

            with self.assertRaises(OSError):
                apm_file.seek(0, 99)
            with self.assertRaises(OSError):
                apm_file.seek(-1, os.SEEK_SET)

            # Negative read size clamps to the partition boundary.
            apm_file.seek(-4, os.SEEK_END)
            self.assertEqual(len(apm_file.read(-1)), 4)

            # Corrupt internal state checks.
            apm_file._current_offset = -1
            with self.assertRaises(OSError):
                apm_file.read(1)
            with self.assertRaises(OSError):
                apm_file.seek(0)
            apm_file._current_offset = 0
            apm_file._range_size = -1
            with self.assertRaises(OSError):
                apm_file.read(1)
        finally:
            apm_file.close()

    def testPartitionBeyondEndOfParent(self):
        """Tests that a partition is limited to the size of the parent."""
        path_spec = self._apm_path_spec
        # The file system cache holds weak references, keep one during the test.
        file_system = resolver.Resolver.OpenFileSystem(
            path_spec, resolver_context=self._resolver_context
        )
        # A parent that ends 100 bytes after the start of the partition.
        parent_file_object = fake_file_io.FakeFile(
            self._resolver_context,
            fake_path_spec.FakePathSpec(location="/parent"),
            b"\x00" * (32768 + 100),
        )
        parent_file_object.Open()

        original_function = resolver.Resolver.__dict__["OpenFileObject"]
        resolver.Resolver.OpenFileObject = classmethod(
            lambda _cls, _path_spec, resolver_context=None: parent_file_object
        )
        try:
            file_object = apm_file_io.APMFile(self._resolver_context, path_spec)
            file_object.Open()
        finally:
            resolver.Resolver.OpenFileObject = original_function

        self.assertEqual(file_system.GetAPMVolume().number_of_partitions, 2)
        self.assertEqual(file_object.get_size(), 100)
        self.assertEqual(file_object.read(), b"\x00" * 100)


if __name__ == "__main__":
    unittest.main()
