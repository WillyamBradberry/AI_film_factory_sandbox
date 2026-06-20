1. Новый модуль: prompt_refactorer.py
Этот файл отвечает за работу с правилами моделей и отправку запроса в локальный ИИ. Он анализирует текущее состояние кадра (камеру, персонажей) и формирует инструкцию для ЛЛМ.

Создайте файл: AI_Film_Factory_Sandbox/pipeline/prompt_refactorer.py

```python

"""
prompt_refactorer.py — AI-Driven Prompt Optimization and Refactoring.

Uses local LLM (via ai_provider) to adapt, clean up, and optimize prompts 
based on specific model rules (Flux2/SDXL) and camera context.
"""

import os
import json
from typing import Optional
from pipeline.ai_provider import AIPromptProvider # Assume this exists or use lm_studio_client
from pipeline.shot_serializer import load_shot_json, save_shot_json


class PromptRefactorer:
    """Handles AI-driven prompt adaptation."""

    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.ai_provider = AIPromptProvider() # Ensure this handles local LM Studio if configured
        
        # Config for model token limits (example values, can be moved to config.json)
        self.model_rules = {
            "flux2": {"max_tokens": 250, "style_weight": "high", "block_structure": True},
            "sdxl":   {"max_tokens": 75,  "style_weight": "medium", "block_structure": False},
        }

    def get_model_limits(self, model_name: str) -> dict:
        return self.model_rules.get(model_name, self.model_rules["flux2"])

    async def refactor_shot_prompt(self, shot_id: str, episode_folder: str, current_model: str = "flux2") -> Optional[str]:
        """
        1. Loads shot JSON (takes active prompt or merges generated+edited).
        2. Sends to LLM with context and model rules.
        3. Returns optimized text.
        """
        
        # --- 1. Load Context & Content ---
        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        shot = load_shot_json(shots_dir, shot_id)
        if not shot: return None

        # Determine what to refactor
        prompt_data = shot.get("prompt", {})
        active_type = prompt_data.get("active", "generated")
        
        # Logic: If user edited it -> optimize the edit. 
        # If user left it empty or wrote instructions -> use generated as base + apply edits.
        current_text = prompt_data.get(active_type, "")
        original_generated = prompt_data.get("generated", "")
        
        if not current_text and original_generated:
            current_text = original_generated

        context_info = {
            "shot_id": shot.get("shot_id"),
            "camera": shot.get("camera", "Unknown"),
            "location": shot.get("location", "Unknown"),
            "characters": ", ".join(shot.get("main_characters", [])),
            "description": shot.get("cinematic_description", "")
        }

        # --- 2. Prepare Prompt for LLM ---
        limits = self.get_model_limits(current_model)
        
        system_instruction = f"""
You are an expert ComfyUI prompt engineer specialized in {current_model}. 
Your goal is to clean, optimize, and adapt the provided text without losing meaning.

RULES:
1. MAX TOKENS: Strictly adhere to ~{limits['max_tokens']} tokens (approx words).
2. MODEL RULES ({current_model}):
   - Remove "garbage" tags (blurry, bad anatomy if not needed for negative prompt).
   - Flatten block structure [Scene] -> continuous text unless specified otherwise.
   - Remove duplicate descriptions of the same object.
3. CONTEXT AWARENESS: 
   - Camera Type: "{context_info['camera']}". 
     * If Close-up/Portrait: Do NOT describe legs, shoes, or full body clothing. Focus on face/head.
     * If Wide Shot: Do NOT describe facial micro-expressions. Focus on silhouette and environment.
4. CHARACTER CONSISTENCY: Keep names exact. DO NOT add/remove features (e.g., do not add a beard if there isn't one).

INPUT TEXT TO OPTIMIZE:
""" + current_text

        # --- 3. Call AI (Async) ---
        try:
            print(f"[Refactorer] Optimizing shot {shot_id} for {current_model}...")
            
            # Assuming ai_provider has an async interface or we wrap it
            response = await self.ai_provider.call_async(
                prompt=system_instruction,
                temperature=0.3, # Low temp for consistency
                max_tokens=limits['max_tokens'] * 2 # Allow LLM to output more than limit to see reasoning if needed
            )
            
            # Clean up response (remove markdown code blocks if present)
            optimized_text = response.replace("```text", "").replace("```", "").strip()
            
            return optimized_text

        except Exception as e:
            print(f"[-] Refactorer AI Error: {e}")
            return None


    def apply_refactored_result(self, shot_id: str, episode_folder: str, new_prompt: str):
        """Save the result back to JSON."""
        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        shot = load_shot_json(shots_dir, shot_id)
        
        if not shot: return

        # Update prompt block
        if "prompt" not in shot:
            shot["prompt"] = {}
            
        shot["prompt"]["generated"] = new_prompt  # AI result goes to generated (canonical)
        shot["prompt"]["active"] = "generated"     # Switch active view to the optimized one
        
        # Reset status so it knows image needs regenerating if prompt changed significantly? 
        # Or keep as is. Let's set to regenerate so user sees new result immediately.
        shot["status"] = "regenerate" 

        save_shot_json(shots_dir, shot)

```

---