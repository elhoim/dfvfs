#!/usr/bin/env python3
"""Tests for the file system implementation using pyfsext."""

import types
import unittest

from dfvfs.file_io import fake_file_io
from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.path import fake_path_spec
from dfvfs.resolver import context
from dfvfs.vfs import ext_file_system

from tests import test_lib as shared_test_lib


class EXTFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the EXT file entry."""

    # pylint: disable=protected-access

    _INODE_PASSWORD_TXT = 20

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["ext2.raw"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._raw_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=test_os_path_spec
        )
        self._ext_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT, location="/", parent=self._raw_path_spec
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/passwords.txt",
            inode=self._INODE_PASSWORD_TXT,
            parent=self._raw_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/bogus.txt",
            parent=self._raw_path_spec,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        # Out-of-bounds, negative, and boolean inodes do not wrap to valid inodes.
        for bad_inode in (
            -1,
            True,
            2.0,
            (1 << 32) + self._INODE_PASSWORD_TXT,
            (1 << 32) + file_system.ROOT_DIRECTORY_INODE_NUMBER,
        ):
            bad_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_EXT,
                inode=bad_inode,
                parent=self._raw_path_spec,
            )
            self.assertFalse(file_system.FileEntryExistsByPathSpec(bad_spec))
            self.assertIsNone(file_system.GetFileEntryByPathSpec(bad_spec))
            self.assertIsNone(file_system.GetEXTFileEntryByPathSpec(bad_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            inode=self._INODE_PASSWORD_TXT,
            parent=self._raw_path_spec,
        )

        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        # There is no way to determine the file_entry.name without a location string
        # in the path_spec or retrieving the file_entry from its parent.

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/passwords.txt",
            inode=self._INODE_PASSWORD_TXT,
            parent=self._raw_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "passwords.txt")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/bogus.txt",
            parent=self._raw_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

    # TODO: add tests for GetEXTFileEntryByPathSpec function.

    def testGetLastMountPath(self):
        """Tests the GetLastMountPath function."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        file_system.Open()
        self.assertEqual(file_system.GetLastMountPath(), "/mnt/dfvfs")

        with open(self._GetTestFilePath(["ext2.raw"]), "rb") as file_object:
            image_data = bytearray(file_object.read())

        # The last mount path is stored in 64 bytes at offset 136 of the superblock,
        # which is stored at offset 1024.
        for last_mount_path in (b"", b"/mnt/\xff\xfe"):
            image_data[1160:1224] = last_mount_path.ljust(64, b"\x00")

            resolver_context = context.Context()
            fake_spec = fake_path_spec.FakePathSpec(location="/ext2.raw")
            fake_file = fake_file_io.FakeFile(
                resolver_context, fake_spec, bytes(image_data)
            )
            fake_file.Open()
            resolver_context.CacheFileObject(fake_spec, fake_file)

            file_system = ext_file_system.EXTFileSystem(
                resolver_context,
                path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_EXT, location="/", parent=fake_spec
                ),
            )
            file_system.Open()
            self.assertFalse(file_system.GetLastMountPath())

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    def testErrorBranches(self):
        """Tests EXTFileSystem error handling."""
        file_system = ext_file_system.EXTFileSystem(
            self._resolver_context, self._ext_path_spec
        )
        file_system.Open()

        with self.assertRaises(errors.PathSpecError):
            file_system.GetEXTFileEntryByPathSpec(types.SimpleNamespace())

        # FileEntryExistsByPathSpec and GetFileEntryByPathSpec agree when
        # root location is paired with a non-root or out-of-bounds inode.
        root_loc_bad_inode = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            inode=999999,
            location="/",
            parent=self._raw_path_spec,
        )
        with self.assertRaises(errors.BackEndError):
            file_system.FileEntryExistsByPathSpec(root_loc_bad_inode)
        with self.assertRaises(errors.BackEndError):
            file_system.GetFileEntryByPathSpec(root_loc_bad_inode)

        root_loc_file_inode = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            inode=self._INODE_PASSWORD_TXT,
            location="/",
            parent=self._raw_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(root_loc_file_inode))
        file_entry = file_system.GetFileEntryByPathSpec(root_loc_file_inode)
        self.assertIsNotNone(file_entry)
        self.assertFalse(file_entry.IsRoot())

        def _FailVolume(*_args):
            """Raises OSError."""
            raise OSError("ext io error")

        file_system._fsext_volume = types.SimpleNamespace(
            get_file_entry_by_path=_FailVolume,
            get_file_entry_by_inode=_FailVolume,
        )
        location_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/passwords.txt",
            parent=self._raw_path_spec,
        )
        with self.assertRaises(errors.BackEndError):
            file_system.FileEntryExistsByPathSpec(location_path_spec)
        with self.assertRaises(errors.BackEndError):
            file_system.GetFileEntryByPathSpec(location_path_spec)


if __name__ == "__main__":
    unittest.main()
