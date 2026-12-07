"""Admin user management.
  python manage.py create-admin --username owner --role admin
  python manage.py create-admin --username owner --update      (reset password / role)
  python manage.py list-admins
  python manage.py deactivate --username owner
  python manage.py activate --username owner"""
import argparse
import getpass
import sys

from app import auth, store


def _set_active(username: str, active: int) -> None:
    with store.connect() as c:
        n = c.execute("UPDATE admin_users SET active=? WHERE username=?", (active, username)).rowcount
        if active == 0:
            c.execute("DELETE FROM admin_sessions WHERE username=?", (username,))
    print("Done." if n else "No such user.")


def main() -> int:
    p = argparse.ArgumentParser(description="Admin user management")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin")
    c.add_argument("--username", required=True)
    c.add_argument("--role", choices=["admin", "viewer"], default="admin")
    c.add_argument("--update", action="store_true")
    sub.add_parser("list-admins")
    for name in ("activate", "deactivate"):
        sub.add_parser(name).add_argument("--username", required=True)
    args = p.parse_args()

    store.init_db()
    if args.cmd == "create-admin":
        pw = getpass.getpass("Password (12+ characters): ")
        if pw != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            return 1
        try:
            auth.create_user(args.username, pw, args.role, update=args.update)
        except ValueError as e:
            print(e)
            return 1
        print(f"Admin '{args.username}' saved with role '{args.role}'.")
    elif args.cmd == "list-admins":
        for u in auth.list_users():
            print(f"{u['username']:<20} {u['role']:<8} {'active' if u['active'] else 'disabled'}  {u['created_at']}")
    elif args.cmd == "deactivate":
        _set_active(args.username, 0)
    elif args.cmd == "activate":
        _set_active(args.username, 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())