"""Public website pricing compare (admin packages + feature modules)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.pricing_compare_public import build_public_pricing_compare, build_public_website_packages

router = APIRouter()


@router.get("/packages")
def get_website_packages(db: Session = Depends(get_db)):
    """Active admin packages marked show_on_website (marketing pricing cards)."""
    return build_public_website_packages(db)


@router.get("/compare")
def get_pricing_compare(db: Session = Depends(get_db)):
    """
    Matrix for marketing “Compare plans” modal.
    Rows = active feature module properties; columns = active admin packages.
    """
    return build_public_pricing_compare(db)
