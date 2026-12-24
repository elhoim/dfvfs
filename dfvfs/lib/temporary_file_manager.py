"""The temporary file manager."""

import os
import tempfile


class TemporaryFileManager:
    """Temporary file manager.

    Creates and removes temporary files and tracks the temporary files that could not be
    removed.
    """

    _removal_errors = {}

    @classmethod
    def CreateTemporaryFile(cls):
        """Creates a temporary file.

        The temporary file is not removed when it is closed, the caller must use
        RemoveTemporaryFile to remove it.

        Returns:
          tempfile._TemporaryFileWrapper: file-like object of the temporary file, whose
              name attribute contains the path.
        """
        return tempfile.NamedTemporaryFile(delete=False)

    @classmethod
    def GetRemovalErrors(cls):
        """Retrieves the errors of the temporary files that could not be removed.

        Returns:
          dict[str, str]: error messages per path of the temporary file.
        """
        return dict(cls._removal_errors)

    @classmethod
    def RemoveTemporaryFile(cls, path):
        """Removes a temporary file.

        Args:
          path (str): path of the temporary file.

        Returns:
          bool: True if the temporary file was removed or no longer exists, False if
              the temporary file could not be removed.
        """
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as exception:
            cls._removal_errors[path] = f"{exception!s}"
            return False

        cls._removal_errors.pop(path, None)
        return True
