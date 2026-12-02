"""`python -m hotmic serve <DIR>` / `--demo`: the screen for one check result, on this machine only.

Standard library only (http.server). Serves the page, its frames and the two videos; POST /send writes the
email, the clean copy and the recipient report into a local outbox folder — no real email is sent.
`export` writes the same screen as a static folder (index.html + data + media) that works from file://.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import functools
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import page as PG

DEMO_DIR = Path(__file__).resolve().parents[1] / "demo"
SAFE = re.compile(r"^[\w.-]+$")


def load(run_dir: Path) -> dict:
    p = run_dir / "report.json"
    if not p.exists():
        raise SystemExit(f"no report.json in {run_dir} — run `python -m hotmic check <file.mp4> --out {run_dir}` first")
    return json.loads(p.read_text())


def media_paths(rep: dict, run_dir: Path) -> dict[str, Path]:
    """original / clean video files for this result, if they are on this machine."""
    app = rep.get("app") or {}
    out = {}
    for key, cands in (("original", [app.get("original_file"), app.get("original_url"), app.get("source_path")]),
                       ("clean", [app.get("clean_file"), app.get("clean_url"), rep.get("clean_copy")])):
        for c in cands:
            if c and "://" not in c and ".." not in Path(c).parts:
                p = Path(c) if Path(c).is_absolute() else run_dir / c
                if p.exists() and p.suffix.lower() == ".mp4":
                    out[key] = p
                    break
    return out


def send_to_outbox(rep: dict, run_dir: Path, outbox: Path) -> Path:
    app = rep.get("app") or {}
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    box = outbox / stamp
    box.mkdir(parents=True, exist_ok=True)
    report = PG.recipient_report(rep)
    clean = media_paths(rep, run_dir).get("clean")
    attach = clean.name if clean else (rep.get("clean_copy") or "(clean copy not on this machine)")
    (box / "message.txt").write_text(
        f"To: {app.get('to', 'client@example.com')}\nSubject: {app.get('subject', 'Recap and recording from today')}\n"
        f"Attachment: {attach}\n\nHi,\n\nHere is the recording from today.\n\n{report}")
    (box / "recipient-report.txt").write_text(report)
    if clean:
        shutil.copy2(clean, box / clean.name)
    return box


def make_handler(rep: dict, run_dir: Path, outbox: Path):
    media = media_paths(rep, run_dir)
    app = rep.setdefault("app", {})
    if "original" in media:
        app["original_url"] = "media/original.mp4"
    if "clean" in media:
        app["clean_url"] = "media/clean.mp4"

    class Handler(BaseHTTPRequestHandler):
        server_version = "HotMic"

        def log_message(self, fmt, *args):   # one short line per request
            print(f"  {self.command} {self.path} → {args[1] if len(args) > 1 else ''}")

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _file(self, p: Path, ctype: str):
            size = p.stat().st_size
            rng = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
            if rng and (rng.group(1) or rng.group(2)):
                a = int(rng.group(1)) if rng.group(1) else max(0, size - int(rng.group(2)))
                b = int(rng.group(2)) if rng.group(1) and rng.group(2) else size - 1
                b = min(b, size - 1)
                with p.open("rb") as fh:
                    fh.seek(a)
                    data = fh.read(b - a + 1)
                return self._send(206, data, ctype, {"Content-Range": f"bytes {a}-{b}/{size}", "Accept-Ranges": "bytes"})
            return self._send(200, p.read_bytes(), ctype, {"Accept-Ranges": "bytes"})

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                return self._send(200, PG.render(rep, mode="server").encode(), "text/html; charset=utf-8")
            if path == "/report.json":
                return self._send(200, json.dumps(rep, ensure_ascii=False).encode(), "application/json")
            if path.startswith("/frames/") and SAFE.match(path[8:]) and path.endswith(".jpg"):
                p = run_dir / "frames" / path[8:]
                if p.exists():
                    return self._file(p, "image/jpeg")
            if path in ("/media/original.mp4", "/media/clean.mp4"):
                p = media.get(path[7:-4])
                if p:
                    return self._file(p, "video/mp4")
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if self.path.split("?", 1)[0] != "/send":
                return self._send(404, b"not found", "text/plain")
            box = send_to_outbox(rep, run_dir, outbox)
            print(f"  sent to the outbox: {box}")
            return self._send(200, json.dumps({"path": str(box)}).encode(), "application/json")

    return Handler


def serve(run_dir: Path | None, *, demo: bool = False, host: str = "127.0.0.1", port: int = 8765,
          outbox: Path | None = None) -> None:
    if demo:
        return serve_static(DEMO_DIR, host=host, port=port)
    run_dir = Path(run_dir).resolve()
    rep = load(run_dir)
    outbox = Path(outbox or (Path.cwd() / "outbox" if demo else run_dir / "outbox")).resolve()
    httpd = ThreadingHTTPServer((host, port), make_handler(rep, run_dir, outbox))
    kind = "replay of a recorded run (no API key, no model calls)" if rep.get("replayed") else "check result"
    print(f"Hot Mic — {kind}: {run_dir}")
    print(f"Open http://{host}:{port}/  ·  Send writes to {outbox}  ·  Ctrl+C to stop")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def serve_static(root: Path, *, host: str = "127.0.0.1", port: int = 8765) -> None:
    """The bundled replay (hotmic/demo) as plain files: no key, no model calls, Send only shows the sent screen."""
    if not (root / "index.html").exists():
        raise SystemExit(f"no replay in {root}")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

    httpd = ThreadingHTTPServer((host, port), functools.partial(Quiet, directory=str(root)))
    print("Hot Mic — replay of recorded runs (no API key, no model calls)")
    print(f"Open http://{host}:{port}/  ·  Ctrl+C to stop")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def copy_demo(dest: Path) -> Path:
    dest = Path(dest).resolve()
    if not (DEMO_DIR / "index.html").exists():
        raise SystemExit(f"no replay in {DEMO_DIR}")
    shutil.copytree(DEMO_DIR, dest, dirs_exist_ok=True)
    return dest


def export(run_dir: Path, dest: Path, *, original: Path | None = None, clean: Path | None = None,
           note: str | None = None, with_media: bool = True, tabs=None) -> Path:
    """A static copy of the screen: index.html + report.json + frames/ + media/ + recipient-report.txt.
    Relative paths only; works from file:// and on any static host. The send button only shows the sent
    screen."""
    run_dir, dest = Path(run_dir).resolve(), Path(dest).resolve()
    rep = json.loads(json.dumps(load(run_dir)))
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "frames").mkdir(exist_ok=True)
    for f in (run_dir / "frames").glob("*.jpg"):
        shutil.copy2(f, dest / "frames" / f.name)
    app = rep.setdefault("app", {})
    for k in ("source_path", "original_url", "clean_url", "original_file", "clean_file"):
        app.pop(k, None)
    have = media_paths(load(run_dir), run_dir)
    original, clean = original or have.get("original"), clean or have.get("clean")
    if not with_media:
        original = clean = None
    if original or clean:
        (dest / "media").mkdir(exist_ok=True)
    if original:
        shutil.copy2(original, dest / "media" / Path(app.get("original_name") or original.name).name)
        app["original_url"] = f"media/{Path(app.get('original_name') or original.name).name}"
    if clean:
        name = rep.get("clean_copy") or clean.name
        shutil.copy2(clean, dest / "media" / name)
        app["clean_url"] = f"media/{name}"
    rep["replayed"] = True
    if note:
        app["replay_note"] = note
    (dest / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    (dest / "recipient-report.txt").write_text(PG.recipient_report(rep))
    (dest / "index.html").write_text(PG.render(rep, mode="static", tabs=tabs))
    return dest


DEMO_TABS = (("normal", "Normal run", "Re-check clean on round 1."),
             ("stress", "Stress test",
              "The mute for the spoken password is shifted on purpose to mimic timestamp drift; the re-check catches it."))


def export_demo(runs: dict[str, Path], dest: Path, *, note: str | None = None) -> Path:
    """Several replayed runs as one static site: dest/<slug>/index.html each, linked by tabs; dest/index.html
    opens the first. runs: {"normal": DIR, "stress": DIR} (stress is optional)."""
    dest = Path(dest).resolve()
    present = [t for t in DEMO_TABS if t[0] in runs]
    for slug, _, _ in present:
        tabs = [{"label": lab, "href": f"../{s}/index.html", "on": s == slug, "note": nt} for s, lab, nt in present] \
            if len(present) > 1 else None
        export(runs[slug], dest / slug, note=note, tabs=tabs)
    first = present[0][0]
    (dest / "index.html").write_text(
        f'<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta http-equiv="refresh" content="0; url={first}/index.html">'
        f'<title>Hot Mic — replay</title></head><body><a href="{first}/index.html">Open the Hot Mic replay</a></body></html>')
    return dest
