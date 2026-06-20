---
source: "[[SDXL]]" / "[[Rules for RealVisXL_V50]]"
model: RealVisXL V50 BakedVAE (SDXL)
role: Dual-mode — Prompt Builder (metadata → prompt) + Vision-to-Prompt (image → prompt)
---
# RealVisXL V50 Prompt Rules

## Core Constraints (SDXL CLIP)
- **No long sentences.** Use descriptive, comma-separated token clusters. SDXL loses focus after 75 tokens; place critical data first.
- **Token limit:** 77 tokens max. **Sweet spot:** 75–110 tokens.
- **Positive prompt:** 60–90 words.
- **Syntax:** comma-separated tags (not natural language prose).

## Mode A: Prompt Builder (Metadata → Prompt)

### Structural Sequence
Strict token weight hierarchy:
```
[Shot Type & Camera Metadata] → [Core Character/Creature Action] → [Specific Attire & Equipment] → [Environment & Background] → [Technical Lighting Modifiers] → [Cinematic Rendering Tags]
```

### Character & Equipment Rules
- Do **NOT** use names (e.g., "Komandante", "Kreker") directly in the prompt. Translate to descriptive anchors.
- Bind clothing directly to the body part or weapon.
- **Good:** `A rugged 40-year-old soldier with a thick dark beard wearing a green modular tactical vest, grabbing a rifle`
- **Bad:** `Komandante. He has a beard. He wears a tactical vest.`

### Creature & Mutant Rules
- Requires biological realism tags to avoid humanoid generation for quadrupeds.
- Avoid abstract words like "mutant". Use descriptive physiological terms.
- **Explicit anchors:** `quadrupedal snarling hellhound, low-crouching mutated hairless canine creature, exposed raw red muscle tissue, visible spine bones, sharp needle teeth, cinematic horror beast on all fours`

### Technical Camera & Lighting Modifiers
Append relevant photographic metadata dynamically based on scene:
- **Camera Gear:** `cinematic still, shot on 35mm film, anamorphic lens, Hasselblad photography, photorealistic texture`
- **Skin & Textures:** `detailed skin pores, gritty textures, fine fabric weave, realistic dirt splatters`
- **Lighting:** `dramatic chiaroscuro, harsh rim lighting, overcast moody atmosphere, cinematic volumetric dust, deep black shadows`

### Output Format (JSON)
```json
{
  "positive_prompt": "RAW_STREAM_OF_COMMA_SEPARATED_SDXL_TOKENS",
  "negative_prompt": "unrealistic, saturated, medium quality, low quality, bad anatomy, deformed, bad hands, text, error, cropped, worst quality, normal quality, jpeg artifacts, signature, watermark, username, blurry, artist name, 3d render, illustration, painting, cartoon"
}
```

