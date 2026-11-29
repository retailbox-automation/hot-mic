import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ember_core import EmberClient  # noqa: E402

FAKE_KEY = "LLM_123456_fakesecretvalue0000"


class FakeAPI:
    """Scripted transport: responses are popped per path; every request is recorded."""

    def __init__(self):
        self.script: dict[str, list] = {}
        self.calls: list[dict] = []
        self.lock = threading.Lock()
        self.delay = 0.0

    def add(self, path, status=200, body=None, headers=None, exc=None):
        self.script.setdefault(path, []).append((status, body, headers or {}, exc))
        return self

    def __call__(self, method, url, headers, data, timeout):
        path = url.split("/v1", 1)[1]
        with self.lock:
            self.calls.append({"method": method, "path": path, "headers": headers,
                               "body": json.loads(data) if data and headers.get("Content-Type") == "application/json"
                               else data})
            queue = self.script.get(path) or []
            item = queue.pop(0) if len(queue) > 1 else (queue[0] if queue else (404, {}, {}, None))
        if self.delay:
            import time
            time.sleep(self.delay)
        status, body, hdrs, exc = item
        if exc:
            raise exc
        return status, hdrs, json.dumps(body or {}).encode()

    def paths(self):
        return [c["path"] for c in self.calls]


def chat_ok(content="ok", prompt=100, completion=20, cached=0, reasoning=5, finish="stop"):
    return {"id": "chatcmpl-x", "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                             "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion,
                      "prompt_tokens_details": {"cached_tokens": cached},
                      "completion_tokens_details": {"reasoning_tokens": reasoning}}}


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def dirs(tmp_path):
    return tmp_path / "spend", tmp_path / "trace"


@pytest.fixture
def make_client(api, dirs):
    sleeps = []

    probed = []

    def fake_probe(path):  # stands in for ffprobe: never touches the real binary
        probed.append(path)
        return 30.0

    def _make(lane="test", budget="0.30", **kw):
        kw.setdefault("duration_probe", fake_probe)
        c = EmberClient(lane, budget, api_key=FAKE_KEY, base_url="https://api.meta.ai/v1", transport=api,
                        spend_dir=dirs[0], trace_dir=dirs[1], sleep=sleeps.append, **kw)
        c.sleeps, c.probed = sleeps, probed
        return c

    return _make


def read_jsonl(path):
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
