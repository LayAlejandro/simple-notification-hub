"""Simulated Home Assistant interfaces; no live HA installation is required."""
import asyncio
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "simple_notification_hub"
NS = types.SimpleNamespace
PACKAGE = "snh_ha_simulation"


def mock_modules():
    modules = {}

    def add(name, **attrs):
        mod = types.ModuleType(name)
        mod.__path__ = []
        mod.__dict__.update(attrs)
        modules[name] = mod
        if "." in name:
            parent, leaf = name.rsplit(".", 1)
            if parent not in modules:
                add(parent)
            setattr(modules[parent], leaf, mod)
        return mod

    class HTTPError(Exception):
        pass

    class Flow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

    class HAError(Exception):
        pass

    add("aiohttp", web=NS(HTTPForbidden=HTTPError, HTTPNotFound=HTTPError,
                          HTTPConflict=HTTPError, HTTPServiceUnavailable=HTTPError))
    add("homeassistant.auth.permissions.const", POLICY_CONTROL="control")
    add("homeassistant.components.http", HomeAssistantView=object, KEY_HASS="hass")
    add("homeassistant.components.http.const", KEY_HASS_USER="user")
    add("homeassistant.components.http.auth", async_sign_path=lambda *args: "/signed")
    add("homeassistant.core", HomeAssistant=object, ServiceCall=object, callback=lambda f: f)
    add("homeassistant.util.dt", now=lambda: datetime.now(timezone.utc), as_local=lambda stamp: stamp)
    add("homeassistant.components.mobile_app.const", DOMAIN="mobile_app", ATTR_OS_NAME="os_name", ATTR_MODEL="model",
        ATTR_WEBHOOK_ID="webhook_id", ATTR_APP_DATA="app_data", ATTR_PUSH_URL="push_url", DATA_CONFIG_ENTRIES="config_entries",
        DATA_PUSH_CHANNEL="push_channel", SIGNAL_RECORD_NOTIFICATION="record_notification")
    add("homeassistant.components.mobile_app.notify", _send_message=AsyncMock())
    add("homeassistant.exceptions", HomeAssistantError=HAError)
    add("homeassistant.helpers.device_registry", async_get=Mock())
    add("homeassistant.helpers.entity_registry", async_get=Mock())
    add("homeassistant.helpers.aiohttp_client", async_get_clientsession=Mock())
    add("homeassistant.helpers.dispatcher", async_dispatcher_send=Mock())
    add("homeassistant.config_entries", ConfigFlow=Flow, OptionsFlow=Flow)
    add("homeassistant.helpers.selector", NumberSelector=lambda config: config, NumberSelectorConfig=lambda **kwargs: kwargs,
        NumberSelectorMode=NS(BOX="box"), BooleanSelector=lambda: True)
    add("probatio", Schema=lambda value: value, Required=lambda key, **kwargs: key)
    return modules


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # Load the actual integration and adapter against minimal simulated HA APIs.
        # Restore sys.modules so standalone tests and other projects stay isolated.
        cls.module_patch = patch.dict(sys.modules, mock_modules())
        cls.module_patch.start()
        spec = importlib.util.spec_from_file_location(PACKAGE, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
        cls.integration = importlib.util.module_from_spec(spec)
        sys.modules[PACKAGE] = cls.integration
        spec.loader.exec_module(cls.integration)
        cls.adapter = importlib.import_module(PACKAGE + ".notification")
        cls.flow = importlib.import_module(PACKAGE + ".config_flow")
        cls.const = importlib.import_module(PACKAGE + ".const")

    @classmethod
    def tearDownClass(cls):
        cls.module_patch.stop()

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = self.integration.LogStore(Path(self.tmp.name) / "data", 0, 10, 1)
        self.store.start()
        self.hass = NS(states=NS(async_all=lambda domain: []), auth=NS(async_get_user=AsyncMock()), data={})
        self.hass.async_add_executor_job = lambda fn, *args: asyncio.get_running_loop().run_in_executor(None, fn, *args)
        self.hub = self.integration.Hub(self.hass, self.store)

    async def asyncTearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def call(self, **data):
        return NS(data=data, context=NS(id="context", user_id=None))

    def export(self, kind):
        with self.store.snapshot(kind) as snap:
            return b"".join(iter(lambda: snap.read(), b"")).decode()

    def target(self, entity):
        return NS(entity=entity, platform="Android", device_id="device", entry=NS(data={}))

    async def test_action_independent_failures_and_warnings(self):
        async def transport(hass, target, title, message, tag, failure):
            self.assertEqual(len(title), 40)
            self.assertEqual(message, "Line 1\nLine 2")
            if target.entity == "notify.bad":
                raise ValueError("No connection")
        with patch.object(self.integration, "resolve", side_effect=lambda hass, entity: self.target(entity)), \
             patch.object(self.integration, "submit", side_effect=transport) as submit:
            await self.hub.send(self.call(entity_id=["notify.good", "notify.bad", "notify.good"], title="A" * 45,
                                          message="Line 1\nLine 2", url="/dashboard"))
        self.assertEqual(submit.call_count, 2)
        notifications = self.export("notifications")
        diagnostics = self.export("diagnostics")
        self.assertIn("notify.good", notifications)
        self.assertNotIn("notify.bad", notifications)
        for event in ("TITLE_TRUNCATED", "DUPLICATE_DESTINATION", "SUBMISSION_FAILED", "UNSUPPORTED_PARAMETER"):
            self.assertIn(event, diagnostics)
        self.assertIn("No connection", diagnostics)

    async def test_action_rejects_invalid_and_commands(self):
        with patch.object(self.integration, "submit", new_callable=AsyncMock) as send:
            for data in ({"title": "A\vB", "message": "Hi", "entity_id": "notify.phone"},
                         {"title": "Hello", "message": "kiosk_hide_camera", "entity_id": "notify.phone"},
                         {"title": "", "message": "Hi", "entity_id": "notify.phone"},
                         {"title": "Hello", "message": "Hi"}):
                await self.hub.send(self.call(**data))
            send.assert_not_awaited()
        diag = self.export("diagnostics")
        self.assertEqual(diag.count("Event: INVALID_REQUEST"), 3)
        self.assertIn("RESERVED_COMMAND", diag)
        self.assertNotIn("Result:", self.export("notifications"))

    async def test_permission_failure_does_not_block_other_entity(self):
        call = self.call(entity_id=["notify.no", "notify.yes"], title="Title", message="Message")
        call.context.user_id = "user"
        self.hass.auth.async_get_user.return_value = NS(permissions=NS(check_entity=lambda entity, policy: entity == "notify.yes"))
        with patch.object(self.integration, "resolve", side_effect=lambda hass, entity: self.target(entity)), \
             patch.object(self.integration, "submit", new_callable=AsyncMock) as send:
            await self.hub.send(call)
            send.assert_awaited_once()
        self.assertIn("notify.yes", self.export("notifications"))
        self.assertIn("permission", self.export("diagnostics"))

    async def test_receipt_event_through_hub(self):
        with patch.object(self.integration, "resolve", return_value=self.target("notify.phone")), \
             patch.object(self.integration, "submit", new_callable=AsyncMock) as send:
            await self.hub.send(self.call(entity_id="notify.phone", title="Title", message="Body"))
        tag = send.await_args.args[4]
        event = NS(data={"data": {"tag": tag}, "device_id": "device"}, time_fired=datetime.now(timezone.utc))
        await self.hub.received(event)
        self.assertIn("DEVICE_RECEIPT_CONFIRMED", self.export("notifications"))

    async def test_cloud_and_local_transport_payload(self):
        entry = NS(title="Phone", data={"webhook_id": "webhook", "app_data": {"push_url": "https://example.invalid"}})
        target = NS(entry=entry)
        self.hass.data["mobile_app"] = {"config_entries": {"webhook": entry}, "push_channel": {}}
        with patch.object(self.adapter, "_send_message", new_callable=AsyncMock) as cloud:
            await self.adapter.submit(self.hass, target, "Title", "Body", "snh:test", AsyncMock())
            payload = cloud.await_args.args[3]
            self.assertEqual(payload, {"title": "Title", "message": "Body", "data": {"confirmation": True, "tag": "snh:test"}})
            channel = NS(async_send_notification=Mock())
            self.hass.data["mobile_app"]["push_channel"]["webhook"] = channel
            failure = AsyncMock()
            await self.adapter.submit(self.hass, target, "Title", "Body", "snh:local", failure)
            local_payload, fallback = channel.async_send_notification.call_args.args
            self.assertTrue(local_payload["data"]["confirmation"])
            cloud.side_effect = ValueError("fallback failed")
            await fallback(local_payload)
            failure.assert_awaited_once_with("fallback failed")

    def test_platform_resolution(self):
        entity = NS(domain="notify", platform="mobile_app", disabled_by=None, config_entry_id="entry", device_id="dev")
        entry = NS(domain="mobile_app", data={"os_name": "iOS", "model": "iPad14,1"}, title="Tablet")
        self.hass.config_entries = NS(async_get_entry=lambda key: entry)
        with patch.object(self.adapter.er, "async_get", return_value=NS(async_get=lambda key: entity)), \
             patch.object(self.adapter.dr, "async_get", return_value=NS(async_get=lambda key: None)):
            self.assertEqual(self.adapter.resolve(self.hass, "notify.tablet").platform, "iPadOS")
            entry.data["model"] = "Mac14,1"
            with self.assertRaises(ValueError):
                self.adapter.resolve(self.hass, "notify.tablet")

    async def test_migration_and_new_installation_polling(self):
        entry = NS(version=1, options={"retention_hours": 48, "max_size_mb": 1000})
        def update(entry, **kwargs):
            for key, value in kwargs.items():
                setattr(entry, key, value)
        self.hass.config_entries = NS(async_update_entry=update)
        self.assertTrue(await self.integration.async_migrate_entry(self.hass, entry))
        self.assertEqual(entry.options, {"retention_days": 2, "max_size_mb": 250, "diagnostic_size_mb": 10})
        flow = self.flow.ConfigFlow()
        flow.hass = self.hass
        result = {"result": entry}
        await flow.async_on_create_entry(result)
        self.assertTrue(entry.pref_disable_polling)

    def test_configuration_limits(self):
        for days, size, diag, duplicate, minutes, threshold in ((0, 10, 1, 0, 0, 2), (7, 50, 10, 60, 5, 3), (366, 250, 50, 600, 60, 20)):
            data = {"retention_days": days, "max_size_mb": size, "diagnostic_size_mb": diag,
                    "duplicate_seconds": duplicate, "runaway_minutes": minutes, "runaway_threshold": threshold}
            self.assertEqual(self.flow.settings(data), (data, {}))
        values, errors = self.flow.settings({"retention_days": 367, "max_size_mb": 9, "diagnostic_size_mb": 50.5,
                                             "duplicate_seconds": 601, "runaway_minutes": -1, "runaway_threshold": 21})
        self.assertFalse(values)
        self.assertEqual(len(errors), 6)
        for bad in (False, 2.5, float("inf"), -1, 601):
            _, errors = self.flow.settings({"duplicate_seconds": bad, "runaway_minutes": 5, "runaway_threshold": 3}, self.flow.PROTECTION_FIELDS)
            self.assertIn("duplicate_seconds", errors)

    async def test_initial_form_and_translation_consistency(self):
        flow = self.flow.ConfigFlow()
        flow._async_current_entries = Mock(return_value=[])
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        flow.async_show_form = Mock(side_effect=lambda **kwargs: kwargs)
        flow.async_create_entry = Mock(side_effect=lambda **kwargs: kwargs)
        form = await flow.async_step_user()
        fields = self.flow.FIELDS
        defaults = {key: default for key, default, *_ in fields}
        self.assertEqual(list(form["data_schema"]), list(defaults))
        result = await flow.async_step_user(defaults)
        self.assertEqual(result["options"], defaults)
        translations = json.loads((ROOT / "translations" / "en.json").read_text())
        user = translations["config"]["step"]["user"]
        self.assertEqual(set(user["data"]), set(defaults))
        self.assertEqual(set(user["data_description"]), set(defaults))
        for step, group in (("settings", self.flow.LOG_FIELDS), ("protection", self.flow.PROTECTION_FIELDS)):
            keys = {key for key, *_ in group}
            entry = translations["options"]["step"][step]
            self.assertEqual(set(entry["data"]), keys)
            self.assertEqual(set(entry["data_description"]), keys)
        for key, _, _, _, _, error in fields:
            self.assertIn(error, translations["config"]["error"])
            self.assertIn(error, translations["options"]["error"])
        for step in ("init", "notifications", "diagnostics"):
            menu = translations["options"]["step"][step]["menu_options"]
            for target in menu:
                self.assertTrue(hasattr(self.flow.OptionsFlow, "async_step_" + target))

    async def test_options_menu_navigation_and_independent_settings(self):
        flow = self.flow.OptionsFlow()
        flow.hass = self.hass
        flow.config_entry = NS(options={"retention_days": 7, "max_size_mb": 50, "diagnostic_size_mb": 10,
                                        "duplicate_seconds": 60, "runaway_minutes": 5, "runaway_threshold": 3})
        flow.async_show_menu = Mock(side_effect=lambda **kwargs: kwargs)
        flow.async_show_form = Mock(side_effect=lambda **kwargs: kwargs)
        flow.async_create_entry = Mock(side_effect=lambda **kwargs: kwargs)
        main = await flow.async_step_init()
        self.assertEqual(main["menu_options"], ["settings", "protection", "notifications", "diagnostics", "remove"])
        for kind in ("notifications", "diagnostics"):
            menu = await getattr(flow, "async_step_" + kind)()
            self.assertEqual(menu["menu_options"], ["download_" + kind, "clear_" + kind, "init"])
            download = await getattr(flow, "async_step_download_" + kind)()
            self.assertEqual(download["description_placeholders"]["download_url"], "/signed")
            self.assertEqual(await getattr(flow, "async_step_download_" + kind)({}), menu)
            self.assertEqual(await getattr(flow, "async_step_clear_" + kind)({"confirm": False}), menu)
        updated = await flow.async_step_protection({"duplicate_seconds": 0, "runaway_minutes": 12, "runaway_threshold": 5})
        self.assertEqual(updated["data"]["max_size_mb"], 50)
        flow.config_entry.options = updated["data"]
        updated = await flow.async_step_settings({"retention_days": 30, "max_size_mb": 100, "diagnostic_size_mb": 20})
        self.assertEqual(updated["data"]["runaway_threshold"], 5)
        self.assertEqual(updated["data"]["duplicate_seconds"], 0)
        self.assertEqual(updated["data"]["retention_days"], 30)

    async def test_options_listener_applies_protection_without_reload(self):
        self.assertEqual(self.integration.protection_options({}), (60, 5, 3))
        entry = NS(runtime_data=self.hub, options={"retention_days": 0, "max_size_mb": 10, "diagnostic_size_mb": 1,
                                                  "duplicate_seconds": 0, "runaway_minutes": 0, "runaway_threshold": 20})
        await self.integration.update_options(self.hass, entry)
        self.assertIs(entry.runtime_data.store, self.store)
        self.assertEqual((self.store.duplicate_seconds, self.store.runaway_minutes, self.store.runaway_threshold), (0, 0, 20))
        with patch.object(self.integration, "resolve", return_value=self.target("notify.phone")), \
             patch.object(self.integration, "submit", new_callable=AsyncMock) as send:
            for _ in range(3):
                await self.hub.send(self.call(entity_id="notify.phone", title="Title", message="Body"))
            self.assertEqual(send.await_count, 3)
            entry.options.update(runaway_minutes=60, runaway_threshold=4)
            await self.integration.update_options(self.hass, entry)
            await self.hub.send(self.call(entity_id="notify.phone", title="Title", message="Body"))
            self.assertEqual(send.await_count, 3)
        self.assertIn("At least 4 identical requests within 3600 seconds", self.export("diagnostics"))

    def test_unexpected_exception_context(self):
        try:
            raise KeyError("private transport data")
        except KeyError as exc:
            detail = self.adapter.error_text(exc)
        self.assertIn("KeyError", detail)
        self.assertIn("test_integration.py:", detail)
        self.assertNotIn("private transport data", detail)


if __name__ == "__main__":
    unittest.main()
