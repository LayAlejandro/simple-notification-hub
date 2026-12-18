"""Resolve explicit Companion App targets and reuse Home Assistant's push transport."""
from dataclasses import dataclass
import logging
from pathlib import Path
import traceback

from homeassistant.components.mobile_app import const as mobile
from homeassistant.components.mobile_app.notify import _send_message
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send

_LOGGER = logging.getLogger(__name__)


class DestinationError(ValueError):
    """A controlled, safe-to-log destination validation error."""


@dataclass
class Destination:
    entity: str
    entry: object
    platform: str
    device_id: str | None
    name: str


def resolve(hass, entity_id: str) -> Destination:
    entity = er.async_get(hass).async_get(entity_id)
    if not entity or entity.domain != "notify" or entity.platform != mobile.DOMAIN or entity.disabled_by:
        raise DestinationError("Target is not an enabled Companion App notification entity")
    entry = hass.config_entries.async_get_entry(entity.config_entry_id) if entity.config_entry_id else None
    if not entry or entry.domain != mobile.DOMAIN:
        raise DestinationError("Companion App registration is unavailable")
    registration = entry.data
    os_name = str(registration.get(mobile.ATTR_OS_NAME, "")).lower()
    model = str(registration.get(mobile.ATTR_MODEL, "")).lower()
    if os_name == "android":
        platform = "Android"
    elif os_name in ("ios", "ipados", "iphone os"):
        platform = "iPadOS" if os_name == "ipados" or "ipad" in model else "iOS"
        if model.startswith(("mac", "applewatch", "watch", "appletv", "tv")):
            raise DestinationError("Companion App platform is outside the supported mobile platforms")
    else:
        raise DestinationError("Unsupported Companion App platform")
    device = dr.async_get(hass).async_get(entity.device_id) if entity.device_id else None
    name = (device.name_by_user or device.name if device else None) or entry.title
    return Destination(entity_id, entry, platform, entity.device_id, name)


def error_text(exc: Exception) -> str:
    # HA errors usually include a translated explanation. Do not dump registration
    # data, HTTP request bodies or URLs (which may contain transport credentials).
    if isinstance(exc, DestinationError):
        return str(exc)
    if isinstance(exc, HomeAssistantError):
        messages = {
            "rate_limit_exceeded_sending_notification": "Notification provider rate limit exceeded",
            "timeout_sending_notification": "Notification submission timed out",
            "error_sending_notification": "Notification provider reported a submission error",
            "device_not_connected_for_local_push_notifications": "Device is not connected for local push",
        }
        key = getattr(exc, "translation_key", None)
        if key in messages:
            return messages[key]
    # Do not trust arbitrary exception strings, even ValueError or HA errors.
    if isinstance(exc, TimeoutError):
        return "Notification submission timed out"
    frames = traceback.extract_tb(exc.__traceback__)
    if frames:
        frame = frames[-1]
        return f"{type(exc).__name__}: unexpected error in {Path(frame.filename).name}:{frame.lineno} ({frame.name})"
    return f"{type(exc).__name__}: unexpected notification processing error"


async def submit(hass, target: Destination, title: str, message: str, tag: str, on_failure):
    """Submit with a unique tag; do not wait for a device receipt.

    The 2026.12 notify entity API does not accept metadata. Use the shared
    Mobile App cloud helper and existing local push channel instead. Keep
    HA's native local-to-cloud fallback, not an SNH retry policy.
    """
    registration = target.entry.data
    webhook_id = registration[mobile.ATTR_WEBHOOK_ID]
    app_data = hass.data.get(mobile.DOMAIN, {})
    if app_data.get(mobile.DATA_CONFIG_ENTRIES, {}).get(webhook_id) is not target.entry:
        raise DestinationError("Companion App registration is not active")
    payload = {"title": title, "message": message, "data": {"confirmation": True, "tag": tag}}
    session = async_get_clientsession(hass)

    async def cloud(data):
        if mobile.ATTR_PUSH_URL not in registration.get(mobile.ATTR_APP_DATA, {}):
            raise DestinationError("Device is not connected to local push and has no cloud push registration")
        await _send_message(session, target.entry.title, registration, data)

    async def fallback(data):
        try:
            await cloud(data)
        except Exception as exc:
            await on_failure(error_text(exc))

    channel = app_data.get(mobile.DATA_PUSH_CHANNEL, {}).get(webhook_id)
    if channel is not None:
        channel.async_send_notification(payload, fallback)
    else:
        await cloud(payload)
    async_dispatcher_send(hass, mobile.SIGNAL_RECORD_NOTIFICATION, webhook_id)
