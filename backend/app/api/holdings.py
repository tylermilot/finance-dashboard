from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.holdings import Holdings, compute_holdings
from app.sources import DataSource

router = APIRouter(prefix="/api/holdings", tags=["holdings"])


@router.get("", response_model=Holdings)
def get_holdings(source: DataSource = Depends(data_source)) -> Holdings:
    return compute_holdings(source)
