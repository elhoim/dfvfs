#!/usr/bin/env python3
"""Tests for the seekable DEFLATE compressed stream."""

import io
import os
import random
import unittest
import zlib

from dfvfs.lib import deflate_stream
from dfvfs.lib import errors

from tests import test_lib as shared_test_lib


class TestBlockData(bytes):
    """Data of a block that keeps track of the size of the copied data.

    Attributes:
      copied_sizes (list[int]): sizes of the data that was copied.
    """

    def __init__(self, unused_data):
        """Initializes data of a block."""
        super().__init__()
        self.copied_sizes = []

    def __getitem__(self, key):
        """Retrieves part of the data.

        Args:
          key (int|slice): index or range of the data.

        Returns:
          int|bytes: part of the data.
        """
        data = super().__getitem__(key)
        if isinstance(key, slice):
            self.copied_sizes.append(len(data))
        return data


class TestFileObject(io.BytesIO):
    """File-like object that keeps track of seeks.

    Attributes:
      seek_offsets (list[int]): offsets passed to seek.
    """

    def __init__(self, data):
        """Initializes a file-like object.

        Args:
          data (bytes): data.
        """
        super().__init__(data)
        self.seek_offsets = []

    # pylint: disable=invalid-name

    def seek(self, offset, whence=os.SEEK_SET):
        """Seeks to an offset within the file-like object.

        Args:
          offset (int): offset to seek to.
          whence (Optional(int)): value that indicates whether offset is an absolute
              or relative position within the file.

        Returns:
          int: new offset.
        """
        self.seek_offsets.append(offset)
        return super().seek(offset, whence)


class SeekableDeflateStreamTest(shared_test_lib.BaseTestCase):
    """Tests for the seekable DEFLATE compressed stream."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        generator = random.Random(0)
        self._uncompressed_data = b"".join(
            generator.randbytes(16) * 4 for _ in range(1024)
        )
        self._checksum = zlib.crc32(self._uncompressed_data)

        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        self._compressed_data = b"".join(
            [compressor.compress(self._uncompressed_data), compressor.flush()]
        )

    def _CreateStream(self, compressed_data, block_size=4096, **kwargs):
        """Creates a stream.

        Args:
          compressed_data (bytes): compressed data.
          block_size (Optional[int]): size of the blocks.
          kwargs (dict[str, object]): keyword arguments of the stream.

        Returns:
          SeekableDeflateStream: stream.
        """
        file_object = TestFileObject(b"".join([b"HEADER", compressed_data, b"FOOTER"]))
        stream = deflate_stream.SeekableDeflateStream(file_object, 6, **kwargs)
        stream._block_size = block_size
        return stream

    def testReadAtOffset(self):
        """Tests the ReadAtOffset function."""
        expected_data = self._uncompressed_data
        data_size = len(expected_data)

        # Test with a block size that is not and that is a divisor of the data size.
        for block_size in (1000, 4096, data_size, 2 * data_size):
            stream = self._CreateStream(self._compressed_data, block_size=block_size)
            setattr(stream, "_MAXIMUM_CACHE_SIZE", 2 * block_size)

            generator = random.Random(1)
            for _ in range(256):
                offset = generator.randrange(data_size)
                size = generator.randrange(8192)
                self.assertEqual(
                    stream.ReadAtOffset(offset, size=size),
                    expected_data[offset : offset + size],
                )
                self.assertLessEqual(len(stream._blocks), 2)

            self.assertEqual(stream.ReadAtOffset(0), expected_data)
            self.assertEqual(stream.ReadAtOffset(data_size, size=16), b"")
            self.assertEqual(stream.ReadAtOffset(data_size + 1), b"")
            self.assertEqual(stream.uncompressed_data_size, data_size)
            self.assertEqual(
                stream.compressed_data_end_offset, 6 + len(self._compressed_data)
            )

        with self.assertRaises(ValueError):
            stream.ReadAtOffset(-1)

        with self.assertRaises(ValueError):
            stream.ReadAtOffset(0, size=-1)

    def testReadAtOffsetWithMaximumNumberOfStates(self):
        """Tests the ReadAtOffset function with a maximum number of states."""
        stream = self._CreateStream(
            self._compressed_data, block_size=512, checksum=self._checksum
        )
        setattr(stream, "_MAXIMUM_NUMBER_OF_STATES", 4)

        self.assertEqual(stream.ReadAtOffset(0), self._uncompressed_data)
        self.assertEqual(stream._block_size, 16384)
        self.assertLessEqual(len(stream._states), 5)

        self.assertEqual(
            stream.ReadAtOffset(40000, size=100), self._uncompressed_data[40000:40100]
        )
        self.assertEqual(
            stream.ReadAtOffset(700, size=100), self._uncompressed_data[700:800]
        )

    def testReadAtOffsetWithoutPrecedingData(self):
        """Tests the ReadAtOffset function does not decompress preceding data again."""
        stream = self._CreateStream(self._compressed_data)
        setattr(stream, "_MAXIMUM_CACHE_SIZE", 0)
        stream.ReadToEnd()

        seek_offsets = stream._file_object.seek_offsets
        seek_offsets.clear()

        self.assertEqual(
            stream.ReadAtOffset(61440, size=16), self._uncompressed_data[61440:61456]
        )
        self.assertEqual(len(seek_offsets), 1)
        self.assertGreater(seek_offsets[0], len(self._compressed_data) // 2)

    def testReadAtOffsetCopiesRequestedData(self):
        """Tests the ReadAtOffset function only copies the requested data."""
        stream = self._CreateStream(self._compressed_data)
        stream.ReadAtOffset(0, size=16)

        block_data = TestBlockData(stream._blocks[0])
        stream._blocks[0] = block_data
        self.assertEqual(
            stream.ReadAtOffset(100, size=16), self._uncompressed_data[100:116]
        )
        self.assertEqual(block_data.copied_sizes, [16])

    def testReadCorruptedData(self):
        """Tests reading corrupted data."""
        # Test with a mismatch of the checksum.
        stream = self._CreateStream(self._compressed_data, checksum=1)
        self.assertEqual(
            stream.ReadAtOffset(0, size=65535), self._uncompressed_data[:65535]
        )
        with self.assertRaises(errors.BackEndError):
            stream.ReadAtOffset(0, size=65536)

        with self.assertRaises(errors.BackEndError):
            stream.ReadToEnd()

        # Test with corrupted compressed data, where 0x07 represents a last DEFLATE
        # block with an unsupported type.
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        compressed_data = b"".join(
            [
                compressor.compress(self._uncompressed_data[:6000]),
                compressor.flush(zlib.Z_FULL_FLUSH),
                b"\x07\xff\xff",
            ]
        )
        stream = self._CreateStream(compressed_data)
        self.assertEqual(
            stream.ReadAtOffset(0, size=5500), self._uncompressed_data[:5500]
        )
        with self.assertRaises(errors.BackEndError):
            stream.ReadAtOffset(5500, size=1000)

        self.assertEqual(
            stream.ReadAtOffset(100, size=16), self._uncompressed_data[100:116]
        )

        # Test with truncated compressed data.
        compressed_data_size = len(self._compressed_data) // 2
        stream = self._CreateStream(
            self._compressed_data,
            checksum=self._checksum,
            compressed_data_size=compressed_data_size,
        )
        self.assertEqual(
            stream.ReadAtOffset(0, size=20000), self._uncompressed_data[:20000]
        )
        with self.assertRaises(errors.BackEndError):
            stream.ReadAtOffset(20000)

    def testReadToEnd(self):
        """Tests the ReadToEnd function."""
        stream = self._CreateStream(self._compressed_data)
        self.assertEqual(stream.ReadToEnd(), 65536)

        stream = self._CreateStream(self._compressed_data)
        self.assertEqual(stream.ReadToEnd(maximum_size=65536), 65536)

        for maximum_size in (0, 100, 65535):
            stream = self._CreateStream(self._compressed_data)
            with self.assertRaises(errors.FileFormatError):
                stream.ReadToEnd(maximum_size=maximum_size)

        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        stream = self._CreateStream(compressor.flush())
        self.assertEqual(stream.ReadToEnd(), 0)

    def testReset(self):
        """Tests the Reset function."""
        stream = self._CreateStream(self._compressed_data, checksum=self._checksum)
        stream.ReadAtOffset(0, size=20000)

        stream.Reset()
        self.assertEqual(len(stream._blocks), 0)
        self.assertEqual(len(stream._states), 1)

        self.assertEqual(stream.ReadAtOffset(0), self._uncompressed_data)

        stream.Reset()
        self.assertEqual(
            stream.ReadAtOffset(50000, size=16), self._uncompressed_data[50000:50016]
        )

    def testReadAndSeek(self):
        """Tests the read and seek functions."""
        stream = self._CreateStream(
            self._compressed_data,
            checksum=self._checksum,
            maximum_uncompressed_size=65536,
        )
        self.assertEqual(stream.read(16), self._uncompressed_data[:16])
        self.assertEqual(stream.read(16), self._uncompressed_data[16:32])

        stream.seek(65530)
        self.assertEqual(stream.read(16), self._uncompressed_data[65530:])
        self.assertEqual(stream.read(16), b"")

        stream.seek(8)
        self.assertEqual(stream.read(), self._uncompressed_data[8:])

        stream.close()


if __name__ == "__main__":
    unittest.main()
