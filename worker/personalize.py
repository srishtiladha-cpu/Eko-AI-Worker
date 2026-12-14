"""Personalisation: does a fix make sense for THIS person? (added 11 Dec 2026)

Before, the worker matched a fix to the reason only ("care work limits hours" -> "tell regulars which
market days to expect you"). That is fine for a woman with a market stall and makes no sense for a
tailor who works from home. Now every fix says who it suits (config.INTERVENTIONS[...]["suits"]) and
the worker checks it against the person's profile before choosing.

The profile comes from the records (business type, phone), never from guesses about the person.
Things only the person can tell us (for example "the phone is with my husband all day") are added
later as constraints, from what they say at a progress check-in.
"""
import re

from . import config as C


def profile_tags(profile):
    """{'workplace': home|market|shop|visits, 'made_to_order': bool, 'sells_to_buyer': bool, 'phone': str}"""
    bt = (profile.get("business_type") or "").lower()
    workplace = next(w for pat, w in C.WORKPLACE_RULES if re.search(pat, bt))
    dev = (profile.get("device") or "").lower()
    phone = "none" if "no own phone" in dev else "shared" if "shared" in dev else \
        "feature" if "feature phone" in dev else "own_smartphone"
    return {"workplace": workplace, "made_to_order": bool(re.search(C.MADE_TO_ORDER, bt)),
            "sells_to_buyer": bool(re.search(C.SELLS_TO_BUYER, bt)), "phone": phone}


def fits(iv, tags, constraints=()):
    """(True, '') if the fix suits this person, else (False, plain-language reason)."""
    spec = C.INTERVENTIONS.get(iv, {})
    s = spec.get("suits", {})
    if "workplace" in s and tags["workplace"] not in s["workplace"]:
        where = {"home": "works from home", "market": "sells at a market stall", "shop": "runs a shop",
                 "visits": "goes to customers"}[tags["workplace"]]
        return False, f"this person {where}, and this fix is for people who " + \
            " or ".join({"home": "work from home", "market": "sell at markets", "shop": "run a shop",
                         "visits": "go to customers"}[w] for w in s["workplace"])
    if s.get("made_to_order") and not tags["made_to_order"]:
        return False, "this person sells ready goods, and this fix is for people who make each order"
    if s.get("not_for_buyer_sellers") and tags["sells_to_buyer"]:
        return False, "this person sells most of their work to one buyer, not to regular customers"
    if spec.get("needs_phone") and "no_phone_daytime" in constraints:
        return False, "this person told us they cannot use a phone during the day"
    if spec.get("needs_smartphone") and tags["phone"] == "feature":
        return False, "this person has a basic keypad phone, and this fix needs WhatsApp"
    if spec.get("needs_phone") and tags["phone"] == "none":
        return False, "this person has no phone of their own"
    return True, ""


def describe(tags):
    where = {"home": "works from home", "market": "sells at a market stall or cart", "shop": "runs a shop or workshop",
             "visits": "goes to customers' homes"}[tags["workplace"]]
    bits = [where]
    if tags["made_to_order"]:
        bits.append("makes each order for the customer")
    if tags["sells_to_buyer"]:
        bits.append("sells mostly to one buyer")
    bits.append({"none": "no phone of their own", "shared": "shares a phone", "feature": "basic keypad phone",
                 "own_smartphone": "own smartphone"}[tags["phone"]])
    return ", ".join(bits)


# ---------------------------------------------------------------- message check (added 14 Dec 2026)
# The rules' half of the plan critic (llm.ClaudeBrain.plan): a model can choose a fix that suits the person
# and still word it for someone else ("see you at the Tuesday market" to a tailor who works from home).
_MARKET_WORDS = re.compile(r"\b(market ?days?|market|haat|mandi|bazaar|stall|cart)\b", re.I)
_SHOP_WORDS = re.compile(r"\b(your (shop|counter|store)|shop counter)\b", re.I)
_WHATSAPP = re.compile(r"whats ?app|video call|photo|status update", re.I)
_DAYTIME_PHONE = re.compile(r"\b(whats ?app|call|phone|message)\b.{0,40}\b(today|morning|afternoon|during the day|daytime)\b", re.I)
_REGULARS = re.compile(r"\b(regular customers|your regulars|customers who come back)\b", re.I)


def message_problems(text, tags, constraints=()):
    """'' if the message fits this person's workplace, phone and constraints, else one plain reason."""
    text = text or ""
    if tags["workplace"] in ("home", "visits") and _MARKET_WORDS.search(text):
        return (f"the message talks about a market or stall ('{_MARKET_WORDS.search(text).group(0)}'), but this person "
                + ("works from home" if tags["workplace"] == "home" else "goes to customers' homes"))
    if tags["workplace"] == "home" and _SHOP_WORDS.search(text):
        return "the message talks about a shop, but this person works from home"
    if tags["phone"] in ("feature", "none") and _WHATSAPP.search(text):
        return ("the message needs WhatsApp or photos, but this person has "
                + ("a basic keypad phone" if tags["phone"] == "feature" else "no phone of their own"))
    if "no_phone_daytime" in constraints and _DAYTIME_PHONE.search(text):
        return "the message asks them to use the phone in the day, but they told us they cannot"
    if tags["sells_to_buyer"] and _REGULARS.search(text):
        return "the message is about regular customers, but this person sells mostly to one buyer"
    return ""
