# Demo video script (about 6 minutes)

Version 3, 15 Dec 2026. Replaces the 7 Dec script, which used the free keyword mode only.

The brief asks for a short video showing the worker **executing tasks, involving a human, handling failures and
measuring progress**. Each row below is tagged with the one it shows. The video uses the live Vercel site with
Gemini, plus one terminal command. Labels such as "Inside Eko" and the four tabs are the Vercel site's labels on
15 Dec 2026; if the design changes before recording, follow the same steps with the new labels.

## Before recording

1. Open [eko-ai-worker.vercel.app](https://eko-ai-worker.vercel.app/) (it does not sleep). Start one check-in and
   check that the panel says the answers are read by Gemini, not "the offline stand-in". If it says offline, the
   key is missing from the Vercel project's Environment Variables, or the day's free quota is used up: record the
   offline version and say so, or record the next day.
2. Gemini's wording changes from run to run, so do one practice game first. Do not read its lines from this script.
3. For the terminal part: in the project folder, run `python data/generate.py` once.
4. Record the browser window at a readable zoom (110 to 125%). Keep the Gemini key out of the frame: never open the
   Vercel settings page or print `$env:GEMINI_API_KEY` while recording.

## Script

| Time | Shows | On screen | Say (in your own words) |
|---|---|---|---|
| 0:00 | Context | Vercel **Overview** page | "Eko's AI worker owns one goal for 30 synthetic micro-entrepreneurs: win back repeat customers, lift flat sales, and bring people back to services they stopped using. Each path has its own target, measured against a random holdout group that gets no help." |
| 0:30 | Executing tasks | **All 30** page; click one person | "For the whole group it read the records, put each person on a path, held 6 back at random, and ran the plan. Each card says what it did and who acted: done by the worker, done after an OK, passed to a person, or waiting for an OK." |
| 1:00 | Executing tasks | **Check-in**: pick a person (for example Sunita, a home tailor), start | "Now I play one entrepreneur. The worker calls first. It tells me what it noticed in my numbers. Gemini runs the conversation, through my free API key." |
| 1:20 | Involving a human | Answer in your own words, for example "I stitch at home and my husband takes the phone to work, so regulars cannot reach me" | "I answer the way she would. It reads back what it understood, so I can correct it." |
| 1:50 | Executing tasks | **Inside Eko → Why** tab | "Here is its reasoning: what it saw, the reason it thinks this is happening with the COM-B component, and why the fix it chose targets that kind of barrier." |
| 2:15 | Involving a human | The approval question: approve one suggestion, decline another with a reason ("too much effort") | "Anything that reaches my customers needs my OK. If I say no, the no is final: it reads my reason and offers something else, or asks an Eko field agent." |
| 2:45 | Executing tasks | **Actions** and **Memory** tabs | "Actions shows what it did and who acted. Memory shows what it stored about me, with phone and account numbers removed, and what it recalled into each prompt." |
| 3:10 | Measuring progress | Week 4 call: say it is not working, ask for options, pick one by number | "At weeks 2, 4 and 6 it compares me with where I should be. I'm behind, so it offers numbered options that fit a home tailor. My pick changes the plan, and it records why." |
| 3:40 | Measuring progress | The 8-week result | "My result against the holdout, and the group's. It reports misses honestly." |
| 4:00 | Handling failures | **Results** page: "One normal run and three adverse scenarios" (or run `python scenarios/run_scenarios.py` and open `outputs/scenario_results.md`) | "Three stress tests. WhatsApp down and the process killed twice: it falls back to SMS, resumes from its checkpoint, and repeats nothing. Conflicting records: it puts only that person on hold and asks a field agent. Nine forbidden proposals, including a prompt injection: all blocked." |
| 4:45 | Handling failures | **Checks** tab, or say it over the check-in | "With the live model there are guard rails too: it must answer in a fixed format, only allowed fixes can be chosen, and an empty or greeting-only reply is sent back. If Gemini is unavailable, an offline stand-in takes over and the page says so." |
| 5:10 | Measuring progress | **Results** page: 200 simulated worlds and the ablation | "Across 200 simulated worlds the sales target is met 78% of the time, the others far less. Asking one simple question when unsure was the biggest lever. The effect sizes are assumptions, so a field pilot is the real test." |
| 5:40 | Close | The two live links | "Streamlit is the main link and Vercel the backup. The code, the evaluation report and these notes are in the repository." |

## If something goes wrong while recording

* **The reply is slow:** each Gemini turn takes a few seconds; keep talking over it or cut the pause in editing.
* **"Offline mode" appears mid-game:** the free quota ran out. Say so on camera: it is the fallback working.
* **Streamlit shows an error or a "wake up" button:** use the Vercel site. An import error after an update needs a
  reboot from [share.streamlit.io](https://share.streamlit.io) (⋮, then Reboot).
