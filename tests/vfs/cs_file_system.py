#!/usr/bin/env python3
"""Tests for a file system implementation using pyfvde."""

import types
import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.resolver import resolver
from dfvfs.vfs import cs_file_system

from tests import test_lib as shared_test_lib


class CSFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the CS file system."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()

        test_path = self._GetTestFilePath(["fvdetest.qcow2"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        test_qcow_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_QCOW, parent=test_os_path_spec
        )
        self._gpt_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_GPT, location="/p1", parent=test_qcow_path_spec
        )
        self._cs_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, parent=self._gpt_path_spec
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    # fvdeinfo -o $(( 40 * 512 )) fuse/qcow1
    # fvdeinfo 20220120
    #
    # Logical volume: 1 is locked and a password is needed to unlock it.
    #
    # Password:
    #
    # Core Storage information:
    #
    # Logical volume group:
    #     Identifier                  : 94923b58-9f31-4988-8707-cb90c8e45a46
    #     Name                        : TESTLVG
    #     Number of physical volumes  : 1
    #     Number of logical volumes   : 1
    #
    # Physical volume: 1
    #     Identifier                  : 3273a055-3b8b-47e8-b970-df35eecda81b
    #     Size                        : 511 MiB (536829952 bytes)
    #     Encryption method           : AES-XTS
    #
    # Logical volume: 1
    #     Identifier                  : 420af122-cf73-4a30-8b0a-a593a65fbef5
    #     Name                        : TestLV
    #     Size                        : 160 MiB (167772160 bytes)

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = cs_file_system.CSFileSystem(
            self._resolver_context, self._cs_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = cs_file_system.CSFileSystem(
            self._resolver_context, self._cs_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/", parent=self._gpt_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, parent=self._gpt_path_spec, volume_index=0
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs1", parent=self._gpt_path_spec
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, parent=self._gpt_path_spec, volume_index=9
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs0", parent=self._gpt_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs9", parent=self._gpt_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = cs_file_system.CSFileSystem(
            self._resolver_context, self._cs_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/", parent=self._gpt_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, parent=self._gpt_path_spec, volume_index=0
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "cs1")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs1", parent=self._gpt_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "cs1")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, parent=self._gpt_path_spec, volume_index=9
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs0", parent=self._gpt_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/cs9", parent=self._gpt_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = cs_file_system.CSFileSystem(
            self._resolver_context, self._cs_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

        # Inline path-spec credentials are preserved across GetRootFileEntry
        # and CSDirectory sub_file_entries.
        resolver.Resolver.key_chain.Empty()
        credential_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS,
            parent=self._gpt_path_spec,
            password="fvde-TEST",
            recovery_password="test-recovery",
        )
        unlocked_fs = cs_file_system.CSFileSystem(
            self._resolver_context, credential_path_spec
        )
        unlocked_fs.Open()
        root_entry = unlocked_fs.GetRootFileEntry()
        self.assertIsNotNone(root_entry)
        self.assertEqual(root_entry.path_spec.password, "fvde-TEST")
        self.assertEqual(root_entry.path_spec.recovery_password, "test-recovery")

        sub_entries = list(root_entry.sub_file_entries)
        self.assertEqual(len(sub_entries), 1)
        self.assertEqual(sub_entries[0].path_spec.password, "fvde-TEST")
        self.assertEqual(sub_entries[0].path_spec.recovery_password, "test-recovery")
        file_object = sub_entries[0].GetFileObject()
        self.assertIsNotNone(file_object)
        self.assertFalse(file_object.is_locked)

    def testOpenWithoutParent(self):
        """Tests the Open function on a path specification without parent."""
        fake_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS, location="/", parent=fake_path_spec
        )
        path_spec.parent = None

        file_system = cs_file_system.CSFileSystem(context.Context(), path_spec)
        with self.assertRaisesRegex(errors.PathSpecError, "without parent"):
            file_system.Open()

        self.assertFalse(file_system._is_open)

    def testLookupWithInvalidVolumeIndex(self):
        """Tests lookups of a path specification with an invalid volume_index."""
        file_system = cs_file_system.CSFileSystem(
            self._resolver_context, self._cs_path_spec
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS,
            location="/",
            parent=self._cs_path_spec.parent,
        )
        path_spec.volume_index = -1

        # The invalid index is not replaced by the virtual root location.
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(path_spec))

    def testOpenWithPhysicalVolumeFailure(self):
        """Tests that the volume is closed if the physical volumes cannot be read."""
        test_volume = shared_test_lib.TestVolume(error=OSError("damaged"))
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CS,
            location="/",
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS,
                location=self._GetTestFilePath(["password.txt"]),
            ),
        )
        file_system = cs_file_system.CSFileSystem(self._resolver_context, path_spec)

        original_module = cs_file_system.pyfvde
        cs_file_system.pyfvde = types.SimpleNamespace(volume=lambda: test_volume)
        try:
            with self.assertRaisesRegex(OSError, "damaged"):
                file_system.Open()
        finally:
            cs_file_system.pyfvde = original_module

        self.assertEqual(
            test_volume.calls, [("physical volumes", None), ("close", None)]
        )
        self.assertFalse(file_system._is_open)


if __name__ == "__main__":
    unittest.main()
