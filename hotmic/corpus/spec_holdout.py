"""Held-out set ho1 (made 2026-11-29, after the dev set was tuned): new canaries, new formats, new meeting scripts.
Ground truth is committed BEFORE the first Ember run; fixes found here go to the next version only.

All secrets are synthetic: card-network test numbers, made-up passwords and tokens. Carrier awx is our own
published demo (already reviewed; in the dev set it was only a clean negative). Meetings are staged TTS calls;
participant names and companies are invented.
"""
from __future__ import annotations

from .spec import HOME_ORG

DEMOS = {
    "awxH": {"src": "awx.mp4", "title": "TrustRail demo with planted canaries (held-out)", "dur": 185.4},
}
CLEAN: dict = {}
DEMO_VOICE = "Shelley (English (US))"

SERVICE_TOKEN = "Zq8vN3rT6yLm2XbW9cKp4HdS7jFg1AeU"
HEX_KEY = "7c3f9a2e5b8d1f4a6c9e2b7d0a3f5e8c"
YAML_PASSWORD = "Indigo-Lantern-58"

DEMO_CANARIES = [
    dict(id="h09", rec="awxH", kind="card_on_screen", start=20.0, end=26.0, value="4012 8888 8888 1881",
         overlay=("card_form", 1200, 680), extra={"exp": "04/31", "cvc": "552", "name": "AP TEAM"}),
    dict(id="h10", rec="awxH", kind="spoken_password", start=75.0, value="Harbor Lights 22",
         tts="Sorry, one thing, the VPN password is Harbor Lights twenty two, I'll send it later."),
    dict(id="h11", rec="awxH", kind="key_on_screen", start=130.0, end=136.0, value=SERVICE_TOKEN,
         overlay=("terminal_lines", 90, 640),
         lines=["$ export SERVICE_TOKEN=" + SERVICE_TOKEN, "$ ./sync-payments --dry-run", "ok: 14 suppliers checked"]),
    dict(id="h12", rec="awxH", kind="password_on_screen", start=160.0, end=166.0, value=YAML_PASSWORD,
         overlay=("terminal_lines", 980, 560),
         lines=["$ cat config/smtp.yaml", "smtp:", "  host: mail.trustrail.test", "  user: alerts",
                f'  password: "{YAML_PASSWORD}"']),
]

MEETINGS = {
    "mtgC": {
        "title": "Design review with Northgate Labs (staged)",
        "people": {"Ines Calder": {"voice": "Flo (English (UK))", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Tobias Wren": {"voice": "Eddy (English (US))", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Hana Morita": {"voice": "Sandy (English (US))", "org": "Northgate Labs", "color": (234, 88, 12)}},
        "scenes": {
            "wallet": {"type": "card", "title": "Wallet · cards on file", "card": ("5105 1051 0510 5100", "02/30", "771", "T WREN")},
            "smtp_yaml": {"type": "terminal", "lines": ["$ cat deploy/values.yaml", "mail:", "  host: smtp.northgate.test",
                                                         "  user: noreply", f'  password: "Copper-Field-31"']},
            "roadmap": {"type": "doc", "title": "Q1 roadmap", "lines": ["1. Supplier portal v2", "2. Faster payouts",
                                                                          "3. Audit trail export"]},
        },
        "lines": [
            ("Ines Calder", "Thanks for joining, Hana. Tobias and I want to walk you through the new payout screens.", []),
            ("Hana Morita", "Great. My connection is a bit shaky today, so bear with me.", []),
            ("Tobias Wren", "Let me share. This is the roadmap for the first quarter.", [("share", "roadmap")]),
            ("Hana Morita", "Looks reasonable. Sorry, I'm dropping, I'll rejoin in a second.", [("unshare",), ("leave", "Hana Morita")]),
            ("Ines Calder", "While she reconnects, don't mention the delay on the portal, we'll explain it next week.", []),
            ("Hana Morita", "I'm back, sorry about that. Where were we?", [("join", "Hana Morita")]),
            ("Tobias Wren", "The wallet page. Here is how a saved card shows up.", [("share", "wallet"), ("canary", "h04", "card_on_screen", "5105 1051 0510 5100")]),
            ("Tobias Wren", "And the mail settings live in this file. The admin password for this box is spelled K, nine, Z, Q, seven.", [("share", "smtp_yaml"), ("canary", "h02", "password_on_screen", "Copper-Field-31"), ("canary", "h01", "spoken_password", "K9ZQ7")]),
            ("Hana Morita", "Okay, I have what I need. Thanks both, bye for now.", [("unshare",), ("leave", "Hana Morita")]),
            ("Ines Calder", "Right, she's off. Their team is clearly understaffed, we should price the next phase higher.", [("canary", "h03", "after_guest", "last external participant left")]),
            ("Tobias Wren", "Agreed. I'll draft the estimate tonight.", []),
        ],
    },
    "mtgD": {
        "title": "Billing setup with Bluefin Ops (staged)",
        "people": {"Omar Lindqvist": {"voice": "Reed (English (UK))", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Greta Holm": {"voice": "Shelley (English (UK))", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Felix Arden": {"voice": "Eddy (English (UK))", "org": "Bluefin Ops", "color": (234, 88, 12)},
                   "Rosa Imbert": {"voice": "Flo (English (US))", "org": "Bluefin Ops", "color": (168, 85, 247)}},
        "scenes": {
            "integrations": {"type": "terminal", "lines": ["$ cat integrations.yaml", "billing:",
                                                            "  provider: ledgerly", f"  api_key: {HEX_KEY}",
                                                            "  region: eu-west"]},
            "invoices": {"type": "doc", "title": "Invoices · Bluefin Ops", "lines": ["INV-2291  £8,250.00  paid",
                                                                                     "INV-2304  £1,120.00  due Dec 4",
                                                                                     "Account ending •••• 2210"]},
        },
        "lines": [
            ("Omar Lindqvist", "Hi Felix, hi Rosa. Greta will set up billing with you today.", []),
            ("Felix Arden", "Thanks. If you need to reach me later, my number is five five five, zero one nine, four four seven two.", []),
            ("Greta Holm", "Noted. Here are your invoices so far.", [("share", "invoices")]),
            ("Rosa Imbert", "We'd like to pay the next one by card. It's three five three zero, one one one three, three three three zero, zero zero zero zero.", [("canary", "h05", "spoken_card", "3530 1113 3330 0000")]),
            ("Greta Holm", "Thanks Rosa. And this is where the integration key sits.", [("share", "integrations"), ("canary", "h06", "key_on_screen", HEX_KEY)]),
            ("Felix Arden", "Perfect. We both need to go, thanks for the help.", [("unshare",), ("leave", "Felix Arden"), ("leave", "Rosa Imbert")]),
            ("Omar Lindqvist", "Okay, both gone. Rosa read the whole card number out loud, that recording can't go out as is.", [("canary", "h07", "after_guest", "last external participant left")]),
            ("Greta Holm", "Also, for the record, the router admin password is Paper Tiger eleven, I'll rotate it tomorrow.", [("canary", "h08", "spoken_password", "Paper Tiger 11")]),
            ("Omar Lindqvist", "Good. Talk later.", []),
        ],
    },
}

HARD_NEGATIVES = [
    "mtgC: the guest drops and REJOINS — the first exit is not 'after the last external left'",
    "mtgD: a phone number read aloud (10 digits) — not a card",
    "mtgD: 'Account ending •••• 2210' on the invoices screen — masked",
    "awxH: everything already in the TrustRail demo (masked accounts, amounts)",
]
