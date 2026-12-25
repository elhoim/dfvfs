"""The compressed stream file-like object implementation."""

import os
import tempfile

from dfvfs.compression import manager as compression_manager
from dfvfs.file_io import stream_io
from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.resolver import resolver


class CompressedStream(stream_io.TransformStream):
    """File input/output (IO) object of a compressed stream.

    A compressed stream can only be decompressed from start to end. To prevent having to
    decompress the stream again on every seek backwards, the uncompressed data is stored
    in a temporary file as soon as the stream is decompressed a second time or to
    determine its size. The temporary file is kept in memory if it is small.
    """

    # The size of the compressed data buffer.
    _COMPRESSED_DATA_BUFFER_SIZE = 64 * 1024

    # Maximum size of the uncompressed data to keep in memory instead of on disk.
    _MAXIMUM_TEMPORARY_FILE_SIZE_IN_MEMORY = 32 * 1024 * 1024

    # Maximum uncompressed bytes produced per decompression step.
    _MAXIMUM_UNCOMPRESSED_DATA_SIZE = 8 * 1024 * 1024

    # Maximum total uncompressed stream size allowed (1 GiB).
    _MAXIMUM_STREAM_SIZE = 1024 * 1024 * 1024

    # Compression methods that support concatenated multi-stream files.
    _MULTI_STREAM_METHODS = frozenset(
        [
            definitions.COMPRESSION_METHOD_BZIP2,
            definitions.COMPRESSION_METHOD_XZ,
        ]
    )

    def __init__(self, resolver_context, path_spec):
        """Initializes a file input/output (IO) object.

        Args:
          resolver_context (Context): resolver context.
          path_spec (PathSpec): a path specification.
        """
        super().__init__(resolver_context, path_spec)
        self._compression_method = None
        self._strip_xz_padding = False
        self._temporary_file = None
        self._temporary_file_size = 0
        self._use_temporary_file = True

    def _AlignStreamOffset(self, target_stream_offset):
        """Aligns the stream with the target output offset.

        Args:
          target_stream_offset (int): target offset relative to the start of the
              output stream.

        Returns:
          bool: True if the target offset lies within the stream, False if end
              of stream was reached before the target offset.
        """
        if (
            self._transformer
            and not self._temporary_file
            and target_stream_offset < self._output_stream_offset
        ):
            self._OpenTemporaryFile()

        return super()._AlignStreamOffset(target_stream_offset)

    def _Close(self):
        """Closes the file-like object."""
        self._CloseTemporaryFile()
        self._strip_xz_padding = False
        super()._Close()

    def _CloseTemporaryFile(self):
        """Closes the temporary file."""
        temporary_file = self._temporary_file
        self._temporary_file = None
        self._temporary_file_size = 0

        if temporary_file:
            try:
                temporary_file.close()
            except OSError:
                # Closing can fail if remaining data cannot be written, for example if
                # the disk is full. The data is no longer needed.
                pass

    def _DisableTemporaryFile(self):
        """Disables the temporary file.

        The stream falls back to decompressing the data on every seek backwards.
        """
        self._use_temporary_file = False
        self._CloseTemporaryFile()

    def _GetBufferSize(self):
        """Retrieves the compressed data read buffer size.

        Returns:
          int: buffer size in bytes.
        """
        return self._COMPRESSED_DATA_BUFFER_SIZE

    def _GetStreamSize(self):
        """Determines the total size of the uncompressed data stream.

        Returns:
          int: uncompressed data stream size in bytes.
        """
        if not self._temporary_file:
            self._OpenTemporaryFile()
            return super()._GetStreamSize()

        while self._ReadNextTransformChunk():
            pass

        if self._temporary_file:
            return self._temporary_file_size

        return super()._GetStreamSize()

    def _GetTransformer(self):
        """Retrieves the decompressor.

        Returns:
          Decompressor: decompressor.

        Raises:
          OSError: if the compression method is unsupported.
        """
        decompressor = compression_manager.CompressionManager.GetDecompressor(
            self._compression_method
        )
        if not decompressor:
            raise OSError(
                f"Unsupported compression method: {self._compression_method!s}."
            )
        return decompressor

    def _HasBufferedTransformData(self):
        """Determines if the decompressor has buffered output ready.

        Returns:
          bool: True if more uncompressed data can be drained without reading.
        """
        if not self._transformer or self._transformer.eof:
            return False

        if not self._transformer.needs_input:
            return True

        return bool(
            self._input_data and self._compression_method in self._MULTI_STREAM_METHODS
        )

    def _IsTransformAtEnd(self):
        """Determines if the decompressor has reached end of stream.

        Returns:
          bool: True if the decompressor has reached end of stream.
        """
        if not self._transformer or not self._transformer.eof:
            return False

        if self._compression_method in self._MULTI_STREAM_METHODS:
            if self._compression_method == definitions.COMPRESSION_METHOD_XZ:
                self._strip_xz_padding = True
                self._input_data = self._input_data.lstrip(b"\x00")
            self._transformer = self._GetTransformer()
            return False

        return True

    def _OpenTemporaryFile(self):
        """Opens the temporary file.

        Note that the transformer must be reset after opening the temporary file.
        """
        if self._use_temporary_file:
            # pylint: disable=consider-using-with
            self._temporary_file = tempfile.SpooledTemporaryFile(
                max_size=self._MAXIMUM_TEMPORARY_FILE_SIZE_IN_MEMORY
            )

    def _ReadNextTransformChunk(self):
        """Reads and decompresses the next chunk into the output buffer.

        Returns:
          bool: True if output data was produced or input was consumed and
              further chunks may follow, False when end of stream is reached.
        """
        succeeded = False
        try:
            result = super()._ReadNextTransformChunk()
            succeeded = True
        finally:
            if not succeeded:
                self._CloseTemporaryFile()

        if self._temporary_file and self._output_data_size > 0:
            self._temporary_file_size += self._output_data_size
            try:
                self._temporary_file.seek(0, os.SEEK_END)
                self._temporary_file.write(self._output_data)

            except OSError:
                self._DisableTemporaryFile()

        return result

    def _Open(self):
        """Opens the file-like object.

        Raises:
          AccessError: if the access to open the file was denied.
          OSError: if the file-like object could not be opened.
          PathSpecError: if the path specification is incorrect.
        """
        if not self._path_spec.HasParent():
            raise errors.PathSpecError("Unsupported path specification without parent.")

        compression_method = getattr(self._path_spec, "compression_method", None)

        if compression_method is None:
            raise errors.PathSpecError("Path specification missing compression method.")

        if not compression_manager.CompressionManager.HasDecompressor(
            compression_method
        ):
            raise errors.PathSpecError(
                f"Unsupported compression method: {compression_method!s}."
            )

        self._compression_method = compression_method.lower()
        self._file_object = resolver.Resolver.OpenFileObject(
            self._path_spec.parent, resolver_context=self._resolver_context
        )

    def _ResetTransformState(self):
        """Resets the transformer and stream buffers to offset 0."""
        self._strip_xz_padding = False
        super()._ResetTransformState()

    def _TransformData(self, input_data, finalize=False):
        """Decompresses a chunk of compressed bytes.

        Args:
          input_data (bytes): compressed bytes.
          finalize (Optional[bool]): True if end of input has been reached.

        Returns:
          tuple[bytes, bytes]: uncompressed bytes and remaining compressed bytes.
        """
        if self._strip_xz_padding and input_data:
            input_data = input_data.lstrip(b"\x00")
            if not input_data:
                return b"", b""
            self._strip_xz_padding = False

        if finalize or not input_data and self._transformer.needs_input:
            return b"", b""

        return self._transformer.Decompress(
            input_data, max_length=self._MAXIMUM_UNCOMPRESSED_DATA_SIZE
        )

    # Note: that the following functions do not follow the style guide
    # because they are part of the file-like object interface.
    # pylint: disable=invalid-name

    def read(self, size=None):
        """Reads bytes from the file-like object at the current offset.

        The function will read a specified number of bytes or all of the remaining
        data if no size was specified.

        Args:
          size (Optional[int]): number of bytes to read, where None or negative
              is all remaining data.

        Returns:
          bytes: data read.

        Raises:
          OSError: if the read failed.
        """
        # Note that the parent class handles the error cases.
        if (
            not self._temporary_file
            or self._current_offset < 0
            or (self._stream_size is not None and self._stream_size < 0)
        ):
            return super().read(size)

        end_offset = None
        if size is not None and size >= 0:
            end_offset = self._current_offset + size

        # Note that reading the next chunk closes the temporary file if the data cannot
        # be written.
        while self._temporary_file and (
            end_offset is None or self._temporary_file_size < end_offset
        ):
            if not self._ReadNextTransformChunk():
                self._stream_size = self._output_stream_offset + self._output_data_size
                break

        if self._temporary_file:
            try:
                # Note that seek can fail if remaining data cannot be written.
                self._temporary_file.seek(self._current_offset, os.SEEK_SET)
                data = self._temporary_file.read(size)
                self._current_offset += len(data)
                return data

            except OSError:
                self._DisableTemporaryFile()

        self._realign_offset = True
        return super().read(size)
