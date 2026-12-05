#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx2"]
# ///
"""Run one command with a short-lived, narrowly scoped Cloudflare API token.

The token is minted with the admin token (bws secret cloudflare-token-admin),
exposed to the command as CLOUDFLARE_API_TOKEN only, never printed, and
deleted when the command ends. Needs `bws` and BWS_ACCESS_TOKEN.

  cf-token.py permissions [filter]
  cf-token.py run --account "Email Routing Addresses Read" --zone "Zone Read" -- python3 check.py
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import httpx2

ACCOUNT_ID = "8d7aaf8186a768aa8c2dcfc2a368d7aa"
ZONE_ID = "b5951af72b9fe8129ac777dca9a45f23"  # mangococo.fr
ADMIN_SECRET = "cloudflare-token-admin"
ACCOUNT_SCOPE = "com.cloudflare.api.account"
ZONE_SCOPE = "com.cloudflare.api.account.zone"
MAX_TTL_MINUTES = 240


def admin_token() -> str:
    secrets = json.loads(subprocess.run(["bws", "secret", "list", "--output", "json"], check=True, capture_output=True, text=True).stdout)
    for secret in secrets:
        if secret["key"] == ADMIN_SECRET:
            return secret["value"]
    sys.exit(f"Bitwarden secret {ADMIN_SECRET} not found")


def api(token: str) -> httpx2.Client:
    return httpx2.Client(base_url=f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}", headers={"Authorization": f"Bearer {token}"}, timeout=30)


def check(response: httpx2.Response) -> dict:
    body = response.json()
    if not body.get("success"):
        sys.exit(f"Cloudflare API error on {response.request.method} {response.request.url.path}: {body.get('errors')}")
    return body


def permission_groups(client: httpx2.Client) -> list[dict]:
    return check(client.get("/tokens/permission_groups", params={"per_page": 1000}))["result"]


def group_ids(groups: list[dict], names: list[str], scope: str) -> list[dict]:
    by_name = {g["name"]: g["id"] for g in groups if scope in g["scopes"]}
    missing = [n for n in names if n not in by_name]
    if missing:
        sys.exit(f"Unknown permission group(s) for {scope}: {missing}. See `cf-token.py permissions`.")
    return [{"id": by_name[n]} for n in names]


def cmd_permissions(args: argparse.Namespace) -> None:
    with api(admin_token()) as client:
        for g in sorted(permission_groups(client), key=lambda g: g["name"]):
            if args.filter.lower() in g["name"].lower():
                scope = "zone" if ZONE_SCOPE in g["scopes"] else "account" if ACCOUNT_SCOPE in g["scopes"] else ",".join(g["scopes"])
                print(f"{scope:8} {g['name']}")


def cmd_run(args: argparse.Namespace) -> None:
    if not args.command:
        sys.exit("Nothing to run: add `-- <command>`")
    if not args.account and not args.zone:
        sys.exit("Give at least one --account or --zone permission")
    if not 1 <= args.ttl <= MAX_TTL_MINUTES:
        sys.exit(f"--ttl must be between 1 and {MAX_TTL_MINUTES} minutes")

    with api(admin_token()) as client:
        groups = permission_groups(client)
        policies = []
        if args.account:
            policies.append({"effect": "allow", "permission_groups": group_ids(groups, args.account, ACCOUNT_SCOPE), "resources": {f"{ACCOUNT_SCOPE}.{ACCOUNT_ID}": "*"}})
        if args.zone:
            policies.append({"effect": "allow", "permission_groups": group_ids(groups, args.zone, ZONE_SCOPE), "resources": {f"{ZONE_SCOPE}.{ZONE_ID}": "*"}})
        expires = (datetime.now(UTC) + timedelta(minutes=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ")
        name = f"agent {datetime.now(UTC):%Y-%m-%d %H:%M} ({', '.join(args.account + args.zone)})"[:120]
        created = check(client.post("/tokens", json={"name": name, "policies": policies, "expires_on": expires}))["result"]
        print(f"cf-token: minted '{name}', expires {expires}", file=sys.stderr)
        try:
            result = subprocess.run(args.command, env={**os.environ, "CLOUDFLARE_API_TOKEN": created["value"]})
        finally:
            check(client.delete(f"/tokens/{created['id']}"))
            print("cf-token: token deleted", file=sys.stderr)
    sys.exit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    perms = sub.add_parser("permissions", help="list permission group names")
    perms.add_argument("filter", nargs="?", default="")
    run = sub.add_parser("run", help="run a command with a short-lived token")
    run.add_argument("--account", action="append", default=[], help="account-level permission group name (repeatable)")
    run.add_argument("--zone", action="append", default=[], help="mangococo.fr zone permission group name (repeatable)")
    run.add_argument("--ttl", type=int, default=60, help="lifetime in minutes (default 60)")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "run" and args.command[:1] == ["--"]:
        args.command = args.command[1:]
    {"permissions": cmd_permissions, "run": cmd_run}[args.action](args)


if __name__ == "__main__":
    main()
