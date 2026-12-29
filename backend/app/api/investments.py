from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.investments import Investments, compute_investments
from app.sources import DataSource

router = APIRouter(prefix="/api/investments", tags=["investments"])


@router.get("", response_model=Investments)
def get_investments(source: DataSource = Depends(data_source)) -> Investments:
    return compute_investments(source)
