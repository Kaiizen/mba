"""STEP 6 - ALERT. Runs on GitHub's free computer, so it works while the Mac is off.

It never touches Outlook. It opens the encrypted task list, decides what to tell you, and sends
notifications. alerts.enc remembers what was already sent, so nothing is sent twice.
Its log is public, so it prints counts only: never a task, a name or a key.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import merge, vault

CHINA = dt.timezone(dt.timedelta(hours=8))
FIELDS = ("date", "start", "end", "place")
STALE = dt.timedelta(hours=26)  # Outlook should be read twice a day


def moment(t):
    """When a task is over. A task without a time lasts until the end of its day."""
    day = dt.datetime.fromisoformat(t["date"] + "T00:00").replace(tzinfo=CHINA)
    clock = t["end"] or t["start"]
    return day + (dt.timedelta(hours=int(clock[:2]), minutes=int(clock[3:])) if clock else dt.timedelta(days=1))


def when(t):
    if not t["date"]:
        return "date not mentioned"
    day = dt.date.fromisoformat(t["date"])
    return f"{day.day} {day:%b}" + (f" {t['start']}" if t["start"] else "")


def listing(lines):
    return "\n".join(lines[:4]) + (f"\n+{len(lines) - 4} more. Open the app." if len(lines) > 4 else "")


def plan(data, memory, now):
    """Returns (messages, new memory). Sends nothing itself, so it is easy to test."""
    today, tasks = now.date(), {t["id"]: t for t in data["tasks"]}
    open_tasks = {i: t for i, t in tasks.items() if not t["date"] or moment(t) > now}
    seen, sent = memory.get("seen"), dict(memory.get("sent", {}))
    messages = []

    if seen is not None:  # the very first run only learns what exists
        new, changed, gone = [], [], []
        for i, t in open_tasks.items():
            old = seen.get(i)
            if old is None:
                new.append(f"{t['title']}: {when(t)}")
            else:
                parts = [f"{'time' if f == 'start' else f} {old[f] or 'not mentioned'} → {t[f] or 'not mentioned'}"
                         for f in ("date", "start", "place")
                         if (merge.differ(old[f], t[f]) or bool(old[f]) != bool(t[f]) if f == "place" else old[f] != t[f])]
                if parts or old["end"] != t["end"]:
                    changed.append(f"{t['title']}: {', '.join(parts) or 'end time ' + str(t['end'] or 'not mentioned')}")
        for i, old in seen.items():
            if i not in tasks and (not old["date"] or moment(old) > now):
                gone.append(f"{old['title']}: {when(old)}")
        for title, lines in (("Changed", changed), ("New", new), ("No longer listed, please check", gone)):
            if lines:
                messages.append((title, listing(lines)))

    # 3 days and 1 day before. If a run was missed, the next one still sends it.
    for stage, first, last in ((1, 0, 1), (3, 2, 3)):
        due = {}
        for i, t in open_tasks.items():
            if not t["date"] or t["kind"] == "class":
                continue
            left = (dt.date.fromisoformat(t["date"]) - today).days
            key = f"{i}|{t['date']}|{stage}"
            if first <= left <= last and key not in sent:
                sent[key] = t["date"]
                due.setdefault(left, []).append(t["title"] + (f", {t['start']}" if t["start"] else ""))
        for left, lines in sorted(due.items()):
            messages.append(({0: "Today", 1: "Tomorrow"}.get(left, f"In {left} days"), listing(lines)))

    last_run = dt.datetime.fromisoformat(data["last_run"]) if data.get("last_run") else None
    if (last_run is None or now - last_run > STALE) and memory.get("stale") != today.isoformat():
        memory = {**memory, "stale": today.isoformat()}
        messages.append(("Outlook was not checked", "Last check: " + (f"{last_run:%d %b %H:%M}" if last_run else "never")
                         + ". Turn on your Mac, and look in Outlook yourself."))
    keep = (today - dt.timedelta(days=7)).isoformat()
    return messages, {"seen": {i: {k: t[k] for k in ("title",) + FIELDS} for i, t in tasks.items()},
                      "sent": {k: d for k, d in sent.items() if d >= keep}, "stale": memory.get("stale")}


def deliver(messages, phones, send):
    """Returns the phones that worked and the ones that did not."""
    good, bad = set(), set()
    for name, phone in phones.items():
        for title, body in messages:
            (good if send(phone, title, body) == "sent" else bad).add(name)
    return good, bad


def main():
    from . import push
    folder = Path.cwd()
    if os.environ.get("AGENT_SECRET"):  # GitHub hands over the keys only while this runs
        for name, text in json.loads(vault.unb64(os.environ["AGENT_SECRET"].strip())).items():
            if name in vault.CLOUD_FILES:
                vault.save(name, text)
    missing = [n for n in vault.CLOUD_FILES if not (vault.PRIVATE / n).exists()]
    if missing:
        sys.exit("The secret AGENT_SECRET is missing or incomplete.")
    data = vault.unlock((folder / "tasks.enc").read_bytes(), vault.page_key())
    store = folder / "alerts.enc"
    memory = vault.unlock(store.read_bytes(), vault.page_key()) if store.exists() else {}
    messages, after = plan(data, memory, dt.datetime.now(CHINA))
    good, bad = deliver(messages, vault.phones(), push.send)
    print(f"{len(messages)} message(s); phones reached: {len(good)}; phones with a problem: {len(bad)}")
    if messages and not good:
        sys.exit("No phone was reached. Nothing was marked as sent, so the next run tries again.")
    if after != memory:
        store.write_bytes(vault.lock(after, vault.page_key()))
    if bad:
        sys.exit("At least one phone had a problem.")  # a failed run makes GitHub email you


if __name__ == "__main__":
    main()
