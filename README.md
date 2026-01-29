# LeadCleaner AI - Backend

Backend service for LeadCleaner AI - a CSV lead processing pipeline that classifies leads as GOOD / RISKY / TRASH.

## Tech Stack

- **FastAPI** - Async API server
- **MongoDB** - Primary data store (Motor async, PyMongo sync)
- **Redis** - Celery broker and result backend
- **Celery** - Distributed task queue for processing
- **OpenAI** - GPT-4o-mini for lead classification
- **NeverBounce** - Email verification

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.11+ (for local development)

### Setup

1. Clone the repository and navigate to the project:
   ```bash
   cd BE_ENRICH
   ```

2. Copy environment file:
   ```bash
   cp .env.example .env
   ```

3. Edit `.env` and add your API keys:
   - `OPENAI_API_KEY` - Required for AI classification
   - `NEVERBOUNCE_API_KEY` - Required for email verification

4. Start services with Docker Compose:
   ```bash
   docker-compose up -d
   ```

5. API will be available at: http://localhost:8000
   - API docs: http://localhost:8000/docs (development only)

## Local Development

1. Create virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/Mac
   # or
   .\venv\Scripts\activate  # Windows
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Start MongoDB and Redis (via Docker):
   ```bash
   docker-compose up -d mongo redis
   ```

4. Start API server:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. Start Celery worker (in separate terminal):
   ```bash
   celery -A workers.celery_app worker --loglevel=info --concurrency=4
   ```

## API Endpoints

### Health
- `GET /` - Root health check
- `GET /health` - Detailed health status

### Users
- `POST /api/users/` - Create new API user
- `GET /api/users/me` - Get current user info

### Jobs
- `POST /api/jobs/` - Upload CSV and create job
- `GET /api/jobs/{id}/preview` - Preview CSV columns
- `POST /api/jobs/{id}/mapping` - Set column mapping
- `POST /api/jobs/{id}/start` - Start processing
- `GET /api/jobs/` - List jobs
- `GET /api/jobs/{id}` - Get job details
- `POST /api/jobs/{id}/cancel` - Cancel job

### Results
- `GET /api/results/{job_id}/leads` - Get processed leads
- `GET /api/results/{job_id}/leads/{lead_id}` - Get lead details
- `GET /api/results/{job_id}/summary` - Get job summary

### Exports
- `POST /api/exports/{job_id}` - Request export
- `GET /api/exports/{job_id}` - List exports
- `GET /api/exports/{job_id}/{export_id}` - Get export status
- `GET /api/exports/{job_id}/{export_id}/download` - Download export

## Authentication

All API endpoints (except health) require an API key header:

```
X-API-Key: your_api_key_here
```

Create a user to get an API key:
```bash
curl -X POST http://localhost:8000/api/users/ \
  -H "Content-Type: application/json" \
  -d '{"name": "Test User", "email": "test@example.com"}'
```

## Processing Pipeline

1. **Upload CSV** - User uploads CSV file with leads
2. **Preview & Map** - User maps CSV columns to fields
3. **Start Job** - Job is queued for processing
4. **Batch Processing** - Leads split into batches (default 300)
5. **Per Lead:**
   - Email precheck (syntax, MX, role/disposable)
   - NeverBounce verification
   - Web fetch (company website)
   - AI classification (decision maker, company reality)
   - AI enrichment
   - Scoring
6. **Finalize** - Aggregate results
7. **Export** - Download CSV with results

## Lead Labels

- **GOOD** (score >= 70) - High quality lead
- **RISKY** (score >= 40) - Needs review
- **TRASH** (score < 40) - Invalid/low quality

## Scoring Breakdown

| Component | Weight |
|-----------|--------|
| Email Deliverability | 40% |
| Decision Maker | 30% |
| Company Reality | 20% |
| Enrichment Data | 10% |

Penalties applied for:
- Invalid email (-40)
- Disposable email (-30)
- Role email (-10)
- Catchall email (-10)
- Site down (-15)
- Parked domain (-15)
- Thin content (-15)
- Suspicious keywords (-15)
- Low DM confidence (-10)

## Project Structure

```
BE_ENRICH/
├── app/
│   ├── main.py          # FastAPI app
│   ├── config.py        # Settings
│   ├── dependencies.py  # DI providers
│   ├── exceptions.py    # Custom exceptions
│   └── routers/         # API endpoints
├── db/
│   ├── mongo.py         # MongoDB client
│   └── repositories/    # Data access layer
├── models/
│   ├── enums.py         # Status enums
│   ├── lead_types.py    # Pydantic models
│   └── ...
├── services/
│   ├── csv_reader.py    # CSV parsing
│   ├── email_hygiene.py # Email verification
│   ├── web_fetch.py     # Web scraping
│   ├── scoring.py       # Lead scoring
│   ├── storage/         # File storage
│   └── ai_agents/       # GPT agents
├── workers/
│   ├── celery_app.py    # Celery config
│   ├── process_job.py   # Job orchestration
│   ├── process_batch.py # Batch processing
│   ├── finalize_job.py  # Job completion
│   └── generate_export.py # CSV export
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

## License

Proprietary - All rights reserved
