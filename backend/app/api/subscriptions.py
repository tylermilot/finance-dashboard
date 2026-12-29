from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.subscriptions import Subscriptions, compute_subscriptions
from app.sources import DataSource

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])


@router.get("", response_model=Subscriptions)
def get_subscriptions(source: DataSource = Depends(data_source)) -> Subscriptions:
    return compute_subscriptions(source)
