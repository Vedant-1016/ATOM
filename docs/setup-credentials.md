# Free Open-Source Models & Free Cloud Credentials Setup

ATOM works out of the box in **mock-first dev mode** with zero API keys or cloud accounts. When you are ready to enable live models, embeddings, cloud storage, or Gmail, use the free tiers below.

## 1. Free & Open-Source LLM Options

ATOM uses a single OpenAI-compatible client (`app/integrations/llm/openai_compat_client.py`), so switching providers requires only changing `.env`.

### Option A — Local via Ollama (100% Free, Private, Unlimited)
1. Install Ollama: https://ollama.com
2. Pull a strong open-weight model + a fast light model:
   ```bash
   ollama pull qwen2.5:14b      # primary reasoning (or qwen3:14b / gemma3:12b)
   ollama pull qwen2.5:3b       # lightweight extraction/classification
   ollama pull nomic-embed-text # 768-dim open-source embeddings
   ```
3. Set in `.env`:
   ```env
   LLM_MODE=openai_compat
   LLM_BASE_URL=http://localhost:11434/v1
   LLM_API_KEY=ollama
   LLM_MODEL_PRIMARY=qwen2.5:14b
   LLM_MODEL_LIGHT=qwen2.5:3b
   EMBEDDING_MODE=ollama
   EMBEDDING_MODEL=nomic-embed-text
   ```

### Option B — Free Cloud Open-Weight APIs (No Local GPU Needed)
- **Groq (Free Tier):** Create a free key at https://console.groq.com, set `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_API_KEY=<key>`, `LLM_MODEL_PRIMARY=llama-3.3-70b-versatile`.
- **OpenRouter (Free Models):** Create a key at https://openrouter.ai, set `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_MODEL_PRIMARY=meta-llama/llama-3.3-70b-instruct:free`.

## 2. Free Cloud File Storage — Cloudflare R2

Cloudflare R2 offers a permanent free tier (**10 GB storage, 1M Class A ops/mo, 10M Class B ops/mo, $0 egress**) and speaks the S3 API natively.

1. Sign in to Cloudflare Dashboard → **R2 Object Storage**.
2. Create a private bucket (e.g., `atom-resumes`).
3. Under **Manage R2 API Tokens**, create an API token scoped to **Object Read & Write** for only that bucket.
4. Copy the Account Endpoint (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`), Access Key ID, and Secret Access Key into `.env`:
   ```env
   STORAGE_BACKEND=s3
   S3_ENDPOINT_URL=https://<ACCOUNT_ID>.r2.cloudflarestorage.com
   S3_REGION=auto
   S3_BUCKET_NAME=atom-resumes
   S3_ACCESS_KEY_ID=<key_id>
   S3_SECRET_ACCESS_KEY=<secret_key>
   ```

For local Docker Compose dev, `minio` is included as a free open-source S3-compatible mirror.

## 3. Gmail OAuth 2.0 (Needed in Phase 5)

Never store your Gmail password.
1. Create a Google Cloud Project → enable **Gmail API**.
2. Configure OAuth Consent Screen (External / Testing; add your test Gmail account).
3. Create an OAuth 2.0 Client ID (Web application) with redirect URI `http://localhost:8000/api/v1/settings/gmail/callback`.
4. Add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GMAIL_TEST_ACCOUNT` to `.env`.
5. Use `GMAIL_MODE=sandbox` with a **test account** first; keep `GMAIL_MODE=mock` during automated testing.
