# AI Voice IVR Control

Administration dashboard for telephony settings, call transcripts, and appointments.
Built with React, TanStack Start, Tailwind CSS, and Vite.

## Run the application

On Windows, with Python 3.12 and Node.js 22.12 or newer installed, run:

```sh
python main.py
```

No Docker is needed for local startup. The launcher prepares Python dependencies,
creates `.env` with a random local database password if it is missing, prepares
PostgreSQL, builds the dashboard, and starts both servers. Open
**http://localhost:3000** once startup succeeds.

Keep the terminal open. Press **Ctrl+C** to stop the services. Database files stay
in `data/postgres`, and existing `.env` values are never overwritten. Logs are in
`data/logs`. Provider credentials still need to be filled in locally for real calls.

Use `python main.py --check` to check configuration without starting services.
Use `python main.py --smoke-test` to start, verify, and stop the local stack.
Docker remains available with `python main.py --docker` after configuring Docker
and its database URL as described in [SETUP.md](SETUP.md).
Current voice support is a Twilio audio test; the AI pipeline and later features
are still pending. See [PROGRESS.md](PROGRESS.md).

## Frontend development

Use Node.js 22.12 or newer:

```sh
npm ci
npm run dev
```

Set the backend URL in the dashboard settings or with `VITE_IVR_API_URL`.
Demo mode uses sample data; it does not place real calls.

## Production frontend

```sh
npm run build
npm start
```

The production server runs from `.output/server/index.mjs`.
See `SETUP.md` for backend setup and `PROGRESS.md` for verification status.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```

## Built with

- TanStack Start
- TypeScript
- React
- Tailwind CSS
