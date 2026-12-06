# Statement Intelligence Platform

A Streamlit financial statement analytics demo with a built-in synthetic dataset.

The checked-in sample transactions are fictional. On first run, an empty database
is populated from `data/demo_transactions.csv`. Use **Reset demo data** in the
sidebar to restore that sample. The demo database is shared by visitors in a
single deployment, so resets and edits affect everyone using that deployment.
Local database files, uploaded statements, PDFs, logs, and generated exports are
ignored by Git.

## Quick Start

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install all dependencies
uv sync

# Run the application
streamlit run app.py
```

## Features

- 📤 **Upload** — Multi-PDF upload with auto bank detection (ICICI, SBI, BOB, Axis, HDFC, IDFC, Kotak)
- 📊 **Dashboard** — 8 KPI cards + 12 interactive Plotly charts
- 📋 **Transactions** — Enterprise AgGrid table with inline editing, search, sort, filter
- 🏷️ **Categories** — Full CRUD + rule engine + fuzzy auto-categorization (RapidFuzz)
- 🔬 **Analytics** — Recurring payments, salary detection, subscriptions, anomalies
- 📑 **Reports** — Excel (multi-sheet + charts), CSV, PDF export
- 📆 **Yearly Flow** — Financial-year income, expenses, investments, and returns
- 🧪 **Demo data** — Synthetic sample data with a reset option
- ⚙️ **Settings** — Currency, date format, import/export configuration

## Supported Banks

| Bank | Code | Status |
|------|------|--------|
| ICICI Bank | ICICI | ✅ |
| State Bank of India | SBI | ✅ |
| Bank of Baroda | BOB | ✅ |
| Axis Bank | AXIS | ✅ |
| HDFC Bank | HDFC | ✅ |
| IDFC First Bank | IDFC | ✅ |
| Kotak Mahindra Bank | KOTAK | ✅ |

## Running Tests

```bash
uv run pytest tests/ -v
```

## Project Structure

```
statement-platform/
├── app.py                  # Streamlit entrypoint
├── pages/                  # Streamlit pages
├── core/                   # Core business logic
├── banks/                  # Bank-specific parsers
├── models/                 # Pydantic models
├── utils/                  # Shared utilities
├── database/               # Schema SQL
├── data/demo_transactions.csv # Fictional resettable sample transactions
├── tests/                  # Unit tests
├── rag/                    # Phase 2 (LLM/RAG stubs)
├── embeddings/             # Phase 2 stubs
├── vector_db/              # Phase 2 stubs
└── llm/                    # Phase 2 stubs
```

## Phase 2 Roadmap

- Natural language Q&A over transaction history
- LLM-powered insights
- Credit card & invoice support
- Multi-user authentication
