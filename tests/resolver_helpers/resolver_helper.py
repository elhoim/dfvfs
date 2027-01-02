#!/usr/bin/env python3
"""Tests for the resolver helper interface."""

import unittest

from dfvfs.resolver_helpers import resolver_helper

from tests import test_lib as shared_test_lib


class ResolverHelperTest(shared_test_lib.BaseTestCase):
    """Tests the resolver helper interface."""

    def testInitializeWithoutTypeIndicator(self):
        """Tests the initialization of a helper without a type indicator."""

        class _TestResolverHelper(resolver_helper.ResolverHelper):
            """Resolver helper without a type indicator."""

            def NewFileObject(self, resolver_context, path_spec):
                """Creates a new file-like object."""
                return None

            def NewFileSystem(self, resolver_context, path_spec):
                """Creates a new file system object."""
                return None

        with self.assertRaisesRegex(ValueError, "Missing type indicator"):
            _TestResolverHelper()


if __name__ == "__main__":
    unittest.main()
