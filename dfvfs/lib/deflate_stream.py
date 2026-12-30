"""Seekable DEFLATE compressed stream."""

import collections
import os
import zlib

from dfvfs.lib import errors


class SeekableDeflateStream:
    """DEFLATE compressed stream that supports random access.

    DEFLATE compressed data can only be decompressed from start to end. To prevent
    having to decompress all preceding data on every seek backwards, the
    uncompressed data is divided into blocks of a fixed size. A copy of the state of
    the decompressor is kept for the start of every block and the most recently used
    blocks are cached.

    The size of the blocks doubles when the maximum number of decompressor states is
    reached, so that memory usage does not depend on the size of the stream.

    Attributes:
      compressed_data_end_offset (int): offset of the end of the compressed data in
          the file-like object or None if the end of the stream has not been reached.
      uncompressed_data_size (int): size of the uncompressed data or None if the end
          of the stream has not been reached.
    """

    _BLOCK_SIZE = 256 * 1024

    # Maximum size of the uncompressed data of the cached blocks.
    _MAXIMUM_CACHE_SIZE = 16 * 1024 * 1024

    # Note that this must be an even number and that the size of a decompressor state
    # is approximately 48 KiB.
    _MAXIMUM_NUMBER_OF_STATES = 256

    # Note that a decompressor state holds on to remaining compressed data of the last
    # read.
    _READ_SIZE = 16 * 1024

    # Size of the uncompressed data that is requested from the decompressor to
    # determine which data precedes corrupted compressed data.
    _RECOVERY_SIZE = 512

    def __init__(
        self,
        file_object,
        compressed_data_offset,
        checksum=None,
        compressed_data_size=None,
        maximum_uncompressed_size=None,
    ):
        """Initializes a seekable DEFLATE compressed stream.

        Args:
          file_object (FileIO): file-like object that contains the compressed data.
          compressed_data_offset (int): offset of the compressed data in the file-like
              object.
          checksum (Optional[int]): CRC-32 of the uncompressed data, where None
              represents the checksum should not be checked.
          compressed_data_size (Optional[int]): size of the compressed data, where
              None represents the compressed data can continue up to the end of the
              file-like object.
          maximum_uncompressed_size (Optional[int]): size of the uncompressed data
              after which the stream ends, where None represents no maximum.
        """
        super().__init__()
        self._block_size = self._BLOCK_SIZE
        self._blocks = collections.OrderedDict()
        self._calculated_checksum = 0
        self._checksum = checksum
        self._compressed_data_limit = None
        self._current_offset = 0
        self._error = None
        self._file_object = file_object
        self._maximum_uncompressed_size = maximum_uncompressed_size
        # Tuples of compressed data offset and decompressor for the start of each
        # block, where the decompressor of the first block is created on demand.
        self._states = [(compressed_data_offset, None)]
        self.compressed_data_end_offset = None
        self.uncompressed_data_size = None

        if compressed_data_size is not None:
            self._compressed_data_limit = compressed_data_offset + compressed_data_size

    def _DecompressBlock(self, block_index):
        """Decompresses a block.

        If the block is the last block with a known decompressor state either the state
        of the next block or the end of the stream is determined.

        Args:
          block_index (int): index of the block, for which the decompressor state must
              be available.

        Returns:
          bytes: uncompressed data.
        """
        block_offset = block_index * self._block_size
        block_size = self._block_size
        if self._maximum_uncompressed_size is not None:
            block_size = min(block_size, self._maximum_uncompressed_size - block_offset)

        state = self._states[block_index]
        data, next_state, error = self._DecompressData(state, block_size, block_size)
        if error:
            # Decompress in small steps to determine the data that precedes the error.
            data, next_state, error = self._DecompressData(
                state, block_size, self._RECOVERY_SIZE
            )

        if block_index < len(self._states) - 1:
            return data

        compressed_data_offset, decompressor = next_state
        uncompressed_data_offset = block_offset + len(data)
        at_end = (
            error
            or decompressor.eof
            or len(data) < self._block_size
            or uncompressed_data_offset == self._maximum_uncompressed_size
        )
        if not at_end:
            self._states.append(next_state)

        if self.uncompressed_data_size is None:
            if self._checksum is not None:
                self._calculated_checksum = zlib.crc32(data, self._calculated_checksum)

            if at_end:
                if not error and self._checksum not in (
                    None,
                    self._calculated_checksum,
                ):
                    error = "Mismatch between stored and calculated CRC-32."

                self._error = error
                self.compressed_data_end_offset = compressed_data_offset
                self.uncompressed_data_size = uncompressed_data_offset

        return data

    def _DecompressData(self, state, size, step_size):
        """Decompresses data.

        Args:
          state (tuple[int, zlib.Decompress]): offset of the compressed data and
              decompressor, where the decompressor is not changed.
          size (int): size of the uncompressed data.
          step_size (int): maximum size of the uncompressed data to request from
              the decompressor at once.

        Returns:
          tuple[bytes, tuple[int, zlib.Decompress], str]: uncompressed data, which is
              smaller than the requested size at the end of the stream, state after
              the uncompressed data and error message or None if no error occurred.
        """
        file_offset, decompressor = state
        if decompressor:
            decompressor = decompressor.copy()
        else:
            decompressor = zlib.decompressobj(wbits=-zlib.MAX_WBITS)

        compressed_data = b""
        data_parts = []
        error = None

        while size > 0 and not decompressor.eof:
            if not compressed_data:
                read_size = self._READ_SIZE
                if self._compressed_data_limit is not None:
                    read_size = min(
                        read_size, self._compressed_data_limit - file_offset
                    )
                if read_size > 0:
                    self._file_object.seek(file_offset, os.SEEK_SET)
                    compressed_data = self._file_object.read(read_size)
                    file_offset += len(compressed_data)

            has_compressed_data = bool(compressed_data)
            try:
                data = decompressor.decompress(compressed_data, min(size, step_size))
            except zlib.error as exception:
                error = f"Unable to decompress DEFLATE stream with error: {exception!s}"
                break

            compressed_data = decompressor.unconsumed_tail
            data_parts.append(data)
            size -= len(data)

            # Note that the decompressor can hold on to uncompressed data after all
            # compressed data has been read.
            if not data and not has_compressed_data:
                break

        if decompressor.eof:
            compressed_data = decompressor.unused_data

        file_offset -= len(compressed_data)
        return b"".join(data_parts), (file_offset, decompressor), error

    def _ReadBlock(self, offset):
        """Reads the block that contains a specific offset.

        Args:
          offset (int): offset in the uncompressed data.

        Returns:
          tuple[int, bytes]: offset relative to the start of the block and
              uncompressed data of the block, where the uncompressed data is empty
              if the offset is beyond the end of the stream.
        """
        while self.uncompressed_data_size is None or (
            offset < self.uncompressed_data_size
        ):
            if len(self._states) > self._MAXIMUM_NUMBER_OF_STATES:
                self._block_size *= 2
                self._blocks.clear()
                self._states = self._states[::2]

            offset_block_index = offset // self._block_size
            block_index = min(offset_block_index, len(self._states) - 1)

            data = self._blocks.get(block_index)
            if data is not None:
                self._blocks.move_to_end(block_index)
            else:
                data = self._DecompressBlock(block_index)
                self._blocks[block_index] = data
                if len(self._blocks) * self._block_size > self._MAXIMUM_CACHE_SIZE:
                    self._blocks.popitem(last=False)

            if block_index == offset_block_index:
                return offset % self._block_size, data

        return 0, b""

    def ReadAtOffset(self, offset, size=None):
        """Reads uncompressed data at a specific offset.

        Args:
          offset (int): offset in the uncompressed data.
          size (Optional[int]): number of bytes to read, where None represents all
              remaining data.

        Returns:
          bytes: uncompressed data, which is smaller than the requested size at the
              end of the stream.

        Raises:
          BackEndError: if the end of the uncompressed data is reached and the
              compressed data is corrupted.
          ValueError: if the offset or size is invalid.
        """
        if offset < 0:
            raise ValueError(f"Unsupported offset value: {offset!s}")
        if size is not None and size < 0:
            raise ValueError(f"Unsupported size value: {size!s}")

        data_parts = []
        while size is None or size > 0:
            block_offset, block_data = self._ReadBlock(offset)
            end_offset = None if size is None else block_offset + size
            # Note that slicing copies data, hence only slice the requested data.
            data = block_data[block_offset:end_offset]
            if not data:
                break

            if size is not None:
                size -= len(data)

            data_parts.append(data)
            offset += len(data)

        if self._error and offset >= self.uncompressed_data_size:
            raise errors.BackEndError(self._error)

        return b"".join(data_parts)

    def ReadToEnd(self, maximum_size=None):
        """Reads the stream to determine the size of the uncompressed data.

        Args:
          maximum_size (Optional[int]): maximum supported size of the uncompressed
              data, where None represents no maximum.

        Returns:
          int: size of the uncompressed data.

        Raises:
          BackEndError: if the compressed data is corrupted.
          FileFormatError: if the uncompressed data exceeds the maximum size.
        """
        while self.uncompressed_data_size is None:
            offset = (len(self._states) - 1) * self._block_size
            if maximum_size is not None and offset > maximum_size:
                break

            self._ReadBlock(offset)

        if self._error:
            raise errors.BackEndError(self._error)

        if maximum_size is not None and (
            self.uncompressed_data_size is None
            or self.uncompressed_data_size > maximum_size
        ):
            raise errors.FileFormatError(
                f"Uncompressed size exceeds maximum: {maximum_size:d}."
            )

        return self.uncompressed_data_size

    def Reset(self):
        """Releases the cached uncompressed data and decompressor states."""
        self._blocks.clear()
        self._calculated_checksum = 0
        self._states = self._states[:1]

    # Note: that the following functions do not follow the style guide
    # because they are part of the file-like object interface.
    # pylint: disable=invalid-name

    def close(self):
        """Closes the stream."""
        self._blocks.clear()
        self._file_object = None
        self._states = []

    def read(self, size=None):
        """Reads uncompressed data at the current offset.

        Args:
          size (Optional[int]): number of bytes to read, where None represents all
              remaining data.

        Returns:
          bytes: uncompressed data.

        Raises:
          BackEndError: if the end of the uncompressed data is reached and the
              compressed data is corrupted.
        """
        data = self.ReadAtOffset(self._current_offset, size=size)
        self._current_offset += len(data)
        return data

    def seek(self, offset, unused_whence=os.SEEK_SET):
        """Seeks to an offset in the uncompressed data.

        Args:
          offset (int): offset relative to the start of the uncompressed data.
        """
        self._current_offset = offset
