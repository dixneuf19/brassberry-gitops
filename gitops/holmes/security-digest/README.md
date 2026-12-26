# security-digest

CronJobs that run [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) on Mistral 5 Nano to review the security of the cluster, and send the result to Telegram. They only read: they fix nothing and open no PR.

| CronJob | When | Looks at | Sends |
| --- | --- | --- | --- |
| `security-digest` | 07:30 | the last 24 hours and standing problems | always |
| `security-digest-watch` | 13:30, 19:30, 01:30 | the last 6 hours | only when something needs attention, or when the run failed |

## How it works

One pod, two containers sharing a small volume:

| Container | Has | Does |
| --- | --- | --- |
| `holmes` (`files/review.py`) | Mistral key, read-only ServiceAccount | Probes the data sources, runs Holmes with the prompts of `files/prompts/`, writes a report file |
| `notify` (`files/notify.py`) | Telegram token and chat ID | Sends the report to the one configured chat |

The first Telegram message is written by code, not by the model. It lists the sources without data and says when the review failed, so a quiet report is not mistaken for a safe one. **No message at 07:30 means the job did not run.** The other runs are silent when the model finds nothing.

Holmes gets the findings of its past reports, so that a known problem is not reported as new again. The memory is the log of the `notify` container in Loki, which keeps 14 days. Fixed code decides whether to send a message: a `security-digest-watch` run without a new finding sends nothing.

Every report is also written to the log of the `notify` container, so it can be found in Loki: `{namespace="holmes", container="notify"}`.

It produces no CVE list on purpose: staying up to date is the fix.

## Safety

- Logs and Kubernetes objects are untrusted text, so prompt injection is expected. The limits are in RBAC and code, not in the prompt.
- The ClusterRole allows `get` and `list` on named resources: no Secrets, exec or proxy. Pod logs are limited to `logNamespaces`, but Loki serves the logs of every namespace.
- `review.py` stops if Holmes enables a toolset outside its list (shell, internet, ...). Holmes turns some on by default, so expect this check to fail on some upgrades.
- Text that looks like a credential is redacted before it goes to Mistral. This is best effort.
- The NetworkPolicy allows DNS, the Kubernetes API, Prometheus, Loki and public addresses on port 443. It cannot filter by host name.

## Secrets

Create these in Bitwarden Secrets Manager before the first sync:

- `security-digest-mistral-api-key`
- `security-digest-telegram-token`
- `security-digest-telegram-chat-id`

## Run it now

```bash
kubectl --context brassberry-k0s -n holmes create job --from=cronjob/security-digest digest-manual
```

## Cost

`maxSteps`, `contextTokens` and `outputTokens` bound a run to about $0.55, so four runs to about $2.20 a day, at the Mistral 5 Nano prices of December 2026. Set a monthly spending limit in the Mistral console as well.
