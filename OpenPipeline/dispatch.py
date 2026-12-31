#!/usr/bin/env python3
"""Hold a local SQLite reservation around an OpenPipeline worker."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4


def database():
    override = os.environ.get("OPENPIPELINE_DISPATCH_DB")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".openpipeline" / "dispatch.sqlite3"


def release(db, repo, issue, token):
    with db:
        return db.execute(
            "DELETE FROM dispatch WHERE repo = ? AND issue = ? AND token = ?",
            (repo, issue, token),
        ).rowcount


def run(db, repo, issue, command):
    workspace = os.path.normcase(os.path.realpath(os.getcwd()))
    token = uuid4().hex
    with db:
        acquired = db.execute(
            """INSERT INTO dispatch (repo, issue, workspace, token, supervisor)
               VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING""",
            (repo, issue, workspace, token, os.getpid()),
        ).rowcount
    if not acquired:
        print(f"dispatch: #{issue} или этот checkout уже занят")
        return 75

    # If the runner dies during the agent call, keep the reservation. A
    # supervisor crash also leaves the committed row in SQLite.
    with tempfile.TemporaryDirectory(prefix="openpipeline-dispatch-") as directory:
        active = Path(directory) / "agent-active"
        env = dict(os.environ, OPENPIPELINE_DISPATCH_MARKER=active.as_posix())
        try:
            process = subprocess.Popen(command, env=env)
        except OSError:
            release(db, repo, issue, token)
            raise
        with process:
            with db:
                db.execute(
                    "UPDATE dispatch SET runner = ? WHERE token = ?",
                    (process.pid, token),
                )
            result = process.wait()
        if active.exists():
            print(
                f"dispatch: завершение агента #{issue} не подтверждено; "
                f"захват сохранён (token {token})",
                file=sys.stderr,
            )
            return 1
        release(db, repo, issue, token)
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo")
    parser.add_argument("action", choices=("run", "list", "recover"))
    parser.add_argument("issue", type=int, nargs="?")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    repo = options.repo.lower()
    path = database()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with sqlite3.connect(path, timeout=15) as db:
            db.row_factory = sqlite3.Row
            db.execute(
                """CREATE TABLE IF NOT EXISTS dispatch (
                       repo TEXT NOT NULL, issue INTEGER NOT NULL,
                       workspace TEXT NOT NULL UNIQUE, token TEXT NOT NULL,
                       supervisor INTEGER NOT NULL, runner INTEGER,
                       started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                       PRIMARY KEY (repo, issue)
                   )"""
            )
            if options.action == "list":
                print(json.dumps([
                    dict(row) for row in db.execute(
                        "SELECT * FROM dispatch WHERE repo = ? ORDER BY issue", (repo,)
                    )
                ]))
                return 0
            if options.action == "recover":
                if release(db, repo, options.issue, options.args[0]):
                    print(f"dispatch: захват #{options.issue} снят")
                    return 0
                print("dispatch: захват не найден или token изменился", file=sys.stderr)
                return 1
            return run(db, repo, options.issue, options.args)
    except (OSError, sqlite3.Error) as error:
        print(f"dispatch: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
