#!/usr/bin/env python3
"""Tests for the VFS file system object interface."""

import types
import unittest

from dfvfs.lib import definitions
from dfvfs.path import factory as path_spec_factory
from dfvfs.path import fake_path_spec
from dfvfs.resolver import context
from dfvfs.vfs import file_system

from tests import test_lib as shared_test_lib


class TestFileSystem(file_system.FileSystem):
    """File system for testing."""

    # pylint: disable=abstract-method

    TYPE_INDICATOR = "test"


class TestArchiveFileEntry:
    """Fake archive file entry that records its arguments.

    Attributes:
      arguments (dict[str, object]): keyword arguments.
      location (str): location of the path specification.
    """

    def __init__(self, _resolver_context, _file_system, path_spec, **kwargs):
        """Initializes a fake archive file entry.

        Args:
          _resolver_context (Context): resolver context.
          _file_system (FileSystem): file system.
          path_spec (PathSpec): path specification.
          kwargs (dict): keyword arguments to record.
        """
        super().__init__()
        self.arguments = kwargs
        self.location = path_spec.location


class TestArchiveFileSystem(file_system.ArchiveFileSystem):
    """Archive file system of a list of member paths for testing."""

    TYPE_INDICATOR = definitions.TYPE_INDICATOR_FAKE

    _FILE_ENTRY_CLASS = TestArchiveFileEntry
    _FILE_ENTRY_MEMBER_ARGUMENT = "member"
    _PATH_SPEC_CLASS = fake_path_spec.FakePathSpec

    def __init__(self, resolver_context, path_spec, member_paths=()):
        """Initializes a test archive file system.

        Args:
          resolver_context (Context): resolver context.
          path_spec (PathSpec): path specification.
          member_paths (Optional[list[str]]): paths of the archive members.
        """
        super().__init__(resolver_context, path_spec)
        self._member_paths = member_paths

    def _Close(self):
        """Closes the file system."""
        self._ClearArchiveIndex()

    def _Open(self, mode="rb"):
        """Indexes the member paths, where a trailing "/" marks a directory.

        Args:
          mode (Optional[str]): file access mode.
        """
        children_by_directory = {}
        directory_paths = set()
        members_by_path = {}
        for member_path in self._member_paths:
            self._IndexArchiveMember(
                children_by_directory,
                directory_paths,
                members_by_path,
                member_path,
                member_path,
                member_path.endswith("/"),
                self._IsArchiveMemberDirectory,
            )
        self._FinalizeArchiveIndex(
            children_by_directory, directory_paths, members_by_path
        )


class TestMemberDirectoryArchiveFileSystem(TestArchiveFileSystem):
    """Archive file system that has directory members."""

    @classmethod
    def _IsArchiveMemberDirectory(cls, member):
        """Determines if an archive member represents a directory.

        Args:
          member (str): path of the archive member.

        Returns:
          bool: True if the archive member represents a directory.
        """
        return member.endswith("/")


class ArchiveFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the base file system for archive formats."""

    # pylint: disable=protected-access

    def _OpenFileSystem(self, member_paths, file_system_class=TestArchiveFileSystem):
        """Opens a test archive file system.

        Args:
          member_paths (list[str]): paths of the archive members.
          file_system_class (Optional[type]): class of the file system.

        Returns:
          TestArchiveFileSystem: opened file system.
        """
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_file_system = file_system_class(
            context.Context(), path_spec, member_paths=member_paths
        )
        test_file_system.Open()
        return test_file_system

    def _NewPathSpec(self, location):
        """Creates a path specification of a location.

        Args:
          location (str): location.

        Returns:
          FakePathSpec: path specification.
        """
        return path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location=location
        )

    def testImplicitParentDirectories(self):
        """Tests that the parent directories of a member are indexed."""
        test_file_system = self._OpenFileSystem(["a/b/c/file"])

        self.assertEqual(test_file_system.GetDirectoryEntries("/"), ["/a"])
        self.assertEqual(test_file_system.GetDirectoryEntries("/a"), ["/a/b"])
        self.assertEqual(test_file_system.GetDirectoryEntries("/a/b"), ["/a/b/c"])
        self.assertEqual(
            test_file_system.GetDirectoryEntries("/a/b/c"), ["/a/b/c/file"]
        )
        # An invalid location has no directory entries.
        self.assertEqual(test_file_system.GetDirectoryEntries("/.."), [])

    def testLocationOfMemberDirectory(self):
        """Tests lookups of a location with a trailing separator."""
        test_file_system = self._OpenFileSystem(
            ["directory/", "directory/file"],
            file_system_class=TestMemberDirectoryArchiveFileSystem,
        )
        self.assertEqual(
            test_file_system._GetArchiveMemberByLocation("/directory/"), "directory/"
        )
        self.assertIsNone(test_file_system._GetArchiveMemberByLocation("/bogus/"))

        file_entry = test_file_system.GetFileEntryByPathSpec(
            self._NewPathSpec("/directory/")
        )
        self.assertEqual(file_entry.arguments, {"member": "directory/"})

    def testFileAndDirectoryWithSameName(self):
        """Tests a file that has the same name as a directory."""
        test_file_system = self._OpenFileSystem(["a", "a/file"])

        self.assertFalse(test_file_system._IsArchiveMemberDirectory("a"))
        self.assertIsNone(test_file_system._GetArchiveMemberByLocation("/a/"))
        file_entry = test_file_system.GetFileEntryByPathSpec(self._NewPathSpec("/a/"))
        self.assertEqual(file_entry.arguments, {"is_virtual": True})

    def testNormalizeLocationOfInvalidValues(self):
        """Tests the NormalizeLocation function on invalid values."""
        test_file_system = self._OpenFileSystem([])

        for location in (None, b"/a", "", "a", "/.."):
            self.assertIsNone(test_file_system.NormalizeLocation(location))

    def testGetSubFileEntryByName(self):
        """Tests the GetSubFileEntryByName function."""
        test_file_system = self._OpenFileSystem(
            ["directory/FILE", "directory/File", "directory/other"]
        )
        parent_path_spec = self._NewPathSpec("/directory")

        test_cases = (
            ("File", True, "/directory/File"),
            ("file", True, None),
            # The first case insensitive match is used.
            ("file", False, "/directory/FILE"),
            # An exact match is preferred over a case insensitive one.
            ("File", False, "/directory/File"),
            ("bogus", False, None),
            ("", False, None),
        )
        for name, case_sensitive, expected_location in test_cases:
            file_entry = test_file_system.GetSubFileEntryByName(
                parent_path_spec, name, case_sensitive=case_sensitive
            )
            if expected_location is None:
                self.assertIsNone(file_entry, name)
            else:
                self.assertEqual(file_entry.location, expected_location, name)

    def testGetSubFileEntryByNameOfParentLocations(self):
        """Tests GetSubFileEntryByName with different parent locations."""
        test_file_system = self._OpenFileSystem(["directory/file"])

        parent_path_spec = self._NewPathSpec("/directory")
        parent_path_spec.location = b"/directory"
        file_entry = test_file_system.GetSubFileEntryByName(parent_path_spec, "file")
        self.assertEqual(file_entry.location, "/directory/file")

        for location in (None, b"/\xff", 1, "/bogus"):
            parent_path_spec.location = location
            self.assertIsNone(
                test_file_system.GetSubFileEntryByName(parent_path_spec, "file")
            )

    def testLookupOfLocationOutsideArchive(self):
        """Tests lookups of a location that escapes the archive root."""
        test_file_system = self._OpenFileSystem(["file"])
        path_spec = self._NewPathSpec("/../file")

        self.assertFalse(test_file_system.FileEntryExistsByPathSpec(path_spec))
        self.assertIsNone(test_file_system.GetFileEntryByPathSpec(path_spec))


class FileSystemTest(shared_test_lib.BaseTestCase):
    """Tests the VFS file system object interface."""

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()

    def testInitialize(self):
        """Test the __init__ function."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )

        with self.assertRaises(ValueError):
            file_system.FileSystem(self._resolver_context, path_spec)

    # TODO: add tests for type_indicator property.
    # TODO: add tests for _Close function.
    # TODO: add tests for _Open function.
    # TODO: add tests for BasenamePath function.
    # TODO: add tests for Close function.
    # TODO: add tests for DirnamePath function.
    # TODO: add tests for GetDataStreamByPathSpec function.
    # TODO: add tests for GetFileObjectByPathSpec function.
    # TODO: add tests for GetPathSegmentAndSuffix function.

    def testJoinPath(self):
        """Test the join path functionality."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )

        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        expected_path = "/test1/test2/test3"

        path = test_file_system.JoinPath(["test1", "test2", "test3"])
        self.assertEqual(path, expected_path)

        path = test_file_system.JoinPath(["/test1", "test2//", "test3/"])
        self.assertEqual(path, expected_path)

        path = test_file_system.JoinPath(["/test1/test2/", "/test3/"])
        self.assertEqual(path, expected_path)

        path = test_file_system.JoinPath(["/test1///test2", "test3"])
        self.assertEqual(path, expected_path)

    def testJoinPathWithSpecialPathSegments(self):
        """Test the join path functionality with special path segments."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )

        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        # None and empty path segments are ignored.
        path = test_file_system.JoinPath([None, "test1", None, "test2", None])
        self.assertEqual(path, "/test1/test2")

        path = test_file_system.JoinPath(["", "test1", "", "test2", ""])
        self.assertEqual(path, "/test1/test2")

        path = test_file_system.JoinPath([None])
        self.assertEqual(path, "/")

        path = test_file_system.JoinPath([""])
        self.assertEqual(path, "/")

        path = test_file_system.JoinPath([])
        self.assertEqual(path, "/")

        # "." and ".." path segments are preserved since storage media and
        # archive formats can contain them as literal names.
        path = test_file_system.JoinPath([".", "test1", ".", "test2", "."])
        self.assertEqual(path, "/./test1/./test2/.")

        path = test_file_system.JoinPath(["..", "test1", "..", "test2", ".."])
        self.assertEqual(path, "/../test1/../test2/..")

    def testJoinPathFastPath(self):
        """Test the join path fast path against the generic implementation."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )

        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        def _ReferenceJoinPath(path_segments):
            """Joins path segments without the fast path."""
            separator = test_file_system.PATH_SEPARATOR
            path_segments = [
                segment.split(separator) for segment in path_segments if segment
            ]
            path_segments = [
                element for sublist in path_segments for element in sublist
            ]
            path_segments = list(filter(None, path_segments))
            return "".join([separator, separator.join(path_segments)])

        values = [
            None,
            "",
            "/",
            "//",
            "a",
            "/a",
            "a/",
            "/a/",
            "/a//b",
            "/a/b",
            "a/b",
            ".",
            "/.",
            "/./a",
            "..",
            "/a/..",
            "/a b",
            "\u00e9",
        ]
        for location in values:
            for name in values:
                self.assertEqual(
                    test_file_system.JoinPath([location, name]),
                    _ReferenceJoinPath([location, name]),
                    msg=f"{location!r} {name!r}",
                )

        for segments in ([], ["a"], ["/a", "b", "c"], ["", "", ""]):
            self.assertEqual(
                test_file_system.JoinPath(segments), _ReferenceJoinPath(segments)
            )

    # TODO: add tests for Open function.

    def testSplitPath(self):
        """Test the split path functionality."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )

        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        expected_path_segments = ["test1", "test2", "test3"]

        path_segments = test_file_system.SplitPath("/test1/test2/test3")
        self.assertEqual(path_segments, expected_path_segments)

        path_segments = test_file_system.SplitPath("/test1/test2/test3/")
        self.assertEqual(path_segments, expected_path_segments)

        path_segments = test_file_system.SplitPath("/test1///test2/test3")
        self.assertEqual(path_segments, expected_path_segments)

    def testOpenAndPathHelpers(self):
        """Tests FileSystem.Open errors, GetDataStreamByPathSpec,
        GetFileObjectByPathSpec."""
        # Missing path_spec raises ValueError; unsupported mode raises ValueError;
        # already open raises OSError.
        file_system_no_path_spec = TestFileSystem(self._resolver_context, None)
        with self.assertRaises(ValueError):
            file_system_no_path_spec.Open()

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        with self.assertRaises(ValueError):
            file_system_no_path_spec.Open(path_spec=path_spec, mode="wb")

        file_system_no_path_spec.Open(path_spec=path_spec)
        with self.assertRaises(OSError):
            file_system_no_path_spec.Open()

        # GetDataStreamByPathSpec / GetFileObjectByPathSpec missing vs present.
        self.assertIsNone(file_system_no_path_spec.GetDataStreamByPathSpec(path_spec))
        self.assertIsNone(file_system_no_path_spec.GetFileObjectByPathSpec(path_spec))

        fake_entry = types.SimpleNamespace(
            GetDataStream=lambda name: f"ds:{name!s}",
            GetFileObject=lambda: "file_object",
        )
        setattr(
            file_system_no_path_spec,
            "GetFileEntryByPathSpec",
            lambda _path_spec: fake_entry,
        )
        self.assertEqual(
            file_system_no_path_spec.GetDataStreamByPathSpec(path_spec), "ds:"
        )
        self.assertEqual(
            file_system_no_path_spec.GetFileObjectByPathSpec(path_spec), "file_object"
        )

        # GetPathSegmentAndSuffix when base_path/path is None, doesn't match,
        # or shares a name prefix without a path separator boundary.
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix(None, "/a"), (None, None)
        )
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix("/a", "/b"), (None, None)
        )
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix("dir", "dir2/file.txt"),
            (None, None),
        )
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix("dir", "dirx"),
            (None, None),
        )
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix("dir", "dir"),
            ("", ""),
        )
        self.assertEqual(
            file_system_no_path_spec.GetPathSegmentAndSuffix("dir", "dir/sub/a.txt"),
            ("sub", "a.txt"),
        )
        self.assertEqual(file_system_no_path_spec.BasenamePath("/dir//"), "dir")
        self.assertEqual(file_system_no_path_spec.DirnamePath("//file.txt"), "")
        self.assertEqual(file_system_no_path_spec.DirnamePath("/dir//file.txt"), "/dir")

    def testDirnamePathOfRoot(self):
        """Test the DirnamePath function on the root."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        self.assertIsNone(test_file_system.DirnamePath("/"))
        self.assertEqual(test_file_system.DirnamePath("/file"), "")

    def testGetPathSegmentAndSuffixOfDirectoryPath(self):
        """Test GetPathSegmentAndSuffix on the base path with a separator."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        result = test_file_system.GetPathSegmentAndSuffix("/a", "/a/")
        self.assertEqual(result, ("", ""))

    def testGetMetadataExtents(self):
        """Test the GetMetadataExtents function."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        test_file_system = TestFileSystem(self._resolver_context, path_spec)

        self.assertEqual(test_file_system.GetMetadataExtents(), [])


if __name__ == "__main__":
    unittest.main()
