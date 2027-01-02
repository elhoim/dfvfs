#!/usr/bin/env python3
"""Tests for the decrypter interface."""

import unittest

from dfvfs.encryption import aes_decrypter
from dfvfs.encryption import decrypter
from dfvfs.lib import definitions

from tests.encryption import test_lib


class DecrypterTestCase(test_lib.DecrypterTestCase):
    """Tests for the decrypter interface."""

    def testInitialize(self):
        """Tests the __init__ method."""
        test_decrypter = decrypter.Decrypter()
        self.assertIsNotNone(test_decrypter)

        with self.assertRaises(ValueError):
            decrypter.Decrypter(key=b"test1")

    def testDefaultDecryptedSizeAndKeyType(self):
        """Tests the default decrypted size and an unsupported key type."""

        class _TestDecrypter(decrypter.Decrypter):
            """Decrypter that returns the data as is."""

            ENCRYPTION_METHOD = "test"

            def Decrypt(self, encrypted_data, finalize=False):
                """Decrypts the encrypted data."""
                return encrypted_data, b""

        self.assertIsNone(_TestDecrypter().GetDecryptedSize(16))

        with self.assertRaisesRegex(TypeError, "Unsupported key type"):
            aes_decrypter.AESDecrypter(
                cipher_mode=definitions.ENCRYPTION_MODE_ECB, key="This is a key123"
            )


if __name__ == "__main__":
    unittest.main()
