---
version: 1.0
agent: shared
priority: medium
description: JSON format rules for agent responses.
---

## JSON Format Rules

### Required fields for each shot object:
- `shot_id`: Unique identifier (e.g., "001", "002", "001a")
- `cinematic_description`: Full description of the action, framing, camera, lighting, emotions
- `reusable_prompt`: Concise section-based prompt (see STRICT FORMAT)
- `main_characters`: Array of character names involved in the shot
- `location`: Location name (must be consistent across shots)

### JSON structure rules:
- Use double quotes for all strings
- No trailing commas
- No comments inside JSON
- All field names in snake_case
- Empty arrays `[]` rather than null for missing character lists
- Empty strings `""` rather than null for missing text fields

### Common errors to avoid:
- Do NOT wrap JSON in markdown code blocks (```json ... ```)
- Do NOT add commas after the last element in an array or object
- Do NOT truncate JSON — ensure all brackets are properly closed