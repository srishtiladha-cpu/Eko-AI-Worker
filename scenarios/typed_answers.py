"""Typed answers for testing how well the interactive mode understands free text.

TEST: written on 7 Dec 2026 before the wider live keyword list was written, and NOT used to pick
its words. Each answer lists the reason(s) a person would mean; "none" means no catalogue reason
fits (the worker should then ask the keypad question). Mixes plain English, very short answers,
Hinglish and indirect phrasings. Two are the answers Srishti typed on the live demo.
"""
TEST = [
    # care_time
    ("I look after my kids and my old mother, no time left for the shop", {"care_time"}),
    ("too much housework", {"care_time"}),
    ("bachchon ko sambhalna padta hai, time nahi milta", {"care_time"}),
    ("My husband was ill for two months and I was at the hospital", {"care_time"}),
    ("busy with family", {"care_time"}),
    # fear_contact
    ("I forgot to call my regulars back, and I feel shy to message them", {"fear_contact"}),
    ("I don't like disturbing customers with messages", {"fear_contact"}),
    ("sharam aati hai customer ko phone karne mein", {"fear_contact"}),
    ("I never follow up with them", {"fear_contact"}),
    ("I am too shy", {"fear_contact"}),
    # fear_digital_payments
    ("I am scared of online payments, my cousin got cheated", {"fear_digital_payments"}),
    ("cash only, UPI is risky", {"fear_digital_payments"}),
    ("online payment mein dhokha ho jata hai", {"fear_digital_payments"}),
    ("afraid of scams", {"fear_digital_payments"}),
    # no_remote_ordering
    ("Customers want home delivery but I can't leave the shop", {"no_remote_ordering"}),
    ("people want to order on phone, I don't take phone orders", {"no_remote_ordering"}),
    ("ghar pe delivery nahi kar sakti", {"no_remote_ordering"}),
    # no_records
    ("I don't keep any accounts, everything is in my head", {"no_records"}),
    ("don't know who owes me money", {"no_records"}),
    ("koi hisab kitab nahi rakhta", {"no_records"}),
    ("I don't track what sells", {"no_records"}),
    # fear_trying_new
    ("scared that if I stock something new it won't sell", {"fear_trying_new"}),
    ("what if customers leave if I change things", {"fear_trying_new"}),
    ("naya maal rakhne se darr lagta hai", {"fear_trying_new"}),
    # doubts_new_practice
    ("These things don't work for small people like us", {"doubts_new_practice"}),
    ("I don't think it will help", {"doubts_new_practice"}),
    ("ye sab hamare jaise logon ke liye nahi hai", {"doubts_new_practice"}),
    # app_confidence
    ("I don't know how to use the app", {"app_confidence"}),
    ("my son used to do it on the phone, now he has gone to the city", {"app_confidence"}),
    ("phone chalana nahi aata", {"app_confidence"}),
    ("the app is too difficult", {"app_confidence"}),
    ("can't read the screen", {"app_confidence"}),
    # lost_trust
    ("They rejected me last time so why try again", {"lost_trust"}),
    ("nobody replied when I applied", {"lost_trust"}),
    ("ek baar mana kar diya, ab bharosa nahi", {"lost_trust"}),
    # paperwork_travel
    ("too many papers and the bank is far", {"paperwork_travel"}),
    ("I can't go to the office again and again", {"paperwork_travel"}),
    ("documents bahut maangte hain", {"paperwork_travel"}),
    # account_not_own
    ("The account is in my husband's name", {"account_not_own"}),
    ("my father-in-law keeps the money", {"account_not_own"}),
    ("pati ke naam pe khata hai", {"account_not_own"}),
    # working_capital
    ("I have no money to buy stock", {"working_capital"}),
    ("no money", {"working_capital"}),
    ("paise nahi hain maal lene ke liye", {"working_capital"}),
    ("can't afford a new machine", {"working_capital"}),
    # single_buyer
    ("Only one trader buys from me and he fixes the rate", {"single_buyer"}),
    ("the middleman pays very little", {"single_buyer"}),
    ("ek hi vyapari leta hai", {"single_buyer"}),
    # platform_competition
    ("The big shop and online apps sell cheaper", {"platform_competition"}),
    ("people buy from Amazon now", {"platform_competition"}),
    ("new supermarket opened nearby", {"platform_competition"}),
    # supply_delays
    ("My supplier is always late", {"supply_delays"}),
    ("stock doesn't come on time", {"supply_delays"}),
    ("maal time pe nahi aata", {"supply_delays"}),
    # shrinking_demand
    ("my customers dropped, so I don't need a loan now", {"shrinking_demand"}),
    ("fewer customers these days", {"shrinking_demand"}),
    ("nobody wants this anymore", {"shrinking_demand"}),
    ("grahak kam ho gaye", {"shrinking_demand"}),
    ("business is down", {"shrinking_demand"}),
    # network_failure
    ("no network in my village", {"network_failure"}),
    ("payments keep failing", {"network_failure"}),
    ("net nahi chalta yahan", {"network_failure"}),
    # channel_unprofitable
    ("They take too much commission, not worth it", {"channel_unprofitable"}),
    ("I was losing money on it so I stopped", {"channel_unprofitable"}),
    ("fayda nahi tha", {"channel_unprofitable"}),
    # several reasons at once
    ("no money for stock and the supplier is late too", {"working_capital", "supply_delays"}),
    ("kids at home and I am scared of online payments", {"care_time", "fear_digital_payments"}),
    # nothing in the catalogue fits
    ("I don't know", set()),
    ("everything is fine", set()),
    ("hmm", set()),
]
