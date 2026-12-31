"""Install shared auth guidance and add a local lazy scope rule to existing families."""

import re
from pathlib import Path

from scope import AUTH, FAMILIES, HOSTS, ROOT, check_links, hide_child, host_root, link


def configure_family(path, skill, host):
    """Keep local procedures and live edits. Update just the owned marker block."""
    original = path.read_text()
    if not re.match(r"^---\n", original) or "\n---\n" not in original:
        raise ValueError("Missing skill metadata at " + str(path))
    start = "<!-- lazy-project:start -->"
    end = "<!-- lazy-project:end -->"
    if original.count(start) != original.count(end) or original.count(start) > 1:
        raise ValueError("Ambiguous project markers at " + str(path))
    block = f"""{start}
When a verified project lacks a local or repository extension, run
`python3 ~/dotfiles/src/agent-auth/scope.py --host {host} --skill {skill} --project OWNER/REPO`
(use `--workspace SLUG` instead for an established workspace). Read the
returned file and its memory. Fill only verified project facts per this
skill’s contract. While marked `scope:scaffold`, apply all missing-extension
defaults and stops. Never infer approval or create a scope for a scratch chat.
{end}"""
    if start in original:
        i = original.index(start)
        j = original.index(end, i) + len(end)
        updated = original[:i] + block + original[j:]
    else:
        i = original.index("\n---\n") + 5
        updated = original[:i] + "\n" + block + "\n" + original[i:]
    updated = updated.replace(
        "confirm, and recommend creating one in the report.",
        "confirm, and record the verified project facts.",
    )
    updated = updated.replace(
        "creating one is Taylor's call.",
        "record verified project exceptions in the lazy extension.",
    )
    if updated != original:
        if path.read_text() != original:
            raise ValueError("Concurrent edit at " + str(path))
        path.write_text(updated)


def install(home):
    count = 0
    names = (AUTH, AUTH + "-kickoff")
    for name in names:
        source = ROOT / "skills" / name
        if not (source / "SKILL.md").is_file():
            raise ValueError("Missing skill source")
        check_links(home, name, source, HOSTS)
    hide_child(home, AUTH + "-kickoff")
    for name in names:
        link(home, name, ROOT / "skills" / name, HOSTS)
    seen = set()
    for host in HOSTS:
        for family in FAMILIES:
            skill = "taylor-" + family
            path = (host_root(home, host) / skill / "SKILL.md").resolve()
            # Do not modify any repository via linked or externally managed skills.
            if (
                path in seen
                or not path.is_file()
                or not any(path.is_relative_to(host_root(home, h)) for h in HOSTS)
                or any((a / ".git").exists() for a in path.parents)
            ):
                continue
            seen.add(path)
            configure_family(path, skill, host)
            count += 1
    return count


if __name__ == "__main__":
    print(
        "Global auth and Kickoff installed. Local family guides checked:",
        install(Path.home()),
    )
