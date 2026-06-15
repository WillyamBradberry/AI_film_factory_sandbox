---
version: 1.0
agent: director
priority: high
description: Strict format rules for the reusable_prompt field in shot objects.
---

## STRICT FORMAT for reusable_prompt

The `reusable_prompt` field MUST use this concise section-based structure.


### Structure

```
Same prompt which was sent to comfyui generator

```

### Important

- Character/monster names must match exactly the names in REFERENCE blocks.
- Do NOT include technical metadata.
- Output ONLY the JSON array.