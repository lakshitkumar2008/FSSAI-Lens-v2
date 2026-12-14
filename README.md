# FSSAI-Lens

A packaging label checker for Indian D2C food and cosmetic brands. Upload a label die-line before printing and get a marked-up image showing possible FSSAI and Legal Metrology problems.

**Team:** [team name]
**Demo video:** [link]
**Live prototype:** [link]

## Features

- Accepts PDF, AI, SVG, PNG, JPG and WebP label files
- Measures text and symbol sizes in millimetres
- Checks mandatory declarations, veg/non-veg symbol and restricted claims
- Shows a redline view with a list of violations and suggested fixes
- Exports the audit report as a PDF
- Includes three sample labels for testing
- Optional Gemini multimodal reading of artwork

## Tech stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Backend:** Python, FastAPI
- **Processing:** OpenCV, PyMuPDF, ReportLab, Google Gemini

## Project structure

```
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── app/          # parsing, detection, rules, reports
│   └── tests/
├── src/
│   ├── components/   # RedlineCanvas, ViolationPanel
│   ├── App.tsx
│   ├── main.tsx
│   └── types.ts
├── index.html
├── package.json
└── vite.config.ts
```

## Setup

You need Python and Node.js installed. Run these from the project folder.

### Backend (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python -m uvicorn backend.main:app --port 8000
```

### Frontend (second terminal)

```powershell
npm install
npm run dev
```

Open http://localhost:5173

### Gemini API key (optional)

Set it before starting the backend:

```powershell
$env:GEMINI_API_KEY="your-key"
```

Never commit your API key to GitHub.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Server status |
| GET | `/api/samples` | List sample labels |
| GET | `/api/samples/{id}/file` | Download a sample |
| POST | `/api/audit/sample/{id}` | Audit a sample |
| POST | `/api/audit` | Audit an uploaded file |
| POST | `/api/export-pdf` | Export a report |

## Tests

```powershell
python -m pytest backend\tests
```

## Limitations

- This is a first screening tool, not legal advice or certification.
- Rule thresholds and penalty estimates need to be verified against the current official regulations.
- Without a Gemini key, text in PNG/JPG files is not read, so declarations may be wrongly reported as missing.
- Image uploads need the correct pack dimensions for accurate measurements.
