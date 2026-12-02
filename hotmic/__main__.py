"""Hot Mic — hold a meeting recording before it leaves, remove what should not leave, re-check the clean copy.

    python -m hotmic check <file.mp4> [--out DIR]      # needs a Meta Model API key (META_MODEL_API_KEY) and ffmpeg
    python -m hotmic serve <DIR>                        # the screen for that result: http://127.0.0.1:8765/
    python -m hotmic serve --demo                       # a recorded run, replayed: no key, no model calls
    python -m hotmic export --demo <DEST>               # the replay as a static folder (index.html), no server
    python -m hotmic recap <clean.mp4> --report <DIR>/report.json   # add the client recap to a finished check
    python -m hotmic transcribe <clean.mp4> --report <DIR>/report.json [--out transcript.json]
    python -m hotmic transcript-eval --approach whole chunks --meetings mtgA mtgB --work <DIR>
    python -m hotmic notes <clean.mp4> --report <DIR>/report.json   # recap + decisions + action items (notes.json)
    python -m hotmic leak-check <export folder> --report <report.json of the original> [--out leak-check.txt]
    python -m hotmic mcp --root <DIR of check folders>  # agents: MCP server on stdio (transcript and notes only through the gate)
    python -m hotmic agent <tool> --root <DIR> [--meeting ID]   # the same tools, JSON on stdout
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m hotmic", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check one recording: findings, clean copy, re-check, report")
    c.add_argument("recording", type=Path)
    c.add_argument("--out", type=Path, help="output folder (default: <recording>-hotmic next to it)")
    c.add_argument("--title", help="shown on the screen (default: the file name)")
    c.add_argument("--date", help="shown on the screen (default: the file date)")
    c.add_argument("--to", default="client@example.com", help="recipient shown on the held email")
    c.add_argument("--subject", default="Recap and recording from today")
    c.add_argument("--internal-org", action="append", help="your organisation as shown on video tiles (repeatable)")
    c.add_argument("--lane", default=None, help="spend-log name for this run")
    c.add_argument("--budget", default=None, help="hard stop for this run in USD (default 1.00)")
    c.add_argument("--stress-shift", type=float, default=0.0, metavar="S",
                   help="stress test: shift the mute of every spoken secret S seconds later (mimics timestamp drift); "
                        "the re-check has to catch it. Default 0")
    c.add_argument("--findings-from", type=Path, metavar="DIR",
                   help="reuse the findings of an earlier check of the same recording (no new detection); "
                        "only the clean copy and its re-check are made again")
    c.add_argument("--recap", action="store_true",
                   help="also write the client recap with Ember from the clean copy (checked by code; off by default)")
    c.add_argument("--notes", action="store_true",
                   help="also write notes.json (recap, decisions, action items) with Ember from the clean copy, "
                        "every field checked by code; off by default")
    c.add_argument("--tight-start", action="store_true", help=argparse.SUPPRESS)
    c.add_argument("--queue", action="store_true", help=argparse.SUPPRESS)   # internal: ffmpeg on my job queue

    s = sub.add_parser("serve", help="open the screen for a check result (local only)")
    s.add_argument("dir", nargs="?", type=Path)
    s.add_argument("--demo", action="store_true", help="replay the recorded demo run (no key, no model calls)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--outbox", type=Path, help="where Send writes (default: <DIR>/outbox, or ./outbox for --demo)")

    r = sub.add_parser("recap", help="write the client recap from the clean copy of a finished check")
    r.add_argument("clean", type=Path, help="the clean copy (<name>.clean.mp4)")
    r.add_argument("--report", type=Path, required=True, help="report.json of that check (updated in place)")
    r.add_argument("--lane", default=None, help="spend-log name (default: env HOTMIC_LANE)")
    r.add_argument("--budget", default=None, help="hard stop for this lane in USD (default: env HOTMIC_LANE_BUDGET)")

    t = sub.add_parser("transcribe", help="write transcript.json from the clean copy of a finished check")
    t.add_argument("clean", type=Path, help="the clean copy (<name>.clean.mp4)")
    t.add_argument("--report", type=Path, required=True, help="report.json of that check (read only)")
    t.add_argument("--out", type=Path, help="default: transcript.json next to report.json")
    t.add_argument("--approach", choices=("whole", "chunks"), default=None)
    t.add_argument("--work", type=Path, help="where the 60 s pieces are cut (default: next to the clip)")
    t.add_argument("--lane", default=None)
    t.add_argument("--budget", default=None)

    v = sub.add_parser("transcript-eval", help="measure the transcript on the staged meetings (originals vs script)")
    v.add_argument("--approach", nargs="+", choices=("whole", "chunks"), default=["chunks"])
    v.add_argument("--meetings", nargs="+", default=["mtgA", "mtgB", "mtgC", "mtgD", "mtgE", "mtgF"])
    v.add_argument("--work", type=Path, required=True, help="cache of Ember answers and cut pieces")
    v.add_argument("--out", type=Path, default=None, help="markdown result (a .json sits next to it)")
    v.add_argument("--note", default="")
    v.add_argument("--lane", default=None)
    v.add_argument("--budget", default=None)
    n = sub.add_parser("notes", help="write notes.json (recap, decisions, action items) from the clean copy")
    n.add_argument("clean", type=Path, help="the clean copy (<name>.clean.mp4)")
    n.add_argument("--report", type=Path, required=True, help="report.json of that check")
    n.add_argument("--out", type=Path, help="where notes.json goes (default: next to report.json, which is then "
                                            "updated; another folder leaves the report untouched)")
    n.add_argument("--lane", default=None, help="spend-log name (default: env HOTMIC_LANE)")
    n.add_argument("--budget", default=None, help="hard stop for this lane in USD (default: env HOTMIC_LANE_BUDGET)")
    k = sub.add_parser("leak-check", help="look in an exported folder (html, json, txt) for anything of the original")
    k.add_argument("folder", type=Path, help="the export folder")
    k.add_argument("--report", type=Path, required=True, help="report.json of the ORIGINAL check (read only)")
    k.add_argument("--out", type=Path, help="default: leak-check.txt in the export folder")
    m = sub.add_parser("mcp", help="MCP server on stdio: checked transcript and notes for agents (gate: re-check clean)")
    m.add_argument("--root", type=Path, required=True, help="folder that holds the check folders")

    g = sub.add_parser("agent", help="call one agent tool and print its JSON (same code as the MCP server)")
    g.add_argument("tool", choices=("list_meetings", "get_check_status", "get_transcript", "get_notes", "get_action_items"))
    g.add_argument("--root", type=Path, required=True, help="folder that holds the check folders")
    g.add_argument("--meeting", help="id of the meeting (its folder name); not needed for list_meetings")

    e = sub.add_parser("export", help="write the screen as a static folder (works from file://)")
    e.add_argument("dest", type=Path)
    e.add_argument("--demo", action="store_true", help="export the recorded demo run")
    e.add_argument("--from", dest="src", type=Path, help="export this check result folder instead")
    e.add_argument("--stress", type=Path, help="with --from: a second run shown as the 'Re-check stress test' tab")
    e.add_argument("--original", type=Path, help="video to play as the original (e.g. a smaller copy)")
    e.add_argument("--clean", type=Path, help="video to play as the clean copy")
    e.add_argument("--note", help="replay label shown on the page")
    e.add_argument("--no-media", action="store_true", help="leave the videos out (page and frames only)")

    a = ap.parse_args(argv)
    if a.cmd == "check":
        from .app.check import DEFAULT_BUDGET, DEFAULT_LANE, check
        from .scan import INTERNAL_ORGS
        out = a.out or a.recording.with_name(a.recording.stem + "-hotmic")
        check(a.recording, out, title=a.title, date=a.date, to=a.to, subject=a.subject,
              internal_orgs=tuple(a.internal_org) if a.internal_org else INTERNAL_ORGS, heavy=a.queue,
              lane=a.lane or DEFAULT_LANE, budget=a.budget or DEFAULT_BUDGET, tight_start=a.tight_start,
              stress_shift=a.stress_shift, findings_from=a.findings_from, recap=a.recap, notes=a.notes)
        return 0
    if a.cmd == "recap":
        import os

        from ember_core import EmberClient

        from .recap import recap_folder
        from .scan import LANE, LANE_BUDGET
        ember = EmberClient(lane=a.lane or os.environ.get("HOTMIC_LANE", LANE),
                            lane_budget_usd=a.budget or os.environ.get("HOTMIC_LANE_BUDGET", LANE_BUDGET))
        recap_folder(a.clean, a.report, ember)
        return 0
    if a.cmd in ("transcribe", "transcript-eval"):
        import os

        from ember_core import EmberClient

        from .scan import LANE, LANE_BUDGET
        ember = EmberClient(lane=a.lane or os.environ.get("HOTMIC_LANE", LANE),
                            lane_budget_usd=a.budget or os.environ.get("HOTMIC_LANE_BUDGET", LANE_BUDGET))
        if a.cmd == "transcribe":
            from .transcribe import DEFAULT_APPROACH, transcribe_folder
            code, _ = transcribe_folder(a.clean, a.report, ember, out=a.out, approach=a.approach or DEFAULT_APPROACH,
                                        work=a.work)
            return code
        from .transcript_eval import main as tmain
        tmain(a.approach, a.meetings, a.work, a.out, ember=ember, note=a.note)
        return 0
    if a.cmd == "notes":
        import os

        from ember_core import EmberClient

        from .notes import notes_folder
        from .scan import LANE, LANE_BUDGET
        ember = EmberClient(lane=a.lane or os.environ.get("HOTMIC_LANE", LANE),
                            lane_budget_usd=a.budget or os.environ.get("HOTMIC_LANE_BUDGET", LANE_BUDGET))
        notes_folder(a.clean, a.report, ember, out=a.out)
        return 0
    if a.cmd == "leak-check":
        from .leakcheck import run
        return run(a.folder, a.report, a.out)
    if a.cmd == "mcp":
        from .agent import serve as serve_mcp
        serve_mcp(a.root)
        return 0
    if a.cmd == "agent":
        import json

        from .agent import call
        out = call(a.tool, a.root, a.meeting)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0 if out.get("status") not in ("error", "not_found") else 1
    if a.cmd == "serve":
        from .app.server import serve
        if not a.demo and not a.dir:
            ap.error("give a check result folder, or --demo")
        serve(a.dir, demo=a.demo, host=a.host, port=a.port, outbox=a.outbox)
        return 0
    if a.cmd == "export":
        from .app.server import copy_demo, export, export_demo
        if a.demo:
            dest = copy_demo(a.dest)
        elif a.src and a.stress:
            dest = export_demo({"normal": a.src, "stress": a.stress}, a.dest, note=a.note)
        elif a.src:
            dest = export(a.src, a.dest, original=a.original, clean=a.clean, note=a.note, with_media=not a.no_media)
        else:
            ap.error("give --demo or --from <check result folder>")
        print(f"static replay written: {dest / 'index.html'}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
