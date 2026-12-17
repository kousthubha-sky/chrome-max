# LeakHunt frontend

React (Vite, plain JavaScript). The API routes are listed in the root `README.md`, and the response shapes are in `../backend/models.py`.

## Commands

```powershell
npm install
npm run dev     # http://localhost:5173, expects the backend on http://localhost:8000
npm run lint
npm test        # unit tests for the pure helpers in src/lib.js
npm run build
```

## Mock mode

To work without the backend, create `frontend/.env.development.local` containing:

```
VITE_USE_MOCK=true
```

Restart `npm run dev`.
The page then shows a "Mock data" badge and answers from `src/mock/`.
The mock events are a real hash chain, and the mock alerts are what the real rules produce for them.
Dropping a file whose name contains "unmarked" shows the "no fingerprint" result, and any other file is blamed on Ryan.
Open the page with `?tampered=1` to see the broken-evidence state.
The `.env.*.local` file is git-ignored, so it never gets committed.

## Layout

- `src/api.js` is the only file that calls the backend or reads mock data.
- `src/lib.js` holds the pure helpers (sorting, time and size formatting, the timeline window).
- `src/components/` has the four panels: alert list, timeline, fingerprint drop zone, evidence status.
