import psycopg2
from psycopg2.extras import RealDictCursor
from typing import List, Dict, Any, Tuple
from .base import DatabaseConnector
from .validator import QueryValidator

class PostgresConnector(DatabaseConnector):
    def connect(self) -> None:
        # Extablish a connection and enforce a strict read only session.
        if not self.connection or self.connection.closed:
            self.connection = psycopg2.connect(self.connection_uri)
            self.connection.set_session(readonly = True, autocommit = True)

    def close(self):
        if self.connection or not self.connection.closed:
            self.connection.close()

    def execute_query(self, query: str, allowed_tables: set) -> Tuple[List[str], List[Dict[str, Any]]]:
        safe_query = QueryValidator.validate_query(query, allowed_tables)
        
        self.connect()
        try:
            with self.connection.cursor(cursor_factory = RealDictCursor) as cursor:
                cursor.execute(safe_query)

                # Fetch column names from cursor description.
                columns = [desc[0] for desc in cursor.description] if cursor.description else []

                # Fetch all rows as a list of dict.
                rows = cursor.fetchall()

                return columns, rows
        except Exception as e:
            raise Exception(f"PostgreSQL Execution Error: f{str(e)}")
        
    def get_schema(self, allowed_tables: set) -> Dict[str, str]:
        # Queries the information_schema to get DDL/schema info only tables user is authorized for.
        if not allowed_tables:
            return {}
        
        self.connect()
        schema_dict = {}

        query = """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            AND table_name = ANY(%s);
        """

        try:
            with self.connection.cursor() as cursor:
                cursor.execute(query, (list(allowed_tables),))
                result = cursor.fetchall()

                # Group columns by table.
                for row in result:
                    t_name = row[0]
                    c_name = row[1]
                    d_type = row[2]

                    if t_name not in schema_dict:
                        schema_dict[t_name] = []
                    schema_dict[t_name].append(f"{c_name} {d_type}")

            # Format output string to be easily readable by an LLM.
            formatted_schema = {}
            for table, columns in schema_dict.items():
                formatted_schema[table] = f"CREATE TABLE {table} (\n" + ",\n".join(columns) + "\n);"
            
            return formatted_schema
        
        except Exception as e:
            raise Exception(f"Schema Retrival Error: {str(e)}")