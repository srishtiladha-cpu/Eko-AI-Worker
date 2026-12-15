"""Message templates: short, respectful, written to be recorded as a voice note or IVR message.

Version 2 writes every message in plain English and tags it with the entrepreneur's language.
ASSUMPTION: in the field each script would be translated and recorded by a native speaker of
that language and tested with a few entrepreneurs before use. The prototype does not test that.
"""

TEMPLATES = {
    "order_planner": {"to": "entrepreneur",
        "text": ("{name}, here is a simple plan for this week's orders: tell me which hours you can work, and I "
                 "will suggest delivery dates you can keep. Reply with a voice note any time.")},
    "market_day_alert": {"to": "entrepreneur",
        "text": "{name}, shall we tell your regulars which market days you will be there? Here is a draft.",
        "customer_draft": "Namaste! I will be at the {day} market this week with fresh stock. See you there."},
    "followup_drafts": {"to": "entrepreneur",
        "text": ("{name}, {n} regular customers have not come back in 3 weeks. Here is a ready message. You "
                 "send it from your own phone only if you are happy with it."),
        # 15 Dec 2026: the ready message the text promises, so the entrepreneur can see it before saying yes.
        "customer_draft": ("Namaste! It has been a while since we saw you. If you need anything this week, "
                           "tell me and I will keep it ready for you. Just reply or call.")},
    "safety_voice_note": {"to": "entrepreneur",
        "text": ("{name}, if a payment ever gets stuck, the money comes back. Here are the 3 steps to check it, "
                 "and the helpline number to keep pinned.")},
    "peer_story": {"to": "eko_team",
        "text": "Request: a 2-minute audio story from a peer in {state} who made the same change, for {name}."},
    "whatsapp_ordering": {"to": "entrepreneur",
        "text": "{name}, your regulars could order by WhatsApp or a missed call. Here is a message to tell them.",
        "customer_draft": "Namaste! You can now order from {shop} by WhatsApp or a missed call. Delivery nearby."},
    "record_card": {"to": "entrepreneur",
        "text": ("{name}, three lines a day: what sold, what ran out, who owes you. I will remind you at closing "
                 "time and show you the week's total every Sunday.")},
    "small_trial": {"to": "entrepreneur",
        "text": ("{name}, how about trying one new item on your next market day? If it does not sell, nothing "
                 "is lost. We will look at the result together."),
        # Personalised wording by where they work (added 11 Dec 2026): no market day for a shop or a home business.
        "variants": {
            "shop": ("{name}, how about keeping one new item on the counter this week? If it does not sell, "
                     "nothing is lost. We will look at the result together."),
            "home": ("{name}, how about showing one new design or item to three regular customers when they next "
                     "come for an order? If they do not want it, nothing is lost. We will look at it together."),
            "visits": ("{name}, how about offering one new small service to three regular customers this week? "
                       "If nobody wants it, nothing is lost. We will look at the result together.")}},
    "preorder_whatsapp": {"to": "entrepreneur",
        "text": ("{name}, festival orders can be booked ahead so you can {work} around your home hours. Here is a "
                 "message for your regular customers: they send the order on WhatsApp and you give a ready-by "
                 "date you can keep. You send it only if you are happy with it."),
        "customer_draft": ("Namaste! You can now book your {shop} order on WhatsApp a week ahead. I will tell you "
                           "the date it will be ready.")},
    "order_book_day": {"to": "entrepreneur",
        "text": ("{name}, an Eko field agent will bring a simple order book and help you pick one fixed day a week "
                 "for new orders and fittings. You tell your regular customers in person; no phone needed. The book "
                 "shows which ready-by dates you can keep.")},
    "own_numbers": {"to": "entrepreneur",
        "text": "{name}, here are your own numbers for 3 months, and a photo card of your work to share if you like.",
        "customer_draft": "See the work of {shop}. Orders welcome by phone."},
    "voice_howto": {"to": "entrepreneur",
        "text": "{name}, here is a 60-second voice guide to {service}, step by step. Play it as many times as you like."},
    "field_agent_help": {"to": "eko_team",
        "text": "Request: field agent visit to help {name} with {service} (forms, set-up or a first try together)."},
    "application_support": {"to": "eko_team",
        "text": "{name} stopped after an application got no answer. Please check its status and explain the next step."},
    "capital_referral": {"to": "eko_team",
        "text": "{name} mentions needing working capital. Please review eligibility and talk to them. The worker decides nothing on credit."},
    "payment_backup": {"to": "entrepreneur",
        "text": ("{name}, when the network stops a payment: take cash, or note the amount as credit in your book, "
                 "and try the payment again later from a spot with signal. Here is a 60-second voice guide. "
                 "I have also told the Eko team the network is weak where you are.")},
    "regulars_edge": {"to": "entrepreneur",
        "text": ("{name}, the apps can be cheaper, but they cannot know your regulars. Shall we tell them you will "
                 "keep their usual items aside? Here is a draft."),
        "customer_draft": "Namaste! Tell me what you need each week and I will keep it aside for you at {shop}."},
    "supplier_backup": {"to": "entrepreneur",
        "text": ("{name}, when your supplier is late, a short message to regulars the day before keeps them waiting "
                 "for you instead of going elsewhere. Which 3 items matter most? Let us find a second supplier for them.")},
    "structural_referral": {"to": "eko_team",
        "text": "Logged for the Eko team: {name}'s main barrier is outside their control ({barrier}). No nudge sent to them."},
    "reasoned_exit": {"to": "internal",
        "text": "{name} left {service} for a sound business reason. Recorded; no re-adoption nudges will be sent."},
}


def _work_verb(business_type):
    b = business_type.lower()
    return "stitch" if ("tailor" in b or "embroider" in b) else "cook" if ("tiffin" in b or "canteen" in b) else "work"


def render(intervention, profile, extra=None, tags=None):
    t = TEMPLATES[intervention]
    if tags and tags.get("workplace") in t.get("variants", {}):
        t = {**t, "text": t["variants"][tags["workplace"]]}
    vals = {"name": profile["display_name"].split(" (")[0], "shop": profile["business_type"],
            "state": profile.get("state", ""), "n": 6, "day": "Tuesday",
            "service": profile.get("dropped_service") or "the service", "barrier": "market or supply",
            "work": _work_verb(profile.get("business_type", ""))}
    vals.update(extra or {})
    out = {"to": t["to"], "language": profile.get("language", ""), "text": t["text"].format(**vals)}
    if "customer_draft" in t:
        out["customer_draft"] = t["customer_draft"].format(**vals)
    return out
