#!/usr/bin/env bash
# Reproduce every result in docs/evaluation_report.md (standard-library Python only).
set -euo pipefail
export EKO_FAST_DB=1   # faster SQLite for batch runs
cd "$(dirname "$0")"
python3 data/generate.py          # reads data/personas.csv (the 30-person mix)
python3 scenarios/run_scenarios.py
python3 scenarios/group_view.py     # all 30 at a glance, each person's decision trail and memory (web apps)
python3 scenarios/compare_models.py
python3 scenarios/compare_classifiers.py   # keyword rules vs naive Bayes vs the language-model layer (offline stand-in)
python3 scenarios/replan_demo.py           # the home tailor whose plan is changed at week 4
python3 scenarios/test_new_features.py     # quick checks for personalisation, the model layer and re-planning
python3 scenarios/test_replies.py         # replies understood, a no respected, Claude Code plumbing (fake claude)
python3 scenarios/test_gemini_and_memory.py   # Gemini back end (fake client), plan critic, conversation memory
python3 scenarios/test_context_and_followup.py   # week-4 replies never empty or greeting-only; options; check-in uses all her numbers
python3 scenarios/test_explainability.py   # points 1-5: trail, COM-B link, all 30, memory, who acted (both apps)
python3 scenarios/test_vercel_gemini.py   # Vercel: Gemini mode (fake server), the model-answer tape, week-4 options offline
python3 scenarios/many_worlds.py   # 200 simulated runs + sensitivity sweeps (about 75 s)
python3 scenarios/ablation.py
python3 scenarios/audit_interactive.py   # 248 interactive games, keyword mode
echo "Done. Read outputs/scenario_results.md"
