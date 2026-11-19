"""Load appointment provider adapter instances."""
from __future__ import annotations

from app.services.appointment_providers.base import AppointmentProviderAdapter
from app.services.appointment_providers.calendly import CalendlyAppointmentProvider
from app.services.appointment_providers.google import GoogleAppointmentProvider
from app.services.appointment_providers.timetree import TimeTreeAppointmentProvider
from app.services.appointment_providers.zoho import ZohoCalendarAppointmentProvider

_PROVIDERS: dict[str, AppointmentProviderAdapter] = {
    "google": GoogleAppointmentProvider(),
    "calendly": CalendlyAppointmentProvider(),
    "timetree": TimeTreeAppointmentProvider(),
    "zoho": ZohoCalendarAppointmentProvider(),
}


def get_appointment_provider(provider_key: str | None) -> AppointmentProviderAdapter | None:
    key = (provider_key or "").strip().lower()
    if not key:
        return None
    return _PROVIDERS.get(key)
