from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.credit import Credit, compute_credit
from app.sources import DataSource

router = APIRouter(prefix="/api/credit", tags=["credit"])


@router.get("", response_model=Credit)
def get_credit(source: DataSource = Depends(data_source)) -> Credit:
    return compute_credit(source)
