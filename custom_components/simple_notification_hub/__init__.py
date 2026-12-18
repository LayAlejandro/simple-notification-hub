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

from .const import (CONF_RETENTION, CONF_SIZE, CONF_DIAGNOSTIC_SIZE, DEFAULT_RETENTION,
                    DEFAULT_SIZE, DEFAULT_DIAGNOSTIC_SIZE, DOMAIN, DOWNLOAD_PATH,
                    EVENT_RECEIVED, FAILED, MESSAGE_LIMIT, PENDING, SERVICE_SEND,
                    SUBMITTED, TITLE_LIMIT, MAX_RETENTION, MAX_SIZE, MIN_SIZE,
                    CONF_DUPLICATE_SECONDS, CONF_RUNAWAY_MINUTES, CONF_RUNAWAY_THRESHOLD,
                    DEFAULT_DUPLICATE_SECONDS, DEFAULT_RUNAWAY_MINUTES, DEFAULT_RUNAWAY_THRESHOLD)
from .model import reserved, single_line, truncate
from .notification import DestinationError, error_text, resolve, submit
from .notification_log import DownloadBusy, LogStore

_LOGGER = logging.getLogger(__name__)


def log_path(hass, entry):
    return Path(hass.config.path(".storage", DOMAIN, entry.entry_id))


def source_for(hass, context):
    matches = [s.entity_id for domain in ("automation", "script")
               for s in hass.states.async_all(domain) if s.context.id == context.id]
    return matches[0] if len(matches) == 1 else None


class Hub:
    def __init__(self, hass, store):
        self.hass = hass
        self.store = store
        self.closed = False
        self.options_lock = asyncio.Lock()

    async def diagnostic(self, event, details, record=None, dest=None, severity="ERROR"):
        try:
            await self.hass.async_add_executor_job(self.store.diagnostic, event, details, record, dest, severity)
        except Exception as exc:
            _LOGGER.error("SNH could not record %s (%s)", event, type(exc).__name__)

    async def send(self, call: ServiceCall):
        if self.closed:
            return
        data = call.data
        title, message = data.get("title"), data.get("message")
        now = dt_util.now()
        record = {"id": uuid4().hex, "timestamp": now.isoformat(timespec="seconds"),
                  "epoch": now.timestamp(), "source": source_for(self.hass, call.context),
                  "title": title, "message": message, "destinations": []}
        for key in data.keys() - {"entity_id", "title", "message"}:
            await self.diagnostic("UNSUPPORTED_PARAMETER", str(key), record, severity="WARNING")
        raw = data.get("entity_id", [])
        if isinstance(raw, str):
            raw = [raw]
        if not isinstance(raw, (list, tuple)):
            raw = []
        unique = set()
        for item in raw:
            if not isinstance(item, str) or not item.strip():
                await self.diagnostic("INVALID_DESTINATION", "Ignored an invalid or empty notification entity", record)
                continue
            entity = item.strip().lower()
            if entity in unique:
                await self.diagnostic("DUPLICATE_DESTINATION", "Duplicate entity ignored", record, {"entity": entity}, "WARNING")
                continue
            unique.add(entity)
            record["destinations"].append({"entity": entity, "status": PENDING})
        if not isinstance(title, str) or not title.strip():
            issue = "Title must be nonempty text"
        elif not isinstance(message, str) or not message.strip():
            issue = "Message must be nonempty text"
        elif not unique:
            issue = "At least one explicit notification entity is required"
        elif not single_line(title):
            issue = "Title must be a single line"
        else:
            issue = None
        if issue:
            await self.diagnostic("INVALID_REQUEST", issue, record)
            return
        if reserved(message):
            await self.diagnostic("RESERVED_COMMAND", message, record)
            return
        record["sent_title"] = truncate(title, TITLE_LIMIT)
        record["sent_message"] = truncate(message, MESSAGE_LIMIT)
        if record["sent_title"] != title:
            await self.diagnostic("TITLE_TRUNCATED", title, record, severity="WARNING")
        if record["sent_message"] != message:
            await self.diagnostic("MESSAGE_TRUNCATED", message, record, severity="WARNING")
        if reserved(record["sent_message"]):
            await self.diagnostic("RESERVED_COMMAND", "Prepared message is a reserved command", record)
            return
        targets = {}
        user = await self.hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        for dest in record["destinations"]:
            entity = dest["entity"]
            try:
                if call.context.user_id and (user is None or not user.permissions.check_entity(entity, POLICY_CONTROL)):
                    raise DestinationError("Caller does not have permission to control this entity")
                target = resolve(self.hass, entity)
                targets[entity] = target
                dest.update(platform=target.platform, device_id=target.device_id,
                            registration_id=target.entry.data.get("device_id"))
            except Exception as exc:
                dest["status"] = FAILED
                await self.diagnostic(FAILED, error_text(exc), record, dest)
        # Executor work can finish after its awaiting automation is cancelled.
        # Keep the reservation history, but discard unsent pending records.
        prepared = self.hass.async_add_executor_job(self.store.prepare, record)
        try:
            await asyncio.shield(prepared)
        except asyncio.CancelledError:
            def discard(done):
                if not done.cancelled():
                    done.exception()  # retrieve any worker exception
                self.hass.async_add_executor_job(self.store.discard_pending, record)
            prepared.add_done_callback(discard)
            raise
        except Exception:
            await self.hass.async_add_executor_job(self.store.discard_pending, record)
            raise
        if self.closed:
            return

        async def send_one(dest):
            if dest["status"] != PENDING or not dest.get("tag"):
                return
            tag = dest["tag"]

            async def update(status, error=None):
                if not self.closed:
                    try:
                        await self.hass.async_add_executor_job(self.store.result, tag, status, error, record, dest)
                    except Exception as exc:
                        await self.diagnostic("STORAGE_ERROR", f"Unable to record submission result ({type(exc).__name__})", record, dest)

            async def fallback_failure(error):
                await update(FAILED, error)

            try:
                await submit(self.hass, targets[dest["entity"]], record["sent_title"], record["sent_message"], tag, fallback_failure)
            except asyncio.CancelledError:
                await update(FAILED, "Submission interrupted")
                raise
            except Exception as exc:
                await update(FAILED, error_text(exc))
            else:
                await update(SUBMITTED)

        try:
            await asyncio.gather(*(send_one(dest) for dest in record["destinations"]))
        finally:
            # Covers cancellation before an individual send coroutine starts.
            try:
                await asyncio.shield(self.hass.async_add_executor_job(self.store.discard_pending, record))
            except Exception as exc:
                await self.diagnostic("STORAGE_ERROR", f"Unable to finalize pending submissions ({type(exc).__name__})", record)

    async def received(self, event):
        if self.closed:
            return
        data = event.data
        nested = data.get("data")
        tag = data.get("tag") or (nested.get("tag") if isinstance(nested, dict) else None)
        if not isinstance(tag, str) or not tag.startswith("snh:"):
            return
        await self.hass.async_add_executor_job(self.store.receipt, tag,
            dt_util.as_local(event.time_fired).isoformat(timespec="seconds"), data.get("device_id"))


class DownloadView(HomeAssistantView):
    url = DOWNLOAD_PATH + "/{kind}"
    name = f"api:{DOMAIN}:log"
    requires_auth = True

    async def get(self, request, kind):
        user = request.get(KEY_HASS_USER)
        if user is None or not user.is_admin:
            raise web.HTTPForbidden()
        if kind not in ("notifications", "diagnostics"):
            raise web.HTTPNotFound()
        hass = request.app[KEY_HASS]
        hub = hass.data.get(DOMAIN)
        if not hub or hub.closed:
            raise web.HTTPNotFound()
        # Shield the executor task so disconnect during copying cannot leak the slot.
        future = hass.async_add_executor_job(hub.store.snapshot, kind)
        try:
            output = await asyncio.shield(future)
        except asyncio.CancelledError:
            def discard(done):
                if not done.cancelled() and done.exception() is None:
                    hass.async_add_executor_job(done.result().close)
            future.add_done_callback(discard)
            raise
        except DownloadBusy:
            raise web.HTTPConflict(text="A log download is already in progress. Try again after it finishes.") from None
        except Exception as exc:
            await hub.diagnostic("STORAGE_ERROR", f"Unable to prepare {kind} download: {type(exc).__name__}")
            raise web.HTTPServiceUnavailable(text="Unable to prepare the log") from None
        filename = "simple_notification_hub_" + ("notification" if kind == "notifications" else "diagnostic") + "_log.txt"
        response = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        try:
            await response.prepare(request)
            while chunk := await hass.async_add_executor_job(output.read, 262144):
                await response.write(chunk)
            await response.write_eof()
        except (ConnectionError, asyncio.CancelledError):
            # Client disconnects are not submission or storage failures.
            raise
        except Exception as exc:
            await hub.diagnostic("STORAGE_ERROR", f"Unable to stream {kind} download: {type(exc).__name__}")
            raise
        finally:
            await asyncio.shield(hass.async_add_executor_job(output.close))
        return response


def register_send(hass):
    async def handle(call):
        hub = hass.data.get(DOMAIN)
        if not hub or hub.closed:
            _LOGGER.error("SNH is not configured or is unloading; notification not submitted")
            return
        try:
            await hub.send(call)
        except Exception as exc:
            await hub.diagnostic("INTERNAL_ERROR", error_text(exc))
            _LOGGER.error("SNH could not process a notification request: %s", type(exc).__name__)
    # Invalid calls reach SNH for diagnostics instead of strict schema rejection.
    hass.services.async_register(DOMAIN, SERVICE_SEND, handle)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    register_send(hass)
    hass.http.register_view(DownloadView())
    return True


async def async_migrate_entry(hass, entry):
    """Convert pre-0.2 settings without overwriting manual polling preferences."""
    if entry.version == 1:
        options = dict(entry.options)
        hours = int(options.pop("retention_hours", 48))
        options[CONF_RETENTION] = min(MAX_RETENTION, (hours + 23) // 24) if hours > 0 else 0
        options[CONF_SIZE] = min(MAX_SIZE, max(MIN_SIZE, int(options.get(CONF_SIZE, DEFAULT_SIZE))))
        options[CONF_DIAGNOSTIC_SIZE] = DEFAULT_DIAGNOSTIC_SIZE
        hass.config_entries.async_update_entry(entry, version=2, options=options)
    return entry.version == 2


def protection_options(options):
    return (options.get(CONF_DUPLICATE_SECONDS, DEFAULT_DUPLICATE_SECONDS),
            options.get(CONF_RUNAWAY_MINUTES, DEFAULT_RUNAWAY_MINUTES),
            options.get(CONF_RUNAWAY_THRESHOLD, DEFAULT_RUNAWAY_THRESHOLD))


async def async_setup_entry(hass, entry):
    options = entry.options
    duplicate, minutes, threshold = protection_options(options)
    store = LogStore(log_path(hass, entry), options.get(CONF_RETENTION, DEFAULT_RETENTION),
                     options.get(CONF_SIZE, DEFAULT_SIZE), options.get(CONF_DIAGNOSTIC_SIZE, DEFAULT_DIAGNOSTIC_SIZE), clock=dt_util.now,
                     duplicate_seconds=duplicate, runaway_minutes=minutes, runaway_threshold=threshold)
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
    # Serialize listeners and read the latest options only after acquiring the lock.
    async with hub.options_lock:
        if hub.closed:
            return
        options = entry.options
        future = hass.async_add_executor_job(hub.store.configure, options.get(CONF_RETENTION, DEFAULT_RETENTION),
                                             options.get(CONF_SIZE, DEFAULT_SIZE), options.get(CONF_DIAGNOSTIC_SIZE, DEFAULT_DIAGNOSTIC_SIZE),
                                             *protection_options(options))
        try:
            await asyncio.shield(future)
        except asyncio.CancelledError:
            await asyncio.shield(future)
            raise


async def async_unload_entry(hass, entry):
    hub = entry.runtime_data
    hub.closed = True
    if hass.data.get(DOMAIN) is hub:
        hass.data.pop(DOMAIN, None)
        hass.services.async_remove(DOMAIN, SERVICE_SEND)
    await hass.async_add_executor_job(hub.store.close)
    return True


async def async_remove_entry(hass, entry):
    try:
        await hass.async_add_executor_job(LogStore.remove, log_path(hass, entry))
    except OSError:
        _LOGGER.error("SNH could not delete its local log directory %s; remove it manually after uninstalling", log_path(hass, entry))
