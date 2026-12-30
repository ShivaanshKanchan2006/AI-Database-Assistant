import psycopg2
from psycopg2 import sql
from django.conf import settings
from .base import DatabaseConnector
from .validator import QueryValidator, SecurityException


class PostgresConnector(DatabaseConnector):
    def connect(self):
        if not self.connection_uri:
            raise RuntimeError("Business database is not configured.")
        if self.connection is None or self.connection.closed:
            self.connection = psycopg2.connect(
                self.connection_uri, connect_timeout=settings.DB_CONNECT_TIMEOUT,
                options=f"-c statement_timeout={settings.DB_STATEMENT_TIMEOUT_MS} -c search_path=pg_catalog",
            )
            self.connection.set_session(readonly=True, autocommit=True)

    def close(self):
        if self.connection is not None and not self.connection.closed:
            self.connection.close()
        self.connection = None

    def execute_query(self, query, allowed_tables):
        safe_query, tables = QueryValidator.inspect(query, allowed_tables)
        self.connect()
        with self.connection.cursor() as cursor:
            # LIMIT at the database boundary; retain duplicate column names using positional rows.
            cursor.execute(sql.SQL("SELECT * FROM ({}) AS assistant_result LIMIT {}").format(sql.SQL(safe_query), sql.Literal(settings.QUERY_ROW_LIMIT + 1)))
            columns = [d.name for d in cursor.description]
            rows = cursor.fetchmany(settings.QUERY_ROW_LIMIT + 1)
        return columns, rows[:settings.QUERY_ROW_LIMIT], len(rows) > settings.QUERY_ROW_LIMIT, safe_query, tables

    def list_tables(self, allowed_tables):
        if not allowed_tables:
            return []
        self.connect()
        with self.connection.cursor() as cursor:
            cursor.execute("""
                SELECT table_name FROM information_schema.tables
                WHERE table_schema='public' AND table_type='BASE TABLE' AND table_name=ANY(%s)
                ORDER BY table_name
            """, (sorted(allowed_tables),))
            return [row[0] for row in cursor.fetchall()]

    def table_metadata(self, table, allowed_tables):
        if table not in allowed_tables:
            raise SecurityException("Access denied to table.")
        if table not in self.list_tables(allowed_tables):
            raise LookupError("Table is unavailable.")
        return self._table_metadata(table)

    def _table_metadata(self, table):
        with self.connection.cursor() as cursor:
            cursor.execute("""
                SELECT column_name, data_type FROM information_schema.columns
                WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position
            """, (table,))
            columns = [{"name": name, "type": typ} for name, typ in cursor.fetchall()]
            cursor.execute("""
                SELECT a.attname FROM pg_catalog.pg_index i
                JOIN pg_catalog.pg_class c ON c.oid=i.indrelid
                JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, position)
                JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid AND a.attnum=k.attnum
                WHERE n.nspname='public' AND c.relname=%s AND i.indisprimary
                  AND k.position <= i.indnkeyatts ORDER BY k.position
            """, (table,))
            primary_key = [row[0] for row in cursor.fetchall()]
        return {"name": table, "columns": columns, "primary_key": primary_key}

    def get_schema(self, allowed_tables):
        tables = self.list_tables(allowed_tables)
        result = {}
        for name in tables:
            meta = self._table_metadata(name)
            fields = [f'{sql.Identifier(c["name"]).as_string(self.connection)} {c["type"]}' for c in meta["columns"]]
            if meta["primary_key"]:
                fields.append("PRIMARY KEY (" + ", ".join(sql.Identifier(k).as_string(self.connection) for k in meta["primary_key"]) + ")")
            result[name] = f'CREATE TABLE public.{sql.Identifier(name).as_string(self.connection)} (\n' + ",\n".join(fields) + "\n);"
        if tables:
            with self.connection.cursor() as cursor:
                cursor.execute("""
                    SELECT c.relname, a.attname, f.relname, b.attname
                    FROM pg_catalog.pg_constraint k
                    JOIN pg_catalog.pg_class c ON c.oid=k.conrelid
                    JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                    JOIN pg_catalog.pg_class f ON f.oid=k.confrelid
                    JOIN pg_catalog.pg_namespace m ON m.oid=f.relnamespace
                    CROSS JOIN LATERAL unnest(k.conkey, k.confkey) AS pair(src,dst)
                    JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid AND a.attnum=pair.src
                    JOIN pg_catalog.pg_attribute b ON b.attrelid=f.oid AND b.attnum=pair.dst
                    WHERE k.contype='f' AND n.nspname='public' AND m.nspname='public'
                      AND c.relname=ANY(%s) AND f.relname=ANY(%s)
                """, (tables, tables))
                for source, col, target, ref in cursor.fetchall():
                    result[source] += f"\n-- Relationship: {source}.{col} references {target}.{ref}"
        return result

    def browse(self, table, allowed_tables, *, page=1, page_size=50, search="", filters=None, sort="", direction="asc", export=False):
        meta = self.table_metadata(table, allowed_tables)
        names = [c["name"] for c in meta["columns"]]
        filters = filters or {}
        if any(key not in names for key in filters) or (sort and sort not in names):
            raise ValueError("Unknown column.")
        if direction not in ("asc", "desc"):
            raise ValueError("Invalid sort direction.")
        clauses, params = [], []
        # Literal substring search, never SQL patterns supplied by the user.
        def match(col, value):
            clauses_sql = sql.SQL("strpos(lower(CAST({} AS text)), lower(%s)) > 0").format(sql.Identifier(col))
            params.append(value)
            return clauses_sql
        if search and names:
            clauses.append(sql.SQL("({})").format(sql.SQL(" OR ").join(match(col, search) for col in names)))
        for col, value in filters.items():
            clauses.append(match(col, value))
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses) if clauses else sql.SQL("")
        source = sql.Identifier("public", table)
        # Stable ordering where a primary key exists; ctid is a read-only fallback for heap tables.
        ordered = []
        if sort:
            ordered.append(sql.Identifier(sort) + sql.SQL(" DESC NULLS LAST" if direction == "desc" else " ASC NULLS LAST"))
        ordered.extend(sql.Identifier(k) for k in meta["primary_key"] if k != sort)
        if not meta["primary_key"]:
            ordered.extend([sql.SQL("tableoid"), sql.SQL("ctid")])
        order = sql.SQL(" ORDER BY ") + sql.SQL(", ").join(ordered)
        with self.connection.cursor() as cursor:
            cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(source) + where, params)
            total = cursor.fetchone()[0]
            if export and total > settings.EXPORT_ROW_LIMIT:
                return meta, [], total
            # Read one extra row so the API detects concurrent inserts beyond its export cap.
            limit = settings.EXPORT_ROW_LIMIT + 1 if export else page_size
            offset = 0 if export else (page - 1) * page_size
            cursor.execute(sql.SQL("SELECT {} FROM {}").format(sql.SQL(", ").join(map(sql.Identifier, names)), source)
                           + where + order + sql.SQL(" LIMIT %s OFFSET %s"), [*params, limit, offset])
            rows = cursor.fetchall()
        return meta, rows, total
