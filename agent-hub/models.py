import os, subprocess, tempfile, tomllib
from pathlib import Path
import httpx
import budget

ROOT = Path(__file__).resolve().parent

def settings():
    return tomllib.loads((ROOT / "config.toml").read_text())

def complete(prompt, config=None):
    cfg = config or settings()
    provider = cfg["provider"]
    if provider == "codex":
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:
            allowed = {"PATH","SYSTEMROOT","USERPROFILE","APPDATA","LOCALAPPDATA","PATHEXT",
                       "COMSPEC","TEMP","TMP","HOMEDRIVE","HOMEPATH","PROGRAMFILES","WINDIR","CODEX_HOME"}
            with subprocess.Popen(
                ["codex", "exec", "--ephemeral", "--skip-git-repo-check",
                 "-s", "read-only", "-c", "mcp_servers={}", "-o", "answer.txt", "-"],
                cwd=cwd, stdin=subprocess.PIPE, encoding="utf8",
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={k:v for k,v in os.environ.items() if k.upper() in allowed}) as proc:
                try:
                    data = "Answer in text only. Do not use tools or access files.\n"+prompt
                    for _ in range(600):
                        budget.check()
                        try:
                            proc.communicate(data,timeout=.25)
                            break
                        except subprocess.TimeoutExpired:
                            data = None
                    else:
                        raise TimeoutError("Codex timeout")
                    if proc.returncode:
                        raise RuntimeError("Codex failed")
                finally:
                    if proc.poll() is None:
                        proc.kill()
            return Path(cwd, "answer.txt").read_text(encoding="utf8").strip()
    model = cfg["models"][provider]
    key = os.environ[{"claude":"ANTHROPIC_API_KEY","gemini":"GEMINI_API_KEY","grok":"XAI_API_KEY"}[provider]]
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key":key}
        body = {"contents":[{"parts":[{"text":prompt}]}]}
    else:
        body = {"model":model, "messages":[{"role":"user","content":prompt}], "max_tokens":2048}
        if provider == "claude":
            url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key":key, "anthropic-version":"2023-06-01"}
        else:
            url = "https://api.x.ai/v1/chat/completions"
            headers = {"Authorization":"Bearer "+key}
    data = httpx.post(url,headers=headers,json=body,timeout=120).raise_for_status().json()
    if provider == "claude":
        return data["content"][0]["text"].strip()
    if provider == "gemini":
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    return data["choices"][0]["message"]["content"].strip()

