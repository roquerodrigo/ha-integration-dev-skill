"""Tests of the audit script: a clean integration, then one deviation at a time."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "plugins/ha-integration-dev/skills/ha-integration-dev/scripts/audit_integration.py"
)
# The plugin ships its folder as it is: no __pycache__ in it.
sys.dont_write_bytecode = True
specification = importlib.util.spec_from_file_location("audit_integration", SCRIPT)
audit_integration = importlib.util.module_from_spec(specification)
specification.loader.exec_module(audit_integration)

PACKAGE = "custom_components/example"
MANIFEST = {
    "domain": "example",
    "categories": ["climate"],
    "connectivity": ["network"],
    "integration_type": "device",
    "loggers": ["sdk"],
}
OLD_HARNESS = "pytest-homeassistant-custom-component==0.13.365"
CLEAN = {
    f"{PACKAGE}/manifest.json": json.dumps(MANIFEST | {"requirements": ["sdk==1.0.0"]}),
    f"{PACKAGE}/translations/en.json": json.dumps(
        {
            "config": {"step": {"user": {"data": {"host": "Host"}, "data_description": {"host": "Its address"}}}},
            "exceptions": {"update_failed": {"message": "Failed"}},
        }
    ),
    f"{PACKAGE}/const.py": 'DOMAIN = "example"\n',
    f"{PACKAGE}/sensor/__init__.py": "from ..const import DOMAIN\nPARALLEL_UPDATES = 0\n",
    f"{PACKAGE}/coordinators/status_coordinator.py": (
        "class C(B):\n"
        "    def __init__(self, hass, entry):\n"
        "        super().__init__(hass, config_entry=entry, always_update=False)\n"
        "    def fail(self):\n"
        '        raise UpdateFailed(translation_domain="example", translation_key="update_failed")\n'
    ),
    "pyproject.toml": '[dependency-groups]\ndev = ["homeassistant==2026.12.2", "pytest-homeassistant==2026.12.2"]\n',
    "hacs.json": '{"homeassistant": "2026.12.2"}',
    "tests/conftest.py": 'MAC = "02:00:00:00:00:01"\nHOST = "192.0.2.1"\n',
}


class AuditTest(unittest.TestCase):
    def audit(self, **changes: str) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            for name, content in {**CLEAN, **changes.get("files", {})}.items():
                path = repository / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            return [f"{location}: {message}" for location, message in audit_integration.audit(repository)]

    def assert_only(self, files: dict[str, str], expected: str) -> None:
        findings = self.audit(files=files)
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(expected, findings[0])

    def test_a_clean_integration_has_no_findings(self) -> None:
        self.assertEqual(self.audit(), [])

    def test_platform_without_parallel_updates(self) -> None:
        self.assert_only({f"{PACKAGE}/switch/__init__.py": "x = 1\n"}, "switch/__init__.py: no PARALLEL_UPDATES")

    def manifest_without(self, key: str, **changes: object) -> dict[str, str]:
        manifest = MANIFEST | {"requirements": ["sdk==1.0.0"]} | changes
        return {f"{PACKAGE}/manifest.json": json.dumps({name: manifest[name] for name in manifest if name != key})}

    def test_manifest_without_a_key(self) -> None:
        for key in ("categories", "connectivity", "integration_type", "loggers"):
            with self.subTest(key):
                self.assert_only(self.manifest_without(key), f"no {key}")

    def test_loggers_left_out_for_a_reason(self) -> None:
        reason = {"CODE_STYLE.md": "- `loggers` is left out: the library logs its token.\n"}
        self.assertEqual(self.audit(files=self.manifest_without("loggers") | reason), [])

    def test_requirement_without_an_exact_pin(self) -> None:
        self.assert_only(self.manifest_without("", requirements=["sdk>=1"]), "without an exact pin")
        tested = CLEAN["pyproject.toml"].replace("dev = [", 'dev = ["sdk==1", ')
        files = self.manifest_without("", requirements=["sdk>=1"]) | {"pyproject.toml": tested}
        self.assertEqual(self.audit(files=files), [])

    def test_coordinator_without_config_entry(self) -> None:
        source = (
            "class C(B):\n    def __init__(self, hass):\n        super().__init__(hass, always_update=False)\n"
            'KEY = "update_failed"\n'
        )
        self.assert_only({f"{PACKAGE}/coordinators/status_coordinator.py": source}, "coordinator without config_entry")

    def test_a_bluetooth_coordinator_takes_other_arguments(self) -> None:
        source = (
            "class C(ActiveBluetoothDataUpdateCoordinator[Reading]):\n    def __init__(self, hass):\n"
            '        super().__init__(hass, LOGGER, address=ADDRESS)\nKEY = "update_failed"\n'
        )
        self.assertEqual(self.audit(files={f"{PACKAGE}/coordinators/status_coordinator.py": source}), [])

    def test_snippets_with_one_deviation(self) -> None:
        for source, expected in {
            'raise HomeAssistantError("failed")\n': "HomeAssistantError without a translation_key",
            "asyncio.create_task(run())\n": "bare asyncio.create_task",
            "async def f():\n    with suppress(asyncio.CancelledError):\n        await t\n": "suppress(Canc",
            "with suppress(Exception):\n    run()\n": "suppress(Exception)",
            "class S(E):\n    entity_description = Description()\n": "constants of the class",
            "async def async_remove_config_entry_device(h, entry, d):\n    entry.runtime_data\n": "unloaded entry",
            "store = Store(hass, 1, 'x')\n": "async_remove_entry does not exist",
            "entry.add_update_listener(f)\nself.async_update_reload_and_abort(entry)\n": "reloads twice",
            "await self.async_set_unique_id(DOMAIN)\n": "use single_config_entry",
            "def broken(:\n": "not parsed",
            'URL = "https://jsonplaceholder.typicode.com"\n': "leftover of the blueprint",
        }.items():
            with self.subTest(expected):
                self.assert_only({f"{PACKAGE}/api/client.py": source}, expected)

    def test_structure_with_one_deviation(self) -> None:
        dataclass = "@dataclass(frozen=True, slots=True)\nclass Status:\n    running: bool\n"
        for source, expected in {
            "class A:\n    pass\nclass _B:\n    pass\n": "2 classes in one file",
            "from __future__ import annotations\n": "is redundant",
            dataclass.replace(", slots=True", ""): "Status is not a frozen dataclass with slots",
            dataclass
            + "    @classmethod\n    def from_api(cls, data):\n        return cls(data)\n": "move it to a parser",
            "class S(E):\n    def __init__(self):\n        self._attr_is_on = None\n": "private field and a property",
            "class S(E):\n    @property\n    def options(self):\n        return MODES\n": "options returns a constant",
        }.items():
            with self.subTest(expected):
                self.assert_only({f"{PACKAGE}/models/status.py": source}, expected)

    def test_a_clean_model_and_a_computed_property(self) -> None:
        source = (
            "@dataclass(frozen=True, slots=True)\nclass Status:\n    flow: float\n"
            '    @property\n    def is_flowing(self):\n        """Tell whether water moves."""\n        return self.flow > 0\n'
        )
        self.assertEqual(self.audit(files={f"{PACKAGE}/models/status.py": source}), [])

    def test_modules_at_the_root(self) -> None:
        self.assert_only({f"{PACKAGE}/helpers.py": "x = 1\n"}, "helpers.py: module at the root")
        self.assert_only({f"{PACKAGE}/switch.py": "PARALLEL_UPDATES = 1\n"}, "switch.py: platform in a single file")
        self.assertEqual(self.audit(files={f"{PACKAGE}/repairs.py": "x = 1\n"}), [])

    def test_home_assistant_versions_that_differ(self) -> None:
        self.assert_only({"hacs.json": '{"homeassistant": "2026.8.0"}'}, "minimum Home Assistant 2026.8.0")
        harness = (
            '[dependency-groups]\ndev = ["homeassistant==2026.12.2", "pytest-homeassistant[bluetooth]==2026.12.1"]\n'
        )
        self.assert_only({"pyproject.toml": harness}, "pytest-homeassistant 2026.12.1")

    def test_removal_hook_that_checks_the_state(self) -> None:
        source = (
            "async def async_remove_config_entry_device(h, entry, d):\n"
            "    if entry.state is not ConfigEntryState.LOADED:\n        return True\n"
            "    return entry.runtime_data\n"
        )
        self.assertEqual(self.audit(files={f"{PACKAGE}/api/client.py": source}), [])

    def test_entry_title_in_the_diagnostics(self) -> None:
        declaration = "TO_REDACT: frozenset[str] = frozenset({%s})\n"
        usage = 'result = {"data": async_redact_data(data, TO_REDACT), "title": entry.title}\n'
        exposed = {f"{PACKAGE}/diagnostics.py": declaration % '"host"' + usage}
        self.assert_only(exposed, "account e-mail")
        redacted = {f"{PACKAGE}/diagnostics.py": declaration % 'CONF_HOST, "title"' + usage}
        self.assertEqual(self.audit(files=redacted), [])

    def test_entity_icons_belong_to_the_class(self) -> None:
        self.assert_only({f"{PACKAGE}/icons.json": '{"entity": {}, "services": {}}'}, "declare each one in its class")
        source = 'class S(E):\n    _attr_icon = "mdi:water"\n'
        files = {f"{PACKAGE}/icons.json": '{"services": {}}', f"{PACKAGE}/sensor/flow.py": source}
        self.assertEqual(self.audit(files=files), [])

    def test_diagnostics_of_an_entry_that_is_not_loaded(self) -> None:
        source = "data = entry.runtime_data.coordinator.data\n"
        self.assert_only({f"{PACKAGE}/diagnostics.py": source}, "without checking that the entry is loaded")

    def test_translations_nobody_uses_or_describes(self) -> None:
        english = {
            "config": {"step": {"user": {"data": {"host": "Host"}}}},
            "exceptions": {"update_failed": {}, "gone": {}},
        }
        findings = self.audit(files={f"{PACKAGE}/translations/en.json": json.dumps(english)})
        self.assertEqual(len(findings), 2, findings)
        self.assertIn("no data_description for host", findings[0])
        self.assertIn("exceptions.gone is not used", findings[1])

    def test_unused_constant(self) -> None:
        self.assert_only({f"{PACKAGE}/const.py": 'DOMAIN = "example"\nOLD = 1\n'}, "unused constant OLD")

    def test_old_harness_and_voluptuous_on_a_new_home_assistant(self) -> None:
        old = f'[dependency-groups]\ndev = ["homeassistant==2026.12.2", "{OLD_HARNESS}"]\n'
        self.assert_only({"pyproject.toml": old}, "use pytest-homeassistant")
        self.assert_only({f"{PACKAGE}/api/client.py": "import voluptuous\n"}, "migrate to probatio")

    def test_old_harness_and_voluptuous_on_an_old_home_assistant(self) -> None:
        old = f'[dependency-groups]\ndev = ["homeassistant==2026.9.2", "{OLD_HARNESS}"]\n'
        files = {
            "pyproject.toml": old,
            "hacs.json": '{"homeassistant": "2026.9.2"}',
            f"{PACKAGE}/api/client.py": "import voluptuous\n",
        }
        self.assertEqual(self.audit(files=files), [])

    def test_addresses_are_counted_and_never_printed(self) -> None:
        findings = self.audit(files={"tests/test_api.py": 'A = "3C:22:FB:00:00:01"\nB = "192.168.1.9"\n'})
        self.assertEqual(len(findings), 2, findings)
        self.assertIn("tests/test_api.py:1: 1 lines with a MAC", findings[0])
        self.assertNotIn("3C:22", "".join(findings))
        self.assertNotIn("192.168.1.9", "".join(findings))

    def test_repository_without_an_integration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(len(audit_integration.audit(Path(directory))), 1)


if __name__ == "__main__":
    unittest.main()
