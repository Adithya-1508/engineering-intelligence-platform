from enum import Enum

class Capability(str, Enum):
    PLANNING = "planning"
    REASONING = "reasoning"
    CODING = "coding"
    EXTRACTION = "extraction"
    EMBEDDING = "embedding"
    RERANKING = "reranking"
