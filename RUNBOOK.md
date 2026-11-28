# JobMatch AI runbook

How to release, deploy, roll back, and handle the common incidents. Commands run on the
server, in the folder that holds `docker-compose.yml` and `.env`. Times are UTC.

## Check the service

| Check | Command | Good answer |
|---|---|---|
| All containers | `docker compose ps` | every service `running` or `healthy`; `migrate` `exited (0)` |
| API alive | `docker compose exec backend python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/health/live').read())"` | `"status":"ok"` and the version |
| API ready (database, Redis) | same, with `/health/ready` | `200`; `503` names what is down |
| Recent errors | `docker compose logs --since 30m backend \| grep -E '"level": "(ERROR\|CRITICAL)"'` | nothing |
| Errors in Sentry | the project's Issues page, when `SENTRY_DSN` is set | no new issue |

Logs are JSON lines. Each request has a `request_id`, which the API also returns in the
`X-Request-ID` header and in every error body, so a user's report leads to its log lines.

## Release a version

1. Merge the pull request into `main` and wait for CI to pass on `main`.
2. Tag `main` and push the tag:

   ```bash
   git switch main && git pull
   git tag -a v1.3.0 -m "v1.3.0"
   git push origin v1.3.0
   ```

3. The **Release images** workflow refuses a tag that isn't on `main`, then publishes
   `ghcr.io/nour530/jobmatch-backend:1.3.0` and `ghcr.io/nour530/jobmatch-frontend:1.3.0`
   (and `sha-<commit>` tags). The backend reports the version at `/health/live` and to Sentry.

The first time, make the two packages visible to the server: on GitHub, open each package's
settings and make it public, or run `docker login ghcr.io` on the server with a token that has
only the `read:packages` scope.

## Deploy a version

Set the version in `.env` (once: `JOBMATCH_IMAGE_PREFIX=ghcr.io/nour530`):

```bash
JOBMATCH_VERSION=1.3.0
```

Back up, then pull and start. `migrate` runs `alembic upgrade head` before the backend starts.

```bash
docker compose run --rm backup bash /ops/backup.sh once
docker compose pull
docker compose up -d --no-build
docker compose ps
```

If the release notes say skill extraction changed, run one sync that also re-files the skills
of the jobs already stored:

```bash
docker compose run --rm job-sync python -m app.cli sync-jobs --refresh-skills
```

Then check the service (table above). Write down the previous version: it is the rollback
target.

Without `JOBMATCH_VERSION`, Compose builds images from the checkout and tags them `local`.
That is for development and first installs; production runs released versions.

## Roll back

**Code only (the release added no migration).** Set `JOBMATCH_VERSION` back to the previous
version and start it:

```bash
docker compose pull
docker compose up -d --no-build
```

**The release added a migration.** Older code usually runs on the newer schema, because
migrations here add tables and nullable columns. Roll back the code as above first. Undo the
migration only if the old code fails against the new schema:

```bash
# Find the revision the previous version expects (its newest file in ai-engine/migrations/versions).
docker compose run --rm migrate alembic downgrade <previous-revision>
```

A downgrade can drop data written since the upgrade (for example `email_tokens`). If a
downgrade fails or data is wrong, restore the backup taken before the deploy
(see README, "Backups"), then start the previous version.

## Secrets

All secrets live in `.env` on the server, never in git.

| Secret | Rotate when | Effect of rotating |
|---|---|---|
| `JWT_SECRET_KEY` | leaked, or yearly | every user is signed out once |
| `POSTGRES_PASSWORD` | leaked | change it in PostgreSQL first (`ALTER USER`), then `.env`, then restart |
| `SMTP_PASSWORD` | leaked, or the provider asks | reset and confirmation emails stop until it is right |
| `SENTRY_DSN` | leaked | create a new client key in Sentry, delete the old one |
| `ANTHROPIC_API_KEY` | leaked | revoke it in the Anthropic console first |

After editing `.env`: `docker compose up -d` (recreates only the services whose settings changed).

## Common incidents

**Users don't get reset or confirmation emails.** Check `SMTP_HOST` is set and look for
`mail_send_failed` in the backend logs; the `error=` part names the cause (for example
`SMTPAuthenticationError`: wrong `SMTP_USERNAME` or `SMTP_PASSWORD`). Links point at
`APP_PUBLIC_URL`; if it is wrong, emails arrive with links to the wrong site. Ask users to
check spam, and set up SPF and DKIM for the sender's domain at the SMTP provider.

**API answers 503 with `Retry-After`.** Redis is down and rate limits fail closed on purpose.
`docker compose ps redis`, then `docker compose restart redis`.

**`migrate` exited with an error, and the backend didn't start.** Read
`docker compose logs migrate`. Fix the cause, or roll back to the previous version. Never
edit the `alembic_version` table by hand.

**Disk full.** `docker system df`; old images go with `docker image prune`. Backups older
than `BACKUP_RETENTION_DAYS` are deleted automatically; check that `./backups` is copied off
the machine.

**A user asks for their data or account deletion.** Both are in the app: Settings →
"Download my data", and Settings → "Delete account" (deletes everything at once).
