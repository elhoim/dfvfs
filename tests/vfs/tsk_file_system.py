#!/usr/bin/env python3
"""Tests for the file system implementation using the SleuthKit (TSK)."""

import types
import unittest

import pytsk3

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import tsk_file_system

from tests import test_lib as shared_test_lib


class TSKFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the SleuthKit (TSK) file system."""

    # pylint: disable=protected-access

    _INODE_PASSWORDS_TXT = 14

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
        self._tsk_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK, location="/", parent=self._raw_path_spec
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=self._INODE_PASSWORDS_TXT,
            location="/password.txt",
            parent=self._raw_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=9999,
            location="/bogus.txt",
            parent=self._raw_path_spec,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK, inode=15, parent=self._raw_path_spec
        )

        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        # There is no way to determine the file_entry.name without a location string
        # in the path_spec or retrieving the file_entry from its parent.

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=self._INODE_PASSWORDS_TXT,
            location="/password.txt",
            parent=self._raw_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "password.txt")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=9999,
            location="/bogus.txt",
            parent=self._raw_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    def testEdgeCasesAndErrors(self):
        """Tests TSKFileSystem FileEntryExistsByPathSpec, GetFsType, IsFat, and
        errors."""
        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        file_system.Open()

        # FileEntryExistsByPathSpec by location only (and missing location).
        location_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            location="/passwords.txt",
            parent=self._raw_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(location_path_spec))
        self.assertFalse(file_system.IsFat())

        # Root location paired with non-existent inode returns None.
        root_loc_bad_inode = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=999999,
            location="/",
            parent=self._raw_path_spec,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(root_loc_bad_inode))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(root_loc_bad_inode))

        # Negative, boolean, float, and oversized inodes return False/None
        # instead of opening inode 1 or raising OverflowError.
        for bad_inode in (-1, True, 2.0, 0x80000000, 1 << 64):
            bad_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_TSK,
                inode=bad_inode,
                parent=self._raw_path_spec,
            )
            self.assertFalse(file_system.FileEntryExistsByPathSpec(bad_spec))
            self.assertIsNone(file_system.GetFileEntryByPathSpec(bad_spec))
            if bad_inode != 0x80000000:
                self.assertIsNone(file_system.GetTSKFileByPathSpec(bad_spec))

        # Embedded NUL bytes in location return False/None instead of ValueError.
        nul_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            location="/a\x00b",
            parent=self._raw_path_spec,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(nul_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(nul_spec))
        self.assertIsNone(file_system.GetTSKFileByPathSpec(nul_spec))

        # Missing inode and location raises PathSpecError.
        with self.assertRaises(errors.PathSpecError):
            file_system.GetTSKFileByPathSpec(types.SimpleNamespace())

        # Unopened/missing info branches in GetFsType and GetRootInode.
        empty_file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        self.assertEqual(empty_file_system.GetFsType(), pytsk3.TSK_FS_TYPE_UNSUPP)
        self.assertIsNone(empty_file_system.GetRootInode())

    def testGetMetadataExtents(self):
        """Tests the GetMetadataExtents function on FAT and NTFS images."""
        fat_path = self._GetTestFilePath(["fat12.raw"])
        self._SkipIfPathNotExists(fat_path)
        fat_os_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=fat_path
        )
        fat_raw_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=fat_os_spec
        )
        fat_tsk_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK, location="/", parent=fat_raw_spec
        )
        fat_fs = tsk_file_system.TSKFileSystem(self._resolver_context, fat_tsk_spec)
        fat_fs.Open()

        fat_extents = fat_fs.GetMetadataExtents()
        self.assertEqual(
            [
                (entry_extent.extent_type, entry_extent.offset, entry_extent.size)
                for entry_extent in fat_extents
            ],
            [
                (definitions.EXTENT_TYPE_FILE_SYSTEM_METADATA, 0, 512),
                (definitions.EXTENT_TYPE_FILE_SYSTEM_METADATA, 512, 3072),
                (definitions.EXTENT_TYPE_FILE_SYSTEM_METADATA, 3584, 3072),
            ],
        )

        ntfs_path = self._GetTestFilePath(["ntfs.raw"])
        self._SkipIfPathNotExists(ntfs_path)
        ntfs_os_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=ntfs_path
        )
        ntfs_raw_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=ntfs_os_spec
        )
        ntfs_tsk_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK, location="/", parent=ntfs_raw_spec
        )
        ntfs_fs = tsk_file_system.TSKFileSystem(self._resolver_context, ntfs_tsk_spec)
        ntfs_fs.Open()

        ntfs_extents = ntfs_fs.GetMetadataExtents()
        self.assertTrue(ntfs_extents)
        self.assertTrue(
            all(
                entry_extent.extent_type == definitions.EXTENT_TYPE_FILE_SYSTEM_METADATA
                for entry_extent in ntfs_extents
            )
        )
        offsets_and_sizes = {
            (entry_extent.offset, entry_extent.size) for entry_extent in ntfs_extents
        }
        self.assertIn((0, 8192), offsets_and_sizes)
        self.assertIn((16384, 73728), offsets_and_sizes)

    def testGetRootFileEntryWithoutRootDirectory(self):
        """Tests the root file entry when the root directory cannot be opened."""

        def _Open(_location):
            """Raises OSError."""
            raise OSError("damaged")

        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        for open_function in (_Open, lambda _location: None):
            file_system._tsk_file_system = types.SimpleNamespace(open=open_function)

            self.assertIsNone(file_system.GetRootFileEntry())

    def testGetTSKFileByPathSpecWithOverflow(self):
        """Tests GetTSKFileByPathSpec with an inode that libtsk cannot represent."""

        def _OpenMeta(inode=None):
            """Raises OverflowError."""
            raise OverflowError(f"{inode!s}")

        file_system = tsk_file_system.TSKFileSystem(
            self._resolver_context, self._tsk_path_spec
        )
        file_system._tsk_file_system = types.SimpleNamespace(open_meta=_OpenMeta)
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK,
            inode=15,
            parent=self._tsk_path_spec.parent,
        )
        self.assertIsNone(file_system.GetTSKFileByPathSpec(path_spec))

    def testGetMetadataExtentsWithoutFileEntries(self):
        """Tests GetMetadataExtents when the file entries are not available."""

        class _EmptyFileSystem(tsk_file_system.TSKFileSystem):
            """TSK file system without file entries."""

            is_ntfs = False
            locations = None

            def GetFileEntryByPathSpec(self, path_spec):
                """Retrieves a file entry."""
                self.locations.append(path_spec.location)

            def GetRootFileEntry(self):
                """Retrieves the root file entry."""
                return None

            def IsNTFS(self):
                """Determines if the file system is NTFS."""
                return self.is_ntfs

        file_system = _EmptyFileSystem(self._resolver_context, self._tsk_path_spec)
        file_system.locations = []
        self.assertEqual(file_system.GetMetadataExtents(), [])
        self.assertEqual(file_system.locations, [])

        file_system.is_ntfs = True
        self.assertEqual(file_system.GetMetadataExtents(), [])
        self.assertEqual(
            file_system.locations, list(file_system._NTFS_METADATA_FILE_LOCATIONS)
        )


if __name__ == "__main__":
    unittest.main()
