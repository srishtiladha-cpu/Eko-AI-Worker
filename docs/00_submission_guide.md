# Submission guide: where each required item is

15 Dec 2026. The assignment asks for six items. This page maps each one to the files in this repository.

| # | Required item | Where it is | Status |
|---|---|---|---|
| 1 | A working prototype, workflow files or reproducible instructions | Live: [Streamlit](https://eko-ai-worker-jgf4beh2eg4tu36rzv4ygt.streamlit.app/) (main) and [Vercel](https://eko-ai-worker.vercel.app/) (backup). Code: this repository. Instructions: `README.md` ("Run it"), `docs/10_run_on_your_laptop.md`, and the quick start below | Ready |
| 2 | A short demo video: executing tasks, involving a human, handling failures, measuring progress | Script: `docs/06_demo_video_script.md` | **To record** |
| 3 | An architecture or process diagram: workflow, context, memory, tools, inference, data | `docs/02_architecture.md` (diagrams) and `docs/architecture.html` (one-page visual) | Ready |
| 4 | An evaluation report: what works, what failed, results, what to improve | `docs/03_evaluation_report.md` | Ready (Gemini's reading accuracy not yet measured, stated in the report) |
| 5 | A learning note on one unfamiliar AI concept | `docs/04_learning_note.md` (connecting the worker to a live language model with an API key) | Ready |
| 6 | Personal contribution and use of AI tools | `docs/05_contribution_and_ai_use.md` | Ready, one point to confirm |
| + | Concept note | `docs/12_concept_note.md` | Ready |

Background notes, in date order: `01_design.md`, `07_interactive_review.md`, `08_personalisation_llm_replanning.md`,
`09_replies_and_claude_without_key.md`, `11_gemini_personalisation_memory.md`.

## Quick start (reproducible)

```bash
pip install -r requirements.txt
bash run_all.sh                 # every batch result in outputs/, about 2 minutes, no key needed
python play.py P01              # play Sunita yourself, offline
python play.py P01 --gemini     # the same with Gemini (set GEMINI_API_KEY first; a free key from aistudio.google.com/apikey)
streamlit run streamlit_app.py  # the web version on your own computer
```

All data is synthetic. The batch results are deterministic, so they come out the same on every run.
