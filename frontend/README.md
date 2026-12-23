# Frontend

## Local development

Copy `.env.example` to `.env` and set `VITE_API_BASE_URL` to the FastAPI origin. From this directory, run `npm install` once and `npm run dev`. The Vite app is served at `http://localhost:5173`.

The API enables CORS for the two local Vite origins. For another frontend origin or a deployed environment, configure the backend's allowed origins before using the browser client.

## Authentication note

The current API returns bearer JWTs in its JSON responses and does not provide an HttpOnly-cookie session. This frontend stores the access token in `localStorage` so a page refresh can restore the session and sends it only to the configured API origin. Persistent browser storage is accessible to JavaScript, so an XSS vulnerability could expose the token. Use HTTPS in production, apply a restrictive Content Security Policy, and prefer an HttpOnly, Secure, SameSite cookie flow if the backend later supports it. No token or backend secret is committed in this project.
