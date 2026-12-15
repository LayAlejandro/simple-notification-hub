"""Simple Notification Hub integration."""
import asyncio
import logging
from pathlib import Path
from uuid import uuid4

from aiohttp import web
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.http import HomeAssistantView, KEY_HASS
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

from .const import (CONF_RETENTION, CONF_SIZE, DEFAULT_RETENTION, DEFAULT_SIZE, DOMAIN,
                    DOWNLOAD_PATH, EVENT_RECEIVED, FAILED, INVALID, MESSAGE_LIMIT,
                    PENDING, SERVICE_SEND, SUBMITTED, TITLE_LIMIT)
from .model import reserved, truncate
from .notification import error_text, resolve, submit
from .notification_log import LogStore

_LOGGER = logging.getLogger(__name__)


def log_path(hass, entry):
    return Path(hass.config.path(".storage", DOMAIN, entry.entry_id))


def source_for(hass, context):
    # An exact unique state-context match is useful, but not a guaranteed caller ID.
    # Parent contexts can be shared by several automations; do not guess.
    matches = [s.entity_id for domain in ("automation", "script")
               for s in hass.states.async_all(domain) if s.context.id == context.id]
    return matches[0] if len(matches) == 1 else None


class Hub:
    def __init__(self, hass, store):
        self.hass = hass
        self.store = store
        self.closed = False

    async def send(self, call: ServiceCall):
        if self.closed:
            return
        data = call.data
        title, message = data.get("title"), data.get("message")
        now = dt_util.now()
        record = {"id": uuid4().hex, "timestamp": now.isoformat(timespec="seconds"),
                  "epoch": now.timestamp(), "source": source_for(self.hass, call.context),
                  "context_id": call.context.id, "title": title, "message": message,
                  "warnings": [], "destinations": []}
        raw = data.get("entity_id", [])
        if isinstance(raw, str):
            raw = [raw]
        invalid_target = not isinstance(raw, (list, tuple))
        if invalid_target:
            raw = []
        unique = set()
        targets = {}
        user = await self.hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        for item in raw:
            if not isinstance(item, str) or not item.strip():
                record["warnings"].append("Ignored an invalid or empty notification entity")
                continue
            entity = item.strip().lower()
            if entity in unique:
                record["warnings"].append(f"Ignored duplicate destination: {entity}")
                continue
            unique.add(entity)
            dest = {"entity": entity, "status": PENDING}
            record["destinations"].append(dest)
            try:
                if call.context.user_id and (user is None or not user.permissions.check_entity(entity, POLICY_CONTROL)):
                    raise ValueError("Caller does not have permission to control this entity")
                target = resolve(self.hass, entity)
                targets[entity] = target
                dest.update(platform=target.platform, device_id=target.device_id, name=target.name, registration_id=target.entry.data.get("device_id"))
            except Exception as exc:
                dest.update(status=FAILED, error=error_text(exc), severity="ERROR")
        if not isinstance(title, str) or not title.strip():
            record["cancelled"] = "Title must be nonempty text"
        elif not isinstance(message, str) or not message.strip():
            record["cancelled"] = "Message must be nonempty text"
        elif invalid_target or not record["destinations"]:
            record["cancelled"] = "At least one explicit notification entity is required"
        elif any(ch in title for ch in ("\r", "\n", "\u2028", "\u2029", "\x85")):
            record["cancelled"] = "Title must be a single line"
        elif reserved(message):
            record["cancelled"] = "Reserved Companion App notification command"
        else:
            record["sent_title"] = truncate(title, TITLE_LIMIT)
            record["sent_message"] = truncate(message, MESSAGE_LIMIT)
            if record["sent_title"] != title:
                record["warnings"].append("Title truncated to 40 Unicode code points")
            if record["sent_message"] != message:
                record["warnings"].append("Message truncated to 160 Unicode code points")
            if reserved(record["sent_message"]):
                record["cancelled"] = "Prepared message is a reserved Companion App command"
        # Preserve invalid input in a serializable representation for diagnostics.
        for key in ("title", "message"):
            if record[key] is not None and not isinstance(record[key], str):
                record[key] = repr(record[key])
        if record.get("cancelled"):
            for dest in record["destinations"]:
                dest.update(status=INVALID, severity="ERROR")
        name = await self.hass.async_add_executor_job(self.store.prepare, record)
        if record.get("cancelled") or self.closed:
            return

        async def send_one(dest):
            if dest["status"] != PENDING:
                return
            tag = dest["tag"]

            async def update(status, error=None):
                if not self.closed:
                    await self.hass.async_add_executor_job(self.store.result, name, record["id"], tag, status, error)

            async def fallback_failure(error):
                await update(FAILED, error)

            try:
                await submit(self.hass, targets[dest["entity"]], record["sent_title"], record["sent_message"], tag, fallback_failure)
            except Exception as exc:
                await update(FAILED, error_text(exc))
            else:
                await update(SUBMITTED)

        # Individual destinations are independent. No receipt wait or return data.
        await asyncio.gather(*(send_one(dest) for dest in record["destinations"]))

    async def received(self, event):
        if self.closed:
            return
        data = event.data
        nested = data.get("data")
        tag = data.get("tag") or (nested.get("tag") if isinstance(nested, dict) else None)
        if not isinstance(tag, str) or not tag.startswith("snh:"):
            return
        # The unique unpredictable per-destination tag correlates the receipt.
        # Some clients omit device_id; the tag is sufficient in that case.
        await self.hass.async_add_executor_job(self.store.receipt, tag,
            dt_util.as_local(event.time_fired).isoformat(timespec="seconds"), data.get("device_id"))


class DownloadView(HomeAssistantView):
    url = DOWNLOAD_PATH
    name = f"api:{DOMAIN}:log"
    requires_auth = True

    async def get(self, request):
        user = request.get(KEY_HASS_USER)
        if user is None or not user.is_admin:
            raise web.HTTPForbidden()
        hass = request.app[KEY_HASS]
        hub = hass.data.get(DOMAIN)
        if not hub or hub.closed:
            raise web.HTTPNotFound()
        try:
            output = await hass.async_add_executor_job(hub.store.snapshot)
        except Exception:
            _LOGGER.error("SNH could not create a log download")
            raise web.HTTPServiceUnavailable(text="Unable to prepare the notification log") from None
        response = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8",
            "Content-Disposition": 'attachment; filename="simple_notification_hub_log.txt"',
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        try:
            await response.prepare(request)
            while chunk := await hass.async_add_executor_job(output.read, 262144):
                await response.write(chunk)
            await response.write_eof()
        finally:
            await hass.async_add_executor_job(output.close)
        return response


def register_send(hass):
    """Register the notification action without rejecting invalid data before logging."""
    async def handle(call):
        hub = hass.data.get(DOMAIN)
        if not hub or hub.closed:
            _LOGGER.error("SNH is not configured or is unloading; notification not submitted")
            return
        try:
            await hub.send(call)
        except Exception:
            _LOGGER.exception("SNH could not process a notification request")

    # Intentionally no strict schema: missing parameters must reach SNH to be logged.
    hass.services.async_register(DOMAIN, SERVICE_SEND, handle)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register one action and one authenticated download endpoint."""
    register_send(hass)
    hass.http.register_view(DownloadView())
    return True


async def async_setup_entry(hass, entry):
    options = entry.options
    store = LogStore(log_path(hass, entry), options.get(CONF_RETENTION, DEFAULT_RETENTION), options.get(CONF_SIZE, DEFAULT_SIZE))
    await hass.async_add_executor_job(store.start)
    hub = Hub(hass, store)
    hass.data[DOMAIN] = hub
    entry.runtime_data = hub
    if not hass.services.has_service(DOMAIN, SERVICE_SEND):
        register_send(hass)
    entry.async_on_unload(hass.bus.async_listen(EVENT_RECEIVED, hub.received))
    entry.async_on_unload(entry.add_update_listener(update_options))
    return True


async def update_options(hass, entry):
    hub = entry.runtime_data
    try:
        await hass.async_add_executor_job(hub.store.configure, entry.options.get(CONF_RETENTION, DEFAULT_RETENTION),
                                          entry.options.get(CONF_SIZE, DEFAULT_SIZE))
    except Exception:
        _LOGGER.error("SNH could not apply log cleanup after changing settings")


async def async_unload_entry(hass, entry):
    hub = entry.runtime_data
    hub.closed = True
    if hass.data.get(DOMAIN) is hub:
        hass.data.pop(DOMAIN, None)
        hass.services.async_remove(DOMAIN, SERVICE_SEND)
    await hass.async_add_executor_job(hub.store.close)
    return True


async def async_remove_entry(hass, entry):
    """Delete local logs and duplicate history on permanent config-entry removal."""
    try:
        await hass.async_add_executor_job(LogStore.remove, log_path(hass, entry))
    except OSError:
        _LOGGER.error("SNH could not delete its local log directory; remove it manually")
