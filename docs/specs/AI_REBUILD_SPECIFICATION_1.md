1# SYSTEM SPECIFICATION: AI REBUILD (PROMPT REFACTORING) FOR CLINE

This specification outlines the step-by-step migration of the prompt reconstruction pipeline from legacy string-concatenation to a fully context-aware, LLM-driven prompt refactoring engine. Follow these 4 blocks in sequence.

## BLOCK 1: Create `pipeline/prompt_refactorer.py`

### Goal:

Build a standalone module that loads rendering-model-specific prompt rules, gathers camera and character context, and runs a localized refinement query via `ai_provider.py` (or your active LLM client).

### Step-by-Step Task for Agent:

1. Create a new file at `pipeline/prompt_refactorer.py`.
2. Implement the `PromptRefactorer` class.    
3. Integrate with `pipeline/load_prompt.py` to read rules from `prompts/rules/FLUX.2-Klein-Prompt-Rules.md` or `prompts/rules/RealVisXL_Rules.md` based on the current shot's model.
4. Parse the active shot context (e.g., if shot has a `Close-up` camera framing, append instructions to remove descriptions of shoes/legs. If wide shot, strip fine facial details). 
5. Ensure robust safety controls to stop multi-character blending and prevent animal mutants from morphing into humanoids (enforcing "quadrupedal" terms).    

### Reference Code Template:

```
"""
pipeline/prompt_refactorer.py — AI-Driven Prompt Refactoring and Optimization.
Adapts, cleans up, and optimizes prompts based on model skills (Flux/SDXL) and camera context.
"""

import os
import json
from typing import Optional
from pipeline.load_prompt import load_prompt

# Adjust imports to match your active LLM provider class (e.g., LMStudioClient or AIProvider)
from pipeline.ai_provider import AIPromptProvider 

class PromptRefactorer:
    """Handles context-aware prompt adaptation using system skills."""

    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.ai_provider = AIPromptProvider() # Interfaces with LM Studio / Gemini

    def _get_skill_path(self, target_model: str) -> str:
        """Determines matching skill file from prompts/rules/ directory."""
        if "sdxl" in target_model.lower():
            return os.path.join(self.base_dir, "prompts", "rules", "RealVisXL_Rules.md")
        return os.path.join(self.base_dir, "prompts", "rules", "FLUX.2-Klein-Prompt-Rules.md")

    async def refactor_shot_prompt(
        self, 
        shot_data: dict, 
        current_model: str = "flux2"
    ) -> Optional[str]:
        """
        Loads matching external skill, applies camera rules, compiles 
        character context, and uses the LLM to refine the prompt.
        """
        # 1. Load System Skill Prompt
        skill_path = self._get_skill_path(current_model)
        try:
            system_instruction = load_prompt(skill_path)
        except Exception as e:
            print(f"[-] Failed to load system skill from {skill_path}: {e}")
            return None

        # 2. Extract Shot Framing/Camera Context
        camera = shot_data.get("camera", "").lower()
        camera_override_rules = ""
        if "close-up" in camera or "portrait" in camera or "extreme close-up" in camera:
            camera_override_rules = (
                "\n- CAMERA OVERRIDE: This is a CLOSE-UP frame. "
                "Do NOT describe legs, shoes, trousers, or lower body garments. "
                "Focus purely on facial features, expression, headwear, and upper-shoulder attire."
            )
        elif "wide" in camera or "establishing" in camera or "extreme wide" in camera:
            camera_override_rules = (
                "\n- CAMERA OVERRIDE: This is a WIDE/ESTABLISHING shot. "
                "Do NOT describe fine facial micro-expressions, skin pores, or small eye details. "
                "Focus on general silhouettes, posture, clothing layout, scale, and environments."
            )

        # 3. Add Custom Color Constraint Guardrails
        color_guardrail = (
            "\n- STYLE GUARDRAIL: If the requested style dictates monochrome, sketch, lineart, "
            "or a restricted limited-color palette, BAN all chromatic color words (e.g. green vest, red cap, blue jeans) "
            "from clothing/elements and replace them with value-neutral tone descriptors "
            "(e.g. dark-toned vest, light-grey cap, charcoal trousers) to prevent unwanted color injection."
        )

        system_instruction += camera_override_rules + color_guardrail

        # 4. Determine Input Text (edited prompt takes priority over generated)
        prompt_info = shot_data.get("prompt", {})
        active_type = prompt_info.get("active", "generated")
        current_text = prompt_info.get(active_type, "") or prompt_info.get("generated", "")

        if not current_text:
            current_text = shot_data.get("cinematic_description", "")

        # 5. Build Final Synthesis Query
        user_message = f"INPUT PROMPT TO CLEAN AND REFACTOR:\n{current_text}"

        try:
            response = await self.ai_provider.call_async(
                system=system_instruction,
                prompt=user_message,
                temperature=0.1 # Lock token consistency
            )
            
            # Post-processing cleanup (stripping markdown code blocks if any)
            cleaned_text = response.replace("```text", "").replace("```", "").strip()
            return cleaned_text
        except Exception as e:
            print(f"[-] AI Refactoring API Error: {e}")
            return None
```

