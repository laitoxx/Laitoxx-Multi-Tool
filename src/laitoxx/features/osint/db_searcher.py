import json
import os

from laitoxx.core.settings.paths import PROJECT_ROOT
from laitoxx.features.utilities.shared_utils import Color

# I keep the bundled username provider catalog out of the user's own data sets.
_BUNDLED_FILES = frozenset({"sites_db.json"})
_DELIMITERS = (",", ";", "\t", "|")
_MAX_ROWS = 100


def _search_text_file(filepath: str, query: str) -> list[list[tuple[str, str]]]:
    needle = query.casefold()
    rows: list[list[tuple[str, str]]] = []
    with open(filepath, encoding="utf-8-sig", errors="ignore") as f:
        first_line = f.readline().strip()
        delimiter = next((d for d in _DELIMITERS if d in first_line), None)
        header = [name.strip() for name in first_line.split(delimiter)] if delimiter else []

        def fields(line: str, names: list[str]) -> list[tuple[str, str]]:
            parts = line.split(delimiter) if delimiter else [line]
            return [(names[i] if i < len(names) else f"Field {i + 1}", part.strip()) for i, part in enumerate(parts)]

        # I search the first line as well because a file without a header starts with a record.
        if needle in first_line.casefold():
            rows.append(fields(first_line, []))
        for line in f:
            if len(rows) >= _MAX_ROWS:
                break
            if needle in line.casefold():
                rows.append(fields(line.strip(), header))
    return rows


def _contains(value, needle: str) -> bool:
    return value is not None and needle in str(value).casefold()


def search_database():

    db_dir = os.path.join(PROJECT_ROOT, "bd")
    if not os.path.exists(db_dir) or not os.path.isdir(db_dir):
        print(
            f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED} Directory '{db_dir}' does not exist. Please create it and add files for searching."
        )
        return

    files_in_db = [f for f in os.listdir(db_dir) if f not in _BUNDLED_FILES and os.path.isfile(os.path.join(db_dir, f))]

    if not files_in_db:
        print(
            f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED} No database files found in the '{db_dir}' directory."
        )
        return

    print(
        f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} {len(files_in_db)} databases found.\n"
    )

    data_to_search = input(f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.RED} Enter data to search: ")
    if data_to_search is None:
        return

    if not data_to_search:
        print(f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.DARK_RED} No search data provided.")
        return

    print(f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.RED} Searching...\n")

    found_results = False

    has_duckdb = False
    try:
        import duckdb

        has_duckdb = True
    except ImportError:
        pass

    for filename in files_in_db:
        filepath = os.path.join(db_dir, filename)


        if filename.lower().endswith(".parquet"):
            if not has_duckdb:
                print(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.YELLOW} Skipping {filename}: 'duckdb' not installed."
                )
                continue

            try:
                conn = duckdb.connect()
                cols_info = conn.execute(f"DESCRIBE SELECT * FROM '{filepath}'").fetchall()
                col_names = [c[0] for c in cols_info]

                safe_search = data_to_search.replace("'", "''")
                where_clauses = [f"CAST(\"{c}\" AS VARCHAR) ILIKE '%{safe_search}%'" for c in col_names]
                where_stmt = " OR ".join(where_clauses)

                query = f"SELECT * FROM '{filepath}' WHERE {where_stmt} LIMIT 100"
                results = conn.execute(query).fetchall()
                conn.close()

                if results:
                    if not found_results:
                        print(
                            f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_GREEN} Search Results:\n"
                        )
                        found_results = True

                    for row in results:
                        formatted_result = (
                            f"{Color.DARK_RED}┌─[ {Color.LIGHT_RED}{filename} (Parquet) {Color.DARK_RED}]─"
                            + "─" * 20
                            + "\n"
                        )
                        for i, val in enumerate(row):
                            formatted_result += (
                                f"{Color.DARK_RED}│ {Color.LIGHT_RED}{col_names[i]}: {Color.WHITE}{val}\n"
                            )
                        formatted_result += f"{Color.DARK_RED}└" + "─" * (30 + len(filename)) + "\n"
                        print(formatted_result)
            except Exception as e:
                print(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} Error reading parquet {filename}: {e}"
                )

            continue


        elif filename.lower().endswith((".db", ".sqlite", ".sqlite3")):
            import sqlite3

            try:
                conn = sqlite3.connect(filepath)
                # I compare in Python because SQLite LIKE ignores case only for ASCII letters.
                conn.create_function("text_contains", 2, _contains, deterministic=True)
                cursor = conn.cursor()

                cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
                tables = [row[0] for row in cursor.fetchall()]

                for table in tables:
                    cursor.execute(f"PRAGMA table_info('{table}')")
                    columns = [row[1] for row in cursor.fetchall()]
                    if not columns:
                        continue

                    where_clauses = [f'text_contains(CAST("{c}" AS TEXT), ?1)' for c in columns]
                    where_stmt = " OR ".join(where_clauses)

                    query = f'SELECT * FROM "{table}" WHERE {where_stmt} LIMIT 100'

                    try:
                        cursor.execute(query, (data_to_search.casefold(),))
                        results = cursor.fetchall()

                        if results:
                            if not found_results:
                                print(
                                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_GREEN} Search Results:\n"
                                )
                                found_results = True

                            for row in results:
                                formatted_result = (
                                    f"{Color.DARK_RED}┌─[ {Color.LIGHT_RED}{filename} -> Table: {table} (SQLite) {Color.DARK_RED}]─"
                                    + "─" * 10
                                    + "\n"
                                )
                                for i, val in enumerate(row):
                                    formatted_result += (
                                        f"{Color.DARK_RED}│ {Color.LIGHT_RED}{columns[i]}: {Color.WHITE}{val}\n"
                                    )
                                formatted_result += f"{Color.DARK_RED}└" + "─" * (30 + len(filename)) + "\n"
                                print(formatted_result)
                    except sqlite3.OperationalError:
                        pass

                conn.close()
            except Exception as e:
                print(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} Error reading SQLite {filename}: {e}"
                )

            continue


        elif filename.lower().endswith(".bson"):
            try:
                import bson

                with open(filepath, "rb") as f:
                    for doc in bson.decode_file_iter(f):
                        doc_str = json.dumps(doc, default=str, ensure_ascii=False)
                        if data_to_search.lower() in doc_str.lower():
                            if not found_results:
                                print(
                                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_GREEN} Search Results:\n"
                                )
                                found_results = True

                            formatted_result = (
                                f"{Color.DARK_RED}┌─[ {Color.LIGHT_RED}{filename} (MongoDB BSON) {Color.DARK_RED}]─"
                                + "─" * 15
                                + "\n"
                            )
                            for k, v in doc.items():
                                formatted_result += f"{Color.DARK_RED}│ {Color.LIGHT_RED}{k}: {Color.WHITE}{v}\n"
                            formatted_result += f"{Color.DARK_RED}└" + "─" * (30 + len(filename)) + "\n"
                            print(formatted_result)
            except ImportError:
                print(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.YELLOW} Skipping {filename}: 'pymongo' not installed."
                )
            except Exception as e:
                print(
                    f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} Error reading BSON {filename}: {e}"
                )

            continue


        try:
            for row in _search_text_file(filepath, data_to_search):
                if not found_results:
                    print(f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_GREEN} Search Results:\n")
                    found_results = True

                formatted_result = f"{Color.DARK_RED}┌─[ {Color.LIGHT_RED}{filename} {Color.DARK_RED}]─" + "─" * 30 + "\n"
                for name, value in row:
                    formatted_result += f"{Color.DARK_RED}│ {Color.LIGHT_RED}{name}: {Color.WHITE}{value}\n"
                formatted_result += f"{Color.DARK_RED}└" + "─" * (40 + len(filename)) + "\n"
                print(formatted_result)

        except FileNotFoundError:
            print(
                f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} Error: File not found {filename}"
            )
        except Exception as e:
            print(
                f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.LIGHT_RED} Error reading file {filename}: {e}"
            )

    if not found_results:
        print(f"{Color.DARK_GRAY}[{Color.DARK_RED}*{Color.DARK_GRAY}]{Color.RED} No matches found.")
