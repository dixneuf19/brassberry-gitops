"""Send the report to one Telegram chat. Nothing the model writes can change the recipient."""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPORT = Path("/report/report.json")
SECRETS = Path("/secrets/telegram")
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
MESSAGE_LENGTH = 4000
MAX_MESSAGES = 3


def wait_for_report(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if REPORT.exists():
            return json.loads(REPORT.read_text())
        time.sleep(5)
    return {"error": "no report was written (crash, out of memory or timeout)"}


def render(report):
    """Return the header, written by this script only, and the text of the model."""
    sources = report.get("sources", {})
    down = [f"{name} ({state})" for name, state in sources.items() if state != "ok"]
    lines = ["Security digest " + time.strftime("%Y-%m-%d")]
    if not sources:
        lines.append("Sources: unknown")
    elif down:
        lines.append("INCOMPLETE, sources without data: " + ", ".join(down))
    else:
        lines.append("Sources: all answered")
    if "error" in report:
        lines.append("REVIEW FAILED, nothing was checked: " + report["error"])
        return "\n".join(lines), ""
    tools = report.get("tool_calls", 0)
    lines.append(f"{tools} tool calls, {report.get('input_tokens')} tokens in, {report.get('output_tokens')} out")
    if not tools:
        lines.append("NOT RELIABLE: the model answered without looking at the cluster")
    lines.append("The text below is written by an AI model, verify before acting.")
    return "\n".join(lines), report.get("text") or "(empty report)"


def nothing_new(report):
    """True only when a run that really looked at the cluster found nothing."""
    return (
        "error" not in report
        and report.get("tool_calls", 0) > 0
        and report.get("sources", {}).get("Kubernetes") == "ok"
        and (report.get("text") or "").strip(" .\n") == "NOTHING NEW"
    )


def send(text, preformatted=False):
    token = (SECRETS / "token").read_text().strip()
    body = {
        "chat_id": (SECRETS / "chat-id").read_text().strip(),
        "text": text,
        "link_preview_options": {"is_disabled": True},
    }
    if preformatted:
        # Telegram makes no links in preformatted text: log lines can carry attacker URLs
        length = len(text.encode("utf-16-le")) // 2
        body["entities"] = [{"type": "pre", "offset": 0, "length": length}]
    request = urllib.request.Request(
        f"{API}/bot{token}/sendMessage",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    for attempt in range(5):
        try:
            urllib.request.urlopen(request, timeout=30).close()
            return
        except urllib.error.HTTPError as error:
            print(f"Telegram answered {error.code}", flush=True)
            if error.code not in (429, 500, 502, 503, 504):
                break
        except OSError as error:
            print(f"Telegram unreachable: {type(error).__name__}", flush=True)
        time.sleep(10 * (attempt + 1))
    sys.exit("message not sent")


def main():
    report = wait_for_report(int(os.environ["REPORT_TIMEOUT_SECONDS"]))
    if os.environ["QUIET"] == "true" and nothing_new(report):
        print("nothing new, no message sent", flush=True)
        return
    header, text = render(report)
    send(header)
    text = text.strip()
    limit = MESSAGE_LENGTH * MAX_MESSAGES
    if len(text) > limit:
        text = text[: limit - 20] + "\n[report cut]"
    for start in range(0, len(text), MESSAGE_LENGTH):
        send(text[start : start + MESSAGE_LENGTH], preformatted=True)


if __name__ == "__main__":
    main()
