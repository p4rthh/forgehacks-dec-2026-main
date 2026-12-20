"""SameDeal document reader package."""

from reader.schema import (
    ALL_FACT_NAMES,
    FACT_NAMES,
    RECRUITER_FACT_NAMES,
    DocumentReading,
    Fact,
    QualityIssue,
    QualityReport,
    RawFactExtraction,
)
from reader.pipeline import DocumentReaderPipeline
from reader.promise import read_promise

__all__ = [
    "ALL_FACT_NAMES",
    "FACT_NAMES",
    "RECRUITER_FACT_NAMES",
    "DocumentReading",
    "DocumentReaderPipeline",
    "Fact",
    "QualityIssue",
    "QualityReport",
    "RawFactExtraction",
    "read_promise",
]
