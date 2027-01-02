#!/usr/bin/env python3
"""Tests for the serializer object implementation using JSON."""

import os
import sys
import types
import unittest

from dfvfs.lib import definitions
from dfvfs.path import cs_path_spec
from dfvfs.path import encrypted_stream_path_spec
from dfvfs.path import fake_path_spec
from dfvfs.path import gpt_path_spec
from dfvfs.path import keramics_path_spec
from dfvfs.path import os_path_spec
from dfvfs.path import qcow_path_spec
from dfvfs.path import raw_path_spec
from dfvfs.path import sqlite_blob_path_spec
from dfvfs.path import tsk_partition_path_spec
from dfvfs.path import tsk_path_spec
from dfvfs.path import vshadow_path_spec
from dfvfs.serializer import json_serializer as serializer

from tests import test_lib as shared_test_lib

try:
    from pykeramics import vfs as keramics_vfs
except ImportError:
    keramics_vfs = None


class JsonPathSpecSerializerTest(shared_test_lib.BaseTestCase):
    """Tests for the JSON path specification serializer."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        test_file = self._GetTestFilePath(["ext2.qcow2"])
        self._os_path_spec = os_path_spec.OSPathSpec(location=test_file)
        self._qcow_path_spec = qcow_path_spec.QCOWPathSpec(parent=self._os_path_spec)
        self._vshadow_path_spec = vshadow_path_spec.VShadowPathSpec(
            store_index=1, parent=self._qcow_path_spec
        )
        self._tsk_path_spec = tsk_path_spec.TSKPathSpec(
            inode=16,
            location="/a_directory/another_file",
            parent=self._vshadow_path_spec,
        )

        self._tsk_path_spec_dict = {
            "inode": 16,
            "location": "/a_directory/another_file",
            "parent": {
                "store_index": 1,
                "parent": {"parent": {"location": os.path.abspath(test_file)}},
            },
        }

    def testReadAndWriteSerialized(self):
        """Test the ReadSerialized and WriteSerialized function."""
        serialized_path_spec = serializer.JsonPathSpecSerializer.WriteSerialized(
            self._tsk_path_spec
        )

        self.assertIsNotNone(serialized_path_spec)

        path_spec = serializer.JsonPathSpecSerializer.ReadSerialized(
            serialized_path_spec
        )

        self.assertIsNotNone(path_spec)

        path_spec_dict = path_spec.CopyToDict()
        self.assertEqual(
            sorted(path_spec_dict.items()), sorted(self._tsk_path_spec_dict.items())
        )

        # SQLiteBlobPathSpec with row_condition tuple round-trips via JSON list.
        blob_path_spec = sqlite_blob_path_spec.SQLiteBlobPathSpec(
            column_name="col",
            row_condition=("id", "==", 1),
            table_name="tbl",
            parent=self._os_path_spec,
        )
        serialized_blob = serializer.JsonPathSpecSerializer.WriteSerialized(
            blob_path_spec
        )
        deserialized_blob = serializer.JsonPathSpecSerializer.ReadSerialized(
            serialized_blob
        )
        self.assertEqual(deserialized_blob.row_condition, ("id", "==", 1))

        # GPT entry_index, TSK partition sector_size, and CS encrypted_root_plist
        # survive JSON serialization round-trips.
        gpt_spec = gpt_path_spec.GPTPathSpec(entry_index=0, parent=self._os_path_spec)
        round_tripped_gpt = serializer.JsonPathSpecSerializer.ReadSerialized(
            serializer.JsonPathSpecSerializer.WriteSerialized(gpt_spec)
        )
        self.assertEqual(round_tripped_gpt.entry_index, 0)

        tsk_part_spec = tsk_partition_path_spec.TSKPartitionPathSpec(
            part_index=1, sector_size=4096, parent=self._os_path_spec
        )
        round_tripped_tsk_part = serializer.JsonPathSpecSerializer.ReadSerialized(
            serializer.JsonPathSpecSerializer.WriteSerialized(tsk_part_spec)
        )
        self.assertEqual(round_tripped_tsk_part.sector_size, 4096)

        cs_spec = cs_path_spec.CSPathSpec(
            encrypted_root_plist="/root.plist",
            volume_index=0,
            parent=self._os_path_spec,
        )
        round_tripped_cs = serializer.JsonPathSpecSerializer.ReadSerialized(
            serializer.JsonPathSpecSerializer.WriteSerialized(cs_spec)
        )
        self.assertEqual(round_tripped_cs.encrypted_root_plist, "/root.plist")

        # EncryptedStreamPathSpec with bytes key and IV round-trips cleanly.
        encrypted_spec = encrypted_stream_path_spec.EncryptedStreamPathSpec(
            cipher_mode=definitions.ENCRYPTION_MODE_CBC,
            encryption_method=definitions.ENCRYPTION_METHOD_AES,
            initialization_vector=b"\x01\x02\x03\x04\x05\x06\x07\x08" * 2,
            key=b"\xaa\xbb\xcc\xdd\xee\xff\x00\x11" * 2,
            parent=self._os_path_spec,
        )
        round_tripped_encrypted = serializer.JsonPathSpecSerializer.ReadSerialized(
            serializer.JsonPathSpecSerializer.WriteSerialized(encrypted_spec)
        )
        self.assertEqual(round_tripped_encrypted.key, encrypted_spec.key)
        self.assertEqual(
            round_tripped_encrypted.initialization_vector,
            encrypted_spec.initialization_vector,
        )

        # Error conditions: missing __type__, non-object JSON, invalid fields,
        # and non-PathSpec object.
        for bad_json in (
            "{}",
            "null",
            "123",
            "[]",
            '{"__type__": "PathSpec"}',
            '{"__type__": "PathSpec", "type_indicator": null}',
            '{"__type__": "PathSpec", "type_indicator": "SQLITE_BLOB", '
            '"row_condition": null}',
            '{"__type__": "PathSpec", "type_indicator": "SQLITE_BLOB", '
            '"table_name": 123, "column_name": "c", "row_index": 0}',
            '{"__type__": "PathSpec", "type_indicator": "SQLITE_BLOB", '
            '"table_name": "t", "column_name": "c", '
            '"row_condition": ["id", "==", [1, 2]]}',
            '{"__type__": "PathSpec", "type_indicator": "OS", '
            '"location": {"__type__": "bytes", "stream": "2f746d70"}}',
            '{"__type__": "PathSpec", "type_indicator": "MOUNT", "identifier": 1}',
            '{"__type__": "PathSpec", "type_indicator": "APFS", "identifier": true}',
            '{"__type__": "PathSpec", "type_indicator": "APFS", "identifier": "abc"}',
            '{"__type__": "PathSpec", "type_indicator": "DATA_RANGE", '
            '"range_offset": "0", "range_size": 10}',
            '{"__type__": "PathSpec", "type_indicator": "EXT", "inode": true}',
            '{"__type__": "PathSpec", "type_indicator": "BDE", "password": 123}',
            '{"__type__": "PathSpec", "type_indicator": "ENCRYPTED_STREAM", '
            '"encryption_method": "aes", "key": [1, 2]}',
            '{"__type__": "PathSpec", "type_indicator": "RAW", "parent": "not_a_spec"}',
            '{"__type__": "PathSpec", "type_indicator": "KERAMICS", '
            '"location": "/etc/passwd"}',
        ):
            with self.assertRaises(TypeError):
                serializer.JsonPathSpecSerializer.ReadSerialized(bad_json)

        with self.assertRaises(TypeError):
            serializer.JsonPathSpecSerializer.WriteSerialized(object())
        with self.assertRaises(TypeError):
            serializer.JsonPathSpecSerializer.WriteSerialized({"a": 1})
        with self.assertRaises(TypeError):
            serializer.JsonPathSpecSerializer.WriteSerialized(
                [os_path_spec.OSPathSpec(location="/a")]
            )

        # KeramicsPathSpec with pykeramics.vfs.VfsLocation round-trips via JSON.
        try:
            # pylint: disable=import-outside-toplevel
            from pykeramics import vfs as pykeramics_vfs
        except ImportError:
            pykeramics_vfs = None

        if pykeramics_vfs is not None:
            os_loc = pykeramics_vfs.VfsLocation.new_base_from_string(
                pykeramics_vfs.VfsType.OS, "/tmp/test.raw"
            )
            ext_loc = os_loc.new_with_layer_from_string(
                pykeramics_vfs.VfsType.EXT, "/passwords.txt"
            )
            keramics_spec = keramics_path_spec.KeramicsPathSpec(
                location=ext_loc,
                data_stream="ads",
            )
            serialized_keramics = serializer.JsonPathSpecSerializer.WriteSerialized(
                keramics_spec
            )
            restored_keramics = serializer.JsonPathSpecSerializer.ReadSerialized(
                serialized_keramics
            )
            self.assertEqual(restored_keramics, keramics_spec)
            self.assertEqual(restored_keramics.data_stream, "ads")
            self.assertEqual(
                restored_keramics.location.to_string(), ext_loc.to_string()
            )

            # Excessively deep KeramicsVfsLocation layers list is rejected.
            deep_keramics_json = (
                '{"__type__":"PathSpec","type_indicator":"KERAMICS","location":'
                '{"__type__":"KeramicsVfsLocation","layers":[["OS","/"]'
                + ',["RAW","/"]' * 300
                + "]}}"
            )
            with self.assertRaises(ValueError):
                serializer.JsonPathSpecSerializer.ReadSerialized(deep_keramics_json)

            # Cyclic fake VfsLocation parent is rejected during encoding.
            class VfsLocation:  # pylint: disable=invalid-name
                """Synthetic cyclic VfsLocation for encoder guard testing."""

                parent = None

                def to_string(self):
                    """Returns string representation."""
                    return "OS: /"

            cyclic_loc = VfsLocation()
            cyclic_loc.parent = cyclic_loc
            cyclic_keramics_spec = keramics_path_spec.KeramicsPathSpec(
                location=cyclic_loc
            )
            with self.assertRaises(ValueError):
                serializer.JsonPathSpecSerializer.WriteSerialized(cyclic_keramics_spec)

        # Deep PathSpec chains do not raise RecursionError in comparable,
        # CopyToDict, or Context caching; deeply nested JSON raises ValueError.
        deep_spec = os_path_spec.OSPathSpec(location="/deep")
        for _ in range(600):
            deep_spec = raw_path_spec.RawPathSpec(parent=deep_spec)
        self.assertIn("type: OS", deep_spec.comparable)
        deep_dict = deep_spec.CopyToDict()
        self.assertIn("parent", deep_dict)
        with self.assertRaises(ValueError):
            serializer.JsonPathSpecSerializer.WriteSerialized(deep_spec)

        # Circular PathSpec parent raises ValueError instead of looping forever.
        cyclic_spec = os_path_spec.OSPathSpec(location="/cyclic")
        cyclic_spec.parent = cyclic_spec
        with self.assertRaises(ValueError):
            serializer.JsonPathSpecSerializer.WriteSerialized(cyclic_spec)

        deep_json = (
            '{"__type__":"PathSpec","type_indicator":"RAW","parent":' * 300
            + '{"__type__":"PathSpec","type_indicator":"OS","location":"/a"}'
            + "}" * 300
        )
        with self.assertRaises(ValueError):
            serializer.JsonPathSpecSerializer.ReadSerialized(deep_json)

    def testReadSerializedInvalidBytes(self):
        """Tests ReadSerialized with a bytes value that is not valid base64."""
        for value in ("not base64!", "\\u00e9"):
            json_string = f'{{"__type__": "bytes", "value": "{value:s}"}}'
            with self.assertRaisesRegex(TypeError, "Invalid serialized bytes value"):
                serializer.JsonPathSpecSerializer.ReadSerialized(json_string)

    def testReadSerializedKeramicsLocationWithoutPyKeramics(self):
        """Tests ReadSerialized of a Keramics location without pykeramics."""
        json_string = (
            '{"__type__": "KeramicsVfsLocation", "layers": [["OS", "/image.raw"]]}'
        )
        original_module = sys.modules.get("pykeramics")
        # A None entry makes the import of the module raise ImportError.
        sys.modules["pykeramics"] = None
        try:
            with self.assertRaisesRegex(TypeError, "without pykeramics"):
                serializer.JsonPathSpecSerializer.ReadSerialized(json_string)
        finally:
            if original_module is None:
                del sys.modules["pykeramics"]
            else:
                sys.modules["pykeramics"] = original_module

    @unittest.skipIf(keramics_vfs is None, "requires pykeramics")
    def testReadSerializedInvalidKeramicsLocation(self):
        """Tests ReadSerialized with invalid Keramics location layers."""
        test_cases = (
            ("null", "Invalid serialized KeramicsVfsLocation value"),
            ("[]", "Invalid serialized KeramicsVfsLocation value"),
            ('[["OS"]]', "Invalid serialized KeramicsVfsLocation layer"),
            ('[["OS", 1]]', "Invalid serialized KeramicsVfsLocation layer"),
            ('[["BOGUS", "/"]]', "Unsupported Keramics VFS type: BOGUS"),
        )
        for layers, message in test_cases:
            json_string = f'{{"__type__": "KeramicsVfsLocation", "layers": {layers:s}}}'
            with self.assertRaisesRegex(TypeError, message):
                serializer.JsonPathSpecSerializer.ReadSerialized(json_string)

    def testGetKeramicsVfsTypesByLabel(self):
        """Tests that VFS types that cannot be used as a base are skipped."""

        def _NewBaseFromString(vfs_type, _path):
            """Creates a base location, which only works for the OS type."""
            if vfs_type != 1:
                raise RuntimeError("unsupported")

            return types.SimpleNamespace(to_string=lambda: "OS: /")

        fake_pykeramics_vfs = types.SimpleNamespace(
            VfsLocation=types.SimpleNamespace(new_base_from_string=_NewBaseFromString),
            VfsType=types.SimpleNamespace(Layer=2, Os=1),
        )
        decoder_class = serializer._PathSpecJsonDecoder
        original_cache = decoder_class._KERAMICS_VFS_TYPES_BY_LABEL
        decoder_class._KERAMICS_VFS_TYPES_BY_LABEL = None
        try:
            vfs_types = decoder_class._GetKeramicsVfsTypesByLabel(fake_pykeramics_vfs)
        finally:
            decoder_class._KERAMICS_VFS_TYPES_BY_LABEL = original_cache

        self.assertEqual(vfs_types, {"OS": 1})

    def testReadSerializedInvalidRowCondition(self):
        """Tests ReadSerialized with a row condition that has no column name."""
        json_string = (
            '{"__type__": "PathSpec", "type_indicator": "SQLITE_BLOB", '
            '"row_condition": [1, "==", 1]}'
        )
        with self.assertRaisesRegex(TypeError, "Invalid row_condition value"):
            serializer.JsonPathSpecSerializer.ReadSerialized(json_string)

    def testEncodeDeepKeramicsLocation(self):
        """Tests encoding a Keramics location with too many layers."""

        class VfsLocation:
            """Location with a parent."""

            # pylint: disable=invalid-name

            def __init__(self, parent=None):
                """Initializes a location."""
                self.parent = parent

            def to_string(self):
                """Retrieves the string representation."""
                return "OS: /"

        location = VfsLocation()
        for _ in range(256):
            location = VfsLocation(parent=location)

        with self.assertRaisesRegex(ValueError, "layer depth exceeded"):
            serializer._PathSpecJsonEncoder()._EncodeValue(location)

    def testEncodeInvalidPathSpec(self):
        """Tests encoding objects that are not a valid path specification."""
        encoder = serializer._PathSpecJsonEncoder()
        with self.assertRaises(TypeError):
            encoder.default("/image.raw")

        path_spec = os_path_spec.OSPathSpec(location="/image.raw")
        path_spec.parent = "/"
        with self.assertRaises(TypeError):
            encoder.default(path_spec)

        path_spec = fake_path_spec.FakePathSpec(location="/")
        path_spec.parent = path_spec
        with self.assertRaisesRegex(ValueError, "Circular"):
            encoder.default(path_spec)

    def testRecursionErrors(self):
        """Tests that a RecursionError of the JSON module is raised as ValueError."""

        def _Raise(*_args, **_kwargs):
            """Raises a RecursionError."""
            raise RecursionError("too deep")

        class _Decoder(serializer._PathSpecJsonDecoder):
            """Decoder that exceeds the recursion limit."""

            decode = _Raise

        class _Encoder(serializer._PathSpecJsonEncoder):
            """Encoder that exceeds the recursion limit."""

            default = _Raise

        original_decoder = serializer._PathSpecJsonDecoder
        original_encoder = serializer._PathSpecJsonEncoder
        serializer._PathSpecJsonDecoder = _Decoder
        serializer._PathSpecJsonEncoder = _Encoder
        try:
            with self.assertRaisesRegex(ValueError, "nesting depth exceeded"):
                serializer.JsonPathSpecSerializer.ReadSerialized("{}")

            with self.assertRaisesRegex(ValueError, "nesting depth exceeded"):
                serializer.JsonPathSpecSerializer.WriteSerialized(
                    fake_path_spec.FakePathSpec(location="/")
                )
        finally:
            serializer._PathSpecJsonDecoder = original_decoder
            serializer._PathSpecJsonEncoder = original_encoder

    @unittest.skipIf(keramics_vfs is None, "requires pykeramics")
    def testReadSerializedKeramicsLocationThatIsRejected(self):
        """Tests ReadSerialized of a location that pykeramics rejects."""

        def _NewBaseFromString(_vfs_type, _path):
            """Raises a RuntimeError."""
            raise RuntimeError("rejected path")

        decoder_class = serializer._PathSpecJsonDecoder
        # Determine the VFS types before the location class is replaced.
        decoder_class._GetKeramicsVfsTypesByLabel(keramics_vfs)
        json_string = (
            '{"__type__": "KeramicsVfsLocation", "layers": [["OS", "/image.raw"]]}'
        )

        original_location = keramics_vfs.VfsLocation
        keramics_vfs.VfsLocation = types.SimpleNamespace(
            new_base_from_string=_NewBaseFromString
        )
        try:
            with self.assertRaisesRegex(TypeError, "rejected path"):
                serializer.JsonPathSpecSerializer.ReadSerialized(json_string)
        finally:
            keramics_vfs.VfsLocation = original_location


if __name__ == "__main__":
    unittest.main()
