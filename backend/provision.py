"""Owner-only local setup for a new synthetic account and matter."""

import argparse
from getpass import getpass

import db
from auth import password_hash
from models import Role


def provision(username: str, password: str, name: str, role: Role):
    if not 12 <= len(password) <= 256 or not 1 <= len(username) <= 100:
        raise ValueError(
            "Use a 1–100 character username and a 12–256 character password."
        )
    with db.connect(runtime=False) as conn:
        user = conn.execute(
            "INSERT INTO users (username,password_hash) VALUES (%s,%s) RETURNING id",
            (username, password_hash(password)),
        ).fetchone()[0]
        matter = conn.execute(
            "INSERT INTO matters (name) VALUES (%s) RETURNING id", (name,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO memberships (user_id,matter_id,role) VALUES (%s,%s,%s)",
            (user, matter, role.value),
        )
        return matter


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("matter")
    parser.add_argument("role", type=Role, choices=list(Role))
    args = parser.parse_args()
    print(provision(args.username, getpass("Password: "), args.matter, args.role))
