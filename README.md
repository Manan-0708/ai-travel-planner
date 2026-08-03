# WanderAI — AI Travel Planner

🚀 **Live Web App:** [https://wander-ai-india.lovable.app/](https://wander-ai-india.lovable.app/)  
🔌 **Backend API & Docs:** [https://ai-travel-planner-backend-w103.onrender.com/docs](https://ai-travel-planner-backend-w103.onrender.com/docs)

An AI-powered itinerary generator for trips within India. Given a starting
city, destination, trip length, budget, and preferences, WanderAI produces
a day-by-day itinerary grounded in real weather, places, and restaurant
data — validated against hallucination before it's ever returned.

## Why this isn't "just a ChatGPT wrapper"

Every fact in the final itinerary — weather, points of interest,
restaurants, budget — comes from real, retrieved data, not the LLM's
imagination. The LLM's only job is to organize and narrate that data. A
dedicated validation layer cross-checks every named place in the LLM's
output against what was actually retrieved, using hand-built fuzzy string
matching (Levenshtein distance) to tolerate paraphrasing while still
catching fabrication.

## Architecture

Twelve independently-testable backend modules, wired together by an
orchestrator with real asyncio concurrency:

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

All three external retrieval calls (Weather, Places, Restaurants) run
**concurrently** via asyncio.gather — verified in a real run to complete
in ~1.5 seconds combined, rather than paying the latency cost of all
three sequentially.

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2
- **HTTP:** httpx (async)
- **Templating:** Jinja2 (LLM prompts)
- **LLM:** Google Gemini
- **Data sources:** Google Places API (New), Open-Meteo (weather + geocoding)
- **Testing:** pytest, pytest-asyncio (96 automated tests)

## Setup

\`\`\`bash
git clone <this-repo-url>
cd <repo-folder>

python -m venv venv
source venv/Scripts/activate   # Windows Git Bash
# or: source venv/bin/activate  # macOS/Linux

pip install -r requirements.txt

cp .env.example .env
\`\`\`

Then fill in .env with your own values:

- `GOOGLE_PLACES_API_KEY` — from Google Cloud Console, after enabling "Places API (New)"
- `GEMINI_API_KEY` — from Google AI Studio (a **different** key from the Places one, even though both are Google)
- `BACKEND_API_KEY` — any long random string you make up yourself; protects the API from unauthenticated public traffic

## Running Locally

\`\`\`bash
uvicorn backend.api.main:app --reload
\`\`\`

Visit http://127.0.0.1:8000/docs for interactive, auto-generated API
documentation (built directly from the project's Pydantic models).

**Every request to /trips requires an X-API-Key header** matching
your BACKEND_API_KEY value.

Example request:

\`\`\`bash
curl -X POST http://127.0.0.1:8000/trips \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: <your BACKEND_API_KEY value>" \\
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
\`\`\`

## Testing

\`\`\`bash
python -m pytest tests/unit/ -v
\`\`\`

Expected: `96 passed`.

## API Reference

| Endpoint | Auth required | Description |
|---|---|---|
| GET /health | No | Health check |
| POST /trips | Yes | Generate a new itinerary |
| GET /trips/{trip_id} | Yes | Retrieve a previously generated itinerary |

## Project Status

Fully complete and live end-to-end.

- Backend: 12-stage AI itinerary-generation pipeline, 96 automated
  tests passing, deployed on Render.
- Frontend: React app built with Lovable, connected to the live
  backend via a shared API key.
- Live demo: https://wander-ai-india.lovable.app/
- Backend API: https://ai-travel-planner-backend-w103.onrender.com
  (see /docs for interactive API documentation)

Note: the backend runs on Render's free tier, so the first request
after a period of inactivity may take 30-60 seconds while the service
wakes up.

## License

Personal portfolio project.
