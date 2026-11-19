"""Appointment calendar provider adapters."""
from app.services.appointment_providers.base import AppointmentProviderAdapter
from app.services.appointment_providers.factory import get_appointment_provider

__all__ = ["AppointmentProviderAdapter", "get_appointment_provider"]
