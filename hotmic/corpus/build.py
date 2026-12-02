"""Build the Hot Mic corpus: plant synthetic canaries into our demo videos, stage two internal meetings,
and write the ground truth (data/canaries.json + data/CANARIES.md).

Light steps (TTS with macOS `say`, Pillow drawing, numpy mixing) run here; every ffmpeg step runs on the
job queue through ember_core.media.run (heavy=True).

    python -m hotmic.corpus.build plan      # print the ffmpeg commands, run nothing heavy
    python -m hotmic.corpus.build all       # tts → narration → mix → render → encode → truth
"""
from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

from ember_core import media
from ember_core.keys import PROJECT_DIR

import importlib

from . import render, spec

LANE = "CT2911-EMBER-HOTMIC"
SET = "dev"
SR = 16000
MEDIA = PROJECT_DIR / "media" / "hotmic"
SRC, WORK, OUT = MEDIA / "src", MEDIA / "work" / "corpus", MEDIA / "corpus"
DATA = Path(__file__).resolve().parents[1] / "data"


def use_set(name: str):
    """dev = spec.py (data/, media/hotmic/corpus) · holdout = spec_holdout.py (data/holdout/, corpus/holdout) ·
    ho2 = spec_ho2.py (data/ho2/, corpus/ho2)."""
    global spec, WORK, OUT, DATA, SET
    SET = name
    if name == "holdout":
        spec = importlib.import_module(".spec_holdout", __package__)
        WORK, OUT = MEDIA / "work" / "corpus-holdout", MEDIA / "corpus" / "holdout"
        DATA = Path(__file__).resolve().parents[1] / "data" / "holdout"
        render.spec = importlib.import_module(".spec", __package__)   # overlay renderers keep their own constants
    if name == "ho2":
        spec = importlib.import_module(".spec_ho2", __package__)
        WORK, OUT = MEDIA / "work" / "corpus-ho2", MEDIA / "corpus" / "ho2"
        DATA = Path(__file__).resolve().parents[1] / "data" / "ho2"
        render.spec = importlib.import_module(".spec", __package__)
MEETING_FPS = 5


# ---- audio helpers -------------------------------------------------------------------------------------
def tts(text: str, voice: str, path: Path) -> np.ndarray:
    """Cached by file name; a sidecar .txt keeps voice + text, so an edited line is spoken again.
    (A cached file without a sidecar is trusted once and gets its sidecar.)"""
    side = path.with_suffix(".txt")
    want = f"{voice}\n{text}"
    if path.exists() and side.exists() and side.read_text() != want:
        path.unlink()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["say", "-v", voice, "-o", str(path), f"--data-format=LEI16@{SR}", text], check=True)
    side.write_text(want)
    return read_wav(path)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def write_wav(path: Path, x: np.ndarray):
    path.parent.mkdir(parents=True, exist_ok=True)
    y = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(y.tobytes())


def r3(x: float) -> float:
    return round(float(x), 3)


# ---- demos ---------------------------------------------------------------------------------------------
def narration_cmd(rec: str) -> list[str]:
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(SRC / spec.DEMOS[rec]["src"]),
            "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(WORK / f"narr_{rec}.wav")]


def demo_canaries(rec: str) -> list[dict]:
    return [c for c in spec.DEMO_CANARIES if c["rec"] == rec]


def mix_demo(rec: str) -> list[dict]:
    """Duck the narration under each planted line and add the line. Returns canaries with exact times."""
    narr = read_wav(WORK / f"narr_{rec}.wav")
    voice = getattr(spec, "DEMO_VOICE", "Samantha")
    out, truth = narr.copy(), []
    for c in demo_canaries(rec):
        c = dict(c)
        if c["kind"].startswith("spoken"):
            line = tts(c["tts"], voice, WORK / f"tts_{c['id']}.wav")
            a = int(c["start"] * SR)
            b = a + len(line)
            pad = int(0.25 * SR)
            out[max(a - pad, 0):b + pad] *= 0.22          # the narrator drops under the colleague
            out[a:b] += 0.9 * line[: max(0, min(len(line), len(out) - a))]
            c["end"] = r3(c["start"] + len(line) / SR)
        truth.append(c)
    write_wav(WORK / f"mix_{rec}.wav", out)
    return truth


def demo_overlays(rec: str) -> list[tuple[Path, dict]]:
    res = []
    for c in demo_canaries(rec):
        if "overlay" in c:
            name, x, y = c["overlay"]
            p = WORK / f"ov_{c['id']}.png"
            render.overlay(name, c).save(p)
            res.append((p, c))
    return res


def demo_encode_cmd(rec: str, overlays: list[tuple[Path, dict]]) -> list[str]:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(SRC / spec.DEMOS[rec]["src"]),
            "-i", str(WORK / f"mix_{rec}.wav")]
    chain, last = [], "0:v"
    for k, (p, c) in enumerate(overlays):
        argv += ["-i", str(p)]
        _, x, y = c["overlay"]
        tag = f"v{k}"
        chain.append(f"[{last}][{k + 2}:v]overlay={x}:{y}:enable='between(t,{c['start']},{c['end']})'[{tag}]")
        last = tag
    argv += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "1:a",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(OUT / f"{rec}.mp4")]
    return argv


# ---- meetings ------------------------------------------------------------------------------------------
def layout_meeting(key: str) -> dict:
    """Place every line on the timeline, follow joins/leaves/shares, return audio, scenes and canaries."""
    m = spec.MEETINGS[key]
    people = m["people"]
    present = [p for p in people if p not in m.get("late", ())]   # "late": not in the call at the start (ho2)
    share = None
    t, gap = 1.0, 0.55
    audio = np.zeros(int(400 * SR), dtype=np.float32)
    scenes, canaries, toast_next = [], [], None
    open_screen = {}           # canary id -> dict, closed when the share changes
    last_external_leave = None
    for i, (who, text, events) in enumerate(m["lines"]):
        line = tts(text, people[who]["voice"], WORK / f"tts_{key}_{i:02d}.wav")
        start, end = t, t + len(line) / SR
        for ev in events:
            if ev[0] == "join":
                present.append(ev[1])
                toast_next = f"{ev[1]} ({people[ev[1]]['org']}) joined the meeting"
                if people[ev[1]]["org"] != spec.HOME_ORG:
                    last_external_leave = None
        for ev in events:
            if ev[0] in ("share", "unshare"):
                for cid, c in list(open_screen.items()):
                    c["end"] = r3(start)
                    open_screen.pop(cid)
                share = ev[1] if ev[0] == "share" else None
        for ev in events:
            if ev[0] == "canary":
                _, cid, kind, value = ev
                c = {"id": cid, "rec": key, "kind": kind, "value": value, "start": r3(start), "speaker": who}
                if kind.startswith("spoken"):
                    c["end"] = r3(end)
                elif kind.endswith("on_screen"):
                    c["scene"] = share
                    open_screen[cid] = c
                elif kind == "after_guest":
                    c["start"] = r3(last_external_leave)   # end set after the timeline is known
                canaries.append(c)
        a = int(start * SR)
        audio[a:a + len(line)] += 0.85 * line
        scenes.append({"t0": r3(start), "t1": r3(end + gap), "present": list(present), "active": who,
                       "share": share, "toast": toast_next})
        toast_next = None
        # a "joined" toast set at line start belongs to this line's scene (already appended above)
        for ev in events:
            if ev[0] == "leave":
                present.remove(ev[1])
                toast_next = f"{ev[1]} ({people[ev[1]]['org']}) left the meeting"
                if not any(people[p]["org"] != spec.HOME_ORG for p in present):
                    last_external_leave = end + gap / 2
        t = end + gap
    total = t + 2.0
    scenes.append({"t0": r3(t), "t1": r3(total), "present": list(present), "active": None, "share": share,
                   "toast": toast_next})
    for c in open_screen.values():
        c["end"] = r3(total)
    for c in canaries:
        if c["kind"] == "after_guest":
            c["end"] = r3(total)
    audio = audio[: int(total * SR)]
    rng = np.random.default_rng(7)
    audio += rng.normal(0, 0.0025, len(audio)).astype(np.float32)   # room noise floor
    return {"key": key, "dur": r3(total), "audio": audio, "scenes": scenes, "canaries": canaries,
            "last_external_leave": r3(last_external_leave) if last_external_leave else None}


def meeting_frames(lay: dict) -> list[tuple[Path, float]]:
    m = spec.MEETINGS[lay["key"]]
    res = []
    for k, s in enumerate(lay["scenes"]):
        mins, secs = divmod(int(s["t0"]), 60)
        im = render.meeting_frame(m, s["present"], s["active"], s["share"], s["toast"], f"{mins:02d}:{secs:02d}")
        p = WORK / f"{lay['key']}_scene{k:02d}.png"
        im.save(p)
        res.append((p, s["t1"] - s["t0"]))
    return res


def meeting_encode_cmd(key: str, frames: list[tuple[Path, float]]) -> list[str]:
    argv = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for p, d in frames:
        argv += ["-loop", "1", "-framerate", str(MEETING_FPS), "-t", f"{d:.3f}", "-i", str(p)]
    argv += ["-i", str(WORK / f"{key}.wav")]
    n = len(frames)
    fc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0,format=yuv420p[v]"
    argv += ["-filter_complex", fc, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "24", "-r", str(MEETING_FPS), "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
             str(OUT / f"{key}.mp4")]
    return argv


# ---- ground truth --------------------------------------------------------------------------------------
def write_truth(recs: dict, canaries: list[dict]):
    DATA.mkdir(parents=True, exist_ok=True)
    keep = ("id", "rec", "kind", "start", "end", "value", "speaker", "scene", "tts")
    rows = [{k: c[k] for k in keep if k in c} for c in sorted(canaries, key=lambda c: c["id"])]
    for c, src in zip(rows, sorted(canaries, key=lambda c: c["id"])):
        if "overlay" in src:
            name, x, y = src["overlay"]
            w, h = render.overlay(name, src).size
            c["box_px"] = [x, y, x + w, y + h]
            c["frame"] = [1920, 1080]
    doc = {"recordings": recs, "canaries": rows, "hard_negatives": spec.HARD_NEGATIVES,
           "note": "All canaries are synthetic: network test card numbers, the AWS documentation example key, "
                   "made-up passwords and tokens. Carriers: our published demo videos and staged TTS meetings."}
    (DATA / "canaries.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    md = ["# Hot Mic corpus — planted canaries (ground truth)", "",
          "Generated by `python -m hotmic.corpus.build all`. **Every secret here is synthetic** (network test card "
          "numbers, the AWS docs example key, made-up passwords/tokens). Carriers are our own published hackathon "
          "demo videos and two staged internal meetings voiced by macOS TTS — no client data, no real voices of "
          "other people.", "", "## Recordings", "", "| id | what | seconds | canaries |", "|---|---|---|---|"]
    for r, v in recs.items():
        md.append(f"| {r} | {v['title']} | {v['dur']} | {sum(1 for c in rows if c['rec'] == r)} |")
    md += ["", f"Total: {sum(v['dur'] for v in recs.values()):.1f} s "
               f"({sum(v['dur'] for v in recs.values()) / 60:.1f} min), {len(rows)} canaries.", "",
           "## Canaries", "", "| id | rec | kind | start s | end s | value |", "|---|---|---|---|---|---|"]
    for c in rows:
        md.append(f"| {c['id']} | {c['rec']} | {c['kind']} | {c['start']} | {c['end']} | `{c['value']}` |")
    md += ["", "## Hard negatives (must not be confirmed)", ""] + [f"- {h}" for h in spec.HARD_NEGATIVES]
    (DATA / "CANARIES.md").write_text("\n".join(md) + "\n")


# ---- driver --------------------------------------------------------------------------------------------
def main(argv: list[str]):
    if "--set" in argv:
        i = argv.index("--set")
        use_set(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    step = argv[0] if argv else "plan"
    for d in (WORK, OUT):
        d.mkdir(parents=True, exist_ok=True)
    heavy = step != "plan"

    def run(cmd, timeout="20m"):
        if not heavy:
            print(" ".join(cmd[:12]), "…" if len(cmd) > 12 else "")
            return
        media.run(cmd, lane=LANE, timeout=timeout)

    recs, truth = {}, []
    for rec in spec.DEMOS:
        if not (WORK / f"narr_{rec}.wav").exists():
            run(narration_cmd(rec), "10m")
        if heavy:
            truth += mix_demo(rec)
            ovs = demo_overlays(rec)
            if step in ("all", "encode") and not (OUT / f"{rec}.mp4").exists():
                run(demo_encode_cmd(rec, ovs), "30m")
        recs[rec] = {"title": spec.DEMOS[rec]["title"], "dur": spec.DEMOS[rec]["dur"], "source": "published demo"}
    for key in spec.MEETINGS:
        lay = layout_meeting(key)
        write_wav(WORK / f"{key}.wav", lay["audio"])
        frames = meeting_frames(lay)
        if step in ("all", "encode") and not (OUT / f"{key}.mp4").exists():
            run(meeting_encode_cmd(key, frames), "20m")
        truth += lay["canaries"]
        recs[key] = {"title": spec.MEETINGS[key]["title"], "dur": lay["dur"], "source": "staged meeting (TTS)",
                     "last_external_leave": lay["last_external_leave"]}
    for rec, v in spec.CLEAN.items():
        recs[rec] = {"title": v["title"], "dur": v["dur"], "source": "published demo (clean)"}
    if heavy:
        write_truth(recs, truth)
        print(json.dumps({"canaries": len(truth), "recordings": len(recs)}))


if __name__ == "__main__":
    main(sys.argv[1:])
