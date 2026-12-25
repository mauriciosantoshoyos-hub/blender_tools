# Writing lesson content

The lessons ship as one JSON file per subject in `content/subjects/<id>.json`.
At startup the server loads them into SQLite (see spec.md, "Content and
seeding"); after that the API can change them. This file is the format, for
people and for assistants using the API.

## Subject file

```json
{
  "id": "modeling",
  "title": "Modeling",
  "icon": "📦",
  "hue": 25,
  "position": 2,
  "summary": "One sentence: building shapes from points and faces.",
  "tracks": [
    { "id": "main", "title": "Main line" },
    { "id": "hard-surface", "title": "Hard surface", "from": "mesh" }
  ],
  "units": [
    {
      "id": "mesh",
      "title": "What a mesh is",
      "track": "main",
      "stage": "Foundations",
      "summary": "One sentence shown on the map.",
      "lessons": [
        {
          "id": "normals",
          "title": "Which side is out?",
          "blocks": [ { "t": "p", "text": "..." } ],
          "quiz": [
            { "q": "Question?", "choices": ["A", "B", "C", "D"], "answer": 1, "why": "One sentence." }
          ]
        }
      ]
    }
  ]
}
```

Rules:

- **ids** are lowercase kebab-case (`a-z`, `0-9`, `-`), 2 to 40 characters,
  unique within their parent (subject ids across the app, unit ids within the
  subject, lesson ids within the unit).
- **hue** is 0 to 359, the subject's color. **icon** is one or two characters.
- **tracks**: the first is the main line and has no `from`. Any other track is a
  branch drawn off the main line after the unit named in `from`. Every unit
  names its `track`. Units are listed in learning order.
- **stage** groups units under a heading on the map ("Foundations",
  "Craft", ...). Optional.
- **quiz**: 2 to 5 questions per lesson; each has 2 to 5 `choices`,
  `answer` is the index (from 0) of the one correct choice, and `why` explains it
  in one sentence. Every lesson has a quiz.

## Blocks

A lesson is a list of blocks shown in order.

| `t` | Fields | Shows |
|---|---|---|
| `p` | `text` | a paragraph |
| `math` | `text`, `note?` | a displayed formula in plain Unicode, e.g. `F = m·a`, `x² + y² = r²`, `∫₀¹ x² dx = ⅓` |
| `list` | `items` (strings) | a bulleted list |
| `steps` | `items` (strings) | a numbered list |
| `terms` | `items` (`[term, meaning]` pairs) | key words with short meanings |
| `note` | `text` | a highlighted aside (a tip, a common mistake, why it matters) |
| `visual` | `v`, `props`, `caption?` | an interactive visual from the catalog |
| `see` | `subject`, `unit?`, `lesson?`, `text` | a link to another subject, unit or lesson (a lesson needs its unit) |

Inline formatting inside `text` and list items: `**bold**`, `*italic*`,
`` `code` ``. Nothing else (no HTML, no links, no LaTeX). Write formulas in
Unicode: × · ÷ − ± ≤ ≥ ≠ ≈ √ ∞ π θ λ Δ ∑ ∫ ∂ → ⇒ ⇔ ¬ ∧ ∨ ∀ ∃ ∈ ⊂ ∪ ∩,
superscripts ⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ and subscripts ₀₁₂₃₄₅₆₇₈₉ₙ.

## Visuals

Pictures live in `content/figures/<name>.webp` (720 × 450, made with Blender) and are
shown with the visuals `Picture`, `Compare` and `Pick`, which take the name without
`.webp`. `npm run check-content` reports names without a file.

`content/visuals.json` lists every visual (`v`) and the props it takes. Use
only those names and props. Props whose value is an expression (marked in
`exprProps`) use this small language: numbers, `+ - * / ^`, parentheses, the
constants `pi` and `e`, and the functions `sin cos tan asin acos atan sinh
cosh tanh sqrt abs exp ln log10 log2 floor ceil round sign step min max atan2
mod`. Write multiplication explicitly (`2*x`, not `2x`). `-x^2` means −(x²).

## Style

- Concise and accurate. A lesson is 3 to 8 blocks; a paragraph is 1 to 4
  sentences. Say the idea plainly, then show it.
- Very visual: most lessons have at least one `visual`, placed right after the
  paragraph that it illustrates, with a caption that says what to try
  ("Drag *a* and watch the curve stretch").
- Start each subject from the very basics and build in order; a lesson only
  uses ideas taught earlier (or links to them with `see`).
- Start with the idea and why it exists, then show it, then say where it lives in
  Blender and which keys to press. Button sequences alone aren't a lesson.
- Quiz questions test understanding, not trivia; wrong choices are plausible.
