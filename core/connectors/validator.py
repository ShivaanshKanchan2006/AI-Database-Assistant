"""Fail-closed policy for model-generated PostgreSQL SELECT statements."""
import re
import sqlglot
from sqlglot import expressions as exp
from sqlglot.optimizer.scope import Scope, traverse_scope


class SecurityException(Exception):
    pass


# Only known, read-only functions. PostgreSQL search_path is restricted to pg_catalog.
SAFE_FUNCTIONS = set("""
ABS AVG COUNT MAX MIN SUM ROUND CEIL CEILING FLOOR LOWER UPPER LENGTH CHAR_LENGTH
CHARACTER_LENGTH CONCAT CONCAT_WS SUBSTRING SUBSTR TRIM LTRIM RTRIM REPLACE
COALESCE NULLIF CAST TRY_CAST EXTRACT DATE_TRUNC TIMESTAMP_TRUNC DATE_PART
CURRENT_DATE CURRENT_TIMESTAMP CURRENT_TIME NOW TO_CHAR TO_DATE TO_TIMESTAMP
GREATEST LEAST CASE IF ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE
NTILE PERCENT_RANK CUME_DIST STDDEV STDDEV_POP STDDEV_SAMP VARIANCE VAR_POP VAR_SAMP
STRING_AGG GROUP_CONCAT ARRAY_AGG BOOL_AND BOOL_OR POSITION STR_POSITION
POWER POW SQRT MOD SIGN DATE_ADD DATE_SUB INTERVAL TIME_TO_STR
""".split())


class QueryValidator:
    @staticmethod
    def _strip_markdown(raw_string):
        if not isinstance(raw_string, str):
            return ""
        return re.sub(r'\s*```$', '', re.sub(r'^\s*```(?:sql|postgresql)?\s*', '', raw_string, flags=re.I)).strip()

    @classmethod
    def inspect(cls, raw_sql, allowed_tables):
        clean = cls._strip_markdown(raw_sql)
        if not clean or len(clean) > 40000:
            raise SecurityException("Empty or oversized SQL.")
        try:
            statements = [s for s in sqlglot.parse(clean, read="postgres") if s is not None]
            if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.SetOperation)):
                raise SecurityException("Exactly one read-only SELECT is required.")
            ast = statements[0]
            forbidden = (exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock, exp.Transaction,
                         exp.Commit, exp.Rollback, exp.Parameter, exp.Placeholder, exp.Dot,
                         exp.Operator, exp.ObjectIdentifier, exp.Collate)
            for node in ast.walk():
                if isinstance(node, forbidden):
                    raise SecurityException("Unsupported or unsafe SQL operation.")
                if isinstance(node, exp.DataType) and node.this == exp.DataType.Type.USERDEFINED:
                    raise SecurityException("User-defined SQL types are not permitted.")
                if isinstance(node, exp.Func) and not isinstance(node, (exp.And, exp.Or, exp.Exists)):
                    name = node.name.upper() if isinstance(node, exp.Anonymous) else node.sql_name().upper()
                    if name not in SAFE_FUNCTIONS:
                        raise SecurityException("SQL function not permitted.")
            if any(w.args.get("recursive") for w in ast.find_all(exp.With)):
                raise SecurityException("Recursive queries are not supported.")
            tables = set()
            inspected = set()
            for scope in traverse_scope(ast):
                for source_node, source in scope.selected_sources.values():
                    if isinstance(source_node, exp.Table):
                        inspected.add(id(source_node))
                    if isinstance(source, Scope):
                        # A CTE name is not a physical table; qualified names are never CTEs.
                        if isinstance(source_node, exp.Table) and (source_node.db or source_node.catalog):
                            raise SecurityException("Qualified CTE reference is not permitted.")
                        continue
                    if not isinstance(source, exp.Table) or not isinstance(source.this, exp.Identifier):
                        raise SecurityException("Only ordinary tables and subqueries are supported.")
                    inspected.add(id(source))
                    name = source.name if source.this.args.get("quoted") else source.name.lower()
                    db = source.args.get("db")
                    schema = source.db if db is not None and db.args.get("quoted") else source.db.lower()
                    if source.catalog or schema not in ("", "public") or name not in allowed_tables:
                        raise SecurityException("Access denied to one or more tables.")
                    tables.add(name)
                    # Force the same physical schema that authorized schema discovery uses.
                    source.set("db", exp.to_identifier("public", quoted=True))
                    source.set("this", exp.to_identifier(name, quoted=bool(source.this.args.get("quoted"))))
            if any(id(t) not in inspected for t in ast.find_all(exp.Table)):
                raise SecurityException("Unresolved table reference.")
            if not tables:
                raise SecurityException("Query must reference an authorized table.")
            # Execute the parsed, canonicalized statement, not the unchecked original string.
            return ast.sql(dialect="postgres", comments=False, unsupported_level=sqlglot.ErrorLevel.RAISE), tables
        except SecurityException:
            raise
        except Exception as exc:
            raise SecurityException("Invalid or unsupported SQL.") from exc

    @classmethod
    def validate_query(cls, raw_sql, allowed_tables):
        return cls.inspect(raw_sql, allowed_tables)[0]
