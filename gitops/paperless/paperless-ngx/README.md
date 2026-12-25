# paperless-ngx

Personal document archive (taxes, payslips, invoices) at https://paperless.dixneuf19.fr.

## First login

1. Log in as `dixneuf19` with `paperless-admin-password` from Bitwarden Secrets Manager. That value only creates the account: later changes go through the UI.
2. Enable two-factor authentication in the profile menu.

## Storage and backup

- The SQLite database and the documents live on `local-path` volumes on `k8s-worker-1`.
- Every night a full export goes to `/tank/data/paperless/paperless-ngx-backups` on jonbonas, kept 30 days. The zip is not encrypted.
- There is no offsite copy.

## Restore

An export only imports into the Paperless version that wrote it, so set `image.tag` to that version first. Start from an empty instance without `PAPERLESS_ADMIN_USER`, copy the zip into the pod, then run in `/usr/src/paperless/src`:

```bash
python3 manage.py document_importer /tmp/paperless-<date>.zip
```

API tokens are not part of the export and must be created again.
