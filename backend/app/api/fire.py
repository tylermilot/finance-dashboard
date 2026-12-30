from fastapi import APIRouter, Depends

from app.api.deps import data_source
from app.services.fire import Fire, compute_fire
from app.sources import DataSource

router = APIRouter(prefix="/api/fire", tags=["fire"])


@router.get("", response_model=Fire)
def get_fire(source: DataSource = Depends(data_source)) -> Fire:
    return compute_fire(source)
