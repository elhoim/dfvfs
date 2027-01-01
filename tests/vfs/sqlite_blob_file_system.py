#!/usr/bin/env python3
"""Tests for the file system implementation using sqlite blob."""

import io
import os
import sqlite3
import tempfile
import unittest

from dfvfs.lib import definitions
from dfvfs.lib import errors
from dfvfs.lib import sqlite_database
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import context
from dfvfs.vfs import sqlite_blob_file_system

from tests import test_lib as shared_test_lib


class _TestDatabase(sqlite_database.SQLiteDatabaseFile):
    """SQLite database of which selected queries fail or return other rows.

    Attributes:
      query_results (dict[str, object]): rows to return or error to raise per
          start of a query.
    """

    def __init__(self):
        """Initializes a test database."""
        super().__init__()
        self.query_results = {}

    def _GetQueryResult(self, query):
        """Retrieves the result that replaces the one of the database.

        Args:
          query (str): SQL query.

        Returns:
          list[tuple[object, ...]]: rows or None if the result is not replaced.

        Raises:
          Exception: the error, if set for the query.
        """
        for query_start, result in self.query_results.items():
            if query.startswith(query_start):
                if isinstance(result, Exception):
                    raise result
                return result

        return None

    def IterQuery(self, query, parameters=None):
        """Queries the database file and yields rows incrementally.

        Args:
          query (str): SQL query.
          parameters (Optional[tuple[object, ...]]): query parameters.

        Returns:
          iterator[tuple[object, ...]]: rows.
        """
        rows = self._GetQueryResult(query)
        if rows is not None:
            return iter(rows)

        return super().IterQuery(query, parameters=parameters)

    def Query(self, query, parameters=None):
        """Queries the database file.

        Args:
          query (str): SQL query.
          parameters (Optional[tuple[object, ...]]): query parameters.

        Returns:
          list[tuple[object, ...]]: rows.
        """
        rows = self._GetQueryResult(query)
        if rows is not None:
            return rows

        return super().Query(query, parameters=parameters)


class SQLiteBlobFileSystemWithTestDatabaseTest(shared_test_lib.BaseTestCase):
    """Tests the SQLite blob file system on small databases."""

    # pylint: disable=protected-access

    def _CreateFileSystem(self, encoding="UTF-8"):
        """Creates a file system of a test database.

        Args:
          encoding (Optional[str]): text encoding of the database.

        Returns:
          SQLiteBlobFileSystem: file system.
        """
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_path:
            database_path = os.path.join(temp_path, "test.db")
            connection = sqlite3.connect(database_path)
            try:
                connection.execute(f"PRAGMA encoding = '{encoding:s}'")
                connection.execute("CREATE TABLE items (name TEXT, data BLOB)")
                connection.executemany(
                    "INSERT INTO items VALUES (?, ?)",
                    [("blob", b"abc"), ("text", "h\u00e9"), ("empty", "")],
                )
                connection.execute(
                    "CREATE TABLE no_rowid (name TEXT PRIMARY KEY, data BLOB) "
                    "WITHOUT ROWID"
                )
                connection.execute("INSERT INTO no_rowid VALUES ('text', 'h\u00e9')")
                connection.execute("CREATE TABLE own_rowid (_rowid_ TEXT, data BLOB)")
                connection.commit()
            finally:
                connection.close()

            with open(database_path, "rb") as file_object:
                database_data = file_object.read()

        database_object = _TestDatabase()
        database_object.Open(io.BytesIO(database_data))
        self.addCleanup(database_object.Close)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="items",
            column_name="data",
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_FAKE, location="/"
            ),
        )
        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            context.Context(), path_spec
        )
        file_system._database_object = database_object
        return file_system

    def _NewPathSpec(self, **kwargs):
        """Creates a SQLite blob path specification.

        Args:
          kwargs (dict): values that differ from the data column of items.

        Returns:
          SQLiteBlobPathSpec: path specification.
        """
        arguments = {"table_name": "items", "column_name": "data"}
        arguments.update(kwargs)
        return path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            parent=path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_FAKE, location="/"
            ),
            **arguments,
        )

    def testHasRowIdentifier(self):
        """Tests the _HasRowIdentifier function."""
        file_system = self._CreateFileSystem()
        self.assertTrue(file_system._HasRowIdentifier("items"))
        self.assertFalse(file_system._HasRowIdentifier("no_rowid"))
        self.assertFalse(file_system._HasRowIdentifier("bogus"))
        # A column named _rowid_ hides the row identifier.
        self.assertFalse(file_system._HasRowIdentifier("own_rowid"))

        # Without the extended column information the columns are still checked.
        file_system = self._CreateFileSystem()
        file_system._database_object.query_results = {
            "PRAGMA table_xinfo": OSError("unsupported")
        }
        self.assertTrue(file_system._HasRowIdentifier("items"))
        self.assertFalse(file_system._HasRowIdentifier("own_rowid"))

    def testIsUTF16EncodingWithQueryFailure(self):
        """Tests the _IsUTF16Encoding function when the query fails."""
        file_system = self._CreateFileSystem(encoding="UTF-16le")
        file_system._database_object.query_results = {
            "PRAGMA encoding": OSError("damaged")
        }
        self.assertFalse(file_system._IsUTF16Encoding())

    def testGetBlobSizeByPathSpecOfInvalidPathSpec(self):
        """Tests GetBlobSizeByPathSpec on path specifications without a blob."""
        file_system = self._CreateFileSystem()

        path_spec = self._NewPathSpec(row_index=0)
        self.assertEqual(file_system.GetBlobSizeByPathSpec(path_spec), 3)

        path_spec.table_name = None
        self.assertIsNone(file_system.GetBlobSizeByPathSpec(path_spec))

        test_cases = (
            {"column_name": "bogus", "row_index": 0},
            # Neither a row condition nor a row index.
            {},
            {"row_condition": ("bogus", "==", "blob")},
            {"row_condition": ("name", "!=", "blob")},
        )
        for kwargs in test_cases:
            path_spec = self._NewPathSpec(**kwargs)
            self.assertIsNone(file_system.GetBlobSizeByPathSpec(path_spec), kwargs)

        file_system._database_object.query_results = {
            "SELECT typeof": OSError("damaged")
        }
        path_spec = self._NewPathSpec(row_index=0)
        self.assertIsNone(file_system.GetBlobSizeByPathSpec(path_spec))

        file_system._database_object = None
        self.assertIsNone(file_system.GetBlobSizeByPathSpec(path_spec))

    def testGetBlobSizeByPathSpecOfUTF16Text(self):
        """Tests GetBlobSizeByPathSpec on UTF-16 text values."""
        file_system = self._CreateFileSystem(encoding="UTF-16le")

        path_spec = self._NewPathSpec(row_condition=("name", "==", "empty"))
        self.assertEqual(file_system.GetBlobSizeByPathSpec(path_spec), 0)

        # The UTF-8 size of "h\u00e9" is 3 bytes.
        path_specs = (
            self._NewPathSpec(row_condition=("name", "==", "text")),
            self._NewPathSpec(row_index=1),
            self._NewPathSpec(table_name="no_rowid", row_index=0),
        )
        for path_spec in path_specs:
            self.assertEqual(file_system.GetBlobSizeByPathSpec(path_spec), 3)

        # The text value cannot be read or is no longer there.
        for result in (OSError("damaged"), [], [(None,)]):
            file_system._database_object.query_results = {'SELECT "data"': result}
            for path_spec in path_specs:
                self.assertIsNone(file_system.GetBlobSizeByPathSpec(path_spec))

    def testGetNumberOfBlobRowsWithFailures(self):
        """Tests the GetNumberOfBlobRows function when the rows cannot be counted."""
        file_system = self._CreateFileSystem()
        self.assertEqual(file_system.GetNumberOfBlobRows("items", "data"), 3)
        self.assertEqual(file_system.GetNumberOfBlobRows("items", "bogus"), 0)

        for result in (OSError("damaged"), [], [()], [("3",)]):
            file_system._database_object.query_results = {"SELECT COUNT": result}
            self.assertEqual(file_system.GetNumberOfBlobRows("items", "data"), 0)

        file_system._database_object = None
        self.assertEqual(file_system.GetNumberOfBlobRows("items", "data"), 0)

    def testGetRowBlobSizesWithFailures(self):
        """Tests the GetRowBlobSizes function when the rows cannot be read."""
        file_system = self._CreateFileSystem()

        test_cases = (
            ("items", "SELECT _rowid_, typeof", [(1,), (2, b"blob", 3)], [(1, 3)]),
            ("no_rowid", "SELECT typeof", [(1,), (b"blob", 3)], [(1, 3)]),
            ("items", "SELECT _rowid_, typeof", OSError("damaged"), []),
        )
        for table_name, query_start, result, expected_sizes in test_cases:
            file_system._database_object.query_results = {query_start: result}
            sizes = list(file_system.GetRowBlobSizes(table_name, "data"))
            self.assertEqual(sizes, expected_sizes)

        self.assertEqual(list(file_system.GetRowBlobSizes("items", "bogus")), [])

        file_system._database_object = None
        self.assertEqual(list(file_system.GetRowBlobSizes("items", "data")), [])

    def testGetRowIdentifierWithoutTableName(self):
        """Tests the GetRowIdentifier function without a table name."""
        file_system = self._CreateFileSystem()
        list(file_system.GetRowBlobSizes("items", "data"))

        self.assertEqual(file_system.GetRowIdentifier("items", 1), 2)
        self.assertIsNone(file_system.GetRowIdentifier("", 1))
        self.assertIsNone(file_system.GetRowIdentifier(None, 1))


class SQLiteBlobFileSystemTest(shared_test_lib.BaseTestCase):
    """Tests for the sqlite blob file system."""

    # pylint: disable=protected-access

    def setUp(self):
        """Sets up the needed objects used throughout the test."""
        self._resolver_context = context.Context()
        test_path = self._GetTestFilePath(["blob.db"])
        self._SkipIfPathNotExists(test_path)

        test_os_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_OS, location=test_path
        )
        self._sqlite_blob_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="myblobs",
            column_name="blobs",
            row_condition=("name", "==", "mmssms.db"),
            parent=test_os_path_spec,
        )

        self._sqlite_blob_path_spec_2 = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="myblobs",
            column_name="blobs",
            row_index=2,
            parent=test_os_path_spec,
        )

    def tearDown(self):
        """Cleans up the needed objects used throughout the test."""
        self._resolver_context.Empty()

    def testOpenAndClose(self):
        """Test the open and close functionality."""
        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            self._resolver_context, self._sqlite_blob_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            self._resolver_context, self._sqlite_blob_path_spec_2
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

    def testFileEntryExistsByPathSpec(self):
        """Test the file entry exists by path specification functionality."""
        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            self._resolver_context, self._sqlite_blob_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        result = file_system.FileEntryExistsByPathSpec(self._sqlite_blob_path_spec)
        self.assertTrue(result)

        result = file_system.FileEntryExistsByPathSpec(self._sqlite_blob_path_spec_2)
        self.assertTrue(result)

        root_entry = file_system.GetRootFileEntry()
        self.assertTrue(file_system.FileEntryExistsByPathSpec(root_entry.path_spec))

        missing_row_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="myblobs",
            column_name="blobs",
            row_index=999,
            parent=self._sqlite_blob_path_spec.parent,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(missing_row_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(missing_row_spec))

        missing_table_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="nonexistent",
            column_name="blobs",
            parent=self._sqlite_blob_path_spec.parent,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(missing_table_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(missing_table_spec))

        # Invalid row_index paired with row_condition is rejected.
        bad_mixed_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="myblobs",
            column_name="blobs",
            row_condition=("name", "==", "mmssms.db"),
            row_index=-1,
            parent=self._sqlite_blob_path_spec.parent,
        )
        self.assertFalse(file_system.FileEntryExistsByPathSpec(bad_mixed_spec))
        self.assertIsNone(file_system.GetFileEntryByPathSpec(bad_mixed_spec))

    def testGetFileEntryByPathSpec(self):
        """Tests the GetFileEntryByPathSpec function."""
        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            self._resolver_context, self._sqlite_blob_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetFileEntryByPathSpec(self._sqlite_blob_path_spec)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "WHERE name == 'mmssms.db'")

        file_entry = file_system.GetFileEntryByPathSpec(self._sqlite_blob_path_spec_2)

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "OFFSET 2")

    def testGetRootFileEntry(self):
        """Test the get root file entry functionality."""
        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            self._resolver_context, self._sqlite_blob_path_spec
        )
        self.assertIsNotNone(file_system)

        file_system.Open()

        file_entry = file_system.GetRootFileEntry()

        self.assertIsNotNone(file_entry)
        self.assertEqual(file_entry.name, "myblobs.blobs")

    def testUTF16EncodingAndFiltering(self):
        """Tests UTF-16 TEXT byte lengths and NULL/non-blob row filtering."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_directory:
            db_path = os.path.join(temp_directory, "utf16.db")
            connection = sqlite3.connect(db_path)
            try:
                connection.execute("PRAGMA encoding = 'UTF-16le'")
                connection.execute("CREATE TABLE items (data BLOB)")
                connection.execute("INSERT INTO items (data) VALUES (?)", ("hello",))
                connection.execute("INSERT INTO items (data) VALUES (?)", (b"abcdef",))
                connection.execute("INSERT INTO items (data) VALUES (?)", (None,))
                connection.execute("INSERT INTO items (data) VALUES (?)", (42,))
                connection.execute(
                    "INSERT INTO items (data) VALUES (?)", ("h\u00e9llo",)
                )
                connection.execute(
                    "INSERT INTO items (data) VALUES (?)", ("abcde\u00e9\u00e9",)
                )
                connection.execute(
                    "CREATE TABLE user_row_identifier (_rowid_ TEXT, data BLOB)"
                )
                connection.execute(
                    "INSERT INTO user_row_identifier (_rowid_, data) VALUES (?, ?)",
                    ("dup", b"row0"),
                )
                connection.execute(
                    "INSERT INTO user_row_identifier (_rowid_, data) VALUES (?, ?)",
                    ("dup", b"row1"),
                )
                connection.execute(
                    "CREATE TABLE gen_row_identifier ("
                    "id INTEGER, "
                    "_rowid_ INTEGER GENERATED ALWAYS AS (1) VIRTUAL, "
                    "data BLOB)"
                )
                connection.execute(
                    "INSERT INTO gen_row_identifier (id, data) VALUES (?, ?)",
                    (1, b"gen0"),
                )
                connection.execute(
                    "INSERT INTO gen_row_identifier (id, data) VALUES (?, ?)",
                    (2, b"gen1"),
                )
                connection.commit()
            finally:
                connection.close()

            os_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_OS, location=db_path
            )
            root_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="items",
                column_name="data",
                parent=os_spec,
            )
            file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
                self._resolver_context, root_spec
            )
            file_system.Open()

            # UTF-16 TEXT rows report exact UTF-8 byte lengths matching GetFileObject.
            for row_index, expected_bytes in (
                (0, b"hello"),
                (1, b"abcdef"),
                (4, "h\u00e9llo".encode("utf-8")),
            ):
                row_spec = path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_SQLITE_BLOB,
                    table_name="items",
                    column_name="data",
                    row_index=row_index,
                    parent=os_spec,
                )
                entry = file_system.GetFileEntryByPathSpec(row_spec)
                self.assertIsNotNone(entry)
                self.assertEqual(entry.size, len(expected_bytes))
                file_object = entry.GetFileObject()
                self.assertEqual(file_object.get_size(), len(expected_bytes))
                self.assertEqual(file_object.read(), expected_bytes)

            # NULL and integer rows are excluded.
            for invalid_index in (2, 3):
                bad_spec = path_spec_factory.Factory.NewPathSpec(
                    definitions.TYPE_INDICATOR_SQLITE_BLOB,
                    table_name="items",
                    column_name="data",
                    row_index=invalid_index,
                    parent=os_spec,
                )
                self.assertFalse(file_system.FileEntryExistsByPathSpec(bad_spec))
                self.assertIsNone(file_system.GetFileEntryByPathSpec(bad_spec))

            # Single-pass sub_file_entries yields only valid rows using a single
            # streaming metadata query without fetching raw text cells.
            database_object = file_system.GetDatabaseFile()
            query_calls = []
            original_iter_query = database_object.IterQuery
            original_query = database_object.Query

            def _CountingIterQuery(query, parameters=None):
                """Counts SQL queries executed during directory operations."""
                query_calls.append(query)
                yield from original_iter_query(query, parameters=parameters)

            setattr(database_object, "IterQuery", _CountingIterQuery)
            try:
                root_entry = file_system.GetRootFileEntry()
                sub_entries = list(root_entry.sub_file_entries)
            finally:
                setattr(database_object, "IterQuery", original_iter_query)

            self.assertEqual(len(query_calls), 1)
            self.assertIn("LENGTH(CAST(", query_calls[0])
            self.assertNotIn("CASE WHEN", query_calls[0])
            self.assertEqual(
                [(entry.name, entry.size) for entry in sub_entries],
                [("OFFSET 0", 5), ("OFFSET 1", 6), ("OFFSET 4", 6), ("OFFSET 5", 9)],
            )

            # number_of_sub_file_entries uses a single SELECT COUNT(*) query.
            count_queries = []

            def _CountingCountQuery(query, parameters=None):
                """Records SQL queries executed during number_of_sub_file_entries."""
                count_queries.append(query)
                return original_query(query, parameters=parameters)

            setattr(database_object, "Query", _CountingCountQuery)
            try:
                self.assertEqual(root_entry.number_of_sub_file_entries, 4)
            finally:
                setattr(database_object, "Query", original_query)

            self.assertEqual(len(count_queries), 1)
            self.assertIn("SELECT COUNT(*)", count_queries[0])

            # Oversized UTF-16 TEXT values return the UTF-8 lower bound without
            # running a raw SELECT <column> query, while values whose UTF-16
            # byte size exceeds maximum_size but whose UTF-8 lower bound fits
            # still report exact UTF-8 byte length.
            oversized_queries = []

            def _OversizedQuery(query, parameters=None):
                """Records SQL queries executed for capped GetBlobSizeByPathSpec."""
                oversized_queries.append(query)
                return original_query(query, parameters=parameters)

            row0_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="items",
                column_name="data",
                row_index=0,
                parent=os_spec,
            )
            row5_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="items",
                column_name="data",
                row_index=5,
                parent=os_spec,
            )
            setattr(database_object, "Query", _OversizedQuery)
            try:
                # "hello" in UTF-16 is 10 bytes (lower bound 5 > maximum_size 3).
                capped_size = file_system.GetBlobSizeByPathSpec(
                    row0_spec, maximum_size=3
                )
            finally:
                setattr(database_object, "Query", original_query)

            self.assertEqual(capped_size, 5)
            self.assertEqual(len(oversized_queries), 1)

            # "abcdeéé" is 14 UTF-16 bytes (lower bound 7 <= 10), exact UTF-8 size 9.
            self.assertEqual(
                file_system.GetBlobSizeByPathSpec(row5_spec, maximum_size=10), 9
            )

            # Table with user-defined _rowid_ column disables row identifier cache
            # and still lists and resolves every row accurately.
            user_row_identifier_root_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="user_row_identifier",
                column_name="data",
                parent=os_spec,
            )
            user_row_identifier_fs = sqlite_blob_file_system.SQLiteBlobFileSystem(
                self._resolver_context, user_row_identifier_root_spec
            )
            user_row_identifier_fs.Open()
            self.assertFalse(
                user_row_identifier_fs._HasRowIdentifier("user_row_identifier")
            )
            user_row_identifier_entries = list(
                user_row_identifier_fs.GetRootFileEntry().sub_file_entries
            )
            self.assertEqual(
                [(entry.name, entry.size) for entry in user_row_identifier_entries],
                [("OFFSET 0", 4), ("OFFSET 1", 4)],
            )
            self.assertEqual(
                user_row_identifier_entries[1].GetFileObject().read(),
                b"row1",
            )
            self.assertFalse(
                user_row_identifier_fs.GetDatabaseFile().HasColumn(None, "data")
            )

            # Non-string table_name or column_name returns False/None safely.
            bad_table_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name=123,
                column_name="data",
                parent=os_spec,
            )
            self.assertFalse(
                user_row_identifier_fs.FileEntryExistsByPathSpec(bad_table_spec)
            )
            self.assertIsNone(
                user_row_identifier_fs.GetFileEntryByPathSpec(bad_table_spec)
            )
            self.assertFalse(user_row_identifier_fs.HasColumn(123, "data"))
            self.assertFalse(
                user_row_identifier_fs.HasColumn("user_row_identifier", 123)
            )

            # Table with a generated _rowid_ column also disables _rowid_ cache.
            gen_row_identifier_root_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="gen_row_identifier",
                column_name="data",
                parent=os_spec,
            )
            gen_row_identifier_fs = sqlite_blob_file_system.SQLiteBlobFileSystem(
                self._resolver_context, gen_row_identifier_root_spec
            )
            gen_row_identifier_fs.Open()
            self.assertFalse(
                gen_row_identifier_fs._HasRowIdentifier("gen_row_identifier")
            )
            gen_entries = list(
                gen_row_identifier_fs.GetRootFileEntry().sub_file_entries
            )
            self.assertEqual(len(gen_entries), 2)
            self.assertEqual(gen_entries[1].GetFileObject().read(), b"gen1")

            # Per-table row identifier cache respects
            # _MAXIMUM_CACHED_ROW_IDENTIFIERS_PER_TABLE.
            capped_cache_fs = sqlite_blob_file_system.SQLiteBlobFileSystem(
                self._resolver_context, root_spec
            )
            setattr(capped_cache_fs, "_MAXIMUM_CACHED_ROW_IDENTIFIERS_PER_TABLE", 2)
            capped_cache_fs.Open()
            list(capped_cache_fs.GetRootFileEntry().sub_file_entries)
            self.assertLessEqual(
                len(capped_cache_fs._row_identifiers_by_table.get("items", {})), 2
            )

            # When both row_condition and row_index are set, name matches
            # row_condition (same priority as size and GetFileObject).
            mixed_spec = path_spec_factory.Factory.NewPathSpec(
                definitions.TYPE_INDICATOR_SQLITE_BLOB,
                table_name="items",
                column_name="data",
                row_condition=("data", "==", "hello"),
                row_index=1,
                parent=os_spec,
            )
            mixed_entry = file_system.GetFileEntryByPathSpec(mixed_spec)
            self.assertIsNotNone(mixed_entry)
            self.assertEqual(mixed_entry.name, "WHERE data == 'hello'")
            self.assertEqual(mixed_entry.size, 5)

    def testOpenWithoutParent(self):
        """Tests the Open function on a path specification without parent."""
        fake_path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_FAKE, location="/"
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            definitions.TYPE_INDICATOR_SQLITE_BLOB,
            table_name="myfiles",
            column_name="blobs",
            parent=fake_path_spec,
        )
        path_spec.parent = None

        file_system = sqlite_blob_file_system.SQLiteBlobFileSystem(
            context.Context(), path_spec
        )
        with self.assertRaisesRegex(errors.PathSpecError, "without parent"):
            file_system.Open()

        self.assertFalse(file_system._is_open)


if __name__ == "__main__":
    unittest.main()
