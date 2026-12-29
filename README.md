# Receipt Lens

Receipt Lens is a small Flask MVP that lets you paste or upload receipt text and turns it into a clean, searchable line-item breakdown with merchant, tax, total, and category grouping.

## Architecture

```mermaid
flowchart TD
    U[User Browser] -->|Paste text or upload .txt receipt| F[Flask Web App]
    F -->|Parse receipt text| P[Receipt Parser]
    P -->|Merchant, items, tax, total, categories| F
    F -->|Persist parsed receipt and line items| DB[(SQLite Database)]
    DB -->|Receipt summary + category groups| F
    F -->|Results page| U
```

## Features

- Paste receipt text or upload a `.txt` receipt file.
- Parses likely merchant, item lines, quantities, prices, subtotal, tax, and total.
- Categorizes each line item using simple finance-lite keyword rules.
- Saves receipts and line items to local SQLite.
- Shows an item-by-item results page with category totals.
- Includes sample receipt text on the home page for quick testing.

## Requirements

- Python 3.10+

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app app run --debug
```

Then open: <http://127.0.0.1:5000>

The SQLite database is created automatically at `instance/receipt_lens.sqlite3`.

## Environment variables

Copy `.env.example` to `.env` if you want to customize settings:

```bash
cp .env.example .env
```

| Variable | Default | Description |
| --- | --- | --- |
| `FLASK_SECRET_KEY` | `dev-secret-change-me` | Flask session/flash secret. Change for production. |
| `DATABASE_URL` | `sqlite:///receipt_lens.sqlite3` | SQLAlchemy database URI. Relative SQLite paths are stored in Flask's `instance/` folder. |
| `MAX_UPLOAD_MB` | `2` | Maximum uploaded text file size in MB. |

## Receipt parsing notes

This MVP uses deterministic local parsing, not OCR or an external LLM. It works best with receipt text that contains item lines such as:

```text
Apple 2 @ 0.99 1.98
Laundry Detergent 12.49
Tax 1.25
Total 15.72
```

For paper receipts, use your phone or OS OCR to extract text, then paste it into Receipt Lens.

## Smoke test

With the server running, paste the sample receipt shown on the home page and submit. You should land on a results page with merchant, tax, total, line items, and category totals.
