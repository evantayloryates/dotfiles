"""Private transfers for verified, dedicated API credentials. No secret CLI arguments."""

import argparse
import datetime
import json
import os
import re
import select
import subprocess
import sys
from pathlib import Path

OP = "/Users/taylor/dotfiles/bin/op"
PERSONAL = "7VFHSPIKIVERNPF7AU5VCUIJII"
PERSONAL_VAULT = "ic3xdwmtaekbrxummdmovsojwe"
SAVED = "Replacement saved. Verify issuer revocation before clearing."
ALARM = "🚨🚨🚨"
BANNER = re.compile(r"^🚨🚨🚨  Leaked .{1,70}  🚨🚨🚨(?:\n\n|$)")


class Stop(Exception):
    pass


def require(ok, why):
    if not ok:
        raise Stop(why)


def op(args, data=None):
    result = subprocess.run(
        [OP, *args],
        check=False,
        input=data,
        stdin=subprocess.DEVNULL if data is None else None,
        capture_output=True,
        env=dict(os.environ, OP_BROKER_CALLER="taylor-agent-auth"),
        timeout=90,
    )
    require(
        result.returncode != 125,
        "Broker unavailable. See op-audit status and broker guidance.",
    )
    require(
        result.returncode == 0,
        "Broker operation failed. Check status and reconcile before retry.",
    )
    return json.loads(result.stdout or b"{}")


def field(item, key):
    matches = [f for f in item["fields"] if f.get("id") == key]
    require(len(matches) == 1, "Field missing or ambiguous.")
    return matches[0]


def capture(prefix, length):
    require(len(prefix) >= 3, "Clipboard capture requires a distinctive public prefix.")
    with subprocess.Popen(
        [
            "/usr/bin/swift",
            str(Path(__file__).with_name("capture.swift")),
            prefix,
            str(length),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        try:
            require(
                select.select([child.stderr], [], [], 15)[0],
                "Clipboard startup timed out.",
            )
            require(
                child.stderr.readline() == b"armed\n", "Unable to arm clipboard reader."
            )
            print("Armed for one matching copy within 60 seconds.", flush=True)
            value, _ = child.communicate(timeout=65)
            require(
                child.returncode == 0,
                "No single matching copy. Check clipboard scope and provider.",
            )
            return value.decode("ascii")
        finally:
            if child.poll() is None:
                child.kill()


def change(a, execute=op, reader=capture):
    for ident in [a.account, a.vault, a.item]:
        require(
            re.fullmatch("[a-zA-Z0-9]{26}", ident),
            "Use exact account, vault and item IDs.",
        )
    if a.action in ("pipe", "capture", "resolve"):
        require(
            a.personal_non_aws and a.account == PERSONAL and a.vault == PERSONAL_VAULT,
            "Only the verified Personal account and vault are supported.",
        )
        if a.action == "pipe":
            require(not sys.stdin.isatty(), "Use a private pipe, never terminal input.")
    flags = ["--account", a.account, "--vault", a.vault, "--format=json"]

    def read():
        obj = execute(["item", "get", a.item, *flags])
        require(
            obj["id"] == a.item
            and obj["vault"]["id"] == a.vault
            and obj.get("version"),
            "Item identity or version mismatch.",
        )
        return obj

    obj = read()
    require(
        obj.get("category") in ("API_CREDENTIAL", "PASSWORD", "SECURE_NOTE")
        and not obj.get("files")
        and not obj.get("passkeys")
        and not any("PASSKEY" in f.get("type", "") for f in obj["fields"]),
        "Unsupported item. Preserve attachments and passkeys. Use native item editing.",
    )
    notes = field(obj, "notesPlain")
    original = notes.get("value") or ""
    if a.action in ("pipe", "capture", "resolve"):
        labels = " ".join([obj["title"], *obj.get("tags", []), original])
        require(
            not re.search(
                r"(?i)kickoff|kudos[- .]?fit|amazon web services|(?:^|[^a-z])aws(?:$|[^a-z])|spaceback|rembrandt?",
                labels,
            ),
            "Possible work or AWS credential. Review separately.",
        )
    if a.action == "usage":
        label = a.location
        require(
            re.fullmatch(r"[A-Za-z0-9_ ./@:\-()]{3,180}", label)
            and not re.search(r"\S{90}|://|[A-Za-z0-9]{32}", label),
            "Use a short non-secret location.",
        )
        line = "Known use: " + label
        if line in original.splitlines():
            return "Usage already recorded."
        notes["value"] = original + ("\n" if original else "") + line
    elif a.action == "mark":
        require(a.confirmed, "Confirm exposure before marking.")
        if BANNER.match(original):
            return "Already marked."
        when = datetime.datetime.now().astimezone().strftime("%b %-d, %Y at %-I %p %Z")
        notes["value"] = f"{ALARM}  Leaked {when}  {ALARM}\n\n" + original
    else:
        require(
            a.personal_non_aws
            and a.account == PERSONAL
            and obj["category"] == "API_CREDENTIAL",
            "Only verified personal non-AWS API credentials.",
        )
        target = field(obj, a.field)
        require(
            target["type"] == "CONCEALED" and not a.field.startswith("-"),
            "Require a concealed token field.",
        )
        if a.action == "resolve":
            require(
                a.revoked_and_verified and BANNER.match(original),
                "Verify replacement in vault and revocation at issuer before clearing.",
            )
            body = BANNER.sub("", original, count=1)
            require(
                body.startswith(SAVED + "\n"), "No saved replacement for this incident."
            )
            notes["value"] = body[len(SAVED) + 1 :]
        else:
            require(
                re.fullmatch(r"[A-Za-z0-9_.-]{0,12}", a.prefix)
                and 16 <= a.length <= 4096,
                "Use a public prefix and an exact expected length.",
            )
            value = (
                reader(a.prefix, a.length)
                if a.action == "capture"
                else sys.stdin.buffer.read(a.length + 2)
                .decode("ascii")
                .removesuffix("\n")
            )
            require(
                len(value) == a.length
                and value.startswith(a.prefix)
                and re.fullmatch("[!-~]+", value)
                and value != target.get("value"),
                "Unexpected or unchanged token.",
            )
            require(not value.startswith(("AKIA", "ASIA")), "AWS rotation is excluded.")
            target["value"] = value
            banner = BANNER.match(original)
            if banner and not original[banner.end() :].startswith(SAVED + "\n"):
                notes["value"] = (
                    original[: banner.end()] + SAVED + "\n" + original[banner.end() :]
                )
    current = read()
    require(
        current["version"] == obj["version"]
        and current.get("updated_at") == obj.get("updated_at"),
        "Concurrent edit. Reconcile the item and issuer.",
    )
    execute(["item", "edit", a.item, *flags], json.dumps(obj).encode())
    after = read()
    require(
        after["version"] > obj["version"]
        and after["title"] == obj["title"]
        and all(
            (field(after, f["id"]).get("value") or "") == (f.get("value") or "")
            for f in obj["fields"]
            if f.get("value") or f["id"] == "notesPlain"
        ),
        "Readback mismatch. Reconcile before retrying.",
    )
    return "Verified " + a.action + " in 1Password."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for name, desc in [
        ("usage", "Append a non-secret consumer location"),
        ("mark", "Flag confirmed exposure"),
        ("capture", "Receive one fresh browser copy"),
        ("pipe", "Read replacement from private stdin"),
        ("resolve", "Clear the incident after verified revocation"),
    ]:
        p = subs.add_parser(name, help=desc)
        for opt in ["account", "vault", "item"]:
            p.add_argument("--" + opt, required=True)
        if name == "usage":
            p.add_argument("--location", required=True)
        elif name == "mark":
            p.add_argument("--confirmed", action="store_true", required=True)
        else:
            p.add_argument("--personal-non-aws", action="store_true", required=True)
            p.add_argument("--field", default="credential")
            if name == "resolve":
                p.add_argument(
                    "--revoked-and-verified", action="store_true", required=True
                )
            else:
                p.add_argument(
                    "--prefix", required=True, help="Public format prefix only"
                )
                p.add_argument("--length", required=True, type=int)
    try:
        print(change(parser.parse_args()))
    except Stop as err:
        sys.exit(str(err))
    except Exception:  # noqa: BLE001 - scrub even unexpected secret-bearing errors
        sys.exit(
            "Transfer incomplete. Check the issuer and vault before retrying. No private diagnostics emitted."
        )


if __name__ == "__main__":
    main()
