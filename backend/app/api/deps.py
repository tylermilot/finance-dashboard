from fastapi import Query

from app.sources import DataSource, SourceName, get_source


def data_source(source: SourceName = Query(SourceName.MOCK)) -> DataSource:
    """Every endpoint takes ?source=mock|real; the frontend toggle sets it."""
    return get_source(source)
