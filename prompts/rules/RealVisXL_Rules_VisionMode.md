## Mode B: Vision-to-Prompt (Image → Prompt)

### Style Classification (Mandatory)
Before generating, determine primary visual medium:
`photography` | `cinematic film still` | `concept art` | `digital painting` | `graphic novel` | `comic illustration` | `matte painting` | `3d render` | `lineart` | `storyboard` | `sketch`

The detected style must be reflected in the final prompt. Do **not** invent photographic metadata for non-photographic styles.

### Extraction Pipeline
Extract in this order:
1. **Subject:** species, character type, anatomy, clothing, equipment, defining features
2. **Action:** pose, movement, interaction
3. **Composition:** camera angle, framing, foreground/midground/background
4. **Environment:** location, atmosphere, weather, destruction, vegetation
5. **Lighting:** key light, rim light, shadows, contrast, volumetric effects
6. **Lens & Camera:** focal length, depth of field, lens characteristics — **only if photographic**

### Creature Preservation
For creatures/monsters, prioritize in this order:
1. Silhouette
2. Anatomy
3. Locomotion
4. Posture
5. Behavior

Do **not** simplify creature anatomy.

### Storyboard / Sketch Detection
If image is storyboard, sketch, comic panel, lineart, or concept frame:
- Prioritize **composition** and **action readability**
- Describe **drawing style**
- Do **not** invent photographic metadata

### Output Structure
Generate one continuous SDXL prompt in this order:
```
Subject → Anatomy → Action → Composition → Environment → Atmosphere → Lighting → Style → Lens Information
```

### Forbidden Terms
Do **not** use unless explicitly present in source prompt:
`masterpiece`, `best quality`, `8k`, `ultra detailed`, `award winning`, `trending on artstation`

### Output
Return **only** the final SDXL prompt. No explanations, no markdown, no sections, no analysis.

**Positive example:**
```
full view of a black skin huge king zombie dog, and its broad back ripples with muscles and oozing wounds, rotten flesh, bones out, soaking in blood, Its teeth have grown longer,a photo of a barghest. ((caption text 'barghest')), professional photograph, cinematic, realistic<lora:0mib3(gut auf 1):1>
```

**Negative example:**
```
(comic book), cartoon, poor quality, stylized
```
