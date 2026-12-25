# Blender, explained

A very visual web app that teaches all of Blender: 17 courses and 186 short
lessons, from the first cube to a finished film. Each lesson explains the idea
first and the buttons second, with something to play with, rendered pictures
and a quiz. **Everything** looks up any of Blender's 1,500 tools, nodes,
modifiers and settings and leads to the lesson that explains it.

Go server with SQLite and a Svelte UI, run as a podman container. What it does
and why: [spec.md](spec.md). API: [API.md](API.md). Lesson format:
[content/FORMAT.md](content/FORMAT.md).

## Run it

On Guix: `./start.scm` pulls the latest `main`, then builds and starts the app
on http://localhost:5173 (`./start.scm check` or any other ctl command works
too). Elsewhere, with Go 1.25+, GCC, Node 22.17+: `./ctl dev`.

You only need to sign in for Ask, Settings and Users: `admin` / `password1234`
in dev (set `ADMIN_PASSWORD` for another).

## Deploy

With AppManager: `appmanager.json` (replace the `example.com` values; secrets
`ADMIN_PASSWORD`, `SMTP_PASS`, and optionally `CONTENT_API_TOKEN`,
`ASK_API_KEY`). By hand: `cp app.env.example app.env`, edit, `./ctl deploy`.
The app listens on `127.0.0.1:8093` (`app.conf`).

## Test

```sh
./ctl check                          # UI build, gofmt, go vet, go test
(cd web && npm test)                 # pure UI and visual logic
(cd web && npm run check-content)    # every lesson against the format, every picture there
```

## Core

`ctl`, `Containerfile` and the files in `core.sha256` are the go-app core. One
of them differs on purpose: `web/src/routes/+layout.svelte` lets signed-out
visitors read lessons (only account, admin and settings pages need sign-in),
and adds the theme and text size controls.
