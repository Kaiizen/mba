"""STEP 4 - MERGE. Join facts into tasks, apply updates, expose conflicts, avoid duplicates."""
import datetime as dt
import hashlib
import re

FIELDS = ("date", "start", "end", "place")


TIMED = ("exam", "class", "meeting", "presentation")


def differ(a, b):
    """"Room 404" and "Room 404, No.1 Teaching Building" agree; one just says more."""
    a, b = (re.sub(r"(?:#|No\.?)\s*(\d+)\s*(?:Teaching\s*)?Building", r"#\1 Building", str(x)) if x else x for x in (a, b))
    return bool(a and b and a != b and not a.startswith(b + ",") and not b.startswith(a + ","))


def latest_timetables(facts):
    """A newer timetable for the same week replaces the whole older one, including cancelled classes."""
    newest = {}
    for f in facts:
        if f.get("grid"):
            newest[f["grid"]] = max(newest.get(f["grid"], ""), f["sent"])
    return [f for f in facts if not f.get("grid") or f["sent"] == newest[f["grid"]]]


def group(facts):
    """Put facts about the same task together. Order: oldest email first."""
    groups = []
    for fact in sorted(facts, key=lambda f: f["sent"]):
        home = None
        for g in groups:
            first = g[0]
            # A personal email never mixes with class tasks: it would hide them, or reveal itself.
            same = all(fact[k] == first[k] for k in ("course", "kind", "variant", "private"))
            # The email says "assignment" and its attachment says "essay": one task.
            same = same or (all(fact[k] == first[k] for k in ("email", "course", "variant", "date", "start", "private"))
                            and fact["course"] is not None and fact["date"] is not None and "assignment" in (fact["kind"], first["kind"])
                            and {fact["kind"], first["kind"]} <= {"assignment", "essay", "report", "paper"})
            if same and fact["kind"] in ("class", "meeting") and fact["date"]:
                wanted = fact["moved_from"] or fact["date"]  # each class day is separate
                same = any(f["date"] == wanted for f in g)
                if same and not fact["update"] and fact["start"]:  # morning and afternoon class
                    same = any(f["start"] in (None, fact["start"]) for f in g)
            if same and fact["course"] is None and not fact["update"]:
                same = any(f["date"] == fact["date"] or (fact["date"] is None and f["email"] == fact["email"]) for f in g)  # unnamed courses: be careful
            if same:
                home = g
                break
        if home is None and fact["update"] and fact["moved_from"]:
            # Different wording, but "moved from 20 January" points at exactly one known task.
            hits = [g for g in groups if any(f["date"] == fact["moved_from"] for f in g)
                    and (fact["course"] is None or g[0]["course"] in (None, fact["course"]))]
            home = hits[0] if len(hits) == 1 else None
        if home is None:
            groups.append([fact])
        else:
            home.append(fact)
    return groups


def build(g):
    now = {k: None for k in FIELDS}
    checks, history = [], []

    def check(reason, fact):
        item = {"reason": reason, "quote": fact["quote"], "where": fact["where"]}
        if item not in checks:
            checks.append(item)

    for fact in g:
        date, sent = fact["date"], fact["sent"][:10]
        if date and date < sent:  # impossible: already over when the email was sent
            check(f"this line says {date}, which was before the email was sent", fact)
            continue
        if fact["update"]:
            changed = {k: [now[k], fact[k]] for k in FIELDS if differ(fact[k], now[k])}
            if fact["start"] and not fact["end"]:
                now["end"] = None
            if changed:
                history.append({"sent": fact["sent"], "changes": changed})
                checks.clear()  # the update settles earlier doubts about this task
            now.update({k: fact[k] for k in FIELDS if fact[k] and (k != "place" or differ(fact[k], now[k]) or len(fact[k]) > len(now[k] or ""))})
        else:
            if date and now["date"] and date != now["date"]:
                check(f"two different dates: {now['date']} and {date}; the earlier one is shown", fact)
                if date < now["date"]:
                    now.update({k: fact[k] or now[k] for k in FIELDS})
            else:
                for k in ("start", "place"):
                    if differ(fact[k], now[k]):
                        check(f"two different values for {k}: {now[k]} and {fact[k]}", fact)
                if fact["start"] and not now["start"]:
                    now["end"] = fact["end"]
                now.update({k: now[k] or fact[k] for k in ("date", "start", "place")})
                if fact["start"] == now["start"]:
                    now["end"] = now["end"] or fact["end"]
        for doubt in fact["doubts"]:
            if not (doubt == "no exact date is written" and now["date"]):
                check(doubt, fact)
    if now["date"] is None and not checks:
        check("no exact date is written", g[0])
    first = g[0]
    if now["date"] and not now["start"] and first["kind"] in TIMED:
        check("no time is written", first)
    if first["update"] and not first["grid"]:
        check("this update did not match an earlier task, so an old version may still be listed", first)
    label = first["name"] + (f" ({first['variant']})" if first["variant"] else "")
    basis = [first["course"], first["kind"], first["variant"]]
    if first["kind"] in ("class", "meeting") or first["course"] is None:
        basis += [first["date"], first["start"]]
    return dict(
        id=hashlib.sha256(repr(basis).encode()).hexdigest()[:12],
        course=first["course"], kind=first["kind"],
        title=f"{first['course']}: {label}" if first["course"] else label,
        **now, rules=sorted({r for f in g for r in f["rules"]}),
        status="CHECK" if checks else "OK", checks=checks, history=history,
        private=any(f["private"] for f in g),
        sources=sorted({f["email"] for f in g}))


def tasks_from(facts):
    for f in facts:
        f.setdefault("private", False)
        f.setdefault("grid", None)
    tasks = [build(g) for g in group(latest_timetables(facts))]
    # "Send your form by 7 January", repeated in a personal reply, is the class task again.
    forms = [t for t in tasks if t["kind"] == "form" and not t["private"]]
    tasks = [t for t in tasks if not (t["private"] and t["date"] and t["kind"] in ("form", "assignment")
                                      and any(t["date"] == f["date"] and t["start"] in (None, f["start"]) for f in forms))]
    unique = {}
    for t in tasks:
        while t["id"] in unique:  # keep both rather than lose one
            t["id"] = hashlib.sha256(t["id"].encode()).hexdigest()[:12]
        unique[t["id"]] = t
    return sorted(unique.values(), key=lambda t: (t["date"] or "9999", t["start"] or ""))


def events(before, after):
    """What is new or changed since the last run. No difference means no alert."""
    old = {t["id"]: t for t in before}
    out = []
    for t in after:
        if t["id"] not in old:
            out.append({"type": "new", "task": t["id"]})
        elif any(t[k] != old[t["id"]][k] for k in FIELDS + ("status", "rules")):
            out.append({"type": "changed", "task": t["id"]})
    now = {t["id"] for t in after}
    out += [{"type": "removed", "task": t["id"], "title": t["title"]} for t in before if t["id"] not in now]
    return out


def describe(before, after, alerts, now):
    """Keep old and new values, so the page can say exactly what changed."""
    old, new, out = {t["id"]: t for t in before}, {t["id"]: t for t in after}, []
    for a in alerts:
        if a["type"] == "removed":
            t = old[a["task"]]
            out.append({"type": "removed", "task": t["id"], "seen": now, "title": t["title"],
                        "was": {k: t[k] for k in FIELDS}, "private": t["private"]})
        elif a["type"] == "changed":
            b, t = old[a["task"]], new[a["task"]]
            fields = {k: [b[k], t[k]] for k in FIELDS if b[k] != t[k]}
            if fields:
                out.append({"type": "changed", "task": t["id"], "seen": now, "changes": fields})
    return out


def shareable(task):
    """The ONLY details classmates could ever see. No quotes, senders or files."""
    if task["private"]:
        return None
    return {k: task[k] for k in ("id", "title", "course", "kind", "date", "start", "end", "place", "rules", "status")}
