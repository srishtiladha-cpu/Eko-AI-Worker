"""HTML for the decision trail, the action labels, the memory panel and the whole-group view.

One renderer for both web apps (added 14 Dec 2026): the Streamlit app puts this HTML on the page, and
the Vercel functions send it to the browser, so the two show exactly the same thing. Styles: the k-*
classes in webapp/theme.py (Streamlit) and public/style.css (Vercel). Every value is escaped.
Output is single-line HTML on purpose: Streamlit's markdown would read indented lines as code.
"""
from html import escape


def e(x):
    return escape(str(x if x is not None else ""))


def _j(parts):
    return "".join(parts)


# ---------------------------------------------------------------- badges and the legend
def badge(mode, modes):
    m = modes.get(mode, {"label": mode, "icon": ""})
    return f'<span class="k-badge k-{e(mode)}" title="{e(m.get("means", ""))}"><b aria-hidden="true">{e(m["icon"])}</b>{e(m["label"])}</span>'


def legend(modes, compact=False):
    items = _j(f'<li>{badge(k, modes)}<span>{e(v["means"])}</span></li>' for k, v in modes.items())
    return (f'<div class="k-legend{" k-compact" if compact else ""}"><p class="k-kicker">Who acted</p>'
            f'<ul>{items}</ul></div>')


# ---------------------------------------------------------------- the decision trail
def _link_html(d, modes, mode=None):
    """Barrier -> so: fix, the explicit hypothesis-to-suggestion link."""
    left = (f'<div class="k-from"><span class="k-label">Barrier</span><strong>{e(d["barrier"])}</strong>'
            f'<span class="k-comp">{e(d["component"])}</span></div>') if d.get("barrier") else \
        '<div class="k-from"><span class="k-label">Barrier</span><strong>None it was sure of</strong></div>'
    right = (f'<div class="k-to"><span class="k-label">So</span><strong>{e(d["so"])}</strong>'
             + (badge(mode, modes) if mode else "") + '</div>')
    body = f'<p>{e(d["why"])}</p>'
    if d.get("for_her"):
        body += f'<p><span class="k-label">Why for this person</span> {e(d["for_her"])}</p>'
    if d.get("expected"):
        body += f'<p class="k-muted"><span class="k-label">Expected</span> {e(d["expected"])}</p>'
    if d.get("fits_comb") is False:
        body += '<p class="k-warn">This fix is not a usual match for this kind of barrier in COM-B.</p>'
    return f'<div class="k-link"><div class="k-chain">{left}<span class="k-arrow" aria-hidden="true">→</span>{right}</div>{body}</div>'


def trail_html(t, modes, who="her"):
    if not t:
        return '<p class="k-muted">The worker has not started on this person yet.</p>'
    out = []
    s = t["signals"]
    seen = _j(f"<li>{e(x)}</li>" for x in s["seen"])
    out.append(f'<li class="k-step"><h4>What it saw in the records</h4><p><strong>{e(s["path"])}</strong>'
               + (f'<span class="k-muted"> · rule: {e(s["rule"])}</span>' if s.get("rule") else "")
               + f'</p><ul class="k-list">{seen}</ul></li>')

    hy = t["hypotheses"]
    used = [h for h in hy if h["used"]]
    rows = []
    for h in used:
        pct = int(round(h["confidence"] * 100))
        quote = ((f'<p class="k-small k-muted">{e(h["evidence"])}</p>' if h["source"] in ("her keypad answer", "her choice at the week-4 call")
                  else f'<blockquote>“{e(h["evidence"])}”<cite>{e(h["source"])}</cite></blockquote>') if h["evidence"] else
                 '<p class="k-muted">Sensitive: her words were not stored. A field agent follows up in private.</p>'
                 if h["sensitive"] else "")
        rows.append(f'<div class="k-hyp"><div class="k-hyp-top"><strong>{e(h["label"])}</strong>'
                    f'<span class="k-comp">{e(h["component"])}</span></div>'
                    f'<p class="k-muted">{e(h["component"])} means {e(h["component_means"])}. This is {e(h["owner_words"])}.</p>'
                    f'<div class="k-conf"><span style="width:{pct}%"></span></div><p class="k-small">Confidence {pct}%</p>{quote}</div>')
    weak = [h for h in hy if not h["used"]]
    if weak:
        rows.append('<p class="k-small k-muted">Also heard, but not sure enough to act on (below 40%): '
                    + e("; ".join(f'{h["label"]} ({int(round(h["confidence"] * 100))}%)' for h in weak)) + "</p>")
    if not rows:
        rows.append('<p class="k-muted">No reason on file yet.</p>')
    out.append(f'<li class="k-step"><h4>Why it thinks this is happening</h4>{_j(rows)}</li>')

    d = t["decision"]
    body = (f'<p>{e(d["text"])}</p>' if d.get("text") else "") + _j(_link_html(c, modes, c.get("mode")) for c in d["chosen"])
    if d.get("ruled_out"):
        body += ('<p class="k-small k-muted">Ruled out because it does not fit this person: '
                 + e("; ".join(f'{r["what"]} ({r["why"]})' for r in d["ruled_out"])) + "</p>")
    out.append(f'<li class="k-step"><h4>What it chose, and why that targets the barrier</h4>{body}</li>')

    acts = _j(f'<li>{badge(a["mode"], modes)}<div><strong>{e(a["what"])}</strong><span class="k-small k-muted">{e(a["detail"])}</span></div></li>'
              for a in t["actions"])
    out.append(f'<li class="k-step"><h4>What happened</h4><ul class="k-acts">{acts or "<li>Nothing yet.</li>"}</ul></li>')

    rv = []
    for r in t["reviews"]:
        state = ("k-ok", "On track") if r["on_track"] else ("k-behind", "Behind") if r["on_track"] is False else ("k-neutral", "Answer")
        nums = (f'<span class="k-small k-muted">{e(r["metric"])}: {e(r["actual"])} (hoped for {e(r["expected"])})</span>'
                if r.get("actual") else f'<span class="k-small k-muted">{e(r["metric"])}</span>')
        added = _link_html(r["added"], modes, r["added"].get("mode")) if r.get("added") else ""
        rv.append(f'<div class="k-review"><div class="k-review-top"><span class="k-week">{"Week " + e(r["week"]) if r["week"] else "Before week 1"}</span>'
                  f'<span class="k-pill {state[0]}">{state[1]}</span><strong>{e(r["decision"]).capitalize()}</strong></div>'
                  f'{nums}<p>{e(r["why"])}</p>{added}</div>')
    if rv:
        out.append(f'<li class="k-step"><h4>What it checked later, and why the plan changed or stayed</h4>{_j(rv)}</li>')
    o = t.get("outcome")
    if o:
        out.append(f'<li class="k-step"><h4>Result after 8 weeks (simulated)</h4><p><span class="k-pill {"k-ok" if o["met"] else "k-behind"}">'
                   f'{"Met" if o["met"] else "Not met"}</span> {e(o["what"])}: <strong>{e(o["value"])}</strong></p></li>')
    return f'<ol class="k-trail">{_j(out)}</ol>'


def actions_html(acts, modes):
    if not acts:
        return '<p class="k-muted">Nothing yet.</p>'
    return '<ul class="k-acts">' + _j(
        f'<li>{badge(a["mode"], modes)}<div><strong>{e(a["what"])}</strong><span class="k-small k-muted">{e(a["detail"])}</span></div></li>'
        for a in acts) + "</ul>"


# ---------------------------------------------------------------- memory, inspectable
def memory_html(m):
    if not m:
        return '<p class="k-muted">Nothing stored yet.</p>'
    facts = _j(f'<li class="{"" if f["current"] else "k-old"}"><strong>{e(f["fact"])}</strong>: {e(f["value"])}'
               f'<span class="k-small k-muted">{e(f["source"])} · trust {e(f["trust"])}{"" if f["current"] else " · replaced"}</span>'
               + (f'<span class="k-small">{e(f["evidence"])}</span>' if f["evidence"] else "") + "</li>" for f in m["facts"])
    links = _j(f'<li>{e(l["link"])}: <strong>{e(l["to"])}</strong> <span class="k-muted">({e(l["weight"])})</span></li>' for l in m["links"])
    said = _j(f'<li><span class="k-who">{e(t["who"])}</span><span class="k-small k-muted">{e(t["step"])}</span><p>{e(t["text"])}</p></li>'
              for t in m["conversation"])
    rec = _j(f'<details><summary>Recalled for {e(r["for"])}{", week " + e(r["week"]) if r.get("week") else ""}</summary>'
             f'<pre>{e(r["memory"])}</pre></details>' for r in m["recalled"])
    return (f'<p class="k-small k-muted">{e(m["note"])}</p>'
            f'<h5>Stored facts ({len(m["facts"])})</h5><ul class="k-facts">{facts}</ul>'
            f'<h5>Links</h5><ul class="k-list">{links or "<li>None</li>"}</ul>'
            f'<h5>What was said ({len(m["conversation"])})</h5><ul class="k-said">{said or "<li>Nothing yet.</li>"}</ul>'
            f'<h5>Recalled into its prompts ({len(m["recalled"])})</h5>{rec or "<p class=k-muted>Not recalled yet in this run.</p>"}'
            f'<details><summary>What it would recall next time</summary><pre>{e(m["now"])}</pre></details>')


# ---------------------------------------------------------------- the whole group
PATH_ORDER = ["LOSING_REPEAT", "STAGNANT_SALES", "DISENGAGED", "UNCLEAR"]


def _tile(r, modes, link=False):
    o = r.get("outcome")
    res = "" if not o else f'<span class="k-res {"k-ok" if o["met"] else ""}">{"Met target" if o["met"] else "Not met"} · {e(o["value"])}</span>'
    flags = ("".join([' <span class="k-flag">plan changed</span>' if r["replanned"] else "",
                      ' <span class="k-flag">escalated</span>' if r["escalated"] else ""]))
    did = " ".join(f'<span class="k-dot k-{m}" title="{e(modes[m]["label"])}: {n}">{e(modes[m]["icon"])}{n}</span>'
                   for m, n in r["actions"].items() if n)
    body = (f'<div class="k-tile-top"><span class="k-id">{e(r["id"])}</span><strong>{e(r["name"])}</strong></div>'
            f'<p class="k-small k-muted">{e(r["business"])}</p>'
            + (f'<p class="k-small"><span class="k-comp">{e(r["component"])}</span> {e(r["barrier"])}'
               + (f' <span class="k-muted">+{r["more_barriers"]} more</span>' if r["more_barriers"] else "") + "</p>"
               if r["barrier"] else '<p class="k-small k-muted">No reason on file</p>')
            + (f'<p class="k-small"><span class="k-label">Help</span> {e("; ".join(r["help"]))}</p>' if r["help"] else "")
            + f'<p class="k-status">{e(r["status"])}{flags}</p><div class="k-tile-foot">{did}{res}</div>')
    cls = "k-tile" + (" k-hold" if r["holdout"] else "")
    if link:
        return f'<button type="button" class="{cls}" data-eid="{e(r["id"])}" data-path="{e(r["path"])}">{body}</button>'
    return f'<div class="{cls}" data-path="{e(r["path"])}">{body}</div>'


def group_summary_html(g):
    rows, res = g["rows"], g["results"]
    p = res["pooled"]
    n = lambda f: sum(1 for r in rows if f(r))
    treated = [r for r in rows if not r["holdout"]]
    counts = [
        (n(lambda r: not r["holdout"]), "helped (treated)"),
        (n(lambda r: r["holdout"]), "holdout, help after week 8"),
        (n(lambda r: r["status"].startswith("Routed")), "routed: reason outside her control"),
        (n(lambda r: r["status"].startswith("Reasoned")), "reasoned exit respected"),
        (n(lambda r: r["status"].startswith("Not contacted")), "not contacted (no consent)"),
        (n(lambda r: r["replanned"]), "plan changed at a review"),
        (n(lambda r: r["escalated"]), "escalated to the Eko team"),
    ]
    tot = {m: sum(r["actions"][m] for r in treated) for m in g["modes"]}
    strip = _j(f'<div class="k-count"><strong>{c}</strong><span>{e(t)}</span></div>' for c, t in counts)
    acts = _j(f'<li>{badge(m, g["modes"])}<strong>{tot[m]}</strong></li>' for m in g["modes"])
    paths = _j(f'<tr><td>{e(x["path"])}</td><td>{e(x["n"])}</td><td>{e(x["measure"])}</td><td><strong>{e(x["value"])}</strong></td>'
               f'<td>{e(x["target"])}</td><td><span class="k-pill {"k-ok" if x["met"] else "k-behind"}">{"Met" if x["met"] else "Not met"}</span></td></tr>'
               for x in res["paths"])
    head = (f'{p["treated"].split("/")[0]} of {p["treated"].split("/")[1]} helped entrepreneurs met their own target, '
            f'against {p["holdout"].split("/")[0]} of {p["holdout"].split("/")[1]} in the holdout')
    sig = ("a significant difference" if p["significant"] else
           "with groups this small, not a significant difference")
    return (f'<div class="k-finding"><h2>{e(head)}</h2><p>One-sided Fisher exact test p = {e(p["p"])}: {e(sig)}. '
            f'{e(res["design"])}</p></div>'
            f'<div class="k-counts">{strip}</div>'
            f'<div class="k-two"><div><h3>Results by path, against the holdout</h3><div class="k-scroll"><table class="k-table">'
            f'<thead><tr><th>Path</th><th>Treated vs holdout</th><th>Measure</th><th>Result</th><th>Target</th><th></th></tr></thead>'
            f'<tbody>{paths}</tbody></table></div></div>'
            f'<div><h3>Actions across the {len(treated)} helped</h3><ul class="k-totals">{acts}</ul>'
            f'<p class="k-small k-muted">Each action is labelled by who acted. Hover a label for what it means.</p></div></div>')


def group_tiles_html(g, link=False, only=None):
    cols = []
    for path in PATH_ORDER:
        rs = [r for r in g["rows"] if r["path"] == path and (only is None or r["id"] in only)]
        if not rs:
            continue
        name = g["paths"].get(path, "No path")
        cols.append(f'<section class="k-col"><h3>{e(name)}</h3><p class="k-small k-muted">{len(rs)} people · '
                    f'{sum(1 for r in rs if r["holdout"])} in the holdout (dashed)</p>{_j(_tile(r, g["modes"], link) for r in rs)}</section>')
    return f'<div class="k-cols">{_j(cols)}</div>'


def group_table_html(g):
    rows = _j(f'<tr><td>{e(r["id"])}</td><td>{e(r["name"])}</td><td>{e(g["paths"].get(r["path"], "No path"))}</td>'
              f'<td>{e(r["barrier"])}</td><td>{e(r["component"])}</td><td>{e("; ".join(r["help"]))}</td><td>{e(r["status"])}</td>'
              f'<td>{"yes" if r["escalated"] else ""}</td><td>{"yes" if r["replanned"] else ""}</td>'
              f'<td>{e(r["outcome"]["value"]) if r.get("outcome") else ""}{" (met)" if r.get("outcome") and r["outcome"]["met"] else ""}</td></tr>'
              for r in g["rows"])
    return ('<div class="k-scroll"><table class="k-table"><thead><tr><th>Id</th><th>Name</th><th>Path</th><th>Main barrier</th>'
            '<th>COM-B</th><th>Help</th><th>Status</th><th>Escalated</th><th>Re-planned</th><th>Own result</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')
