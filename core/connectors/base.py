from abc import ABC, abstractmethod
from typing import List, Dict, Any, Tuple

class DatabaseConnector(ABC):
    # ABC enforcing the contract for all external ERP db connections.
    def __init__(self, connection_uri: str):
        self.connection_uri = connection_uri
        self.connection = None

    @abstractmethod
    def connect(self) -> None:
        # Establish db connection.
        pass

    @abstractmethod
    def close(self) -> None:
        # Safely terminate db connection.
        pass

    @abstractmethod
    def execute_query(self, query: str) -> Tuple[List[str], List[Dict[str, Any]]]:
        # Executes a valid query.
        # Returns tuple containing: (list of column names, list of row dictionaries)
        pass

    @abstractmethod
    def get_schema(self, allowed_tables: set) -> Dict[str, str]:
        # Retrieve table schema strictly filtered by the user's allowed_tables.
        pass