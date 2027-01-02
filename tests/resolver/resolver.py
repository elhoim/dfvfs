#!/usr/bin/env python3
"""Tests for the path specification resolver."""

import ntpath
import os
import posixpath
import tempfile
import types
import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.resolver import resolver

from tests import test_lib as shared_test_lib


class ResolverTest(shared_test_lib.BaseTestCase):
    """Tests for the Resolver class."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenFileEntryAndFileObjectWithMountPoint(self):
        """Tests OpenFileEntry, OpenFileObject, and OpenFileSystem with mounts."""
        test_path = self._GetTestFilePath(["ext2.raw"])
        self._SkipIfPathNotExists(test_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        raw_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=os_path_spec
        )
        self._resolver_context.RegisterMountPoint("image", raw_path_spec)

        mount_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_MOUNT, identifier="image"
        )
        ext_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_EXT,
            location="/passwords.txt",
            parent=mount_path_spec,
        )

        file_entry = resolver.Resolver.OpenFileEntry(
            ext_path_spec, resolver_context=self._resolver_context
        )
        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "passwords.txt")

        file_object = resolver.Resolver.OpenFileObject(
            ext_path_spec, resolver_context=self._resolver_context
        )
        self.assertIsNotNone(file_object)
        self.assertGreater(file_object.get_size(), 0)

        # Missing mount point raises MountPointError.
        bad_mount = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_MOUNT, identifier="unknown"
        )
        with self.assertRaises(errors.MountPointError):
            resolver.Resolver.OpenFileObject(
                bad_mount, resolver_context=self._resolver_context
            )

        # Opening a non-existent OS file wraps OSError as BackEndError.
        missing_os = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location="/nonexistent_dfvfs_file_path"
        )
        with self.assertRaises(errors.BackEndError):
            resolver.Resolver.OpenFileObject(
                missing_os, resolver_context=self._resolver_context
            )

    def testMountTrailingSlashSymlinkAndWindowsResolveRealPath(self):
        """Tests mounted symlink trailing slash and Windows ResolveRealPath."""
        # Case-insensitive \\?\unc\ prefix stripping.
        self.assertEqual(
            resolver.Resolver._StripWindowsExtendedPrefix(
                "\\\\?\\unc\\server\\share\\file.txt"
            ),
            "\\\\server\\share\\file.txt",
        )

        # Trailing separator on mounted OS symlink follows the symlink instead
        # of stopping at the link entry itself.
        if hasattr(os, "symlink"):
            with tempfile.TemporaryDirectory(
                ignore_cleanup_errors=True
            ) as temp_directory:
                real_dir = os.path.join(temp_directory, "real_dir")
                os.mkdir(real_dir)
                directory_link = os.path.join(temp_directory, "directory_link")
                try:
                    os.symlink(real_dir, directory_link)
                    has_symlink = True
                except (AttributeError, NotImplementedError, OSError):
                    has_symlink = False

                self._resolver_context.RegisterMountPoint(
                    "TRAIL_SYM",
                    path_spec_factory.Factory.NewPathSpec(
                        definitions.TYPE_INDICATOR_OS, location=temp_directory
                    ),
                )
                try:
                    mount_spec = path_spec_factory.Factory.NewPathSpec(
                        definitions.TYPE_INDICATOR_MOUNT, identifier="TRAIL_SYM"
                    )
                    if has_symlink:
                        no_slash_entry = resolver.Resolver.OpenFileEntry(
                            path_spec_factory.Factory.NewPathSpec(
                                definitions.TYPE_INDICATOR_OS,
                                location=f"{os.path.sep:s}directory_link",
                                parent=mount_spec,
                            ),
                            resolver_context=self._resolver_context,
                        )
                        self.assertTrue(no_slash_entry.IsLink())

                        slash_entry = resolver.Resolver.OpenFileEntry(
                            path_spec_factory.Factory.NewPathSpec(
                                definitions.TYPE_INDICATOR_OS,
                                location=(
                                    f"{os.path.sep:s}directory_link{os.path.sep:s}"
                                ),
                                parent=mount_spec,
                            ),
                            resolver_context=self._resolver_context,
                        )
                        self.assertTrue(slash_entry.IsDirectory())
                        self.assertFalse(slash_entry.IsLink())

                    # ResolveMountPoint(..., preserve_os_mount=True) validates
                    # mount existence and path confinement instead of bypassing.
                    missing_mount_os = path_spec_factory.Factory.NewPathSpec(
                        definitions.TYPE_INDICATOR_OS,
                        location=f"{os.path.sep:s}file.txt",
                        parent=path_spec_factory.Factory.NewPathSpec(
                            definitions.TYPE_INDICATOR_MOUNT, identifier="MISSING_MNT"
                        ),
                    )
                    with self.assertRaises(errors.MountPointError):
                        resolver.Resolver.ResolveMountPoint(
                            missing_mount_os,
                            resolver_context=self._resolver_context,
                            preserve_os_mount=True,
                        )

                    escape_mount_os = path_spec_factory.Factory.NewPathSpec(
                        definitions.TYPE_INDICATOR_OS,
                        location=(
                            f"{os.path.sep:s}..{os.path.sep:s}..{os.path.sep:s}"
                            f"etc{os.path.sep:s}passwd"
                        ),
                        parent=mount_spec,
                    )
                    with self.assertRaises(errors.AccessError):
                        resolver.Resolver.ResolveMountPoint(
                            escape_mount_os,
                            resolver_context=self._resolver_context,
                            preserve_os_mount=True,
                        )
                finally:
                    self._resolver_context.DeregisterMountPoint("TRAIL_SYM")

        # Direct unit tests for Windows ResolveRealPath() incremental '..' and
        # extended-prefix handling.
        symlinks = {
            "C:\\mount\\sub\\deep": "C:\\mount\\safe\\inner",
            "\\\\server\\share\\sub\\deep": "\\\\server\\share\\safe\\inner",
        }

        def _FakeWinRealPath(path):
            """Simulates Windows ntpath.realpath() for test paths."""
            if path in symlinks:
                return symlinks[path]
            # Like Windows, relative paths are resolved against the current
            # working directory.
            return ntpath.normpath(ntpath.join("C:\\work", path))

        fake_win_path = types.SimpleNamespace(
            sep="\\",
            altsep="/",
            join=ntpath.join,
            realpath=_FakeWinRealPath,
            dirname=ntpath.dirname,
            splitdrive=ntpath.splitdrive,
        )
        fake_win_os = types.SimpleNamespace(
            path=fake_win_path,
            getcwd=lambda: "C:\\work",
        )
        original_is_windows = resolver.Resolver._OS_IS_WINDOWS
        original_os = resolver.os
        resolver.Resolver._OS_IS_WINDOWS = True
        resolver.os = fake_win_os
        try:
            self.assertEqual(
                resolver.Resolver.ResolveRealPath("C:\\mount\\sub\\deep\\..\\target"),
                "C:\\mount\\safe\\target",
            )
            self.assertEqual(
                resolver.Resolver.ResolveRealPath("\\\\?\\C:\\mount\\sub\\deep\\.."),
                "C:\\mount\\safe",
            )
            self.assertEqual(
                resolver.Resolver.ResolveRealPath(
                    "\\\\?\\unc\\server\\share\\sub\\deep\\..\\target"
                ),
                "\\\\server\\share\\safe\\target",
            )
            self.assertEqual(
                resolver.Resolver.ResolveRealPath("C:\\"),
                "C:\\",
            )
            self.assertEqual(
                resolver.Resolver.ResolveRealPath("rel\\file.txt"),
                "C:\\work\\rel\\file.txt",
            )
        finally:
            resolver.Resolver._OS_IS_WINDOWS = original_is_windows
            resolver.os = original_os

    def _ResolveWithFakePaths(self, location, resolved_paths, mount_location="/mnt"):
        """Resolves a mounted OS path specification with a simulated file system.

        Every path is considered to be a symbolic link.

        Args:
          location (str): location relative to the mount point.
          resolved_paths (dict[str, str]): real path of every path that is resolved.
          mount_location (Optional[str]): location of the mount point.

        Returns:
          PathSpec: resolved path specification.
        """

        class _TestResolver(resolver.Resolver):
            """Resolver with simulated real paths."""

            @classmethod
            def ResolveRealPath(cls, path):
                """Retrieves the simulated real path."""
                return resolved_paths[path]

        fake_os = types.SimpleNamespace(
            path=types.SimpleNamespace(
                altsep=None,
                commonpath=posixpath.commonpath,
                islink=lambda _path: True,
                join=posixpath.join,
                sep="/",
                split=posixpath.split,
            ),
            sep="/",
        )
        mount_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=mount_location
        )
        # Set the location afterwards to prevent it from being made absolute.
        mount_path_spec.location = mount_location
        resolver_context = context.Context()
        resolver_context.RegisterMountPoint("fake", mount_path_spec)
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS,
            location=location,
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_MOUNT, identifier="fake"
            ),
        )

        original_os = resolver.os
        resolver.os = fake_os
        try:
            return _TestResolver.ResolveMountPoint(
                path_spec, resolver_context=resolver_context
            )
        finally:
            resolver.os = original_os

    def testResolveMountedPath(self):
        """Tests resolving a mounted symbolic link and its confinement."""
        # A mount location with a trailing separator is not doubled.
        path_spec = self._ResolveWithFakePaths(
            "/link",
            {"/mnt/": "/mnt", "/mnt/link": "/mnt/target", "/mnt": "/mnt"},
            mount_location="/mnt/",
        )
        # The symbolic link itself is returned.
        self.assertEqual(path_spec.location, os.path.abspath("/mnt/link"))

        # The paths have nothing in common, as with different Windows drives.
        with self.assertRaisesRegex(errors.AccessError, "outside mount point"):
            self._ResolveWithFakePaths(
                "/link", {"/mnt": "/mnt", "/mnt/link": "relative"}
            )

        # The directory that contains the link is outside of the mount point.
        for resolved_parent in ("/other", "relative"):
            with self.assertRaisesRegex(errors.AccessError, "outside mount point"):
                self._ResolveWithFakePaths(
                    "/dir/link",
                    {
                        "/mnt": "/mnt",
                        "/mnt/dir": resolved_parent,
                        "/mnt/dir/link": "/mnt/target",
                    },
                )

    def testResolveMountPointWithInvalidPathSpecs(self):
        """Tests resolving invalid mounted OS path specifications."""
        os_mount = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=os.path.abspath("mount")
        )
        null_mount = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location="mount"
        )
        null_mount.location = "mount\x00"
        fake_mount = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_cases = (
            (fake_mount, "/file", errors.MountPointError, "Unsupported mount point"),
            (null_mount, f"{os.path.sep:s}file", errors.MountPointError, "Unsupp"),
            (os_mount, None, errors.PathSpecError, "missing location"),
            (os_mount, "a\x00b", errors.PathSpecError, "Invalid path spec"),
            (os_mount, "relative", errors.AccessError, "outside mount point"),
        )
        for mounted_path_spec, location, error_class, message in test_cases:
            self._resolver_context.RegisterMountPoint("invalid", mounted_path_spec)
            try:
                path_spec = path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_OS,
                    location="/",
                    parent=path_spec_factory.Factory.NewPathSpec(
                        definitions.TYPE_INDICATOR_MOUNT, identifier="invalid"
                    ),
                )
                path_spec.location = location

                with self.assertRaisesRegex(error_class, message):
                    resolver.Resolver.ResolveMountPoint(
                        path_spec, resolver_context=self._resolver_context
                    )
            finally:
                self._resolver_context.DeregisterMountPoint("invalid")

    def testOpenWithoutPathSpec(self):
        """Tests the open functions with a value that is not a path specification."""
        for open_function in (
            resolver.Resolver.OpenFileEntry,
            resolver.Resolver.OpenFileObject,
            resolver.Resolver.OpenFileSystem,
        ):
            with self.assertRaisesRegex(TypeError, "Unsupported path specification"):
                open_function("/image.raw")

    def testOpenWithBuiltInContext(self):
        """Tests the open functions with the built in resolver context."""
        test_path = self._GetTestFilePath(["password.txt"])
        self._SkipIfPathNotExists(test_path)
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )

        self.assertIs(resolver.Resolver.ResolveMountPoint(path_spec), path_spec)

        file_entry = resolver.Resolver.OpenFileEntry(path_spec)
        self.assertEqual(file_entry.name, "password.txt")

        file_system = resolver.Resolver.OpenFileSystem(path_spec)
        self.assertEqual(file_system.type_indicator, definitions.TYPE_INDICATOR_OS)

        file_object = resolver.Resolver.OpenFileObject(path_spec)
        self.assertEqual(file_object.get_size(), os.path.getsize(test_path))

    def testResolveMountPointWithTrailingSeparator(self):
        """Tests that a trailing separator of a mount location is not doubled."""
        mount_location = os.path.abspath("mount")
        mount_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=mount_location
        )
        mount_path_spec.location = f"{mount_location:s}{os.path.sep:s}"
        self._resolver_context.RegisterMountPoint("trailing", mount_path_spec)
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS,
            location="/",
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_MOUNT, identifier="trailing"
            ),
        )
        path_spec.location = f"{os.path.sep:s}file"

        try:
            resolved_path_spec = resolver.Resolver.ResolveMountPoint(
                path_spec, resolver_context=self._resolver_context
            )
        finally:
            self._resolver_context.DeregisterMountPoint("trailing")

        self.assertEqual(
            resolved_path_spec.location,
            os.path.join(os.path.realpath(mount_location), "file"),
        )

    def testResolveRealPathOfDriveRelativePath(self):
        """Tests ResolveRealPath of a Windows path relative to a drive."""

        def _FakeWinRealPath(path):
            """Simulates Windows ntpath.realpath() with a directory per drive."""
            if path == "D:.":
                return "D:\\current"
            return ntpath.normpath(path)

        fake_win_os = types.SimpleNamespace(
            path=types.SimpleNamespace(
                altsep="/",
                join=ntpath.join,
                realpath=_FakeWinRealPath,
                sep="\\",
                splitdrive=ntpath.splitdrive,
            )
        )
        original_is_windows = resolver.Resolver._OS_IS_WINDOWS
        original_os = resolver.os
        resolver.Resolver._OS_IS_WINDOWS = True
        resolver.os = fake_win_os
        try:
            resolved_path = resolver.Resolver.ResolveRealPath("D:.\\sub\\\\file")
        finally:
            resolver.Resolver._OS_IS_WINDOWS = original_is_windows
            resolver.os = original_os

        self.assertEqual(resolved_path, "D:\\current\\sub\\file")


if __name__ == "__main__":
    unittest.main()
