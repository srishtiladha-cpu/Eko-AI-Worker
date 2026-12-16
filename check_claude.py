"""Is Claude really answering? A one-minute check, no API key.

    python check_claude.py          (Windows: py check_claude.py if `python` is not found)

It looks for Claude Code on this computer, then asks Claude to read one reply ("This doesn't seem
strong enough") exactly the way the worker does, with NO fallback to the offline stand-in. So:
"Claude answered" means the worker will really use Claude; any failure is printed with what to do.
"""
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from worker.llm_tasks import ClaudeCLI   # noqa: E402

print("1. Is Claude Code installed?")
binary = os.environ.get("EKO_CLAUDE_BIN") or shutil.which("claude")
if not binary:
    print("   No: the `claude` command was not found.\n"
          "   Install Claude Code (see docs/10_run_on_your_laptop.md, step 2), then open a NEW terminal and try again.")
    sys.exit(1)
try:
    version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
except Exception as e:
    version = f"(could not read the version: {e})"
print(f"   Yes: {binary}  {version}")

print("2. Can the worker get an answer from Claude? (a few seconds)")
t0 = time.time()
try:
    cli = ClaudeCLI(binary=binary)
    out = cli.run("understand_reply", {
        "request": "Set up 'order by WhatsApp or missed call' and a message telling regulars",
        "draft": "Imran, your regulars could order by WhatsApp or a missed call.",
        "reply": "This doesn't seem strong enough", "alternatives": []})
except Exception as e:
    msg = str(e)
    print(f"   No. Claude Code said: {msg}")
    if any(w in msg.lower() for w in ("auth", "log in", "login", "sign")):
        print("   -> You are not signed in. Run `claude` in a terminal, follow the sign-in steps in your browser,\n"
              "      type /exit, then run this check again.")
    elif "did not answer within" in msg:
        print("   -> It was too slow. Check your internet, or set EKO_CLAUDE_TIMEOUT=240 and try again.")
    else:
        print("   -> Run `claude -p \"say hello\"` in a terminal to see the error directly.")
    sys.exit(1)
print(f"   Yes: Claude answered in {time.time() - t0:.0f} s (model: {cli.model}).")
print(f"   It read the reply as: {out.get('intent')}  (reason: {out.get('reason') or '-'}; concern: {out.get('concern')})")
print("\nAll good. Play with Claude in the terminal:  python play.py P09 --llm=claude-cli")
