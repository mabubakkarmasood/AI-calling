"""
Google Calendar integration service.
Handles creating meeting events after a call.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.call import Call
from app.models.lead import Lead
from app.utils.encryption import decrypt_data

logger = logging.getLogger(__name__)


class GoogleCalendarService:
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
        """Get Google Calendar API service."""
        credentials = self._get_credentials(tenant_id, db)
        if not credentials:
            raise ValueError("Google Calendar not connected")
        return build("calendar", "v3", credentials=credentials)

    def check_availability(self, tenant_id: str, date_str: str, db: Session) -> Dict:
        """Check calendar availability for a given date and return free slots."""
        try:
            service = self._get_service(tenant_id, db)
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            target_date = datetime.utcnow().date() + timedelta(days=1)
        except Exception as e:
            logger.error(f"Calendar availability check failed: {e}")
            return {"available": True, "slots": [], "error": str(e)}

        time_min = datetime(target_date.year, target_date.month, target_date.day, 8, 0).isoformat() + "Z"
        time_max = datetime(target_date.year, target_date.month, target_date.day, 18, 0).isoformat() + "Z"

        try:
            events_result = service.events().list(
                calendarId="primary",
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            events = events_result.get("items", [])

            busy_slots = []
            for event in events:
                start = event.get("start", {}).get("dateTime", "")
                end = event.get("end", {}).get("dateTime", "")
                if start and end:
                    busy_slots.append({
                        "start": start,
                        "end": end,
                        "title": event.get("summary", "Busy"),
                    })

            business_hours = []
            for hour in range(9, 18):
                slot_start = datetime(target_date.year, target_date.month, target_date.day, hour, 0)
                slot_end = slot_start + timedelta(minutes=30)

                is_free = True
                for busy in busy_slots:
                    busy_start = datetime.fromisoformat(busy["start"].replace("Z", "+00:00")).replace(tzinfo=None)
                    busy_end = datetime.fromisoformat(busy["end"].replace("Z", "+00:00")).replace(tzinfo=None)
                    if slot_start < busy_end and slot_end > busy_start:
                        is_free = False
                        break

                if is_free:
                    business_hours.append(f"{hour}:00")

            return {
                "date": date_str,
                "available_slots": business_hours,
                "busy_count": len(busy_slots),
            }
        except Exception as e:
            logger.error(f"Calendar availability check error: {e}")
            return {"available": True, "slots": [], "error": str(e)}

    async def create_meeting_event(self, call: Call, db: Session):
        """Create a Google Calendar event for a scheduled meeting."""
        if not call.meeting_time or not call.tenant_id:
            return

        tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
        if not tenant:
            return

        lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call.lead_id else None
        lead_name = lead.name if lead else "Lead"
        lead_email = lead.email if lead else None
        lead_company = lead.company if lead else ""

        service = self._get_service(str(call.tenant_id), db)

        ai_notes = call.ai_notes or {}
        prep_notes = ai_notes.get("meeting_prep_notes", "")
        pain_points = ai_notes.get("lead_pain_points", [])
        key_points = ai_notes.get("key_discussion_points", [])

        description_parts = [
            f"Follow-up meeting from AI cold call with {lead_name}",
            f"Company: {lead_company}" if lead_company else "",
            f"\nCall Summary:\n{call.summary or 'N/A'}",
            f"\nClient Response:\n{call.client_response or 'N/A'}",
        ]
        if key_points:
            description_parts.append(f"\nKey Discussion Points:\n" + "\n".join(f"- {p}" for p in key_points))
        if pain_points:
            description_parts.append(f"\nPain Points:\n" + "\n".join(f"- {p}" for p in pain_points))
        if prep_notes:
            description_parts.append(f"\nMeeting Prep Notes:\n{prep_notes}")
        description_parts.append(f"\nMeeting Notes:\n{call.meeting_notes or 'N/A'}")

        event = {
            "summary": f"Meeting with {lead_name}" + (f" ({lead_company})" if lead_company else "") + f" - {tenant.name}",
            "description": "\n".join(p for p in description_parts if p),
            "start": {
                "dateTime": call.meeting_time.isoformat(),
                "timeZone": "UTC",
            },
            "end": {
                "dateTime": (call.meeting_time + timedelta(minutes=30)).isoformat(),
                "timeZone": "UTC",
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 60},
                    {"method": "popup", "minutes": 15},
                ],
            },
        }

        # Add attendees: lead + all admin users of this tenant
        attendees = []
        if lead_email:
            attendees.append({"email": lead_email})

        try:
            from app.models.user import User
            admins = db.query(User).filter(
                User.tenant_id == tenant.id,
                User.role == "admin",
                User.is_active == True,
            ).all()
            for admin in admins:
                if admin.email and admin.email != lead_email:
                    attendees.append({"email": admin.email})
        except Exception as e:
            logger.warning(f"Could not fetch admin emails for calendar invite: {e}")

        if attendees:
            event["attendees"] = attendees

        created_event = service.events().insert(
            calendarId="primary",
            body=event,
            sendNotifications=True,
        ).execute()

        logger.info(f"Created calendar event {created_event.get('id')} for call {call.id} with {len(attendees)} attendees")
        return created_event
