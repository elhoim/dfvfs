#!/usr/bin/env python3
"""Tests for the file system implementation using the CPIOArchiveFile."""

import types
import unittest

from dfvfs.file_io import fake_file_io
from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.path import fake_path_spec
from dfvfs.resolver import context
from dfvfs.resolver import resolver
from dfvfs.vfs import cpio_file_system

from tests import test_lib as shared_test_lib


class CPIOFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the CPIO file system."""

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["syslog.bin.cpio"])
        self._SkipIfPathNotExists(test_path)

        self._os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._cpio_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO,
            location="/syslog",
            parent=self._os_path_spec,
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = cpio_file_system.CPIOFileSystem(
            self._resolver_context, self._cpio_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = cpio_file_system.CPIOFileSystem(
            self._resolver_context, self._cpio_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO,
            location="/syslog",
            parent=self._os_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO,
            location="/bogus",
            parent=self._os_path_spec,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = cpio_file_system.CPIOFileSystem(
            self._resolver_context, self._cpio_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO,
            location="/syslog",
            parent=self._os_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "syslog")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO,
            location="/bogus",
            parent=self._os_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = cpio_file_system.CPIOFileSystem(
            self._resolver_context, self._cpio_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    # TODO: add tests for GetCPIOArchiveFileEntryByPathSpec function.

    def testEdgeCasesAndErrors(self):
        """Tests CPIOFileSystem error handling and GetCPIOArchiveFileEntryByPathSpec."""
        test_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO, location="/", parent=self._os_path_spec
        )
        test_path_spec.parent = None
        with self.assertRaises(errors.PathSpecError):
            cpio_file_system.CPIOFileSystem(
                self._resolver_context, test_path_spec
            ).Open()

        file_system = cpio_file_system.CPIOFileSystem(
            self._resolver_context, self._cpio_path_spec
        )
        file_system.Open()

        self.assertFalse(file_system.FileEntryExistsByPathSpec(types.SimpleNamespace()))
        self.assertTrue(
            file_system.FileEntryExistsByPathSpec(
                path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_CPIO,
                    location="/",
                    parent=self._os_path_spec,
                )
            )
        )
        self.assertIsNone(file_system.GetFileEntryByPathSpec(types.SimpleNamespace()))

        with self.assertRaises(errors.PathSpecError):
            file_system.GetCPIOArchiveFileEntryByPathSpec(types.SimpleNamespace())
        with self.assertRaises(errors.PathSpecError):
            file_system.GetCPIOArchiveFileEntryByPathSpec(
                types.SimpleNamespace(location="relative")
            )
        self.assertIsNone(
            file_system.GetCPIOArchiveFileEntryByPathSpec(
                path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_CPIO,
                    location="/",
                    parent=self._os_path_spec,
                )
            )
        )

    def testOpenWithEmptyPath(self):
        """Tests that an archive member without a path is not indexed."""

        def _NewASCIIEntry(name, mode):
            """Builds a "new ASCII" CPIO entry without file data."""
            values = [1, mode, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            data = b"070701" + b"".join(f"{value:08x}".encode() for value in values)
            data += name
            return data + b"\x00" * (-len(data) % 4)

        archive_data = b"".join(
            [
                _NewASCIIEntry(b"\x00", 0o100644),
                _NewASCIIEntry(b"file\x00", 0o100644),
                _NewASCIIEntry(b"TRAILER!!!\x00", 0),
            ]
        )
        resolver_context = context.Context()
        parent_path_spec = fake_path_spec.FakePathSpec(location="/archive.cpio")
        fake_file_object = fake_file_io.FakeFile(
            resolver_context, parent_path_spec, archive_data
        )
        fake_file_object.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_CPIO, location="/", parent=parent_path_spec
        )
        file_system = cpio_file_system.CPIOFileSystem(resolver_context, path_spec)

        original_function = resolver.Resolver.__dict__["OpenFileObject"]
        resolver.Resolver.OpenFileObject = classmethod(
            lambda _cls, _path_spec, resolver_context=None: fake_file_object
        )
        try:
            file_system.Open()
        finally:
            resolver.Resolver.OpenFileObject = original_function

        self.assertEqual(file_system.GetDirectoryEntries("/"), ["/file"])


if __name__ == "__main__":
    unittest.main()
