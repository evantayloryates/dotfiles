import json
import unittest
from copy import deepcopy
from types import SimpleNamespace

from credential import PERSONAL, PERSONAL_VAULT, Stop, change


class CredentialTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(
            account=PERSONAL,
            vault=PERSONAL_VAULT,
            item="i" * 26,
            field="credential",
            prefix="demo_",
            length=25,
            personal_non_aws=True,
            location="Railway / test / KEY",
            confirmed=True,
            revoked_and_verified=True,
        )
        self.item = {
            "id": self.args.item,
            "vault": {"id": PERSONAL_VAULT},
            "version": 1,
            "category": "API_CREDENTIAL",
            "title": "demo",
            "fields": [
                {"id": "notesPlain", "type": "STRING", "value": "preserve"},
                {"id": "credential", "type": "CONCEALED", "value": "initial"},
            ],
        }
        self.reads = 0

    def broker(self, args, data=None):
        if args[1] == "get":
            self.reads += 1
            return deepcopy(self.item)
        self.assertEqual(args[1], "edit")
        self.item = json.loads(data)
        self.item["version"] += 1

    def call(self, action, reader=lambda *args: "demo_" + "x" * 20):
        self.args.action = action
        return change(self.args, self.broker, reader)

    def test_incident(self):
        self.call("usage")
        self.call("usage")
        self.call("mark")
        self.call("mark")
        with self.assertRaises(Stop):
            self.call("resolve")
        self.call("capture")
        self.call("resolve")
        self.assertEqual(
            self.item["fields"][0]["value"], "preserve\nKnown use: Railway / test / KEY"
        )
        self.assertEqual(self.item["version"], 5)

    def test_scope_before_access(self):
        self.args.vault = "v" * 26
        with self.assertRaises(Stop):
            self.call("capture")
        self.assertEqual(self.reads, 0)

    def test_no_template_overwrite(self):
        for category in ["LOGIN", "DOCUMENT", "SSH_KEY"]:
            self.item["category"] = category
            with self.assertRaises(Stop):
                self.call("mark")
        self.assertEqual(self.item["version"], 1)

    def test_work_and_aws(self):
        for title in [
            "Kickoff prod",
            "Team AWS",
            "Spaceback",
            "Rembrandt",
            "Kudos-fit",
        ]:
            self.item["title"] = title
            with self.assertRaises(Stop):
                self.call("capture")

    def test_unchanged_on_invalid_input(self):
        for val in ["demo_bad", "x" * 25, "demo_" + " " * 20]:
            with self.assertRaises(Stop):
                self.call("capture", lambda *a, val=val: val)
        self.assertEqual(self.item["version"], 1)

    def test_stale_read(self):
        def concurrent(*a):
            self.item["version"] += 1
            return "demo_" + "x" * 20

        with self.assertRaises(Stop):
            self.call("capture", concurrent)
        self.assertEqual(self.item["fields"][1]["value"], "initial")
