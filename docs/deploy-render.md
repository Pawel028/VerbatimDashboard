# Deploy on Render

`render.yaml` in the repository root is a Render **Blueprint**. It creates three things, all on
Render's free plan in the Singapore region:

| Resource | What it runs | URL |
|---|---|---|
| `voc-dashboard` (web service) | The Dash dashboard, **public** (no login), showing only the synthetic demo (gunicorn) | `https://voc-dashboard-xxxx.onrender.com` |
| `voc-api` (web service) | The FastAPI REST API (uvicorn); every call needs an `X-API-Key` | `https://voc-api-xxxx.onrender.com/docs` |
| `voc-db` (Postgres 16) | The database both services share | internal only |

## What you need to do

### 1. Put the code on GitHub (private repository)

Render deploys from a Git repository. In `voc-platform` on your PC:

```bash
git status                      # should be clean; .env and env_template.txt are ignored
```

On github.com create a new **private** repository (e.g. `voc-platform`), with no README, licence
or .gitignore. Then:

```bash
git remote add origin https://github.com/<your-user>/voc-platform.git
git push -u origin main
```

Check on GitHub that there is no `.env`, no `env_template.txt` and no `data/` folder in the repo.

### 2. Create the Blueprint on Render

1. Sign in at https://dashboard.render.com (sign up with GitHub; that also links your repos).
2. **New > Blueprint**, pick the `voc-platform` repository, branch `main`.
3. Render reads `render.yaml` and asks for the values marked `sync: false`:
   - `ANTHROPIC_API_KEY` (both services): optional. Leave empty to run without the LLM; the
     dashboard then uses rule-based summaries.
   - `VOC_API_KEYS` (voc-api): `key:tenant:role`, e.g. a long random key followed by `:demo:viewer`.
     Make the key with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Click **Deploy Blueprint**. The first build takes a few minutes.

### 3. Open the dashboard

Open the `voc-dashboard` URL. There is no login: anyone with the link can view it.

## What the public sees

`VOC_DASHBOARD_PUBLIC=1` turns the login off. To keep that safe:

- **Only the tenants in `VOC_DASHBOARD_TENANTS` are shown** (in `render.yaml`: `demo`, the synthetic
  restaurant, labelled as synthetic on screen). Any other tenant in the database is hidden from the
  dropdown and refused by the server even if someone crafts a request for it.
- Visitors can read every comment of a visible tenant, filter it and download it as CSV
  (emails, phone numbers and @handles are masked in the export).
- **LLM summaries are off** on the public dashboard, so visitors cannot spend your Anthropic credits.
  The "Summarise" button shows top topics with example comments instead. `ANTHROPIC_API_KEY` is
  deliberately not set on `voc-dashboard`.
- No secrets, keys or database details are shown.

To show a real tenant publicly, add its id to `VOC_DASHBOARD_TENANTS` (e.g. `demo,sample`) in
Render > voc-dashboard > Environment, and save; the service restarts. Do this only for comments
you are happy for anyone to read.

To make it private later: delete `VOC_DASHBOARD_PUBLIC`, add `VOC_DASHBOARD_PASSWORD`
(12+ characters) and optionally `VOC_DASHBOARD_USER` (default `admin`). The browser then asks for
them, and all tenants become visible to whoever logs in.

## What is in the database

On the first start, `voc bootstrap` creates the tables and, because `VOC_SEED_DEMO=1`, loads the
**synthetic** demo restaurant (clearly labelled in the dashboard). Real comments are not uploaded.
Set `VOC_SEED_DEMO` to `0` once you load real data.

To load real comments, run the CLI on your PC against the Render database:

1. Render > `voc-db` > **Connect** > copy the **External Database URL**.
2. In `voc-platform` on your PC (with the venv active):

   ```bash
   # Windows PowerShell:  $env:DATABASE_URL="<external url>"
   export DATABASE_URL="<external url>"
   voc ingest-csv "../comments_*.csv" --tenant sample --name "Instagram (real)"
   voc enrich --tenant sample
   ```

   Use the same `VOC_AUTHOR_SALT` as Render (copy it from the `voc-shared` environment group)
   so author hashes match. Do not put the external URL in any committed file.

## Free-plan limits to know

- **Free Postgres expires 30 days after creation** (then a 14-day grace period before deletion,
  no backups). Upgrade `voc-db` to a paid plan before then if the data matters.
- Free web services **sleep after 15 minutes** without traffic; the next visit takes about a
  minute to wake up.
- 750 free instance hours per month across the workspace; two services that sleep when idle
  normally fit.
- No shell or pre-deploy step on free services, which is why start-up runs `voc bootstrap`.
- The disk is wiped on every deploy or restart; everything that matters is in Postgres.

## Updating

Every push to `main` redeploys both services (`autoDeployTrigger: commit`). Commit on your PC,
then `git push`.

## Security notes

- The dashboard is public by choice. The API is not: every API call needs a key from `VOC_API_KEYS`.
- Secrets live only in Render's environment settings, never in git.
- Revoke the Facebook token from the old `env_template.txt` before adding connector tokens.
