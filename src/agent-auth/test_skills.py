"""No live accounts, login operations or writes outside temporary fixture homes."""

import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from install import install
from scope import AUTH, HOSTS, ROOT, ensure, host_root, project_id


class SkillTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.home = Path(fixture.name).resolve()
        self.config = self.home / ".codex/config.toml"
        self.config.parent.mkdir()
        self.target = self.home / "host.toml"
        self.target.write_text("# preserve me\n[features]\nsample = true\n")
        self.config.symlink_to(self.target)

    def test_install_shared_and_hidden(self):
        install(self.home)
        first = self.target.read_bytes()
        install(self.home)
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(first, self.target.read_bytes())
        self.assertTrue(first.startswith(b"# preserve me"))
        self.assertEqual(first.count(b"enabled = false"), 1)
        for host in HOSTS:
            for skill in (AUTH, AUTH + "-kickoff"):
                base = host_root(self.home, host) / skill
                self.assertTrue(base.samefile(ROOT / "skills" / skill))
                self.assertTrue((base / "MEMORY.md").is_file())
                self.assertIn("name: " + skill + "\n", (base / "SKILL.md").read_text())
        self.assertEqual(
            ensure(self.home, project="kudos-fit/kickoff.git"),
            ROOT / "skills" / (AUTH + "-kickoff") / "SKILL.md",
        )

    def test_lazy_scope_and_concurrency(self):
        install(self.home)
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(
                pool.map(
                    lambda _: ensure(self.home, project="example/Project"), range(8)
                )
            )
        self.assertEqual(len(set(paths)), 1)
        path = paths[0]
        self.assertIn("scope:scaffold", path.read_text())
        self.assertTrue((path.parent / "memories").is_dir())
        self.assertTrue((path.parent / "MEMORY.md").exists())
        self.assertTrue((path.parent / "RUNS.md").exists())
        self.assertEqual(self.config.read_text().count("enabled = false"), 2)
        for host in HOSTS:
            self.assertTrue(
                (host_root(self.home, host) / path.parent.name).samefile(path.parent)
            )
        with path.open("a") as f:
            f.write("Preserve my note.\n")
        self.assertIn(
            "Preserve my note.",
            ensure(self.home, project="example/project.git").read_text(),
        )
        self.assertNotEqual(path, ensure(self.home, project="other/project"))

    def test_invalid_names_and_constraints(self):
        for bad in (
            "../x",
            "a/x/../y",
            "/path",
            "owner/x\nnew",
            "a:b@owner/x",
            "a/b:c",
        ):
            with self.assertRaises(ValueError):
                project_id(bad)
        for bad in ("-x", ".x", "foo/bar", "../x", "wrong name", "", "x\n"):
            with self.assertRaises(ValueError):
                project_id(workspace=bad)
        with self.assertRaises(ValueError):
            ensure(self.home, skill="bad", project="owner/repo")
        with self.assertRaises(ValueError):
            ensure(self.home, host="bad", workspace="ws")
        self.assertNotEqual(project_id("different/kickoff")[0], "kickoff")
        self.assertNotEqual(project_id("a/foo.bar")[0], project_id("a/foo-bar")[0])

    def test_non_auth_family_and_preserve_existing(self):
        parent = host_root(self.home, "codex") / "taylor-codebot"
        parent.mkdir(parents=True)
        p = parent / "SKILL.md"
        p.write_text("---\nname: taylor-codebot\n---\n# Local original\n")
        self.assertEqual(install(self.home), 1)
        first = p.read_text()
        self.assertIn("Local original", first)
        self.assertIn("--host codex --skill taylor-codebot", first)
        install(self.home)
        self.assertEqual(first, p.read_text())
        path = ensure(
            self.home, host="codex", skill="taylor-codebot", workspace="my-project"
        )
        self.assertEqual(path.parent.name, "taylor-codebot-my-project")
        self.assertFalse((host_root(self.home, "claude") / path.parent.name).exists())
        self.assertIn(str(path), self.target.read_text())

    def test_conflict_never_overwrites_existing_skill(self):
        parent = host_root(self.home, "claude") / AUTH
        parent.mkdir(parents=True)
        existing = parent / "SKILL.md"
        existing.write_text("User content")
        with self.assertRaises(ValueError):
            install(self.home)
        self.assertEqual(existing.read_text(), "User content")

    def test_skip_repository_and_ignore_unrelated_families(self):
        for family in ("taylor-codebot", "taylor-interview-postcall"):
            parent = host_root(self.home, "claude") / family
            parent.mkdir(parents=True)
            (parent / "SKILL.md").write_text("Keep unchanged")
            if family == "taylor-codebot":
                (parent / ".git").touch()
        self.assertEqual(install(self.home), 0)
        self.assertEqual(len(list(host_root(self.home, "claude").glob("taylor-*"))), 4)
        for family in ("taylor-codebot", "taylor-interview-postcall"):
            self.assertEqual(
                (host_root(self.home, "claude") / family / "SKILL.md").read_text(),
                "Keep unchanged",
            )

    def test_lazy_collision_does_not_shadow_other_runtime(self):
        install(self.home)
        name = AUTH + "-sample"
        existing = host_root(self.home, "cursor") / name
        existing.mkdir()
        original = self.target.read_text()
        with self.assertRaises(ValueError):
            ensure(self.home, workspace="sample")
        self.assertEqual(original, self.target.read_text())
        self.assertFalse((host_root(self.home, "claude") / name).exists())

    def test_topic_links(self):
        for p in (ROOT / "skills").glob("**/*.md"):
            for link in re.findall(r"\]\(([^)\s]+\.md)(?:#[^)]*)?\)", p.read_text()):
                if ":" not in link:
                    self.assertTrue((p.parent / link).is_file(), (p.name, link))


if __name__ == "__main__":
    unittest.main()
