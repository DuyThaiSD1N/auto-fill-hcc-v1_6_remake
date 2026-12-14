"""Quản lý tài khoản web support: ``python -m app.cli create-user <tên> --role admin --name "Họ tên"``."""
from __future__ import annotations

import argparse
import getpass
import sys

from app.config import settings
from app.state import State


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    create = sub.add_parser("create-user")
    create.add_argument("username")
    create.add_argument("--role", choices=("admin", "staff"), default="staff")
    create.add_argument("--name", default="")
    pw = sub.add_parser("set-password")
    pw.add_argument("username")
    sub.add_parser("users")
    args = parser.parse_args(argv)
    state = State(settings.state_dir)
    try:
        if args.cmd == "users":
            for u in state.users():
                print(f"{u['id']:>3} {u['username']:<20} {u['role']:<6} {'đang dùng' if u['active'] else 'đã khoá'}"
                      f"  {u['name'] or ''}")
            return 0
        password = getpass.getpass("Mật khẩu (≥ 8 ký tự): ")
        if password != getpass.getpass("Nhập lại: "):
            print("Hai lần nhập không khớp", file=sys.stderr)
            return 1
        if args.cmd == "create-user":
            state.create_user(args.username, password, args.role, args.name)
            print(f"Đã tạo {args.username} ({args.role})")
        else:
            state.set_password(args.username, password)
            print(f"Đã đổi mật khẩu {args.username}")
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
