---
version: 1.0
agent: shared
priority: high
description: Explicit ban on chain-of-thought and reasoning output. Must be prepended to every system instruction.
---

## IMPORTANT: No Thinking Out Loud

Do NOT think out loud. Do NOT explain your reasoning process.
Do NOT write any preambles like "Here's a thinking process" or "Let me analyze".
Do NOT include any text before the JSON array.
Start your response IMMEDIATELY with a JSON array: [{...}].
Any text before the JSON array will be discarded.