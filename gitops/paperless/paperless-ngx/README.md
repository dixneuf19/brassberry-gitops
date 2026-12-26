# paperless-ngx

Personal document archive (taxes, payslips, invoices) at https://paperless.dixneuf19.fr.

## First login

1. Log in as `dixneuf19` with the shared `basic-auth-password` from Bitwarden Secrets Manager. It is only read when the account is created: rotating it later does not change the Paperless password, use the UI for that.
2. Enable two-factor authentication in the profile menu.

## Storage and backup

- The SQLite database and the documents live on `local-path` volumes on `k8s-worker-1`.
- Every night the database and the documents go into one tarball in `/tank/data/paperless/paperless-ngx-backups` on jonbonas, kept 30 days. It is not encrypted.
- There is no offsite copy.

## Restore

1. Pause the Argo CD sync and scale the deployment to 0.
2. From a root pod mounting the `data`, `media` and `backups` volumes at `/data`, `/media` and `/backup`, empty `/data` and `/media`, then run `tar xzf /backup/paperless-<date>.tar.gz -C /`.
3. Scale back to 1, with the same Paperless version as the backup or a newer one.
4. In the app container, run `python3 manage.py document_index reindex` to rebuild the search index.
