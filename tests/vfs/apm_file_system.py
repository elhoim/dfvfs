#!/usr/bin/env python3
"""Tests for a file system implementation using pyvsapm."""

import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import apm_file_system

from tests import test_lib as shared_test_lib


class APMFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the APM file system."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["apm.dmg"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._modi_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=test_os_path_spec
        )
        self._apm_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/", parent=self._modi_path_spec
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    # vsapminfo apm.dmg
    #
    # Apple Partition Map (APM) information:
    # 	Bytes per sector        : 512
    # 	Number of partitions    : 2
    #
    # Partition: 1
    # 	Type                    : Apple_HFS
    # 	Name                    : disk image
    # 	Offset                  : 32768 (0x00008000)
    # 	Size                    : 4153344
    # 	Status flags            : 0x40000033
    # 		Is valid
    # 		Is allocated
    # 		Is readable
    # 		Is writable
    # 		Automatic mount at startup
    #
    # Partition: 2
    # 	Type                    : Apple_Free
    # 	Offset                  : 4186112 (0x003fe000)
    # 	Size                    : 8192
    # 	Status flags            : 0x00000000

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = apm_file_system.APMFileSystem(
            self._resolver_context, self._apm_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Tests the FileEntryExistsByPathSpec function."""
        file_system = apm_file_system.APMFileSystem(
            self._resolver_context, self._apm_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/", parent=self._modi_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, entry_index=0, parent=self._modi_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p1", parent=self._modi_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p2", parent=self._modi_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, entry_index=9, parent=self._modi_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p0", parent=self._modi_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p9", parent=self._modi_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = apm_file_system.APMFileSystem(
            self._resolver_context, self._apm_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/", parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, entry_index=0, parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "p1")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p1", parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "p1")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p2", parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "p2")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, entry_index=9, parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p0", parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/p9", parent=self._modi_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = apm_file_system.APMFileSystem(
            self._resolver_context, self._apm_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    def testOpenWithoutParent(self):
        """Tests the Open function on a path specification without parent."""
        fake_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM, location="/", parent=fake_path_spec
        )
        path_spec.parent = None

        file_system = apm_file_system.APMFileSystem(context.Context(), path_spec)
        with self.assertRaisesRegex(errors.PathSpecError, "without parent"):
            file_system.Open()

        self.assertFalse(file_system._is_open)

    def testLookupWithInvalidEntryIndex(self):
        """Tests lookups of a path specification with an invalid entry_index."""
        file_system = apm_file_system.APMFileSystem(
            self._resolver_context, self._apm_path_spec
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APM,
            location="/",
            parent=self._apm_path_spec.parent,
        )
        path_spec.entry_index = -1

        # The invalid index is not replaced by the virtual root location.
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(path_spec))


if __name__ == "__main__":
    unittest.main()
