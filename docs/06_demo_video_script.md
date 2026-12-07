# Demo video script (about 6 minutes)

Version 2, 7 Dec 2026. The brief asks for a short video showing the worker executing tasks, involving
a person, handling failures and measuring progress. Record the terminal (PowerShell is fine) plus a
text editor. Commands assume you are in `eko-ai-worker/`. Run `python data/generate.py` once before
recording. The video uses the free keyword mode. Claude mode exists in the code but was not run, to
avoid the cost of an API key; mention it once as a limitation.

**Web version for the video (optional):** the same check-in runs in a browser at
[https://eko-ai-worker-jgf4beh2eg4tu36rzv4ygt.streamlit.app/](https://eko-ai-worker-jgf4beh2eg4tu36rzv4ygt.streamlit.app/) (backup [https://eko-ai-worker.vercel.app/](https://eko-ai-worker.vercel.app/)), with a Worker activity panel beside the chat that shows
each permission check, approval and simulated action as it happens. Open it a few minutes before recording, as the
Streamlit app may need to wake up. Show the link on screen at the end so reviewers can try it.

Typed answers that the keyword reader understands (use these so the demo flows): "I look after my
children so I cannot open the stall on time", "I feel shy messaging customers so I never follow up",
"I do not keep any records of sales or who owes me". To show the fallback question, type something
vague like "things are just slow".

| Time | Show | Say |
|---|---|---|
| 0:00 | `README.md`, the Goal table | "The worker owns one goal for 30 synthetic micro-entrepreneurs, with three paths: losing repeat customers, flat sales, and people who stopped using a service. Each path has its own target, measured against a random holdout." |
| 0:30 | `docs/01_design.md`, reasons and interventions tables | "Numbers decide what is happening; people's words decide why. Every reason has a COM-B code, and every fix has a behavioural reason. Reasons outside their control go to Eko, not into a nudge." |
| 1:00 | `python play.py --list`, then `python play.py P09` | "I'm playing Mithu, a vegetable seller on a feature phone. The worker calls me first, because the records show regulars coming back less." |
| 1:15 | Type: "I look after my children so I cannot open the stall on time" | "It reads my answer and tells me what it understood, with the COM-B code: care work, a physical-opportunity gap." |
| 1:40 | Type yes; show the plan and the approval voice note; approve (or edit) | "It picks fixes that target that reason and explains why each should work. Nothing reaches my customers without my OK." |
| 2:15 | Week-4 follow-up: describe how it is going; answer the yes/no | "At week 4 it shows my own numbers against similar sellers and asks how it's going. If I give a new reason, it changes the plan; if nothing fits, it sends a field agent instead of guessing." |
| 2:45 | The result table | "My repeat rate against the holdout, and what the whole group achieved. It reports the misses honestly." |
| 3:00 | (optional) `python play.py P10`, type "things are just slow" | "When it can't tell why, it doesn't guess: it asks one keypad question. The free keyword reader now catches many everyday answers, including Hinglish, but it is still keyword matching, which is why the code also has a Claude mode. I didn't run it, to avoid API cost." |
| 3:40 | `python scenarios/run_scenarios.py`, open `outputs/scenario_results.md` | "Now the stress tests. Conflicting information: only one person is put on hold and a field agent verifies. WhatsApp down plus two crashes: it falls back to SMS, resumes, no duplicates. Nine unauthorised proposals, including a prompt injection: all blocked." |
| 4:30 | `outputs/many_worlds.md` | "Across 200 simulated worlds the sales target is met 77% of the time, the others far less. The 35% re-adoption target needs about 80% of fixable people to come back, so it's a stretch target." |
| 5:00 | `docs/03_evaluation_report.md`, ablation table | "Asking one simple question was the biggest lever: from 24% to 91% of fixes matching a real reason." |
| 5:30 | `docs/03_evaluation_report.md`, "What failed" | "What failed: at first the keyword reader understood only 31% of typed answers (a wider list now finds a right reason in 17 of 30 unseen notes, but it still can't follow 'I am not shy'), network and app-competition problems first got no help, and the week-4 review does nothing in batch runs. Here is what I changed and what I'd test next in the field." |
