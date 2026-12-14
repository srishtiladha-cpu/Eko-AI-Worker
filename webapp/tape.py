"""Model answers kept on a "tape", so a stateless server can replay a Gemini game (added 14 Dec 2026).

The Vercel version rebuilds the whole game on every click by replaying the player's answers (see
webapp/replay.py). With a language model in the loop that replay would call the model again for every
earlier turn, and could get different answers. So every model answer (or failure) is written to a tape
in the order it was asked for, the tape goes back to the browser with the page, and the browser sends it
again with the next click. On replay the n-th call gets the n-th answer from the tape; only calls past
the end of the tape reach Gemini. The worker is deterministic given the same model answers, so the game
comes back exactly as it was.

The tape is data from the browser, so a visitor could edit it. That only changes what the "model"
proposed: every proposal still goes through the same validators and rules (what may be sent, to whom,
and with whose OK), exactly as a real model answer would.
"""
import copy

MAX_TAPE = 120


class TapeError(ValueError):
    pass


class Tape:
    """complete_json()/run() like GeminiJSON, answered from the tape first, then by `make_live()`."""
    provider = "gemini"

    def __init__(self, entries, make_live, model):
        if not isinstance(entries, list) or len(entries) > MAX_TAPE:
            raise TapeError("Bad model tape.")
        self.entries = [e for e in entries if isinstance(e, dict)]
        if len(self.entries) != len(entries):
            raise TapeError("Bad model tape entry.")
        self.pos = 0
        self.make_live, self._live = make_live, None
        self.model = model
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
        self.new_calls = 0

    def complete_json(self, system, user, schema, max_tokens=8192):
        if self.pos < len(self.entries):
            e = self.entries[self.pos]
        else:
            try:
                if self._live is None:
                    self._live = self.make_live()
                e = {"out": self._live.complete_json(system, user, schema)}
            except Exception as ex:                          # recorded, so the replay fails the same way
                e = {"error": str(ex)[:300]}
            self.entries.append(e)
            self.new_calls += 1
        self.pos += 1
        if "error" in e:
            raise RuntimeError(str(e["error"]))
        if not isinstance(e.get("out"), dict):
            raise TapeError("Bad model tape entry.")
        self.usage["calls"] += 1
        return copy.deepcopy(e["out"])

    def run(self, task, payload):
        from worker.llm_tasks import task_prompt
        return self.complete_json(*task_prompt(task, payload))

    def cost_usd(self):
        return 0.0
