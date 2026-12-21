#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SERVER_NAME = "audit-workflow"
# structuredContent in tool results is defined from 2025-06-18; older clients ignore it.
PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = {PROTOCOL_VERSION, "2025-03-26"}
_NEGOTIATED_VERSION = PROTOCOL_VERSION
_BATCH_RESPONSES: list[dict[str, Any]] | None = None


sys.dont_write_bytecode = True

def plugin_root() -> Path:
    """Resolve the installed plugin root from this MCP server."""
    return Path(__file__).resolve().parents[1]


def server_version() -> str:
    # Package manifests own the release version; do not maintain another literal.
    return json.loads((plugin_root() / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]


def default_root(args: dict[str, Any] | None = None) -> Path:
    args = args or {}
    value = args.get("root")
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError("root must be the absolute project directory")
    root = Path(value).resolve()
    if not root.is_dir():
        raise ValueError(f"Project root is not an existing directory: {root}")
    installed = plugin_root().resolve()
    if root == installed or installed in root.parents:
        raise ValueError(f"Project root cannot be inside the installed Artur Plugins package: {root}")
    return root


def audit_script() -> Path:
    return plugin_root() / "scripts" / "audit.py"


def respond(
    msg_id: Any, result: Any = None, error: dict[str, Any] | None = None, *, force: bool = False,
) -> None:
    if msg_id is None and not force:
        return
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id}
    payload["error" if error is not None else "result"] = error if error is not None else result
    if _BATCH_RESPONSES is not None:
        _BATCH_RESPONSES.append(payload)
    else:
        print(json.dumps(payload, separators=(",", ":")), flush=True)


def tool_result(data: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False)
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}], "isError": is_error}
    if isinstance(data, (dict, list)) and _NEGOTIATED_VERSION != "2025-03-26":
        result["structuredContent"] = data if isinstance(data, dict) else {"items": data}
    return result


def audit_tool_result(data: dict[str, Any]) -> dict[str, Any]:
    return tool_result(data, is_error=not bool(data.get("ok", False)))


def run_audit(args: dict[str, Any], *cmd: str, json_mode: bool = True) -> dict[str, Any]:
    root = default_root(args)
    argv = [sys.executable, str(audit_script()), "--root", str(root), *cmd]
    if json_mode and "--json" not in argv:
        argv.append("--json")
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
    except Exception as exc:  # noqa: BLE001 - tool boundary
        return {"ok": False, "command": argv, "error": str(exc)}
    stdout = proc.stdout.strip()
    stderr = proc.stderr.strip()
    parsed: Any = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            parsed = stdout
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "root": str(root),
        "command": argv,
        "stdout": parsed,
        "stderr": stderr,
    }


def parse_doctor_output(stdout: Any, stderr: str = "") -> dict[str, Any]:
    text = stdout if isinstance(stdout, str) else "" if stdout is None else json.dumps(stdout, ensure_ascii=False)
    lines = text.splitlines()
    fixed: list[str] = []
    issues: list[str] = []
    warnings: list[str] = []
    section = ""
    issue_count: int | None = None
    warning_count: int | None = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("FIXED:"):
            fixed.append(stripped.removeprefix("FIXED:").strip())
            continue
        m = re.match(r"Found\s+(\d+)\s+issue\(s\):", stripped)
        if m:
            issue_count = int(m.group(1))
            section = "issues"
            continue
        m = re.match(r"Warnings\s+\((\d+)\):", stripped)
        if m:
            warning_count = int(m.group(1))
            section = "warnings"
            continue
        if stripped.startswith("- "):
            if section == "issues":
                issues.append(stripped[2:].strip())
            elif section == "warnings":
                warnings.append(stripped[2:].strip())

    return {
        "healthy": "Audit directory is healthy." in text and issue_count in {None, 0},
        "fixed": fixed,
        "issues": issues,
        "issue_count": len(issues) if issue_count is None else issue_count,
        "warnings": warnings,
        "warning_count": len(warnings) if warning_count is None else warning_count,
        "stdout_text": text,
        "stderr": stderr,
    }


def run_doctor(args: dict[str, Any], *, fix: bool = False) -> dict[str, Any]:
    cmd = ["doctor"]
    if fix:
        cmd.append("--fix")

    for name in ("restore", "reassess"):
        optional_arg(cmd, "--" + name, args.get(name))
    first = run_audit(args, *cmd, json_mode=False)
    first_parsed = parse_doctor_output(first.get("stdout"), str(first.get("stderr") or ""))

    if not fix:
        return {
            "ok": bool(first.get("ok")),
            "returncode": first.get("returncode"),
            "root": first.get("root"),
            "command": first.get("command"),
            "doctor": first_parsed,
            "stderr": first.get("stderr", ""),
        }

    recheck_cmd = ["doctor"]
    recheck = run_audit(args, *recheck_cmd, json_mode=False)
    recheck_parsed = parse_doctor_output(recheck.get("stdout"), str(recheck.get("stderr") or ""))

    return {
        "ok": bool(first.get("ok")) and bool(recheck.get("ok")),
        "returncode": first.get("returncode") if not first.get("ok") else recheck.get("returncode"),
        "root": recheck.get("root"),
        "command": first.get("command"),
        "recheck_command": recheck.get("command"),
        "rechecked_after_fix": True,
        "fix_attempt": first_parsed,
        "doctor": recheck_parsed,
        "stderr": first.get("stderr") or recheck.get("stderr", ""),
    }


def arr(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value if str(x)]
    return [str(value)] if str(value) else []


def optional_arg(out: list[str], flag: str, value: Any) -> None:
    if value is not None:
        # Preserve explicit empty values and prevent text such as "--help"
        # from being parsed as an option to the subprocess.
        out.append(f"{flag}={value}")


def repeated_arg(out: list[str], flag: str, values: Any) -> None:
    for value in arr(values):
        out.append(f"{flag}={value}")


EXTRA_FIELDS = {
    "audit_create": ("origin", "classification", "inspected_target", "decision"),
    "audit_resolve": ("scope", "generated", "fix_target", "reviewer", "resolution_id", "assignment"),
    "audit_verify": ("scope", "verified_target", "resolution_id", "integration", "reviewer", "self_check"),
    "audit_next": ("candidate", "owner", "assignment"),
    "audit_summary": ("candidate",),
    "audit_export": ("candidate",),
    "audit_triage_set": ("reason", "owner", "assignment"),
    "audit_dependency_add": ("kind", "reason"),
    "audit_show": ("candidate",),
    "audit_doctor": ("restore", "reassess"),
}


def tools() -> list[dict[str, Any]]:
    str_schema = {"type": "string"}
    id_schema = {"type": "string", "pattern": r"^\d+$"}
    root_prop = {"root": {"type": "string", "minLength": 1, "description": "Absolute target project directory. Required by both bundled host launchers; never use the installed package directory."}}
    category_schema = {"type": "string", "enum": ["BUG", "DEGRADED", "LOST", "TODO", "TEST", "CONFIG", "SECURITY", "CODE-QUALITY"]}
    severity_schema = {"type": "string", "enum": ["critical", "high", "medium", "low"]}
    verification_status_schema = {"type": "string", "enum": ["PASS", "PARTIAL", "FAIL", "REGRESS", "BLOCKED", "WONTFIX", "INVALID"]}
    definitions = [
        {
            "name": "audit_init",
            "description": "Initialize the audit workflow in a project.",
            "inputSchema": {"type": "object", "properties": {**root_prop}, "additionalProperties": False},
        },
        {
            "name": "audit_doctor",
            "description": "Check audit workflow health. With fix=true, apply supported fixes and return a fresh re-check result.",
            "inputSchema": {
                "type": "object",
                "properties": {**root_prop, "fix": {"type": "boolean"}},
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_summary",
            "description": "Return audit status summary.",
            "inputSchema": {"type": "object", "properties": {**root_prop}, "additionalProperties": False},
        },
        {
            "name": "audit_next",
            "description": "Return the next ticket for resolution or verification.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "for_role": {"type": "string", "enum": ["resolution", "verification"]},
                    "category": category_schema,
                    "severity": severity_schema,
                },
                "required": ["for_role"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_show",
            "description": "Show the ticket and verification record for one or more IDs.",
            "inputSchema": {
                "type": "object",
                "properties": {**root_prop, "id": id_schema, "ids": {"type": "array", "items": id_schema}},
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_create",
            "description": "Initialize the audit workflow when needed, then create a DRAFT/OPEN audit ticket from concrete evidence.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "category": category_schema,
                    "title": str_schema,
                    "severity": severity_schema,
                    "module": str_schema,
                    "lines": str_schema,
                    "source": str_schema,
                    "depends_on": {"type": "array", "items": id_schema},
                    "blocks": {"type": "array", "items": id_schema},
                    "description": str_schema,
                    "expected": str_schema,
                    "actual": str_schema,
                    "evidence": {"type": "array", "items": str_schema},
                    "recommendation": str_schema,
                    "acceptance_criteria": {"type": "array", "items": str_schema},
                    "suggested_verification": str_schema,
                    "open": {"type": "boolean"},
                },
                "required": ["category", "title", "severity"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_open",
            "description": "Promote evidence-ready DRAFT ticket(s) to OPEN as audit-discovery.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "ids": {"type": "array", "items": id_schema},
                    "verdict": str_schema,
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_resolve",
            "description": "Move ticket(s) to READY_FOR_VERIFICATION with resolution evidence.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "ids": {"type": "array", "items": id_schema},
                    "fix_commit": str_schema,
                    "evidence": {"type": "array", "items": str_schema},
                    "test": str_schema,
                    "changed": {"type": "array", "items": str_schema},
                    "verdict": str_schema,
                },
                "required": ["evidence", "test", "reviewer"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_verify",
            "description": "Record a verdict for one ticket and its observed resolution cycle.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "ids": {"type": "array", "items": id_schema},
                    "status": verification_status_schema,
                    "verified_commit": str_schema,
                    "criteria": {"type": "array", "items": str_schema},
                    "evidence": {"type": "array", "items": str_schema},
                    "test": str_schema,
                    "verdict": str_schema,
                    "reason": str_schema,
                },
                "required": ["status"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_triage_set",
            "description": "Set executable triage metadata for one ticket.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "impact": {"type": "integer", "minimum": 1, "maximum": 5},
                    "effort": {"type": "integer", "minimum": 1, "maximum": 5},
                    "p_level": {"type": "string", "enum": ["P0", "P1", "P2", "P3"]},
                    "decision": {"type": "string", "enum": ["FIX", "DEFER", "WONTFIX", "DUPLICATE"]},
                    "phase": str_schema,
                    "fix_group": str_schema,
                },
                "required": ["id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_dependency_add",
            "description": "Add canonical dependency edges and update both sides under the audit mutation lock.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "depends_on": {"type": "array", "items": id_schema},
                    "blocks": {"type": "array", "items": id_schema},
                },
                "required": ["id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_dependency_remove",
            "description": "Remove canonical dependency edges and update both sides under the audit mutation lock.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    **root_prop,
                    "id": id_schema,
                    "depends_on": {"type": "array", "items": id_schema},
                    "blocks": {"type": "array", "items": id_schema},
                },
                "required": ["id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "audit_export",
            "description": "Export canonical ticket records as JSON.",
            "inputSchema": {"type": "object", "properties": {**root_prop}, "additionalProperties": False},
        },
    ]
    for name, description, required, fields in [
        ("target", "Identify current project inputs", [], {"scope": str_schema, "generated": str_schema}),
        (
            "amend",
            "Complete a discovery draft using a JSON field patch",
            ["id", "ticket_hash", "patch"],
            {"id": id_schema, "ticket_hash": str_schema, "patch": str_schema, "open": {"type": "boolean"}},
        ),
        (
            "resume",
            "Resume the interrupted stage",
            ["id", "expected_hash", "reason", "actor"],
            {
                "id": id_schema,
                "expected_hash": str_schema,
                "replan": {"type": "boolean"},
                "reason": str_schema,
                "actor": {"enum": ["audit-resolution", "audit-verification"]},
            },
        ),
        (
            "intake",
            "Preview or apply findings encoded as a JSON array",
            ["findings"],
            {"findings": str_schema, "apply": {"type": "boolean"}},
        ),
        (
            "dedupe",
            "Preview similarity or retire one mapped duplicate",
            [],
            {
                "source": id_schema,
                "target": id_schema,
                "mapping": str_schema,
                "reason": str_schema,
                "apply": {"type": "boolean"},
            },
        ),
    ]:
        definitions.append(
            {
                "name": "audit_" + name,
                "description": description,
                "inputSchema": {
                    "type": "object",
                    "properties": {**root_prop, **fields},
                    "required": required,
                    "additionalProperties": False,
                },
            }
        )
    schemas = {d["name"]: d["inputSchema"] for d in definitions}
    for name, keys in EXTRA_FIELDS.items():
        schemas[name]["properties"].update({key: str_schema for key in keys})
    schemas["audit_triage_set"]["properties"]["p_level"]["enum"].append("auto")
    schemas["audit_triage_set"]["properties"]["decision"]["enum"].append("PENDING")
    schemas["audit_next"]["properties"]["reassess"] = {"type": "boolean"}
    for tool in definitions:
        schema = tool["inputSchema"]
        if "ids" in schema["properties"]:
            schema["oneOf"] = [{"required": ["id"]}, {"required": ["ids"]}]
            schema["properties"]["ids"]["minItems"] = 1
        schema.setdefault("required", []).append("root")
    return definitions


def _ids(args: dict[str, Any]) -> list[str]:
    if ("id" in args) == ("ids" in args):
        raise ValueError("specify exactly one of id or ids")
    return arr(args["ids"] if "ids" in args else args["id"])


def _validate_value(value: Any, schema: dict[str, Any], path: str) -> None:
    expected = schema.get("type")
    matches = {
        "object": isinstance(value, dict), "array": isinstance(value, list),
        "string": isinstance(value, str), "boolean": isinstance(value, bool),
        "integer": isinstance(value, int) and not isinstance(value, bool),
    }
    if expected and not matches.get(expected, False):
        raise ValueError(f"{path} must be {expected}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} must be one of {schema['enum']}")
    if expected == "string":
        if len(value) < schema.get("minLength", 0):
            raise ValueError(f"{path} must not be empty")
        if "pattern" in schema and re.fullmatch(schema["pattern"], value) is None:
            raise ValueError(f"{path} does not match {schema['pattern']}")
    elif expected == "integer":
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{path} must be >= {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{path} must be <= {schema['maximum']}")
    elif expected == "array":
        if len(value) < schema.get("minItems", 0):
            raise ValueError(f"{path} must not be empty")
        for index, item in enumerate(value):
            _validate_value(item, schema["items"], f"{path}[{index}]")
    elif expected == "object":
        missing = [key for key in schema.get("required", []) if key not in value]
        if missing:
            raise ValueError(f"{path} missing required fields: {', '.join(missing)}")
        properties = schema.get("properties", {})
        unexpected = set(value) - set(properties)
        if schema.get("additionalProperties") is False and unexpected:
            raise ValueError(f"{path} unknown fields: {', '.join(sorted(unexpected))}")
        if "oneOf" in schema:
            count = sum(all(key in value for key in choice.get("required", [])) for choice in schema["oneOf"])
            if count != 1:
                raise ValueError("specify exactly one of id or ids")
        for key, item in value.items():
            if key in properties:
                _validate_value(item, properties[key], f"{path}.{key}")


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        definition = next((tool for tool in tools() if tool["name"] == name), None)
        if definition is None:
            raise ValueError(f"unknown tool: {name}")
        _validate_value(args, definition["inputSchema"], "arguments")
        default_root(args)
    except ValueError as exc:
        return tool_result({"ok": False, "error": str(exc)}, is_error=True)
    extra = []
    for field in EXTRA_FIELDS.get(name, ()):
        optional_arg(extra, "--" + field.replace("_", "-"), args.get(field))
    operation = name.removeprefix("audit_")
    if operation in {"target", "amend", "resume", "intake", "dedupe"}:
        cmd = [operation]
        if "id" in args:
            cmd.append(args["id"])
        if operation in {"amend", "dedupe"}:
            cmd.extend(["--as", "audit-discovery" if operation == "amend" else "audit-verification"])
        for key, value in args.items():
            if key in {"root", "id"}:
                continue
            flag = "--" + ("as" if key == "actor" else key.replace("_", "-"))
            if isinstance(value, bool):
                if value:
                    cmd.append(flag)
            else:
                optional_arg(cmd, flag, value)
        return audit_tool_result(run_audit(args, *cmd, json_mode=False))
    if name == "audit_init":
        return audit_tool_result(run_audit(args, "init"))
    if name == "audit_doctor":
        return audit_tool_result(run_doctor(args, fix=bool(args.get("fix"))))
    if name == "audit_summary":
        return audit_tool_result(run_audit(args, "summary", *extra))
    if name == "audit_next":
        cmd = ["next", "--for", str(args.get("for_role") or "resolution")]
        if args.get("reassess"):
            cmd.append("--reassess")
        optional_arg(cmd, "--category", args.get("category"))
        optional_arg(cmd, "--severity", args.get("severity"))
        return audit_tool_result(run_audit(args, *cmd, *extra))
    if name == "audit_show":
        ids = _ids(args)
        if not ids:
            return tool_result({"ok": False, "error": "id or ids is required"}, is_error=True)
        return audit_tool_result(run_audit(args, "show", *ids, *extra))
    if name == "audit_create":
        init_result = run_audit(args, "init")
        if not init_result.get("ok"):
            return audit_tool_result({"ok": False, "stage": "init", "init": init_result})
        cmd = ["create", args["category"]]
        optional_arg(cmd, "--title", args["title"])
        optional_arg(cmd, "--severity", args["severity"])
        optional_arg(cmd, "--module", args.get("module"))
        optional_arg(cmd, "--lines", args.get("lines"))
        optional_arg(cmd, "--source", args.get("source"))
        repeated_arg(cmd, "--depends-on", args.get("depends_on"))
        repeated_arg(cmd, "--blocks", args.get("blocks"))
        optional_arg(cmd, "--description", args.get("description"))
        optional_arg(cmd, "--expected", args.get("expected"))
        optional_arg(cmd, "--actual", args.get("actual"))
        repeated_arg(cmd, "--evidence", args.get("evidence"))
        optional_arg(cmd, "--recommendation", args.get("recommendation"))
        repeated_arg(cmd, "--acceptance-criterion", args.get("acceptance_criteria"))
        optional_arg(cmd, "--suggested-verification", args.get("suggested_verification"))
        if args.get("open"):
            cmd.append("--open")
        create_result = run_audit(args, *cmd, *extra)
        return audit_tool_result({
            "ok": bool(init_result.get("ok")) and bool(create_result.get("ok")),
            "root": create_result.get("root") or init_result.get("root"),
            "initialized": init_result,
            "created": create_result,
        })
    if name == "audit_open":
        ids = _ids(args)
        if not ids:
            return tool_result({"ok": False, "error": "id or ids is required"}, is_error=True)
        cmd = ["open", *ids, "--as", "audit-discovery"]
        optional_arg(cmd, "--verdict", args.get("verdict"))
        return audit_tool_result(run_audit(args, *cmd, *extra))
    if name == "audit_resolve":
        ids = _ids(args)
        if not ids:
            return tool_result({"ok": False, "error": "id or ids is required"}, is_error=True)
        cmd = ["resolve", *ids, "--as", "audit-resolution"]
        optional_arg(cmd, "--fix-commit", args.get("fix_commit"))
        optional_arg(cmd, "--test", args["test"])
        repeated_arg(cmd, "--evidence", args.get("evidence"))
        repeated_arg(cmd, "--changed", args.get("changed"))
        optional_arg(cmd, "--verdict", args.get("verdict"))
        return audit_tool_result(run_audit(args, *cmd, *extra))
    if name == "audit_verify":
        ids = _ids(args)
        if not ids:
            return tool_result({"ok": False, "error": "id or ids is required"}, is_error=True)
        cmd = ["verify", *ids, "--as", "audit-verification"]
        optional_arg(cmd, "--status", args["status"])
        optional_arg(cmd, "--verified-commit", args.get("verified_commit"))
        repeated_arg(cmd, "--criterion", args.get("criteria"))
        repeated_arg(cmd, "--evidence", args.get("evidence"))
        optional_arg(cmd, "--test", args.get("test"))
        optional_arg(cmd, "--verdict", args.get("verdict"))
        optional_arg(cmd, "--reason", args.get("reason"))
        return audit_tool_result(run_audit(args, *cmd, *extra))
    if name == "audit_triage_set":
        cmd = ["triage", "set", str(args["id"])]
        optional_arg(cmd, "--impact", args.get("impact"))
        optional_arg(cmd, "--effort", args.get("effort"))
        optional_arg(cmd, "--p-level", args.get("p_level"))
        optional_arg(cmd, "--decision", args.get("decision"))
        optional_arg(cmd, "--phase", args.get("phase"))
        optional_arg(cmd, "--fix-group", args.get("fix_group"))
        return audit_tool_result(run_audit(args, *cmd, *extra, json_mode=False))
    if name in {"audit_dependency_add", "audit_dependency_remove"}:
        action = "add" if name.endswith("_add") else "remove"
        cmd = ["deps", action, str(args["id"])]
        repeated_arg(cmd, "--depends-on", args.get("depends_on"))
        repeated_arg(cmd, "--blocks", args.get("blocks"))
        return audit_tool_result(run_audit(args, *cmd, *extra, json_mode=False))
    if name == "audit_export":
        return audit_tool_result(run_audit(args, "export", *extra))
    return tool_result({"ok": False, "error": f"unknown tool: {name}"}, is_error=True)


def handle(msg: Any) -> None:
    global _NEGOTIATED_VERSION
    if (
        not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0"
        or not isinstance(msg.get("method"), str)
        or ("id" in msg and (isinstance(msg["id"], bool) or not isinstance(msg["id"], (str, int))))
    ):
        respond(None, error={"code": -32600, "message": "Invalid JSON-RPC request"}, force=True)
        return
    msg_id = msg.get("id")
    method = msg["method"]
    if msg_id is None:  # Notifications never execute request-only tool methods.
        return
    params = msg.get("params", {})
    if not isinstance(params, dict):
        respond(msg_id, error={"code": -32602, "message": "params must be an object"})
        return
    try:
        if method == "initialize":
            client_version = params.get("protocolVersion")
            if not isinstance(client_version, str):
                respond(msg_id, error={"code": -32602, "message": "protocolVersion must be a string"})
                return
            _NEGOTIATED_VERSION = client_version if client_version in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
            respond(msg_id, {
                "protocolVersion": _NEGOTIATED_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": server_version()},
            })
        elif method == "tools/list":
            respond(msg_id, {"tools": tools()})
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in {tool["name"] for tool in tools()}:
                respond(msg_id, error={"code": -32602, "message": f"Unknown tool: {name}"})
                return
            args = params.get("arguments", {})
            if not isinstance(args, dict):
                respond(msg_id, error={"code": -32602, "message": "arguments must be an object"})
                return
            respond(msg_id, call_tool(name, args))
        elif method == "ping":
            respond(msg_id, {})
        elif method in {"resources/list", "prompts/list"}:
            key = "resources" if method == "resources/list" else "prompts"
            respond(msg_id, {key: []})
        else:
            respond(msg_id, error={"code": -32601, "message": f"Method not found: {method}"})
    except Exception as exc:  # Protocol boundary: do not terminate the stdio server.
        respond(msg_id, error={"code": -32603, "message": str(exc)})


def main() -> None:
    global _BATCH_RESPONSES
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            respond(None, error={"code": -32700, "message": str(exc)}, force=True)
            continue
        if isinstance(msg, list):
            if _NEGOTIATED_VERSION != "2025-03-26" or not msg:
                respond(None, error={"code": -32600, "message": "Batch requests are not supported by this protocol version"}, force=True)
                continue
            _BATCH_RESPONSES = []
            try:
                for item in msg:
                    handle(item)
                if _BATCH_RESPONSES:
                    print(json.dumps(_BATCH_RESPONSES, separators=(",", ":")), flush=True)
            finally:
                _BATCH_RESPONSES = None
        else:
            handle(msg)


if __name__ == "__main__":
    main()
