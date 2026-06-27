from abc import ABC
from backend.database.repository_interface import GraphRepository

class BaseMemory(ABC):
    """
    Base memory wrapper class. Provides a generic reference to the repository
    and defines basic initialization.
    """
    def __init__(self, repo: GraphRepository):
        self.repo = repo
