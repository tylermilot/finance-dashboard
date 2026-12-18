from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import data_source
from app.services.spending import Spending, compute_spending
from app.sources import DataSource

router = APIRouter(prefix="/api/spending", tags=["spending"])


@router.get("", response_model=Spending)
def get_spending(
    source: DataSource = Depends(data_source),
    year: int | None = Query(None, description="omit for all time"),
    month: int | None = Query(None, ge=1, le=12, description="needs year"),
) -> Spending:
    if month is not None and year is None:
        raise HTTPException(status_code=422, detail="month needs a year")
    return compute_spending(source, year, month)
