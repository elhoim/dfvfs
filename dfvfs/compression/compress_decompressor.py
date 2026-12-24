"""The COMPRESS (.Z) decompressor implementation."""

from dfvfs.compression import decompressor
from dfvfs.compression import manager
from dfvfs.lib import definitions
from dfvfs.lib import errors


class CompressDecompressor(decompressor.Decompressor):
    """COMPRESS decompressor, for data written by the compress utility.

    The compressed stream consists of a 3 byte header followed by LZW codes of 9 up to
    16 bits, which are stored with the least significant bit first in groups of 8 codes.
    The last group before a change of the code size is padded. The compressed stream has
    no end marker, hence eof is always False.
    """

    COMPRESSION_METHOD = definitions.COMPRESSION_METHOD_COMPRESS

    _BLOCK_MODE_FLAG = 0x80
    _CLEAR_CODE = 256
    _CODES_PER_GROUP = 8
    _HEADER_SIZE = 3
    _MAXIMUM_CODE_SIZE = 16
    _MAXIMUM_CODE_SIZE_BITMASK = 0x1F
    _MINIMUM_CODE_SIZE = 9
    _SIGNATURE = b"\x1f\x9d"

    def __init__(self):
        """Initializes a decompressor."""
        super().__init__()
        self._block_mode = False
        self._code_index = 0
        self._code_size = self._MINIMUM_CODE_SIZE
        self._compressed_data = bytearray()
        self._group_offset = 0
        self._has_unread_codes = False
        self._maximum_code_size = None
        self._next_code = self._CLEAR_CODE
        self._prefixes = []
        self._previous_code = None
        self._previous_first_byte = 0
        self._suffixes = []
        self._uncompressed_data = bytearray()

    @property
    def needs_input(self):
        """bool: True if more compressed input is needed to produce output."""
        return not self._uncompressed_data and not self._has_unread_codes

    def _AddCodeData(self, code):
        """Adds the data of a code to the uncompressed data and code table.

        Args:
          code (int): code.

        Raises:
          BackEndError: if the code is not in the code table.
        """
        if code > 255 and (self._previous_code is None or code > self._next_code):
            raise errors.BackEndError(
                f"Unable to decompress COMPRESS compressed stream with error: "
                f"invalid code: {code:d}."
            )

        data = bytearray()
        table_code = code
        if code == self._next_code:
            # The code is the one that is about to be added to the code table.
            data.append(self._previous_first_byte)
            table_code = self._previous_code

        while table_code > 255:
            data.append(self._suffixes[table_code])
            table_code = self._prefixes[table_code]

        data.append(table_code)
        data.reverse()

        self._uncompressed_data += data

        if self._previous_code is not None and self._next_code < len(self._prefixes):
            self._prefixes[self._next_code] = self._previous_code
            self._suffixes[self._next_code] = table_code
            self._next_code += 1

        self._previous_code = code
        self._previous_first_byte = table_code

    def _ReadCode(self):
        """Reads a code.

        Returns:
          int: code or None if more compressed data is needed.
        """
        bit_offset = self._code_index * self._code_size
        byte_offset = self._group_offset + (bit_offset >> 3)
        bit_offset &= 7

        end_offset = byte_offset + ((bit_offset + self._code_size + 7) >> 3)
        if end_offset > len(self._compressed_data):
            return None

        code = int.from_bytes(self._compressed_data[byte_offset:end_offset], "little")
        code = (code >> bit_offset) & ((1 << self._code_size) - 1)

        self._code_index += 1
        if self._code_index == self._CODES_PER_GROUP:
            self._StartCodeGroup(self._code_size)

        return code

    def _ReadCodes(self, maximum_size):
        """Reads codes and adds their data to the uncompressed data.

        Args:
          maximum_size (int): size of the uncompressed data after which to stop
              reading codes, where 0 represents unlimited.

        Raises:
          BackEndError: if a code is invalid.
        """
        self._has_unread_codes = True

        while not maximum_size or len(self._uncompressed_data) < maximum_size:
            if (
                self._next_code >> self._code_size
                and self._code_size < self._maximum_code_size
            ):
                self._StartCodeGroup(self._code_size + 1)

            code = self._ReadCode()
            if code is None:
                self._has_unread_codes = False
                break

            if self._block_mode and code == self._CLEAR_CODE:
                self._next_code = self._CLEAR_CODE + 1
                self._previous_code = None
                self._StartCodeGroup(self._MINIMUM_CODE_SIZE)
            else:
                self._AddCodeData(code)

        # The group offset can exceed the size of the compressed data if the padding
        # has not yet been read.
        read_size = min(self._group_offset, len(self._compressed_data))
        del self._compressed_data[:read_size]
        self._group_offset -= read_size

    def _ReadHeader(self):
        """Reads the header.

        Raises:
          BackEndError: if the header is not supported.
        """
        if self._compressed_data[:2] != self._SIGNATURE:
            raise errors.BackEndError(
                "Unable to decompress COMPRESS compressed stream with error: "
                "unsupported signature."
            )

        flags = self._compressed_data[2]
        maximum_code_size = flags & self._MAXIMUM_CODE_SIZE_BITMASK
        if not self._MINIMUM_CODE_SIZE <= maximum_code_size <= self._MAXIMUM_CODE_SIZE:
            raise errors.BackEndError(
                f"Unable to decompress COMPRESS compressed stream with error: "
                f"unsupported maximum code size: {maximum_code_size:d}."
            )

        del self._compressed_data[: self._HEADER_SIZE]

        if flags & self._BLOCK_MODE_FLAG:
            self._block_mode = True
            self._next_code = self._CLEAR_CODE + 1

        # The compress utility grows the code size once the code table is full, even if
        # the maximum code size is 9 bits, in which case codes of 10 bits are used.
        self._maximum_code_size = max(maximum_code_size, self._MINIMUM_CODE_SIZE + 1)

        # Strings are stored as a prefix code and suffix byte, since the size of all
        # strings in the code table combined can exceed 2 GiB.
        self._prefixes = [0] * (1 << maximum_code_size)
        self._suffixes = bytearray(1 << maximum_code_size)

    def _StartCodeGroup(self, code_size):
        """Starts a new group of codes, skipping the remainder of the current group.

        Args:
          code_size (int): size of the codes in the new group in bits.
        """
        # A group of 8 codes consists of as many bytes as the size of a code in bits.
        if self._code_index:
            self._group_offset += self._code_size

        self._code_index = 0
        self._code_size = code_size

    def Decompress(self, compressed_data, max_length=None):
        """Decompresses the compressed data.

        Args:
          compressed_data (bytes): compressed data.
          max_length (Optional[int]): maximum number of uncompressed bytes to
              return, where None or 0 represents unlimited.

        Returns:
          tuple[bytes, bytes]: uncompressed data and remaining compressed data.

        Raises:
          BackEndError: if the COMPRESS compressed stream cannot be decompressed.
        """
        self._compressed_data += compressed_data

        if self._maximum_code_size is None:
            if len(self._compressed_data) < self._HEADER_SIZE:
                return b"", b""

            self._ReadHeader()

        maximum_size = max(max_length or 0, 0)
        self._ReadCodes(maximum_size)

        size = maximum_size or len(self._uncompressed_data)
        uncompressed_data = bytes(self._uncompressed_data[:size])
        del self._uncompressed_data[:size]

        return uncompressed_data, b""


manager.CompressionManager.RegisterDecompressor(CompressDecompressor)
