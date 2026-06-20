"""
pipeline/prompt_refactorer.py — AI-Driven Prompt Refactoring and Optimization.

Adapts, cleans up, and optimizes prompts based on model skills (Flux/SDXL) 
and shot context (camera, characters, etc.).
"""

import os
import re
from typing import Optional, Dict
from pipeline.load_prompt import load_prompt
from pipeline.ai_provider import LLMProvider
from pipeline.shot_serializer import load_shot_json, save_shot_json


class PromptRefactorer:
    """Handles context-aware prompt adaptation using external model rules."""

    def __init__(self, base_dir: str, app_config: dict = None):
        self.base_dir = base_dir
        self.app_config = app_config or {}
        provider = self.app_config.get("providers", {}).get("text_generation", "lm_studio")
        self.llm_provider = LLMProvider(self.app_config)

        self.model_rules = {
            "flux2": {"max_tokens": 250, "style_weight": "high", "block_structure": True},
            "sdxl": {"max_tokens": 75, "style_weight": "medium", "block_structure": False},
        }

    def _get_skill_path(self, target_model: str) -> str:
        if "sdxl" in target_model.lower():
            return os.path.join(self.base_dir, "prompts", "rules", "RealVisXL_Rules.md")
        return os.path.join(self.base_dir, "prompts", "rules", "FLUX.2-Klein-Prompt-Rules.md")

    def get_model_limits(self, model_name: str) -> Dict:
        return self.model_rules.get(model_name.lower(), self.model_rules["flux2"])

    def refactor_shot_prompt(self, shot_id: str, episode_folder: str, current_model: str = "flux2") -> Optional[str]:
        provider = self.app_config.get("providers", {}).get("text_generation", "lm_studio")
        
        if provider == "lm_studio" or provider == "gemini_fallback":
            temp_provider = LLMProvider(self.app_config)
            if not temp_provider._is_lm_studio_available(timeout=3):
                if self.app_config.get("auto_start_lm_studio", True):
                    if not temp_provider._ensure_lm_studio_available(timeout=60):
                        return None
                else:
                    return None
            
            model_name = self.app_config.get("lm_studio_model", "qwen3.6-35b-a3b")
            if model_name:
                from pipeline.lm_studio_client import LMStudioClient
                lm_client = LMStudioClient(
                    base_url=self.app_config.get("lm_studio_api_url", "http://127.0.0.1:1234"),
                    launch_path=self.app_config.get("lm_studio_path") if self.app_config.get("auto_start_lm_studio", True) else None,
                )
                if not lm_client.ensure_model_loaded(model_name, timeout=120):
                    return None

        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        shot = load_shot_json(shots_dir, shot_id)
        if not shot:
            return None

        prompt_data = shot.get("prompt", {})
        active_type = prompt_data.get("active", "generated")
        current_text = prompt_data.get(active_type, "") or prompt_data.get("generated", "")
        if not current_text:
            current_text = shot.get("cinematic_description", "")
        if not current_text.strip():
            return None

        skill_path = self._get_skill_path(current_model)
        system_instruction = load_prompt(skill_path)
        if not system_instruction:
            return None

        camera = shot.get("camera", "").lower()
        if any(x in camera for x in ["close-up", "portrait", "extreme close-up"]):
            camera_override = "\n- CAMERA OVERRIDE (CLOSE-UP): Do NOT describe legs, shoes, trousers, or lower body."
        elif any(x in camera for x in ["wide", "establishing", "extreme wide"]):
            camera_override = "\n- CAMERA OVERRIDE (WIDE SHOT): Do NOT describe fine facial details."
        else:
            camera_override = ""

        system_instruction += camera_override + "\n- STYLE GUARDRAIL: Remove specific color names if monochrome.\n- SAFETY: Prevent character merging."

        user_message = f"INPUT PROMPT TO CLEAN:\n\n{current_text}\n\nCamera: {shot.get('camera', 'Unknown')}\nCharacters: {', '.join(shot.get('main_characters', []))}"

        try:
            response = self.llm_provider.generate_text(system_instruction=system_instruction, prompt=user_message)
            if not response:
                return None
            
            extracted = self._extract_prompt_from_response(response)
            return self._clean_markdown_output(extracted)
        except Exception as e:
            print(f"[-] AI Refactoring Error: {e}")
            return None

    @staticmethod
    def _clean_markdown_output(text: str) -> str:
        if not text:
            return ""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    @staticmethod
    def _extract_prompt_from_response(response: str) -> str:
        """
        Extracts the actual prompt from LLM response that contains 
        thinking process, analysis, and other metadata.
        
        Handles:
        - Full JSON wrapper from API (parses JSON properly via json.JSONDecoder)
        - Thinking process inside content
        - Multiple draft iterations inside thinking
        - Final output after markers like [Proceeds], [Output Generation]
        """
        if not response or not response.strip():
            return ""
        
        text = response.strip()
        
        # === STEP 1: Parse JSON API response to extract content field ===
        # The log output wraps the JSON response in [INFO] lines
        try:
            json_start = text.find('{')
            if json_start != -1:
                decoder = json.JSONDecoder()
                json_str = text[json_start:]
                data, _ = decoder.raw_decode(json_str)
                
                if 'choices' in data and len(data['choices']) > 0:
                    message = data['choices'][0].get('message', {})
                    content = message.get('content', '')
                    if content:
                        text = content
        except Exception:
            pass  # Not a JSON response, use text as-is
        
        # === STEP 2: Find the final output after thinking markers ===
        # LLM outputs thinking process, then final prompt after markers
        # We look for the LAST occurrence and take everything after
        
        output_markers = [
            r'\[Proceeds\]\s*\n\n',           # [Proceeds]\n\n
            r'\[Output Generation\].*?\n\n',    # [Output Generation] -> *Proceeds*\n\n
            r'Output matches response\.\s*\n\s*\[Proceeds\]\s*\n\n',
            r'Output matches response\.✅\s*\n\s*\[Proceeds\]\s*\n\n',
            r'Output generation\.\s*\n\n',
            r'\*\(Self-Correction.*?\)\*\s*\n',
            r'Text to output:\s*\n',
        ]
        
        last_marker_end = -1
        for marker in output_markers:
            matches = list(re.finditer(marker, text, re.DOTALL | re.IGNORECASE))
            if matches:
                last_marker_end = max(last_marker_end, matches[-1].end())
        
        if last_marker_end > 0:
            prompt = text[last_marker_end:].strip()
        else:
            # Fallback: no markers found
            prompt = text
        
        # === STEP 3: Clean up trailing noise ===
        prompt = re.sub(r'",\s*"reasoning_content".*$', '', prompt, flags=re.DOTALL)
        prompt = re.sub(r'\\",\s*\\"reasoning_content\\".*$', '', prompt, flags=re.DOTALL)
        prompt = re.sub(r'\\n\s*}$', '', prompt)
        
        # === STEP 4: Remove trailing thinking artifacts ===
        trailing_noise = [
            r'\n\n\*\(Self-Correction.*?\)\*.*$',
            r'\n\nWord count:.*$',
            r'\n\nI will output exactly.*$',
            r'\n\nAll constraints met\.✅.*$',
            r'\n\nOutput matches response.*$',
            r'\n\n\[Proceeds\].*$',
            r'\n\n\*Note:.*$',
            r'\n\n\(Note:.*$',
        ]
        for pattern in trailing_noise:
            prompt = re.sub(pattern, '', prompt, flags=re.DOTALL | re.IGNORECASE)
        
        # === STEP 5: Extract from JSON if prompt is JSON ===
        try:
            json_match = re.search(r'\{[\s\S]*?"positive_prompt"[\s\S]*?\}', prompt)
            if json_match:
                data = json.loads(json_match.group())
                if 'positive_prompt' in data:
                    return data['positive_prompt']
                if 'prompt' in data:
                    return data['prompt']
        except:
            pass
        
        # === STEP 6: Extract from code block if present ===
        code_match = re.search(r'```(?:\w+)?\n(.*?)\n```', prompt, re.DOTALL)
        if code_match:
            inner = code_match.group(1).strip()
            try:
                data = json.loads(inner)
                if 'positive_prompt' in data:
                    return data['positive_prompt']
                if 'prompt' in data:
                    return data['prompt']
            except:
                return inner
        
        return prompt.strip()

    def apply_refactored_result(self, shot_id: str, episode_folder: str, new_prompt: str) -> bool:
        shots_dir = os.path.join(self.base_dir, "storyboard", "shots", episode_folder)
        shot = load_shot_json(shots_dir, shot_id)
        if not shot:
            return False
        if "prompt" not in shot:
            shot["prompt"] = {}
        shot["prompt"]["generated"] = new_prompt
        shot["prompt"]["active"] = "generated"
        shot["status"] = "complete"
        save_shot_json(shots_dir, shot)
        return True