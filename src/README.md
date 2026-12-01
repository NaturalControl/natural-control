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
