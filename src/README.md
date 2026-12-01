# Natural Control source code

The proof of concept: a voice assistant that reads email and websites, and sends or adds anything only after the user says yes.

| Path | What it is |
|---|---|
| `poc/` | The Python package, one file per module in the Module Guide |
| `web/` | The web page the user controls the system from (Next.js): start and end the session, stop, continue, approve or decline, type instead of speaking |
| `tests/` | Automatic tests, run by CI on every pull request |
| `pyproject.toml`, `uv.lock` | Dependencies, pinned |
| `.env.example` | The keys the system needs; copy to `.env.local` |
| `TraceToDesign.md` | Tracing from the code to the design documents |

## Run the tests

Install [uv](https://docs.astral.sh/uv/), then:

```sh
cd src
uv run ruff check .
uv run pytest
```

No keys are needed for the tests.

For the web page, install [Node.js](https://nodejs.org/), then:

```sh
cd src/web
npm ci
npm test
npm run lint
npm run typecheck
```

## Run the demo

The web page and the voice worker run side by side and meet in a LiveKit room.

1. Fill in `src/.env.local` from `.env.example`.
2. Put the three `LIVEKIT_` keys in `src/web/.env.local` too: the page uses them to give the browser a short-lived room token.
3. Start the voice worker, from `src/`:

   ```sh
   uv run --extra voice --env-file .env.local python -m poc.voice dev
   ```

4. Start the web page, from `src/web/`, and open <http://localhost:3000>:

   ```sh
   npm run dev
   ```

### With real Gmail and Google Calendar

Use a test Google account, not a personal one: the demo really sends email and adds events.

1. In `src/.env.local`, set `REAL_ACCOUNTS=1` and `COMPOSIO_API_KEY` (a Composio project key, starting with `ak_`).
2. Connect the account once. This opens a Google sign-in for Gmail and for Calendar, then checks it can read the inbox:

   ```sh
   uv run --extra accounts --env-file .env.local python -m poc.real_accounts
   ```

3. Start the voice worker with the extras it now needs (add `REAL_WEBSITES=1` to `.env.local` for real websites):

   ```sh
   uv run --extra voice --extra accounts --extra browser --env-file .env.local python -m poc.voice dev
   ```

Sends and new events still wait for the user's yes. As a second check, Composio refuses a send or create unless an approved one is in progress.
