"""An OFFLINE STAND-IN for a language model (added 11 Dec 2026). No network, no key, no cost.

Why it exists: the worker's language-model steps (reading reasons from free text, diagnosing why a
plan is behind) must run in the demo and in the tests without an API key. This class answers the
same tasks, in the same JSON shape, as a real model would, so everything around it (prompts,
validation by the rules, fallbacks, logging) is exercised for real. Swap in Claude Haiku or
gpt-4.1-mini with one setting (see worker/llm_tasks.py) and nothing else changes.

What it is NOT: it is not a language model, and its accuracy is NOT a measurement of what a real
model would score. It reads meaning with hand-written "ideas" (care duties, fear, contacting
customers, money for stock...) that must appear together in the same sentence, and it skips an idea
that is negated ("I am not shy"). That is why it copes with many re-wordings that the keyword rules
miss. But the same person (Claude, 11 Dec 2026) wrote these ideas and the re-worded test sentences,
so its scores on that test are optimistic. Only a run with a real model gives a real number.
"""
import re

# ---------------------------------------------------------------- ideas (concepts)
IDEAS = {
    "care": r"cook(ing)?|house ?work|household|chores|look(ing)? after|take care|caring for|bedridden|\bsick\b|\bill\b|"
            r"illness|hospital|school|little ones|children|\bkids?\b|\bbab(y|ies)\b|ghar (ka|ke) kaam|care (work|duties)|"
            r"in.?laws?\b.{0,20}(need|care|sick|ill)|old (mother|father|parents)",
    "time_short": r"half the day|by the time|no time|little time|not enough time|late at night|only (sit|work|open)|"
                  r"takes (all )?my (mornings?|day|time|evenings?)|cannot finish|can.?t finish|on time|delivery dates?|"
                  r"(attend|go to) only|only \d+ of",
    "fear": r"\bshy\b|afraid|scared|\bfear|nervous|worr(y|ied)|anxious|awkward|embarrass|hesitat|risky|unsafe|"
            r"\bdarr?\b|sharam|don.?t trust|do not trust|what if|feels? (bad|wrong)",
    "contact": r"\bcall(ing)?\b|\bphon(e|ing) (them|customers|people|clients)|\bring(ing)?\b|messag(e|ing)|\btext(ing)?\b|"
               r"remind|follow.?up|contact|reach out|ask (them )?why|begging",
    "no_contact": r"(never|don.?t|do not|not) (phone|call|ring|message|text|remind|contact|follow)|just (let it be|wait)",
    "digital_pay": r"\bupi\b|\bqr\b|online pay|phone pay|digital pay|gpay|paytm|phonepe|from my phone|on the phone|"
                   r"through the phone|card payment|payment app",
    "fraud": r"fraud|scam|cheat|lost .{0,25}(rupees|money)|los(e|ing) money|money (goes|went|vanish)|never reach|stolen|dhokha",
    "cash_only": r"(only|just) (take |accept )?(cash|notes)|take only (cash|notes)|cash only|accepts? only cash",
    "remote_order": r"(door|home) ?(delivery|drop)|dropped at|deliver(y|ed)? (to|at)|can.?t reach me|cannot reach me|"
                    r"must (walk|come) over|whatsapp order|order (by|on|over) (phone|whatsapp)|"
                    r"(cannot|can.?t) leave the (counter|shop|stall)|book (anything|orders?) (by|on) phone",
    "records": r"in my head|\brecords?\b|hisaa?b|khata|write (it |them )?down|keep (any )?track|track(ing)? (it|who|what|sales|credit)|"
               r"udhaa?r|who (still )?(has to pay|owes)|how much i (made|earn|sold)|what (ran out|sold)",
    "novelty": r"new (items?|things?|stock|products?|designs?|dish(es)?)|something (new|different)|different (items|things)|"
               r"try(ing)? (new|something)|combo",
    "price_up": r"(raise|increase|charg(e|ing)) .{0,20}(price|more|rupees)|price (rise|hike)|rupees more",
    "lose_customers": r"(may|will|might|would) (not like|go away|leave|stop|go to)|not like it|go (away|elsewhere|to the next)|"
                      r"lose (customers|them|regulars)|losing customers",
    "doubt": r"(for|only for) (big|city|educated|rich|modern)|not for (a |people|someone|me|us|small)|people like (me|us)|"
             r"someone like me|won.?t work for|don.?t see how .{0,30}help|not worth|no use|passing fashion|done it my way|"
             r"my way for",
    "trust_break": r"(nobody|no one|never) (ever )?(got back|replied|called|answered)|heard nothing|turned .{0,12}down|reject|"
                   r"refused|without telling|distrust|don.?t trust (banks|them)|only for people (who know|with contacts)|"
                   r"know someone|with contacts|waste time again|why (try|apply) again",
    "app_trouble": r"which button|press(ing)? the wrong|don.?t know how to (use|operate)|(cannot|can.?t) (use|operate) (it|the app|the phone)|"
                   r"(screens?|menus?|app) .{0,25}(chang|confus|english|difficult|hard)|set it (all )?up|"
                   r"(son|grandson|daughter|nephew|family member) .{0,40}(set|did|does|handled|used to|is in|moved|went)|"
                   r"gave up on (it|the app)|read english|relied on",
    "paperwork": r"paperwork|documents?|\bforms?\b|filling|\bpages\b|\bkyc\b|\bproof\b",
    "travel": r"office|branch .{0,25}(far|away|hours)|(far|hours?) away|on the bus|bus to|travel|whole day",
    "not_own": r"(husband|father.in.law|in.laws?|brother|\bson\b|pati|sasur).{0,30}(name|naam|keeps|controls|decides|passbook)|"
               r"under my husband|not in my name|passbook|bank alone|(cannot|can.?t) operate it",
    "no_cash": r"no (cash|money|savings|capital)|nothing saved|cannot afford|can.?t afford|(not|no) enough (cash|money)|"
               r"money to (buy|restock)|buy the material|\bcapital\b|shelves .{0,20}empty|restock",
    "one_buyer": r"middle ?man|\btrader\b|contractor|master weaver|dealer|vyapari|one buyer|single buyer|nobody else to sell|"
                 r"(decides|sets|fixes|gives) .{0,25}(rate|price|pay|per piece)|whatever rate|per piece|piece.rate",
    "competitor": r"apps? (came|sell|deliver)|delivery apps|online (shops?|sellers?)|amazon|flipkart|blinkit|zepto|swiggy|"
                  r"zomato|supermarket|\bmall\b|big (shop|store)|ten minutes|10.minute|undercut|cheaper",
    "supplier": r"wholesaler|distributor|supplier|stockist|spares?\b|\bparts\b",
    "late": r"\blate\b|delay|after (two|three|\d+) weeks|weeks to (arrive|come)|don.?t wait|empty",
    "demand_down": r"hardly anyone|nobody (wants|needs|asks)|fewer (people|customers|orders)|less (demand|work)|"
                   r"demand .{0,15}(down|falling|less)|(all|everyone) buy(s)? readymade|any ?more",
    "network": r"network|signal|no bars|internet|\bnet\b (is )?(slow|weak)|\brange\b",
    "unprofitable": r"(their|the) cut|commission|courier charges|cost me more than|nothing (was )?left|no profit|"
                    r"(my own|direct) customers pay better|earn more (from|with)",
}
_IDEAS = {k: re.compile(v) for k, v in IDEAS.items()}
NEGATABLE = {"fear", "time_short", "care", "no_cash", "trust_break"}
NEGATION = re.compile(r"\b(not|never|no|nothing|don'?t|doesn'?t|isn'?t|wasn'?t|hardly)\b")

# Each reason: list of (ideas that must all appear in one sentence, confidence). First match wins.
RECIPES = {
    "care_time": [({"care", "time_short"}, 0.9), ({"care"}, 0.75)],
    "fear_contact": [({"fear", "contact"}, 0.85), ({"no_contact"}, 0.7)],
    "fear_digital_payments": [({"fraud"}, 0.85), ({"fear", "digital_pay"}, 0.85), ({"cash_only", "fear"}, 0.8)],
    "no_remote_ordering": [({"remote_order"}, 0.8)],
    "no_records": [({"records"}, 0.8)],
    "fear_trying_new": [({"novelty", "lose_customers"}, 0.85), ({"price_up", "lose_customers"}, 0.85),
                        ({"price_up", "fear"}, 0.8), ({"novelty", "fear"}, 0.8)],
    "doubts_new_practice": [({"doubt"}, 0.75)],
    "app_confidence": [({"app_trouble"}, 0.8)],
    "lost_trust": [({"trust_break"}, 0.85)],
    "paperwork_travel": [({"paperwork", "travel"}, 0.9), ({"paperwork"}, 0.75), ({"travel"}, 0.6)],
    "account_not_own": [({"not_own"}, 0.85)],
    "working_capital": [({"no_cash"}, 0.8)],
    "single_buyer": [({"one_buyer"}, 0.8)],
    "platform_competition": [({"competitor"}, 0.8)],
    "supply_delays": [({"supplier", "late"}, 0.9), ({"supplier"}, 0.65)],
    "shrinking_demand": [({"demand_down"}, 0.75)],
    "network_failure": [({"network"}, 0.85)],
    "channel_unprofitable": [({"unprofitable"}, 0.85)],
}
# When two reasons are read from the same words, keep the more specific one.
OVERRIDES = {"account_not_own": {"paperwork_travel"}, "lost_trust": {"doubts_new_practice"},
             "fear_digital_payments": {"fear_contact"}, "network_failure": {"fear_digital_payments"},
             "channel_unprofitable": {"platform_competition"}}


def _clauses(text):
    t = text.lower().replace("’", "'")
    return [c.strip() for c in re.split(r"[.!?;\n]+|\bbut\b|, and\b", t) if len(c.strip()) > 2]


def _ideas_in(clause):
    found = {}
    for k, rx in _IDEAS.items():
        m = rx.search(clause)
        if not m:
            continue
        if k in NEGATABLE:
            before = clause[max(0, m.start() - 22):m.start()]
            if NEGATION.search(before):
                continue
        found[k] = m.group(0)
    if re.search(r"plenty of time|have (enough|lots of) time", clause):
        found.pop("time_short", None)
    return found


def read_reasons(text):
    """-> [{'id', 'confidence', 'evidence'}] the way a model would answer the classification task."""
    out = {}
    for clause in _clauses(text):
        ideas = _ideas_in(clause)
        for b, recipes in RECIPES.items():
            for need, conf in recipes:
                if need <= ideas.keys():
                    if conf > out.get(b, {}).get("confidence", 0):
                        out[b] = {"id": b, "confidence": conf, "evidence": clause[:160]}
                    break
    for keep, drops in OVERRIDES.items():
        if keep in out:
            for d in drops:
                if d in out and out[d]["evidence"] == out[keep]["evidence"]:
                    del out[d]
    return sorted(out.values(), key=lambda r: -r["confidence"])[:3]


# ---------------------------------------------------------------- progress diagnosis
COULD_NOT_USE = re.compile(r"(phone|mobile).{0,40}(husband|son|with him|away|not with me|out all day|takes it)|"
                           r"(husband|son|brother|he|she) (takes|has|keeps|uses) (the |my |his )?(phone|mobile)|"
                           r"(cannot|can.?t|could ?n.?t|could not|did ?n.?t|did not|unable to) (use|send|do|manage|try|follow)\b|"
                           r"(only|just) (sent|tried) (it )?once|never (sent|tried|used)|no phone")
NEEDS_TIME = re.compile(r"slow(ly)?|little (better|by little)|started|some (customers|people) (came|come)|"
                        r"a few .{0,20}(came|back|ordered)|doing it|trying it|it is helping|working a bit")
PHONE_WORDS = re.compile(r"phone|mobile|whatsapp")


def diagnose(payload):
    """Why is the plan behind? Reads the person's answer to the progress question.
    -> {'cause', 'unusable', 'constraint', 'new_reasons', 'explanation'}"""
    said = payload.get("answer", "")
    t = said.lower()
    active = payload.get("active", [])
    known = set(payload.get("reasons_on_file", []))
    new = [r for r in read_reasons(said) if r["id"] not in known]
    if COULD_NOT_USE.search(t):
        phone = bool(PHONE_WORDS.search(t))
        unusable = [a["id"] for a in active if (a.get("needs_phone") if phone else True)][:2]
        return {"cause": "could_not_use", "unusable": unusable,
                "constraint": "no_phone_daytime" if phone else "none",
                "new_reasons": [], "explanation":
                    ("they could not use the phone-based help: " if phone else "they could not use the help: ")
                    + said.strip()[:200]}
    if new:
        return {"cause": "different_reason", "unusable": [], "constraint": "none", "new_reasons": new,
                "explanation": "their answer points to a reason the plan does not cover: " + new[0]["evidence"]}
    if NEEDS_TIME.search(t):
        return {"cause": "needs_time", "unusable": [], "constraint": "none", "new_reasons": [],
                "explanation": "they are using the help and see early signs; it may need more weeks"}
    return {"cause": "unclear", "unusable": [], "constraint": "none", "new_reasons": [],
            "explanation": "the answer does not say why"}


# ---------------------------------------------------------------- reading a reply to "may I go ahead?" (added 12 Dec 2026)
# Before 12 Dec the web page only had Approve / Decline buttons, and a decline simply stopped that one fix:
# the reason was stored and never read, and at week 4 the same fix could come back. Now the person can
# answer in their own words, and the reason for a "no" is read and used to choose something else.
_YES = re.compile(r"^\s*(yes|yeah|yep|ok(ay)?|haa?n|ha|ji|sure|fine|good|great|theek|thik|accha|achha|alright|go ahead|"
                  r"please (send|do)|send it|do it|approve)\b|\b(sounds good|looks good|go ahead|that works|i agree|"
                  r"send it|approved?|happy with (it|this)|let'?s (do|try) (it|this)|fine by me|ok with (it|this)|"
                  r"no problem|not bad|why not)\b")
_NO = re.compile(r"^\s*(no|nope|nahi|nahin|na|mat)\b|\b(don'?t|do not|doesn'?t|does not|didn'?t|won'?t|will not|"
                 r"can'?t|cannot|not)\b.{0,30}\b(want|like|need|work|help|send|do|seem|strong|good|useful|enough|"
                 r"sure|right|interested|convinced|think|suit|fit|use|trust|agree|for me)|\bdecline|\breject|\brefuse|"
                 r"\bstop\b|\bskip\b|\bnot (now|interested|for me|this one)|\bno (thanks|thank you|need|use|point)|"
                 r"\b(rather|instead|prefer|something else|another (idea|way|thing)|different (idea|way|thing))\b|"
                 r"\b(waste|pointless|useless|weak|too (much|many|hard|difficult|long|complicated|expensive))\b")
_EDIT = re.compile(r"\b(send|say|write|change (?:it|the (?:message|wording|text))(?: to)?|use|word it)\b[^:\"']{0,40}[:\"']"
                   r"(?P<new>.{6,})", re.S | re.I)
_QUESTION = re.compile(r"\?\s*$|^\s*(what|why|how|who|when|will|would|can|could|is|are|does|do)\b")
CONCERNS = {
    "not_strong_enough": r"strong|weak|enough|won'?t (work|help|change)|(don'?t|do not) think (it|this|that) "
                         r"(will|would|can) (work|help|change)|not (work|help|change|useful|effective)|"
                         r"no use|pointless|useless|not much|small|tried (it|that|this) (before|already)|doesn'?t solve",
    "too_much_effort": r"too (much|many|hard|difficult|long|complicated)|no time|busy|effort|extra work|tired|cannot manage|"
                       r"can'?t manage|headache",
    "customers_wont_like": r"customers? .{0,30}(annoy|irritat|disturb|spam|not like|don'?t like|won'?t like|bother|angry)|"
                           r"(annoy|irritat|disturb|bother|spam).{0,20}(customers?|them|people|regulars)|too many messages",
    "cannot_use_phone": r"no (whatsapp|smartphone|phone)|don'?t (use|have) (whatsapp|a smartphone|a phone)|"
                        r"phone .{0,25}(husband|son|with him|not with me|broken)|(husband|son) .{0,20}(phone|mobile)|"
                        r"can'?t (read|type)|cannot (read|type)",
    "already_doing": r"already (do|doing|have|did|tell|told)|i do (it|that|this) already",
}
_CONCERNS = {k: re.compile(v) for k, v in CONCERNS.items()}
_STOP = set("a an the and or to of for my me i you it is this that with on in by at be can will would could "
            "please something rather instead more do not no but so".split())


def _words(text):
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in _STOP}


def understand_reply(payload):
    """'May I go ahead with X?' -> what did they mean. Same JSON shape as the real model's answer."""
    raw = str(payload.get("reply", "")).strip()
    t = raw.lower().replace("\u2019", "'")
    concern = next((k for k, rx in _CONCERNS.items() if rx.search(t)), "none")
    prefer = "none"
    best = 1
    for alt in payload.get("alternatives", []):
        n = len(_words(t) & _words(alt.get("label", "")))
        if n > best:
            prefer, best = alt["id"], n
    m = _EDIT.search(raw)
    yes, no = bool(_YES.search(t)), bool(_NO.search(t))
    if re.search(r"\b(no problem|not bad|why not)\b", t):
        no = bool(re.search(r"\b(but|however)\b.*\b(not|don'?t|no)\b", t))
    if m:
        new = m.group("new").strip().strip("\"'").strip()
        return {"intent": "change_wording", "reason": "", "concern": "none", "prefer": "none",
                "new_wording": new, "explanation": "they want the message sent with their own wording"}
    if no or concern != "none" or prefer != "none":
        return {"intent": "decline", "reason": raw[:200], "concern": concern, "prefer": prefer, "new_wording": "",
                "explanation": "they said no" + (f" ({concern.replace('_', ' ')})" if concern != "none" else "")
                               + (" and named something they would rather do" if prefer != "none" else "")}
    if yes:
        return {"intent": "approve", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
                "explanation": "they said yes"}
    if _QUESTION.search(t):
        return {"intent": "question", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
                "explanation": "they asked a question instead of answering"}
    return {"intent": "unclear", "reason": "", "concern": "none", "prefer": "none", "new_wording": "",
            "explanation": "the reply does not say yes or no"}


def replan_after_decline(payload):
    """They said no to one fix. Pick another from the ALLOWED list that answers their concern."""
    allowed = payload.get("allowed", {})
    if not allowed:
        return {"choice": "none", "why_for_this_person": "", "message_to_entrepreneur": "",
                "reasoning": "no other fix is allowed for the reasons on file"}
    dec = payload.get("declined", {})
    concern, prefer = dec.get("concern", "none"), dec.get("prefer", "none")

    def score(item):
        iv, a = item
        s = 0.0
        if iv == prefer:
            s += 10
        if a.get("function") != dec.get("function"):
            s += 1                                   # a different kind of help, not the same idea again
        if concern == "not_strong_enough" and (a.get("human_help") or a.get("function") != dec.get("function")):
            s += 2
        if concern == "too_much_effort" and not a.get("needs_their_ok") and "Easy" in a.get("east", ""):
            s += 2
        if concern == "customers_wont_like" and not a.get("messages_customers"):
            s += 3
        if concern == "cannot_use_phone" and not a.get("needs_phone"):
            s += 3
        return s

    iv, a = max(allowed.items(), key=score)
    said = dec.get("reason") or "no"
    short = lambda lab: lab.split(",")[0].split(":")[0].split(" (")[0]
    msg = (f"{payload.get('name', '')}, you said: \"{said[:80]}\". Thank you for telling me. "
           f"So I will not do '{short(dec.get('label', 'that'))}'. Another idea: {short(a['label'])}.").strip()
    return {"choice": iv, "why_for_this_person": f"they turned down '{short(dec.get('label', ''))}'"
            + (f" because it {concern.replace('_', ' ')}" if concern not in ("none", "other") else "")
            + f"; this is a different kind of help ({a.get('function', '')})",
            "message_to_entrepreneur": msg,
            "reasoning": "offline stand-in: picked the allowed fix that best answers their concern"}


class MockLLM:
    """Same .run(task, payload) interface as the real providers in worker/llm_tasks.py."""
    provider, model = "mock", "offline-stand-in"

    def run(self, task, payload):
        if task == "classify_barriers":
            return {"barriers": read_reasons(payload["text"]), "reasoning": "offline stand-in: ideas matched per sentence"}
        if task == "diagnose_progress":
            return diagnose(payload)
        if task == "understand_reply":
            return understand_reply(payload)
        if task == "replan_after_decline":
            return replan_after_decline(payload)
        raise ValueError(f"unknown task {task}")
