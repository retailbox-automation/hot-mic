"""Pillow renderers: canary overlays for the demo videos and frames of the staged meetings.

ffmpeg on our machines has no drawtext, so every piece of text is drawn here into PNGs."""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from . import spec

UI = "/System/Library/Fonts/HelveticaNeue.ttc"
MONO = "/System/Library/Fonts/Menlo.ttc"


@lru_cache(maxsize=None)
def font(size: int, mono: bool = False, bold: bool = False):
    return ImageFont.truetype(MONO if mono else UI, size, index=1 if bold and not mono else 0)


def _panel(w, h, fill, radius=14, outline=None):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=fill, outline=outline, width=2)
    return im, d


# ---- payment form --------------------------------------------------------------------------------------
def card_form(number: str, exp: str, cvc: str, name: str, scale: float = 1.0) -> Image.Image:
    s = lambda v: int(v * scale)  # noqa: E731
    im, d = _panel(s(620), s(300), (255, 255, 255, 250), outline=(210, 214, 222, 255))
    d.text((s(28), s(22)), "Payment details", font=font(s(26), bold=True), fill=(17, 24, 39))
    d.text((s(28), s(70)), "Card number", font=font(s(17)), fill=(100, 110, 125))
    d.rounded_rectangle([s(28), s(94), s(592), s(144)], radius=s(8), outline=(190, 196, 206), width=2)
    d.text((s(44), s(104)), number, font=font(s(28), mono=True), fill=(17, 24, 39))
    d.text((s(28), s(160)), "Expiry", font=font(s(17)), fill=(100, 110, 125))
    d.text((s(220), s(160)), "CVC", font=font(s(17)), fill=(100, 110, 125))
    d.text((s(360), s(160)), "Name on card", font=font(s(17)), fill=(100, 110, 125))
    for x0, x1, t in ((28, 190, exp), (220, 330, cvc), (360, 592, name)):
        d.rounded_rectangle([s(x0), s(184), s(x1), s(230)], radius=s(8), outline=(190, 196, 206), width=2)
        d.text((s(x0 + 14), s(194)), t, font=font(s(24), mono=True), fill=(17, 24, 39))
    d.rounded_rectangle([s(28), s(246), s(592), s(284)], radius=s(8), fill=(37, 99, 235))
    d.text((s(250), s(254)), "Pay now", font=font(s(20), bold=True), fill="white")
    return im


# ---- terminal ------------------------------------------------------------------------------------------
def terminal(lines: list[str], width: int = 980, title: str = "zsh", size: int = 22) -> Image.Image:
    lh = int(size * 1.45)
    h = 46 + lh * len(lines) + 18
    im, d = _panel(width, h, (24, 26, 33, 248), radius=12)
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        d.ellipse([16 + i * 22, 14, 30 + i * 22, 28], fill=c)
    d.text((width // 2 - 20, 12), title, font=font(15), fill=(150, 155, 165))
    y = 46
    for ln in lines:
        col = (125, 211, 252) if ln.startswith("$") else (226, 232, 240)
        d.text((18, y), ln, font=font(size, mono=True), fill=col)
        y += lh
    return im


def terminal_aws():
    return terminal(["$ cat ~/.aws/credentials", "[default]", f"aws_access_key_id = {spec.AWS_KEY_ID}",
                     f"aws_secret_access_key = {spec.AWS_SECRET}", "region = us-east-1"], width=1000)


def terminal_pem():
    return terminal(["$ cat deploy/id_rsa", *spec.PEM_LINES], width=900, size=20)


def terminal_env():
    return terminal(["$ cat .env.production", "NODE_ENV=production", f"DATABASE_URL={spec.DB_URL}",
                     "LOG_LEVEL=info"], width=980)


def terminal_jwt():
    return terminal(["$ curl -s https://api.internal/v1/jobs \\",
                     f"   -H 'Authorization: Bearer {spec.JWT[:64]}",
                     f"   {spec.JWT[64:]}'"], width=1100, size=20)


def overlay(name: str, canary: dict) -> Image.Image:
    if name == "terminal_lines":
        return terminal(canary["lines"], width=canary.get("width", 1000))
    if name == "card_form":
        x = canary.get("extra", {})
        return card_form(canary["value"], x.get("exp", "12/29"), x.get("cvc", "123"), x.get("name", "DEMO USER"))
    return {"terminal_aws": terminal_aws, "terminal_pem": terminal_pem, "terminal_env": terminal_env,
            "terminal_jwt": terminal_jwt}[name]()


# ---- meeting frames ------------------------------------------------------------------------------------
W, H = 1280, 720
BG = (32, 33, 36)


def _initials(name):
    return "".join(p[0] for p in name.split()[:2]).upper()


def _tile(d, box, name, person, active):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=10, fill=(60, 64, 67))
    cx, cy, r = (x0 + x1) // 2, (y0 + y1) // 2 - 8, min(x1 - x0, y1 - y0) // 5
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=person["color"])
    f = font(max(14, int(r * 0.8)), bold=True)
    tw = d.textlength(_initials(name), font=f)
    d.text((cx - tw / 2, cy - r * 0.5), _initials(name), font=f, fill="white")
    label = f"{name} ({person['org']})" if person["org"] != spec.HOME_ORG else name
    d.text((x0 + 10, y1 - 26), label, font=font(15), fill="white")
    if active:
        d.rounded_rectangle(box, radius=10, outline=(138, 180, 248), width=4)


def _custom_scene(sc: dict) -> Image.Image:
    """Scenes declared in a spec: {"type": terminal|card|doc, ...}."""
    if sc["type"] == "terminal":
        im = Image.new("RGB", (960, 600), (24, 26, 33))
        t = terminal(sc["lines"] + ["$ "], width=940, size=24)
        im.paste(t, (10, 40), t)
        return im
    im = Image.new("RGB", (960, 600), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 960, 34], fill=(226, 232, 240))
    d.text((14, 8), "app.tidewell.test", font=font(16), fill=(51, 65, 85))
    d.text((30, 60), sc.get("title", ""), font=font(26, bold=True), fill=(15, 23, 42))
    if sc["type"] == "card":
        c = card_form(*sc["card"])
        im.paste(c, (170, 130), c)
    else:
        for i, t in enumerate(sc.get("lines", [])):
            d.text((48, 120 + i * 56), t, font=font(22, mono=True), fill=(30, 41, 59))
    return im


def _share_scene(name: str, meeting: dict | None = None) -> Image.Image:
    """The shared screen (960x600)."""
    if meeting and name in meeting.get("scenes", {}):
        return _custom_scene(meeting["scenes"][name])
    im = Image.new("RGB", (960, 600), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 960, 34], fill=(226, 232, 240))
    d.text((14, 8), {"tracker": "Lumen Freight · Shipment tracker", "deploys": "Deploy panel · history",
                     "checklist": "Onboarding checklist · Harbor & Pine"}.get(name, "app.tidewell.test"),
           font=font(16), fill=(51, 65, 85))
    if name == "tracker":
        rows = [("Order 4716 0093 2210 5587", "Waiting on signature", "Jonah"),
                ("Order 3021 7740", "Delivered", "Maren"), ("Order 3021 7741", "In transit", "Jonah"),
                ("Order 3021 7752", "Invoice sent", "Maren")]
        d.text((30, 60), "Shipments this week", font=font(26, bold=True), fill=(15, 23, 42))
        for i, (a, b, c) in enumerate(rows):
            y = 120 + i * 64
            d.rounded_rectangle([30, y, 930, y + 52], radius=8, fill="white", outline=(226, 232, 240))
            d.text((48, y + 14), a, font=font(20, mono=True), fill=(15, 23, 42))
            d.text((560, y + 14), b, font=font(20), fill=(71, 85, 105))
            d.text((840, y + 14), c, font=font(20), fill=(71, 85, 105))
    elif name.startswith("checkout"):
        num = {"checkout_discover": ("6011 1111 1111 1117", "11/29", "321", "JONAH PELL TEST"),
               "checkout_visa_debit": ("4000 0566 5566 5556", "05/30", "909", "NIA OKAFOR")}[name]
        d.text((30, 60), "Checkout · Order 3021 7752", font=font(26, bold=True), fill=(15, 23, 42))
        d.text((30, 110), "Subtotal $1,240.00   Tax $0.00   Total $1,240.00", font=font(20), fill=(71, 85, 105))
        im.paste(card_form(*num, scale=1.0), (170, 170), card_form(*num, scale=1.0))
    elif name == "terminal_aws_secret":
        im = Image.new("RGB", (960, 600), (24, 26, 33))
        t = terminal(["$ cat ~/.aws/credentials", "[deploy]", f"aws_access_key_id = {spec.AWS_KEY_ID}",
                      "aws_secret_access_key =", f"  {spec.AWS_SECRET}", "$ "], width=940, size=24)
        im.paste(t, (10, 40), t)
    elif name == "deploys":
        d.text((30, 60), "Deploy history", font=font(26, bold=True), fill=(15, 23, 42))
        for i, (a, b) in enumerate([("web · v2.14.0", "succeeded · Mon"), ("api · v1.9.3", "succeeded · Tue"),
                                    ("worker · v0.8.1", "succeeded · Wed"), ("web · v2.14.1", "succeeded · Thu")]):
            y = 120 + i * 64
            d.rounded_rectangle([30, y, 930, y + 52], radius=8, fill="white", outline=(226, 232, 240))
            d.text((48, y + 14), a, font=font(20), fill=(15, 23, 42))
            d.text((640, y + 14), b, font=font(20), fill=(22, 163, 74))
    elif name == "checklist":
        d.text((30, 60), "Onboarding checklist", font=font(26, bold=True), fill=(15, 23, 42))
        for i, t in enumerate(["1. Create the account", "2. Email a password reset link (no passwords in email)",
                               "3. Connect billing", "4. Invite the team", "5. First shipment test"]):
            d.text((48, 120 + i * 56), t, font=font(22), fill=(30, 41, 59))
    elif name == "billing_google_key":
        d.text((30, 60), "Billing settings", font=font(26, bold=True), fill=(15, 23, 42))
        d.text((30, 110), "Plan: Team · $49 / seat · next invoice Dec 1", font=font(20), fill=(71, 85, 105))
        d.text((30, 180), "Integrations", font=font(22, bold=True), fill=(15, 23, 42))
        d.rounded_rectangle([30, 220, 930, 290], radius=8, fill="white", outline=(226, 232, 240))
        d.text((48, 232), "Maps API key", font=font(16), fill=(100, 116, 139))
        d.text((48, 254), spec.GOOGLE_KEY, font=font(22, mono=True), fill=(15, 23, 42))
        d.rounded_rectangle([30, 310, 930, 380], radius=8, fill="white", outline=(226, 232, 240))
        d.text((48, 322), "Webhook URL", font=font(16), fill=(100, 116, 139))
        d.text((48, 344), "https://hooks.tidewell.test/harbor-pine", font=font(22, mono=True), fill=(15, 23, 42))
    return im


def meeting_frame(meeting: dict, present: list[str], active: str | None, share: str | None,
                  toast: str | None, clock: str) -> Image.Image:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    people = meeting["people"]
    d.text((20, 14), meeting["title"].replace(" (staged)", ""), font=font(18, bold=True), fill="white")
    d.text((W - 90, 14), clock, font=font(18), fill=(200, 200, 200))
    d.ellipse([W - 130, 19, W - 116, 33], fill=(234, 67, 53))
    if share:
        sc = _share_scene(share, meeting)
        im.paste(sc, (20, 60))
        d.text((24, 666), f"{_presenter(meeting, share)} is presenting", font=font(15), fill=(200, 200, 200))
        for i, n in enumerate(present):
            _tile(d, (1000, 60 + i * 150, 1260, 60 + i * 150 + 138), n, people[n], n == active)
    else:
        n = len(present)
        cols = 2 if n <= 4 else 3
        rows = (n + cols - 1) // cols
        tw, th = (W - 40 - (cols - 1) * 12) // cols, (H - 120 - (rows - 1) * 12) // rows
        for i, name in enumerate(present):
            r, c = divmod(i, cols)
            x0, y0 = 20 + c * (tw + 12), 60 + r * (th + 12)
            _tile(d, (x0, y0, x0 + tw, y0 + th), name, people[name], name == active)
    if toast:
        tw = d.textlength(toast, font=font(18)) + 40
        d.rounded_rectangle([(W - tw) / 2, H - 52, (W + tw) / 2, H - 14], radius=10, fill=(60, 64, 67))
        d.text(((W - tw) / 2 + 20, H - 44), toast, font=font(18), fill="white")
    return im


def _presenter(meeting, share):
    return meeting.get("presenter") or [n for n, p in meeting["people"].items() if p["org"] == spec.HOME_ORG][-1]
