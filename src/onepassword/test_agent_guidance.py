import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('guidance', ROOT / 'sync-agent-guidance.py')
guidance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guidance)


class AgentGuidanceTests(unittest.TestCase):
    def test_replacement_preserves_other_sections_and_is_idempotent(self):
        old = '# Root\n\n## Before\nKeep before.\n\n## 1Password old\nObsolete.\n\n## After\nKeep after.\n'
        new = guidance.reconcile(old, '## 1Password shared\nNew contract.\n')
        self.assertIn('## Before\nKeep before.', new)
        self.assertTrue(new.endswith('## After\nKeep after.\n'))
        self.assertNotIn('Obsolete', new)
        self.assertEqual(new, guidance.reconcile(new, '## 1Password shared\nNew contract.\n'))

    def test_marked_update_preserves_exact_surroundings(self):
        old = 'prefix\n' + guidance.BEGIN + '\nold\n' + guidance.END + '\nsuffix\n'
        new = guidance.reconcile(old, 'new')
        self.assertEqual(new, 'prefix\n' + guidance.BEGIN + '\nnew\n' + guidance.END + '\nsuffix\n')

    def test_append_is_idempotent(self):
        new = guidance.reconcile('# Root\n', '## 1Password\nContract')
        self.assertEqual(new, guidance.reconcile(new, '## 1Password\nContract'))

    def test_ambiguous_sections_fail_closed(self):
        for text in [guidance.BEGIN, guidance.END, guidance.END + guidance.BEGIN,
                     guidance.BEGIN * 2 + guidance.END,
                     '## 1Password a\nA\n## 1Password b\nB\n']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                guidance.reconcile(text, 'new')

    def test_cursor_preserves_existing_hooks(self):
        old = '{"version":1,"hooks":{"stop":[{"command":"old"}],"sessionStart":[{"command":"custom"}]}}'
        new = guidance.cursor_config(old, 'route')
        hooks = guidance.json.loads(new)['hooks']
        self.assertEqual(hooks['stop'], [{'command': 'old'}])
        self.assertEqual(hooks['sessionStart'], [{'command': 'custom'}, {'command': 'route'}])
        self.assertEqual(guidance.cursor_config(new, 'route'), new)
        for bad in ('{', '[]', '{"version":2}', '{"hooks":[]}', '{"hooks":{"sessionStart":{}}}'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                guidance.cursor_config(bad, 'route')

    def test_install_and_cursor_runtime(self):
        import json
        import shlex
        import subprocess
        import tempfile
        from contextlib import redirect_stdout
        from io import StringIO

        with tempfile.TemporaryDirectory(prefix='agent auth ') as tmp, redirect_stdout(StringIO()):
            home = Path(tmp)
            (home / 'dotfiles').symlink_to(ROOT.parents[1], target_is_directory=True)
            (home / '.cursor/rules').mkdir(parents=True)
            mirror = home / '.cursor/rules/global.mdc'
            mirror.write_text('---\nalwaysApply: true\n---\n\n# Other rules\n')
            contract = (ROOT / 'agent-contract.md').read_text()
            for _ in range(2):
                guidance.sync(home, contract)
            for file in [mirror, home / '.claude/CLAUDE.md', home / '.codex/AGENTS.md']:
                self.assertEqual(file.read_text().count(contract.strip()), 1)
            self.assertTrue(mirror.read_text().startswith('---\nalwaysApply: true'))
            hooks = json.loads((home / '.cursor/hooks.json').read_text())
            self.assertEqual(len(hooks['hooks']['sessionStart']), 1)
            command = shlex.split(hooks['hooks']['sessionStart'][0]['command'])
            result = subprocess.run(command, input='{"prompt":"private test sentinel"}',
                                    capture_output=True, text=True, check=True)
            self.assertFalse(result.stderr)
            self.assertEqual(json.loads(result.stdout), {'additional_context': contract.strip()})
