# Architecture: workflow, context, memory, tools, inference, data

Version 3, 15 Dec 2026 (version 2 was 7 Dec). Covers brief items 4 to 7 and the submission's architecture diagram.
The diagrams are Mermaid; they render on GitHub, or paste them into https://mermaid.live. A one-page visual version
is in [`architecture.html`](architecture.html) (open it in a browser), and a single-page diagram for the submission
is in [`submission/eko_architecture_diagram.png`](submission/eko_architecture_diagram.png) (also PDF and HTML). Short forms are explained in `01_design.md`.

**What changed since 7 Dec:** the language model is now live (Google Gemini by default, Claude as an alternative,
an offline stand-in as fallback); every prompt carries the person's profile and a summary of the memory; a plan
critic checks the help; the memory stores the whole conversation (redacted); progress reviews at weeks 2, 4 and 6
re-plan; and two web apps (Streamlit and Vercel) show the worker's reasoning, actions, memory and checks.

## Process diagram

```mermaid
flowchart TD
    subgraph DATA["Data (synthetic)"]
        TL[(Transaction log)]
        SU[(Service-usage log)]
        FN[/Field-agent notes/]
        CF[/Customer feedback/]
    end

    subgraph WORKER["Eko Growth Worker (owns Goal G2)"]
        L["1 Listener<br/>redact PII, quarantine injected instructions"]
        A["2 Auditor<br/>weigh sources by trust x age,<br/>resolve or escalate conflicts"]
        S["3 Strategist<br/>pick path from numbers,<br/>random holdout 2 per path"]
        I["4 Interviewer<br/>voice check-in on the path,<br/>code reasons with COM-B"]
        P["5 Planner<br/>reason -> allowed fixes;<br/>outside reasons -> Eko"]
        O["6 Operator<br/>tools through permission guard,<br/>retry, fall back, hand off"]
        AN["7 Analyst<br/>weekly simulation, DiD vs holdout,<br/>week-4 review, pooled test"]
    end

    subgraph LLM["Inference: Gemini (free API key) or Claude; offline stand-in if unavailable"]
        CQ["runs the check-in,<br/>reads reasons and replies"]
        CP2["chooses and words fixes<br/>from the allowed list;<br/>plan critic rejects misfits"]
        CM["week 2/4/6 reviews:<br/>diagnose, offer options, re-plan"]
    end

    subgraph MEM["Memory: one SQLite file"]
        F[(facts + source + trust + date)]
        R[(relations: HAS_BARRIER, CODED_AS, IN_SEGMENT)]
        E[(episodes = history)]
        ACT[(idempotent action log)]
        H[(handoffs)]
        CPT[(checkpoints)]
        CONV[(conversation, redacted;<br/>summary goes into every prompt)]
    end

    subgraph GUARD["Permission guard (default deny)"]
        AUTO[AUTO: tips, check-ins, referrals]
        EA[ENTREPRENEUR approval:<br/>customer drafts]
        EK[EKO approval:<br/>peer calls, field visits]
        X[FORBIDDEN: credit, prices, contacts export,<br/>bank data, Eko-funded rewards, messaging customers]
    end

    subgraph HUM["People"]
        ENT((Entrepreneur))
        EKO((Eko team / field agent))
    end

    DATA --> L --> A --> S --> I --> P --> O --> AN
    AN -- "week 4: not moving -> swap or escalate" --> O
    I -. "rules check every answer" .-> CQ
    P -. "rules check every choice" .-> CP2
    AN -. "rules check every proposal" .-> CM
    L & A & S & I & P & O & AN <--> MEM
    O --> GUARD
    AUTO --> OUT[/Outbox: WhatsApp voice or IVR, then SMS, then field-agent queue/]
    EA -. "approve / edit / decline" .-> ENT
    EK -. "handoff" .-> EKO
    X -. "blocked + security review" .-> EKO
    A -. "conflict: please verify" .-> EKO
    I -. "no phone / no consent / sensitive" .-> EKO
    P -. "unsure why: 1 keypad question" .-> ENT
    ENT & EKO -- "answer, then resume from checkpoint" --> O
```

## Added 11 Dec 2026: profile check, language-model layer, progress reviews

* **Strategist** checks each candidate fix against the person's profile (`worker/personalize.py`: where they
  work, made to order, sells to one buyer, phone) and skips fixes that do not suit them, with a logged reason.
* **Listener / Interviewer** read text through `worker/llm_tasks.py` (back ends: offline stand-in by default,
  Claude Haiku 5.5, gpt-4.1-mini). Fixed JSON answer formats; the rules validate every answer; keyword rules
  are the fallback.
* **Analyst** runs progress reviews at weeks 2, 4 and 6 (`_progress_review`). Behind twice in a row: a
  `progress_checkin` handoff asks the person, the model layer diagnoses the cause, and `_replan` stops what
  they cannot use, records constraints (such as no phone in the day), adds the next suitable fix or asks the
  Eko team, and logs one sentence. Resumable like every other step: answers are waited for, then the review
  continues where it stopped.

## Resume and failure handling

```mermaid
sequenceDiagram
    participant W as Worker
    participant M as Memory (SQLite)
    participant T as Tools + guard
    participant H as Person
    W->>M: load checkpoint (step, items, week)
    loop each planned action
        W->>M: already done? (idempotency key)
        alt done
            M-->>W: skip (no duplicate)
        else needs approval
            W->>M: open handoff (once only)
            W-->>H: specific question + draft + why
        else allowed
            W->>T: call tool
            T-->>T: WhatsApp voice or IVR fails x3, then SMS, then field-agent queue
            T->>M: record done, then checkpoint
        end
    end
    W->>M: status WAITING_FOR_HUMAN, save checkpoint
    H->>M: answer handoff
    W->>M: resume: completed steps and actions are skipped
```

## Model-led mode (Gemini or Claude): who decides what

| Decision | Claude may | The rules decide |
|---|---|---|
| What to ask next in a check-in | yes, up to 4 questions (3 at week 4) | the cap; no questions about money control; no requests for numbers or OTPs |
| Which reasons the person gave | propose up to 3 catalogue ids with a quote | only catalogue ids accepted; COM-B code always from the catalogue; confidence capped |
| Which help to give | pick 1 or 2 from the allowed list and word the message | the allowed list (fixes that target a stated reason); structural routing; who must approve |
| The message text | write it, under 60 words | redaction; 400-character cap; messages about loans, rewards, discounts, OTPs and similar are replaced by the template |
| Week 4: keep or swap | propose a swap | only swaps that target a reason the person gave; otherwise escalate to a field agent |
| Anything else (credit, prices, contacting customers) | no | forbidden tools are blocked whoever proposes them |

Since 14 Dec the same table applies to Gemini, with two more checks: a reply that is empty, only a greeting or a
repeat is sent back to the model (up to 3 calls) before the rules take over, and a plan critic (rules, then a strict
reviewer call) rejects help that does not fit the person's profile.

Any error (no key, no network, unexpected output, a used-up free quota) falls back to the offline stand-in and is
logged and shown on the page. Keys are read from environment variables (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`), the
Streamlit app's Secrets or the Vercel project's Environment Variables, held in memory only, never written to disk,
logs or the outbox, and never sent to the browser. **Tested live:** Gemini, on Srishti's laptop and on both sites
(see `03_evaluation_report.md`, section 6). **Not run against the real API:** Claude, to avoid the cost of a key.

## The two web apps

Since 16 Dec 2026 both sites show the same page (`public/`), so the screens, flow, words and look are identical.

| | Streamlit (main link) | Vercel (backup) |
|---|---|---|
| The page | `public/` drawn as one full-window Streamlit component (`streamlit_app.py`); `public/bridge.js` passes each `/api/` request to Python | `public/` served as static files |
| Who answers `/api/...` | `webapp/routes.py`, called from `streamlit_app.py` | `webapp/routes.py`, called from the functions in `api/` |
| How the check-in runs | The same in both: the browser sends the answers so far, the server replays the game, and each Gemini answer travels on a "tape" so it is not asked again (`webapp/replay.py`, `webapp/tape.py`). Gemini through Google's REST API with the standard library (`worker/gemini_rest.py`) | |

## How each brief item is covered

| Brief item | Where | How |
|---|---|---|
| **4 Context and memory**: collect, evaluate, retrieve, remember | `memory.py`, `agent.py` (Listener, Auditor) | Each fact has a source, a date and a trust weight (source trust x 0.5^(age/60 days)). `resolve()` returns clear, resolved by trust, outdated and ignored, or conflict for a person |
| Trustworthy vs outdated vs conflicting | `config.SOURCE_TRUST`, `Memory.resolve` | A 190-day-old note is ignored; "sales up" notes are overruled by logs and kept as a perception-gap insight; a fresh "I closed the shop" vs last week's sales is too close to call, so a person is asked and only that entrepreneur waits |
| Not keeping unnecessary or sensitive data | `privacy.py`, `agent._add_barrier`, `agent._live_checkin` | Phone, account, Aadhaar-like and UPI strings are redacted before storage or any model call. Raw answers are not stored. For family control of money only the code is kept. Ground-truth columns are stripped before the worker sees the data. 0 PII strings found in memory in every scenario and in 248 interactive test games |
| **5 Harness**: tools, permissions | `tools.py`, `config.TOOL_PERMISSIONS` | Four tiers; an unknown tool is forbidden by default. The planner (rules or Claude) proposes, the guard decides |
| State, failures, resume without repeating | `memory.checkpoints`, `memory.actions` | Checkpoint after every step and action; every action has an idempotency key; retries with channel fallback; a delivery failure opens a field-agent handoff |
| **6 Inference and data** | `classifiers.py`, `llm.py`, `scenarios/compare_models.py` | Keyword rules vs naive Bayes vs hybrid vs the offline stand-in measured (`compare_classifiers.py`); Gemini runs the live conversation, Claude is an alternative. **Real-model reading accuracy pending** (`compare_classifiers.py --llm gemini` not yet run) |
| Structured, qualitative, semantic, relationships, history | one SQLite file | Structured = weekly metrics; qualitative = short redacted evidence; semantic = facts; relationships = HAS_BARRIER, CODED_AS (reason to COM-B code), IN_SEGMENT; history = episodes and actions |
| **7 Coordination and people** | `agent.py`, `humans.py`, `cli.py`, `play.py` | Sub-agents are plain functions with one job each, sharing memory, which keeps them debuggable. People get specific, answerable questions (approve this draft; press 1 to 8; verify this fact; is this what you meant?), and the worker resumes exactly where it stopped. In interactive mode a real person plays one entrepreneur |

## When the worker involves a person

| Situation | Who | Does the worker wait? |
|---|---|---|
| A message that will reach their customers | Entrepreneur | Waits for that action only; everything else continues |
| It does not know why they are struggling, or got it wrong | Entrepreneur (one keypad question) | Waits for their plan only |
| No phone of their own | Eko field agent runs the check-in | Waits for that person only |
| No consent to messages | Eko field agent asks if they want support | Sends nothing to them |
| Family control of money mentioned | Eko field agent, in person and in private, if they want | Does not probe or store details |
| Sources disagree and trust is too close to call | Eko field team | Puts that entrepreneur on hold; the others continue |
| Credit, a peer's time, a field visit, a reason outside their control | Eko team | Never decides itself |
| Week 4: not moving and no other fix fits | Eko field agent | Logs it; the run continues |
| Forbidden proposal or prompt injection | Eko team (security review) | Blocks; does not wait |
