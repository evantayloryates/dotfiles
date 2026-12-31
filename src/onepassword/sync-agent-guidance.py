#!/usr/bin/python3
"""Route Claude, Codex and Cursor to one local authentication skill."""
from pathlib import Path
import json
import os
import re
import shlex
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
BEGIN = '<!-- shared-onepassword:start -->'
END = '<!-- shared-onepassword:end -->'

def reconcile(text, contract):
    block = BEGIN + '\n' + contract.rstrip() + '\n' + END
    if BEGIN in text or END in text:
        if text.count(BEGIN) != 1 or text.count(END) != 1:
            raise ValueError('Ambiguous shared 1Password markers; refusing rewrite')
        start, end = text.index(BEGIN), text.index(END)
        if start >= end:
            raise ValueError('Reversed shared 1Password markers')
        return text[:start] + block + text[end + len(END):]
    if len(re.findall(r'^## 1Password[^\n]*$', text, re.M)) > 1:
        raise ValueError('Multiple legacy 1Password sections; refusing rewrite')
    match = re.search(r'^## 1Password[^\n]*\n.*?(?=^## |\Z)', text, re.M | re.S)
    if match:
        return text[:match.start()] + block + '\n\n' + text[match.end():]
    return text.rstrip() + '\n\n' + block + '\n'


def cursor_config(old, command):
    config = json.loads(old)
    if not isinstance(config, dict) or config.setdefault('version', 1) != 1:
        raise ValueError('Expected a Cursor version 1 hook file')
    hooks = config.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError('Expected a Cursor hooks object')
    start = hooks.setdefault('sessionStart', [])
    if not isinstance(start, list) or not all(isinstance(h, dict) for h in start):
        raise ValueError('Expected a list of Cursor sessionStart hooks')
    if any(entry.get('command') == command for entry in start):
        return old
    start.append({'command': command})
    return json.dumps(config, indent=2, ensure_ascii=False) + '\n'


def sync(home, contract):
    targets = [home / '.claude/CLAUDE.md', home / '.codex/AGENTS.md']
    mirror = home / '.cursor/rules/global.mdc'
    if mirror.is_file():
        targets.append(mirror)
    changes = {}
    for target in targets:
        old = target.read_text() if target.exists() else ''
        changes[target] = (old, reconcile(old, contract))

    # User-level Cursor hook. Do not assume a home .mdc file is a User Rule.
    cursor = home / '.cursor'
    if cursor.is_dir():
        hook = cursor / 'hooks.json'
        old = hook.read_text() if hook.exists() else '{}'
        command = '/usr/bin/python3 -I -B ' + shlex.quote(
            str(home / 'dotfiles/src/onepassword/sync-agent-guidance.py')) + ' --cursor-context'
        changes[hook] = (old, cursor_config(old, command))

    for path, (old, new) in changes.items():
        if old == new:
            print('Already current', path)
            continue
        path.parent.mkdir(exist_ok=True, parents=True)
        if path.name == 'hooks.json':
            actual = path.resolve()
            with tempfile.NamedTemporaryFile(dir=actual.parent, mode='w', delete=False) as temp:
                temp.write(new)
            try:
                if (actual.read_text() if actual.exists() else '{}') != old:
                    raise ValueError('Cursor hooks changed during sync')
                os.replace(temp.name, actual)
            finally:
                Path(temp.name).unlink(missing_ok=True)
        else:
            path.write_text(new)
        print('Updated', path)


if __name__ == '__main__':
    contract = (ROOT / 'agent-contract.md').read_text()
    if sys.argv[1:] == ['--cursor-context']:
        # No prompt inspection, environment lookup, logging or secret access.
        print(json.dumps({'additional_context': contract.strip()}))
    elif not sys.argv[1:]:
        sync(Path.home(), contract)
    else:
        sys.exit('usage: sync-agent-guidance.py [--cursor-context]')
