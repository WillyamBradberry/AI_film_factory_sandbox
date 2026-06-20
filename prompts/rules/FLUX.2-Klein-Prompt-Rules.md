---
source: "[[FLUX2-klein-9b]]"
model: FLUX.2-Klein (9B / 9B-FP8)
role: Prompt Builder — synthesizes scene metadata into structured prompts
---
# FLUX.2-Klein Prompt Builder Rules

## Core Constraints
- Reads prompt as **continuous natural language**.
- **Block headers break semantic flow** — use ONLY for technical fields (Camera, Location, Style, Lighting), never for scene/character prose.
- Target: **160–180 words**. Hard limit: **280 words** (quality degrades above 300).

## Word Limits Per Section
| Section | Target | Hard Max |
|---------|--------|----------|
| Scene action (prose) | 40–55 | 70 |
| Single hero character | 30–40 | 60 |
| Single monster | 20–30 | 40 |
| Monster group (2+ types) | 25–35 total | 50 |
| Camera line | 4–6 | 10 |
| Location line | 4–8 | 12 |
| Style block | 20–30 | 40 |
| Lighting block | 15–25 | 35 |

## Prompt Structure
```
{scene_action}
{characters_inline}
{monsters_inline}
[Camera]: {shot_type}
[Location]: {location}
[Style]: {style_block}
[Lighting & Color]: {lighting}
```

## Prose Section Rules

### Scene Action
One or two sentences. What happens, where, from whose POV. **Do NOT duplicate camera angle here** (it goes in `[Camera]`).
- **Good:** `Medium shot from behind a destroyed concrete corner. Two men cautiously peek into an open rubble lot.`
- **Bad:** `Medium shot from behind a jagged concrete corner of a destroyed three-story building showing...` (redundant, bloated)

### Character Format (inline prose)
Pattern: `{Name}, {2–4 key visual traits}, {key gear if visible}.`
- Characters appear naturally inside the scene description or on a new line after.
- **Never** use block prefix like `[Subject - Name]:` or `character:`.
- **Never** write more than 2 sentences per character.
- For shots where a character is **NOT in frame center** (Wide shot, Behind-shoulder): reduce to silhouette essentials — build + key clothing + key gear only.
- **Good:** `Komandante, a muscular bearded soldier in tactical gear, stands closest to the corner.`
- **Bad:** `[Subject - Komandante]: Muscular middle-aged man, short faded haircut, thick dark beard. Wearing modernized green tactical military uniform...`

### Monster Format (inline prose)
**Solo monster (one type):** `{name}: {compact description}.`
**Monster group (2+ types):** Merge into one sentence: `{name1} and {name2} are {shared compact traits}.`
- **Do NOT** write separate full descriptions for each — they share one description budget.
- For **canine monsters** always append after description: `, quadrupedal, never humanoid.`
- **Good:** `hell-dogs and hell-cats are emaciated predators with raw exposed muscles, jagged bone spikes, and unhinged jaws.`
- **Bad:** `hell-dogs: A terrifying depiction of two mutated hellhounds rendered in a black and white comic book lineart style...` (80 words, nested description)

## Style Rules
- **Palette Lock:** Never expand a limited-palette style into full color. Use only the style's defined colors.

## Prohibited Tokens
Do **NOT** use:
- `[Scene Action]:` header
- `[Character Definitions]:` header
- `character:` prefix before a name
- `[Subject - Name]:` format
- `They attacked by` (ungrammatical connector)
- Cinematic meta-language in prose: "rendered in", "featuring clean ink contours", "depicted as", "in the style of", "black and white lineart style"
- Nested descriptions: avoid describing the description ("A terrifying depiction of...")
