from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.loans import Loans, compute_loans
from app.sources import DataSource

router = APIRouter(prefix="/api/loans", tags=["loans"])


@router.get("", response_model=Loans)
def get_loans(source: DataSource = Depends(data_source)) -> Loans:
    return compute_loans(source)
