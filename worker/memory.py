"""One SQLite file holds every kind of memory the worker uses (no separate databases needed).

  facts        semantic memory: (entity, key) -> value, with source, date, trust and evidence
  relations    graph-style edges: entrepreneur -HAS_BARRIER-> barrier, -IN_SEGMENT-> segment, -PEER_OF-> ...
  episodes     episodic memory / execution history: what happened, when, in which run
  actions      idempotent action log: the key guarantees an action is never repeated on resume
  handoffs     questions waiting for a human, with the answer once given
  checkpoints  serialized execution state so a run can resume after a crash or a human pause
"""
import json, math, os, sqlite3
from datetime import date, datetime

from .config import SOURCE_TRUST, HALF_LIFE_DAYS, CONFLICT_MARGIN
from .privacy import redact

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
  id INTEGER PRIMARY KEY, entity TEXT, key TEXT, value TEXT, source TEXT,
  observed_on TEXT, trust REAL, evidence TEXT, status TEXT DEFAULT 'active');
CREATE TABLE IF NOT EXISTS relations (
  subj TEXT, rel TEXT, obj TEXT, weight REAL, source TEXT, PRIMARY KEY (subj, rel, obj));
CREATE TABLE IF NOT EXISTS episodes (
  id INTEGER PRIMARY KEY, run_id TEXT, ts TEXT, kind TEXT, entity TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS actions (
  idem_key TEXT PRIMARY KEY, run_id TEXT, entity TEXT, tool TEXT, args TEXT,
  status TEXT, result TEXT, attempts INTEGER, ts TEXT);
CREATE TABLE IF NOT EXISTS handoffs (
  id TEXT PRIMARY KEY, run_id TEXT, entity TEXT, to_whom TEXT, kind TEXT, question TEXT,
  context TEXT, status TEXT, response TEXT, created TEXT, resolved TEXT);
CREATE TABLE IF NOT EXISTS checkpoints (run_id TEXT PRIMARY KEY, state TEXT, ts TEXT);
"""


def _now():
    return datetime.now().isoformat(timespec="seconds")


class Memory:
    def __init__(self, path, today=date(2026, 11, 30)):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        if os.environ.get("EKO_FAST_DB"):
            # Batch simulations only (scenarios/many_worlds.py): skip waiting for the disk on every write.
            # Crash safety is shown in scenario S3, which always runs with full durability.
            self.db.execute("PRAGMA synchronous=OFF")
            self.db.execute("PRAGMA journal_mode=MEMORY")
        self.db.executescript(SCHEMA)
        self.today = today

    # ------------------------------------------------------------ facts
    def weight(self, source, observed_on):
        age = (self.today - date.fromisoformat(observed_on)).days
        return SOURCE_TRUST.get(source, 0.5) * math.pow(0.5, max(age, 0) / HALF_LIFE_DAYS)

    def add_fact(self, entity, key, value, source, observed_on, evidence=""):
        self.db.execute(
            "INSERT INTO facts(entity,key,value,source,observed_on,trust,evidence) VALUES (?,?,?,?,?,?,?)",
            (entity, key, json.dumps(value), source, observed_on,
             round(self.weight(source, observed_on), 3), redact(evidence)[:200]))
        self.db.commit()

    def resolve(self, entity, key):
        """Return (value, status, candidates). status is one of
        'clear' | 'resolved_by_trust' | 'outdated_ignored' | 'conflict_needs_human' | 'unknown'."""
        rows = self.db.execute(
            "SELECT * FROM facts WHERE entity=? AND key=? AND status='active' ORDER BY trust DESC",
            (entity, key)).fetchall()
        if not rows:
            return None, "unknown", []
        cands = [dict(r) for r in rows]
        top = cands[0]
        others = [c for c in cands[1:] if c["value"] != top["value"]]
        if not others:
            return json.loads(top["value"]), "clear", cands
        rival = others[0]
        if rival["trust"] < 0.2:
            return json.loads(top["value"]), "outdated_ignored", cands
        if top["trust"] - rival["trust"] < CONFLICT_MARGIN:
            return None, "conflict_needs_human", cands
        return json.loads(top["value"]), "resolved_by_trust", cands

    def supersede(self, entity, key):
        self.db.execute("UPDATE facts SET status='superseded' WHERE entity=? AND key=?", (entity, key))
        self.db.commit()

    # ------------------------------------------------------------ relations
    def relate(self, subj, rel, obj, weight=1.0, source="worker_inference"):
        self.db.execute("INSERT OR REPLACE INTO relations VALUES (?,?,?,?,?)", (subj, rel, obj, weight, source))
        self.db.commit()

    def related(self, subj=None, rel=None, obj=None):
        q, args = "SELECT * FROM relations WHERE 1=1", []
        for col, v in (("subj", subj), ("rel", rel), ("obj", obj)):
            if v is not None:
                q += f" AND {col}=?"; args.append(v)
        return [dict(r) for r in self.db.execute(q + " ORDER BY weight DESC", args)]

    # ------------------------------------------------------------ episodes
    def log(self, run_id, kind, entity="", detail=None):
        self.db.execute("INSERT INTO episodes(run_id,ts,kind,entity,detail) VALUES (?,?,?,?,?)",
                        (run_id, _now(), kind, entity, json.dumps(detail or {}, ensure_ascii=False)))
        self.db.commit()

    def episodes(self, run_id=None, kind=None):
        q, args = "SELECT * FROM episodes WHERE 1=1", []
        if run_id: q += " AND run_id=?"; args.append(run_id)
        if kind: q += " AND kind=?"; args.append(kind)
        return [dict(r) for r in self.db.execute(q + " ORDER BY id", args)]

    # ------------------------------------------------------------ actions (idempotency)
    def action_status(self, key):
        r = self.db.execute("SELECT status FROM actions WHERE idem_key=?", (key,)).fetchone()
        return r["status"] if r else None

    def record_action(self, key, run_id, entity, tool, args, status, result, attempts):
        self.db.execute("INSERT OR REPLACE INTO actions VALUES (?,?,?,?,?,?,?,?,?)",
                        (key, run_id, entity, tool, json.dumps(args, ensure_ascii=False), status,
                         json.dumps(result, ensure_ascii=False), attempts, _now()))
        self.db.commit()

    def actions(self, run_id=None):
        q = "SELECT * FROM actions" + (" WHERE run_id=?" if run_id else "")
        return [dict(r) for r in self.db.execute(q, (run_id,) if run_id else ())]

    # ------------------------------------------------------------ handoffs
    def open_handoff(self, hid, run_id, entity, to_whom, kind, question, context):
        if self.db.execute("SELECT 1 FROM handoffs WHERE id=?", (hid,)).fetchone():
            return False  # already asked: never ask the same human the same thing twice
        self.db.execute("INSERT INTO handoffs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (hid, run_id, entity, to_whom, kind, question,
                         json.dumps(context, ensure_ascii=False), "open", None, _now(), None))
        self.db.commit()
        return True

    def answer_handoff(self, hid, response):
        self.db.execute("UPDATE handoffs SET status='answered', response=?, resolved=? WHERE id=?",
                        (json.dumps(response, ensure_ascii=False), _now(), hid))
        self.db.commit()

    def scrub_handoff(self, hid, drop=("transcript",)):
        """Privacy: once an answer has been read, keep no raw words. Fields in `drop` (the typed or
        spoken answer) are removed; any other text has phone, account, Aadhaar-like and UPI strings redacted."""
        r = self.db.execute("SELECT response FROM handoffs WHERE id=?", (hid,)).fetchone()
        if not r or not r["response"]:
            return
        resp = json.loads(r["response"])
        if not isinstance(resp, dict):
            return
        for k in list(resp):
            if k in drop and resp[k]:
                resp[k] = "[not kept: coded into reasons]"
            elif isinstance(resp[k], str):
                resp[k] = redact(resp[k])
        self.db.execute("UPDATE handoffs SET response=? WHERE id=?", (json.dumps(resp, ensure_ascii=False), hid))
        self.db.commit()

    def handoffs(self, status=None):
        q = "SELECT * FROM handoffs" + (" WHERE status=?" if status else "") + " ORDER BY created"
        return [dict(r) for r in self.db.execute(q, (status,) if status else ())]

    def handoff(self, hid):
        r = self.db.execute("SELECT * FROM handoffs WHERE id=?", (hid,)).fetchone()
        return dict(r) if r else None

    # ------------------------------------------------------------ checkpoints
    def save_checkpoint(self, run_id, state):
        self.db.execute("INSERT OR REPLACE INTO checkpoints VALUES (?,?,?)",
                        (run_id, json.dumps(state, ensure_ascii=False), _now()))
        self.db.commit()

    def load_checkpoint(self, run_id):
        r = self.db.execute("SELECT state FROM checkpoints WHERE run_id=?", (run_id,)).fetchone()
        return json.loads(r["state"]) if r else None
