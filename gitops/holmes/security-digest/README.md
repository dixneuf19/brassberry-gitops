# security-digest

A daily CronJob that runs [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) on Mistral 5 Nano to review the security of the cluster, and sends the result to Telegram. It only reads: it fixes nothing and opens no PR.

## How it works

One pod, two containers sharing a small volume:

| Container | Has | Does |
| --- | --- | --- |
| `holmes` (`files/review.py`) | Mistral key, read-only ServiceAccount | Probes the data sources, lists the open Renovate PRs, runs Holmes with the prompts of `files/prompts/`, writes a report file |
| `notify` (`files/notify.py`) | Telegram token and chat ID | Sends the report to the one configured chat |

The first Telegram message is written by code, not by the model. It lists the sources without data and says when the review failed, so a quiet report is not mistaken for a safe one. **No message at all means the job did not run.**

It produces no CVE list on purpose: staying up to date is the fix, so it reports the Renovate PRs that wait too long instead. Images that Renovate does not track are not covered.

## Safety

- Logs and Kubernetes objects are untrusted text, so prompt injection is expected. The limits are in RBAC and code, not in the prompt.
- The ClusterRole allows `get` and `list` on named resources: no Secrets, ConfigMaps, exec or proxy. Pod logs are limited to `logNamespaces`, but Loki, once deployed, serves the logs of every namespace.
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

`maxSteps`, `contextTokens` and `outputTokens` bound a run to about $0.55 at the Mistral 5 Nano prices of December 2026. Set a monthly spending limit in the Mistral console as well.
