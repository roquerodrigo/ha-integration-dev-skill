#!/usr/bin/env python3
"""List the mechanical deviations of a Home Assistant integration repository.

Usage: audit_integration.py <repository>

Read-only and standard library only. Prints one finding per line as
``path[:line]: message`` and exits 1 when there is any.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

PLATFORMS = frozenset(
    {
        *("air_quality", "alarm_control_panel", "binary_sensor", "button", "calendar", "camera"),
        *("climate", "cover", "date", "datetime", "device_tracker", "event", "fan", "humidifier"),
        *("image", "lawn_mower", "light", "lock", "media_player", "notify", "number", "remote"),
        *("scene", "select", "sensor", "siren", "switch", "text", "time", "todo", "update"),
        *("vacuum", "valve", "water_heater"),
    }
)
ROOT_MODULES = frozenset(
    {
        *("__init__", "application_credentials", "backup", "condition", "config_flow", "const"),
        *("device_action", "device_condition", "device_trigger", "diagnostics", "intent"),
        *("logbook", "media_source", "recorder", "repairs", "significant_change"),
        *("system_health", "trigger"),
    }
)
CONVERSION = re.compile(r"^(from|to)_|^as_dict$|^parse$")
TRANSLATED_EXCEPTIONS = frozenset(
    {
        "ConfigEntryAuthFailed",
        "ConfigEntryError",
        "ConfigEntryNotReady",
        "HomeAssistantError",
        "ServiceValidationError",
        "UpdateFailed",
        "UpdateFailedUnreachable",
    }
)
UNLOADED_HOOKS = frozenset({"async_remove_config_entry_device", "async_remove_entry"})
BLUEPRINT_NAMES = re.compile(r"integration_blueprint|IntegrationBlueprint|jsonplaceholder|deprecated_api")
MAC = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
INVENTED_MAC = re.compile(r"^(?:02[:-]00[:-]00|00[:-]00[:-]00|ff[:-]ff[:-]ff)", re.IGNORECASE)
PRIVATE_IP = re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
REDACTED_TITLE = re.compile(r"^TO_REDACT\b[^=]*=[^})]*[\"']title[\"']", re.MULTILINE)
PROBATIO_SINCE = (2026, 10)
CORE_HARNESS_SINCE = (2026, 11)
OLD_HARNESS = "pytest-homeassistant-custom-component"

type Finding = tuple[str, str]


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return f"{dotted(node.func)}()"
    return node.id if isinstance(node, ast.Name) else "?"


def keywords(call: ast.Call) -> set[str | None]:
    return {keyword.arg for keyword in call.keywords}


def platform_modules(package: Path) -> Iterator[Path]:
    for name in sorted(PLATFORMS):
        for module in (package / f"{name}.py", package / name / "__init__.py"):
            if module.is_file():
                yield module


def manifest_findings(manifest: dict, development: list[str], style_guide: str) -> Iterator[str]:
    if "integration_type" not in manifest:
        yield "no integration_type, so Home Assistant assumes hub"
    requirements = manifest.get("requirements", [])
    # Right only while the library logs secrets, which the style guide then says.
    if requirements and "loggers" not in manifest and "`loggers`" not in style_guide:
        yield "no loggers, so the debug log of the UI leaves the library out"
    for requirement in requirements:
        # hassfest refuses an exact pin of a library that core also uses: there the
        # manifest has the floor, and the tests run on that same version.
        floor_that_is_tested = ">=" in requirement and requirement.replace(">=", "==") in development
        if "==" not in requirement and not floor_that_is_tested:
            yield f"requirement without an exact pin: {requirement}"


def is_constant(node: ast.expr | None) -> bool:
    """Tell a literal or an UPPER_CASE name, which belong in a class constant."""
    if isinstance(node, ast.Constant):
        return node.value is not None
    return isinstance(node, ast.Name | ast.Attribute) and dotted(node).rsplit(".", 1)[-1].isupper()


def entity_findings(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[int, str]]:
    for node in ast.walk(function):
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        if isinstance(node, ast.Assign | ast.AnnAssign) and any(
            isinstance(target, ast.Attribute) and target.attr.startswith("_attr_") for target in targets
        ):
            yield node.lineno, "_attr_* assigned in a method: use a private field and a property"
    if "property" in {dotted(decorator) for decorator in function.decorator_list}:
        body = function.body[1:] if ast.get_docstring(function) else function.body
        if len(body) == 1 and isinstance(body[0], ast.Return) and is_constant(body[0].value):
            yield function.lineno, f"property {function.name} returns a constant: use a class constant"


def dataclass_findings(definition: ast.ClassDef) -> Iterator[tuple[int, str]]:
    decorator = next((item for item in definition.decorator_list if dotted(item).startswith("dataclass")), None)
    if decorator is None:
        return
    enabled = keywords(decorator) if isinstance(decorator, ast.Call) else set()
    if not {"frozen", "slots"} <= enabled:
        yield definition.lineno, f"{definition.name} is not a frozen dataclass with slots"
    for member in definition.body:
        if isinstance(member, ast.FunctionDef) and CONVERSION.match(member.name):
            yield member.lineno, f"{definition.name}.{member.name} converts data: move it to a parser"


def structure_findings(tree: ast.Module) -> Iterator[tuple[int, str]]:
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    if len(classes) > 1:
        yield classes[1].lineno, f"{len(classes)} classes in one file"
    for definition in classes:
        yield from dataclass_findings(definition)
        for member in definition.body:
            if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                yield from entity_findings(member)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            yield node.lineno, "from __future__ import annotations is redundant"


def layout_findings(package: Path) -> Iterator[tuple[Path, str]]:
    for path in sorted(package.glob("*.py")):
        if path.stem in PLATFORMS:
            yield path, "platform in a single file: make it a package"
        elif path.stem not in ROOT_MODULES:
            yield path, "module at the root: move it to the package of its concept"


def call_findings(call: ast.Call, module: str) -> Iterator[str]:
    name = dotted(call.func)
    last = name.rsplit(".", 1)[-1]
    names = keywords(call)
    if last in TRANSLATED_EXCEPTIONS and "translation_key" not in names:
        yield f"{last} without a translation_key"
    if name in {"asyncio.create_task", "asyncio.ensure_future"}:
        yield f"bare {name}: use the config entry's task helpers"
    if last == "async_set_unique_id" and [dotted(argument) for argument in call.args] == ["DOMAIN"]:
        yield "fixed unique_id: use single_config_entry in the manifest"
    if "coordinator" in module and name == "super().__init__":
        for required in ("config_entry", "always_update"):
            if required not in names and None not in names:
                yield f"coordinator without {required}"


def suppress_findings(node: ast.With | ast.AsyncWith) -> Iterator[str]:
    for item in node.items:
        call = item.context_expr
        if not isinstance(call, ast.Call) or not dotted(call.func).endswith("suppress"):
            continue
        suppressed = {dotted(argument) for argument in call.args}
        if suppressed & {"Exception", "BaseException"}:
            yield "suppress(Exception) hides every failure without a log line"
        awaits = any(isinstance(child, ast.Await) for child in ast.walk(node))
        if awaits and "asyncio.CancelledError" in suppressed:
            yield "suppress(CancelledError) around an await also swallows the caller's cancellation"


def is_bluetooth_coordinator(tree: ast.Module) -> bool:
    """Tell the coordinators of core's Bluetooth, which take other arguments."""
    bases = [base for node in tree.body if isinstance(node, ast.ClassDef) for base in node.bases]
    return any("Bluetooth" in ast.unparse(base) for base in bases)


def module_findings(tree: ast.Module, module: str) -> Iterator[tuple[int, str]]:
    if is_bluetooth_coordinator(tree):
        module = module.replace("coordinator", "bluetooth")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for message in call_findings(node, module):
                yield node.lineno, message
        elif isinstance(node, ast.With | ast.AsyncWith):
            for message in suppress_findings(node):
                yield node.lineno, message
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            source = ast.unparse(node)
            if node.name in UNLOADED_HOOKS and ".runtime_data" in source and "ConfigEntryState" not in source:
                yield node.lineno, f"{node.name} reads runtime_data, which does not exist on an unloaded entry"
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(dotted(target) == "entity_description" for target in targets):
                yield node.lineno, "entity_description: declare its values as constants of the class"


def reads_unloaded_data(source: str) -> bool:
    return ".runtime_data" in source and "ConfigEntryState" not in source


def diagnostics_findings(source: str) -> Iterator[str]:
    if "entry.title" in source and not REDACTED_TITLE.search(source):
        yield "entry.title is not redacted and may be the account e-mail"


def translation_findings(translations: dict, code: str) -> Iterator[str]:
    for flow in ("config", "options"):
        for step, content in translations.get(flow, {}).get("step", {}).items():
            missing = content.get("data", {}).keys() - content.get("data_description", {}).keys()
            if missing:
                yield f"{flow}.step.{step}: no data_description for {', '.join(sorted(missing))}"
    for section in ("exceptions", "issues"):
        for key in translations.get(section, {}):
            if key not in code:
                yield f"{section}.{key} is not used in the code"


def unused_constants(package: Path, sources: dict[Path, str]) -> Iterator[str]:
    constants = package / "const.py"
    names = re.findall(r"^([A-Z][A-Z0-9_]*)\s*[:=]", sources.get(constants, ""), re.MULTILINE)
    for name in names:
        uses = sum(len(re.findall(rf"\b{name}\b", source)) for source in sources.values())
        if uses == 1:
            yield f"unused constant {name}"


def pinned_version(pyproject: dict, name: str) -> str | None:
    for requirement in pyproject.get("dependency-groups", {}).get("dev", []):
        if isinstance(requirement, str) and re.match(rf"{re.escape(name)}(\[[\w,-]+\])?==", requirement):
            return requirement.split("==", 1)[1]
    return None


def version_findings(repository: Path, code: str) -> Iterator[Finding]:
    pyproject = repository / "pyproject.toml"
    if not pyproject.is_file():
        return
    text = pyproject.read_text(encoding="utf-8")
    development = tomllib.loads(text)
    version = pinned_version(development, "homeassistant")
    if version is None:
        return
    hacs = repository / "hacs.json"
    minimum = json.loads(hacs.read_text(encoding="utf-8")).get("homeassistant") if hacs.is_file() else None
    if minimum != version:
        yield "hacs.json", f"minimum Home Assistant {minimum}, but the tests run on {version}"
    harness = pinned_version(development, "pytest-homeassistant")
    if harness not in (None, version):
        yield "pyproject.toml", f"pytest-homeassistant {harness}, but Home Assistant {version}"
    year, month = version.split(".")[:2]
    pinned = (int(year), int(month))
    if pinned >= PROBATIO_SINCE and "import voluptuous" in code:
        yield "pyproject.toml", "Home Assistant 2026.10 or later with voluptuous: migrate to probatio"
    dependabot = repository / ".github" / "dependabot.yml"
    if pinned >= CORE_HARNESS_SINCE:
        for path in (pyproject, dependabot):
            if path.is_file() and OLD_HARNESS in path.read_text(encoding="utf-8"):
                yield str(path.relative_to(repository)), f"{OLD_HARNESS} stopped at 2026.10: use pytest-homeassistant"


def fixture_findings(repository: Path) -> Iterator[Finding]:
    """Point at addresses that look real, one finding per file, never printing them."""
    for path in sorted((repository / "tests").rglob("*")):
        if path.suffix not in {".py", ".json", ".yaml", ".txt"}:
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        macs = [
            number
            for number, line in enumerate(lines, 1)
            if any(not INVENTED_MAC.match(mac) for mac in MAC.findall(line))
        ]
        addresses = [number for number, line in enumerate(lines, 1) if PRIVATE_IP.search(line)]
        location = str(path.relative_to(repository))
        if macs:
            yield f"{location}:{macs[0]}", f"{len(macs)} lines with a MAC outside 02:00:00:*: confirm it is invented"
        if addresses:
            yield f"{location}:{addresses[0]}", f"{len(addresses)} lines with a private IP: use 192.0.2.x"


def audit(repository: Path) -> list[Finding]:
    manifests = sorted((repository / "custom_components").glob("*/manifest.json"))
    if len(manifests) != 1:
        return [("custom_components", f"expected one integration, found {len(manifests)}")]
    package = manifests[0].parent
    sources = {path: path.read_text(encoding="utf-8") for path in sorted(package.rglob("*.py"))}
    code = "\n".join(sources.values())
    findings: list[Finding] = []

    def add(path: Path, message: str, line: int | None = None) -> None:
        location = str(path.relative_to(repository))
        findings.append((f"{location}:{line}" if line else location, message))

    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    for key in ("categories", "connectivity"):
        if key not in manifest and any(platform_modules(package)):
            add(manifests[0], f"no {key}, which is how people find the integration")
    pyproject = repository / "pyproject.toml"
    groups = tomllib.loads(pyproject.read_text(encoding="utf-8")) if pyproject.is_file() else {}
    guide = repository / "CODE_STYLE.md"
    style_guide = guide.read_text(encoding="utf-8") if guide.is_file() else ""
    for message in manifest_findings(manifest, groups.get("dependency-groups", {}).get("dev", []), style_guide):
        add(manifests[0], message)
    for path in platform_modules(package):
        if "PARALLEL_UPDATES" not in sources[path]:
            add(path, "no PARALLEL_UPDATES")
    for path, source in sources.items():
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            add(path, f"not parsed, run the audit with a newer Python: {error.msg}", error.lineno)
            continue
        for line, message in [*module_findings(tree, str(path.relative_to(package))), *structure_findings(tree)]:
            add(path, message, line)
    for path, message in layout_findings(package):
        add(path, message)
    for message in diagnostics_findings(sources.get(package / "diagnostics.py", "")):
        add(package / "diagnostics.py", message)
    if "add_update_listener(" in code and "async_update_reload_and_abort(" in code:
        add(package / "__init__.py", "update listener with async_update_reload_and_abort: the entry reloads twice")
    if reads_unloaded_data(sources.get(package / "diagnostics.py", "")):
        add(package / "diagnostics.py", "runtime_data read without checking that the entry is loaded")
    if "Store(" in code and not re.search(r"async def async_remove_entry\b", code):
        add(package / "__init__.py", "a Store is created and async_remove_entry does not exist")
    english = package / "translations" / "en.json"
    for message in translation_findings(json.loads(english.read_text(encoding="utf-8")), code):
        add(english, message)
    icons = package / "icons.json"
    if icons.is_file() and "entity" in json.loads(icons.read_text(encoding="utf-8")):
        add(icons, "entity icons in a file: declare each one in its class")
    for message in unused_constants(package, sources):
        add(package / "const.py", message)
    if package.name != "integration_blueprint":
        documents = [path for path in sorted(repository.glob("*.md")) if path.name != "CHANGELOG.md"]
        for path in [*sources, *documents, *sorted(package.glob("translations/*.json"))]:
            if BLUEPRINT_NAMES.search(path.read_text(encoding="utf-8")):
                add(path, "leftover of the blueprint")
    findings.extend(version_findings(repository, code))
    findings.extend(fixture_findings(repository))
    return findings


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not Path(arguments[0]).is_dir():
        print("usage: audit_integration.py <repository>", file=sys.stderr)
        return 2
    findings = audit(Path(arguments[0]).resolve())
    for location, message in findings:
        print(f"{location}: {message}")
    print(f"{len(findings)} findings", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
