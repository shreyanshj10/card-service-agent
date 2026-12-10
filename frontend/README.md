# Frontend - Card Service Chat Client (React)

A single-page React chat client, built with TypeScript and Vite - a thin client over the backend's chat API. It renders
the agent's reply with a numbered source beside every claim. Selecting a number opens the **exact policy words** behind
it, and the trace shows each step the agent took. All logic lives in the backend.

Commands run from this `frontend/` directory.

## Prerequisites

- **Node.js 22** and npm
- The **backend running** (see [../backend/README.md](../backend/README.md)) - the UI is useless on its own.

## 1. Install dependencies

```bash
npm install
```

## 2. Configure the backend URL

The dev server forwards `/api` to `http://127.0.0.1:8000`. Nothing needs to be set unless the backend runs elsewhere:

```bash
API_URL=http://localhost:8010 npm run dev                     # macOS, Linux, Git Bash
$env:API_URL="http://localhost:8010"; npm run dev             # Windows PowerShell
```

## 3. Run the dev server

```bash
npm run dev
```

Open <http://localhost:5173> and chat. Ensure the backend is up first; otherwise the page says that the service is not
reachable.

## What you'll see

- **Conversation.** Choose a customer, then ask a question or select a suggested one. While the agent works, the
  current stage is shown live ("Searching policy documents", "Reading the account"). The verified reply follows, with
  its outcome and any service request.
- **Sources.** A side panel with the passage behind each claim and the quoted words highlighted. It also lists
  passages that matched but were withheld from the LLM, and why.
- **Trace.** The steps in order with their timing, tokens and cost. Select a step for its inputs and results.
- **Break something.** Switches that make a dependency fail for the next question, to show what the customer sees.
- **Evaluations** and **Operations.** The recorded test results, and live latency, cost and errors.
- Conversation memory lasts until you start over, change customer or reload the page.

## How it talks to the backend

- `POST /api/chat/stream` - Server-Sent Events; the client reads the stream and renders stages and statements as they
  arrive.
- `GET /api/traces/{id}` - the trace behind a reply.
- `GET /api/customers`, `/api/metrics`, `/api/traces`, `/api/evaluations`, `/api/health` - the other views.

Types in `src/api/types.ts` mirror the backend models.

## Project structure

| Folder | Contents |
|---|---|
| `src/app` | Page shell, navigation and theme |
| `src/features` | One folder per area: conversation, inspector, evaluations, operations |
| `src/api` | Typed client and stream reader |
| `src/components`, `src/lib` | Shared pieces |
| `src/styles/tokens.css` | Every colour, for light and dark |

To add a screen, create a folder in `src/features` and add it to `VIEWS` in `src/app/App.tsx`.

## Test & type-check

```bash
npm test               # stream parsing and quote highlighting
npm run build          # type-check, then build
```

## Production build (optional)

```bash
npm run build
```

The output goes to `dist/`. The backend serves it at <http://localhost:8000>, so one process runs everything.
