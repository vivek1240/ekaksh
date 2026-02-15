# Ekaksh V4 Quick Test Runbook

Purpose: run a fast, reliable V4 parser + pipeline test on this branch.

## 1) Prerequisites

- Conda installed
- Valid OpenAI API key
- Repo checked out to this branch

## 2) Setup

From repo root.

**If the `ekaksh` conda environment does not exist, create it first:**

```bash
conda create -n ekaksh python=3.11 -y
```

Then activate and install dependencies:

```bash
conda activate ekaksh
pip install -r requirements.txt
```

Create/update `.env`:

```env
OPENAI_API_KEY=your_valid_openai_key
GROQ_API_KEY=optional
LLAMA_CLOUD_API_KEY=optional

PARSER_PARSER_TYPE=vlm
PARSER_VLM_MODEL=openai/gpt-4o-2024-08-06
PARSER_VLM_FALLBACK_MODEL=openai/gpt-4o-mini
```

## 3) Quick parser probe (single document)

Goal: confirm parser is not using fallback.

**Windows (CMD/PowerShell):** use the script instead (heredoc `<<'PY'` is not supported):

```bash
python v4_parser_probe.py
```

**Linux/macOS (bash):**

```bash
python - <<'PY'
import asyncio, json
from pathlib import Path
from v4.config.parser_config import parser_config
from v4.core.parsers import create_parser

async def main():
    p = Path("test_demo/TC_success_001/pan.pdf")
    parser = create_parser(parser_config)
    parsed = await parser.parse(
        document_id="probe-pan-001",
        filename=p.name,
        content=p.read_bytes(),
        content_type="application/pdf",
        hints={"expected_type": "pan_card"},
    )
    print(json.dumps({
        "document_type": parsed.document_type,
        "observations": parsed.observations,
        "usage": parsed.usage.model_dump()
    }, indent=2))

asyncio.run(main())
PY
```

Expected:

- `observations` does **not** contain `VLM parse fallback used ...`
- `usage.api_calls_made` is `1`
- token usage is non-zero (`input_tokens`, `output_tokens`)

## 4) Full real test (TC_success_001)

**Windows:** `python v4_full_test.py`

**Linux/macOS:**

```bash
python - <<'PY'
import asyncio, base64, json
from pathlib import Path
from v4.core.pipeline import ApplicationPipeline
from v4.models.domain import ApplicationRequest, DocumentInput

base = Path("test_demo/TC_success_001")
files = ["pan.pdf", "aadhaar.pdf", "sale_deed.pdf", "7_12_extract.pdf"]

def expected_type(name: str):
    n = name.lower()
    if "pan" in n: return "pan_card"
    if "aadhaar" in n: return "aadhaar_card"
    if "sale" in n: return "sale_deed"
    if "7_12" in n or "7-12" in n: return "property_card_7_12"
    return None

app = ApplicationRequest(
    application_id="APP-REAL-001",
    application_type="property_transfer",
    documents=[
        DocumentInput(
            document_id=f"doc-{i+1}",
            filename=f,
            content_type="application/pdf",
            data=base64.b64encode((base / f).read_bytes()).decode("ascii"),
            expected_type=expected_type(f),
        )
        for i, f in enumerate(files)
    ],
)

async def main():
    result = await ApplicationPipeline().run(app)
    out = "real_test_output_APP-REAL-001_openai.json"
    with open(out, "w", encoding="utf-8") as fp:
        json.dump(result.model_dump(mode="json"), fp, indent=2, ensure_ascii=False)
    print("WROTE", out)
    print("decision:", result.decision.value)
    print("documents_detected:", result.documents_detected)
    print("usage:", result.usage.model_dump())

asyncio.run(main())
PY
```

## 5) Success criteria

- `documents_detected` includes:
  - `pan_card`
  - `aadhaar_card`
  - `sale_deed`
  - `property_card_7_12`
- `metadata_extracted` is at least partially populated
- `usage.total_input_tokens` and `usage.total_output_tokens` are non-zero
- Fewer `CANNOT_VERIFY` statuses vs fallback baseline output

## 6) Known good output path

- `real_test_output_APP-REAL-001_openai.json`

## 7) Troubleshooting

- **AuthenticationError (OpenAI key missing):**
  - Ensure `OPENAI_API_KEY` is set in `.env`.
- **Fallback appears with parsing errors:**
  - Re-run single-doc probe to isolate parser issue first.
- **Doc type mismatch (example: `PAN Card` vs `pan_card`):**
  - Ensure latest branch includes classifier normalization in `v4/core/classifier.py`.

