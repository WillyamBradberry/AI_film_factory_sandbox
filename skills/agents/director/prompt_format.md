---
version: 1.0
agent: director
priority: high
description: Strict format rules for the reusable_prompt field in shot objects.
---

## STRICT FORMAT for reusable_prompt

The `reusable_prompt` field MUST use this concise section-based structure.

### Critical rule

In `[Subject]` and `[Enemies]` sections, write ONLY character/monster NAMES. DO NOT write full descriptions — they will be automatically injected later from the REFERENCE blocks.

### Structure

```
[Composition]: framing, camera angle, action, background. Be concise.

[Subject]: Character name(s) only. Example: "Komandante, Tor". NO descriptions.

[Enemies]: Monster name(s) only if present. Example: "hell-dog-white-death". NO descriptions.

[Style]: Brief style keyword (e.g., "lineart", "sketch").

[Lighting]: Brief lighting keyword (e.g., "neon", "natural").
```

### Important

- Character/monster names must match exactly the names in REFERENCE blocks.
- Keep `reusable_prompt` under 80 words total.
- Do NOT include technical metadata.
- Output ONLY the JSON array.