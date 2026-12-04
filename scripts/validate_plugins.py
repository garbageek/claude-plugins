"""Validate this repository's single Claude/Codex plugin and its local wiring."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    require(path.is_file(), f"{path}: missing JSON file")
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict), f"{path}: expected a JSON object")
    return value


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
    require(match is not None, f"{path}: missing YAML frontmatter")
    value = yaml.safe_load(match[1])
    require(isinstance(value, dict) and value, f"{path}: empty frontmatter")
    return value


def local_path(path, *, base=ROOT):
    require(isinstance(path, str) and path, f"Invalid local path: {path!r}")
    target = (base / path).resolve()
    require(target.is_relative_to(ROOT), f"Package path escapes the root: {path}")
    require(target.exists(), f"Missing package path: {path}")
    return target


def validate_manifests():
    claude = read_json(ROOT / ".claude-plugin/plugin.json")
    codex = read_json(ROOT / ".codex-plugin/plugin.json")
    require(not (ROOT / "plugin.json").exists(),
            "This toolkit uses the native Codex manifest for its shared skills and MCP configuration")
    require(not (ROOT / "plugins").exists(), "Remove obsolete nested plugin products")
    for key in ("name", "version", "description"):
        require(isinstance(claude.get(key), str) and claude[key], f"Missing Claude {key}")
        require(codex.get(key) == claude[key], f"Claude/Codex {key} mismatch")
    name = claude["name"]
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name), "Plugin name must be kebab-case")
    require(local_path(codex.get("skills")) == ROOT / "skills", "Codex must load the common skills")
    require("hooks" not in codex, "The Codex manifest must not register bundled hooks")
    require("mcpServers" not in claude and "mcpServers" not in codex,
            "Do not auto-register MCP servers in plugin manifests")
    require("hooks" not in claude, "Do not auto-register Claude hooks")
    interface = codex.get("interface", {})
    require(interface.get("category") == "Developer Tools", "Missing/incorrect Codex category")
    # The public directory applies stricter listing limits than ZIP upload.
    for key, max_length, multiline in (
        ("displayName", 30, False),
        ("shortDescription", 30, False),
        ("longDescription", 4000, True),
        ("developerName", 80, False),
    ):
        value = interface.get(key)
        require(isinstance(value, str) and value.strip() and len(value) <= max_length,
                f"Invalid public listing {key} (max {max_length} characters)")
        require("\r" not in value and (multiline or "\n" not in value),
                f"Public listing {key} must be single-line or LF-only text")
    capabilities = interface.get("capabilities")
    require(isinstance(capabilities, list) and len(capabilities) <= 20,
            "Public listing capabilities must be a list of at most 20 labels")
    require(all(isinstance(c, str) and c.strip() and len(c) <= 120 and "\n" not in c
                and "\r" not in c for c in capabilities),
            "Invalid public listing capability label")
    prompts = interface.get("defaultPrompt", [])
    require(isinstance(prompts, list) and 1 <= len(prompts) <= 3, "Use one to three Codex default prompts")
    require(all(isinstance(p, str) and 0 < len(p) <= 128 for p in prompts), "Invalid Codex default prompt")
    normalized_prompts = [" ".join(p.split()) for p in prompts]
    require(all(p and "\n" not in p and "\r" not in p for p in prompts),
            "Codex default prompts must be nonempty and single-line")
    require(len(set(normalized_prompts)) == len(prompts),
            "Codex default prompts must be unique after whitespace normalization")
    for key in ("logo", "composerIcon"):
        if key in interface:
            require(local_path(interface[key]).is_file(), f"Missing {key}")
    return name, claude, codex


def validate_marketplaces(name, codex):
    for relative in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
        catalog = read_json(ROOT / relative)
        entries = catalog.get("plugins")
        require(catalog.get("name") == "artur-plugins", f"{relative}: marketplace identity changed")
        require(isinstance(entries, list) and len(entries) == 1, f"{relative}: expected exactly one plugin")
        entry = entries[0]
        require(entry.get("name") == name, f"{relative}: plugin name mismatch")
        source = entry.get("source")
        if relative.startswith(".agents/"):
            require(isinstance(source, dict) and source.get("source") == "local", "Expected local Codex source")
            source = source.get("path")
            require(entry.get("category") == codex["interface"]["category"], "Marketplace category mismatch")
            policy = entry.get("policy", {})
            require(policy.get("installation") in {"AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"}, "Invalid installation policy")
            require(policy.get("authentication") in {"ON_INSTALL", "ON_FIRST_USE"}, "Invalid authentication policy")
        require(source == "./" and local_path(source) == ROOT, f"{relative}: plugin must be the repository root")
        require("version" not in entry and "version" not in catalog.get("metadata", {}),
                f"{relative}: do not duplicate release versions in catalog metadata")
    print("Marketplaces: one shared root plugin in each catalog")


def validate_skills(name):
    directories = sorted(path for path in (ROOT / "skills").iterdir()
                         if path.is_dir() and not path.name.startswith("."))
    require(directories, "Missing skills")
    skills = []
    for directory in directories:
        path = directory / "SKILL.md"
        require(path.is_file(), f"{directory}: skill directory has no SKILL.md")
        skills.append(path)
    names = set()
    for path in skills:
        meta = frontmatter(path)
        skill_name = meta.get("name")
        require(skill_name == path.parent.name, f"{path}: directory/name mismatch")
        require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill_name), f"{path}: invalid skill name")
        require(skill_name not in names, f"Duplicate skill: {skill_name}")
        names.add(skill_name)
        desc = meta.get("description")
        require(isinstance(desc, str) and 0 < len(desc) <= 1024, f"{path}: invalid description")
        require(len(f"{name}:{skill_name}") <= 64, f"{path}: namespaced identity exceeds repository limit")
    # This toolkit's promised plugin lifecycle, not a platform requirement.
    required = {"create-plugin", "inspect-plugin", "update-plugin", "install-agent-plugins"}
    missing = required - names
    require(not missing, f"Missing plugin lifecycle skills: {', '.join(sorted(missing))}")
    for path in (ROOT / "agents").glob("*.md"):
        meta = frontmatter(path)
        for skill in meta.get("skills", []):
            require(skill in names, f"{path}: references an absent skill {skill}")
    require(not (ROOT / "commands").exists(), "Init/status/next are shared skills, not duplicate commands")
    for path in (ROOT / "skills").glob("*/agents/openai.yaml"):
        meta = yaml.safe_load(path.read_text(encoding="utf-8"))
        require(isinstance(meta, dict), f"{path}: expected interface metadata")
        require("products" not in meta.get("policy", {}), f"{path}: product filtering is not used in this toolkit")
        for key in ("icon_small", "icon_large"):
            value = meta.get("interface", {}).get(key)
            if value:
                require(local_path(value, base=path.parent.parent).is_file(), f"{path}: missing {key}")
    print(f"Skills: {len(names)} unique shared entry points; agent references valid")


def validate_files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in {".git", "__pycache__"} for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        if path.suffix in {".yaml", ".yml"}:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        if path.suffix != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        for link in re.findall(r'\[[^\]]*\]\(([^\s)]+)(?:\s+"[^"]*")?\)', text):
            parsed = urlsplit(link)
            if parsed.scheme or link.startswith(("#", "/")) or not parsed.path:
                continue
            local_path(unquote(parsed.path), base=path.parent)
    print("Package JSON/YAML and local Markdown links: valid")


def validate_audit_mcp():
    require(not (ROOT / "hooks").exists(), "Bundled hooks must be removed")
    require(not (ROOT / ".mcp.json").exists(),
            "Root .mcp.json would automatically register a Claude MCP connector")
    require(not (ROOT / "mcp.json").exists(),
            "Root mcp.json would automatically register a portable MCP connector")
    codex = read_json(ROOT / "mcp/codex.json")
    servers = codex.get("mcpServers", {})
    require(set(servers) == {"audit-workflow"}, "Optional Codex adapter must keep audit-workflow")
    server = servers["audit-workflow"]
    require(server.get("command") == "python3", "Codex: expected Python launcher")
    require(server.get("cwd") == ".", "Codex: expected relative plugin cwd")
    require(server.get("args") == ["mcp/audit_mcp_server.py"],
            "Codex: expected plugin-relative MCP path")
    env = server.get("env", {})
    require(env.get("AUDIT_REQUIRE_EXPLICIT_ROOT") == "1" and "AUDIT_PROJECT_DIR" not in env,
            "Codex: explicit project root must be required")
    require("AUDIT_PLUGIN_ROOT" not in env,
            "Codex: do not use unexpanded PLUGIN_ROOT in native MCP env")
    for relative in ("scripts/audit.py", "scripts/scatter_scan.py", "mcp/audit_mcp_server.py"):
        local_path(relative)
    print("Audit: CLI on request; no bundled hooks or auto-registered MCP server")



# The native tree and the hosted resource projection deliberately have different
# boundaries. These helpers describe the latter without weakening native checks.
HOSTED_DIRECTORIES = ("skills", "references", "docs", "agents", "scripts", "mcp", "assets")
HOSTED_FILES = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
                "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md")
SOURCE_ONLY = {".git", ".gitignore", ".github", ".agents", ".claude-plugin",
               ".codex-plugin", "dist", "build", ".venv", "venv", ".cache",
               ".pytest_cache", ".mypy_cache", ".ruff_cache", ".DS_Store", "__pycache__"}
CACHE_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".DS_Store"}
SHARED_RESOURCES = {
    "references/delivery-contract.md": "delivery-contract.md",
    "references/plugin-authoring.md": "plugin-authoring.md",
    "references/repo-instructions.md": "repo-instructions.md",
    "docs/audit/CONTRACT.md": "audit/CONTRACT.md",
    "docs/audit/references/resolution-proof.md": "audit/references/resolution-proof.md",
    "docs/audit/references/runtime-diagnosis-patterns.md": "audit/references/runtime-diagnosis-patterns.md",
    "skills/design-prompts/references/standing-instructions.md": "standing-instructions.md",
    "THIRD_PARTY_NOTICES.md": "THIRD_PARTY_NOTICES.md",
}
AUDIT_SKILLS = {"audit-discovery", "audit-init", "audit-next", "audit-resolution",
                "audit-status", "audit-triage", "audit-verification", "deep-review"}
EVALUATION_ROLES = {"grader", "analyzer", "comparator"}
LINK = re.compile(r"(?P<image>!?)\[(?P<label>[^\]\n]+)\]\((?P<url>[^\s)]+)(?P<title>\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(?P<ticks>`+).*?(?P=ticks)")
NAMED_ROUTE = re.compile(r"load the installed `([a-z0-9-]+)` skill by name")


def source_inventory(root):
    """Retained canonical files, including newly added files in known components."""
    root = root.resolve()
    allowed = set(HOSTED_DIRECTORIES) | {p for p in HOSTED_FILES if "/" not in p}
    for path in root.iterdir():
        require(path.name in allowed or path.name in SOURCE_ONLY,
                f"Unclassified package root entry: {path.name}")
    for directory, known in ((".claude-plugin", {"plugin.json", "marketplace.json"}),
                             (".codex-plugin", {"plugin.json"})):
        for path in (root / directory).iterdir():
            require(path.name in known, f"Unclassified manifest component: {path}")
    inventory = set()
    for relative in HOSTED_FILES:
        path = root / relative
        require(path.is_file() and not path.is_symlink(), f"Missing or linked package file: {relative}")
        inventory.add(Path(relative))
    for directory in HOSTED_DIRECTORIES:
        base = root / directory
        require(base.is_dir() and not base.is_symlink(), f"Missing or linked package directory: {directory}")
        for current, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in CACHE_NAMES)
            for name in dirs + sorted(files):
                path = Path(current) / name
                if name in CACHE_NAMES or path.suffix in {".pyc", ".pyo"}:
                    continue
                require(not path.is_symlink(), f"Package symlink is not portable: {path.relative_to(root)}")
                if path.is_file():
                    inventory.add(path.relative_to(root))
    return inventory


def skill_names(root):
    names = set()
    entries = list((root / "skills").glob("*/SKILL.md"))
    for path in entries:
        name = frontmatter(path).get("name")
        require(name == path.parent.name and name not in names, f"Invalid skill identity: {path}")
        names.add(name)
    require(bool(names), "Missing hosted skills")
    require(set((root / "skills").rglob("SKILL.md")) == set(entries),
            "Unexpected nested skill entry point")
    return names


def portable_manifest(codex):
    result = {key: codex[key] for key in
              ("name", "version", "description", "author", "repository", "keywords")}
    result["$schema"] = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    result["extensions"] = {"com.openai": {"interface": codex["interface"]}}
    return result


def prose_lines(text):
    """Yield original offsets for prose, excluding fenced examples."""
    offset = 0
    fence = None
    for line in text.splitlines(keepends=True):
        marker = FENCE.match(line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not line[marker.end():].strip():
                fence = None
        elif fence is None:
            yield offset, line
        offset += len(line)


def markdown_links(text):
    for offset, line in prose_lines(text):
        code = [m.span() for m in INLINE_CODE.finditer(line)]
        for match in LINK.finditer(line):
            if not any(start <= match.start() < end for start, end in code):
                yield offset + match.start(), offset + match.end(), match


def local_resource(root, origin, url):
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc or url.startswith("/") or not parsed.path:
        return None
    target = (root / origin.parent / unquote(parsed.path)).resolve()
    require(target.is_relative_to(root) and target.is_file(),
            f"{origin}: missing or escaping resource {url}")
    return target.relative_to(root)


def skill_entry(target):
    parts = target.parts
    if len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md":
        return parts[1]
    return None


def projected_destination(skill, target):
    owner = Path("skills") / skill
    if target.is_relative_to(owner):
        relative = target.relative_to(owner)
        if relative.parts[0] == "agents":
            require(skill == "create-skill" and relative.suffix == ".md"
                    and relative.stem in EVALUATION_ROLES and len(relative.parts) == 2,
                    f"{owner}: resource hidden by hosted agents directory: {target}")
            return owner / "references/evaluation-agents" / relative.name
        return target
    mapped = SHARED_RESOURCES.get(target.as_posix())
    require(mapped is not None, f"{owner}: unclassified cross-skill resource {target}")
    return owner / "references/shared" / mapped


def resource_projection(root, inventory, skill):
    """Finite Markdown closure, indexed by canonical path (including R/S cycles)."""
    owner = Path("skills") / skill
    initial = sorted(p for p in inventory if p.is_relative_to(owner) and p.suffix == ".md")
    pending = list(initial)
    mapping = {}
    used = {}
    routes = set()
    while pending:
        origin = pending.pop()
        if origin in mapping:
            continue
        dest = projected_destination(skill, origin)
        require(dest not in used or used[dest] == origin,
                f"{skill}: resource destination collision: {origin} / {used.get(dest)} -> {dest}")
        require(dest == origin or dest not in inventory,
                f"{skill}: generated resource collides with retained file {dest}")
        mapping[origin] = dest
        used[dest] = origin
        content = (root / origin).read_text(encoding="utf-8")
        for _, _, match in markdown_links(content):
            target = local_resource(root, origin, match["url"])
            if target is None:
                continue
            require(target in inventory, f"{origin}: resource is not retained: {target}")
            sibling = skill_entry(target)
            if sibling and sibling != skill:
                require(not match["image"], f"{origin}: skill entry used as an image")
                routes.add(sibling)
                continue
            resolved = projected_destination(skill, target)
            if target.suffix == ".md":
                pending.append(target)
            else:
                require(resolved == target, f"{origin}: unclassified non-Markdown projection: {target}")
    return mapping, routes


def runtime_projection(skill):
    if skill in AUDIT_SKILLS:
        script = Path("scripts/audit.py")
    elif skill == "feature-scattering":
        script = Path("scripts/scatter_scan.py")
    else:
        return {}
    return {script: Path("skills") / skill / script}


def heading_anchors(text):
    seen = {}
    anchors = set()
    for _, line in prose_lines(text):
        match = re.match(r"^[ \t]{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            slug = re.sub(r"[^\w\s-]", "", match[1].lower())
            slug = re.sub(r"\s+", "-", slug.strip())
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            anchors.add(slug if not count else f"{slug}-{count}")
    return anchors


def validate_fragment(root, origin, target, fragment):
    if fragment and target.suffix == ".md":
        require(unquote(fragment) in heading_anchors((root / target).read_text(encoding="utf-8")),
                f"{origin}: missing heading {target}#{fragment}")


def validate_chatgpt_package(staging_root, source_root=ROOT):
    """Check the effective staged release, not just the native repository."""
    root, source = staging_root.resolve(), source_root.resolve()
    inventory = source_inventory(source)
    names = skill_names(source)
    require(skill_names(root) == names, "Hosted skill inventory differs from native source")
    claude = read_json(root / ".claude-plugin/plugin.json")
    codex = read_json(root / ".codex-plugin/plugin.json")
    portable = read_json(root / "plugin.json")
    require(portable == portable_manifest(codex), "Portable manifest differs from native metadata")
    for key in ("name", "version", "description"):
        require(claude[key] == codex[key] == portable[key], f"Hosted manifest {key} mismatch")
    require(all("hooks" not in m and "mcpServers" not in m for m in (claude, codex, portable)),
            "Hosted manifests must not auto-register hooks or MCP")
    require(not any((root / p).exists() for p in ("hooks", ".mcp.json", "mcp.json")),
            "Hosted package must not auto-register hooks or MCP")
    expected = inventory | {Path("plugin.json")}
    transformed = set()
    copies = {}
    for skill in sorted(names):
        owner = Path("skills") / skill
        mapping, routes = resource_projection(source, inventory, skill)
        require(routes <= names, f"{skill}: unknown named route: {routes - names}")
        expected.update(mapping.values())
        transformed.update(mapping.values())
        for origin, destination in runtime_projection(skill).items():
            require(destination not in inventory, f"{skill}: runtime copy collision {destination}")
            expected.add(destination)
            copies[destination] = origin
        for origin, destination in mapping.items():
            path = root / destination
            require(path.is_file(), f"{skill}: missing projected resource {destination} (from {origin})")
            content = path.read_text(encoding="utf-8")
            original = (source / origin).read_text(encoding="utf-8")
            if origin.name == "SKILL.md":
                require(frontmatter(path) == frontmatter(source / origin),
                        f"{skill}: skill frontmatter changed")
            if skill == "create-skill" and origin.parts[-2] == "agents":
                require(path.read_bytes() == (source / origin).read_bytes(),
                        f"{skill}: changed grading role {origin}")
            found_links = set()
            for _, _, match in markdown_links(content):
                target = local_resource(root, destination, match["url"])
                if target is None:
                    continue
                require(target.is_relative_to(owner),
                        f"{destination}: resource escapes owning skill: {match['url']}")
                require(target.relative_to(owner).parts[0] != "agents",
                        f"{destination}: hidden hosted resource {target}")
                fragment = urlsplit(match["url"]).fragment
                validate_fragment(root, destination, target, fragment)
                found_links.add((target, fragment))
            # Verify original instructional dependencies survived transformation,
            # not merely that the remaining output links happen to be valid.
            for _, _, match in markdown_links(original):
                url = match["url"]
                target = local_resource(source, origin, url)
                if target is None:
                    continue
                fragment = urlsplit(url).fragment
                sibling = skill_entry(target)
                if sibling and sibling != skill:
                    marker = f"load the installed `{sibling}` skill by name"
                    if fragment:
                        marker += f"; read section `{fragment}`"
                    require(marker in content, f"{destination}: missing named route {sibling}")
                    validate_fragment(source, origin, target, fragment)
                    continue
                projected = projected_destination(skill, target)
                require((projected, fragment) in found_links,
                        f"{destination}: missing localized link to {projected}#{fragment}")
            require(set(NAMED_ROUTE.findall(content)) <= names,
                    f"{destination}: unknown installed-skill route")
            if skill == "architect" and origin.name == "SKILL.md":
                require("../recover/SKILL.md" not in content, f"{destination}: stale recover path")
            if origin.name == "SKILL.md" and skill in AUDIT_SKILLS | {"feature-scattering"}:
                require("AUDIT_PLUGIN_ROOT" not in content, f"{destination}: stale native runtime setup")
                variable = "SCATTER_CLI" if skill == "feature-scattering" else "AUDIT_CLI"
                require(variable in content, f"{destination}: missing hosted {variable} setup")
    actual = {p.relative_to(root) for p in root.rglob("*") if p.is_file()}
    require(actual == expected,
            f"Hosted inventory mismatch: missing={sorted(map(str, expected - actual))}, "
            f"extra={sorted(map(str, actual - expected))}")
    for path in expected - transformed - {Path("plugin.json")}:
        origin = copies.get(path, path)
        require((root / path).read_bytes() == (source / origin).read_bytes(),
                f"{path}: retained resource or runtime differs from {origin}")
    for path in sorted(actual):
        if path.suffix == ".json":
            json.loads((root / path).read_text(encoding="utf-8"))
        elif path.suffix in {".yaml", ".yml"}:
            yaml.safe_load((root / path).read_text(encoding="utf-8"))
    print(f"ChatGPT: {len(names)} skills, {len(actual)} retained/projected files; resource closure valid")


def main():
    name, claude, codex = validate_manifests()
    validate_marketplaces(name, codex)
    validate_skills(name)
    validate_files()
    validate_audit_mcp()
    print(f"{name}: package valid")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, yaml.YAMLError) as exc:
        print(f"validation error: {exc}", file=sys.stderr)
        raise SystemExit(1)
