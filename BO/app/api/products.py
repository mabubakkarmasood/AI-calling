"""Tenant product catalog CRUD API."""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.product import Product
from app.utils.auth_utils import get_current_user

router = APIRouter()


class ProductCreate(BaseModel):
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    currency: str = "USD"
    category: Optional[str] = None
    is_active: bool = True
    sort_order: int = 0


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


@router.get("")
def list_products(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    products = (
        db.query(Product)
        .filter(Product.tenant_id == current_user.tenant_id)
        .order_by(Product.sort_order, Product.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "description": p.description,
            "image_url": p.image_url,
            "price": float(p.price) if p.price else None,
            "currency": p.currency,
            "category": p.category,
            "is_active": p.is_active,
            "sort_order": p.sort_order,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in products
    ]


@router.post("", status_code=201)
def create_product(
    body: ProductCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = Product(
        tenant_id=current_user.tenant_id,
        name=body.name,
        description=body.description,
        image_url=body.image_url,
        price=body.price,
        currency=body.currency,
        category=body.category,
        is_active=body.is_active,
        sort_order=body.sort_order,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return {
        "id": str(product.id),
        "name": product.name,
        "description": product.description,
        "image_url": product.image_url,
        "price": float(product.price) if product.price else None,
        "currency": product.currency,
        "category": product.category,
        "is_active": product.is_active,
        "sort_order": product.sort_order,
    }


@router.put("/{product_id}")
def update_product(
    product_id: UUID,
    body: ProductUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    for field, value in body.dict(exclude_unset=True).items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return {
        "id": str(product.id),
        "name": product.name,
        "description": product.description,
        "image_url": product.image_url,
        "price": float(product.price) if product.price else None,
        "currency": product.currency,
        "category": product.category,
        "is_active": product.is_active,
        "sort_order": product.sort_order,
    }


@router.delete("/{product_id}", status_code=204)
def delete_product(
    product_id: UUID,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(product)
    db.commit()
