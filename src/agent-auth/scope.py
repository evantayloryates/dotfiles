"""Create internal Taylor skill extensions on demand, outside project checkouts."""

import argparse
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path

AUTH = "taylor-agent-auth"
HOSTS = ("claude", "codex", "cursor")
FAMILIES = (
    "codebot",
    "code-review",
    "computer-use",
    "fleet-manage",
    "graphql",
    "local-fleet",
    "notion-ingest",
    "notion-update",
    "present-changes",
    "respawn-session",
    "suggestion-triage",
)
ALIASES = {
    "kudos-fit/kickoff": "kickoff",
    "evantayloryates/dotfiles": "dotfiles",
    "evantayloryates/yates.live": "yates-live",
    "getrembrand/r1": "r1",
}
ROOT = Path(__file__).resolve().parent


def project_id(project=None, workspace=None):
    if bool(project) == bool(workspace):
        raise ValueError("Choose one verified project or workspace")
    if workspace:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", workspace):
            raise ValueError("Use a lowercase, hyphen-separated workspace name")
        return workspace, workspace
    target = project.lower().removesuffix(".git")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9_.-]*", target):
        raise ValueError("Use an owner/repo pair without credentials or URL")
    # Different owners, punctuation and long repo names must not share a child.
    slug = re.sub("[^a-z0-9]+", "-", target)[:28].strip("-")
    return ALIASES.get(
        target, slug + "-" + hashlib.sha256(target.encode()).hexdigest()[:8]
    ), target


def host_root(home, host):
    return home / ("." + host) / "skills"


def hide_child(home, name):
    """Append only the missing internal picker entry. Keep the managed TOML symlink."""
    config = home / ".codex/config.toml"
    path = str(host_root(home, "codex") / name / "SKILL.md")
    config.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if config.is_symlink() and not config.exists():
        raise ValueError("Codex configuration link is broken")
    with config.open("a+", encoding="utf8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        data = f.read()
        # Works with macOS Python 3.9, which predates tomllib. Never rewrite
        # existing registrations or derive a new config from a regex parse.
        if path in data:
            sections = re.split(r"(?m)^\s*\[", data)
            matching = [section for section in sections if path in section]
            if (
                len(matching) != 1
                or not matching[0].startswith("[skills.config]]")
                or not re.search(
                    r"(?m)^\s*enabled\s*=\s*false\s*(?:#.*)?$", matching[0]
                )
            ):
                raise ValueError("Existing Codex child registration requires review")
            return
        f.write(
            "\n[[skills.config]]\npath = " + json.dumps(path) + "\nenabled = false\n"
        )


def check_links(home, name, source, hosts):
    for host in hosts:
        dest = host_root(home, host) / name
        if dest.resolve() != source.resolve() and (dest.exists() or dest.is_symlink()):
            raise ValueError("Conflicting local extension at " + str(dest))


def link(home, name, source, hosts):
    check_links(home, name, source, hosts)
    for host in hosts:
        dest = host_root(home, host) / name
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if dest.resolve() == source.resolve():
            continue
        dest.symlink_to(source, target_is_directory=True)


def ensure(home, skill=AUTH, project=None, workspace=None, host="claude"):
    if host not in HOSTS or skill not in [AUTH] + ["taylor-" + f for f in FAMILIES]:
        raise ValueError("Unknown skill family or host")
    slug, identity = project_id(project, workspace)
    name = skill + "-" + slug
    if len(name) > 64:
        raise ValueError("Use a shorter, stable workspace slug")
    if skill == AUTH and slug == "kickoff":
        return ROOT / "skills" / name / "SKILL.md"
    shared = skill in (AUTH, "taylor-graphql")
    hosts = HOSTS if shared else (host,)
    base = host_root(home, "claude" if shared else host)
    if not (base / skill / "SKILL.md").is_file():
        raise ValueError("Install the global skill first")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    child = base / name
    file = child / "SKILL.md"
    # Serialize creation by directory without adding a lock file to the catalog.
    fd = os.open(base, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        check_links(home, name, child, hosts)
        if file.is_file():
            marker = child / ".project"
            if marker.is_file() and marker.read_text().strip() not in (identity, slug):
                raise ValueError("Existing child belongs to another target")
        else:
            if child.exists() or child.is_symlink():
                raise ValueError(
                    "Incomplete or unmanaged skill directory at " + str(child)
                )
            child.mkdir(mode=0o700)
            (child / ".project").write_text(identity + "\n")
            (child / "memories").mkdir(mode=0o700)
            (child / "MEMORY.md").write_text(
                "# Project memory\n\nVerified project exceptions only. No secrets.\n"
            )
            (child / "RUNS.md").write_text("# Sanitized run notes\n")
            file.write_text(f"""---
name: {name}
description: Internal project extension for {skill} after resolving {identity}.
user-invocable: false
---

# {identity}

Load through {skill} and read [MEMORY.md](MEMORY.md). The parent owns the
workflow. Record only verified local exceptions here. Never store secrets.

<!-- scope:scaffold -->
Use the parent’s missing-extension fallback until required project facts
are verified against its extension contract. This scaffold grants no access,
approvals, targets, writes or defaults. Remove the marker when configured.
""")
        if "codex" in hosts:
            hide_child(home, name)
        link(home, name, child, hosts)
        return file
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", default=AUTH)
    parser.add_argument("--host", choices=HOSTS, default="claude")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--project", help="Verified GitHub owner/repo")
    target.add_argument("--workspace", help="Verified workspace slug")
    args = parser.parse_args()
    print(ensure(Path.home(), **vars(args)))


if __name__ == "__main__":
    main()
