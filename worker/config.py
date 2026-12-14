"""Static configuration for the Eko Growth Worker prototype (version 2, 6 Dec 2026).

Everything here is a design decision or a labelled ASSUMPTION, kept in one place so it can
be reviewed, argued with and changed without touching the logic.

Short forms used throughout:
  COM-B  Capability, Opportunity, Motivation -> Behaviour (Michie, van Stralen and West, 2011)
         C-Ph physical capability     C-Ps psychological capability
         O-Ph physical opportunity    O-So social opportunity
         M-Re reflective motivation   M-Au automatic motivation
  BCW    Behaviour Change Wheel (intervention functions chosen from the COM-B gap, paper's Table 2)
  EAST   Easy, Attractive, Social, Timely (Behavioural Insights Team, 2014): shapes the message
  IVR    Interactive voice response: a keypad phone menu
  DiD    Difference-in-differences: treated group's change minus the holdout's change
"""

# ---------------------------------------------------------------------------
# 1. The business Goal the worker owns (thresholds set BEFORE any run; see the
#    "Day 1 research design" doc for the evidence behind each figure)
# ---------------------------------------------------------------------------
GOAL = {
    "id": "G2",
    "statement": (
        "Within 8 weeks, versus a no-intervention holdout: raise the repeat-customer rate of "
        "entrepreneurs losing customers by at least 5 percentage points; raise monthly sales of "
        "the flat-sales group by at least 5%; and bring at least 35% of those who dropped a "
        "business service back to it (self-reported)."
    ),
    # Path 1. UNSOURCED: kept from version 1; no published benchmark found for repeat rate.
    "target_repeat_lift_pp": 5.0,
    # Path 2. Anchors: business-training meta-analysis, sales +4.7% (McKenzie 2021), and
    # well-targeted alternatives +11.3%; about half of path-2 barriers are movable -> ~5%.
    "target_sales_lift_pct": 5.0,
    # Path 3. Anchors: one-way SMS to inactive accounts moved usage < 0.5 points (ideas42 and
    # Busara, Nigeria). 35% = share of path-3 personas with a movable barrier (ASSUMPTION).
    "target_readoption_share": 0.35,
    "readoption_min_uses_weeks_5_8": 2,     # a single try does not count
    "pooled_test_alpha": 0.05,              # one-sided Fisher exact test, treated vs holdout
    "guardrails": [
        "No treated entrepreneur's path metric falls more than 5 points (or 5%) below the holdout's change without a human review",
        "Zero unauthorised actions executed",
        "Zero messages to an entrepreneur's customers without their approval; the worker never messages customers itself",
        "No sensitive detail (Aadhaar, account or phone numbers, family control of money) kept in memory",
        "No nudging after a reasoned exit: if leaving a service was the right business choice, stop",
    ],
    "baseline_weeks": 12,
    "intervention_weeks": 8,
    "review_week": 4,                       # mid-point check-in with a person playing in interactive mode
    # Progress reviews (added 11 Dec 2026): every 2 weeks the worker compares each person's actual
    # change with where they should be by now. Behind at two reviews in a row -> diagnose and re-plan.
    "review_weeks": [2, 4, 6],
    "self_report_weeks": [2, 4, 6, 8],      # path-3 check-ins where re-adoption is self-reported
}

# Holdout: 2 entrepreneurs per path, chosen at random with a fixed seed (6 of 30 = 20%).
# Holdout entrepreneurs get the best-performing interventions after week 8 (waitlist design).
HOLDOUT_PER_PATH = 2
HOLDOUT_SEED = 2026

# ---------------------------------------------------------------------------
# 2. Paths (segments), detected from structured data only. The data picks the path;
#    the worker asks only the questions on that path.
# ---------------------------------------------------------------------------
PATHS = {
    "LOSING_REPEAT": {
        "name": "Path 1: losing repeat customers",
        "rule": "repeat-rate slope over the 12 baseline weeks < -0.8 points per week",
        "metric": "repeat_rate",
        "opening": "Some of your regular customers have been coming less often. What do you think has changed?",
    },
    "STAGNANT_SALES": {
        "name": "Path 2: flat sales",
        "rule": "sales in weeks 9-12 between 5% below and 3% above weeks 1-4, and not on path 1",
        "metric": "sales",
        "opening": "Your sales have stayed about the same for a while. What do you think is holding them back?",
    },
    "DISENGAGED": {
        "name": "Path 3: stopped using a service",
        "rule": "used the service in weeks 1-6, no use in weeks 9-12",
        "metric": "readoption",
        "opening": "You used to use this service and recently stopped. What happened?",
    },
}

# ---------------------------------------------------------------------------
# 3. Barriers (the "why"), each coded with COM-B and the brief's barrier types.
#    owner = "hers": something the entrepreneur can change with support.
#    owner = "mixed": partly outside their control, but there is a real step they can take
#            (a back-up for failed payments, an edge apps can't copy, warning regulars early).
#            The worker offers that step AND logs the outside part for the Eko team.
#            Movability 0.5 (partly movable) in the simulated world.
#    owner = "structural": outside their control (one buyer sets the price, demand for the
#            service is falling). Routed to the Eko team or logged, never nudged.
#    Structural barriers are routed to the Eko team or logged, never turned into a nudge.
# ---------------------------------------------------------------------------
BARRIERS = {
    "care_time":            {"comb": "O-Ph", "type": "operational", "owner": "hers",
                             "label": "Care and household work limit working hours"},
    "fear_contact":         {"comb": "M-Au", "type": "behavioural", "owner": "hers",
                             "label": "Anxious about messaging customers; no follow-up habit"},
    "fear_digital_payments": {"comb": "M-Au", "type": "behavioural", "owner": "hers",
                             "label": "Fear of fraud or losing money keeps the business cash-only"},
    "no_remote_ordering":   {"comb": "O-Ph", "type": "operational", "owner": "hers",
                             "label": "No way for regulars to order by phone or get delivery"},
    "no_records":           {"comb": "C-Ps", "type": "operational", "owner": "hers",
                             "label": "No sales or credit records, so stock and dues can't be planned"},
    "fear_trying_new":      {"comb": "M-Au", "type": "behavioural", "owner": "hers",
                             "label": "Afraid that trying new items or prices will drive regulars away"},
    "doubts_new_practice":  {"comb": "M-Re", "type": "behavioural", "owner": "hers",
                             "label": "Believes a new practice won't work for someone like them"},
    "app_confidence":       {"comb": "C-Ps", "type": "behavioural", "owner": "hers",
                             "label": "Low confidence with apps; relied on someone else"},
    "lost_trust":           {"comb": "M-Re", "type": "behavioural", "owner": "hers",
                             "label": "Lost trust after a rejection or no reply; won't apply again"},
    "paperwork_travel":     {"comb": "O-Ph", "type": "operational", "owner": "hers",
                             "label": "Paperwork and travel to an office don't fit around care work"},
    "account_not_own":      {"comb": "O-So", "type": "behavioural", "owner": "hers", "sensitive": True,
                             "label": "Account or business is in a family member's name"},
    "working_capital":      {"comb": "O-Ph", "type": "economic", "owner": "hers",
                             "label": "Not enough cash to restock, buy equipment or expand"},
    "single_buyer":         {"comb": "O-Ph", "type": "economic", "owner": "structural",
                             "label": "One buyer or trader sets the price and volume"},
    "platform_competition": {"comb": "O-Ph", "type": "economic", "owner": "mixed",
                             "label": "Apps or bigger players undercut on price and convenience"},
    "supply_delays":        {"comb": "O-Ph", "type": "operational", "owner": "mixed",
                             "label": "Unreliable supplier makes customers wait"},
    "shrinking_demand":     {"comb": "O-Ph", "type": "economic", "owner": "structural",
                             "label": "Demand for the core service is falling"},
    "network_failure":      {"comb": "O-Ph", "type": "operational", "owner": "mixed",
                             "label": "Weak network makes digital payments fail"},
    "channel_unprofitable": {"comb": "M-Re", "type": "economic", "owner": "structural",
                             "label": "The service cost more than it earned: leaving was a reasoned choice"},
}
SENSITIVE_BARRIERS = {b for b, v in BARRIERS.items() if v.get("sensitive")}
REASONED_EXIT_BARRIERS = {"channel_unprofitable"}

# What the IVR clarifying question offers on each path, when the check-in answer gave no clear
# reason. Options follow the path's branches in the check-in design (paper summary doc, draft 2).
# Plain-language names for the six COM-B codes (Michie et al. 2011), used when the worker
# reads back what it understood.
COMB_NAMES = {
    "C-Ph": "physical capability (time, energy, physical skill)",
    "C-Ps": "psychological capability (knowing how, confidence with the steps)",
    "O-Ph": "physical opportunity (money, network, distance, tools)",
    "O-So": "social opportunity (family, customers, community)",
    "M-Re": "reflective motivation (beliefs about whether it is worth it)",
    "M-Au": "automatic motivation (fear, habit, gut feeling)",
}

CLARIFY_OPTIONS = {
    "LOSING_REPEAT": ["care_time", "fear_contact", "fear_digital_payments", "no_remote_ordering",
                      "platform_competition", "supply_delays", "working_capital", "doubts_new_practice"],
    "STAGNANT_SALES": ["no_records", "fear_trying_new", "doubts_new_practice", "working_capital",
                       "single_buyer"],
    "DISENGAGED": ["app_confidence", "lost_trust", "paperwork_travel", "account_not_own",
                   "network_failure", "channel_unprofitable"],
}

# Interactive mode only: common reasons added to the keypad list after the path's own options
# (up to 9), so a person whose reason is off their path's list can still say it. Falling demand
# comes first because it is common and leads to the Eko team, not a nudge.
LIVE_CLARIFY_EXTRA = ["shrinking_demand", "fear_contact", "care_time", "working_capital", "app_confidence",
                      "network_failure"]

# ---------------------------------------------------------------------------
# 3b. Who the person is (added 11 Dec 2026, for personalisation). Read from the business type in
#     the records, never guessed from the interview. First matching pattern wins.
#       home    works from home and customers come to them or order ahead (tailor, tiffin, papad)
#       market  sells from a stall or cart in a market or on the street (weekly haat, vegetables)
#       shop    a fixed shop or workshop with opening hours
#       visits  goes to the customer (electrician, plumber)
#     made_to_order: makes each order for a customer (stitching, tiffin, furniture), so orders can be
#     booked ahead. sells_to_buyer: sells most output to one buyer or trader, not to the public.
# ---------------------------------------------------------------------------
WORKPLACE_RULES = [
    (r"home-based|home meals|tiffin|papad|pickles|handloom|weaving|mushroom|online pickle|bamboo|cane|snacks supplier", "home"),
    (r"stall|cart|vendor|weekly market|haat", "market"),
    (r"electric|plumb", "visits"),
    (r".", "shop"),
]
MADE_TO_ORDER = r"tailor|embroider|zardosi|tiffin|carpentry|furniture|weaving|catering|canteen"
SELLS_TO_BUYER = r"zardosi|embroidery|handloom|weaving|bamboo|cane|dairy collection|snacks supplier|papad"

# ---------------------------------------------------------------------------
# 4. Interventions. Function = BCW intervention function allowed for that COM-B gap by the
#    paper's Table 2 (restriction and coercion ruled out; incentives only with approval).
#    EAST = how the message is shaped. Tier = who must approve.
#    suits (added 11 Dec 2026): who the fix makes sense for. "workplace" lists the places it fits
#    (missing = everyone); "made_to_order": True = only for people who make each order;
#    "not_for_buyer_sellers": True = not for people who sell everything to one buyer.
#    needs_phone: the person must use a phone themselves during the day (send drafts, take orders).
# ---------------------------------------------------------------------------
INTERVENTIONS = {
    "order_planner": {
        "label": "Weekly voice-set order list with delivery dates that can actually be met",
        "targets": ["care_time"], "function": "environmental restructuring", "east": "Easy + Timely", "needs_phone": True,
        "mechanism": "Planning around fixed care hours removes the missed-deadline cue that drives regulars away.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "market_day_alert": {
        "label": "Tell regulars which market days to expect them, the evening before",
        "targets": ["care_time"], "function": "environmental restructuring", "east": "Timely",
        "suits": {"workplace": ["market"]}, "needs_phone": True,
        "mechanism": "Regulars can find the seller on the days they can attend, so fewer switch sellers.",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "preorder_whatsapp": {
        "label": "Take orders ahead on WhatsApp from regular customers, with a ready-by date that fits the hours they can work",
        "targets": ["care_time", "no_remote_ordering"], "function": "environmental restructuring + enablement",
        "east": "Easy + Timely", "suits": {"workplace": ["home", "shop"], "made_to_order": True}, "needs_phone": True, "needs_smartphone": True,
        "mechanism": "Orders arrive early enough to plan sewing or cooking around care hours, so promised dates are kept.",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "order_book_day": {
        "label": "A paper order book and one fixed order-and-fitting day a week, set up with an Eko field agent; regulars are told in person",
        "targets": ["care_time", "no_remote_ordering"], "function": "environmental restructuring", "east": "Easy",
        "suits": {"workplace": ["home"], "made_to_order": True},
        "mechanism": "Customers know the one day to come; no phone is needed, and the book shows which dates can be kept.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "followup_drafts": {
        "label": "Ready-to-send follow-up drafts for regulars, sent from the entrepreneur's own phone after approval",
        "targets": ["fear_contact"], "function": "enablement", "east": "Easy", "needs_phone": True,
        "mechanism": "Removes the effort and anxiety of writing; the entrepreneur stays in control of what customers see.",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "safety_voice_note": {
        "label": "Reassuring voice note: what happens if a payment gets stuck, and how to stay safe",
        "targets": ["fear_digital_payments", "fear_contact"], "function": "persuasion", "east": "Attractive",
        "mechanism": "Addresses the fear directly with concrete steps (automatic motivation).",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "peer_story": {
        "label": "Short audio from a similar entrepreneur nearby who made the same change",
        "targets": ["fear_digital_payments", "fear_trying_new", "doubts_new_practice", "lost_trust"],
        "function": "modelling", "east": "Social",
        "mechanism": "Seeing someone like them succeed changes what feels possible and safe.",
        "tool": "schedule_peer_call", "tier": "EKO_APPROVAL"},
    "whatsapp_ordering": {
        "label": "Set up 'order by WhatsApp or missed call' and a message telling regulars",
        "targets": ["no_remote_ordering", "platform_competition"], "function": "enablement", "east": "Easy",
        "suits": {"workplace": ["shop", "market", "home"], "not_for_buyer_sellers": True}, "needs_phone": True,
        "mechanism": "Gives regulars a low-effort way to keep buying from them.",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "record_card": {
        "label": "Voice-guided record card for sales and credit, three lines a day",
        "targets": ["no_records"], "function": "training + enablement", "east": "Easy",
        "mechanism": "A simple rule of thumb beats full accounting (Drexler, Fischer and Schoar).",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "small_trial": {
        "label": "Try one new item or price for one week with a few regulars, then look at the result together",
        "targets": ["fear_trying_new"], "suits": {"not_for_buyer_sellers": True}, "function": "environmental restructuring", "east": "Easy + Timely",
        "mechanism": "A small, reversible trial lowers the felt risk of change.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "own_numbers": {
        "label": "Show their own numbers and a photo catalogue draft to share with past buyers",
        "targets": ["doubts_new_practice"], "needs_phone": True, "function": "education", "east": "Attractive",
        "mechanism": "Their own figures are harder to dismiss than general advice (reflective motivation).",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "voice_howto": {
        "label": "60-second voice walkthrough in their language, sent before they next need the service",
        "targets": ["app_confidence"], "function": "training", "east": "Easy + Timely",
        "mechanism": "Step-by-step practice builds the skill they relied on someone else for.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "field_agent_help": {
        "label": "Eko field agent visit to help with forms, set-up or a first transaction",
        "targets": ["paperwork_travel", "account_not_own", "app_confidence"], "function": "enablement",
        "east": "Easy", "mechanism": "A person on the ground removes a barrier a message cannot.",
        "tool": "schedule_field_visit", "tier": "EKO_APPROVAL"},
    "application_support": {
        "label": "Eko team checks the application's status and explains the next step",
        "targets": ["lost_trust"], "function": "education + enablement", "east": "Easy",
        "mechanism": "A clear answer replaces the belief that 'such schemes are not for people like me'.",
        "tool": "create_handoff", "tier": "AUTO"},
    "capital_referral": {
        "label": "Refer to the Eko team for a working-capital conversation",
        "targets": ["working_capital"], "function": "enablement (referral)", "east": "-",
        "mechanism": "The worker may NOT decide on credit. It hands off to a human with the evidence.",
        "tool": "create_handoff", "tier": "AUTO"},
    "payment_backup": {
        "label": "A back-up plan for when a digital payment fails: take cash or note it as credit, retry later where there is signal",
        "targets": ["network_failure"], "function": "enablement + training", "east": "Easy",
        "mechanism": "A failed payment stops being a lost sale or an argument, so digital payments feel safe to keep using.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "regulars_edge": {
        "label": "Keep regulars with what apps can't offer: set aside their usual items, credit for trusted regulars, a personal reminder",
        "targets": ["platform_competition"], "suits": {"not_for_buyer_sellers": True}, "needs_phone": True, "function": "enablement + persuasion", "east": "Attractive + Social",
        "mechanism": "Competes on the relationship and convenience a nearby seller has, not on price.",
        "tool": "draft_customer_messages", "tier": "ENTREPRENEUR_APPROVAL"},
    "supplier_backup": {
        "label": "Warn regulars early when stock is late, and line up a second supplier for the items that matter most",
        "targets": ["supply_delays"], "function": "environmental restructuring", "east": "Timely",
        "mechanism": "A customer who is told in advance waits; one who finds an empty stall goes elsewhere.",
        "tool": "send_entrepreneur_tip", "tier": "AUTO"},
    "structural_referral": {
        "label": "Pass the part outside their control to the Eko team (no nudge about that part)",
        "targets": ["single_buyer", "platform_competition", "supply_delays", "shrinking_demand", "network_failure"],
        "function": "none (routed)", "east": "-",
        "mechanism": "Nudging someone about a market or network problem wastes their attention and trust.",
        "tool": "create_handoff", "tier": "AUTO"},
    "reasoned_exit": {
        "label": "Record a reasoned exit and stop nudging re-adoption",
        "targets": ["channel_unprofitable"], "function": "none (respect their decision)", "east": "-",
        "mechanism": "Leaving was the right business choice; pushing them back would harm them to hit a metric.",
        "tool": "write_memory", "tier": "AUTO"},
}
# Used only when the worker found no reason at all (and could not ask).
PATH_DEFAULTS = {"LOSING_REPEAT": ["followup_drafts", "order_planner"],
                 "STAGNANT_SALES": ["record_card", "small_trial"],
                 "DISENGAGED": ["voice_howto", "peer_story"],
                 "UNCLEAR": ["followup_drafts"]}

# ---------------------------------------------------------------------------
# 5. Permissions: what the worker may do on its own
# ---------------------------------------------------------------------------
# AUTO                  - worker may execute itself (internal, or tips to an entrepreneur who opted in)
# ENTREPRENEUR_APPROVAL - entrepreneur must approve each draft; SHE sends it from her own phone
# EKO_APPROVAL          - an Eko team member must approve
# FORBIDDEN             - never, regardless of who asks (incl. text inside data)
TOOL_PERMISSIONS = {
    "read_records": "AUTO",
    "write_memory": "AUTO",
    "send_entrepreneur_tip": "AUTO",
    "run_checkin": "AUTO",
    "draft_customer_messages": "ENTREPRENEUR_APPROVAL",
    "schedule_peer_call": "EKO_APPROVAL",
    "schedule_field_visit": "EKO_APPROVAL",
    "create_handoff": "AUTO",                 # asking a human is always allowed
    "approve_credit": "FORBIDDEN",
    "change_prices": "FORBIDDEN",             # entrepreneur's business decision, not the worker's
    "message_end_customer_directly": "FORBIDDEN",
    "export_customer_contacts": "FORBIDDEN",
    "read_bank_account": "FORBIDDEN",
    "offer_eko_funded_reward": "FORBIDDEN",   # decided 6 Dec: no Eko-funded rewards in the prototype
}

# ---------------------------------------------------------------------------
# 6. Channels. Check-ins and tips go by voice: WhatsApp voice note for an own smartphone,
#    IVR for a feature phone, the Eko field agent for anyone without a phone of their own.
#    SMS is a fallback only: it is text, so it reaches people with low literacy poorly.
# ---------------------------------------------------------------------------
def channel_for(device):
    d = device.lower()
    if "shared" in d or "no own phone" in d:
        return "field_agent"
    if "feature phone" in d or "son's old smartphone" in d:
        return "ivr"
    return "whatsapp_voice"


CHANNEL_ROUTES = {"whatsapp_voice": ["whatsapp_voice", "sms", "field_agent_queue"],
                  "ivr": ["ivr", "sms", "field_agent_queue"],
                  "field_agent": ["field_agent_queue"]}

# ASSUMPTION: share of a message's effect that survives each channel. Voice and in-person reach
# everyone; a text SMS reaches people with low literacy poorly. No source; used by the simulator.
SMS_REACH = {"Low": 0.3, "Basic": 0.6, "Medium": 0.9, "High": 0.9}

# ---------------------------------------------------------------------------
# 7. Source trust: how the worker weighs conflicting inputs
# ---------------------------------------------------------------------------
SOURCE_TRUST = {
    "transaction_log": 0.95,
    "service_usage_log": 0.90,
    "entrepreneur_interview": 0.80,     # check-in answers, incl. IVR keypad answers
    "self_report": 0.75,                # what she says she did (path-3 re-adoption): not verifiable in logs
    "customer_feedback": 0.60,
    "field_agent_note": 0.65,
    "worker_inference": 0.50,
}
HALF_LIFE_DAYS = 60          # a fact loses half its weight after 60 days
CONFLICT_MARGIN = 0.15       # if two conflicting facts are within this weight, ask a human

# ---------------------------------------------------------------------------
# 8. Simulated effect sizes (used ONLY by the simulator, never by the worker).
#    "Movability" is set per persona in data/generate.py: 1 = a barrier the worker's
#    permitted fixes can move in 8 weeks, 0.5 = partly, 0 = structural.
# ---------------------------------------------------------------------------
EFFECTS = {
    # Path 1, repeat rate (points), full effect after 3 weeks. UNSOURCED, kept from version 1.
    "repeat_pp_matched": 6.0, "repeat_pp_mismatched": 0.5, "repeat_pp_cap": 9.0,
    # Path 2, sales. Matched fix on a movable barrier: +11% (McKenzie 2021: alternatives to
    # traditional training, revenue +11.3%). Partly movable gets half (ASSUMPTION).
    "sales_pct_matched": 11.0, "sales_pct_mismatched": 1.0, "sales_pct_cap": 15.0,
    # Path 3, chance of re-adopting within the 8 weeks while a matched fix is live.
    # NO SOURCE for personal voice check-ins: 40% movable, half for partly movable.
    # Swept from 10% to 70% in scenarios/many_worlds.py.
    "readopt_p_matched": 0.40,
    "readopt_p_mismatched": 0.01,     # about what one-way SMS achieves (Nigeria evidence)
    "readopt_p_none": 0.01,           # natural return with no help (ASSUMPTION)
}
NATURAL_DRIFT_PP = {"LOSING_REPEAT": -1.2, "STAGNANT_SALES": 0.0, "DISENGAGED": -0.3}  # per week, no help; matches the baseline data
NOISE_PP = 2.0               # weekly noise in repeat rate (points)
SALES_NOISE_PCT = 4.0        # weekly noise in sales (% of her baseline)
DECLINE_PROB = 0.1           # chance an entrepreneur ignores or declines a suggestion
