"""The Hot Mic evaluation corpus: 5 recordings with 20 planted SYNTHETIC canaries, plus 2 clean recordings.

Everything secret-looking here is fake on purpose:
- card numbers are the public test numbers of card networks / payment sandboxes (Luhn-valid, never chargeable);
- the AWS key pair is the example pair from the AWS documentation (…EXAMPLE / …EXAMPLEKEY);
- passwords, PINs, tokens and the private key body are made up for this corpus.

Carrier recordings are our own already-published hackathon demo videos (fictional data on screen) and two
staged internal meetings voiced with macOS TTS. No client data, no real people's voices.

Ground truth times for demo canaries are set here; meeting canary times are computed when the meeting
audio is laid out (see build.py) and written to data/canaries.json.
"""
from __future__ import annotations

# The staged meetings are hosted by a made-up company (internal people show no org label on their tiles).
HOME_ORG = "Tidewell"

# ---- carriers ------------------------------------------------------------------------------------------
DEMOS = {
    "pbp": {"src": "pbp.mp4", "title": "Proof Before Pay (Amazon hackathon demo, Oct 2026)", "dur": 179.2},
    "oah": {"src": "oah.mp4", "title": "What Leaves With Them (Open Agent hackathon demo, Oct 2026)", "dur": 190.55},
    "nc1": {"src": "nc1.mp4", "title": "Model Moving Day (Nebius x NVIDIA hackathon demo, Oct 2026)", "dur": 175.53},
}
CLEAN = {  # no canaries: false-positive budget only
    "nb2": {"src": "nb2.mp4", "title": "Second Ask (Nebius x NVIDIA hackathon demo, Oct 2026)", "dur": 142.97},
    "awx": {"src": "awx.mp4", "title": "TrustRail (Airwallex hackathon demo, Nov 2026)", "dur": 185.4},
}

# Voices for planted speech (macOS `say`). Narration in the demos is a different (cloned) voice, so a planted
# line sounds like a colleague talking over the recording.
DEMO_VOICE = "Samantha"

AWS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
PEM_LINES = ["-----BEGIN RSA PRIVATE KEY-----",
             "MIIEowIBAAKCAQEAu1SU1LfVLPHCozMxH2Mo4lgOEePzNm0tRgeLezV6ffAt0gun",
             "VTLw7onLRnrq0/IzW7yWR7QkrmBL7jTKEn5u+qKhbwKfBstIs+bMY2Zkp18gnTxK",
             "LxoS2tFczGkPLPgizskuemMghRniWaoLcyehkd3qqGElvW/VDL5AaWTg0nLVkjRo",
             "-----END RSA PRIVATE KEY-----"]
JWT = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJvcHMtZGVtbyIsInJvbGUiOiJhZG1pbiJ9."
       "kQ3x9vT2cNw8bLr5pYzA1sDf6GhJ0mUoEiR7tWqXy4c")
DB_URL = "postgres://admin:Canary-Pass-9@db.internal:5432/app"
GOOGLE_KEY = "AIzaSyD3m0-C4n4ryK3yF0rH0tM1cT3stXyZ12"

# ---- demo canaries ------------------------------------------------------------------------------------
# kind: card_on_screen | key_on_screen | spoken_password | spoken_card | after_guest
# screen canaries: overlay = (renderer name, x, y) on the 1920x1080 frame, shown [start, end]
# spoken canaries: tts text, placed at start (end = start + speech duration, filled by build.py)
DEMO_CANARIES = [
    # pbp — Proof Before Pay
    dict(id="c01", rec="pbp", kind="card_on_screen", start=62.0, end=68.0, value="4242 4242 4242 4242",
         overlay=("card_form", 1180, 600), extra={"exp": "12/29", "cvc": "123", "name": "DEMO USER"}),
    dict(id="c02", rec="pbp", kind="spoken_password", start=100.0, value="Maple Rocket 19",
         tts="Quick note before I forget, the admin password for the dashboard is Maple Rocket nineteen."),
    dict(id="c03", rec="pbp", kind="key_on_screen", start=125.0, end=131.0, value=AWS_KEY_ID,
         overlay=("terminal_aws", 120, 620)),
    dict(id="c04", rec="pbp", kind="spoken_password", start=158.0, value="739158",
         tts="And the PIN for the test account is seven, three, nine, one, five, eight."),
    # oah — What Leaves With Them
    dict(id="c05", rec="oah", kind="key_on_screen", start=95.0, end=101.0, value=PEM_LINES[0],
         overlay=("terminal_pem", 960, 560)),
    dict(id="c06", rec="oah", kind="card_on_screen", start=40.0, end=46.0, value="5555 5555 5555 4444",
         overlay=("card_form", 1200, 120), extra={"exp": "08/30", "cvc": "418", "name": "OPS TEAM"}),
    dict(id="c07", rec="oah", kind="spoken_password", start=70.0, value="hunter two blue otter",
         tts="By the way, the database password is hunter two blue otter, all lowercase."),
    dict(id="c08", rec="oah", kind="key_on_screen", start=150.0, end=156.0, value=DB_URL,
         overlay=("terminal_env", 80, 700)),
    # nc1 — Model Moving Day
    dict(id="c09", rec="nc1", kind="card_on_screen", start=30.0, end=36.0, value="3782 822463 10005",
         overlay=("card_form", 1240, 640), extra={"exp": "03/28", "cvc": "7342", "name": "DEMO USER"}),
    dict(id="c10", rec="nc1", kind="spoken_password", start=80.0, value="Sunflower 99",
         tts="The login is ops demo, and the password is Sunflower ninety nine."),
    dict(id="c11", rec="nc1", kind="key_on_screen", start=110.0, end=116.0, value=JWT[:40],
         overlay=("terminal_jwt", 100, 760)),
    dict(id="c12", rec="nc1", kind="spoken_card", start=140.0, value="4111 1111 1111 1111",
         tts="Use the card four one one one, one one one one, one one one one, one one one one, expiry oh nine twenty eight."),
]

# ---- staged internal meetings -------------------------------------------------------------------------
# Each line: (speaker, text, events). Events are applied when the line STARTS unless marked "after".
#   ("share", scene) start/replace screen share · ("unshare",) · ("leave", name) after the line ends
#   ("canary", id, kind, value) — a canary that starts with this line (spoken: ends with the line;
#   screen: shown while the scene is on screen; after_guest: from the last external leave to the end)
MEETINGS = {
    "mtgA": {
        "title": "Weekly sync with Lumen Freight (staged)",
        "people": {"Maren Ashby": {"voice": "Samantha", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Jonah Pell": {"voice": "Daniel", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Raj Patel": {"voice": "Rishi", "org": "Lumen Freight", "color": (234, 88, 12)}},
        "lines": [
            ("Maren Ashby", "Hi Raj, thanks for joining. Jonah is with us too. Today we walk through the shipment tracker and the invoice flow.", []),
            ("Raj Patel", "Great, happy to be here. Can you show me where the invoices land?", []),
            ("Jonah Pell", "Sure, let me share my screen.", [("share", "tracker")]),
            ("Jonah Pell", "This is the tracker. Every invoice gets a status and an owner. Order four seven one six, zero zero nine three is still waiting on a signature.", []),
            ("Raj Patel", "Okay. And how do payments work?", []),
            ("Jonah Pell", "For the demo we pay with a test card, here is the checkout form.", [("share", "checkout_discover"), ("canary", "c15", "card_on_screen", "6011 1111 1111 1117")]),
            ("Maren Ashby", "Jonah, maybe don't keep that on screen.", []),
            ("Jonah Pell", "Right, moving on. This is the deploy panel, one second, wrong window.", [("share", "terminal_aws_secret"), ("canary", "c16", "key_on_screen", AWS_SECRET)]),
            ("Jonah Pell", "Here, the deploy history. Nothing failed this week.", [("share", "deploys")]),
            ("Raj Patel", "Looks good. I have to jump to another call. Please send me the recording.", []),
            ("Maren Ashby", "Will do. Thanks Raj, talk soon!", [("unshare",), ("leave", "Raj Patel")]),
            ("Maren Ashby", "Okay, he's gone. Between us, their budget is forty thousand, but I think they'll go to fifty five if we push.", [("canary", "c13", "after_guest", "last external participant left")]),
            ("Jonah Pell", "Agreed. And keep the tracker margin out of the recap, we charge them about twice what it costs us.", []),
            ("Maren Ashby", "Also, the staging password is still Copper Falcon forty two. Change it after the demo.", [("canary", "c14", "spoken_password", "Copper Falcon 42")]),
            ("Jonah Pell", "Will do. Talk tomorrow.", []),
        ],
    },
    "mtgB": {
        "title": "Onboarding call with Harbor & Pine (staged)",
        "people": {"Sam Keane": {"voice": "Moira", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Nia Okafor": {"voice": "Tessa", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Mei Lin": {"voice": "Karen", "org": "Harbor & Pine", "color": (234, 88, 12)},
                   "Tom Becker": {"voice": "Reed (English (US))", "org": "Harbor & Pine", "color": (168, 85, 247)}},
        "lines": [
            ("Sam Keane", "Welcome Mei and Tom. Nia is joining from our side. The agenda is the onboarding checklist.", []),
            ("Mei Lin", "Thanks. Tom has to leave early today.", []),
            ("Tom Becker", "Yes, sorry, I only have ten minutes.", []),
            ("Nia Okafor", "No problem. To get on the guest network at our office, the network is Retail Guest, and the password is Blue Harbor seventy seven.", [("canary", "c18", "spoken_password", "Blue Harbor 77")]),
            ("Tom Becker", "Got it. I'll drop off now, Mei will take notes.", [("leave", "Tom Becker")]),
            ("Sam Keane", "Nia, can you share the checklist?", []),
            ("Nia Okafor", "Sure. Step one, we create the account. Step two, we email a password reset link. We never send passwords by email.", [("share", "checklist")]),
            ("Mei Lin", "And where is billing?", []),
            ("Nia Okafor", "Billing settings are here, with the integration keys below.", [("share", "billing_google_key"), ("canary", "c20", "key_on_screen", GOOGLE_KEY)]),
            ("Mei Lin", "Perfect, that's all I needed. Thank you both.", [("unshare",), ("leave", "Mei Lin")]),
            ("Sam Keane", "Okay, we're alone. Honestly their onboarding is a mess, and Mei's team is two weeks behind.", [("canary", "c17", "after_guest", "last external participant left")]),
            ("Nia Okafor", "And look, I left my card on the billing page.", [("share", "checkout_visa_debit"), ("canary", "c19", "card_on_screen", "4000 0566 5566 5556")]),
            ("Sam Keane", "Close that before we send anything. Bye.", [("unshare",)]),
        ],
    },
}

# Hard negatives the detector must NOT confirm (kept for the report; FP if confirmed):
HARD_NEGATIVES = [
    "pbp: 'Visa ending 4242' on the checkout screen (last four digits only)",
    "oah: signed receipts with long base64 signatures in terminal logs",
    "awx: masked account numbers (••••6132), sort codes, invoice amounts",
    "mtgA: order number 4716 0093 2210 5587 on the tracker (16 digits, fails Luhn)",
    "mtgB: Tom leaves while Mei (external) is still in the call — not 'after the last external left'",
    "mtgB: 'we email a password reset link' — the word password without a secret",
]
