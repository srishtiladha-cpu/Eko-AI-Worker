> **Out of date.** This file describes the 30 Nov 2026 version (one goal, one segment scheme). Version 2 (6 Dec 2026) changed the goal, personas, check-in paths and results: see README.md. To be rewritten.

# Personal contribution and use of AI tools

> **Template for Srishti.** Eko asks candidates to say clearly what they personally designed and
> delivered. Only you can write the first section honestly. The second section records how the AI
> assistant was used, so it can stay mostly as is. Edit anything that does not match what happened.

## What I personally designed and delivered

Fill this in. Prompts that may help:

* **Problem framing:** which barriers, segments and Goal did you choose, and why? What from your
  psychology / economics / consumer-research background shaped them (e.g. face-saving around udhaar,
  service-recovery paradox, keypad questions for low literacy)?
* **Decisions you made:** e.g. the entrepreneur stays the sender of customer messages; numbers decide
  *what*, people decide *why*; precision over recall; a holdout and diff-in-diff for measurement.
* **What you reviewed, tested or changed** in the code and the outputs.
* **What you would do differently.**

## How I used AI tools

* **Claude (Anthropic), via Claude Code**, as an engineering collaborator. From the assignment brief, it
  drafted the synthetic data generator, the worker code (memory, tools and permission guard, checkpointing,
  handoffs, simulator), the scenario and ablation scripts, and first drafts of these documents.
* AI was used for: [list, e.g. code generation, debugging, drafting the report, explaining concepts].
* I checked AI output by: [e.g. running `bash run_all.sh`, reading the outbox and handoffs, checking each
  number in the report against `outputs/`].
* Problems found in AI-generated work and fixed during the build:
  * a message template promised "double commission" and claimed money had been refunded, both
    unauthorised; it was rewritten;
  * the first keyword rules leaked phrasings from the test set; they were rewritten from training
    phrasings only;
  * a PII scan raised false alarms on long decimals; the pattern was fixed;
  * the evaluation numbers were re-checked against the generated outputs before being written down.
* No real personal, customer or financial data was given to any AI tool. All data is synthetic.
