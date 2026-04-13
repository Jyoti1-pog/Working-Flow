<<<<<<< HEAD
# AdPersonalize — Troopod AI PM Assignment

AI pipeline that takes an ad creative + landing page URL and generates a CRO-personalized version of the landing page.

## Architecture

```
Next.js App (port 3000)
  ├── /api/analyze-ad    → Gemini 2.0 Flash Vision
  ├── /api/scrape-page   → Playwright Service → Python Extractor → Supabase
  └── /api/generate      → Gemini 3-part chained prompt → cheerio patch → Supabase

Playwright Service (port 4000) — Node.js + Playwright
Python Service (port 5000)     — FastAPI + BeautifulSoup
Supabase                       — Postgres + Storage + Realtime
```

## Prerequisites

- Node.js 18+
- Python 3.11+
- A Gemini API Key → https://aistudio.google.com/
- A Supabase project → https://supabase.com/

## Setup

### 1. Supabase
1. Create a new Supabase project
2. Go to SQL Editor and run the contents of `supabase-schema.sql`
3. Go to Storage → create two buckets: `screenshots` (public) and `ad-images` (public)
4. Go to Project Settings → API → copy your URL, anon key, and service role key

### 2. Next.js App
```bash
cd nextjs-app
# Fill in .env.local with your keys
cp .env.local .env.local  # edit the values inside
npm install
npm run dev
```

### 3. Playwright Service (optional but recommended)
```bash
cd playwright-service
npm install
npx playwright install chromium
npm start
```

### 4. Python Service (optional but recommended)
```bash
cd python-service
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 5000 --reload
```

> **Note:** Both microservices have graceful fallbacks in the Next.js API routes.
> If they're not running, the scraper falls back to a direct HTTP fetch + regex extraction.

## Environment Variables (`nextjs-app/.env.local`)

```env
GEMINI_API_KEY=your_gemini_api_key
NEXT_PUBLIC_SUPABASE_URL=your_supabase_url
NEXT_PUBLIC_SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key
PLAYWRIGHT_SERVICE_URL=http://localhost:4000
PYTHON_SERVICE_URL=http://localhost:5000
```

## How It Works

1. **Ad Analysis** — Gemini Vision reads your ad creative and extracts headline, CTA, tone, offer, colors, value proposition
2. **Page Scrape** — Playwright renders the landing page fully (JS-executed), takes a screenshot; BeautifulSoup extracts headings, CTAs, hero copy with CSS selectors
3. **Personalization** — Two chained Gemini prompts: first identify which page elements need changing, then generate a surgical CSS-selector → innerHTML patch
4. **Patch & Preview** — cheerio applies the patch to the original HTML; a DOM diff check rolls back if >40% of elements change; result shown in a side-by-side iframe diff viewer

## Guardrails

| Risk | Guardrail |
|---|---|
| Malformed Gemini JSON | Retry + regex JSON extraction |
| Broken UI | DOM diff rollback if >40% change |
| Hallucinations | Retry with stricter prompt on attempt 2 |
| Output variance | `temperature: 0.2` + deterministic seed from jobId |

## Deployment

- **Next.js** → Vercel (`npm run build`)
- **Playwright Service** → Railway / Render / any Node host
- **Python Service** → Railway / Render / any Python host
- **Supabase** → hosted (no deploy needed)
=======
# Working-Flow
>>>>>>> d6d0ee517becf3df6c708979a3dfe02be6a3b3e5
