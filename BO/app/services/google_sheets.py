"""
Google Sheets integration service.
Handles reading leads from and writing call outcomes to Google Sheets.
"""
import logging
from typing import Optional, List, Dict, Any
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.call import Call
from app.models.lead import Lead
from app.utils.encryption import decrypt_data

logger = logging.getLogger(__name__)


class GoogleSheetsService:
    def _get_credentials(self, tenant_id: str, db: Session) -> Optional[Credentials]:
        """Get Google credentials for a tenant."""
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.google_credentials_encrypted:
            return None

        creds_data = decrypt_data(tenant.google_credentials_encrypted)
        return Credentials(
            token=creds_data.get("token"),
            refresh_token=creds_data.get("refresh_token"),
            token_uri=creds_data.get("token_uri", "https://oauth2.googleapis.com/token"),
            client_id=creds_data.get("client_id"),
            client_secret=creds_data.get("client_secret"),
            scopes=creds_data.get("scopes"),
        )

    def _get_service(self, tenant_id: str, db: Session):
        """Get Google Sheets API service."""
        credentials = self._get_credentials(tenant_id, db)
        if not credentials:
            raise ValueError("Google Sheets not connected")
        return build("sheets", "v4", credentials=credentials)

    async def read_leads(self, tenant_id: str, db: Session) -> List[Dict[str, Any]]:
        """Read leads from the configured Google Sheet."""
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.google_sheet_id:
            raise ValueError("Google Sheet not configured")

        service = self._get_service(tenant_id, db)
        raw_name = tenant.google_sheet_name or "Leads"
        sheet_name = f"'{raw_name}'" if " " in raw_name else raw_name

        result = service.spreadsheets().values().get(
            spreadsheetId=tenant.google_sheet_id,
            range=f"{sheet_name}!A1:Z1000",
        ).execute()

        values = result.get("values", [])
        if not values:
            return []

        headers = [h.lower().strip() for h in values[0]]
        leads = []
        for i, row in enumerate(values[1:], start=2):
            lead_data = {}
            for j, header in enumerate(headers):
                lead_data[header] = row[j] if j < len(row) else ""
            lead_data["_row_number"] = i
            leads.append(lead_data)

        return leads

    async def update_call_outcome(self, call: Call, db: Session):
        """Update a lead's row in Google Sheet with call outcome."""
        if not call.lead_id or not call.tenant_id:
            logger.debug("update_call_outcome: no lead_id or tenant_id, skipping")
            return

        tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
        if not tenant or not tenant.google_sheet_id:
            logger.info(f"update_call_outcome: tenant has no google_sheet_id configured, skipping")
            return

        if not tenant.google_credentials_encrypted:
            logger.info("update_call_outcome: Google not connected, skipping")
            return

        lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
        if not lead:
            logger.debug("update_call_outcome: lead not found, skipping")
            return

        if not lead.google_sheet_row_id:
            logger.info(f"update_call_outcome: lead {lead.name} has no sheet row ID (not imported from Google Sheet), skipping row update")
            return

        service = self._get_service(str(call.tenant_id), db)
        raw_name = tenant.google_sheet_name or "Leads"
        sheet_name = f"'{raw_name}'" if " " in raw_name else raw_name

        row = lead.google_sheet_row_id
        values = [[
            lead.status,
            call.created_at.strftime("%Y-%m-%d %H:%M") if call.created_at else "",
            call.summary or "",
            call.interest_level or "",
            call.meeting_time.strftime("%Y-%m-%d %H:%M") if call.meeting_time else "",
            call.client_response or "",
        ]]

        service.spreadsheets().values().update(
            spreadsheetId=tenant.google_sheet_id,
            range=f"{sheet_name}!H{row}:M{row}",
            valueInputOption="USER_ENTERED",
            body={"values": values},
        ).execute()

        logger.info(f"Updated Google Sheet row {row} for lead {lead.name}")

    async def sync_leads_from_sheet(self, tenant_id: str, db: Session) -> int:
        """Import leads from Google Sheet into the database."""
        sheet_leads = await self.read_leads(tenant_id, db)
        imported = 0
        phones_added_in_batch: set[str] = set()

        for lead_data in sheet_leads:
            name = lead_data.get("name", "")
            phone = lead_data.get("phone", "")
            if not name or not phone:
                continue

            # Skip if already added in this batch (avoids UniqueViolation on commit)
            if phone in phones_added_in_batch:
                continue

            # Check if lead already exists
            existing = db.query(Lead).filter(
                Lead.tenant_id == tenant_id,
                Lead.phone == phone,
            ).first()

            if not existing:
                lead = Lead(
                    tenant_id=tenant_id,
                    name=name,
                    phone=phone,
                    email=lead_data.get("email", ""),
                    company=lead_data.get("company", ""),
                    title=lead_data.get("title", ""),
                    google_sheet_row_id=lead_data.get("_row_number"),
                )
                db.add(lead)
                phones_added_in_batch.add(phone)
                imported += 1
            else:
                existing.google_sheet_row_id = lead_data.get("_row_number")

        db.commit()
        logger.info(f"Synced {imported} leads from Google Sheet for tenant {tenant_id}")
        return imported

    async def append_call_outcome(self, call: Call, db: Session):
        """
        Append a new row to the Call Outcomes sheet when a meeting is scheduled.
        Falls back to using the main google_sheet_id if google_sheet_calls_id is not set.
        """
        if not call.meeting_time or not call.tenant_id:
            logger.debug("append_call_outcome: no meeting_time or tenant_id, skipping")
            return

        tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
        if not tenant:
            return

        # Use dedicated calls sheet ID, or fall back to main sheet ID
        sheet_id = tenant.google_sheet_calls_id or tenant.google_sheet_id
        if not sheet_id:
            logger.info("append_call_outcome: no google_sheet_calls_id or google_sheet_id configured, skipping")
            return

        if not tenant.google_credentials_encrypted:
            logger.info("append_call_outcome: Google not connected, skipping")
            return

        lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call.lead_id else None
        lead_name = lead.name if lead else "Unknown"
        lead_email = lead.email if lead else ""
        lead_phone = lead.phone if lead else ""
        lead_company = lead.company if lead else ""

        import json as _json
        ai_notes_str = ""
        if call.ai_notes:
            ai_notes_str = _json.dumps(call.ai_notes, indent=2) if isinstance(call.ai_notes, dict) else str(call.ai_notes)

        meeting_time_str = call.meeting_time.strftime("%Y-%m-%d %H:%M") if call.meeting_time else ""
        summary = call.summary or ""
        transcript = call.transcript or ""

        values = [[
            lead_name,
            lead_email,
            lead_phone,
            lead_company,
            meeting_time_str,
            summary,
            transcript,
            ai_notes_str,
        ]]

        try:
            service = self._get_service(str(call.tenant_id), db)
            raw_name = tenant.google_sheet_calls_name or "Call Outcomes"
            sheet_name = f"'{raw_name}'" if " " in raw_name else raw_name
            range_name = f"{sheet_name}!A:H"

            try:
                existing = service.spreadsheets().values().get(
                    spreadsheetId=sheet_id,
                    range=f"{sheet_name}!A1:H1",
                ).execute()
                if not existing.get("values"):
                    service.spreadsheets().values().update(
                        spreadsheetId=sheet_id,
                        range=f"{sheet_name}!A1:H1",
                        valueInputOption="USER_ENTERED",
                        body={"values": [["Lead Name", "Email", "Phone", "Company", "Meeting Time", "Summary", "Transcript", "AI Notes"]]},
                    ).execute()
            except Exception as e:
                logger.warning(f"Could not check/create headers for tab '{raw_name}' — creating tab: {e}")
                try:
                    service.spreadsheets().batchUpdate(
                        spreadsheetId=sheet_id,
                        body={"requests": [{"addSheet": {"properties": {"title": raw_name}}}]},
                    ).execute()
                    service.spreadsheets().values().update(
                        spreadsheetId=sheet_id,
                        range=f"{sheet_name}!A1:H1",
                        valueInputOption="USER_ENTERED",
                        body={"values": [["Lead Name", "Email", "Phone", "Company", "Meeting Time", "Summary", "Transcript", "AI Notes"]]},
                    ).execute()
                    logger.info(f"Created new tab '{raw_name}' with headers")
                except Exception as create_err:
                    logger.warning(f"Could not auto-create tab '{raw_name}': {create_err}")

            service.spreadsheets().values().append(
                spreadsheetId=sheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": values},
            ).execute()
            logger.info(f"Appended call outcome to Google Sheet (id={sheet_id}) for call {call.id}")
        except Exception as e:
            logger.error(f"Failed to append call outcome to Google Sheet: {e}")

    async def append_order(
        self,
        tenant_id: str,
        call_id: str,
        customer_name: str,
        product_id: str,
        product_name: str,
        quantity: int,
        price: float,
        address: str,
        phone_number: str,
        order_date: str,
        status: str,
        db: Session,
    ):
        """Append an ecommerce order to the Orders sheet. Creates the sheet/tab if needed."""
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError("Tenant not found")

        sheet_id = tenant.google_sheet_orders_id or tenant.google_sheet_calls_id or tenant.google_sheet_id
        if not sheet_id:
            raise ValueError("No Google Sheet configured. Connect Google Sheets in Integrations.")

        if not tenant.google_credentials_encrypted:
            raise ValueError("Google not connected")

        service = self._get_service(tenant_id, db)
        raw_name = tenant.google_sheet_orders_name or "Orders"
        sheet_name = f"'{raw_name}'" if " " in raw_name else raw_name
        range_name = f"{sheet_name}!A:J"

        values = [[
            order_date,
            customer_name,
            phone_number,
            product_id,
            product_name,
            quantity,
            price,
            address,
            status,
            call_id,
        ]]

        try:
            try:
                existing = service.spreadsheets().values().get(
                    spreadsheetId=sheet_id,
                    range=f"{sheet_name}!A1:J1",
                ).execute()
                if not existing.get("values"):
                    service.spreadsheets().values().update(
                        spreadsheetId=sheet_id,
                        range=f"{sheet_name}!A1:J1",
                        valueInputOption="USER_ENTERED",
                        body={"values": [["Order Date", "Customer Name", "Phone", "Product ID", "Product Name", "Quantity", "Price", "Address", "Status", "Call ID"]]},
                    ).execute()
            except Exception:
                try:
                    service.spreadsheets().batchUpdate(
                        spreadsheetId=sheet_id,
                        body={"requests": [{"addSheet": {"properties": {"title": raw_name}}}]},
                    ).execute()
                    service.spreadsheets().values().update(
                        spreadsheetId=sheet_id,
                        range=f"{sheet_name}!A1:J1",
                        valueInputOption="USER_ENTERED",
                        body={"values": [["Order Date", "Customer Name", "Phone", "Product ID", "Product Name", "Quantity", "Price", "Address", "Status", "Call ID"]]},
                    ).execute()
                except Exception as create_err:
                    logger.warning(f"Could not create Orders tab: {create_err}")
                    raise

            service.spreadsheets().values().append(
                spreadsheetId=sheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": values},
            ).execute()
            logger.info(f"Appended order to Google Sheet (Orders) for call {call_id}")
        except Exception as e:
            logger.error(f"Failed to append order to Google Sheet: {e}")
            raise
