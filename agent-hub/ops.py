"""Run python ops.py backup or python ops.py doctor from the hub directory."""
import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from models import ROOT, settings


def snapshot(source, destination):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            if dst.execute("pragma integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite integrity check failed")
            return {table: dst.execute(f"select count(*) from {table}").fetchone()[0]
                    for table in ("tasks", "events")}


def backup():
    folder = Path(os.environ["LOCALAPPDATA"]) / "AgentHub" / "backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    db = folder / "hub.db"
    counts = snapshot(ROOT / "data/hub.db", db)
    shutil.copyfile(ROOT / "config.toml", folder / "config.toml")
    with tempfile.TemporaryDirectory() as temp:
        if snapshot(db, Path(temp) / "restore.db") != counts:
            raise RuntimeError("Restored row counts differ")
    print("Restore verified", counts, folder)


def doctor():
    load_dotenv(ROOT / ".env")
    cfg = settings()
    print("Python", sys.version.split()[0], "provider", cfg["provider"])
    checks = {}
    try:
        health = httpx.get("http://127.0.0.1:8765/health", timeout=3, trust_env=False).raise_for_status().json()
        checks["service"] = health.get("slack_channel_id") == cfg["slack_channel_id"]
        checks["socket"] = health.get("slack") is True
    except (httpx.HTTPError, ValueError):
        checks["service"] = False
    try:
        client = WebClient(token=os.environ["SLACK_BOT_TOKEN"], timeout=6)
        identity = client.auth_test()
        checks["identity"] = (identity["team_id"] == os.environ["SLACK_TEAM"]
                              and identity["user_id"] == cfg["slack_bot_id"])
        if checks["identity"]:
            checks["channel"] = client.conversations_history(channel=cfg["slack_channel_id"], limit=1)["ok"]
    except SlackApiError as error:
        print("Slack", error.response["error"])
        checks["access"] = False
    except (KeyError, OSError) as error:
        print(type(error).__name__)
        checks["access"] = False
    print(checks)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "doctor"])
    args = parser.parse_args()
    sys.exit(backup() if args.action == "backup" else doctor())
