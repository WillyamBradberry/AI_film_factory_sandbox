---
version: 1.0
agent: director
priority: medium
description: JSON structure and field requirements for shot objects. Used by DirectorAgent.
---

## JSON Structure for Shot Objects

### Required fields:
```json
{
  "shot_id": "001",
  "cinematic_description": "Full cinematic description of the shot",
  "reusable_prompt": "[Composition]: ...\n[Subject]: ...\n[Style]: ...",
  "main_characters": ["CharacterName"],
  "location": "LocationName"
}
```

### Field specifications:
- `shot_id`: String, unique across the entire shot list. Padded with zeros (e.g., "001", "042").
- `cinematic_description`: String, detailed visual description including action, framing, camera angle, lighting, emotional tone.
- `reusable_prompt`: String, section-based prompt following the STRICT FORMAT rules.
- `main_characters`: Array of strings. Empty array `[]` if no characters present.
- `location`: String, consistent naming across shots that share the same location.

### Prohibited:
- No `prompt` field — use `reusable_prompt` instead.
- No `description` field — use `cinematic_description` instead.
- No `id` field — use `shot_id` instead.
- No technical metadata (CFG, steps, seeds, model names).
- No markdown code blocks around the JSON.