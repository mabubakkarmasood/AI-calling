import csv
import io
import json
import logging
from datetime import datetime
from typing import Optional, List
from uuid import UUID
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from app.utils.openai_client import openai_client

from app.config import get_settings
from app.database import get_db
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.user import User
from app.models.tenant import Tenant
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.schemas.lead import LeadCreate, LeadUpdate, LeadResponse, LeadBulkImport, LeadListResponse
from app.services.crm.zoho import ZohoCRMService
from app.services.crm.hubspot import HubSpotCRMService
from app.services.crm.salesforce import SalesforceCRMService
from app.services.crm.brevo import BrevoCRMService
from app.services.crm.apollo import ApolloCRMService
from app.services.usage_service import UsageService

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()


def _other_lead_with_phone(
    db: Session,
    tenant_id: UUID,
    phone: Optional[str],
    exclude_lead_id: Optional[UUID] = None,
) -> Optional[Lead]:
    raw = (phone or "").strip()
    if not raw:
        return None
    q = db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.phone == raw)
    if exclude_lead_id:
        q = q.filter(Lead.id != exclude_lead_id)
    return q.first()


def _duplicate_phone_http(existing: Lead) -> HTTPException:
    label = (existing.name or "").strip() or "another lead"
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            f"Phone {existing.phone} is already used by {label}. "
            "Each lead must have a unique phone number."
        ),
    )


def _registry(db: Session):
    from app.services.feature_usage_registry import FeatureUsageRegistry

    return FeatureUsageRegistry(db)


def _feature_limit_402(feature: str, err_msg: str, cur: int, lim: int | None) -> HTTPException:
    return HTTPException(
        status_code=402,
        detail={
            "error": err_msg,
            "feature": feature,
            "current_usage": cur,
            "limit": lim,
            "upgrade_url": "/billing",
        },
    )


# ── AI Column Mapper ─────────────────────────────────────────────────

# Our target lead fields
LEAD_FIELDS = {
    "name": "The person's full name (first + last name, contact person, POC, etc.)",
    "phone": "Personal / mobile phone number (cell, mobile, direct number)",
    "company_phone": "Company / office / work phone number (landline, office line, business number)",
    "email": "Email address (personal or work email)",
    "company": "Company / organization / business name they work at",
    "title": "Job title / designation / role / position",
    "industry": "Industry / sector / vertical / business category (e.g. Healthcare, Tech, Real Estate)",
    "address": "Physical address / location / city / state / country",
}


async def ai_map_columns(headers: list[str], sample_rows: list[dict]) -> dict[str, str]:
    """
    Use OpenAI to intelligently map spreadsheet column names to our lead fields.
    Returns a dict like {"Original Column Name": "our_field_name"}.
    """
    if not settings.OPENAI_API_KEY:
        return {}

    # Build a sample of data for context
    sample_text = ""
    for i, row in enumerate(sample_rows[:3]):
        sample_text += f"Row {i+1}: {json.dumps(row, default=str)}\n"

    field_desc = "\n".join(f'  - "{k}": {v}' for k, v in LEAD_FIELDS.items())

    prompt = f"""You are a data mapping assistant. Given spreadsheet column headers and sample data, map each column to the most appropriate lead field.

TARGET FIELDS:
{field_desc}

SPREADSHEET COLUMNS: {json.dumps(headers)}

SAMPLE DATA:
{sample_text}

RULES:
- Map each spreadsheet column to exactly ONE target field or "skip" if it doesn't match any field.
- Use the column name AND the actual data values to determine the correct mapping.
- SKIP metadata fields: IDs, URLs, LinkedIn/Facebook/Twitter links, status fields, dates, owner fields, counts, scores, verification fields, etc.
- Phone numbers: Mobile/cell/personal/direct numbers -> "phone". Office/work/company/corporate numbers -> "company_phone".
- Names: If "First Name" and "Last Name" are separate columns, map BOTH to "name" (they will be combined). Full name columns also map to "name".
- IMPORTANT: If you see "First Name" and "Last Name" columns, map BOTH to "name". Example: {{"First Name": "name", "Last Name": "name"}}
- Email: Only map columns that contain actual email addresses. Skip "Company Name for Emails", "Email Status", "Email Source", etc.
- Company: Map company/organization/business name columns to "company". Skip company addresses, phone numbers (those map separately).
- Title: Job title, position, designation, role -> "title".
- Industry: Industry, sector, vertical, category -> "industry".
- Address: Physical address, location, city, state, country -> "address". Prefer "Company Address" over just "City".

EXAMPLES OF WHAT TO SKIP:
- "Contact Owner", "Account Owner" -> skip (metadata)
- "Last Contacted", "Email Sent" -> skip (dates/status)
- "Person Linkedin Url", "Company Linkedin Url" -> skip (URLs)
- "Apollo Contact Id", "Apollo Account Id" -> skip (IDs)
- "Email Status", "Email Source", "Email Confidence" -> skip (metadata)
- "Qualify Contact", "Stage", "Lists" -> skip (metadata)

Return ONLY a valid JSON object. Keys are the exact original column names, values are the target field names or "skip".
Example: {{"First Name": "name", "Last Name": "name", "Email": "email", "Mobile Phone": "phone", "Company Phone": "company_phone", "Company Name": "company", "Title": "title", "Industry": "industry", "Company Address": "address", "Contact Owner": "skip", "Email Status": "skip"}}

JSON:"""

    try:
        client = openai_client(timeout=60.0)
        # Increase max_tokens for files with many columns (70+ columns need ~2000 tokens)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=2500,  # Increased for large column lists
        )
        raw = response.choices[0].message.content.strip()
        
        # Extract JSON from response (handle markdown code blocks and extra text)
        if "```" in raw:
            parts = raw.split("```")
            for part in parts:
                if "json" in part.lower():
                    raw = part
                    if raw.lower().startswith("json"):
                        raw = raw[4:]
                    raw = raw.strip()
                    break
        
        # Try to find JSON object boundaries
        start_idx = raw.find("{")
        end_idx = raw.rfind("}")
        if start_idx >= 0 and end_idx > start_idx:
            raw = raw[start_idx:end_idx + 1]
        
        # Try to fix incomplete JSON by finding the last complete entry
        # If JSON is truncated, try to extract what we can
        try:
            mapping = json.loads(raw)
        except json.JSONDecodeError as json_err:
            # Try to extract partial JSON by finding the last complete key-value pair
            # Look for pattern: "key": "value",
            import re
            # Find all complete "key": "value" pairs
            pattern = r'"([^"]+)":\s*"([^"]+)"'
            matches = re.findall(pattern, raw)
            if matches:
                mapping = {key: value for key, value in matches}
                logger.warning(f"AI returned incomplete JSON. Extracted partial mapping: {len(mapping)} columns out of {len(headers)} total columns")
                logger.debug(f"JSON error: {json_err}. Response length: {len(raw)} chars")
            else:
                logger.warning(f"Could not extract any mapping from AI response. JSON error: {json_err}")
                raise
        
        logger.info(f"AI column mapping: {mapping}")
        return mapping
    except json.JSONDecodeError as e:
        logger.warning(f"AI column mapping JSON parse failed: {e}. Response length: {len(raw)} chars")
        logger.debug(f"Response preview: {raw[:500]}...")
        return {}
    except Exception as e:
        logger.warning(f"AI column mapping failed, falling back to manual: {e}")
        return {}


def fallback_map_columns(headers: list[str]) -> dict[str, str]:
    """Simple keyword-based fallback if AI is unavailable."""
    mapping = {}
    
    # Fields that should be skipped (metadata, IDs, URLs, dates, etc.)
    skip_patterns = [
        "id", "url", "linkedin", "facebook", "twitter", "website", "status", 
        "source", "confidence", "verified", "owner", "contacted", "sent", 
        "open", "bounced", "replied", "demoed", "stage", "list", "employees",
        "revenue", "funding", "raised", "subsidiary", "technologies", "keywords",
        "intent", "score", "topic", "qualify", "apollo", "account", "secondary",
        "tertiary", "primary", "catch", "all", "last verified", "location"
    ]
    
    def should_skip(header: str) -> bool:
        """Check if header should be skipped (metadata field)."""
        h_lower = header.lower()
        return any(pattern in h_lower for pattern in skip_patterns)
    
    # Exact match priorities (check these first)
    exact_matches = {
        "email": ["email"],
        "name": ["name", "full name", "full_name"],
        "phone": ["phone", "mobile phone", "mobile_phone", "cell phone", "cell_phone"],
        "company_phone": ["company phone", "company_phone"],
    }
    
    # Keywords for fuzzy matching (more specific to avoid false positives)
    keywords = {
        "name": ["first name", "last name", "first_name", "last_name", "full name", "full_name"],
        "phone": ["mobile phone", "mobile_phone", "cell phone", "cell_phone", "work direct phone", "work_direct_phone", "home phone", "home_phone", "direct phone", "direct_phone"],
        "company_phone": ["company phone", "company_phone", "corporate phone", "corporate_phone", "office phone", "office_phone", "work phone", "work_phone", "business phone", "business_phone", "landline"],
        "email": ["email_address", "e-mail", "mail"],
        "company": ["company name", "company_name", "organization", "organisation", "org name", "business name"],
        "title": ["title", "job title", "job_title", "position", "designation", "job role", "job_role"],
        "industry": ["industry", "sector", "vertical", "business category"],
        "address": ["company address", "company_address", "full address", "full_address", "street address", "street_address"],
    }
    
    used_fields = set()
    
    # First pass: exact matches (prioritize these)
    for header in headers:
        if should_skip(header):
            continue
        h_lower = header.lower().strip()
        # Exact match for "Email" column
        if h_lower == "email" and "email" not in used_fields:
            mapping[header] = "email"
            used_fields.add("email")
        # Other exact matches
        for field, exact_list in exact_matches.items():
            if field in used_fields:
                continue
            for exact in exact_list:
                if h_lower == exact or h_lower.replace(" ", "_") == exact:
                    mapping[header] = field
                    used_fields.add(field)
                    break
    
    # Second pass: handle First Name + Last Name (both map to "name")
    first_name_col = None
    last_name_col = None
    for header in headers:
        if header in mapping or should_skip(header):
            continue
        h_lower = header.lower().strip()
        if h_lower in ["first name", "first_name"]:
            first_name_col = header
        elif h_lower in ["last name", "last_name"]:
            last_name_col = header
    
    # Map First Name + Last Name to "name" (both will be combined)
    if first_name_col and last_name_col:
        # Both exist - map both to "name"
        mapping[first_name_col] = "name"
        mapping[last_name_col] = "name"
        if "name" not in used_fields:
            used_fields.add("name")
    elif first_name_col and "name" not in used_fields:
        # Only first name exists
        mapping[first_name_col] = "name"
        used_fields.add("name")
    elif last_name_col and "name" not in used_fields:
        # Only last name exists
        mapping[last_name_col] = "name"
        used_fields.add("name")
    
    # Third pass: fuzzy keyword matching (skip already mapped and metadata)
    for header in headers:
        if header in mapping or should_skip(header):
            continue
        h_lower = header.lower().strip()
        matched = False
        for field, kws in keywords.items():
            if field in used_fields and field != "name":  # Allow multiple name columns
                continue
            for kw in kws:
                kw_normalized = kw.replace(" ", "_")
                h_normalized = h_lower.replace(" ", "_")
                # More strict matching: keyword must be a significant part of the header
                if kw_normalized == h_normalized or h_normalized.startswith(kw_normalized) or h_normalized.endswith(kw_normalized):
                    # Additional checks for specific fields
                    if field == "email":
                        if ("company" in h_lower and "name" in h_lower) or h_lower.startswith("company"):
                            continue
                        if "email" not in h_lower and "mail" not in h_lower:
                            continue
                    elif field == "name":
                        # Only match if it's clearly a name field, not metadata
                        if any(x in h_lower for x in ["owner", "contacted", "id", "url", "qualify"]):
                            continue
                    mapping[header] = field
                    if field != "name":
                        used_fields.add(field)
                    matched = True
                    break
            if matched:
                break
    
    return mapping


def apply_mapping(rows: list[dict], mapping: dict[str, str]) -> list[dict]:
    """Apply column mapping to rows, combining first/last name if needed."""
    leads = []
    # Find if there are separate first_name / last_name mapped to "name"
    name_cols = [col for col, field in mapping.items() if field == "name"]
    
    # Find all phone-related columns for fallback
    phone_cols = [col for col, field in mapping.items() if field == "phone"]
    company_phone_cols = [col for col, field in mapping.items() if field == "company_phone"]
    
    # Also find potential phone columns that weren't mapped (for fallback)
    all_headers = set(mapping.keys())
    potential_phone_keywords = ["phone", "mobile", "cell", "direct", "home", "work"]
    fallback_phone_cols = [
        col for col in all_headers 
        if any(kw in col.lower() for kw in potential_phone_keywords)
        and col not in phone_cols 
        and col not in company_phone_cols
        and mapping.get(col) == "skip"  # Only use skipped columns as fallback
    ]

    for row in rows:
        lead: dict[str, str] = {}

        # Handle name: combine multiple name columns
        if len(name_cols) > 1:
            name_parts = [str(row.get(col, "")).strip() for col in name_cols]
            lead["name"] = " ".join(p for p in name_parts if p)
        elif len(name_cols) == 1:
            lead["name"] = str(row.get(name_cols[0], "")).strip()

        # Map all other fields
        for col, field in mapping.items():
            if field == "name" or field == "skip":
                continue
            val = row.get(col)
            if val is None:
                continue
            val = str(val).strip()
            if val and val.lower() not in ["none", "n/a", "null", "undefined", ""]:
                # If field already has a value, append (e.g. multiple address columns)
                if field == "address" and lead.get("address"):
                    lead["address"] = lead["address"] + ", " + val
                else:
                    lead[field] = val

        # Smart phone extraction: try mapped phone columns first, then fallback columns
        if not lead.get("phone"):
            # Try mapped phone columns
            for col in phone_cols:
                val = row.get(col)
                if val is None:
                    continue
                val = str(val).strip()
                if val and val.lower() not in ["none", "n/a", "null", "undefined", ""]:
                    # Validate it looks like a phone number (has digits)
                    if any(c.isdigit() for c in val):
                        lead["phone"] = val
                        break
            
            # If still no phone, try fallback phone columns
            if not lead.get("phone"):
                for col in fallback_phone_cols:
                    val = row.get(col)
                    if val is None:
                        continue
                    val = str(val).strip()
                    if val and val.lower() not in ["none", "n/a", "null", "undefined", ""]:
                        # Validate it looks like a phone number (has digits)
                        if any(c.isdigit() for c in val):
                            lead["phone"] = val
                            break
                
                # Last resort: try company_phone as personal phone if still empty
                if not lead.get("phone") and company_phone_cols:
                    for col in company_phone_cols:
                        val = row.get(col)
                        if val is None:
                            continue
                        val = str(val).strip()
                        if val and val.lower() not in ["none", "n/a", "null", "undefined", ""]:
                            if any(c.isdigit() for c in val):
                                lead["phone"] = val
                                break

        # Only include if we have at least a name and phone
        if lead.get("name") and lead.get("phone"):
            leads.append(lead)

    return leads


@router.get("/industries", response_model=List[str])
def list_industries(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Return all distinct industry values for this tenant (for dropdown)."""
    rows = (
        db.query(Lead.industry)
        .filter(Lead.tenant_id == tenant_id, Lead.industry.isnot(None), Lead.industry != "")
        .distinct()
        .order_by(Lead.industry)
        .all()
    )
    return [r[0] for r in rows]


@router.get("", response_model=LeadListResponse)
def list_leads(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status_filter: Optional[str] = Query(None, alias="status"),
    industry: Optional[str] = Query(None),
    integration_source: Optional[str] = Query(None),
    search: Optional[str] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List all leads for the current tenant."""
    query = db.query(Lead).filter(Lead.tenant_id == tenant_id)

    if status_filter:
        query = query.filter(Lead.status == status_filter)
    if industry:
        query = query.filter(Lead.industry == industry)
    if integration_source:
        query = query.filter(Lead.integration_source == integration_source)
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (Lead.name.ilike(search_term)) |
            (Lead.email.ilike(search_term)) |
            (Lead.company.ilike(search_term)) |
            (Lead.phone.ilike(search_term)) |
            (Lead.industry.ilike(search_term)) |
            (Lead.address.ilike(search_term))
        )

    total = query.count()
    leads = query.order_by(Lead.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return LeadListResponse(
        leads=[LeadResponse.model_validate(l) for l in leads],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(
    lead_data: LeadCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Create a single lead."""
    reg = _registry(db)
    allowed, err_msg, cur, lim = reg.check_allowed(tenant_id, "lead_management")
    if not allowed:
        raise _feature_limit_402("lead_management", err_msg or "", cur, lim)

    lead_dict = lead_data.model_dump()
    # Set integration_source to manual if not provided
    if not lead_dict.get("integration_source"):
        lead_dict["integration_source"] = "manual"
    dup = _other_lead_with_phone(db, tenant_id, lead_dict.get("phone"))
    if dup:
        raise _duplicate_phone_http(dup)
    lead = Lead(tenant_id=tenant_id, **lead_dict)
    db.add(lead)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        dup = _other_lead_with_phone(db, tenant_id, lead_dict.get("phone"))
        if dup:
            raise _duplicate_phone_http(dup)
        raise HTTPException(status_code=409, detail="This phone number is already in use.")
    db.refresh(lead)
    return LeadResponse.model_validate(lead)


@router.post("/bulk", response_model=dict, status_code=status.HTTP_201_CREATED)
def bulk_import_leads(
    bulk_data: LeadBulkImport,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Import multiple leads at once."""
    n = len(bulk_data.leads)
    if n > 0:
        reg = _registry(db)
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        cur = reg.measure_usage(tenant, "lead_management") if tenant else 0
        allowed, err_msg, cur, lim = reg.check_allowed(
            tenant_id, "lead_management", current_override=cur + n - 1
        )
        if not allowed:
            raise _feature_limit_402("lead_management", err_msg or "", cur, lim)

    created = 0
    for lead_data in bulk_data.leads:
        lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
        db.add(lead)
        created += 1

    db.commit()
    return {"message": f"Successfully imported {created} leads", "count": created}


@router.post("/upload", response_model=dict, status_code=status.HTTP_201_CREATED)
async def upload_leads_file(
    file: UploadFile = File(...),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """
    Import leads from a CSV or XLSX file.
    Uses AI to automatically detect column mappings regardless of header names.
    Falls back to keyword matching if AI is unavailable.
    """
    filename = (file.filename or "").lower()
    if not filename.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only CSV and XLSX files are supported.")

    content = await file.read()
    raw_rows: list[dict] = []
    headers: list[str] = []

    # ── Step 1: Parse the file into raw rows with original headers ──
    try:
        if filename.endswith(".csv"):
            text = content.decode("utf-8", errors="ignore")
            reader = csv.DictReader(io.StringIO(text))
            headers = [h.strip() for h in (reader.fieldnames or []) if h]
            for row in reader:
                cleaned = {k.strip(): (v.strip() if v else "") for k, v in row.items() if k}
                if any(cleaned.values()):
                    raw_rows.append(cleaned)
        else:
            # XLSX
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = wb.active
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                vals = [str(c).strip() if c else "" for c in row]
                if i == 0:
                    headers = [v for v in vals if v]
                    continue
                if not any(vals):
                    continue
                row_dict = {headers[j]: vals[j] for j in range(min(len(headers), len(vals)))}
                raw_rows.append(row_dict)
            wb.close()
    except Exception as e:
        logger.error(f"Failed to parse file: {e}")
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {str(e)}")

    if not headers or not raw_rows:
        raise HTTPException(status_code=400, detail="File is empty or has no readable data.")

    logger.info(f"Parsed {len(raw_rows)} rows with headers: {headers}")

    # ── Step 2: AI-powered column mapping ──
    sample_rows = raw_rows[:5]  # Send first 5 rows as sample
    mapping = await ai_map_columns(headers, sample_rows)

    # Merge AI mapping with fallback if needed
    mapped_fields = set(mapping.values()) if mapping else set()
    has_required = "name" in mapped_fields and "phone" in mapped_fields
    
    if not mapping or not any(v != "skip" for v in mapping.values()):
        logger.info("AI mapping empty or all skipped, using fallback")
        mapping = fallback_map_columns(headers)
    elif not has_required:
        # AI mapping exists but missing required fields - merge with fallback
        logger.info("AI mapping incomplete, merging with fallback for missing fields")
        fallback = fallback_map_columns(headers)
        # Use AI mapping as base, fill in missing fields from fallback
        for header, field in fallback.items():
            if header not in mapping or mapping[header] == "skip":
                # Only add if it's a required field or if AI didn't map this column
                if field in ["name", "phone"] or header not in mapping:
                    mapping[header] = field
    
    # Final check: ensure we have name and phone
    mapped_fields = set(mapping.values())
    if "name" not in mapped_fields or "phone" not in mapped_fields:
        header_lower = {h.lower().replace(" ", "_") for h in headers}
        product_markers = {"product_id", "sku", "product_name", "brand_name", "sale_price", "barcode"}
        if len(header_lower & product_markers) >= 3:
            raise HTTPException(
                status_code=400,
                detail=(
                    "This file looks like a product catalog (product_id, sku, brand_name, etc.), "
                    "not a leads list. Import products from the Products page. "
                    "For leads, use a file with columns for contact name and phone number."
                ),
            )
        raise HTTPException(
            status_code=400,
            detail=(
                f"Could not identify Name and Phone columns. "
                f"Detected columns: {headers[:20]}{'...' if len(headers) > 20 else ''}. "
                f"Please ensure your file has columns for the person's name and phone number."
            ),
        )

    logger.info(f"Final column mapping: {mapping}")

    # ── Step 3: Apply mapping and create leads ──
    leads_data = apply_mapping(raw_rows, mapping)

    if not leads_data:
        # Debug: show what was extracted from first row
        sample_lead = {}
        if raw_rows:
            name_cols = [col for col, field in mapping.items() if field == "name"]
            phone_cols = [col for col, field in mapping.items() if field == "phone"]
            company_phone_cols = [col for col, field in mapping.items() if field == "company_phone"]
            
            # Check all phone-related columns in first row
            all_phone_cols = {}
            for col in raw_rows[0].keys():
                col_lower = col.lower()
                if any(kw in col_lower for kw in ["phone", "mobile", "cell", "direct", "home", "work"]):
                    val = str(raw_rows[0].get(col, "")).strip()
                    all_phone_cols[col] = val if val else "(empty)"
            
            sample_lead = {
                "name_cols": name_cols,
                "name_values": [raw_rows[0].get(col, "") for col in name_cols] if name_cols else [],
                "phone_cols_mapped": phone_cols,
                "phone_values_mapped": [raw_rows[0].get(col, "") for col in phone_cols] if phone_cols else [],
                "company_phone_cols": company_phone_cols,
                "company_phone_values": [raw_rows[0].get(col, "") for col in company_phone_cols] if company_phone_cols else [],
                "all_phone_columns_in_file": all_phone_cols,
                "first_row_sample": {k: v for k, v in list(raw_rows[0].items())[:10]},  # First 10 columns
            }
        logger.warning(f"No valid leads found. Sample data: {sample_lead}")
        raise HTTPException(
            status_code=400,
            detail=(
                f"No valid leads found after mapping. Each lead must have at least a name and phone number. "
                f"Found {len(raw_rows)} rows. "
                f"Mapped phone columns: {phone_cols}. "
                f"All phone columns in file: {list(all_phone_cols.keys()) if raw_rows else []}. "
                f"Check if phone columns have data in your file."
            ),
        )

    reg = _registry(db)
    allowed_csv, err_csv, cur_csv, lim_csv = reg.check_allowed(tenant_id, "csv_import")
    if not allowed_csv:
        raise _feature_limit_402("csv_import", err_csv or "", cur_csv, lim_csv)

    to_create = 0
    seen_phones = set()
    for ld in leads_data:
        phone = (ld.get("phone") or "").strip()
        if not phone:
            continue
        if phone in seen_phones:
            continue
        seen_phones.add(phone)
        existing = db.query(Lead.id).filter(Lead.tenant_id == tenant_id, Lead.phone == phone).first()
        if existing:
            continue
        to_create += 1

    if to_create > 0:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        cur_leads = reg.measure_usage(tenant, "lead_management") if tenant else 0
        allowed, err_msg, cur, lim = reg.check_allowed(
            tenant_id, "lead_management", current_override=cur_leads + to_create - 1
        )
        if not allowed:
            raise _feature_limit_402("lead_management", err_msg or "", cur, lim)

    created = 0
    skipped_duplicate = 0
    for ld in leads_data:
        # Set integration_source to manual for file uploads (unless already set)
        if "integration_source" not in ld:
            ld["integration_source"] = "manual"
        phone = (ld.get("phone") or "").strip()
        if not phone:
            skipped_duplicate += 1
            continue
        # Enterprise: no duplicate leads per tenant+phone (dedupe on upload)
        existing = db.query(Lead).filter(
            Lead.tenant_id == tenant_id,
            Lead.phone == phone,
        ).first()
        if existing:
            skipped_duplicate += 1
            continue
        lead = Lead(tenant_id=tenant_id, **ld)
        db.add(lead)
        created += 1
    db.commit()

    if created > 0:
        try:
            UsageService(db).increment_feature_usage_json(tenant_id, "csv_import", 1)
        except Exception:
            logger.exception("increment csv_import count failed")

    # Build a human-readable mapping summary
    mapping_summary = ", ".join(
        f'"{col}" -> {field}' for col, field in mapping.items() if field != "skip"
    )
    msg = f"Imported {created} leads from {file.filename}"
    if skipped_duplicate:
        msg += f"; {skipped_duplicate} row(s) skipped (duplicate or empty phone)."

    return {
        "message": msg,
        "count": created,
        "skipped_duplicate": skipped_duplicate,
        "column_mapping": {col: field for col, field in mapping.items() if field != "skip"},
        "mapping_summary": mapping_summary,
    }


class BulkDeleteRequest(BaseModel):
    lead_ids: List[UUID]


@router.post("/bulk-delete", status_code=status.HTTP_200_OK)
def bulk_delete_leads(
    request: BulkDeleteRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Delete multiple leads at once."""
    deleted = db.query(Lead).filter(
        Lead.id.in_(request.lead_ids),
        Lead.tenant_id == tenant_id,
    ).delete(synchronize_session=False)
    db.commit()
    return {"message": f"Deleted {deleted} leads", "count": deleted}


class AssignCampaignRequest(BaseModel):
    lead_ids: List[UUID]
    campaign_id: UUID


@router.post("/assign-campaign", status_code=status.HTTP_200_OK)
def assign_leads_to_campaign(
    request: AssignCampaignRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Assign selected leads to a campaign."""
    # Verify campaign exists and belongs to tenant
    campaign = db.query(Campaign).filter(
        Campaign.id == request.campaign_id,
        Campaign.tenant_id == tenant_id,
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    from app.services.campaign_lead_membership import assign_leads_to_campaign_membership

    leads = db.query(Lead).filter(
        Lead.id.in_(request.lead_ids),
        Lead.tenant_id == tenant_id,
    ).all()
    stats = assign_leads_to_campaign_membership(db, campaign, leads)
    db.commit()

    callable_n = int(stats.get("callable", 0))
    skipped = int(stats.get("skipped", 0))
    new_links = int(stats.get("new_links", 0))

    return {
        "message": (
            f"Added {len(leads)} leads to campaign '{campaign.name}' "
            f"({new_links} new links, {callable_n} eligible to call, {skipped} linked only)"
        ),
        "count": len(leads),
        "new_links": new_links,
        "queued": callable_n,
        "skipped_not_callable": skipped,
        "campaign_name": campaign.name,
    }


@router.get("/{lead_id}", response_model=LeadResponse)
def get_lead(
    lead_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get a single lead by ID."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return LeadResponse.model_validate(lead)


@router.put("/{lead_id}", response_model=LeadResponse)
def update_lead(
    lead_id: UUID,
    update_data: LeadUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Update a lead."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    update_dict = update_data.model_dump(exclude_unset=True)
    if "campaign_id" in update_dict:
        new_campaign_id = update_dict.pop("campaign_id")
        lead.campaign_id = new_campaign_id
        if new_campaign_id:
            from app.services.campaign_lead_membership import (
                ensure_campaign_lead_link,
                refresh_campaign_callable_total,
            )

            camp = db.query(Campaign).filter(
                Campaign.id == new_campaign_id,
                Campaign.tenant_id == tenant_id,
            ).first()
            if camp:
                ensure_campaign_lead_link(
                    db,
                    tenant_id=tenant_id,
                    campaign_id=camp.id,
                    lead_id=lead.id,
                )
                refresh_campaign_callable_total(db, camp)

    for key, value in update_dict.items():
        setattr(lead, key, value)

    phone_val = lead.phone
    if "phone" in update_dict:
        dup = _other_lead_with_phone(db, tenant_id, phone_val, exclude_lead_id=lead.id)
        if dup:
            db.rollback()
            raise _duplicate_phone_http(dup)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        dup = _other_lead_with_phone(db, tenant_id, phone_val, exclude_lead_id=lead_id)
        if dup:
            raise _duplicate_phone_http(dup)
        raise HTTPException(status_code=409, detail="This phone number is already in use.")
    db.refresh(lead)
    return LeadResponse.model_validate(lead)


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(
    lead_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Delete a lead."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    db.delete(lead)
    db.commit()


@router.post("/sync-from-crm", response_model=dict)
async def sync_leads_from_crm(
    integration: str = Query(..., description="CRM integration name: zoho, hubspot, salesforce, brevo, apollo"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """
    Sync leads from a connected CRM integration.
    Fetches leads/contacts from the CRM and imports them into the system.
    """
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    sync_results = {"imported": 0, "skipped": 0, "errors": [], "skip_reasons": {}}

    def _skip(reason: str) -> None:
        sync_results["skipped"] += 1
        sync_results["skip_reasons"][reason] = sync_results["skip_reasons"].get(reason, 0) + 1
    integration_lower = integration.lower()

    try:
        if integration_lower == "zoho":
            if not tenant.zoho_credentials_encrypted:
                raise HTTPException(status_code=400, detail="Zoho CRM is not connected")
            
            # Fetch leads from Zoho
            try:
                zoho_data = await ZohoCRMService.get_leads(tenant.zoho_credentials_encrypted, page=1, per_page=100)
            except httpx.HTTPStatusError as e:
                # Extract error details from Zoho response
                error_detail = "Unknown error"
                try:
                    if e.response:
                        error_json = e.response.json()
                        error_detail = error_json.get("message", error_json.get("error", str(e)))
                        logger.error(f"Zoho API HTTP error: {error_json}")
                except:
                    error_detail = str(e)
                
                logger.error(f"Zoho API error during sync: {e}", exc_info=True)
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to fetch leads from Zoho: {error_detail}. Status: {e.response.status_code if e.response else 'unknown'}. Please check your Zoho connection and try reconnecting."
                )
            except Exception as e:
                logger.error(f"Zoho API error during sync: {e}", exc_info=True)
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to fetch leads from Zoho: {str(e)}. Please check your Zoho connection and try reconnecting."
                )
            
            leads_list = zoho_data.get("data", [])
            
            # Handle Zoho API error response format
            if "data" not in zoho_data:
                if "code" in zoho_data or "status" in zoho_data:
                    error_msg = zoho_data.get("message", zoho_data.get("error", "Unknown Zoho API error"))
                    logger.error(f"Zoho API returned error response: {zoho_data}")
                    raise HTTPException(status_code=400, detail=f"Zoho API error: {error_msg}")
                # If no data field and no error, might be empty result
                logger.warning(f"Zoho API response missing 'data' field: {zoho_data}")
                leads_list = []
            
            # Track phones added in this batch to avoid UniqueViolation (CRM may have duplicate phones)
            phones_added_in_batch: set[str] = set()
            
            for zoho_lead in leads_list:
                try:
                    # Map Zoho lead to our Lead model
                    name = f"{zoho_lead.get('First_Name', '')} {zoho_lead.get('Last_Name', '')}".strip()
                    phone = zoho_lead.get("Phone", "") or zoho_lead.get("Mobile", "")
                    
                    if not name or not phone:
                        sync_results["skipped"] += 1
                        continue
                    
                    # Skip if already in DB or added in this batch (avoids UniqueViolation on commit)
                    if phone in phones_added_in_batch:
                        sync_results["skipped"] += 1
                        continue
                    existing = db.query(Lead).filter(
                        Lead.tenant_id == tenant_id,
                        Lead.phone == phone
                    ).first()
                    if existing:
                        sync_results["skipped"] += 1
                        continue
                    
                    lead_data = LeadCreate(
                        name=name,
                        phone=phone,
                        email=zoho_lead.get("Email"),
                        company=zoho_lead.get("Company"),
                        title=zoho_lead.get("Designation") or zoho_lead.get("Title"),
                        integration_source="zoho",
                    )
                    lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
                    db.add(lead)
                    phones_added_in_batch.add(phone)
                    sync_results["imported"] += 1
                except Exception as e:
                    sync_results["errors"].append(f"Zoho lead {zoho_lead.get('id', 'unknown')}: {str(e)}")
                    logger.warning(f"Error importing Zoho lead: {e}")

        elif integration_lower == "hubspot":
            if not tenant.hubspot_credentials_encrypted:
                raise HTTPException(status_code=400, detail="HubSpot is not connected")

            phones_added_in_batch: set[str] = set()

            async for contact in HubSpotCRMService.iter_contacts(
                tenant.hubspot_credentials_encrypted, page_size=100
            ):
                try:
                    props = contact.get("properties", {})
                    name = f"{props.get('firstname', '')} {props.get('lastname', '')}".strip()
                    phone = (props.get("phone") or "").strip()
                    hubspot_id = contact.get("id")

                    if not name or not phone:
                        _skip("missing_name_or_phone")
                        continue

                    if phone in phones_added_in_batch:
                        _skip("duplicate_in_hubspot_batch")
                        continue

                    existing = db.query(Lead).filter(
                        Lead.tenant_id == tenant_id,
                        Lead.phone == phone,
                    ).first()
                    if existing:
                        meta = dict(existing.metadata_json or {})
                        if hubspot_id and meta.get("hubspot_contact_id") != str(hubspot_id):
                            meta["hubspot_contact_id"] = str(hubspot_id)
                            existing.metadata_json = meta
                        _skip("already_in_advancall")
                        continue

                    lead_data = LeadCreate(
                        name=name,
                        phone=phone,
                        email=props.get("email"),
                        company=props.get("company"),
                        title=props.get("jobtitle"),
                        integration_source="hubspot",
                        metadata_json={"hubspot_contact_id": str(hubspot_id)} if hubspot_id else None,
                    )
                    lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
                    db.add(lead)
                    phones_added_in_batch.add(phone)
                    sync_results["imported"] += 1
                except Exception as e:
                    sync_results["errors"].append(f"HubSpot contact {contact.get('id', 'unknown')}: {str(e)}")
                    logger.warning(f"Error importing HubSpot contact: {e}")

        elif integration_lower == "salesforce":
            if not tenant.salesforce_credentials_encrypted:
                raise HTTPException(status_code=400, detail="Salesforce is not connected")
            
            sf_data = await SalesforceCRMService.get_leads(tenant.salesforce_credentials_encrypted, limit=100)
            leads_list = sf_data.get("records", [])
            phones_added_in_batch: set[str] = set()
            
            for sf_lead in leads_list:
                try:
                    name = sf_lead.get("Name", "")
                    phone = sf_lead.get("Phone", "")
                    
                    if not name or not phone:
                        sync_results["skipped"] += 1
                        continue
                    
                    if phone in phones_added_in_batch:
                        sync_results["skipped"] += 1
                        continue
                    existing = db.query(Lead).filter(
                        Lead.tenant_id == tenant_id,
                        Lead.phone == phone
                    ).first()
                    if existing:
                        sync_results["skipped"] += 1
                        continue
                    
                    lead_data = LeadCreate(
                        name=name,
                        phone=phone,
                        email=sf_lead.get("Email"),
                        company=sf_lead.get("Company"),
                        title=sf_lead.get("Title"),
                        integration_source="salesforce",
                    )
                    lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
                    db.add(lead)
                    phones_added_in_batch.add(phone)
                    sync_results["imported"] += 1
                except Exception as e:
                    sync_results["errors"].append(f"Salesforce lead {sf_lead.get('Id', 'unknown')}: {str(e)}")
                    logger.warning(f"Error importing Salesforce lead: {e}")

        elif integration_lower == "brevo":
            if not tenant.brevo_api_key_encrypted:
                raise HTTPException(status_code=400, detail="Brevo is not connected")
            
            brevo_data = await BrevoCRMService.get_contacts(tenant.brevo_api_key_encrypted, limit=100)
            contacts_list = brevo_data.get("contacts", [])
            phones_added_in_batch: set[str] = set()
            
            for contact in contacts_list:
                try:
                    attrs = contact.get("attributes", {})
                    name = attrs.get("FIRSTNAME", "") + " " + attrs.get("LASTNAME", "")
                    phone = attrs.get("SMS", "") or attrs.get("PHONE", "")
                    email = contact.get("email", "")
                    
                    if not name.strip() or not (phone or email):
                        sync_results["skipped"] += 1
                        continue
                    
                    # Use email as phone if phone is missing
                    if not phone and email:
                        phone = email  # Fallback, but we need phone for Lead model
                    
                    key = phone or email
                    if key in phones_added_in_batch:
                        sync_results["skipped"] += 1
                        continue
                    existing = db.query(Lead).filter(
                        Lead.tenant_id == tenant_id,
                        (Lead.phone == phone) | (Lead.email == email)
                    ).first()
                    if existing:
                        sync_results["skipped"] += 1
                        continue
                    
                    lead_data = LeadCreate(
                        name=name.strip(),
                        phone=phone or email,
                        email=email,
                        company=attrs.get("COMPANY"),
                        integration_source="brevo",
                    )
                    lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
                    db.add(lead)
                    phones_added_in_batch.add(key)
                    sync_results["imported"] += 1
                except Exception as e:
                    sync_results["errors"].append(f"Brevo contact {contact.get('id', 'unknown')}: {str(e)}")
                    logger.warning(f"Error importing Brevo contact: {e}")

        elif integration_lower == "apollo":
            if not tenant.apollo_api_key_encrypted:
                raise HTTPException(status_code=400, detail="Apollo.io is not connected")
            
            apollo_data = await ApolloCRMService.get_contacts(tenant.apollo_api_key_encrypted, page=1, per_page=100)
            contacts_list = apollo_data.get("contacts", [])
            phones_added_in_batch: set[str] = set()
            
            for contact in contacts_list:
                try:
                    name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
                    phone = contact.get("phone_numbers", [{}])[0].get("raw_number", "") if contact.get("phone_numbers") else ""
                    email = contact.get("email", "")
                    
                    if not name or not (phone or email):
                        sync_results["skipped"] += 1
                        continue
                    
                    if not phone and email:
                        phone = email
                    
                    key = phone or email
                    if key in phones_added_in_batch:
                        sync_results["skipped"] += 1
                        continue
                    existing = db.query(Lead).filter(
                        Lead.tenant_id == tenant_id,
                        (Lead.phone == phone) | (Lead.email == email)
                    ).first()
                    if existing:
                        sync_results["skipped"] += 1
                        continue
                    
                    lead_data = LeadCreate(
                        name=name,
                        phone=phone or email,
                        email=email,
                        company=contact.get("organization_name"),
                        title=contact.get("title"),
                        integration_source="apollo",
                    )
                    lead = Lead(tenant_id=tenant_id, **lead_data.model_dump())
                    db.add(lead)
                    phones_added_in_batch.add(key)
                    sync_results["imported"] += 1
                except Exception as e:
                    sync_results["errors"].append(f"Apollo contact {contact.get('id', 'unknown')}: {str(e)}")
                    logger.warning(f"Error importing Apollo contact: {e}")

        else:
            raise HTTPException(status_code=400, detail=f"Unknown integration: {integration}")

        db.commit()
        return {
            "message": f"Synced leads from {integration}",
            "integration": integration,
            "imported": sync_results["imported"],
            "skipped": sync_results["skipped"],
            "skip_reasons": sync_results.get("skip_reasons") or {},
            "errors": sync_results["errors"][:10],  # Limit errors shown
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error syncing from {integration}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to sync from {integration}: {str(e)}")


@router.get("/stats/summary", response_model=dict)
def get_lead_stats(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get lead statistics for the dashboard."""
    total = db.query(func.count(Lead.id)).filter(Lead.tenant_id == tenant_id).scalar()
    by_status = (
        db.query(Lead.status, func.count(Lead.id))
        .filter(Lead.tenant_id == tenant_id)
        .group_by(Lead.status)
        .all()
    )
    return {
        "total": total,
        "by_status": {s: c for s, c in by_status},
    }
