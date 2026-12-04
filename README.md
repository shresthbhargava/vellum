# Vellum

Turn a startup idea, PDF or screenshot into a Business Requirements Document (BRD), with idea validation, a competitor overview and a second-pass quality review.

## How it works

A request runs through five steps and streams progress to the browser with Server-Sent Events:

| Step | What it does |
|---|---|
| Input | Accepts text, or extracts it from a PDF or image |
| Extraction | Produces a structured summary: name, domain, users, features, problem |
| Enrichment | Scores the idea and lists likely competitors |
| BRD | Writes the requirements document |
| Quality | A second model call scores each section and gives feedback |

**Limits:** competitor and market information comes from the model's own knowledge, not live research. Scores are model opinions, useful as feedback but not verification. Scanned PDFs without a text layer are rejected.

### Vellum Score

A weighted average from 0 to 100, normalised by the weights that apply:

| Signal | Relative weight |
|---|---|
| Average per-section review score | 35 |
| Overall review score | 30 |
| Idea validation score | 20 |
| Content depth | 20 |
| Extraction confidence | 15 |

Missing signals count as a neutral 50 with a reduced weight.

## Architecture

```
Browser -> Next.js (Netlify) -> Neon Auth (via same-origin /api/auth proxy)
Browser -> FastAPI (Render)  -> Groq (models)
                             -> Neon Postgres (reports)
```

- **Auth:** the browser gets a short-lived JWT from Neon Auth. The API verifies its EdDSA signature against Neon's public keys, plus issuer, audience, expiry and role.
- **Ownership:** a report can only be read or exported by the user who created it.
- **Rate limit:** endpoints that spend model quota allow 10 requests per user per minute (in memory, per server process).
- **Models:** `openai/gpt-oss-20b` and `openai/gpt-oss-120b`, each the other's fallback in the default setup; `qwen/qwen3.8-27b` for images. All are configurable.
- **Storage:** nested report data is kept in JSON columns, as it is read and written as a whole.

## Tech stack

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS, `@neon/auth`
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic, PyJWT, pypdf
- **Services:** Neon (Postgres and Auth), Groq

## Getting started

You need Node.js 22+, Python 3.12, a [Groq API key](https://console.groq.com/keys) and a [Neon](https://neon.com) project with Auth enabled.

Copy `ai-service/.env.example` to `ai-service/.env` and `frontend/.env.example` to `frontend/.env.local`, then fill them in.

```bash
# Backend
cd ai-service
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8500

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

### Tests

```bash
cd ai-service
pip install -r requirements-dev.txt
pytest
```

The tests replace the model with a fake and use a local signing key, so they need no accounts.

## API

All `/api` endpoints require `Authorization: Bearer <Neon Auth JWT>`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/stream` | Generate a report, streaming progress |
| POST | `/api/generate` | Generate a report without streaming |
| GET | `/api/results/{session_id}` | Full report |
| GET | `/api/sessions` | Your recent reports |
| GET | `/api/export/pdf/{session_id}` | Download as PDF |
| POST | `/api/validation/validate` | Validate an idea |
| POST | `/api/generate-names` | Suggest names |

## Deployment

1. **Backend (Render):** root directory `ai-service`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set `GROQ_API_KEY`, `DATABASE_URL`, `NEON_AUTH_BASE_URL` and `CORS_ORIGINS`.
2. **Frontend (Netlify):** `netlify.toml` holds the build settings. Set `NEON_AUTH_BASE_URL`, `NEON_AUTH_COOKIE_SECRET` and `NEXT_PUBLIC_API_URL`.
3. **Neon:** add the frontend's URL as a trusted domain, and configure your own OAuth credentials for production.

## Roadmap

- Evaluation suite that measures report quality across models and prompts
- Schema-enforced model output
- Competitor research grounded in live sources, with citations
- Refine individual sections with feedback
