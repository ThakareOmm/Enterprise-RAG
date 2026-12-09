import argparse
import json
from getpass import getpass

import psycopg
from psycopg.rows import dict_row

from .config import Settings
from .db import audit, initialize, lock_policy
from .embeddings import embed
from .security import PASSWORDS


def prune(conn, history_days):
    states = conn.execute("DELETE FROM drive_states WHERE expires_at <= now()").rowcount
    sessions = conn.execute("DELETE FROM auth_sessions WHERE expires_at <= now()").rowcount
    history = conn.execute(
        "DELETE FROM chat_history WHERE created_at < now() - make_interval(days => %s)", (history_days,),
    ).rowcount
    return {"sessions_removed": sessions, "drive_states_removed": states, "history_removed": history}


def reset_password(conn, email, password):
    lock_policy(conn, shared=False)
    account = conn.execute(
        "SELECT id FROM users WHERE email = %s AND active", (email.strip().lower(),),
    ).fetchone()
    if not account:
        raise SystemExit("No active account matches that email.")
    user_id = account["id"]
    conn.execute("UPDATE users SET password_hash = %s WHERE id = %s", (PASSWORDS.hash(password), user_id))
    conn.execute("DELETE FROM auth_sessions WHERE user_id = %s", (user_id,))
    audit(conn, "auth.password_reset_by_operator", target_user_id=user_id)
    return {"password_reset": True}


def main():
    parser = argparse.ArgumentParser(description="Grove database operations")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="Apply migrations and initialize the workspace")
    commands.add_parser("warm-model", help="Fetch and load the pinned semantic model")
    recovery = commands.add_parser("reset-password", help="Recover access to an active account")
    recovery.add_argument("--email", required=True)
    cleanup = commands.add_parser("prune", help="Remove expired sessions and old chat history")
    cleanup.add_argument("--history-days", type=int, default=30)
    args = parser.parse_args()
    if args.command == "prune" and args.history_days < 1:
        parser.error("--history-days must be positive")
    if args.command == "warm-model":
        embed("semantic", ["Grove model readiness check"])
        print(json.dumps({"model": "ready"}))
        return
    if args.command == "reset-password":
        password = getpass("New password: ")
        if not 12 <= len(password) <= 256 or password != getpass("Confirm new password: "):
            parser.error("Passwords must match and contain 12–256 characters")
    with psycopg.connect(row_factory=dict_row, connect_timeout=10) as conn:
        if args.command == "migrate":
            initialize(conn, Settings.from_env())
            result = {"schema": "ready"}
        elif args.command == "reset-password":
            result = reset_password(conn, args.email, password)
        else:
            result = prune(conn, args.history_days)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
