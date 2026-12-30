from abc import ABC, abstractmethod


class DatabaseConnector(ABC):
    def __init__(self, connection_uri: str):
        self.connection_uri = connection_uri
        self.connection = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @abstractmethod
    def connect(self):
        pass

    @abstractmethod
    def close(self):
        pass

    @abstractmethod
    def execute_query(self, query: str, allowed_tables: set):
        pass

    @abstractmethod
    def get_schema(self, allowed_tables: set):
        pass
