# Run the worker on your laptop with real Claude (no API key)

About 15 minutes the first time. You need a Claude plan (Pro, Max, Team or Enterprise), because Claude Code
signs in with your Claude account. Each step says what to type for **Windows** and for **Mac**.

**A terminal** is the window where you type commands.
Windows: press the Start key, type `PowerShell`, open "Windows PowerShell".
Mac: press Cmd + Space, type `Terminal`, press Enter.

## 1. Install Python (skip if you have it)

Type `python --version` (Mac: `python3 --version`). If it prints `Python 3.10` or newer, go to step 2.

* Windows: download Python from https://www.python.org/downloads/ and run it. **Tick "Add python.exe to PATH"**
  on the first screen. Close PowerShell and open a new one.
* Mac: download it from https://www.python.org/downloads/ and run the installer.

From here on, Mac users type `python3` wherever this guide says `python`. (On Windows, if `python` is not found,
try `py`.)

## 2. Install Claude Code

* Windows (PowerShell): `irm https://claude.ai/install.ps1 | iex`
* Mac: `curl -fsSL https://claude.ai/install.sh | bash`

It shows no progress while it downloads. When it finishes, **close the terminal and open a new one**, then type
`claude --version`. It should print a number followed by `(Claude Code)`.
(Official instructions, if anything differs: https://code.claude.com/docs/en/quickstart)

## 3. Sign in to Claude Code (once)

Type `claude` and press Enter. It opens your browser: sign in with your Claude account and approve. When the
Claude Code prompt appears in the terminal, type `/exit`. You stay signed in from now on.

## 4. Get the project

Easiest, no extra tools: open the branch in your browser (you need to be signed in to GitHub):
https://github.com/srishtiladha-cpu/Eko-AI-Worker/tree/claude/project-thread-vm6yf8
Click the green **Code** button, then **Download ZIP**. Unzip it somewhere simple, such as your Desktop.
(Once PR 9 is merged, use the `main` branch instead.)

In the terminal, go into the unzipped folder. The easy way: type `cd ` (with a space), drag the folder from
File Explorer or Finder into the terminal window, press Enter.

If you use git instead: `git clone -b claude/project-thread-vm6yf8 https://github.com/srishtiladha-cpu/Eko-AI-Worker.git`
then `cd Eko-AI-Worker`.

## 5. Install what the web page needs (once)

`python -m pip install -r requirements.txt`

## 6. Check that Claude really answers

`python check_claude.py`

It finds Claude Code, then asks Claude to read one reply ("This doesn't seem strong enough") the same way the worker
does, **without** the offline stand-in as a backup. You want to see:

```
   Yes: Claude answered in 6 s (model: haiku).
   It read the reply as: decline ...
All good.
```

If it says "No", it also says what to do (see "If Claude is not answering" below).

## 7. Play with Claude

`python play.py P18 --llm=claude-cli`

The game runs in the terminal. Claude reads your answers through Claude Code, with no API key. Add `--claude` to
have Claude ask the questions too (slower). Leave the terminal open while you play; press Ctrl + C to stop.

The web page (`python -m streamlit run streamlit_app.py`, then open `http://localhost:8501`) is the same page as
the Vercel site since 16 Dec 2026. It offers Gemini (when `GEMINI_API_KEY` is in `.streamlit/secrets.toml`) or the
offline stand-in, not Claude Code.

## 8. How to tell Claude is being used, not the stand-in

* At the start the game prints "Claude reads your answers (..., through Claude Code on this computer, no API key)".
* After each approval reply it prints who read it: "how the worker read it (Claude)" or "(offline stand-in)".
* If Claude could not answer, it says so, with the reason, and the offline stand-in reads that answer instead.
* Each Claude answer takes a few seconds.

## If Claude is not answering

| What you see | What to do |
|---|---|
| `claude` "not found" or "not recognized" | Close the terminal and open a new one. Still not found: run the install command from step 2 again. |
| "not signed in", "Authentication error", "log in" | Run `claude`, sign in in the browser, type `/exit`, then `python check_claude.py` again. |
| "did not answer within 120 seconds" | Check your internet. Or allow longer: Windows `$env:EKO_CLAUDE_TIMEOUT=240`, Mac `export EKO_CLAUDE_TIMEOUT=240`, in the same terminal before starting the game. |
| A usage-limit message | Your Claude plan's limit was reached; it resets later. The demo keeps working with the stand-in meanwhile. |
| The game says Claude Code is not installed | Check `claude --version` works in that same terminal, then start the game again. |
| Anything else | Run `claude -p "say hello"` to see Claude Code's own message, and send me a screenshot. |

Whatever goes wrong, the demo never stops: the offline stand-in takes over and the page says so.

## Good to know

* This only works on a computer where Claude Code is installed and signed in. The Streamlit Cloud and Vercel sites
  keep using the offline stand-in.
* Use counts against your Claude plan's limits; there is no separate bill.
* Claude gets no tools in this setup: it can only answer, never open files or run anything on your laptop.
* The terminal game works too: `python play.py P18 --llm=claude-cli` (add `--claude` for a Claude-led conversation).
