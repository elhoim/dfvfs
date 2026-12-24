#!/usr/bin/env python3
"""Tests for the COMPRESS (.Z) decompressor object."""

import unittest

from dfvfs.compression import compress_decompressor
from dfvfs.lib import errors

from tests.compress import test_lib


class CompressDecompressorTestCase(test_lib.DecompressorTestCase):
    """Tests for the COMPRESS (.Z) decompressor object."""

    # Data compressed with the ncompress version 5.0 compress utility.
    _COMPRESSED_DATA = b"\x1f\x9d\x90T\xd0\xa4\x99\x03b \x880 \xe8\x94\x99C\xc7\x05"

    def _PackCodes(self, codes, code_size):
        """Packs codes in groups of 8, where the last group is padded.

        Args:
          codes (list[int]): codes.
          code_size (int): size of a code in bits.

        Returns:
          bytes: packed codes.
        """
        number_of_groups = (len(codes) + 7) // 8
        packed_codes = 0
        for code_index, code in enumerate(codes):
            packed_codes |= code << (code_index * code_size)

        return packed_codes.to_bytes(number_of_groups * code_size, "little")

    def testDecompress(self):
        """Tests the Decompress method."""
        decompressor = compress_decompressor.CompressDecompressor()
        self.assertTrue(decompressor.needs_input)

        uncompressed_data, remaining_compressed_data = decompressor.Decompress(
            self._COMPRESSED_DATA
        )
        self.assertEqual(uncompressed_data, b"This is a test.")
        self.assertEqual(remaining_compressed_data, b"")
        self.assertTrue(decompressor.needs_input)
        self.assertFalse(decompressor.eof)

        # Data that contains codes that are used before they are in the code table.
        decompressor = compress_decompressor.CompressDecompressor()
        uncompressed_data, _ = decompressor.Decompress(b"\x1f\x9d\x90a\x02\n\x1cH\x90 ")
        self.assertEqual(uncompressed_data, b"a" * 20)

        # Compressed stream of an empty file.
        decompressor = compress_decompressor.CompressDecompressor()
        uncompressed_data, _ = decompressor.Decompress(b"\x1f\x9d\x90")
        self.assertEqual(uncompressed_data, b"")
        self.assertTrue(decompressor.needs_input)

    def testDecompressInParts(self):
        """Tests the Decompress method with split input and a maximum length."""
        test_path = self._GetTestFilePath(["syslog.Z"])
        self._SkipIfPathNotExists(test_path)

        with open(test_path, "rb") as file_object:
            compressed_data = file_object.read()

        test_path = self._GetTestFilePath(["syslog"])
        self._SkipIfPathNotExists(test_path)

        with open(test_path, "rb") as file_object:
            expected_uncompressed_data = file_object.read()

        for read_size, max_length in (
            (1, None),
            (1, 1),
            (7, 5),
            (len(compressed_data), None),
            (len(compressed_data), 1),
            (len(compressed_data), 100),
        ):
            decompressor = compress_decompressor.CompressDecompressor()

            uncompressed_data_parts = []
            for read_offset in range(0, len(compressed_data), read_size):
                input_data = compressed_data[read_offset : read_offset + read_size]
                while input_data or not decompressor.needs_input:
                    uncompressed_data, input_data = decompressor.Decompress(
                        input_data, max_length=max_length
                    )
                    if max_length:
                        self.assertLessEqual(len(uncompressed_data), max_length)

                    uncompressed_data_parts.append(uncompressed_data)

            self.assertEqual(
                b"".join(uncompressed_data_parts), expected_uncompressed_data
            )

    def testDecompressCodeSizeChange(self):
        """Tests the Decompress method with padding before a code size change."""
        # The clear code resets the code table and is followed by padding.
        compressed_data = b"".join(
            [
                b"\x1f\x9d\x90",
                self._PackCodes([0x61, 0x62, 257, 256], 9),
                self._PackCodes([0x63, 0x64, 257], 9)[:4],
            ]
        )
        for read_size in (1, len(compressed_data)):
            decompressor = compress_decompressor.CompressDecompressor()
            uncompressed_data = b"".join(
                [
                    decompressor.Decompress(
                        compressed_data[read_offset : read_offset + read_size]
                    )[0]
                    for read_offset in range(0, len(compressed_data), read_size)
                ]
            )
            self.assertEqual(uncompressed_data, b"ababcdcd")

        # Without block mode code 256 is a regular code and the code size changes
        # after 257 codes, hence the last group of 9-bit codes is padded.
        codes = [code_index % 256 for code_index in range(257)]
        expected_uncompressed_data = bytes(codes) + b"\x00\x01a\xff\x00"

        # A maximum code size of 9 bits also uses codes of 10 bits.
        for flags in (0x09, 0x10):
            compressed_data = b"".join(
                [
                    bytes([0x1F, 0x9D, flags]),
                    self._PackCodes(codes, 9),
                    self._PackCodes([256, 0x61, 511], 10)[:4],
                ]
            )
            decompressor = compress_decompressor.CompressDecompressor()
            uncompressed_data, _ = decompressor.Decompress(compressed_data)
            self.assertEqual(uncompressed_data, expected_uncompressed_data)

    def testDecompressTruncatedStream(self):
        """Tests the Decompress method with a truncated stream."""
        decompressor = compress_decompressor.CompressDecompressor()
        uncompressed_data, _ = decompressor.Decompress(self._COMPRESSED_DATA[:-2])
        self.assertEqual(uncompressed_data, b"This is a tes")

        decompressor = compress_decompressor.CompressDecompressor()
        uncompressed_data, _ = decompressor.Decompress(self._COMPRESSED_DATA[:2])
        self.assertEqual(uncompressed_data, b"")
        self.assertTrue(decompressor.needs_input)

    def testDecompressCorruptStream(self):
        """Tests the Decompress method with a corrupt stream."""
        for compressed_data in (
            # Unsupported signature.
            b"This is a test.",
            # Unsupported maximum code size of 8 and 17 bits.
            b"\x1f\x9d\x88" + self._PackCodes([0x61], 9),
            b"\x1f\x9d\x91" + self._PackCodes([0x61], 9),
            # The first code is not a single byte.
            b"\x1f\x9d\x90" + self._PackCodes([257], 9),
            b"\x1f\x9d\x10" + self._PackCodes([256], 9),
            # The first code after a clear code is not a single byte.
            b"\x1f\x9d\x90"
            + self._PackCodes([0x61, 0x62, 256], 9)
            + self._PackCodes([257], 9),
            # The code is not in the code table.
            b"\x1f\x9d\x90" + self._PackCodes([0x61, 258], 9),
        ):
            decompressor = compress_decompressor.CompressDecompressor()
            with self.assertRaises(errors.BackEndError):
                decompressor.Decompress(compressed_data)


if __name__ == "__main__":
    unittest.main()
