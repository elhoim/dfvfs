#!/usr/bin/env python3
"""Tests for the credentials interface."""

import unittest

from dfvfs.credentials import credentials

from tests import test_lib as shared_test_lib


class Credentials(shared_test_lib.BaseTestCase):
    """Tests the credentials interface."""

    def testInitialize(self):
        """Tests the __init__ function."""
        with self.assertRaises(ValueError):
            credentials.Credentials()

    def testInitializeWithoutCredentials(self):
        """Tests the __init__ function of an implementation without credentials."""

        class _TestCredentials(credentials.Credentials):
            """Credentials that do not define which credentials are supported."""

            TYPE_INDICATOR = "TEST"

        with self.assertRaisesRegex(ValueError, "Missing credentials"):
            _TestCredentials()


if __name__ == "__main__":
    unittest.main()
