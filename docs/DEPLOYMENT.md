# Deployment

Live since 27 December 2026: https://twiggy-genie-mvwk.onrender.com (Render, Singapore, with the database at Neon).

## Publish the code

The first commit is made. Create an empty public repository on GitHub, then:

```bash
git remote add origin https://github.com/YOUR-NAME/twiggy-genie.git
git push -u origin main
```

`.gitignore` leaves out `.env`, `backups/`, the dataset ZIP and build output. The rules ask for a repository created after 21 December 2026, 12 AM.

## Render and Neon, free plans

One Render service runs the website, the API and `/mcp` on one address, from [Dockerfile](../Dockerfile) and [render.yaml](../render.yaml). Neon holds the database.

1. **Neon:** create a project in **AWS Singapore**. On the Connect screen, turn **connection pooling off** and copy the connection string. Keep it private.
2. **Render:** sign in with GitHub, choose **New > Blueprint**, and pick this repository. Paste the Neon string when it asks for `DATABASE_URL`.
3. The first start creates the tables and imports the official dataset. The database must be in the same region as the service: the import makes about 8,700 small queries, which take seconds nearby and could take half an hour across the world.
4. Run the check at the end of this page against the new address.
5. **Language model:** on Render's Environment page, add `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL` and `LLM_API_KEY`. For Groq: `openai_compatible`, `openai/gpt-oss-120b`, `https://api.groq.com/openai/v1`, and `LLM_BACKUP_MODEL` = `openai/gpt-oss-20b`, which answers when the first model is over its limit. Groq's free plan allows 200,000 tokens a day and 8,000 a minute (December 2026), about 10 to 15 chat messages a day. After that the built-in planner answers and the chat says so.

The public address, allowed origin and MCP host come from Render's own variables. Set `PUBLIC_BASE_URL`, `CORS_ORIGINS` and `MCP_ALLOWED_HOSTS` only for a custom domain.

| Free-plan limit, December 2026 | What it means |
|---|---|
| Render sleeps after 15 minutes without visitors | The next visitor waits about a minute. A paid instance does not sleep |
| Render gives 750 hours a month for the whole workspace | Enough for one service. Do not run a second free one beside it |
| Neon gives 100 compute hours, about 400 hours awake | `SIMULATOR_INTERVAL_SECONDS=3600` lets it sleep. Orders still move on time, because every read brings them up to date. Do not point an uptime monitor at `/health/ready`, which wakes the database; use `/health` |

These steps were rehearsed on 26 December 2026 without Docker: an empty database, the same start commands, one process, and all 22 live checks passed. On 27 December Render built the container image, and all 22 live checks and 27 brief checks passed against the public address.

## Docker Compose

This stack was run and tested on 24 December 2026.

```bash
cp .env.example .env      # set POSTGRES_PASSWORD
docker compose up --build -d
```

Open http://localhost:8080. The MCP endpoint is http://localhost:8080/mcp. When the backend starts it runs migrations and, the first time, imports the official dataset. These two start-up changes were made on 25 December, after that test; the image has not been rebuilt since.

## Separate hosts

1. **Database:** any PostgreSQL 14 or later. `postgres://` and `postgresql://` URLs both work.
2. **Backend:** build `backend/Dockerfile` with the repository root as context. It listens on `PORT`, and on start it migrates and imports the dataset if the database is empty. Health check: `/health/ready`.
3. **Frontend:** build with `npm ci && npm run build` and serve `frontend/dist`, sending unknown paths to `index.html`. Set `VITE_API_URL` to the backend's address **at build time**.

If you serve the site on another host than the API, add that API address to `connect-src` in any content security policy you set.

| Variable | Set it to |
|---|---|
| `DATABASE_URL` | Your database |
| `PUBLIC_BASE_URL` | The backend's public address |
| `CORS_ORIGINS` | The website's address |
| `MCP_ALLOWED_HOSTS` | The backend's host name, for example `api.example.com` |
| `TRUSTED_PROXY_COUNT` | Number of proxies in front of the backend, usually `1`. Too high lets clients fake their address and dodge rate limits |
| `EVAL_TOKEN_ENABLED` | `true` while evaluators need it, `false` afterwards: the endpoint creates accounts without a password |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` | Your model |

## Check it

```bash
cd backend
python -m scripts.check_live https://your-site.example.com
```

It gets evaluator tokens, places one simulated order through MCP and tries the forbidden things: another user's confirmation, a reused id, a changed cart, an allergen. Then open the site in a private window, sign up and place an order by hand. The live link must stay up until 31 January 2027, so avoid free plans that delete the database after 30 days.

## Before real customers

- Serve over HTTPS only.
- Run one backend worker, or move rate limits to a shared store.
- Back up the database.
- Payments, restaurant acceptance and delivery are simulated.
- There is no email verification or password reset.
