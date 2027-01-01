#!/usr/bin/env python3
"""Tests for the helper functions for Apple File System (APFS) support."""

import unittest

from dfvfs.credentials import keychain
from dfvfs.lib import apfs_helper
from dfvfs.lib import definitions
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.resolver import resolver

from tests import test_lib as shared_test_lib


class APFSContainerHelperTest(shared_test_lib.BaseTestCase):
    """Tests for the helper functions for Apple File System (APFS) support."""

    _APFS_PASSWORD = "apfs-TEST"

    def testAPFSUnlockVolumeOnAPFS(self):
        """Tests the APFSUnlockVolume function on an APFS image."""
        resolver_context = context.Context()

        test_path = self._GetTestFilePath(["apfs.raw"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        test_raw_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=test_os_path_spec
        )
        test_apfs_container_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APFS_CONTAINER,
            location="/apfs1",
            parent=test_raw_path_spec,
        )

        container_file_entry = resolver.Resolver.OpenFileEntry(
            test_apfs_container_path_spec, resolver_context=resolver_context
        )
        fsapfs_volume = container_file_entry.GetAPFSVolume()

        is_unlocked = apfs_helper.APFSUnlockVolume(
            fsapfs_volume, test_apfs_container_path_spec, resolver.Resolver.key_chain
        )
        self.assertTrue(is_unlocked)

    def testAPFSUnlockVolumeOnEncryptedAPFS(self):
        """Tests the APFSUnlockVolume function on an encrypted APFS image."""
        resolver.Resolver.key_chain.Empty()

        resolver_context = context.Context()

        test_path = self._GetTestFilePath(["apfs_encrypted.dmg"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        test_raw_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_RAW, parent=test_os_path_spec
        )
        test_tsk_partition_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_TSK_PARTITION,
            location="/p1",
            parent=test_raw_path_spec,
        )
        test_apfs_container_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APFS_CONTAINER,
            location="/apfs1",
            parent=test_tsk_partition_path_spec,
        )

        container_file_entry = resolver.Resolver.OpenFileEntry(
            test_apfs_container_path_spec, resolver_context=resolver_context
        )
        fsapfs_volume = container_file_entry.GetAPFSVolume()

        is_unlocked = apfs_helper.APFSUnlockVolume(
            fsapfs_volume, test_apfs_container_path_spec, resolver.Resolver.key_chain
        )
        self.assertFalse(is_unlocked)

        # Embedded NUL in password returns False instead of raising ValueError.
        resolver.Resolver.key_chain.SetCredential(
            test_apfs_container_path_spec, "password", "bad\x00pass"
        )
        self.assertFalse(
            apfs_helper.APFSUnlockVolume(
                fsapfs_volume,
                test_apfs_container_path_spec,
                resolver.Resolver.key_chain,
            )
        )

        resolver.Resolver.key_chain.SetCredential(
            test_apfs_container_path_spec, "password", self._APFS_PASSWORD
        )

        is_unlocked = apfs_helper.APFSUnlockVolume(
            fsapfs_volume, test_apfs_container_path_spec, resolver.Resolver.key_chain
        )
        self.assertTrue(is_unlocked)

    def testAPFSUnlockVolumeWithInvalidCredentials(self):
        """Tests APFSUnlockVolume with credentials that the volume rejects."""

        class _RejectingVolume:
            """Locked APFS volume that rejects every credential."""

            # pylint: disable=invalid-name

            def __init__(self):
                """Initializes a locked volume."""
                super().__init__()
                self.credentials = []

            def is_locked(self):
                """Determines if the volume is locked."""
                return True

            def set_password(self, password):
                """Rejects the password."""
                self.credentials.append(password)
                raise ValueError("invalid password")

            def set_recovery_password(self, recovery_password):
                """Rejects the recovery password."""
                self.credentials.append(recovery_password)
                raise ValueError("invalid recovery password")

            def unlock(self):
                """Unlocks the volume, which must not be tried."""
                raise AssertionError("unlock must not be called")

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_APFS_CONTAINER,
            location="/apfs1",
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_FAKE, location="/"
            ),
        )
        for name in ("password", "recovery_password"):
            # A value with a NUL character is not passed to the volume.
            for value, expected_credentials in (
                ("wrong", ["wrong"]),
                ("bad\x00value", []),
            ):
                key_chain = keychain.KeyChain()
                key_chain.SetCredential(path_spec, name, value)

                volume = _RejectingVolume()
                is_unlocked = apfs_helper.APFSUnlockVolume(volume, path_spec, key_chain)
                self.assertFalse(is_unlocked, name)
                self.assertEqual(volume.credentials, expected_credentials)


if __name__ == "__main__":
    unittest.main()
