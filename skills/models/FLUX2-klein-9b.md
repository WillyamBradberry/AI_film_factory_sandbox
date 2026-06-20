---
source: "[[FLUX2-klein-9b]]"
---
Flux2 Klein 9B — Prompt Rules
Core Model Constraints
Flux2 Klein 9B reads the prompt as continuous natural language.
Block headers break semantic flow and must NOT be used for scene or character text.
Technical fields (Camera, Location, Style, Lighting) use block headers because the
model is fine-tuned to parse them as structured instructions.
Target: 160–180 words. Hard limit: 280 words. Above 300 — quality degrades.
---
Word Limits Per Section
Section	Target	Hard max
Scene action (prose)	40–55 words	70
Single hero character	30–40 words	60
Single monster	20–30 words	40
Monster group (2+ types)	25–35 words total	50
Camera line	4–6 words	10
Location line	4–8 words	12
Style block	20–30 words	40
Lighting block	15–25 words	35
---
Prompt Structure
Prose section first (no block headers), then structured fields with headers.
```
{scene_action}
{characters_inline}
{monsters_inline}
[Camera]: {shot_type}
[Location]: {location}
[Style]: {style_block}
[Lighting & Color]: {lighting}
```
---
## Style rules
Palette Lock: Never expand a limited-palette style into full color. Use only the style's defined colors.

## Prose Section Rules
Scene Action
One or two sentences. What happens, where, from whose POV.
Do NOT duplicate camera angle here (it goes in [Camera]).
Good: `Medium shot from behind a destroyed concrete corner. Two men cautiously peek into an open rubble lot.`
Bad: `Medium shot from behind a jagged concrete corner of a destroyed three-story building showing...` (redundant, bloated)
Character Format (inline prose)
Pattern: `{Name}, {2–4 key visual traits}, {key gear if visible}.`
Characters appear naturally inside the scene description or on a new line after.
Never use block prefix like `[Subject - Name]:` or `character:`.
Never write more than 2 sentences per character.
Good: `Komandante, a muscular bearded soldier in tactical gear, stands closest to the corner.`
Bad: `[Subject - Komandante]: Muscular middle-aged man, short faded haircut, thick dark beard. Wearing modernized green tactical military uniform, vest, pouches, holstered pistol, tan knee pads, spiked brown leather bracers, gloves, combat boots.`
For shots where a character is NOT in frame center (Wide shot, Behind-shoulder):
Reduce to silhouette essentials: build + key clothing + key gear only.
Monster Format (inline prose)
Solo monster (one type in shot):
`{name}: {compact description}.`
Monster group (2+ types in same shot):
Merge into one sentence: `{name1} and {name2} are {shared compact traits}.`
Do NOT write separate full descriptions for each — they share one description budget.
Good: `hell-dogs and hell-cats are emaciated predators with raw exposed muscles, jagged bone spikes, and unhinged jaws.`
Bad: `hell-dogs: A terrifying depiction of two mutated hellhounds rendered in a black and white comic book lineart style featuring clean ink contours... [80 words]`
For canine monsters always append after the description: `, quadrupedal, never humanoid.`
---
Prohibited Tokens
Do NOT use:
`[Scene Action]:` header
`[Character Definitions]:` header
`character:` prefix before a name
`[Subject - Name]:` format
`They attacked by` (ungrammatical connector)
Cinematic meta-language in prose: "rendered in", "featuring clean ink contours", "depicted as", "in the style of", "black and white lineart style"
Nested descriptions: avoid describing the description ("A terrifying depiction of...")
---
Switching to Another Model
To apply these rules to a different model, create a new rules file:
`sdxl_rules.md` — for SDXL (stricter token limits, tag-style preferred)
`sdxl_turbo_rules.md` — for SDXL Turbo (ultra-short, tag-only)
Then set `default_prompt_rule_set` in `config.json` to the new key.
The `PromptRulesRegistry` and `PromptBuilder` will pick up the new limits automatically.
