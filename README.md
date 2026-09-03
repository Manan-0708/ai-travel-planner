# 🌍 WanderAI — AI Travel Planner

![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-teal)
![Tests](https://img.shields.io/badge/tests-96%20passing-brightgreen)
![Status](https://img.shields.io/badge/status-live-success)
![License](https://img.shields.io/badge/license-personal%20project-lightgrey)

🚀 **Live Web App:** [wander-ai-india.lovable.app](https://wander-ai-india.lovable.app/)
🔌 **Backend API & Docs:** [ai-travel-planner-backend-w103.onrender.com/docs](https://ai-travel-planner-backend-w103.onrender.com/docs)

An AI-powered itinerary generator for trips within India. Given a starting
city, destination, trip length, budget, and preferences, WanderAI produces
a day-by-day itinerary grounded in real weather, places, and restaurant
data — validated against hallucination before it's ever returned.

---

## ⚡ Highlights

- 🧠 **Grounded generation, not guessing** — every fact comes from real retrieved data; the LLM only narrates it
- 🔍 **Hallucination detection** — hand-built Levenshtein fuzzy-matching validator cross-checks every generated entity against ground truth
- 🗺️ **Hand-coded k-means clustering** for day-wise itinerary grouping, with a real load-balancing fix (a 24/3/3 split bug, corrected to 10/10/10)
- ⚡ **Concurrent external API calls** via `asyncio.gather` — ~1.5s combined retrieval instead of sequential calls
- 🛡️ **Defense-in-depth prompt-injection mitigation** — structural delimiters, heuristic filtering
- 🔁 **Two-tier fault recovery** — exponential-backoff retries, semantic self-correction, and a per-service circuit breaker
- 🔑 **Fail-safe API key authorization** protecting the live endpoint
- ✅ **96 automated tests** (pytest) covering every module independently

---

## 🏗️ System Architecture

Twelve independently-testable backend modules, wired together by an
orchestrator with real `asyncio` concurrency:

```mermaid
flowchart TD
    A["Client Request<br/>POST /trips + API Key"] --> B["Validate & Normalize<br/>Pydantic Schema"]
    B --> C
    subgraph CONC[" Runs concurrently via asyncio.gather — ~1.5s combined "]
        C["Weather<br/>Open-Meteo"]
        D["Places<br/>Google Places + k-means"]
        E["Restaurants<br/>Google Places, dietary filter"]
    end
    C --> F["Budget Calculation<br/>Deterministic, no LLM"]
    D --> F
    E --> F
    F --> G["Prompt Construction<br/>System + User Split"]
    G --> H["LLM Generation<br/>Gemini API, structured JSON"]
    H --> I["Response Validation<br/>Schema + Fuzzy Match"]
    I --> J["Post-Processing<br/>Merge Budget + Flag Issues"]
    J --> K["Response to Client<br/>201 Created"]

    style A fill:#1e293b,stroke:#38bdf8,color:#fff
    style K fill:#1e293b,stroke:#38bdf8,color:#fff
    style B fill:#1e293b,stroke:#a78bfa,color:#fff
    style F fill:#1e293b,stroke:#a78bfa,color:#fff
    style G fill:#1e293b,stroke:#a78bfa,color:#fff
    style I fill:#1e293b,stroke:#a78bfa,color:#fff
    style J fill:#1e293b,stroke:#a78bfa,color:#fff
    style C fill:#1e293b,stroke:#2dd4bf,color:#fff
    style D fill:#1e293b,stroke:#2dd4bf,color:#fff
    style E fill:#1e293b,stroke:#2dd4bf,color:#fff
    style H fill:#1e293b,stroke:#2dd4bf,color:#fff
```

**Module breakdown:**

1. **Input Validation** — Pydantic schema, rejects malformed requests before any external call runs
2. **Preference Extraction** — normalizes raw input into a structured profile
3. **Weather Retrieval** — Open-Meteo, with a curated-city fast path to avoid a real geocoding ambiguity bug
4. **Places Retrieval** — Google Places API, with a hand-coded k-means clustering algorithm for day-grouping
5. **Restaurant Retrieval** — Google Places API, dietary preference as a hard filter
6. **Budget Analysis** — deterministic cost computation, never left to the LLM
7. **Prompt Construction** — system/user prompt split, prompt-injection defenses
8. **LLM Orchestration** — Gemini API, structured JSON output, two-tier retry (transport + semantic self-correction)
9. **Response Validation** — schema check + hand-rolled fuzzy hallucination detection
10. **Post-Processing** — merges authoritative budget data, reconciles flagged hallucinations
11. **Caching & Persistence** — cache-aside pattern, request idempotency
12. **Observability** — structured JSON logs with request-level trace ID propagation

---

## 🔍 Hallucination Detection Pipeline

Why this isn't "just a ChatGPT wrapper": every named place in the LLM's
output is cross-checked against what was actually retrieved, using fuzzy
string matching to tolerate paraphrasing while still catching fabrication.

```mermaid
flowchart TD
    A["LLM-Generated Itinerary"] --> B["Schema Validation<br/>Pydantic"]
    B -->|Invalid| C["Reject — 502 Error"]
    B -->|Valid| D["Extract Named Entities<br/>Places & Restaurants"]
    D --> E["Fuzzy Match vs.<br/>Retrieved Ground Truth<br/>Levenshtein distance"]
    E -->|Similarity ≥ 0.65| F["Verified"]
    E -->|No Match Found| G["Flagged as Hallucinated"]
    G --> H{"Required field?"}
    H -->|"No — e.g. Hidden Gem"| I["Dropped from Response"]
    H -->|"Yes — e.g. Day Activity"| J["Kept + content_warning Added"]
    F --> K["Final Validated Response"]
    I --> K
    J --> K

    style A fill:#1e293b,stroke:#38bdf8,color:#fff
    style K fill:#1e293b,stroke:#38bdf8,color:#fff
    style F fill:#1e293b,stroke:#4ade80,color:#fff
    style G fill:#1e293b,stroke:#f87171,color:#fff
    style C fill:#1e293b,stroke:#f87171,color:#fff
    style I fill:#1e293b,stroke:#fbbf24,color:#fff
    style J fill:#1e293b,stroke:#fbbf24,color:#fff
```

*Note: this reflects one genuine live-verified run plus a deliberately
corrupted control case, not a large-scale statistical study.*

---

## ⏱️ Performance Snapshot — Where Does the Time Go?

From a real, measured end-to-end request (trace-ID logged), total time
was **~5.8 seconds**. Here's the actual breakdown — not an estimate:

```mermaid
pie showData
    title Real request latency breakdown (~5.8s, single measured run)
    "LLM Generation (Gemini)" : 4125
    "Concurrent Retrieval (Weather + Places + Restaurants)" : 1547
    "Response Validation (fuzzy match)" : 78
    "Prompt Construction" : 16
```

The LLM call itself dominates — everything else in the pipeline
(validation, retrieval, budget, prompt building, hallucination checking)
adds up to well under a second combined. This is exactly why the
concurrency work on Weather/Places/Restaurants mattered: it's the one
place in the pipeline where sequential-vs-parallel actually made a
measurable difference.

*Note: this is one real, logged run — not an average across many
requests.*

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| HTTP | httpx (async) |
| Templating | Jinja2 (LLM prompts) |
| LLM | Google Gemini |
| Data Sources | Google Places API (New), Open-Meteo |
| Testing | pytest, pytest-asyncio (96 tests) |
| Deployment | Render (backend), Lovable (frontend) |

---

## 🚀 Setup

```bash
git clone <this-repo-url>
cd <repo-folder>

python -m venv venv
source venv/Scripts/activate   # Windows Git Bash
# or: source venv/bin/activate  # macOS/Linux

pip install -r requirements.txt
cp .env.example .env
```

Then fill in `.env` with your own values:

| Variable | Where to get it |
|---|---|
| `GOOGLE_PLACES_API_KEY` | [Google Cloud Console](https://console.cloud.google.com/) → enable "Places API (New)" |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/) — a **different** key from Places |
| `BACKEND_API_KEY` | Any long random string you generate yourself |

## ▶️ Running Locally

```bash
uvicorn backend.api.main:app --reload
```

Visit `http://127.0.0.1:8000/docs` for interactive, auto-generated API docs.

**Every request to `/trips` requires an `X-API-Key` header** matching your `BACKEND_API_KEY`.

```bash
curl -X POST http://127.0.0.1:8000/trips \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your BACKEND_API_KEY value>" \
  -d '{
    "starting_city": "Delhi",
    "destination": "Manali",
    "num_days": 5,
    "budget": 25000,
    "travel_style": "backpacker",
    "interests": ["trekking", "nature"],
    "dietary_preference": "vegetarian",
    "hotel_preference": "budget_hotel",
    "preferred_transport": "bus"
  }'
```

## 🧪 Testing

```bash
python -m pytest tests/unit/ -v
```

Expected: `96 passed`.

## 📡 API Reference

| Endpoint | Auth required | Description |
|---|---|---|
| `GET /health` | No | Health check |
| `POST /trips` | Yes | Generate a new itinerary |
| `GET /trips/{trip_id}` | Yes | Retrieve a previously generated itinerary |

## 📌 Project Status

**Fully complete and live end-to-end.**

- Backend: 12-stage AI itinerary-generation pipeline, 96 automated tests passing, deployed on Render
- Frontend: React app built with Lovable, connected to the live backend via a shared API key
- Live demo: [wander-ai-india.lovable.app](https://wander-ai-india.lovable.app/)

> ⚠️ Runs on Render's free tier — the first request after inactivity may take 30-60 seconds while the service wakes up.

## 📄 License

Personal portfolio project.
