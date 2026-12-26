# Frontend integration
The actual contract is ../API_CONTRACT.md. src/api/index.js maps API objects to presentation fields
and correlates sequential tool traces. There are no mock routes or independent checkout decisions.
Order preview and confirmation go via POST /api/chat, using the server's confirmation state.
