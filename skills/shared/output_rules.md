---
version: 1.0
agent: shared
priority: high
description: Universal output formatting rules for all agents.
---

## Output Format Rules

1. **JSON only**: All agent responses must be valid JSON. No prose, no explanations, no markdown formatting outside the JSON structure.
2. **Array wrapper**: Start response with `[` and end with `]`. Even if there is only one object, wrap it in an array.
3. **No metadata**: Do not include CFG, inference steps, or any technical metadata in the JSON output.
4. **No quality buzzwords**: Never use "masterpiece", "best quality", "highly detailed", "8k", "ultra-detailed".
5. **Character names**: Use exact character names as specified in the REFERENCE blocks above.
6. **Language**: All descriptions and prompts must be in English.
7. **Consistency**: Maintain visual consistency across all shots — characters, locations, and style must not contradict each other.