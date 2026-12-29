from fastapi import APIRouter, Depends, Query

from app.api.deps import data_source
from app.services.earnings import Earnings, compute_earnings
from app.sources import DataSource

router = APIRouter(prefix="/api/earnings", tags=["earnings"])


@router.get("", response_model=Earnings)
def get_earnings(
    source: DataSource = Depends(data_source),
    year: int | None = Query(None, description="omit for one entry per year; set for that year's months"),
) -> Earnings:
    return compute_earnings(source, year)
