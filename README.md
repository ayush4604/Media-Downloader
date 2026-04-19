# LinkHarbor

LinkHarbor is a FastAPI + PostgreSQL web app for turning shared media links into downloadable formats with a preview-first UI.

## What this MVP includes

- FastAPI backend with modular provider architecture
- PostgreSQL-ready SQLAlchemy models for jobs and media formats
- Direct file URL support for video, audio, image, and file links
- yt-dlp provider hook for richer supported sources
- Responsive frontend served by FastAPI
- Recent-job history powered by the database

## Important note

Some websites change often and may restrict downloading through their terms or technical protections. Use this app only for content you have the right to download.

## Project structure

```text
app/
  api/routes/        FastAPI routes
  core/              settings + database helpers
  db/                SQLAlchemy models
  providers/         direct URL and yt-dlp providers
  schemas/           request/response models
  services/          business logic
  static/            CSS and JS
  templates/         Jinja HTML template
```

## Run locally

1. Create a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Start PostgreSQL:

   ```powershell
   docker compose up -d postgres
   ```

4. Copy environment variables:

   ```powershell
   Copy-Item .env.example .env
   ```

5. Run the app:

   ```powershell
   uvicorn app.main:app --reload
   ```

6. Open the site:

   http://localhost:8000

## API routes

- GET / renders the frontend
- POST /api/v1/media/analyze analyzes a link and stores the result
- GET /api/v1/media/jobs lists recent jobs
- GET /api/v1/media/jobs/{job_id} gets a single analyzed job
- GET /api/v1/media/jobs/{job_id}/download/{format_id}?mode=direct|proxy|auto downloads with selected speed mode
- GET /api/v1/health shows basic app health

## Speed tuning for deployment

- Prefer `mode=direct` for maximum speed (`Turbo Download (Fastest)` in UI).
- Use `mode=proxy` only when a source URL needs forced attachment behavior.
- Deploy in a region close to your users and the source CDN.
- Run multiple workers in production:

  ```powershell
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
  ```

- Keep links fresh by re-analyzing before download; many platforms issue short-lived URLs.

## YouTube cloud bot-check fix

If YouTube returns `Sign in to confirm you're not a bot` on cloud deployment, configure yt-dlp cookies.

1. Export a Netscape `cookies.txt` file from a signed-in browser session.
2. Store the file in your deployment filesystem path (example: `/etc/secrets/youtube_cookies.txt`).
3. Set:

   ```env
   YTDLP_COOKIES_PATH=/etc/secrets/youtube_cookies.txt
   ```

4. Redeploy and retry analyze.

For Render, use Secret Files for the cookies file and point `YTDLP_COOKIES_PATH` to that mounted path.
