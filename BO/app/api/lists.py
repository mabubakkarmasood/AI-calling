"""
API endpoints for managing Lead Lists.
Lists allow grouping leads for easy assignment to campaigns.
"""
import logging
from typing import Optional, List as PyList
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.list import List as ListModel
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.user import User
from app.schemas.list import (
    ListCreate,
    ListUpdate,
    ListResponse,
    ListDetailResponse,
    ListListResponse,
    AddLeadsToListRequest,
    RemoveLeadsFromListRequest,
)
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

logger = logging.getLogger(__name__)
router = APIRouter()


def _registry(db: Session):
    from app.services.feature_usage_registry import FeatureUsageRegistry

    return FeatureUsageRegistry(db)


@router.get("", response_model=ListListResponse)
def list_lists(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get all lists for the tenant."""
    query = db.query(ListModel).filter(ListModel.tenant_id == tenant_id)

    if search:
        search_term = f"%{search}%"
        query = query.filter(ListModel.name.ilike(search_term))

    total = query.count()
    lists = query.order_by(ListModel.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    # Get lead counts for each list
    list_responses = []
    for lst in lists:
        lead_count = len(lst.leads) if lst.leads else 0
        
        list_data = ListResponse.model_validate(lst)
        list_data.lead_count = lead_count
        list_responses.append(list_data)

    return ListListResponse(
        lists=list_responses,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{list_id}", response_model=ListDetailResponse)
def get_list(
    list_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get a single list with its leads."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    # Get leads in this list - convert to dicts (Pydantic expects dicts, not ORM objects)
    leads = lst.leads
    lead_data = [
        {
            "id": str(lead.id),
            "name": lead.name,
            "phone": lead.phone,
            "email": lead.email,
            "company": lead.company,
            "status": lead.status,
            "integration_source": lead.integration_source,
        }
        for lead in leads
    ]

    return ListDetailResponse(
        id=lst.id,
        tenant_id=lst.tenant_id,
        name=lst.name,
        description=lst.description,
        lead_count=len(leads),
        created_at=lst.created_at,
        updated_at=lst.updated_at,
        leads=lead_data,
    )


@router.post("", response_model=ListResponse, status_code=status.HTTP_201_CREATED)
def create_list(
    list_data: ListCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Create a new list."""
    reg = _registry(db)
    allowed, err_msg, cur, lim = reg.check_allowed(tenant_id, "lists")
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": err_msg,
                "feature": "lists",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )

    lst = ListModel(tenant_id=tenant_id, **list_data.model_dump())
    db.add(lst)
    db.commit()
    db.refresh(lst)
    return ListResponse.model_validate(lst)


@router.put("/{list_id}", response_model=ListResponse)
def update_list(
    list_id: UUID,
    update_data: ListUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Update a list."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    update_dict = update_data.model_dump(exclude_unset=True)
    for key, value in update_dict.items():
        setattr(lst, key, value)

    db.commit()
    db.refresh(lst)
    return ListResponse.model_validate(lst)


@router.delete("/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_list(
    list_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Delete a list."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    db.delete(lst)
    db.commit()


@router.post("/{list_id}/leads", response_model=dict)
def add_leads_to_list(
    list_id: UUID,
    request: AddLeadsToListRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Add leads to a list."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    # Verify all leads belong to tenant
    leads = db.query(Lead).filter(
        Lead.id.in_(request.lead_ids),
        Lead.tenant_id == tenant_id,
    ).all()

    if len(leads) != len(request.lead_ids):
        raise HTTPException(status_code=400, detail="Some leads not found or don't belong to your tenant")

    # Add leads to list (SQLAlchemy handles duplicates)
    added = 0
    for lead in leads:
        if lead not in lst.leads:
            lst.leads.append(lead)
            added += 1

    db.commit()
    return {"message": f"Added {added} lead(s) to list", "added": added, "total_in_list": len(lst.leads)}


@router.post("/{list_id}/leads/remove", response_model=dict)
def remove_leads_from_list(
    list_id: UUID,
    request: RemoveLeadsFromListRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Remove leads from a list."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    # Get leads to remove
    leads_to_remove = db.query(Lead).filter(
        Lead.id.in_(request.lead_ids),
        Lead.tenant_id == tenant_id,
    ).all()

    removed = 0
    for lead in leads_to_remove:
        if lead in lst.leads:
            lst.leads.remove(lead)
            removed += 1

    db.commit()
    return {"message": f"Removed {removed} lead(s) from list", "removed": removed, "total_in_list": len(lst.leads)}


@router.post("/{list_id}/assign-to-campaign", response_model=dict)
def assign_list_to_campaign(
    list_id: UUID,
    campaign_id: UUID = Query(...),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Assign all leads from a list to a campaign."""
    lst = db.query(ListModel).filter(ListModel.id == list_id, ListModel.tenant_id == tenant_id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")

    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id,
        Campaign.tenant_id == tenant_id,
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    from app.services.campaign_engine import sync_campaign_leads_from_list
    from app.utils.campaign_lead_rules import skip_reason_for_status

    campaign.list_id = list_id
    stats = sync_campaign_leads_from_list(db, campaign)
    db.commit()
    db.refresh(campaign)

    skipped_details = [
        {
            "status": status,
            "count": count,
            "reason": skip_reason_for_status(status, campaign.campaign_type) or "",
        }
        for status, count in sorted((stats.get("skipped_by_status") or {}).items())
    ]

    linked = int(stats.get("linked", 0))
    new_links = int(stats.get("new_links", 0))
    callable_n = int(stats.get("callable", 0))
    skipped_n = int(stats.get("skipped", 0))
    return {
        "message": (
            f"Linked {linked} leads to campaign '{campaign.name}' "
            f"({new_links} newly added; other campaigns keep their roster): "
            f"{callable_n} eligible to call, {skipped_n} linked only"
        ),
        "list_id": str(list_id),
        "campaign_id": str(campaign_id),
        "campaign_name": campaign.name,
        "list_name": lst.name,
        "total_leads_in_list": stats.get("total_in_list", len(lst.leads)),
        "leads_linked": stats.get("linked", 0),
        "leads_callable": stats.get("callable", 0),
        "leads_skipped": stats.get("skipped", 0),
        "skipped_by_status": skipped_details,
        "campaign_total_leads": int(campaign.total_leads or 0),
    }
