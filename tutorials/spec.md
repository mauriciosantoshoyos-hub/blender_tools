# Blender, explained: spec

A visual learning app for one person (and anyone they share it with). It
teaches every part of Blender. The official manual says which buttons there
are; this app explains the ideas behind them first, so the buttons make sense.
Information comes fast, in small pieces, with a picture or something to play
with wherever one helps. Blender version: 5.3.

## Glossary

| Term | Meaning |
|---|---|
| **Course** (subject) | One of the 17 areas, e.g. Lighting. Has tracks and units. |
| **Path** | A route through several courses toward one goal, e.g. "Character animator". |
| **Part** | One thing in Blender by its own name: a tool, node, modifier, setting or editor. |
| **Everything** | The page that lists every part, with one line about it and the lesson that explains it. |
| **Picture** | A rendered image in `content/figures/`, made with Blender for this app. |
| **Track** | A path through a course. The first is the main line; others are branches that start after a named unit. |
| **Stage** | A heading that groups units on the course map (e.g. "The craft"). |
| **Unit** | A topic in a course, made of lessons. |
| **Lesson** | One page: blocks, then a quiz. |
| **Block** | One piece of a lesson: paragraph, list, steps, key terms, note, visual, or link to another lesson. |
| **Visual** | An interactive diagram from the catalog (`content/visuals.json`), e.g. IKLab, or a picture with spots to press. |
| **Quiz** | 2–5 multiple-choice questions at the end of a lesson. |
| **Learned** | A lesson the reader marked done, or whose quiz they got all right. |
| **Course map** | A course's overview page: every stage, unit and lesson with progress. |
| **Seed** | The lesson files in `content/subjects/`, built into the binary. |
| **Edited** | Content changed through the API; the seed no longer overwrites it. |
| **Ask** | A question answered by a model from the matching lessons, with links. |
| **Content token** | `CONTENT_API_TOKEN`, which lets a script or assistant write content. |

## Courses

How Blender thinks, Guided projects, Objects and scenes, Modeling, Modifiers,
Geometry nodes, Sculpting and painting, Materials and textures, Lights and
cameras, Rendering, Rigging, Animation, Physics and simulation, Grease Pencil,
Compositing and visual effects, Video editing, and Files, assets and
automation. "How Blender thinks" is the only one everybody needs;
after that they can be read in any order. Projects are guided
builds that use the others.

Rules for a lesson:

1. The idea comes before the buttons: what the thing is, why it exists, when to use it and when not to.
2. At least one picture or something to play with, unless the topic can't be shown.
3. Under about 250 words before the quiz.
4. Plain words. A term is explained where it first appears.
5. Two or three quiz questions about understanding, not about menu names.

## Pages

- **Home**: a map of how a picture gets made, eight paths by goal, every
  course by stage with a progress ring, and "pick up where you left off".
- **Everything** (`/everything`): all 1,500 parts by group, with a filter.
- **Path** (`/paths/{path}`): its lessons in order. "Next" follows the path.
- **Course map** (`/learn/{course}`): the course's stages as a jump bar,
  then the main line of units with a progress node each, every lesson as a
  chip (ticked when learned), and branches drawn off the unit they start
  from. A "Start"/"Continue" button opens the next unlearned lesson.
- **Lesson** (`/learn/{course}/{unit}/{lesson}`): breadcrumb, the unit's
  lessons as numbered dots, the blocks, the quiz, "Mark as learned", and
  previous/next.
- **Search**: results as you type, across every lesson.
- **Ask**: signed-in only, since it spends the owner's API credits.
- **Settings** (admin): Ask provider, model, base URL and key.
- Header: Courses, Everything, Search, Ask; A−/A+ text size (1 pt steps, reset) and an
  explicit Auto/Light/Dark theme, both remembered per browser.

## Progress

No account is needed. Learned lessons and the last lesson opened are kept in
the browser's localStorage (`tutorials.progress.v1`), so progress is per
browser. Each course map can clear its own progress.

## Quizzes

Each answer shows right or wrong at once, with a one-line reason. Results
are not recorded; Reset clears them. All right marks the lesson learned.

## Content and seeding

Content lives in SQLite. At the first content request after a new build the
server applies the seed in one transaction when its hash changed: it adds
what is missing (unless the API deleted it, recorded as a tombstone), updates
what was not edited, and removes unedited rows the seed no longer has.
Edited rows are kept. `GET /api/export/{course}` writes a course back in the
seed format so API edits can be committed. Format: `content/FORMAT.md`.

## Parts

`content/parts.json` holds every part: name, one line, group and lesson. The
names come from Blender 5.3.1 itself (its node, modifier, constraint, tool and
data lists), so none is missing. A test checks that every part leads to a
lesson that exists, and that every lesson outside Projects is reached.

## Pictures

WebP, 720 by 450, served from the binary at `/api/figures/{name}.webp`. All
were rendered with Blender for this app, so there are no rights to clear. The
content check fails when a lesson names one that isn't there.

## API

JSON under `/api/` ([API.md](API.md)): read and search (open), write
(content token or admin), Ask (signed in or token), settings (admin). Every
write is validated with the same rules as the seed check.

## Ask

Finds the top lessons by search, sends their text to the configured model
with an instruction to answer only from them and cite them, and returns the
answer with links. Providers: Anthropic (default model in
`features/ask.go`) or any OpenAI-compatible server (OpenAI, llama.cpp,
Ollama, vLLM). Settings are stored in the database (outside the repo); the
key is never sent back to the browser. `ASK_*` environment variables
override them. The app works fully without a key.

## Running

The go-app shape: one Go binary with the built UI embedded, rootless podman,
data only in `/data`, `/healthz`, migrations in `migrations/sql`,
AppManager-compatible (`appmanager.json`). The one core change is the layout,
so lessons are open without signing in (README, "Core").
