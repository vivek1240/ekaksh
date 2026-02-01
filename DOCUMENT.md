# Ekaksh V3 — Document Verification (First Version)

**AI-Powered Document Verification for Property Transfer**

Author: Vivek Singh  
Version: 3.0 (First Version)  
Last updated: February 2026

---

## 1. Overview

**Ekaksh** is a document verification solution for property transfer workflows. It supports multiple file formats (PDF and images), automatically categorizes documents (Aadhaar, PAN, Sale Deed, 7/12 Extract, etc.), performs cross-document consistency checks (names, property details, buyer–seller chain), and produces structured verification reports with confidence scores and issue lists.

### 1.1 Key Features

| Feature | Description |
|--------|-------------|
| **Multi-format support** | PDF, JPG, JPEG, PNG, TIFF, TIF, BMP, GIF, WebP |
| **Automatic categorization** | Identifies Aadhaar, PAN, Sale Deed, Gift Deed, 7/12 Extract, Mutation Entry, and other document types |
| **Cross-document consistency** | Name matching, address matching, property details, buyer–seller chain, survey numbers, seals/signatures |
| **Missing document detection** | Critical / important / recommended document lists for property transfer |
| **Confidence scoring** | Overall confidence, name consistency, property consistency |
| **Structured output** | Pydantic models, JSON export, summary printing |

### 1.2 Architecture

```
Documents (PDF/Images)
    → LlamaParse (OCR + extraction)
    → LLM (classification + validation)
    → Structured Output (EkakshVerificationResult)
```

- **Parsing**: LlamaParse with premium mode, high-res OCR, markdown output, page separators.  
- **Classification**: Document type per file (or per logical document inside a multi-document PDF).  
- **Extraction**: Structured fields (names, PAN, Aadhaar, property details, dates, amounts, etc.).  
- **Consistency**: Cross-document checks (names, property, buyer–seller chain, seals/signatures).  
- **Validation**: Decision (PASS / NEEDS_CORRECTION / REJECT / MANUAL_REVIEW), issues, recommendations.

### 1.3 Required Documents (Property Transfer)

- **Critical**: Sale Deed, Aadhaar Card, PAN Card  
- **Important**: 7/12 Extract (Property Card), Encumbrance Certificate  
- **Recommended**: Property Tax Receipt, NOC Society, Mutation Entry  

---

## 2. Installation & Setup

### 2.1 Prerequisites

- Python 3.10+  
- API keys: **Llama Cloud (LlamaParse)** and **OpenAI**

### 2.2 Install Dependencies

From the project root (`ekaksh`):

```bash
pip install -r requirements.txt
```

Main dependencies: `llama-parse`, `llama-index`, `llama-index-llms-openai`, `pydantic`, `python-dotenv`, `streamlit`.

### 2.3 Environment Variables

Create a `.env` file in the project root:

```env
LLAMA_CLOUD_API_KEY=your_llama_cloud_api_key
OPENAI_API_KEY=your_openai_api_key
```

Both keys are required for the engine and the Streamlit app.

---

## 3. Usage

### 3.1 Command-Line Interface (CLI)

Verify a list of files:

```bash
python ekaksh_engine.py --paths "path/to/sale_deed.pdf" "path/to/pan.pdf" "path/to/aadhaar.pdf" "path/to/7_12_extract.pdf"
```

Optional arguments:

- **`--output <file>`** — Write verification result JSON to the given file (e.g. for UI subprocess).  
- **`--slots-json <file>`** — JSON file mapping each file path to its expected document type (e.g. `aadhaar_card`, `pan_card`, `sale_deed`, `property_card_7_12`).  

Example with slots and output:

```bash
python ekaksh_engine.py --paths deed.pdf aadhaar.pdf pan.pdf 7_12.pdf --slots-json slots.json --output result.json
```

If `--output` is omitted, the result is printed with `print_result_summary()` and saved to `verification_results_v3.json`.

### 3.2 Streamlit Web UI

Run the app:

```bash
streamlit run app.py
```

1. Upload each document in its slot: **Sale Deed**, **Aadhaar**, **PAN**, **7/12 Extract**.  
2. Click **Submit for verification**.  
3. Wait for parsing and verification (typically 1–3 minutes).  
4. Review decision, confidence, documents present/missing, person profiles, and issues.

Verification runs in a subprocess to avoid event-loop issues with LlamaParse in Streamlit.

---

## 4. Test Demo (First Version)

The **Test_demo** folder contains sample datasets to exercise Ekaksh V3. 

```
Test_demo/
├── TC_success_001/          # Success case – full set, consistent
│   ├── 7_12_extract.pdf
│   ├── aadhaar.pdf
│   ├── pan.pdf
│   └── sale_deed.pdf
├── TC_success_002/          # Success case – alternate naming
│   ├── TC001_7_12_extract.pdf
│   ├── TC001_aadhaar.pdf
│   ├── TC001_pan.pdf
│   └── TC001_sale_deed.pdf
├── TC_failure_001/          # Failure case – inconsistent or problematic docs
│   ├── 7_12_extract (2).pdf
│   ├── aadhaar (2).pdf
│   ├── pan (2).pdf
│   └── sale_deed (2).pdf
├── TC_failure_002/
│   ├── 7_12_extract (1).pdf
│   ├── aadhaar (1).pdf
│   ├── pan (1).pdf
│   └── sale_deed (1).pdf
├── TC_failure_003/          # Missing PAN
│   ├── 7_12_extract (4).pdf
│   ├── aadhaar (4).pdf
│   └── sale_deed (4).pdf


### 4.2 Running the Test Demo via CLI

From the **ekaksh** project directory, run the engine with the paths for each test case.

**TC_success_001 (expected: PASS or high confidence):**

```powershell
python ekaksh_engine.py --paths "C:\Users\91626\Downloads\Test_demo\TC_success_001\sale_deed.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\pan.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\aadhaar.pdf" "C:\Users\91626\Downloads\Test_demo\TC_success_001\7_12_extract.pdf" --output result_TC_success_001.json
```

## 5. Verification Result Structure

The engine returns an `EkakshVerificationResult` (and writes the same structure to JSON). Main fields:

| Field | Description |
|-------|-------------|
| `verification_id` | Unique ID (e.g. `EKA-YYYY-MM-DDTHH:MM:SS-xxxx`) |
| `timestamp` | Processing timestamp |
| `processing_time_ms` | Total processing time in milliseconds |
| `decision` | `PASS` \| `NEEDS_CORRECTION` \| `REJECT` \| `MANUAL_REVIEW` |
| `overall_confidence` | 0–1 |
| `name_consistency_score` | 0–1 |
| `property_consistency_score` | 0–1 |
| `documents_present` | List of detected document types |
| `documents_missing_critical` | Missing critical documents |
| `documents_missing_important` | Missing important documents |
| `documents_missing_recommended` | Missing recommended documents |
| `document_presence_details` | Per-document presence, confidence, quality, issues |
| `person_profiles` | Aggregated person data (role, canonical name, ID documents, consistency) |
| `whats_good` | List of positive findings |
| `whats_missing` | List of missing items |
| `whats_wrong` | List of issues found |
| `all_issues` | Detailed issues with severity and recommendation |
| `summary_en` | English summary text |

---

## 6. Project Files (Reference)

| File | Purpose |
|------|--------|
| `ekaksh_engine.py` | Entry point; re-exports engine, models, constants, result I/O; CLI and default demo |
| `app.py` | Streamlit UI; upload by slot, subprocess verification, result display |
| `engine.py` | `EkakshEngine`: parsing, classification, extraction, consistency, validation |
| `constants.py` | Enums (`DecisionStatus`, `IssueSeverity`, `DocumentType`, etc.) and required-doc lists |
| `models.py` | Pydantic models (extraction, verification result, issues, profiles) |
| `parsing.py` | LlamaParse integration, page splitting |
| `classification.py` | Document type classification |
| `extraction.py` | Structured field extraction per document type |
| `consistency.py` | Cross-document consistency checks |
| `analysis.py` | Aggregation and analysis mixin |
| `validation.py` | Final validation and decision logic |
| `result_io.py` | Save/load JSON, print summary |
| `utils.py` | File type, name/address similarity, pattern reclassification |
| `validation.py` | Validation mixin |

---

## 7. Summary

This document describes **Ekaksh V3 (first version)** and its **test demo** using the `Test_demo` folder. Use the CLI or Streamlit app with the provided test cases to validate behavior and compare outputs to the expected outcomes above. For questions or issues, refer to the code in `engine.py`, `ekaksh_engine.py`, and `app.py`.
