"""Command line for running the worker by hand (good for the demo video).

  python cli.py run    demo                 start (or continue) run 'demo'
  python cli.py status demo                 where the run is, and open questions for humans
  python cli.py respond demo H-P03-followup_drafts-initial '{"decision":"approve"}'
  python cli.py respond-all demo            let the simulated humans answer everything open
  python cli.py resume demo                 continue after humans responded
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from worker.agent import Worker            # noqa: E402
from worker.humans import answer_all       # noqa: E402

DATA, OUT = os.path.join(HERE, "data"), os.path.join(HERE, "outputs")


def status(w):
    s = w.state
    print(f"run={s['run_id']} status={s['status']} steps_done={s['completed_steps']} resumes={s['resumes']}")
    if "measure" in s:
        print(f"measurement week {s['measure']['week']}/8")
    for h in w.m.handoffs(status="open"):
        print(f"  OPEN {h['id']:<40} -> {h['to_whom']:<12} [{h['kind']}] {h['question'][:90]}")
    if s.get("results"):
        print(json.dumps(s["results"], indent=2))


def main():
    if len(sys.argv) < 3:
        print(__doc__); return
    cmd, run_id = sys.argv[1], sys.argv[2]
    w = Worker(run_id, DATA, OUT)
    if cmd in ("run", "resume"):
        print("->", w.run()); status(w)
    elif cmd == "status":
        status(w)
    elif cmd == "respond":
        w.m.answer_handoff(sys.argv[3], json.loads(sys.argv[4])); print("answered", sys.argv[3])
    elif cmd == "respond-all":
        print("answered", len(answer_all(w.m)), "handoffs")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
