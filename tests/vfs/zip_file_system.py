#!/usr/bin/env python3
"""Tests for the file system implementation using the zipfile."""

import io
import types
import unittest
import zipfile

from dfvfs.file_io import fake_file_io
from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.path import fake_path_spec
from dfvfs.resolver import context
from dfvfs.resolver import resolver
from dfvfs.vfs import zip_file_system

from tests import test_lib as shared_test_lib


class ZIPFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the ZIP archive file system."""

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["zip", "syslog.zip"])
        self._SkipIfPathNotExists(test_path)

        self._os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._zip_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=self._os_path_spec
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = zip_file_system.ZipFileSystem(
            self._resolver_context, self._zip_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = zip_file_system.ZipFileSystem(
            self._resolver_context, self._zip_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/syslog",
            parent=self._os_path_spec,
        )
        self.assertTrue(file_system.FileEntryExistsByPathSpec(path_spec))

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/bogus", parent=self._os_path_spec
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(path_spec))

        # Test on a ZIP archive file without directories.
        test_path = self._GetTestFilePath(["zip", "without_directory.zip"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=test_os_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(self._resolver_context, path_spec)
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/folder", parent=test_os_path_spec
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/folder/syslog",
            parent=test_os_path_spec,
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

        # Test on a ZIP archive file that has absolute paths.
        test_path = self._GetTestFilePath(["zip", "absolute_paths.zip"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=test_os_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(self._resolver_context, path_spec)
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/folder", parent=test_os_path_spec
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/folder/syslog",
            parent=test_os_path_spec,
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

        # Test on a ZIP archive file that has mixed absolute and relative paths.
        test_path = self._GetTestFilePath(["zip", "mixed_paths.zip"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=test_os_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(self._resolver_context, path_spec)
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/folder", parent=test_os_path_spec
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/folder/syslog",
            parent=test_os_path_spec,
        )
        result = file_system.FileEntryExistsByPathSpec(path_spec)
        self.assertTrue(result)

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = zip_file_system.ZipFileSystem(
            self._resolver_context, self._zip_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/syslog",
            parent=self._os_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "syslog")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/bogus", parent=self._os_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)

        self.assertIsNone(file_entry)

        # Test on a ZIP archive file without directories.
        test_path = self._GetTestFilePath(["zip", "without_directory.zip"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=test_os_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(self._resolver_context, path_spec)
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/folder", parent=test_os_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)
        self.assertIsNotNone(file_entry)
        self.assertTrue(file_entry.IsVirtual())
        self.assertEqual(file_entry.name, "folder")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/folder/syslog",
            parent=test_os_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)
        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "syslog")

        # Test on a ZIP archive file that has absolute paths.
        test_path = self._GetTestFilePath(["zip", "absolute_paths.zip"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=test_os_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(self._resolver_context, path_spec)
        self.assertIsNotNone(file_system)

        file_system.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/folder", parent=test_os_path_spec
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)
        self.assertIsNotNone(file_entry)
        self.assertTrue(file_entry.IsVirtual())
        self.assertEqual(file_entry.name, "folder")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/folder/syslog",
            parent=test_os_path_spec,
        )
        file_entry = file_system.GetFileEntryByPathSpec(path_spec)
        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "syslog")

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = zip_file_system.ZipFileSystem(
            self._resolver_context, self._zip_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "")

    # TODO: add tests for GetZipInfoByPathSpec function.

    def testEdgeCasesAndErrors(self):
        """Tests ZipFileSystem error handling and GetZipInfoByPathSpec."""
        # Missing parent raises PathSpecError.
        test_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=self._os_path_spec
        )
        test_path_spec.parent = None
        with self.assertRaises(errors.PathSpecError):
            zip_file_system.ZipFileSystem(self._resolver_context, test_path_spec).Open()

        # Non-ZIP file raises BackEndError (BadZipFile).
        non_zip_path = self._GetTestFilePath(["password.txt"])
        self._SkipIfPathNotExists(non_zip_path)
        test_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP,
            location="/",
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS, location=non_zip_path
            ),
        )
        with self.assertRaises(errors.BackEndError):
            zip_file_system.ZipFileSystem(self._resolver_context, test_path_spec).Open()

        file_system = zip_file_system.ZipFileSystem(
            self._resolver_context, self._zip_path_spec
        )
        file_system.Open()

        self.assertFalse(file_system.FileEntryExistsByPathSpec(types.SimpleNamespace()))

        with self.assertRaises(errors.PathSpecError):
            file_system.GetZipInfoByPathSpec(types.SimpleNamespace())
        with self.assertRaises(errors.PathSpecError):
            file_system.GetZipInfoByPathSpec(types.SimpleNamespace(location="relative"))
        self.assertIsNone(
            file_system.GetZipInfoByPathSpec(
                path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_ZIP,
                    location="/missing",
                    parent=self._os_path_spec,
                )
            )
        )

    def testOpenWithEmptyName(self):
        """Tests that an archive member without a name is not indexed."""
        zip_data = io.BytesIO()
        with zipfile.ZipFile(zip_data, "w") as zip_file:
            zip_file.writestr(zipfile.ZipInfo(""), b"data")
            zip_file.writestr("file", b"data")

        resolver_context = context.Context()
        parent_path_spec = fake_path_spec.FakePathSpec(location="/archive.zip")
        fake_file_object = fake_file_io.FakeFile(
            resolver_context, parent_path_spec, zip_data.getvalue()
        )
        fake_file_object.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=parent_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(resolver_context, path_spec)

        original_function = resolver.Resolver.__dict__["OpenFileObject"]
        resolver.Resolver.OpenFileObject = classmethod(
            lambda _cls, _path_spec, resolver_context=None: fake_file_object
        )
        try:
            file_system.Open()
        finally:
            resolver.Resolver.OpenFileObject = original_function

        self.assertEqual(file_system.GetDirectoryEntries("/"), ["/file"])

    def testOpenWithMemberNamesInBytes(self):
        """Tests member names that are provided as bytes instead of str.

        The zipfile module of Python provides str, hence a stand-in is used.
        """

        def _NewZipInfo(filename):
            """Creates a stand-in for a ZipInfo."""
            return types.SimpleNamespace(
                external_attr=0, filename=filename, is_dir=lambda: False
            )

        zip_infos = [_NewZipInfo(b"file"), _NewZipInfo(b"\xff"), _NewZipInfo("text")]
        stand_in_zipfile = types.SimpleNamespace(
            BadZipFile=zipfile.BadZipFile,
            ZipFile=lambda _file_object, _mode: types.SimpleNamespace(
                close=lambda: None, infolist=lambda: zip_infos
            ),
        )
        resolver_context = context.Context()
        parent_path_spec = fake_path_spec.FakePathSpec(location="/archive.zip")
        file_object = fake_file_io.FakeFile(resolver_context, parent_path_spec, b"")
        file_object.Open()
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_ZIP, location="/", parent=parent_path_spec
        )
        file_system = zip_file_system.ZipFileSystem(resolver_context, path_spec)

        original_open_file_object = resolver.Resolver.__dict__["OpenFileObject"]
        original_zipfile = zip_file_system.zipfile
        resolver.Resolver.OpenFileObject = classmethod(
            lambda _cls, _path_spec, resolver_context=None: file_object
        )
        zip_file_system.zipfile = stand_in_zipfile
        try:
            file_system.Open()
        finally:
            resolver.Resolver.OpenFileObject = original_open_file_object
            zip_file_system.zipfile = original_zipfile

        # The name that cannot be decoded is ignored.
        self.assertEqual(
            sorted(file_system.GetDirectoryEntries("/")), ["/file", "/text"]
        )


if __name__ == "__main__":
    unittest.main()
