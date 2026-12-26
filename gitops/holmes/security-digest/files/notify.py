"""Send the report to one Telegram chat. Nothing the model writes can change the recipient."""

import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPORT = Path("/report/report.json")
SECRETS = Path("/secrets/telegram")
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
MESSAGE_LENGTH = 3500
MAX_MESSAGES = 3

# The LOG section stays in the log of this container
SHOWN = {"NEW": "🔴 New", "STILL OPEN": "🟠 Still open", "RESOLVED": "✅ Resolved"}
HEADINGS = [*SHOWN, "LOG"]
# Anything Telegram could turn into a link: names with a dot, slash, colon or @, mentions, commands
CODE = re.compile(r"((?:[^\s(\[]*\w[./:@]+\w|[@/]\w)[^\s)\]]*)")


def wait_for_report(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if REPORT.exists():
            return json.loads(REPORT.read_text())
        time.sleep(5)
    return {"error": "no report was written (crash, out of memory or timeout)"}


def sections(text):
    """Split a report into its sections. Return an empty dict if it does not follow the layout."""
    found = {}
    current = None
    for line in text.splitlines():
        name = line.strip("#*: ").upper()
        if name in HEADINGS:
            current = found.setdefault(name, [])
        elif current is not None and re.sub(r"^[\s\d.)*-]+", "", line).strip(" .").lower() not in ("", "nothing", "none"):
            current.append(line.strip())
    return found if "NEW" in found else {}


def cut(text, limit):
    return text if len(text) <= limit else text[:limit] + "…"


def inline(text, bold=False):
    """Escape a line, and show names, paths and addresses as code.

    Telegram makes no links in code: log lines can carry attacker URLs.
    """
    parts = []
    for index, part in enumerate(CODE.split(text.replace("**", "").replace("`", ""))):
        if not part:
            continue
        if index % 2:
            name = part.rstrip(".,;:!?)")
            parts.append(f"<code>{html.escape(name)}</code>{html.escape(part[len(name):])}")
        else:
            parts.append(f"<b>{html.escape(part)}</b>" if bold else html.escape(part))
    return "".join(parts)


def format_line(line):
    line = cut(line.strip(), 1000)
    line = re.sub(r"^(?:\d+[.)]|[-*])\s+[-*]\s+", "- ", line)
    if re.match(r"\d+[.)] ", line):
        return "\n" + inline(line, bold=True)
    if label := re.match(r"(Why|Do): ", line):
        return f"<i>{label[1]}:</i> {inline(line[label.end():])}"
    if line.startswith(("- ", "* ")):
        return "• " + inline(line[2:])
    return inline(line)


def render(report, quiet):
    """Return the message as Telegram HTML. The model only controls the text of the sections."""
    title = "Security alert, last hours" if quiet else "Security digest"
    lines = [f"🛡 <b>{title}</b>, {time.strftime('%d %b %H:%M')} UTC"]
    sources = report.get("sources", {})
    down = [f"{name} ({state})" for name, state in sources.items() if state != "ok"]
    if down:
        lines.append("⚠️ Incomplete, no data from: " + html.escape(", ".join(down)))
    if "error" in report:
        lines.append("❌ The review failed, nothing was checked: " + html.escape(report["error"]))
        return "\n".join(lines)
    if not report.get("tool_calls"):
        lines.append("⚠️ Not reliable: the model answered without looking at the cluster")
    text = report.get("text") or "(empty report)"
    parts = sections(text)
    if not parts:
        lines += [format_line(line) for line in text.splitlines() if line.strip()]
    elif not any(parts.get(name) for name in SHOWN):
        lines.append("✅ Nothing to report")
    for name, title in SHOWN.items():
        if parts.get(name):
            lines.append(f"\n<b>{title}</b>")
            lines += [format_line(line) for line in parts[name]]
    lines.append("\n<i>Written by an AI, check before acting.</i>")
    return "\n".join(lines)


def split(message):
    """Cut between lines only: every line closes its own tags."""
    chunks = [""]
    for line in message.split("\n"):
        if len(chunks[-1]) + len(line) > MESSAGE_LENGTH:
            chunks.append("")
        chunks[-1] += line + "\n"
    return chunks[:MAX_MESSAGES]


def nothing_new(report):
    """True only when a run that really looked at the cluster has no new finding."""
    parts = sections(report.get("text") or "")
    return (
        "error" not in report
        and report.get("tool_calls", 0) > 0
        and report.get("sources", {}).get("Kubernetes") == "ok"
        and bool(parts)
        and not parts["NEW"]
    )


def send(text):
    """Send one message. Return False if Telegram refuses its formatting."""
    token = (SECRETS / "token").read_text().strip()
    body = {
        "chat_id": (SECRETS / "chat-id").read_text().strip(),
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    request = urllib.request.Request(
        f"{API}/bot{token}/sendMessage",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    for attempt in range(5):
        try:
            urllib.request.urlopen(request, timeout=30).close()
            return True
        except urllib.error.HTTPError as error:
            print(f"Telegram answered {error.code}", flush=True)
            if error.code == 400:
                return False
            if error.code not in (429, 500, 502, 503, 504):
                break
        except OSError as error:
            print(f"Telegram unreachable: {type(error).__name__}", flush=True)
        time.sleep(10 * (attempt + 1))
    sys.exit("message not sent")


def main():
    report = wait_for_report(int(os.environ["REPORT_TIMEOUT_SECONDS"]))
    print("report:", json.dumps(report, ensure_ascii=False), flush=True)
    quiet = os.environ["QUIET"] == "true"
    if quiet and nothing_new(report):
        print("nothing new, no message sent", flush=True)
        return
    for chunk in split(render(report, quiet)):
        if not send(chunk):
            plain = html.unescape(re.sub(r"<[^>]+>", "", chunk))
            if not send(f"<pre>{html.escape(plain)}</pre>"):
                sys.exit("message refused")


if __name__ == "__main__":
    main()
