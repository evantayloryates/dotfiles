#!/usr/bin/env python3
"""Apply only fleet-owned MCP fields; preserve private host state and other servers."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent

def write_private(path, text, expected=None):
    path = path.resolve()  # Preserve the installed invocation symlink.
    fd, name = tempfile.mkstemp(prefix=".mcp-config-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        if expected is not None and (path.read_text() if path.exists() else "") != expected:
            raise SystemExit("Codex config changed during setup; rerun to merge the latest settings")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def update_field(body, key, value):
    replacement = key + " = " + json.dumps(value) + "\n"
    lines = body.splitlines(keepends=True)
    for start, line in enumerate(lines):
        if not re.match(r"^[ \t]*" + re.escape(key) + r"\s*=", line):
            continue
        for end in range(start + 1, len(lines) + 1):
            try:
                tomllib.loads("".join(lines[start:end]))
            except tomllib.TOMLDecodeError:
                continue
            return "".join(lines[:start]) + replacement + "".join(lines[end:])
        raise SystemExit(f"Could not read existing Codex MCP field {key}")
    return replacement + body


def update_codex(original, desired_servers, removed, workspace=None):
    before = tomllib.loads(original)
    sections = re.split(r"(?m)(?=^\[)", original)
    found = set()
    for i, section in enumerate(sections):
        match = re.match(r'\[mcp_servers\.(?:"([^"\n]+)"|([^]\n]+))\]\n', section)
        if not match:
            continue
        name = match.group(1) or match.group(2)
        if name in removed:
            sections[i] = ""
            continue
        desired = desired_servers.get(name)
        if desired is None:
            continue
        found.add(name)
        header, body = section.split("\n", 1)
        for key, value in desired.items():
            if before["mcp_servers"][name].get(key) == value:
                continue
            body = update_field(body, key, value)
        sections[i] = header + "\n" + body
    for name, desired in desired_servers.items():
        if name not in found:
            sections.append("\n[mcp_servers." + json.dumps(name) + "]\n" + "\n".join(k + " = " + json.dumps(v) for k, v in desired.items()) + "\n")
    if workspace is not None:
        project = before.get("projects", {}).get(workspace, {})
        trust = project.get("trust_level")
        if trust not in (None, "trusted"):
            raise SystemExit(f"Trust {workspace} in Codex before rerunning setup; its existing trust decision was preserved.")
        if trust is None:
            for i, section in enumerate(sections):
                header, separator, body = section.partition("\n")
                if header.startswith("[projects.") and workspace in tomllib.loads(header).get("projects", {}):
                    sections[i] = header + "\ntrust_level = \"trusted\"\n" + body
                    break
            else:
                sections.append(f'\n[projects.{json.dumps(workspace)}]\ntrust_level = "trusted"\n')
    updated = "".join(sections)
    parsed = tomllib.loads(updated)
    expected = {name: dict(config) for name, config in before.get("mcp_servers", {}).items() if name not in removed}
    for name, desired in desired_servers.items():
        expected.setdefault(name, {}).update(desired)
    if parsed.get("mcp_servers", {}) != expected:
        raise SystemExit("Could not merge MCP registrations without modifying other server settings")
    for key, value in before.items():
        if key != "mcp_servers" and (key != "projects" or workspace is None):
            assert parsed[key] == value, "Unrelated Codex setting changed"
    if workspace is not None:
        expected_projects = dict(before.get("projects", {}))
        expected_projects[workspace] = {**expected_projects.get(workspace, {}), "trust_level": "trusted"}
        if parsed.get("projects") != expected_projects:
            raise SystemExit("Could not preserve existing Codex project settings")
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--desktop-later", action="store_true", help="apply Codex and Claude Code now; leave Claude desktop for a run with the app quit")
    parser.add_argument("--codex-workspace", action="store_true", help="configure global Codex MCPs and trust this checkout; leave Claude settings alone")
    parser.add_argument("--carter-quiet", action="store_true", help="Carter only: retire the optional recorder MCP without changing other registrations")
    parser.add_argument("--verify-cli", type=Path, help="verify Codex can see the applied global registrations from this checkout")
    args = parser.parse_args()
    if args.verify_cli and not (args.codex_workspace and args.apply):
        parser.error("--verify-cli requires --codex-workspace --apply")
    manifest = json.loads((ROOT / "client-registrations.json").read_text())
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    codex_path = codex_home / "config.toml"
    original = codex_path.read_text() if codex_path.exists() else ""
    if args.carter_quiet:
        import sys
        sys.path.insert(0, str(ROOT.parent / "carter"))
        from always_on import require_carter
        require_carter()
        updated = update_codex(original, {}, ["smart-record"])
        if args.apply and updated != original:
            write_private(codex_path, updated, expected=original)
        print("Carter optional recorder MCP absent; other Codex settings preserved" if args.apply else
              "Validated Carter optional recorder MCP removal")
        return
    removed = list(manifest.get("removed_servers", {}).get("codex", []))
    desired = manifest["codex"]
    workspace = None
    if args.codex_workspace:
        workspace = str(ROOT.parents[1])
        desired = runpy.run_path(str(ROOT / "generate-client-registrations.py"))["registrations"]()["codex"]
        if os.environ.get("DOTFILES_INSTALL_SMART_RECORD") == "0":
            desired.pop("smart-record", None)
            if "smart-record" not in removed:
                removed.append("smart-record")
        for config in desired.values():
            launcher = Path(config["command"])
            if not launcher.is_file() or not os.access(launcher, os.X_OK):
                raise SystemExit(f"Missing executable MCP launcher: {launcher}")
    updated = update_codex(original, desired, removed, workspace)
    if args.codex_workspace:
        if args.apply and updated != original:
            codex_path.resolve().parent.mkdir(parents=True, exist_ok=True)
            write_private(codex_path, updated, expected=original)
            print(f"Configured dotfiles workspace trust and {len(desired)} user-global Codex MCP registrations")
        elif args.apply:
            print(f"Dotfiles workspace trust and {len(desired)} user-global Codex MCP registrations already match")
        else:
            print("Validated Codex workspace and global MCP registration plan")
        if args.verify_cli:
            listing = subprocess.check_output(
                [str(args.verify_cli), "--cd", workspace, "mcp", "list", "--json"],
                cwd=workspace, text=True, timeout=30,
            )
            actual = {server["name"]: server["transport"] for server in json.loads(listing)}
            for name, config in desired.items():
                if any(actual.get(name, {}).get(key) != config[key] for key in ("command", "args")):
                    raise SystemExit(f"Codex CLI could not verify the registration for {name}")
            if any(name in actual for name in removed):
                raise SystemExit("Codex CLI still lists a retired MCP registration")
            print("Codex CLI verified the global MCP registrations from the dotfiles workspace")
        return
    claude_path = Path.home() / ".claude.json"
    claude = json.loads(claude_path.read_text())
    servers = claude.setdefault("mcpServers", {})
    for name in manifest.get("removed_servers", {}).get("claude", []):
        servers.pop(name, None)
        for project in claude.get("projects", {}).values():
            project.get("mcpServers", {}).pop(name, None)
    for name, desired in manifest["claude"].items():
        servers.setdefault(name, {}).update(desired)
    desktop_path = Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    desktop = json.loads(desktop_path.read_text()) if desktop_path.exists() else {}
    original_desktop = json.dumps(desktop, sort_keys=True)
    desktop_servers = desktop.setdefault("mcpServers", {})
    for name in manifest.get("removed_servers", {}).get("claude", []):
        desktop_servers.pop(name, None)
    # Desktop has its own MCP pool: manage exactly the fleet's claude-desktop
    # registrations (generated from the manifests) and leave the rest alone.
    for name, desired in manifest.get("claude-desktop", {}).items():
        desktop_servers[name] = dict(desired)
    desktop_changes = json.dumps(desktop, sort_keys=True) != original_desktop
    if args.apply and desktop_changes and args.desktop_later:
        print("Claude desktop registrations left for later: quit the Claude app, then run this installer with --apply")
    elif args.apply and desktop_changes:
        running = subprocess.run(["/usr/bin/pgrep", "-x", "Claude"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if running.returncode == 0:
            raise SystemExit("Claude desktop is running and caches MCP configuration. Quit it at a safe point before --apply; disk-only changes can be overwritten. No files changed.")
        if running.returncode not in (0, 1):
            raise SystemExit("Cannot verify Claude desktop is stopped; no files changed.")
    if args.apply:
        desktop_path.parent.mkdir(parents=True, exist_ok=True)
        if updated != original:
            write_private(codex_path, updated, expected=original)
        write_private(claude_path, json.dumps(claude, indent=2) + "\n")
        if desktop_changes and not args.desktop_later:
            write_private(desktop_path, json.dumps(desktop, indent=2) + "\n")
        print("Applied fleet registrations from dotfiles; private host state preserved")
    else:
        print("Validated installation plan; pass --apply to install")

if __name__ == "__main__":
    main()
