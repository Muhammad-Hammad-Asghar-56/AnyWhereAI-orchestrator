# Agent Hub

See the [setup guide](../README.md) for installation. From agent-hub on Windows use `.venv\Scripts\python.exe ops.py backup` for a SQLite snapshot and config copy under %LOCALAPPDATA%\AgentHub\backups. It restores the database into temporary storage and checks integrity and counts. Keep the snapshot private. Credentials in .env are excluded.

Run `.venv\Scripts\python.exe ops.py doctor` to check the local service, configured provider name, socket, bot identity and channel read access. A failed check returns exit code 1. This does not send a message or test model generation.

Run Start.cmd once per login. The local service listens on 127.0.0.1 port 8765. Check /health for the provider and Slack socket. Only the configured Slack workspace, authorized sender and Agentic Hub channel ID can submit tasks. Set slack_channel_id in config.toml from the channel link. An empty ID blocks intake. The app needs message.channels for public channels or message.groups for private channels and membership in the selected channel. DMs and WhatsApp are disabled. Replies appear in the original thread.

## Tasks

Use `agents`, `reload agents`, `ping`, `word-count: one two`, `status`, `cancel TASK_ID`, `stop all` and `resume`. Pause persists across restarts. Direct Codex calls check cancellation, while HTTP calls may finish before results are discarded. Ordinary prompts still generate drafts. See the [agent guide](../wiki/adding-an-agent.md).

For local integration, Board.submit_task accepts approval_owner and typed success criteria. Confirm with `confirm TASK_ID` from that sender. The approval binds the stored request. The manager does not yet build action approvals from Slack text. Board.submit_plan validates a local graph before scheduling. Explicit checks include equals, contains_all, json_field and max_words. The default checks only nonempty text.

Optional limits.daily_calls caps model calls per UTC day. Leave monthly_usd unset unless intending to block model calls pending metered accounting.

## Validation

Run `uv run python -m pytest -q test_hub.py test_store.py test_runner.py test_plugins.py` and `node test-wa.cjs`. The latter uses simulated routing.

## Providers

Change the first line in config.toml to provider = "codex", "claude", "gemini" or "grok". The next model call reads it. Codex uses the signed-in CLI. For other providers add ANTHROPIC_API_KEY, GEMINI_API_KEY or XAI_API_KEY respectively to .env and restart once after adding keys. Adjust the model IDs under [models] to match account access. Provider switches send future prompts to that provider.

## Local API and storage

Local task submission is disabled. Use Bearer authentication with HUB_TOKEN for inspection. GET /tasks/{id} returns task state. POST /tasks/{id}/cancel suppresses pending output. Commands can return an immediate answer. Keep .env and data private. SQLite retains prompts and replies locally. Run only one server instance. Interrupted jobs can retry on startup. Delivery failures require manual follow-up.

## Development

Use uv sync and npm ci with PUPPETEER_SKIP_DOWNLOAD=true when using installed Edge. Run uv run python -m pytest -q and node test-wa.cjs. The tests use simulated events and provider responses. The local service uses Python 3.12 and the WhatsApp bridge uses Node 24.


