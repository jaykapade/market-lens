# Open tasks

Delete an item when it is done, and this file when it is empty.

## Stock screener

- [ ] Run the full `make stocks-refresh` once (2–3 hours); the daily `stocks run` comes with the Docker scheduler below
- [ ] Make `/api/stocks/picks` run each preset once (it re-runs every preset per pick; slow with all ~2,600 stocks)
- [ ] Promoter pledge (not on Screener's free page; needs another source)
- [ ] Enable the Screener.in shortlist locally (`SCREENER_ENABLED`, `OWNER_EMAIL`) and check the stock page signed in

## Docker

Goal: `docker compose up` runs the whole app on any machine, and the daily
jobs run inside it instead of Windows Task Scheduler.

### Phase 1: run the app

- [ ] `backend/Dockerfile`: Python 3.12 slim + uv, installs `requirements.txt`, runs `python -m src.main serve` on `0.0.0.0:8000`
- [ ] `frontend/Dockerfile`: multi-stage pnpm build with Next.js `output: "standalone"`, runs `node server.js` on port 3000
- [ ] `.dockerignore` for both (`node_modules`, `.next`, `.venv`, `*.db`, `.env.local`, `logs/`, `reports/`, caches)
- [ ] `compose.yaml` with `api` and `web` services; only `web` publishes a port, and `web` reaches the API at `http://api:8000`
- [ ] Named volume for the SQLite database (`IPO_DB_PATH`) and `reports/`, so data survives rebuilds
- [ ] Env: `env_file` pointing at `backend/.env.local` and `frontend/.env.local`, plus a `.env.example` note on which keys Docker needs
- [ ] Health check on `GET /api/health`; `web` waits for a healthy `api`
- [ ] AI from inside a container: Ollama / LM Studio on the host via `host.docker.internal`, or the `anthropic` API. Decide whether `claude-code` (needs the `claude` CLI and your login) is supported or documented as host-only
- [ ] `make docker-up`, `make docker-down`, `make docker-logs`, and a "Docker" section in the root README

### Phase 2: daily schedulers

- [ ] `scheduler` service from the backend image, running a small cron (for example supercronic) with a `crontab` file in the repo
- [ ] Jobs: IPO report `run --research --email` + `notify` (evening), stock `stocks run --email --research` (night), `stocks universe` (weekly)
- [ ] Time zone `Asia/Kolkata` in the container, so cron times are Indian market time
- [ ] Log each job to stdout (seen with `docker compose logs scheduler`) and skip a job if the previous run is still going
- [ ] Check SQLite copes with the API and a job writing at once (WAL mode, busy timeout)
- [ ] Remove the Windows Task Scheduler steps from `backend/README.md` and `docs/stock-screener.md` §15 once this works

## Score

- [ ] Value / quality / growth / momentum / risk score with explanations and confidence

## Portfolio

- [ ] Broker CSV upload (Zerodha / Groww / Upstox) per signed-in user
- [ ] Add / Hold / Trim / Exit per holding, concentration and sector checks, new ideas

## Housekeeping

- [ ] Shrink `frontend/public/demo.mp4` (99.5 MB, close to GitHub's 100 MB limit) or move it to Git LFS
- [ ] Delete the unused `frontend/components/ui/tabs.tsx`
