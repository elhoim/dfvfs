"""The BitLocker Drive Encryption (BDE) file-like object."""

from dfvfs.file_io import file_object_io


class BDEFile(file_object_io.EncryptedVolumeFileObjectIO):
    """File input/output (IO) object using pybde."""

    _GET_VOLUME_METHOD_NAME = "GetBDEVolume"
