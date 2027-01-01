"""Shared test case."""

import importlib.util
import os
import sys
import unittest

# The path to top of the source tree.
PROJECT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# The paths below are all derived from the project path directory.
# They are enumerated explicitly here so that they can be overwritten for
# compatibility with different build systems.
TEST_DATA_PATH = os.path.join(PROJECT_PATH, "test_data")


def ImportModuleCopy(module, replaced_modules):
    """Imports a separate copy of a module with some of its imports replaced.

    This allows to test code that depends on what can be imported, without
    changing the module that other tests use.

    Args:
      module (module): module to import a copy of.
      replaced_modules (dict[str, object]): replacement per module name, where
          None causes an ImportError when the module is imported.

    Returns:
      module: copy of the module.
    """
    specification = importlib.util.spec_from_file_location(
        f"{module.__name__:s}_copy", module.__file__
    )
    module_copy = importlib.util.module_from_spec(specification)

    original_modules = {
        name: sys.modules[name] for name in replaced_modules if name in sys.modules
    }
    sys.modules.update(replaced_modules)
    try:
        specification.loader.exec_module(module_copy)
    finally:
        for name in replaced_modules:
            sys.modules.pop(name, None)
        sys.modules.update(original_modules)

    return module_copy


class BaseTestCase(unittest.TestCase):
    """The base test case."""

    # Show full diff results.
    maxDiff = None

    def _assertSubFileEntries(self, file_entry, expected_sub_file_entry_names):
        """Asserts that sub file entries have match the expected names.

        Args:
          file_entry (FileEntry): file entry.
          expected_sub_file_entry_names (list[str]): expected sub file entry names.
        """
        self.assertEqual(
            file_entry.number_of_sub_file_entries, len(expected_sub_file_entry_names)
        )

        sub_file_entry_names = []
        for sub_file_entry in file_entry.sub_file_entries:
            sub_file_entry_names.append(sub_file_entry.name)

        self.assertEqual(
            sorted(sub_file_entry_names), sorted(expected_sub_file_entry_names)
        )

    def _GetTestFilePath(self, path_segments):
        """Retrieves the path of a test file in the test data directory.

        Args:
          path_segments (list[str]): path segments inside the test data directory.

        Returns:
          str: path of the test file.
        """
        # Note that we need to pass the individual path segments to os.path.join
        # and not a list.
        return os.path.join(TEST_DATA_PATH, *path_segments)

    def _SkipIfPathNotExists(self, path):
        """Skips the test if the path does not exist.

        Args:
          path (str): path of a test file.

        Raises:
          SkipTest: if the path does not exist and the test should be skipped.
        """
        if not os.path.exists(path):
            filename = os.path.basename(path)
            if getattr(unittest, "fail_unless_has_test_file", False):
                self.fail(f"missing test file: {filename:s}")
            raise unittest.SkipTest(f"missing test file: {filename:s}")


class TestVolume:
    """Stand-in for a volume object of a file system library that records calls.

    Attributes:
      calls (list[tuple[str, object]]): names and arguments of the calls.
    """

    def __init__(self, file_entry=None, error=None):
        """Initializes a test volume.

        Args:
          file_entry (Optional[object]): file entry returned by the lookups.
          error (Optional[Exception]): error raised by the lookups.
        """
        super().__init__()
        self._error = error
        self._file_entry = file_entry
        self.calls = []

    def _Lookup(self, name, argument=None):
        """Records a lookup and returns the file entry or raises the error.

        Args:
          name (str): name of the lookup.
          argument (Optional[object]): argument of the lookup.

        Returns:
          object: file entry or None if not set.

        Raises:
          Exception: the error, if set.
        """
        self.calls.append((name, argument))
        if self._error:
            raise self._error
        return self._file_entry

    # Note: that the following functions do not follow the style guide
    # because they are part of the volume object interface.
    # pylint: disable=invalid-name

    def close(self):
        """Closes the volume."""
        self.calls.append(("close", None))

    def get_file_entry(self, mft_entry):
        """Retrieves a file entry by MFT entry.

        Args:
          mft_entry (int): MFT entry.

        Returns:
          object: file entry or None if not set.
        """
        return self._Lookup("entry", mft_entry)

    def get_file_entry_by_identifier(self, identifier):
        """Retrieves a file entry by identifier.

        Args:
          identifier (int): identifier.

        Returns:
          object: file entry or None if not set.
        """
        return self._Lookup("identifier", identifier)

    def get_file_entry_by_inode(self, inode):
        """Retrieves a file entry by inode.

        Args:
          inode (int): inode.

        Returns:
          object: file entry or None if not set.
        """
        return self._Lookup("inode", inode)

    def get_file_entry_by_path(self, path):
        """Retrieves a file entry by path.

        Args:
          path (str): path.

        Returns:
          object: file entry or None if not set.
        """
        return self._Lookup("path", path)

    def get_file_system_format(self):
        """Retrieves the file system format, which is not available."""
        return None

    def get_root_directory(self):
        """Retrieves the root directory.

        Returns:
          object: file entry or None if not set.
        """
        return self._Lookup("root")

    def open_file_object(self, _file_object):
        """Opens the volume using a file-like object."""

    def open_physical_volume_files_as_file_objects(self, _file_objects):
        """Opens the physical volumes, which fails if an error is set."""
        self._Lookup("physical volumes")
