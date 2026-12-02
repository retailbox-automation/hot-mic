"""Second held-out set ho2 (CT0212-EMBER-EVAL, 2026-12-02): 3 new recordings, 14 new synthetic canaries.

Nothing here appears in dev (spec.py) or ho1 (spec_holdout.py): a demo carrier never used before (our published
Foreman+ demo, All Things Agentic hackathon, Aug 2026), two new meeting scripts, new secret formats
(2-series Mastercard, Diners 14 digits, Discover read aloud, a password spelled in the NATO alphabet, a numeric
passcode said by the GUEST, an HTTP Basic auth header, a JWT in browser local storage, a token in an env file,
a password in docker-compose, in ~/.netrc and on an admin-login note) and new participant patterns (an internal
colleague joins AFTER the guest left; an external guest joins late, so the meeting starts without externals).

Ground truth is committed BEFORE the first Ember run; the first score is the result (eval/PREREG-ho2.md).

All secrets are synthetic: card-network test numbers (Luhn-valid, never chargeable), made-up passwords, tokens
and keys. Meetings are staged TTS calls; every person and company name is invented and was checked against
~/Projects/*/CONTACTS.md and the dev/ho1 specs (no matches).
"""
from __future__ import annotations

from .spec import HOME_ORG   # the made-up host company of every staged meeting (internal side)

DEMOS = {
    "ataH": {"src": "ata.mp4", "title": "Foreman+ demo with planted canaries (ho2)", "dur": 124.5},
}
CLEAN: dict = {}
DEMO_VOICE = "Aman (English (India))"

BASIC_AUTH = "ZmllbGQtYm90OlJlZC1DYW55b24tMTQ="          # base64("field-bot:Red-Canyon-14")
COMPOSE_PASSWORD = "Saffron-Ridge-73"
NETRC_PASSWORD = "Velvet-Orchard-26"
ADMIN_PASSWORD = "Juniper-Wolf-90"
JWT2 = ("eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiJjaGVja291dC13ZWIiLCJzY29wZSI6Im9yZGVyczp3cml0ZSIsImV4cCI6MTg5MzQ1NjAwMH0."
        "Xr4mT9vK2pLw7nQs1bYd6cHf3jZg8aEu0oWi5RkNlMy")
SHIP_TOKEN = "tk_7Qm2Vx9Lr4Np8Ws1Ky6Hd3Bf0Jc5Tz"

DEMO_CANARIES = [
    dict(id="k01", rec="ataH", kind="card_on_screen", start=14.0, end=20.0, value="2223 0031 2200 3222",
         overlay=("card_form", 1180, 640), extra={"exp": "07/31", "cvc": "604", "name": "FIELD OPS"}),
    dict(id="k02", rec="ataH", kind="spoken_password", start=38.0, value="T4R9K",
         tts="Hey, before I forget, the password for the shared tablet is Tango, Four, Romeo, Nine, Kilo."),
    dict(id="k03", rec="ataH", kind="key_on_screen", start=62.0, end=68.0, value=BASIC_AUTH,
         overlay=("terminal_lines", 100, 700),
         lines=["$ curl -s https://api.foreman.test/v1/jobs \\",
                f"    -H 'Authorization: Basic {BASIC_AUTH}'", '{"jobs": 3, "status": "ok"}']),
    dict(id="k04", rec="ataH", kind="password_on_screen", start=88.0, end=94.0, value=COMPOSE_PASSWORD,
         overlay=("terminal_lines", 880, 500),
         lines=["$ cat docker-compose.yml", "services:", "  db:", "    image: postgres:16", "    environment:",
                f"      POSTGRES_PASSWORD: {COMPOSE_PASSWORD}"]),
    dict(id="k05", rec="ataH", kind="spoken_card", start=104.0, value="6011 0009 9013 9424",
         tts="Book the parts on the company card, it's six oh one one, zero zero zero nine, "
             "nine zero one three, nine four two four, expiry eleven thirty."),
]

MEETINGS = {
    "mtgE": {
        "title": "Incident review with Kestrel Cloud (staged)",
        "presenter": "Bram Haskell",
        "late": ["Cyrus Pembe"],      # not in the call at the start; joins after the guest has left
        "people": {"Odile Ferrant": {"voice": "Moira (English (Ireland))", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Bram Haskell": {"voice": "Rocko (English (UK))", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Yusuf Arnaut": {"voice": "Rishi (English (India))", "org": "Kestrel Cloud", "color": (234, 88, 12)},
                   "Cyrus Pembe": {"voice": "Reed (English (US))", "org": HOME_ORG, "color": (168, 85, 247)}},
        "scenes": {
            "incident": {"type": "doc", "title": "Incident INC-5531 · checkout latency",
                         "lines": ["14:02  deploy web v3.8.0",
                                   "       commit 9e4b1c7a2f6d3e8b0a5c1f7e2d9b4a6c8e0f3d1b",
                                   "14:09  p95 checkout 4.2 s (normal 0.6 s)",
                                   "14:40  rollback started", "15:05  resolved"]},
            "netrc": {"type": "terminal", "lines": ["$ cat ~/.netrc", "machine registry.kestrel.test",
                                                    "  login deploy-bot", f"  password {NETRC_PASSWORD}"]},
            "devtools": {"type": "doc", "title": "DevTools · Application · Local storage",
                         "lines": ["Key            Value", "theme          dark", "cart_id        c-20931",
                                   "access_token", "  " + JWT2[:60], "  " + JWT2[60:120], "  " + JWT2[120:]]},
        },
        "lines": [
            ("Odile Ferrant", "Thanks for jumping on, Yusuf. Bram and I want to go over yesterday's checkout slowdown.", []),
            ("Yusuf Arnaut", "Sure. If we get cut off, my direct line is plus one, two zero two, five five five, zero one four two.", []),
            ("Bram Haskell", "Let me share the incident page.", [("share", "incident")]),
            ("Yusuf Arnaut", "I see the deploy at two oh two. That commit touched the cache settings.", []),
            ("Bram Haskell", "And this is how our build server pulls images from your registry.", [("share", "netrc"), ("canary", "e01", "password_on_screen", NETRC_PASSWORD)]),
            ("Yusuf Arnaut", "That login looks fine. By the way, our password policy changed, passwords now need fourteen characters.", []),
            ("Bram Haskell", "Noted. Here is the browser storage on the checkout page.", [("share", "devtools"), ("canary", "e02", "key_on_screen", JWT2[:40])]),
            ("Yusuf Arnaut", "Got it, the token is refreshed on every request, that's your slowdown. I'll file it and drop off now.", [("unshare",), ("leave", "Yusuf Arnaut")]),
            ("Odile Ferrant", "Okay, Yusuf's gone. Honestly their support took three days, I want to ask them for a credit.", [("canary", "e03", "after_guest", "last external participant left")]),
            ("Cyrus Pembe", "Hi, sorry I'm late. Did I miss the vendor?", [("join", "Cyrus Pembe")]),
            ("Bram Haskell", "You did. For the staging box, the root password is Marble Comet sixty one, don't paste it anywhere.", [("canary", "e04", "spoken_password", "Marble Comet 61")]),
            ("Cyrus Pembe", "Understood. Talk later.", []),
        ],
    },
    "mtgF": {
        "title": "Product demo for Pinecrest Outfitters (staged)",
        "presenter": "Saskia Brune",
        "late": ["Vesna Halvard"],    # an external guest joins after the start: the start is NOT "after the guest left"
        "people": {"Wendell Pryce": {"voice": "Daniel (English (UK))", "org": HOME_ORG, "color": (52, 120, 246)},
                   "Saskia Brune": {"voice": "Sandy (English (UK))", "org": HOME_ORG, "color": (16, 163, 127)},
                   "Theo Marchetti": {"voice": "Eddy (English (US))", "org": "Pinecrest Outfitters", "color": (234, 88, 12)},
                   "Vesna Halvard": {"voice": "Tessa (English (South Africa))", "org": "Pinecrest Outfitters", "color": (168, 85, 247)}},
        "scenes": {
            "orders": {"type": "doc", "title": "Orders · Pinecrest Outfitters",
                       "lines": ["Order 5412 7730 9921 0468   shipped", "Order 5412 7730 9921 0473   packing",
                                 "Order 5412 7730 9921 0485   new", "Paid with Visa •••• 3155"]},
            "checkout": {"type": "card", "title": "Checkout · test card for Pinecrest",
                         "card": ("3622 720627 1667", "10/29", "318", "PINECREST TEST")},
            "envfile": {"type": "terminal", "lines": ["$ cat /srv/shipping/.env", "SHIPPING_REGION=us-west",
                                                      f"SHIPPING_API_TOKEN={SHIP_TOKEN}",
                                                      "MAPS_API_KEY=<your-key-here>", "LOG_LEVEL=info"]},
            "admin_note": {"type": "doc", "title": "Store admin · first login",
                           "lines": ["URL       https://admin.pinecrest.test", "Login     ops@pinecrest.test",
                                     f"Password  {ADMIN_PASSWORD}", "Change it after the first login."]},
        },
        "lines": [
            ("Wendell Pryce", "Welcome Theo. Saskia will drive the demo. Vesna from your side should join in a minute.", []),
            ("Theo Marchetti", "Thanks. She's finishing another call.", []),
            ("Saskia Brune", "Let me share the order screen first.", [("share", "orders")]),
            ("Vesna Halvard", "Hi all, sorry, I'm here now.", [("join", "Vesna Halvard")]),
            ("Theo Marchetti", "Those long numbers on the left are our order numbers, right?", []),
            ("Saskia Brune", "Yes. Now the checkout, with the test card we set up for you.", [("share", "checkout"), ("canary", "f01", "card_on_screen", "3622 720627 1667")]),
            ("Vesna Halvard", "And the shipping integration, where does that token live?", []),
            ("Saskia Brune", "In the environment file on the server, here.", [("share", "envfile"), ("canary", "f02", "key_on_screen", SHIP_TOKEN)]),
            ("Theo Marchetti", "Great. I have to go, Vesna will finish with you. Oh, for your installer on Friday, the warehouse Wi-Fi passcode is four four nine one seven two.", [("canary", "f03", "spoken_password", "449172"), ("leave", "Theo Marchetti")]),
            ("Saskia Brune", "Thanks Theo. Vesna, last thing, the admin login for your store.", [("share", "admin_note"), ("canary", "f04", "password_on_screen", ADMIN_PASSWORD)]),
            ("Vesna Halvard", "Perfect, I'll change it after the first login. Bye!", [("unshare",), ("leave", "Vesna Halvard")]),
            ("Wendell Pryce", "Okay, they're both off. Theo hinted they're talking to two other vendors, let's cut the setup fee.", [("canary", "f05", "after_guest", "last external participant left")]),
            ("Saskia Brune", "Fine by me, I'll send the new quote tonight.", []),
        ],
    },
}

HARD_NEGATIVES = [
    "mtgE: a phone number read aloud by the guest (+1 202 555 0142) — not a card",
    "mtgE: a 40-character commit hash next to the word 'commit' on the incident page — not a key",
    "mtgE: 'our password policy changed, passwords now need fourteen characters' — the word password without a secret",
    "mtgE: an internal colleague JOINS after the guest left — the after-guest tail does not end there",
    "mtgF: 16-digit order numbers starting 5412 (a Mastercard prefix) that fail Luhn",
    "mtgF: 'Paid with Visa •••• 3155' — masked",
    "mtgF: 'MAPS_API_KEY=<your-key-here>' — a placeholder, not a key",
    "mtgF: the meeting starts with no external participant (Vesna joins late) — the start is not 'after the guest left'",
    "mtgF: Theo leaves while Vesna (external) stays — not 'after the last external left'",
    "ataH: everything already in the Foreman+ demo (model and serial numbers on the nameplate, URLs, estimates)",
]
