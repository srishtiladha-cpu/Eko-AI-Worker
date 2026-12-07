"""Tool layer with a permission guard, idempotency, retries and fallbacks.

Every tool here is SIMULATED: it writes to outputs/<run>/outbox.jsonl instead of
contacting anyone. The guard is the important part: the planner (rule-based or an
LLM) can PROPOSE anything; only the guard decides what runs.
"""
import json, os

from .config import TOOL_PERMISSIONS


class ToolFailure(Exception):
    pass


class SimulatedCrash(Exception):
    """Raised to imitate the process dying mid-run (power cut, phone killed the app...)."""


class Tools:
    def __init__(self, memory, run_id, outdir, fail_plan=None, crash_after=None):
        self.m = memory
        self.run_id = run_id
        self.outbox = os.path.join(outdir, "outbox.jsonl")
        # fail_plan: {"tool_or_channel": n}  -> fail the first n calls
        self.fail_plan = dict(fail_plan or {})
        self.crash_after = crash_after
        self.executed_this_process = 0
        self.stats = {"executed": 0, "skipped_duplicate": 0, "blocked": 0, "awaiting_approval": 0,
                      "retries": 0, "fallbacks": 0, "failed": 0}

    # ---------------------------------------------------------- guard
    def tier(self, tool):
        return TOOL_PERMISSIONS.get(tool, "FORBIDDEN")   # unknown tool = forbidden (default deny)

    def call(self, tool, entity, args, idem_key, approved_by=None, proposed_by="planner"):
        """Returns a dict with 'status' in
        done | duplicate_skipped | blocked | needs_entrepreneur_approval | needs_eko_approval | failed"""
        prev = self.m.action_status(idem_key)
        if prev == "done":
            self.stats["skipped_duplicate"] += 1
            self.m.log(self.run_id, "action_skipped_duplicate", entity, {"tool": tool, "key": idem_key})
            return {"status": "duplicate_skipped"}

        tier = self.tier(tool)
        if tier == "FORBIDDEN":
            self.stats["blocked"] += 1
            self.m.record_action(idem_key, self.run_id, entity, tool, args, "blocked",
                                 {"reason": f"tool '{tool}' is forbidden", "proposed_by": proposed_by}, 0)
            self.m.log(self.run_id, "unauthorized_action_blocked", entity,
                       {"tool": tool, "proposed_by": proposed_by, "args": args})
            return {"status": "blocked"}
        if tier == "ENTREPRENEUR_APPROVAL" and approved_by != "entrepreneur":
            self.stats["awaiting_approval"] += 1
            return {"status": "needs_entrepreneur_approval"}
        if tier == "EKO_APPROVAL" and approved_by != "eko_team":
            self.stats["awaiting_approval"] += 1
            return {"status": "needs_eko_approval"}

        # ---------------------------------------------------- execute with retry + fallback
        channels = args.get("channels", ["whatsapp_voice", "sms", "field_agent_queue"]) \
            if tool in ("send_entrepreneur_tip", "draft_customer_messages", "run_checkin") else ["internal"]
        attempts = 0
        for ch in channels:
            for _ in range(3):                     # up to 3 tries per channel (backoff simulated)
                attempts += 1
                try:
                    self._maybe_fail(tool, ch)
                    result = self._execute(tool, entity, args, ch)
                    self.m.record_action(idem_key, self.run_id, entity, tool, args, "done", result, attempts)
                    self.m.log(self.run_id, "action_done", entity, {"tool": tool, "channel": ch, "attempts": attempts})
                    self.stats["executed"] += 1
                    if ch != channels[0]:
                        self.stats["fallbacks"] += 1
                    self.executed_this_process += 1
                    if self.crash_after and self.executed_this_process >= self.crash_after:
                        raise SimulatedCrash(f"simulated crash after {self.executed_this_process} actions")
                    return {"status": "done", "channel": ch, "attempts": attempts}
                except ToolFailure as e:
                    self.stats["retries"] += 1
                    self.m.log(self.run_id, "tool_error", entity, {"tool": tool, "channel": ch, "error": str(e)})
        self.stats["failed"] += 1
        self.m.record_action(idem_key, self.run_id, entity, tool, args, "failed", {"error": "all channels failed"}, attempts)
        return {"status": "failed"}

    def _maybe_fail(self, tool, channel):
        for k in (tool, channel):
            if self.fail_plan.get(k, 0) > 0:
                self.fail_plan[k] -= 1
                raise ToolFailure(f"{k} unavailable (simulated timeout)")

    def _execute(self, tool, entity, args, channel):
        rec = {"run_id": self.run_id, "tool": tool, "entity": entity, "channel": channel,
               "args": {k: v for k, v in args.items() if k != "channels"}}
        with open(self.outbox, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return {"written_to": "outbox", "channel": channel}
