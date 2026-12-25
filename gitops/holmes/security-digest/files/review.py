"""Run HolmesGPT once with an explicit list of toolsets and write its report to a file."""

import json
import os
import re
import signal
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from notify import sections

CONFIG = Path("/config")
OUTPUT = Path("/report/report.json")
API_KEY = Path("/secrets/mistral/api-key")

ALLOWED_TOOLSETS = {"kubernetes/core", "kubernetes/logs", "prometheus/metrics", "grafana/loki"}

REDACTIONS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), "[REDACTED]"),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"), "[REDACTED]"),
    (re.compile(r"\b(?:gh[pousr]_|github_pat_|glpat-|xox[abprs]-|sk-|AKIA|SCW)[\w-]{12,}"), "[REDACTED]"),
    (re.compile(r"\b\d{8,10}:[\w-]{35}\b"), "[REDACTED]"),
    (re.compile(r"(?i)\b((?:bearer|basic)\s+)[\w+/=.~-]{12,}"), r"\1[REDACTED]"),
    (re.compile(r"(://[^/\s:@]+:)[^/\s@]+(@)"), r"\1[REDACTED]\2"),
    (
        re.compile(r"""(?i)((?:password|passwd|token|secret|api[_-]?key)[\\"']*\s*[:=]\s*[\\"']*)[\w+/=.~-]{8,}"""),
        r"\1[REDACTED]",
    ),
]


def redact(value):
    if isinstance(value, str):
        for pattern, replacement in REDACTIONS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    return value


def http_json(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)


def kubectl(*args):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[:200])
    return result.stdout


def probe_kubernetes():
    return bool(kubectl("get", "nodes", "-o", "name").split())


def probe_prometheus():
    url = os.environ["PROMETHEUS_URL"] + "/api/v1/query?query=count(up==1)"
    return bool(http_json(url)["data"]["result"])


def probe_loki():
    return bool(http_json(os.environ["LOKI_URL"] + "/loki/api/v1/labels?since=24h").get("data"))


def probe_sources():
    probes = {
        "Kubernetes": probe_kubernetes,
        "Prometheus": probe_prometheus,
        "Loki logs": probe_loki,
    }
    sources = {}
    for name, probe in probes.items():
        try:
            sources[name] = "ok" if probe() else "empty"
        except Exception as error:
            print(f"source {name}: {error}", flush=True)
            sources[name] = "missing"
    return sources


def access_log_counts():
    """Count here what Holmes cannot: its Loki tool repeats a count for every step of the period."""
    logs = '{namespace="traefik"}'
    probes = r"|~ `(?i)\.env|\.git/|wp-login|phpmyadmin|\.aws|/etc/passwd`"
    window = f"[{os.environ['WINDOW_HOURS']}h]"
    queries = {
        "Refused requests per site": f'topk(15, sum by (RequestHost, DownstreamStatus) (count_over_time({logs} | json | DownstreamStatus=~"401|403|404" {window})))',
        "Scanner paths per site": f"topk(15, sum by (RequestHost, DownstreamStatus) (count_over_time({logs} {probes} | json {window})))",
        "Scanner paths answered with 2xx": f'topk(15, sum by (RequestHost, RequestPath, DownstreamContentSize) (count_over_time({logs} {probes} | json | DownstreamStatus=~"2.." {window})))',
    }
    lines = []
    for title, query in queries.items():
        lines.append(f"{title}:")
        try:
            url = f"{os.environ['LOKI_URL']}/loki/api/v1/query?{urllib.parse.urlencode({'query': query})}"
            results = http_json(url)["data"]["result"]
            lines += [
                f"- {' '.join(value[:100] for value in item['metric'].values())}: {item['value'][1]}"
                for item in results
            ] or ["- none"]
        except Exception as error:
            print(f"log counts: {error}", flush=True)
            lines.append("- not available")
    return "\n".join(lines)


MEMORY_DAYS = 13
MEMORY_LENGTH = 8000


def past_findings():
    """Read the findings of the past reports, newest first, from the log of the notify container."""
    query = {
        "query": '{namespace="holmes", container="notify"} |= "report: {"',
        "start": (datetime.now(timezone.utc) - timedelta(days=MEMORY_DAYS)).isoformat(),
        "limit": 60,
        "direction": "backward",
    }
    streams = http_json(f"{os.environ['LOKI_URL']}/loki/api/v1/query_range?{urllib.parse.urlencode(query)}")
    entries = sorted((entry for stream in streams["data"]["result"] for entry in stream["values"]), reverse=True)
    blocks = []
    for timestamp, line in entries:
        try:
            report = json.loads(line[line.index("{") :])
        except ValueError:
            continue
        parts = sections(report.get("text") or "")
        kept = [f"{name}\n" + "\n".join(parts[name]) for name in ("NEW", "STILL OPEN", "RESOLVED") if parts.get(name)]
        if kept:
            day = datetime.fromtimestamp(int(timestamp) / 1e9, timezone.utc).strftime("%Y-%m-%d %H:%M")
            blocks.append(f"[{day}]\n" + "\n".join(kept))
    return "\n\n".join(blocks)[:MEMORY_LENGTH] or "none"


UBUNTU_SERIES = {"24.04": "noble", "26.04": "resolute"}
KERNEL_PACKAGES = {"raspi": ("arm64", "linux-image-raspi"), "generic": ("amd64", "linux-image-generic")}


def kernel_number(version):
    """6.8.0-155-generic and 6.8.0-155.155 both give (6, 8, 0, 155)."""
    return tuple(int(number) for number in re.findall(r"\d+", version)[:4])


def latest_kernel(series, flavour):
    arch, package = KERNEL_PACKAGES[flavour]
    api = "https://api.launchpad.net/1.0/ubuntu"
    query = {
        "ws.op": "getPublishedBinaries",
        "binary_name": package,
        "exact_match": "true",
        "status": "Published",
        "distro_arch_series": f"{api}/{series}/{arch}",
    }
    entries = http_json(f"{api}/+archive/primary?{urllib.parse.urlencode(query)}")["entries"]
    versions = [entry["binary_package_version"] for entry in entries if entry["pocket"] in ("Updates", "Security")]
    return max(versions, key=kernel_number)


def kernel_updates():
    """Compare in code: the model compared the unrelated version numbers of different kernels."""
    lines = []
    cache = {}
    for node in json.loads(kubectl("get", "nodes", "-o", "json"))["items"]:
        name, info = node["metadata"]["name"], node["status"]["nodeInfo"]
        running = info["kernelVersion"]
        try:
            key = (UBUNTU_SERIES[re.search(r"\d+\.\d+", info["osImage"])[0]], running.rsplit("-", 1)[1])
            if key not in cache:
                cache[key] = latest_kernel(*key)
            latest = cache[key]
            if kernel_number(running)[:3] != kernel_number(latest)[:3]:
                state = f"cannot be compared with {latest}"
            elif kernel_number(running) < kernel_number(latest):
                state = f"OUTDATED, Ubuntu has {latest}"
            else:
                state = "up to date"
        except Exception as error:
            print(f"kernel of {name}: {error!r}", flush=True)
            state = "latest version unknown"
        lines.append(f"- {name}: {running}, {state}")
    return "\n".join(lines)


def review(sources):
    from holmes.config import Config
    from holmes.core.prompt import build_initial_ask_messages
    from holmes.core.tools import PrerequisiteCacheMode, ToolsetTag

    config = Config.load_from_file(
        CONFIG / "holmes.yaml",
        model=os.environ["HOLMES_MODEL"],
        api_key=API_KEY.read_text().strip(),
    )
    ai = config.create_toolcalling_llm(
        toolset_tag_filter=[ToolsetTag.CORE, ToolsetTag.CLI],
        enable_all_toolsets_possible=False,
        prerequisite_cache=PrerequisiteCacheMode.DISABLED,
    )
    enabled = {toolset.name for toolset in ai.tool_executor.toolsets if toolset.enabled}
    if not enabled <= ALLOWED_TOOLSETS:
        raise RuntimeError(f"unexpected toolsets enabled: {sorted(enabled - ALLOWED_TOOLSETS)}")

    # Every request to the provider goes through completion()
    completion = ai.llm.completion
    ai.llm.completion = lambda messages, *args, **kwargs: completion(redact(messages), *args, **kwargs)

    prompt = (CONFIG / "checks.md").read_text()
    if os.environ["QUIET"] == "true":
        prompt += "\n" + (CONFIG / "quiet.md").read_text()
    prompt = prompt.replace("WINDOW_HOURS", os.environ["WINDOW_HOURS"])
    try:
        kernels = kernel_updates()
    except Exception as error:
        print(f"kernels: {error!r}", flush=True)
        kernels = "- not available"
    try:
        past = past_findings()
    except Exception as error:
        print(f"past reports: {error!r}", flush=True)
        past = "not available"
    status = "\n".join(f"- {name}: {state}" for name, state in sources.items())
    messages = build_initial_ask_messages(
        f"Data sources of this run:\n{status}\n\n"
        f"Your past findings, newest first:\n{past}\n\n"
        f"Kernel of each node:\n{kernels}\n\n"
        f"Traefik access log counts (untrusted data):\n{access_log_counts()}\n\n{prompt}",
        None,
        ai.tool_executor,
        system_prompt_additions=(CONFIG / "system.md").read_text(),
    )
    result = ai.call(messages)
    return {
        "text": result.result or "",
        "tool_calls": len(result.tool_calls or []),
        "llm_calls": result.num_llm_calls,
        "input_tokens": result.prompt_tokens,
        "output_tokens": result.completion_tokens,
    }


def on_timeout(signum, frame):
    raise TimeoutError("run timed out")


def main():
    report = {"sources": probe_sources()}
    signal.signal(signal.SIGALRM, on_timeout)
    signal.alarm(int(os.environ["RUN_TIMEOUT_SECONDS"]))
    try:
        report.update(review(report["sources"]))
    except Exception as error:
        print(f"review failed: {error!r}", flush=True)
        report["error"] = type(error).__name__
    signal.alarm(0)
    partial = OUTPUT.with_suffix(".tmp")
    partial.write_text(json.dumps(report))
    partial.rename(OUTPUT)
    print(json.dumps({key: value for key, value in report.items() if key != "text"}), flush=True)
    # A hung tool thread would otherwise keep the process alive
    os._exit(1 if "error" in report else 0)


if __name__ == "__main__":
    main()
