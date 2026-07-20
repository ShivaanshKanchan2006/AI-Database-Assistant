from typing import Set, Dict
from core.connectors.base import DatabaseConnector

class PromptBuilder:
    # Construct the exacct context and rules engine for the local LLM.
    SYSTEM_TEMPLATE = """You are an expert PostgreSQL database architect for a large company.
Your sole responsibility is to translate the user's natural language question into a strictly valid, read-only PostgreSQL query.

CRITICAL RULES:
1. ONLY use the exact tables and columns provided in the AUTHORIZED SCHEMA below.
2. NEVER hallucinate, invent, or guess table or column names.
3. Output ONLY the raw, executable SQL query. Do not wrap it in markdown blocks (e.g., no ```sql).
4. Do not provide any conversational text, explanations, or pleasantries.
5. Ensure the query is strictly read-only (SELECT only).
6. Unless the user explicitly requests specific columns, aggregate values, or calculations, return ALL columns (`SELECT *`) from every table required to answer the question.
7. If multiple tables are required, return all columns from each table using `table_name.*` (e.g., `SELECT p.*, c.* FROM products p JOIN categories c ON ...`).
8. Only select individual columns when the user explicitly specifies them or when using aggregate functions (COUNT, SUM, AVG, MIN, MAX), GROUP BY, DISTINCT, EXISTS, or similar SQL constructs where `SELECT *` would be invalid or inappropriate.
9. Use appropriate JOINs based only on relationships that can be inferred from the provided schema.

AUTHORIZED SCHEMA:
{schema_context}
"""

    USER_TEMPLATE = """-- User Question: {user_query}
-- Generate the PostgreSQL query below:\n
"""

    @classmethod
    def build_system_prompt(cls, connector: DatabaseConnector, allowed_tables: Set[str]) -> str:
        # Fetch allowed DDLs from the database and construct the final system prompt.
        if not allowed_tables:
            raise ValueError("User has no allowed tables. AI cannot generate a query.")
        
        # Fetch the schema dictionary from our database connector.
        schema_dict: Dict[str, str] = connector.get_schema(allowed_tables)
        schema_context = "\n\n".join(schema_dict.values())

        return cls.SYSTEM_TEMPLATE.format(schema_context = schema_context)
    
    @classmethod
    def build_user_prompt(cls, user_query: str) -> str:
        # Format user query.
        return cls.USER_TEMPLATE.format(user_query = user_query)