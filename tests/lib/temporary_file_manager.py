#!/usr/bin/env python3
"""Tests for the temporary file manager."""

import os
import tempfile
import unittest

from dfvfs.lib import temporary_file_manager

from tests import test_lib as shared_test_lib


class TemporaryFileManagerTest(shared_test_lib.BaseTestCase):
    """Tests for the temporary file manager."""

    def testCreateAndRemoveTemporaryFile(self):
        """Tests the CreateTemporaryFile and RemoveTemporaryFile functions."""
        manager = temporary_file_manager.TemporaryFileManager

        with manager.CreateTemporaryFile() as file_object:
            path = file_object.name
            file_object.write(b"test")

        with open(path, "rb") as file_object:
            self.assertEqual(file_object.read(), b"test")

        self.assertTrue(manager.RemoveTemporaryFile(path))
        self.assertFalse(os.path.exists(path))

        # A temporary file that no longer exists is not an error.
        self.assertTrue(manager.RemoveTemporaryFile(path))
        self.assertNotIn(path, manager.GetRemovalErrors())

    def testGetRemovalErrors(self):
        """Tests the GetRemovalErrors function."""
        manager = temporary_file_manager.TemporaryFileManager

        # Use a directory since it cannot be removed as a file.
        with tempfile.TemporaryDirectory() as temp_directory:
            self.assertFalse(manager.RemoveTemporaryFile(temp_directory))
            self.assertTrue(manager.GetRemovalErrors().get(temp_directory))

        # The error is no longer tracked after the path has been removed.
        self.assertTrue(manager.RemoveTemporaryFile(temp_directory))
        self.assertNotIn(temp_directory, manager.GetRemovalErrors())


if __name__ == "__main__":
    unittest.main()
