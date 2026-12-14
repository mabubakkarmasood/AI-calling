"""
Phone number inventory service for auto-provisioning.
Manages buying, assigning, and releasing phone numbers from Twilio.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional, List
from uuid import UUID
from sqlalchemy.orm import Session
from twilio.rest import Client as TwilioClient
from twilio.base.exceptions import TwilioRestException

from app.config import get_settings
from app.models.phone_number import PhoneNumber, PhoneNumberStatus, PhoneNumberProvider
from app.models.tenant import Tenant
from app.services.calling_service import _twilio_client

logger = logging.getLogger(__name__)
settings = get_settings()


class PhoneNumberInventoryService:
    """Service for managing phone number inventory and auto-provisioning."""

    def __init__(self, db: Session):
        self.db = db

    def buy_numbers_in_bulk(
        self, count: int = 10, region: str = "US", area_code: Optional[str] = None
    ) -> List[PhoneNumber]:
        """
        Buy phone numbers in bulk from Twilio and add to inventory.
        Returns list of PhoneNumber objects.
        """
        twilio = TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        purchased = []

        try:
            # Search for available numbers
            if area_code:
                numbers = twilio.available_phone_numbers(region).local.list(
                    area_code=area_code,
                    voice_enabled=True,
                    limit=count,
                )
            else:
                numbers = twilio.available_phone_numbers(region).local.list(
                    voice_enabled=True,
                    limit=count,
                )

            if not numbers:
                logger.warning(f"No numbers available for region {region}, area_code {area_code}")
                return []

            # Buy each number
            for num in numbers:
                try:
                    incoming = twilio.incoming_phone_numbers.create(
                        phone_number=num.phone_number,
                        voice_url=f"{settings.WEBHOOK_BASE_URL}/api/voice/inbound",
                        voice_method="POST",
                        friendly_name=f"AI Caller Auto-Provisioned",
                    )

                    # Create PhoneNumber record
                    phone_number = PhoneNumber(
                        phone_number=incoming.phone_number,
                        provider=PhoneNumberProvider.TWILIO,
                        provider_sid=incoming.sid,
                        region=region,
                        status=PhoneNumberStatus.AVAILABLE,
                        cost_per_month=1.0,  # Twilio charges ~$1/month per number
                    )
                    self.db.add(phone_number)
                    purchased.append(phone_number)
                    logger.info(f"Purchased number {incoming.phone_number} (SID: {incoming.sid})")

                except TwilioRestException as e:
                    logger.error(f"Failed to buy number {num.phone_number}: {e}")
                    continue

            self.db.commit()
            logger.info(f"Successfully purchased {len(purchased)} phone numbers")
            return purchased

        except Exception as e:
            logger.error(f"Error buying numbers in bulk: {e}")
            self.db.rollback()
            raise

    def assign_to_tenant(
        self, tenant_id: UUID, phone_number_id: Optional[UUID] = None, region: str = "US"
    ) -> PhoneNumber:
        """
        Assign a phone number to a tenant. If phone_number_id is None, picks one from available pool.
        Returns the assigned PhoneNumber.
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError(f"Tenant {tenant_id} not found")

        # Check if tenant already has a number
        if tenant.auto_provisioned_phone_number_id:
            existing = self.db.query(PhoneNumber).filter(
                PhoneNumber.id == tenant.auto_provisioned_phone_number_id
            ).first()
            if existing and existing.status == PhoneNumberStatus.ASSIGNED:
                logger.info(f"Tenant {tenant_id} already has phone number {existing.phone_number}")
                return existing

        # Get phone number (from ID or from pool)
        if phone_number_id:
            phone_number = self.db.query(PhoneNumber).filter(
                PhoneNumber.id == phone_number_id,
                PhoneNumber.status == PhoneNumberStatus.AVAILABLE,
            ).first()
            if not phone_number:
                raise ValueError(f"Phone number {phone_number_id} not available")
        else:
            # Pick from available pool
            phone_number = (
                self.db.query(PhoneNumber)
                .filter(
                    PhoneNumber.status == PhoneNumberStatus.AVAILABLE,
                    PhoneNumber.region == region,
                )
                .first()
            )

            # If no available numbers, buy one
            if not phone_number:
                logger.info(f"No available numbers in pool, buying one for tenant {tenant_id}")
                purchased = self.buy_numbers_in_bulk(count=1, region=region)
                if not purchased:
                    raise ValueError(f"Failed to purchase phone number for region {region}")
                phone_number = purchased[0]

        # Assign to tenant
        phone_number.status = PhoneNumberStatus.ASSIGNED
        phone_number.tenant_id = tenant_id
        phone_number.assigned_at = datetime.utcnow()
        phone_number.released_at = None

        tenant.auto_provisioned_phone_number_id = phone_number.id
        tenant.outbound_phone_number = phone_number.phone_number
        tenant.phone_number_status = "active"
        tenant.twilio_phone_number_sid = phone_number.provider_sid
        if getattr(tenant, "inbound_enabled", None) is not True:
            tenant.inbound_enabled = True

        self.db.commit()
        logger.info(f"Assigned phone number {phone_number.phone_number} to tenant {tenant_id}")
        return phone_number

    def release_from_tenant(self, tenant_id: UUID, grace_period_days: int = 30) -> Optional[PhoneNumber]:
        """
        Release a phone number from a tenant. If grace_period_days > 0, schedules release.
        Returns the released PhoneNumber or None if tenant has no number.
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.auto_provisioned_phone_number_id:
            return None

        phone_number = self.db.query(PhoneNumber).filter(
            PhoneNumber.id == tenant.auto_provisioned_phone_number_id
        ).first()

        if not phone_number:
            return None

        if grace_period_days > 0:
            # Schedule release (keep number for grace period)
            phone_number.released_at = datetime.utcnow() + timedelta(days=grace_period_days)
            tenant.phone_number_status = "releasing"
            logger.info(
                f"Scheduled release of {phone_number.phone_number} for tenant {tenant_id} "
                f"in {grace_period_days} days"
            )
        else:
            # Immediate release
            phone_number.status = PhoneNumberStatus.AVAILABLE
            phone_number.tenant_id = None
            phone_number.released_at = datetime.utcnow()

            tenant.auto_provisioned_phone_number_id = None
            tenant.outbound_phone_number = None
            tenant.phone_number_status = None
            tenant.twilio_phone_number_sid = None
            tenant.inbound_enabled = False

            logger.info(f"Released phone number {phone_number.phone_number} from tenant {tenant_id}")

        self.db.commit()
        return phone_number

    def detach_from_tenant(self, tenant_id: UUID) -> dict:
        """
        Unassign the tenant's phone number immediately.
        Auto-provisioned numbers return to the shared inventory (available for another tenant).
        Manually assigned numbers stay in the Twilio account but are cleared on the tenant.
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError("Tenant not found")

        if tenant.auto_provisioned_phone_number_id:
            released = self.release_from_tenant(tenant_id, grace_period_days=0)
            if not released:
                raise ValueError("No auto-provisioned number to detach")
            return {
                "mode": "inventory",
                "phone_number": released.phone_number,
                "message": (
                    "Number removed from your account. You can add it again from "
                    "My phone numbers unless another account claims it first."
                ),
            }

        if (tenant.outbound_phone_number or "").strip():
            number = tenant.outbound_phone_number.strip()
            tenant.outbound_phone_number = None
            tenant.twilio_phone_number_sid = None
            tenant.phone_number_status = None
            tenant.inbound_enabled = False
            self.db.commit()
            return {
                "mode": "manual",
                "phone_number": number,
                "message": (
                    "Number detached from your account. Find it under My phone numbers "
                    "to add it back when you are ready."
                ),
            }

        raise ValueError("No phone number is assigned to this account")

    def get_available_numbers(self, region: str = "US", limit: int = 10) -> List[PhoneNumber]:
        """Get available phone numbers from inventory."""
        return (
            self.db.query(PhoneNumber)
            .filter(
                PhoneNumber.status == PhoneNumberStatus.AVAILABLE,
                PhoneNumber.region == region,
            )
            .limit(limit)
            .all()
        )

    def get_tenant_number(self, tenant_id: UUID) -> Optional[PhoneNumber]:
        """Get the phone number assigned to a tenant."""
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.auto_provisioned_phone_number_id:
            return None

        return self.db.query(PhoneNumber).filter(
            PhoneNumber.id == tenant.auto_provisioned_phone_number_id
        ).first()

    def process_scheduled_releases(self):
        """Process phone numbers scheduled for release (run via cron/celery)."""
        now = datetime.utcnow()
        scheduled = (
            self.db.query(PhoneNumber)
            .filter(
                PhoneNumber.status == PhoneNumberStatus.ASSIGNED,
                PhoneNumber.released_at.isnot(None),
                PhoneNumber.released_at <= now,
            )
            .all()
        )

        for phone_number in scheduled:
            tenant = self.db.query(Tenant).filter(
                Tenant.auto_provisioned_phone_number_id == phone_number.id
            ).first()

            if tenant:
                phone_number.status = PhoneNumberStatus.AVAILABLE
                phone_number.tenant_id = None

                tenant.auto_provisioned_phone_number_id = None
                tenant.outbound_phone_number = None
                tenant.phone_number_status = None
                tenant.twilio_phone_number_sid = None

                logger.info(f"Released phone number {phone_number.phone_number} from tenant {tenant.id}")

        if scheduled:
            self.db.commit()
            logger.info(f"Processed {len(scheduled)} scheduled releases")

        return len(scheduled)
