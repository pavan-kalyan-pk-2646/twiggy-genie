"""Create the databases for development, tests and evaluations if they are missing:  python -m scripts.create_databases"""
from __future__ import annotations

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.config import get_settings


def main() -> None:
    url = make_url(get_settings().database_url)
    names = [url.database, "twiggy_test", "twiggy_eval"]
    admin = url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as c:
        have = {r[0] for r in c.execute("SELECT datname FROM pg_database")}
        for n in dict.fromkeys(names):
            if n in have:
                print(f"{n}: already there")
            else:
                c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(n)))
                print(f"{n}: created")


if __name__ == "__main__":
    main()
