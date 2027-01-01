#!/usr/bin/env python3
"""Tests for the operating system directory implementation."""

import os
import types
import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import os_directory
from dfvfs.vfs import os_file_system

from tests import test_lib as shared_test_lib


class OSDirectoryTest(shared_test_lib.BaseTestCase):
    """Tests the operating system directory."""

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["testdir_os"])
        self._SkipIfPathNotExists(test_path)

        self._os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )

        self._file_system = os_file_system.OSFileSystem(
            self._resolver_context, self._os_path_spec
        )
        self._file_system.Open()

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testInitialize(self):
        """Tests the __init__ function."""
        directory = os_directory.OSDirectory(self._file_system, self._os_path_spec)

        self.assertIsNotNone(directory)

    def testEntriesGenerator(self):
        """Tests the _EntriesGenerator function."""
        directory = os_directory.OSDirectory(self._file_system, self._os_path_spec)

        self.assertIsNotNone(directory)

        entries = list(directory.entries)
        self.assertEqual(len(entries), 6)

    def testMountedAndErrorHandling(self):
        """Tests mounted OSDirectory and PermissionError/OSError wrapping."""
        self._resolver_context.RegisterMountPoint("test_mount", self._os_path_spec)
        try:
            mount_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_MOUNT, identifier="test_mount"
            )
            mounted_os_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS,
                location=self._file_system.PATH_SEPARATOR,
                parent=mount_spec,
            )
            mounted_dir = os_directory.OSDirectory(self._file_system, mounted_os_spec)
            mounted_entries = list(mounted_dir.entries)
            self.assertEqual(len(mounted_entries), 6)
            self.assertEqual(mounted_entries[0].parent, mount_spec)
        finally:
            self._resolver_context.DeregisterMountPoint("test_mount")

        missing_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location="/nonexistent_dfvfs_dir_12345"
        )
        missing_dir = os_directory.OSDirectory(self._file_system, missing_spec)
        with self.assertRaises(errors.BackEndError):
            list(missing_dir.entries)

        # GetEntryWithLocationByName rejects NUL/separator names and checks
        # exact directory entry names when case_sensitive=True.
        directory = os_directory.OSDirectory(self._file_system, self._os_path_spec)
        for bad_name in ("", ".", "..", "a\x00b", "sub/file", "file1.txt/"):
            self.assertIsNone(directory.GetEntryWithLocationByName(bad_name))
        self.assertIsNone(
            directory.GetEntryWithLocationByName("FILE1.TXT", case_sensitive=True)
        )
        ci_match = directory.GetEntryWithLocationByName(
            "FILE1.TXT", case_sensitive=False
        )
        self.assertIsNotNone(ci_match)
        self.assertTrue(ci_match[1].endswith("file1.txt"))

    def testScandirPermissionError(self):
        """Tests that a denied directory listing raises AccessError."""

        def _Scandir(_location):
            """Raises PermissionError."""
            raise PermissionError("denied")

        directory = os_directory.OSDirectory(self._file_system, self._os_path_spec)

        original_os = os_directory.os
        os_directory.os = types.SimpleNamespace(scandir=_Scandir)
        try:
            with self.assertRaisesRegex(errors.AccessError, "denied"):
                list(directory.entries)
            with self.assertRaisesRegex(errors.AccessError, "denied"):
                directory.GetEntryWithLocationByName("file")

            # Without a location nothing is listed, such as the working directory.
            path_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS, location=self._os_path_spec.location
            )
            path_spec.location = None
            directory = os_directory.OSDirectory(self._file_system, path_spec)
            self.assertIsNone(directory.GetEntryWithLocationByName("file"))
            self.assertEqual(list(directory.entries), [])
        finally:
            os_directory.os = original_os

    def testGetEntryWithLocationByNameFailures(self):
        """Tests GetEntryWithLocationByName on a directory that cannot be listed."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS,
            location=os.path.join(self._os_path_spec.location, "bogus"),
        )
        directory = os_directory.OSDirectory(self._file_system, path_spec)
        with self.assertRaises(errors.BackEndError):
            directory.GetEntryWithLocationByName("file")

    def testGetEntryWithLocationByNameOnMount(self):
        """Tests GetEntryWithLocationByName on a mounted directory."""
        self._resolver_context.RegisterMountPoint("test_mount", self._os_path_spec)
        try:
            file_system = os_file_system.OSFileSystem(
                self._resolver_context, self._os_path_spec
            )
            mount_path_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_MOUNT, identifier="test_mount"
            )
            path_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS,
                location=file_system.PATH_SEPARATOR,
                parent=mount_path_spec,
            )
            directory = os_directory.OSDirectory(file_system, path_spec)

            child_path_spec, host_location = directory.GetEntryWithLocationByName(
                "file1.txt"
            )

            self.assertEqual(
                child_path_spec.location, file_system.JoinPath(["file1.txt"])
            )
            self.assertEqual(child_path_spec.parent, mount_path_spec)
            self.assertTrue(host_location.endswith("file1.txt"))
        finally:
            self._resolver_context.DeregisterMountPoint("test_mount")


if __name__ == "__main__":
    unittest.main()
