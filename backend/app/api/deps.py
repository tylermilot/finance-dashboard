from typing import Annotated

from fastapi import Header, HTTPException, Query

from app.sources import DataSource, SourceName, get_source


def data_source(source: SourceName = Query(SourceName.MOCK)) -> DataSource:
    """Every endpoint takes ?source=mock|real; the frontend toggle sets it."""
    return get_source(source)


def from_dashboard(x_dashboard: Annotated[str | None, Header()] = None) -> None:
    """For calls that change something. A browser won't let another website send this header here without
    permission, which main.py never gives."""
    if x_dashboard is None:
        raise HTTPException(403, "missing X-Dashboard header")
