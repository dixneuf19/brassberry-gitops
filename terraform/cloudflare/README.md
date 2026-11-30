# terraform/cloudflare

Cloudflare resources. For now: Email Routing for `mangococo.fr`, where some
addresses forward to several mailboxes. Routing rules only take one
destination, so those addresses point to an Email Worker
(`worker/email-forward.js`) that calls `message.forward()` once per
destination.

Rules not listed in the forwarding map (the catch-all, single-destination
rules made in the dashboard) are not managed here.

## Forwarding map

The repo is public, so destination mailboxes stay out of git. The map lives
in the Bitwarden secret `mangococo-email-forwards`, as JSON:

```json
{
  "contact@mangococo.fr": ["someone@example.org", "other@example.net"]
}
```

It reaches Terraform as `TF_VAR_mangococo_email_forwards` (repo `.envrc`
locally, `burrito-runner-cloudflare` ExternalSecret in the cluster). The
Worker gets it through a `secret_text` binding, and destination resources are
keyed by a hash of the address, so plans only show the source addresses.

To change it, use `scripts/forwards.py` (wraps `bws`):

```bash
./scripts/forwards.py list
./scripts/forwards.py set contact@mangococo.fr a@example.org b@example.net
./scripts/forwards.py rm contact@mangococo.fr
```

Then `direnv reload` and `terraform apply` here, or let Burrito pick it up
(ExternalSecret refresh plus drift detection, within about 1h).

A new destination gets a verification email from Cloudflare. Forwarding to it
fails until its owner clicks the link.

## Anonymous mailing list cimetiere@mangococo.fr

`ragots.tf` and `worker/ragots.js`: a separate rule and Worker.
`ragots@mangococo.fr` is an alias of the same list. A message sent by a
member is re-sent to every member, sender included, as a new message from
`Cimetière <cimetiere@mangococo.fr>`: the original From, Received,
Message-ID and signature headers are dropped, the body is left untouched (so
a signature in the body still shows). Replies go back to the list. Anyone
else, and automated replies, get a rejection.

Sending goes through Cloudflare Email Sending (`send_email` binding,
`cloudflare_email_sending_subdomain`), which signs for `mangococo.fr`. On the
free plan it can only send to verified destination addresses, which every
member is. The Cloudflare activity log still shows who sent each message.

The Worker is plain JavaScript (Terraform uploads the file as is), type
checked through JSDoc. CI runs the checks on PRs; locally:

```bash
cd worker && npm ci && npm run check && npm test
```

Members are checked on the envelope sender, so a member must post from the
exact address listed. The members live in the Bitwarden secret
`ragots-members` (JSON list), passed as `TF_VAR_ragots_members`:

```bash
./scripts/ragots.py list
./scripts/ragots.py add a@example.org b@example.net
./scripts/ragots.py rm a@example.org
```

Members share the destination addresses with the forwarding map, so each one
verifies once, whichever feature added them first.

## Tokens

No Cloudflare token is stored for this root. Three kinds of token exist:

| Token | Made by | Lives in | Used by |
| --- | --- | --- | --- |
| Admin (only "Account API Tokens Write") | Julen, once, in the dashboard | Bitwarden `cloudflare-token-admin` | `terraform/cloudflare-tokens` and `scripts/cf-token.py` |
| Terraform | `terraform/cloudflare-tokens` | its S3 state | this root (remote state), locally and in Burrito |
| Short-lived | `scripts/cf-token.py` | nowhere, deleted after use | direct API calls by people or agents |

A permission this root needs goes in `terraform/cloudflare-tokens/tokens.tf`,
applied by hand there before the change that needs it.

For a direct API call, mint a token with only what the call needs; it is passed
to the command as `CLOUDFLARE_API_TOKEN`, never printed, and deleted after:

```bash
./scripts/cf-token.py permissions email      # list permission group names
./scripts/cf-token.py run --account "Email Routing Addresses Read" -- python3 check.py
```

## One-time setup

1. Create the admin token in the dashboard (Manage Account, Account API
   Tokens) with the single permission "Account API Tokens Write", then
   `bws secret create cloudflare-token-admin "<token>" <project id>`
2. `terraform init && terraform apply` in `terraform/cloudflare-tokens`
3. Apply `terraform/bitwarden` to create `mangococo-email-forwards`
   (placeholder value), then `bws secret edit <id> --value '<json>'`
4. `direnv reload`, then `terraform init && terraform plan` here
5. If a dashboard rule already matches one of the source addresses, delete it
   or adopt it with an `import` block before applying (two literal rules on
   the same address conflict)
