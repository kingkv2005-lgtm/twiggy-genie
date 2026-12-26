# Twiggy Genie frontend
React + Vite + Tailwind. The real FastAPI endpoints and SSE events are mapped in src/api/index.js.
No mock mode; the server must be running. See the repository root README and API_CONTRACT.md.

Run `npm ci` then `npm run dev` with the backend on port 8000; open the URL Vite prints.
For a separate hosted frontend set VITE_API_BASE_URL to the backend HTTPS origin before building.
Build using `npm run build`. The root Dockerfile also builds this frontend and serves it from FastAPI.

Checkout always goes through chat: preview, explicit yes, and a second yes for extra spend.
Voice recognition/speech synthesis are optional browser capabilities; availability varies by browser.
