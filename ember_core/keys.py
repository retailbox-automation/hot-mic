"""API key loading. The key value is never printed, logged or written anywhere.

Order:
1. env META_MODEL_API_KEY (or MODEL_API_KEY) — e.g. under `infisical run -- ...`;
2. Infisical vault via Universal Auth. Settings come from env EMBER_VAULT_* or from a
   local, untracked `.ember-vault.json` in the project folder (parent of the repo):
       {"vault_url": "...", "workspace_id": "...", "secret_path": "...",
        "keychain_service": "...", "environment": "prod"}
   The machine-identity credentials are read from the macOS Keychain entry named
   by `keychain_service`; the file itself holds no secret values.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
PROJECT_DIR = Path(__file__).resolve().parents[2]


class KeyError_(RuntimeError):
    pass


def _vault_settings() -> dict:
    cfg = {}
    f = Path(os.environ.get("EMBER_VAULT_CONFIG", PROJECT_DIR / ".ember-vault.json"))
    if f.exists():
        cfg = json.loads(f.read_text())
    for k in ("vault_url", "workspace_id", "secret_path", "keychain_service", "environment"):
        env = os.environ.get("EMBER_VAULT_" + k.upper())
        if env:
            cfg[k] = env
    cfg.setdefault("environment", "prod")
    missing = [k for k in ("vault_url", "workspace_id", "secret_path", "keychain_service") if not cfg.get(k)]
    if missing:
        raise KeyError_(f"no META_MODEL_API_KEY in env and vault settings missing: {', '.join(missing)}")
    return cfg


def _post_json(url: str, body: dict, token: str | None = None) -> dict:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    rq = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method="POST")
    with urllib.request.urlopen(rq, timeout=60) as r:
        return json.loads(r.read())


def _get_json(url: str, token: str) -> dict:
    rq = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(rq, timeout=60) as r:
        return json.loads(r.read())


def load_credentials() -> tuple[str, str]:
    """Return (api_key, base_url)."""
    env_key = os.environ.get("META_MODEL_API_KEY") or os.environ.get("MODEL_API_KEY")
    if env_key:
        return env_key, os.environ.get("META_MODEL_API_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    cfg = _vault_settings()
    try:
        raw = subprocess.run(["security", "find-generic-password", "-s", cfg["keychain_service"], "-w"],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise KeyError_(f"keychain entry '{cfg['keychain_service']}' not readable") from None
    cred = json.loads(raw)
    base = cfg["vault_url"].rstrip("/")
    try:
        tok = _post_json(base + "/v1/auth/universal-auth/login",
                         {"clientId": cred["clientId"], "clientSecret": cred["clientSecret"]})["accessToken"]
        q = urllib.parse.urlencode({"workspaceId": cfg["workspace_id"], "environment": cfg["environment"],
                                    "secretPath": cfg["secret_path"]})
        secrets = {s["secretKey"]: s["secretValue"] for s in _get_json(base + f"/v3/secrets/raw?{q}", tok)["secrets"]}
    except Exception as e:  # never chain: the exception context could hold request bodies
        raise KeyError_(f"vault read failed: {type(e).__name__}") from None
    if "META_MODEL_API_KEY" not in secrets:
        raise KeyError_(f"META_MODEL_API_KEY not found at {cfg['secret_path']}")
    return secrets["META_MODEL_API_KEY"], (secrets.get("META_MODEL_API_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
