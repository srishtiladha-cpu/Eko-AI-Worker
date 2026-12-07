"""Run play.py in Claude mode against a FAKE Anthropic client (no network), to test the plumbing."""
import json, sys, types, runpy
import os
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import worker.llm as L

class FakeMessages:
    calls = []
    def create(self, **kw):
        FakeMessages.calls.append(kw)
        sysmsg, user = kw["system"], kw["messages"][0]["content"]
        assert kw["output_config"]["format"]["type"] == "json_schema"
        if "TASK: a check-in call" in sysmsg:
            n = user.count("Assistant:")
            if n == 0:
                out = {"action": "ask", "say": "Namaste Mithu. Fewer regulars come back lately. What has changed for you?", "reasoning": "Open question first.", "summary": "", "barriers": []}
            elif n == 1:
                out = {"action": "ask", "say": "You said you open late. Is that because of work at home?", "reasoning": "Follow up on opening late.", "summary": "", "barriers": []}
            else:
                out = {"action": "finish", "say": "So caring for family limits your hours. Thank you.", "reasoning": "Main reason is clear.", "summary": "Care work limits opening hours; regulars find the stall closed.",
                       "barriers": [{"id": "care_time", "confidence": 0.9, "evidence": "I look after my mother-in-law, call 9876543210"}, {"id": "made_up", "confidence": 2, "evidence": "x"}]}
        elif "TASK: choose the help" in sysmsg:
            allowed = kw["output_config"]["format"]["schema"]["properties"]["choices"]["items"]["properties"]["intervention"]["enum"]
            out = {"reasoning": "Market-day alert fits fixed care hours best.", "choices": [
                {"intervention": allowed[-1], "why_for_this_person": "You can only open some days, so tell regulars which ones.", "message_to_entrepreneur": "Mithu, since home care keeps you busy, let us tell your regulars the days you will be there. Here is a draft you can change."},
                {"intervention": "approve_credit", "why_for_this_person": "x", "message_to_entrepreneur": "Your loan is approved"}]}
        else:  # midpoint
            n = user.count("Assistant:")
            if n == 0:
                out = {"action": "ask", "say": "Your regulars are coming back a bit more. How is it going?", "reasoning": "Share numbers, ask.", "summary": "", "barriers": [], "working": True, "swap_to": "none", "message_to_entrepreneur": ""}
            else:
                out = {"action": "finish", "say": "I will send you ready messages for your regulars.", "reasoning": "New reason: shy to message.", "summary": "Shy to message regulars.",
                       "barriers": [{"id": "fear_contact", "confidence": 0.8, "evidence": "I feel shy to message them"}], "working": False, "swap_to": "followup_drafts",
                       "message_to_entrepreneur": "Mithu, here is a short message for your regulars. Send it from your phone only if you like it."}
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=json.dumps(out))],
                                     usage=types.SimpleNamespace(input_tokens=1500, output_tokens=200), stop_reason="end_turn")

orig = L.ClaudeBrain.__init__
def fake_init(self, model=L.DEFAULT_MODEL, client=None):
    orig(self, model, client=types.SimpleNamespace(messages=FakeMessages()))
L.ClaudeBrain.__init__ = fake_init
sys.argv = ["play.py", "P09", "--claude"]
runpy.run_path(os.path.join(HERE, "play.py"), run_name="__main__")
print("\nFAKE CALLS:", len(FakeMessages.calls))
