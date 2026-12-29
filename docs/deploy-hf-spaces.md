# Deploying ATOM Backend on Hugging Face Spaces (Free, No Card)

Hugging Face Spaces gives **2 vCPU / 16 GB RAM** free with no credit card required.

## 1. Create the Space
1. Go to **https://huggingface.co/new-space**.
2. Set:
   - **Space name:** `atom-backend`
   - **SDK:** **Docker** → **Blank**
   - **Visibility:** Public *(API still requires login + JWT + CORS)*
   - **Hardware:** CPU basic (Free)
3. Click **Create Space**.

## 2. Add Secrets & Variables in the Space
Open your Space → **Settings → Variables and secrets**:

**Secrets (encrypted):**
- `DATABASE_URL` = your Neon PostgreSQL URL (rotate after initial setup!)
- `LLM_API_KEY` = your Groq API key (rotate after initial setup!)
- `SECRET_KEY` = random string (copy from your local `.env` or generate new)
- `ENCRYPTION_KEY` = Fernet key (copy from your local `.env` and save in password manager!)
- `OWNER_PASSWORD` = pick a strong new password
- *(Optional when storage ready)* `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`

**Variables (non-secret):**
- `APP_ENV` = `production`
- `DEBUG` = `false`
- `AUTO_CREATE_TABLES` = `false`
- `COOKIE_SECURE` = `true`
- `OWNER_EMAIL` = `vedant@local.atom`
- `LLM_MODE` = `openai_compat`
- `LLM_BASE_URL` = `https://api.groq.com/openai/v1`
- `LLM_MODEL_PRIMARY` = `openai/gpt-oss-120b`
- `LLM_MODEL_LIGHT` = `openai/gpt-oss-20b`
- `EMBEDDING_MODE` = `mock`
- `STORAGE_BACKEND` = `local` *(switch to `s3` once Supabase Storage or Cloudflare R2 is configured for persistent PDFs)*
- `STORAGE_LOCAL_PATH` = `/app/data/storage`
- `GMAIL_MODE` = `mock`
- `BROWSER_SUBMIT_MODE` = `dry_run`
- `DISCOVERY_MODE` = `fixtures`
- `FRONTEND_ORIGIN` = `https://<your-vercel-url>` *(update after Step 4)*
- `CORS_ORIGINS` = `https://<your-vercel-url>` *(update after Step 4)*

## 3. Push the Backend Code to the Space
Run these commands from your terminal (replace `<HF_USERNAME>` with your Hugging Face username):

```bash
git clone https://huggingface.co/spaces/<HF_USERNAME>/atom-backend /Users/vedant_shah/ATOM/runtime/hf-space
cp -r /Users/vedant_shah/ATOM/backend/app /Users/vedant_shah/ATOM/runtime/hf-space/
cp -r /Users/vedant_shah/ATOM/backend/alembic /Users/vedant_shah/ATOM/runtime/hf-space/
cp /Users/vedant_shah/ATOM/backend/alembic.ini /Users/vedant_shah/ATOM/runtime/hf-space/
cp /Users/vedant_shah/ATOM/backend/pyproject.toml /Users/vedant_shah/ATOM/runtime/hf-space/
cp /Users/vedant_shah/ATOM/backend/Dockerfile.hf /Users/vedant_shah/ATOM/runtime/hf-space/Dockerfile
cd /Users/vedant_shah/ATOM/runtime/hf-space
git add -A
git commit -m "deploy: ATOM backend"
git push
```

Wait ~2–3 minutes for the Space status to show **Running**. Your backend URL will be:
`https://<HF_USERNAME>-atom-backend.hf.space`

Verify it by opening:
`https://<HF_USERNAME>-atom-backend.hf.space/api/v1/health/ready`

## 4. Deploy Frontend on Vercel
1. Go to **https://vercel.com** → **Add New → Project** → import `Vedant-1016/ATOM`.
2. **Root Directory:** `frontend`
3. **Environment Variable:**
   `NEXT_PUBLIC_API_BASE_URL=https://<HF_USERNAME>-atom-backend.hf.space/api/v1`
4. Deploy and copy your Vercel URL (`https://<your-app>.vercel.app`).
5. Update `FRONTEND_ORIGIN` and `CORS_ORIGINS` on your Hugging Face Space to that Vercel URL (Space restarts automatically).
