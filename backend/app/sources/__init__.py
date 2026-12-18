"""Data sources: where accounts, balances and transactions come from."""

from enum import StrEnum

from app.sources.base import DataSource
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource


class SourceName(StrEnum):
    MOCK = "mock"
    REAL = "real"


def get_source(name: SourceName) -> DataSource:
    if name is SourceName.MOCK:
        return MockDataSource()
    return RealDataSource()


__all__ = ["DataSource", "SourceName", "get_source"]
