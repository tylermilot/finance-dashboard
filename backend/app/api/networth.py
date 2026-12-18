from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.networth import NetWorth, compute_net_worth
from app.sources import DataSource

router = APIRouter(prefix="/api/net-worth", tags=["net worth"])


@router.get("", response_model=NetWorth)
def get_net_worth(source: DataSource = Depends(data_source)) -> NetWorth:
    return compute_net_worth(source)
