---
version: 1.0
priority: critical
description: Shot-sensitive character/monster description rules. Shared across all models.
---

## SHOT-SENSITIVE CHARACTER DESCRIPTION

Character descriptions MUST be filtered by visible body area.
This rule applies to BOTH the Director (LLM output) AND the PromptBuilder (final prompt assembly).

### Shot Type → Visible Body Area

**Extreme Close-Up (ECU):**
- Head, face, eyes, hair ONLY.
- Never describe clothing, equipment, hands, or legs.

**Close-Up (CU):**
- Head, face, neck, shoulders, hair.
- Never describe clothing below the neck or equipment.

**Medium Close-Up (MCU):**
- Head, face, neck, shoulders, chest, upper torso.
- Only equipment visible in frame (e.g. radio on shoulder).

**Medium Shot (MS):**
- Head, torso, arms, visible equipment only.
- No boots, no belt details unless clearly in frame.

**American / Cowboy Shot:**
- Head, torso, belt, upper legs, visible equipment.
- No boots or feet details.

**Full Body:**
- Full outfit description from head to toe.

**Extreme Wide Shot (EWS):**
- Minimal silhouette description only.
- No clothing details, no facial features.

### Rule
NEVER describe clothing or equipment outside the visible frame.
If a body part is NOT visible in the shot, its description MUST NOT appear in the prompt.

---

## MONSTER LOCK (ANTI-HYBRID)

- Animal mutants (hellhounds, hellcats, bargests) MUST use quadrupedal terms:
  'quadrupedal predators', 'beasts on all fours', 'low-crouching creature'.
- NEVER let descriptions sit adjacent to human attire in a way that implies a hybrid.
- NEVER attach human clothing descriptions (boots, vest, shirt) to animal/monster characters.
- If a character is described as a quadrupedal beast, do NOT add human body parts.

---

## IDENTITY LOCK (ANTI-GHOST)

- Every character in `main_characters` MUST exist in the screenplay's character list.
- Do NOT invent new characters. Do NOT add unnamed extras.
- If a character appears alone in a scene, describe ONLY that character.
- Do NOT duplicate a character by describing the same person with different phrasing.