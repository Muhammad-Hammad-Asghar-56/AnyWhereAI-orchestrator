# AnyWhereAI Orchestrator

Agent Hub receives authorized Slack messages, queues tasks in SQLite and replies in the original thread. The Manager and four specialist roles generate text. The included word-count skill runs locally.

## Windows setup

Use Python 3.12 and uv. From the repository root, run these commands once.

```powershell
cd agent-hub
uv sync
Copy-Item config.example.toml config.toml
Copy-Item .env.example .env
```

Set the Slack channel and bot user IDs in `config.toml`. In `.env`, supply the workspace ID, allowed user ID, Slack tokens and a new random secret for `HUB_TOKEN`. Keep both files private. The default provider requires a signed-in Codex CLI.

Run `.\Start.cmd` from `agent-hub`. Check http://127.0.0.1:8765/health and send `ping` in the configured Slack channel. Run `uv run python -m pytest -q` for local tests.

See the [runtime guide](agent-hub/README.md) for provider options, commands and backups.
