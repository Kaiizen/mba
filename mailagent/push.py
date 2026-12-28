"""Send notifications to phones you have added.

    .venv/bin/python -m mailagent.push add iphone      (first copy the phone's code to this Mac's clipboard)
    .venv/bin/python -m mailagent.push ntfy android    (fallback that does not need Google)
    .venv/bin/python -m mailagent.push test            (send a test to every phone)
"""
import json
import secrets
import subprocess
import sys
import urllib.request
from urllib.parse import urlsplit

from pywebpush import WebPushException, webpush

from . import vault

# Only real notification services. A pasted code can never make this Mac contact another address.
SERVICES = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")
SENDER = "https://github.com"  # services ask who is sending; a website is used, never your email


def read_code(text):
    """Check the code copied from the phone. It is not a password, but keep it private."""
    try:
        sub = json.loads(vault.unb64("".join(text.split())))
        url, keys = urlsplit(sub["endpoint"]), sub["keys"]
        good = (url.scheme == "https" and not url.username and url.port in (None, 443)
                and any(url.hostname == s or url.hostname.endswith("." + s) for s in SERVICES)
                and len(vault.unb64(keys["p256dh"])) == 65 and len(vault.unb64(keys["auth"])) == 16)
    except Exception:
        good = False
    if not good:
        raise ValueError("That is not a phone code. Tap 'Copy phone code' on the phone and try again.")
    return {"type": "web", "endpoint": sub["endpoint"], "keys": {k: keys[k] for k in ("p256dh", "auth")}}


def send(phone, title, body):
    """Returns 'sent', 'gone' (the phone switched notifications off) or 'failed: reason'."""
    try:
        if phone["type"] == "ntfy":  # readable by the ntfy service, so say nothing specific
            request = urllib.request.Request(
                "https://ntfy.sh/", method="POST", headers={"Content-Type": "application/json"},
                data=json.dumps({"topic": phone["topic"], "title": "MBA deadlines",
                                 "message": "There is news. Open your MBA page."}).encode())
            urllib.request.urlopen(request, timeout=20).close()
        else:
            webpush({"endpoint": phone["endpoint"], "keys": phone["keys"]},
                    json.dumps({"title": title, "body": body}), vapid_private_key=vault.push_key(),
                    vapid_claims={"sub": SENDER}, ttl=24 * 3600, headers={"Urgency": "high"}, timeout=20)
        return "sent"
    except WebPushException as error:
        code = error.response.status_code if error.response is not None else None
        return "gone" if code in (404, 410) else f"failed: the service answered {code}"
    except Exception as error:  # never print details: they can contain the phone's private address
        return f"failed: {type(error).__name__} (is the service blocked on this network?)"


def main():
    command, name = (sys.argv[1:] + ["", ""])[:2]
    phones = vault.phones()
    if command == "add" and name:
        try:
            phones[name] = read_code(subprocess.run(["pbpaste"], capture_output=True, text=True).stdout)
        except ValueError as error:
            sys.exit(str(error))
        vault.save_phones(phones)
        print(f"Added {name}. Now run: .venv/bin/python -m mailagent.push test")
    elif command == "ntfy" and name:
        phones[name + "-ntfy"] = {"type": "ntfy", "topic": "mba-" + secrets.token_hex(12)}
        vault.save_phones(phones)
        print(f"In the ntfy app on {name}, tap + and subscribe to this topic. Keep it private:\n"
              f"  {phones[name + '-ntfy']['topic']}")
    elif command == "test":
        if not phones:
            sys.exit("No phones added yet.")
        for name, phone in phones.items():
            print(f"{name}: {send(phone, 'Test from MBA deadlines', 'Notifications work on this phone.')}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
