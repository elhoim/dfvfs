"""The LUKS Drive Encryption file-like object."""

from dfvfs.file_io import file_object_io


class LUKSDEFile(file_object_io.EncryptedVolumeFileObjectIO):
    """File input/output (IO) object using pyluksde."""

    _GET_VOLUME_METHOD_NAME = "GetLUKSDEVolume"
