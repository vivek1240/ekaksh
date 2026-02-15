# Ekaksh V4 — AI-Powered Document Verification & Recommendation System

Author: Vivek Singh
Version: 4.0
Last updated: February 2026

---

## 1. What It Does

Ekaksh verifies sets of documents submitted for Indian property transfer applications. Given an application's documents (PDFs/images of Sale Deeds, Aadhaar Cards, PAN Cards, 7/12 Extracts, etc.), it:

1. **Parses** each document using a pluggable VLM/OCR parser.
2. **Classifies** document types automatically (with pattern-based safety nets).
3. **Validates** against category-specific rules (YAML-driven, no code changes needed).
4. **Scores** completeness, accuracy, consistency, validity, and system confidence.
5. **Generates actionable recommendations** with priority, fix instructions, and difficulty.
6. **Decides**: `PASS`, `NEEDS_CORRECTION`, `REJECT`, or `MANUAL_REVIEW`.

Output is a structured JSON verification result served via FastAPI.

---

## 2. Architecture

```
Documents (PDF / Images)
    --> Pluggable Parser (VLM via LiteLLM | LlamaParse | Tesseract | Hybrid)
    --> Classifier (type detection + pattern safety net)
    --> Validator (rules from YAML config)
    --> Scorer (weighted: completeness, accuracy, consistency, validity)
    --> Recommender (structured, prioritized, actionable)
    --> VerificationResult JSON
```

### Pipeline Flow

```
POST /api/v1/applications/verify
  --> ApplicationPipeline.run(app)
        |-- For each document:
        |     parse --> classify --> track usage
        |-- Aggregate metadata across docs
        |-- Evaluate rules (from category YAML)
        |-- Compute scores (weighted linear combination)
        |-- Make decision (threshold + critical-rule override)
        |-- Generate recommendations
        |-- Return VerificationResult
```

### Key Design Decisions

- **Pluggable parsers**: Strategy Pattern with Python Protocol. Swap VLM/OCR via `.env` config, no code changes.
- **YAML-driven rules**: Add new application categories by dropping a YAML file. No code changes needed.
- **LiteLLM for provider abstraction**: Switch between Groq, OpenAI, Anthropic by changing model prefix in config.
- **Composition over inheritance**: Pipeline uses injected components, not mixin inheritance (V3 pattern retired).

---

## 3. Project Structure

```
ekaksh/
├── v4/
│   ├── main.py                      # FastAPI entrypoint
│   ├── api/
│   │   ├── routes.py                # All API endpoints
│   │   ├── schemas.py               # Request/response Pydantic models
│   │   └── dependencies.py          # Shared dependencies
│   ├── config/
│   │   ├── settings.py              # Global settings (env vars)
│   │   ├── models.py                # LiteLLM model registry
│   │   ├── parser_config.py         # Parser selection config
│   │   └── categories/
│   │       └── property_transfer.yaml
│   ├── core/
│   │   ├── pipeline.py              # Per-application pipeline
│   │   ├── orchestrator.py          # Batch processing (async, rate-limited)
│   │   ├── classifier.py            # Document type classification
│   │   ├── validator.py             # Rule evaluation + decision logic
│   │   ├── scorer.py                # Score computation with reasoning
│   │   ├── recommender.py           # Recommendation generation
│   │   └── parsers/
│   │       ├── base.py              # DocumentParser Protocol + ParsedDocument
│   │       ├── vlm_parser.py        # VLM via LiteLLM (default)
│   │       ├── llamaparse_parser.py # LlamaParse adapter
│   │       ├── tesseract_parser.py  # Tesseract OCR adapter
│   │       ├── docling_parser.py    # IBM Docling adapter
│   │       └── hybrid_parser.py     # Cheap-then-expensive router
│   ├── models/
│   │   ├── enums.py                 # DecisionStatus, DocumentType, etc.
│   │   ├── domain.py                # ApplicationRequest, DocumentInput, etc.
│   │   ├── verification.py          # VerificationResult, ScoreDetail, Recommendation
│   │   └── tracking.py              # UsageRecord, ApplicationUsageSummary
│   ├── services/
│   │   ├── litellm_service.py       # LiteLLM wrapper
│   │   ├── category_service.py      # YAML config loader
│   │   └── tracking_service.py      # Cost/token/latency tracking
│   ├── storage/
│   │   ├── repository.py            # In-memory + JSON persistence
│   │   └── dead_letter.py           # Failed batch items
│   ├── utils/
│   │   ├── file_utils.py            # File type detection, image conversion
│   │   ├── text_utils.py            # Name similarity, normalization (ported from V3)
│   │   └── retry.py                 # Token bucket rate limiter
│   ├── smoke_test.py                # Quick pipeline validation script
│   └── streamlit_client.py          # Optional thin UI client
├── Dockerfile
├── Procfile
├── railway.toml
├── requirements.txt
└── test_demo/                       # Test case folders (retained from V3)
```

---

## 4. Installation & Setup

### Prerequisites

- Python 3.11+
- Conda environment: `ekaksh`
- At least one API key: OpenAI or Groq
- Optional: `poppler-utils` (for `pdf2image` PDF rendering)

### Install

```bash
conda activate ekaksh
pip install -r requirements.txt
```

### Environment Variables

Create `.env` in project root (see `.env.example`):

```env
# Required — at least one provider key
OPENAI_API_KEY=your_openai_key
GROQ_API_KEY=your_groq_key               # optional if using OpenAI

# Optional — LlamaParse adapter
LLAMA_CLOUD_API_KEY=your_llama_key

# Parser selection
PARSER_PARSER_TYPE=vlm                    # vlm | llamaparse | tesseract | hybrid
PARSER_VLM_MODEL=openai/gpt-4o-2024-08-06
PARSER_VLM_FALLBACK_MODEL=openai/gpt-4o-mini
```

---

## 5. Running

### Start API Server

```bash
conda activate ekaksh
uvicorn v4.main:app --host 0.0.0.0 --port 8000
```

### Health Check

```
GET /health
→ {"status": "ok", "service": "ekaksh-v4", "version": "4.0.0"}
```

### Smoke Test (no server needed)

```bash
conda activate ekaksh
python -m v4.smoke_test
```

---

## 6. API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/applications/verify` | Verify a single application (sync) |
| `POST` | `/api/v1/applications/batch` | Submit batch (async, returns `batch_id`) |
| `GET` | `/api/v1/batches/{batch_id}` | Poll batch status |
| `GET` | `/api/v1/applications/{id}/result` | Get stored verification result |
| `GET` | `/api/v1/applications/{id}/usage` | Get cost/token usage summary |
| `GET` | `/api/v1/categories` | List available categories |
| `GET` | `/api/v1/categories/{id}/rules` | Get rules for a category |
| `GET` | `/health` | Health check |

### How to experiment

1. **Swagger UI (easiest)**  
   Start the server, then open in a browser:
   - **http://127.0.0.1:8000/docs**  
   Use "Try it out" on `POST /api/v1/applications/verify` or `POST /api/v1/applications/batch`, edit the JSON body, and execute. For `data` in each document, use base64-encoded file bytes (see below).

2. **Single verify with PowerShell**  
   Encode a PDF and call the API (replace `C:\path\to\your.pdf` with a real file):

   ```powershell
   $base = [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\to\your.pdf"))
   $body = @{
     application_id = "APP-001"
     application_type = "property_transfer"
     documents = @(
       @{
         document_id = "doc-1"
         filename = "sale_deed.pdf"
         content_type = "application/pdf"
         data = $base
         expected_type = "sale_deed"
       }
     )
   } | ConvertTo-Json -Depth 5
   Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/applications/verify" -Method Post -Body $body -ContentType "application/json"
   ```

3. **Batch (async)**  
   Same payload shape, but wrap one or more applications in `applications` and optionally set `priority` or `callback_url`:

   ```powershell
   $body = @{ applications = @($singleAppPayload); priority = "normal" } | ConvertTo-Json -Depth 6
   Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/applications/batch" -Method Post -Body $body -ContentType "application/json"
   ```
   Response includes `batch_id`. Poll status with:
   - `GET http://127.0.0.1:8000/api/v1/batches/{batch_id}`  
   Then fetch a result with:
   - `GET http://127.0.0.1:8000/api/v1/applications/{application_id}/result`

4. **Using the CLI (no server)**  
   To run verification locally without the API, use `run_verify.py` with a folder of documents (see section 5).

### Request Format (`POST /api/v1/applications/verify`)

```json
{
  "application_id": "APP-001",
  "application_type": "property_transfer",
  "documents": [
    {
      "document_id": "doc-1",
      "filename": "sale_deed.pdf",
      "content_type": "application/pdf",
      "data": "<base64-encoded file bytes>",
      "expected_type": "sale_deed"
    }
  ]
}
```

### Response Format

```json
{
  "application_id": "APP-001",
  "verification_id": "EKA-20260214...",
  "timestamp": "2026-02-14T...",
  "processing_time_ms": 12340,
  "decision": "PASS",
  "decision_reasoning": "...",
  "completeness": { "score": 0.95, "reasoning": "...", "rules_evaluated": [...] },
  "accuracy":     { "score": 0.90, "reasoning": "...", "rules_evaluated": [...] },
  "consistency":  { "score": 0.85, "reasoning": "...", "rules_evaluated": [...] },
  "validity":     { "score": 0.80, "reasoning": "...", "rules_evaluated": [...] },
  "confidence":   { "score": 0.88, "reasoning": "...", "rules_evaluated": [] },
  "overall_score": 0.89,
  "documents_detected": ["sale_deed", "aadhaar_card", "pan_card", "property_card_7_12"],
  "documents_missing_critical": [],
  "documents_missing_important": ["encumbrance_certificate"],
  "recommendations": [
    {
      "id": "REC_001",
      "priority": "high",
      "rule_id": "COMP_002",
      "category": "completeness",
      "title": "...",
      "description": "...",
      "action_required": "...",
      "documents_affected": [],
      "fix_difficulty": "moderate"
    }
  ],
  "recommendation_summary": {
    "total_recommendations": 1,
    "critical_count": 0,
    "high_count": 1
  },
  "usage": {
    "application_id": "APP-001",
    "parser_type": "vlm",
    "total_parse_calls": 4,
    "total_llm_calls": 2,
    "total_cost_usd": 0.012,
    "total_latency_ms": 12340,
    "parser_model": "openai/gpt-4o-2024-08-06",
    "llm_model": "rule-engine"
  }
}
```

---

## 7. Scoring System

| Score | What It Measures |
|-------|-----------------|
| **completeness** | Are all required documents present and legible? |
| **accuracy** | Are document details valid (Aadhaar format, PAN format, amounts)? |
| **consistency** | Do names, property details, ownership chain match across documents? |
| **validity** | Are documents stamped, signed, unexpired, unencumbered? |
| **confidence** | How confident is the system in its own extraction quality? |
| **overall_score** | Weighted combination: `0.35*C + 0.25*A + 0.25*Con + 0.15*V` |

### Decision Logic

| Decision | Condition |
|----------|-----------|
| `PASS` | `overall_score >= 0.80` and no critical rule failures |
| `NEEDS_CORRECTION` | `0.50 <= overall_score < 0.80` |
| `REJECT` | `overall_score < 0.30` |
| `MANUAL_REVIEW` | Any critical rule failure (regardless of score) |

---

## 8. Category Configuration

Rules, required documents, metadata schemas, and scoring weights are defined in YAML.

Location: `v4/config/categories/property_transfer.yaml`

To add a new category (e.g., `income_certificate`):
1. Create `v4/config/categories/income_certificate.yaml`.
2. Define `required_documents`, `metadata_schema`, `rules`, `scoring`, `decision_thresholds`.
3. No code changes — the category service auto-discovers YAML files.

### Rule Structure

Each rule has:
- `id`: unique identifier (e.g., `COMP_001`)
- `description`: what is being checked
- `severity`: `critical` | `high` | `medium` | `low`
- `category`: `completeness` | `accuracy` | `consistency` | `validity`
- `recommendation_template`: guidance text for LLM recommendations

---

## 9. Pluggable Parsers

All parsers implement the `DocumentParser` Protocol and produce a `ParsedDocument`. Switch via `.env`:

| Parser | `.env` Value | Cost | Best For |
|--------|-------------|------|----------|
| VLM (OpenAI/Groq) | `vlm` | Low-Medium | Production — best quality for Indian govt docs |
| LlamaParse | `llamaparse` | Medium | PDF-heavy, table-rich documents |
| Tesseract | `tesseract` | Free | Testing, clear printed text |
| Docling | `docling` | Free | Structured PDFs (local) |
| Hybrid | `hybrid` | Variable | Large batches — cheap first, VLM fallback |

### Switching Parsers

```env
PARSER_PARSER_TYPE=vlm
PARSER_VLM_MODEL=openai/gpt-4o-2024-08-06
```

No code changes needed.

---

## 10. Required Documents (Property Transfer)

| Priority | Documents |
|----------|-----------|
| **Critical** | Sale Deed, Aadhaar Card, PAN Card |
| **Important** | 7/12 Extract, Encumbrance Certificate |
| **Recommended** | Property Tax Receipt, NOC from Society, Mutation Entry |

---

## 11. Test Data

Test cases are in `test_demo/`:

```
test_demo/
├── TC_success_001/    # Full document set, consistent
├── TC_success_002/    # Alternate file naming
├── TC_failure_001/    # Inconsistent documents
├── TC_failure_002/    # Inconsistent documents
├── TC_failure_003/    # Missing PAN card
└── property rejcted app/
    ├── AI001560/      # Real rejected application
    └── TU000364/      # Real rejected application
```

---

## 12. Deployment

### Docker

```bash
docker build -t ekaksh-v4 .
docker run -p 8000:8000 --env-file .env ekaksh-v4
```

### Railway / Heroku

Configured via `Procfile` and `railway.toml`. Healthcheck at `/health`.

---

## 13. Key Dependencies

| Package | Purpose |
|---------|---------|
| `fastapi` / `uvicorn` | API server |
| `pydantic` / `pydantic-settings` | Data models, config |
| `litellm` | VLM/LLM provider abstraction |
| `openai` | OpenAI SDK (used by LiteLLM) |
| `PyMuPDF` | PDF page rendering to images |
| `pdf2image` | PDF to image conversion |
| `Pillow` | Image processing |
| `pyyaml` | Category config loading |
| `structlog` | Structured JSON logging |
| `tenacity` | Retry with backoff |
| `streamlit` | Optional thin UI client |
