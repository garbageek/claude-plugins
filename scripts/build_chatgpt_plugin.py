"""Build the hosted ChatGPT projection without changing native plugin source."""

import argparse
import json
import os
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote, urlsplit

import yaml

from validate_plugins import (
    AUDIT_SKILLS, ROOT, local_resource, markdown_links, portable_manifest,
    projected_destination, require, resource_projection, runtime_projection,
    skill_entry, skill_names, source_inventory, validate_chatgpt_package,
    validate_manifests, validate_skills, validate_audit_mcp,
)

AUDIT_CONTRACT = Path("docs/audit/CONTRACT.md")
AUDIT_COMMAND = '${AUDIT_PLUGIN_ROOT}/scripts/audit.py'
SCATTER_COMMAND = '${AUDIT_PLUGIN_ROOT}/scripts/scatter_scan.py'
ROUTING_NOTE = (
    "\n\nFor named-skill consultations and handoffs, discover and read the actual "
    "installed skill by name. Keep the current requested action for a consultation; "
    "switch workflows only when the surrounding instruction calls for it. If the "
    "skill is unavailable, report that limitation and do not claim its contract was "
    "applied. Loading another skill is not independent agent execution.\n"
)


def replace_required(text, old, new, origin):
    require(old in text, f"{origin}: hosted adaptation source changed: {old[:100]!r}")
    return text.replace(old, new)


def resolve_resource_links(text, root, skill, origin, destination):
    replacements = []
    for start, end, match in markdown_links(text):
        url = match["url"]
        target = local_resource(root, origin, url)
        if target is None:
            continue
        parsed = urlsplit(url)
        sibling = skill_entry(target)
        if sibling and sibling != skill:
            section = f"; read section `{parsed.fragment}`" if parsed.fragment else ""
            replacement = (
                f"{match['label']} (load the installed `{sibling}` skill by name{section})"
            )
        else:
            projected = projected_destination(skill, target)
            relative = Path(os.path.relpath(projected, destination.parent)).as_posix()
            new_url = quote(relative, safe="/-._~")
            if parsed.query:
                new_url += "?" + parsed.query
            if parsed.fragment:
                new_url += "#" + parsed.fragment
            replacement = f"{match['image']}[{match['label']}]({new_url}{match['title'] or ''})"
        replacements.append((start, end, replacement))
    for start, end, replacement in reversed(replacements):
        text = text[:start] + replacement + text[end:]
    return text


def adapt_hosted_document(text, skill, origin):
    """Only the known native filesystem assumptions need host-specific prose."""
    if origin == Path("skills/architect/SKILL.md"):
        text = replace_required(text, "`../recover/SKILL.md`",
                                "`recover` (load the installed `recover` skill by name)", origin)
    if origin == AUDIT_CONTRACT:
        native = "### Resolve the installed plugin and the target project separately"
        hosted = "### Hosted resource-only execution"
        integration = "### Host integration"
        require(native in text and hosted in text and integration in text,
                f"{origin}: missing native/hosted invocation sections")
        start, middle, end = text.index(native), text.index(hosted), text.index(integration)
        require(start < middle < end, f"{origin}: invalid invocation section order")
        text = text[:start] + text[middle:end] + text[end:]
        text = text.replace(AUDIT_COMMAND, "${AUDIT_CLI}")
        if skill == "feature-scattering":
            # This consumer has no audit.py. Keep the lifecycle reference, but
            # make its executable setup exclusively the local scatter helper.
            start = text.index("A hosted skill reader")
            end = text.index("A separately configured and actually available", start)
            text = text[:start] + (
                "Resolve only the current skill's scripts/scatter_scan.py resource to "
                "an observed absolute SCATTER_CLI path, outside the selected project, "
                "using a supported file transfer and Python execution capability. "
                "Run its existing read-only CLI against the actual project. Do not "
                "materialize audit.py here. The audit lifecycle examples below are "
                "contract reference only; load audit-discovery for explicitly authorized "
                "ticket work and resolve its runtime there.\n\n"
            ) + text[end:]
            text = replace_required(
                text, "The canonical implementation is `scripts/audit.py` inside the installed plugin.",
                "The canonical audit implementation is supplied by the installed `audit-discovery` "
                "skill (load the installed `audit-discovery` skill by name for authorized ticket work). "
                "This skill supplies only `scripts/scatter_scan.py`.", origin)
        else:
            text = replace_required(
                text, "The canonical implementation is `scripts/audit.py` inside the installed plugin.",
                "The canonical implementation is the byte-identical `scripts/audit.py` resource "
                "of the current hosted skill.", origin)
        return text
    if origin != Path("skills") / skill / "SKILL.md":
        return text
    if skill in AUDIT_SKILLS:
        text = text.replace(AUDIT_COMMAND, "${AUDIT_CLI}")
        text = text.replace(
            "Resolve the installed plugin and target project separately. Use the bundled\n"
            "Python CLI after setting `AUDIT_PLUGIN_ROOT` and `AUDIT_PROJECT_DIR` to the\n"
            "observed paths. A separately configured `audit_*` MCP server is optional and\n"
            "requires an explicit absolute project `root`. Never create project state in\n"
            "the installed plugin directory.",
            "Resolve the hosted `scripts/audit.py` resource and target project separately "
            "as specified in the invocation contract. Set `AUDIT_CLI` and `AUDIT_PROJECT_DIR` "
            "to their observed absolute paths, or use an actually configured `audit_*` MCP "
            "server with an explicit absolute project `root`. Never create project state "
            "in the plugin or helper directory.")
        text = text.replace(
            "Use the bundled Python CLI after resolving `AUDIT_PLUGIN_ROOT` and `AUDIT_PROJECT_DIR` as described there.",
            "Use the hosted `scripts/audit.py` resource after resolving `AUDIT_CLI` and "
            "`AUDIT_PROJECT_DIR` as described there.")
        if skill == "deep-review":
            text = replace_required(
                text, "the installed plugin's `scripts/audit.py` through Python",
                "the hosted `scripts/audit.py` resource through Python after resolving "
                "`AUDIT_CLI` and `AUDIT_PROJECT_DIR`", origin)
        require("AUDIT_PLUGIN_ROOT" not in text, f"{origin}: unadapted native audit invocation")
    elif skill == "feature-scattering":
        # Preserve the invocation link already rebased by resolve_resource_links.
        text = replace_required(
            text, "Resolve `AUDIT_PLUGIN_ROOT` from the installed skill using the ",
            "Resolve the hosted `scripts/scatter_scan.py` resource to an absolute `SCATTER_CLI` "
            "path using the ", origin)
        text = replace_required(
            text, "not from a private checkout or an assumed host environment variable.",
            "not from a private checkout or an assumed host environment variable. "
            "Do not resolve the audit CLI for this read-only helper. If the source or Python "
            "runtime cannot be accessed, report the unavailable mechanical scan and continue "
            "with supported read-only source analysis.", origin)
        text = text.replace(SCATTER_COMMAND, "${SCATTER_CLI}")
    return text


def project_skill_resources(source, stage, inventory, skill):
    mapping, routes = resource_projection(source, inventory, skill)
    for origin, destination in sorted(mapping.items()):
        text = (source / origin).read_bytes().decode("utf-8")
        text = resolve_resource_links(text, source, skill, origin, destination)
        text = adapt_hosted_document(text, skill, origin)
        if routes and origin == Path("skills") / skill / "SKILL.md":
            text = text.rstrip() + ROUTING_NOTE
        path = stage / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        shutil.copymode(source / origin, path)
    for origin, destination in runtime_projection(skill).items():
        require(origin in inventory and destination not in inventory,
                f"{skill}: missing runtime source or destination collision: {origin} -> {destination}")
        path = stage / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / origin, path)


def stage_chatgpt_package(source, stage):
    inventory = source_inventory(source)
    for relative in sorted(inventory):
        dest = stage / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / relative, dest)
    codex = json.loads((source / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    (stage / "plugin.json").write_text(
        json.dumps(portable_manifest(codex), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for skill in sorted(skill_names(source)):
        project_skill_resources(source, stage, inventory, skill)
    validate_chatgpt_package(stage, source)


def write_archive(stage, output):
    """Deterministic ZIP and atomic replacement only after full validation."""
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(p for p in stage.rglob("*") if p.is_file()):
                info = zipfile.ZipInfo(path.relative_to(stage).as_posix(), (1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                mode = stat.S_IMODE(path.stat().st_mode)
                # Git preserves the executable bit, not machine-specific umasks.
                info.external_attr = (stat.S_IFREG | (0o755 if mode & 0o111 else 0o644)) << 16
                archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(temporary) as archive:
            require(archive.testzip() is None, "Generated ZIP failed integrity check")
        temporary.chmod(0o644)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Plugin ZIP path (default: dist/artur-plugins-chatgpt-VERSION.zip)")
    args = parser.parse_args()
    name, _, codex = validate_manifests()
    validate_skills(name)
    validate_audit_mcp()
    output = (args.output or ROOT / "dist" / f"{name}-chatgpt-{codex['version']}.zip").resolve()
    require(output.suffix == ".zip", f"Output must be a ZIP: {output}")
    require(not output.is_relative_to(ROOT) or output.is_relative_to(ROOT / "dist"),
            "Keep generated output outside source or under dist/")
    with tempfile.TemporaryDirectory(prefix="artur-plugins-chatgpt-") as directory:
        stage = Path(directory)
        stage_chatgpt_package(ROOT, stage)
        write_archive(stage, output)
    print(output)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, yaml.YAMLError, zipfile.BadZipFile) as exc:
        print(f"ChatGPT build error: {exc}", file=sys.stderr)
        raise SystemExit(1)
