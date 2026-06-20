"""
ShotManager — manages shot statuses and targeted rebuild/regenerate/recreate.

Status model:
    complete     — shot is fully done (prompt + image)
    rebuild      — regenerate prompt only (keeps image)
    regenerate   — regenerate image only (keeps prompt)
    recreate     — full recreate: prompt + image

Functions:
    rebuild_prompt(shot_id, episode)     — calls PromptBuilder for one shot
    regenerate_image(shot_id, episode)   — calls ComfyUI for one shot
    recreate_shot(shot_id, episode)      — rebuild + regenerate
    checkup(episode)                     — scans all shots, auto-runs by status
    healthcheck(episode)                 — verifies analysis vs existing shots
"""

import os
import re
import json
import glob
import uuid
from typing import Optional

import asyncio

from pipeline.prompt_builder import PromptBuilder
from pipeline.prompt_refactorer import PromptRefactorer
from pipeline.comfy_client import ComfyUIClient
from pipeline.style_loader import load_style_from_template
from pipeline.server_utils import draft_name_to_analysis_filename
from pipeline.shot_serializer import load_shot_json, save_shot_json, ensure_status_field, load_all_shots

STATUS_COMPLETE = "complete"
STATUS_REBUILD = "rebuild"
STATUS_REGENERATE = "regenerate"
STATUS_RECREATE = "recreate"

VALID_STATUSES = {STATUS_COMPLETE, STATUS_REBUILD, STATUS_REGENERATE, STATUS_RECREATE}

TARGET_GRAPHICS_MODEL = "flux-2-klein-9b-fp8.safetensors"


def _shots_base(base_dir: str) -> str:
    """Return the base shots directory."""
    return os.path.join(base_dir, "storyboard", "shots")


def _episode_shots_dir(base_dir: str, episode_folder: str) -> str:
    """Return the shots directory for a specific episode."""
    return os.path.join(_shots_base(base_dir), episode_folder)


def _load_shots_list(base_dir: str, episode_folder: str) -> list[dict]:
    """Load all shots from an episode directory (delegates to serializer)."""
    return load_all_shots(base_dir, episode_folder)


def _parse_shot_md(md_path: str) -> Optional[dict]:
    """Parse a shot .md file into a shot dict."""
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return None

    shot = {"shot_id": "???"}

    # Extract YAML frontmatter
    fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if fm_match:
        yaml_text = fm_match.group(1)
        for line in yaml_text.splitlines():
            # shot_id: "001"
            m = re.match(r'^shot_id:\s*"([^"]+)"', line)
            if m:
                shot["shot_id"] = m.group(1)
                continue
            # location: "Ruined Garage"
            m = re.match(r'^location:\s*"([^"]*)"', line)
            if m:
                shot["location"] = m.group(1)
                continue
            # status: complete
            m = re.match(r'^status:\s*(\w+)', line)
            if m and m.group(1) in VALID_STATUSES:
                shot["status"] = m.group(1)
                continue
            # characters: - "[[Komandante]]"
            m = re.match(r'^\s*-\s*"\[\[([^\]]+)\]\]"', line)
            if m:
                shot.setdefault("main_characters", []).append(m.group(1))
                continue

    # Extract description
    desc_match = re.search(r"### 🎬 Режиссерское описание\n(.+?)(?=\n###|\Z)", content, re.DOTALL)
    if desc_match:
        shot["cinematic_description"] = desc_match.group(1).strip()

    # Extract final_prompt
    prompt_match = re.search(r"### ✏️.*?\n```text\n(.*?)```", content, re.DOTALL)
    if prompt_match:
        shot["final_prompt"] = prompt_match.group(1).strip()

    # Default status
    if "status" not in shot:
        shot["status"] = STATUS_COMPLETE

    return shot if shot.get("shot_id") != "???" else None


def _get_episode_from_review(base_dir: str) -> Optional[str]:
    """Try to auto-detect the episode folder from prompts_review.md in any episode.

    Returns the first episode folder found, or None.
    """
    shots_base = _shots_base(base_dir)
    if not os.path.isdir(shots_base):
        return None

    # Look for any episode folder with prompts_review.md
    for item in os.listdir(shots_base):
        episode_dir = os.path.join(shots_base, item)
        if os.path.isdir(episode_dir):
            review_path = os.path.join(episode_dir, "prompts_review.md")
            if os.path.exists(review_path):
                return item

    return None


def _get_from_analysis(base_dir: str, draft_filename: str) -> Optional[list[dict]]:
    """Try to extract shot list from the analysis file."""
    analysis_filename = draft_name_to_analysis_filename(draft_filename)
    analysis_path = os.path.join(_shots_base(base_dir), analysis_filename)
    if not os.path.exists(analysis_path):
        return None

    try:
        with open(analysis_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return None

    # Parse shots from analysis markdown
    shots = []
    current_shot = None
    for line in content.splitlines():
        m = re.match(r"^## Кадр\s+(\S+)", line)
        if m:
            if current_shot:
                shots.append(current_shot)
            current_shot = {"shot_id": m.group(1)}
            continue
        if current_shot:
            m = re.match(r"^\*\*Локация:\*\*\s*(.*)", line)
            if m:
                current_shot["location"] = m.group(1)
                continue
            m = re.match(r"^\*\*Персонажи:\*\*\s*(.*)", line)
            if m:
                chars = [c.strip() for c in m.group(1).split(",") if c.strip()]
                current_shot["main_characters"] = chars
                continue

    if current_shot:
        shots.append(current_shot)

    return shots if shots else None


class ShotManager:
    """Manages targeted rebuild/regenerate/recreate of shots."""

    def __init__(self, base_dir: str, config: Optional[dict] = None):
        self.base_dir = base_dir
        self.config = config or {}
        self.prompt_builder = PromptBuilder(base_dir, config)
        self.refactorer = PromptRefactorer(base_dir)

        # Lazy ComfyUI client init
        self._comfy: Optional[ComfyUIClient] = None

    @property
    def comfy(self) -> ComfyUIClient:
        if self._comfy is None:
            self._comfy = ComfyUIClient(
                server_address=self.config.get("comfyui_api_url", "http://127.0.0.1:8188"),
                comfyui_path=self.config.get("comfyui_path"),
                auto_start=self.config.get("auto_start_comfyui", True),
                launcher_path=self.config.get("comfyui_launcher_path"),
            )
        return self._comfy

    async def rebuild_prompt(self, shot_id: str, episode_folder: str) -> bool:
        """
        Asynchronously parses the current shot configuration, adapts 
        its text via prompt refactorer, and updates shot storage.
        """
        shots_dir = _episode_shots_dir(self.base_dir, episode_folder)
        shot_data = self._load_single_shot(shots_dir, shot_id)
        if not shot_data:
            print(f"[-] ShotManager: Failed to load shot metadata for {shot_id}")
            return False

        # Determine target pipeline model (fallback to flux2)
        current_model = shot_data.get("render_pipeline", {}).get("current_model", "flux2")

        # Execute AI Refactoring
        try:
            optimized_prompt = await self.refactorer.refactor_shot_prompt(shot_id, episode_folder, current_model)
            if not optimized_prompt:
                print(f"[-] ShotManager: Prompt refactoring returned empty for {shot_id}")
                return False
        except Exception as e:
            print(f"[-] ShotManager: AI refactoring failed for {shot_id}: {e}")
            return False

        # Apply structural changes to prompt object
        if "prompt" not in shot_data:
            shot_data["prompt"] = {}

        shot_data["prompt"]["generated"] = optimized_prompt
        shot_data["prompt"]["active"] = "generated"
        shot_data["status"] = "regenerate" # Queue for rendering automatically

        # Save back to shot.json
        self._save_shot(shots_dir, shot_data)
        print(f"[+] ShotManager: Shot {shot_id} successfully rebuilt for {current_model}.")
        return True

    def regenerate_image(self, shot_id: str, episode_folder: str,
                          model: Optional[str] = None,
                          style: Optional[str] = None) -> bool:
        """Regenerate only the image for a shot.

        Uses ComfyUI to regenerate the image.
        The shot must have final_prompt already set.

        Args:
            shot_id: Shot ID to regenerate.
            episode_folder: Episode folder name.
            model: Model name (e.g. 'flux2', 'sdxl'). If None, uses shot's current_model.
            style: Style profile ID. If None, uses shot's current style.

        Returns:
            True if successful.
        """
        print(f"[ShotManager] regenerate_image called: shot={shot_id}, model={model}, style={style}", flush=True)
        shots_dir = _episode_shots_dir(self.base_dir, episode_folder)
        shot = self._load_single_shot(shots_dir, shot_id)

        if not shot:
            print(f"[-] [ShotManager] Shot {shot_id} not found in {episode_folder}")
            return False

        prompt_block = shot.get("prompt", {})
        active = prompt_block.get("active", "generated")
        final_prompt = prompt_block.get(active, prompt_block.get("generated", ""))
        if not final_prompt:
            final_prompt = shot.get("final_prompt", "")

        if not final_prompt:
            print(f"[-] [ShotManager] Shot {shot_id} has no prompt. Run rebuild first.")
            return False

        print(f"[~] [ShotManager] Regenerating image for shot {shot_id}...")
        print(f"[ShotManager] Final prompt length: {len(final_prompt)}", flush=True)

        # Use provided model/style or fall back to shot config
        if model is None:
            model = shot.get("render_pipeline", {}).get("current_model", "flux2")
        if style is None:
            style = shot.get("style", {}).get("profile_id", "silhouette")

        print(f"[ShotManager] Using model={model}, style={style}", flush=True)

        # Generate a unique filename for this regeneration.
        # We keep the base name + model/style tag for readability, but append a UUID suffix
        # so every regeneration produces a new file instead of overwriting the previous one.
        regen_uuid = uuid.uuid4().hex[:8]
        model_short = model
        style_short = style.replace(" ", "_")
        suffix_tag = f"_{model_short}_{style_short}"
        img_filename = f"shot_{shot_id}{suffix_tag}_regen_{regen_uuid}.png"
        img_path = os.path.join(shots_dir, img_filename)

        print(f"[ShotManager] Output path: {img_path}", flush=True)

        # Load style block using style_loader
        # Map style profile to a style template name
        try:
            style_block = load_style_from_template(style)
            print(f"[ShotManager] Style block loaded, keys: {list(style_block.keys()) if isinstance(style_block, dict) else 'N/A'}", flush=True)
        except Exception:
            print(f"[~] [ShotManager] Style '{style}' not found, using default")
            style_block = load_style_from_template(self.config.get("target_style", "Terminator 1"))

        # Map model short name to actual model filename
        model_filename = self.config.get("graphics_model", TARGET_GRAPHICS_MODEL)
        if model == "sdxl":
            model_filename = self.config.get("sdxl_model", "realvisxl_v50.safetensors")

        print(f"[ShotManager] Model filename: {model_filename}", flush=True)
        print(f"[ShotManager] Calling ComfyUI generate_image...", flush=True)

        # Generate
        gen_result = self.comfy.generate_image(
            prompt=final_prompt,
            shot_id=shot_id,
            output_path=img_path,
            model_name=model_filename,
            style_block=style_block,
        )

        if not gen_result.get("success"):
            print(f"[-] [ShotManager] Image regeneration failed for shot {shot_id}: {gen_result.get('error')}")
            return False

        shot["status"] = STATUS_COMPLETE
        shot["generated_image"] = img_filename

        # Update v2 render_pipeline
        if "render_pipeline" not in shot:
            shot["render_pipeline"] = {}
        shot["render_pipeline"]["current_model"] = model
        if "stage_b_final" not in shot["render_pipeline"]:
            shot["render_pipeline"]["stage_b_final"] = {}
        shot["render_pipeline"]["stage_b_final"]["image_file"] = img_filename
        shot["render_pipeline"]["stage_b_final"]["status"] = "complete"

        # Update style
        if "style" not in shot:
            shot["style"] = {}
        shot["style"]["profile_id"] = style

        self._save_shot(shots_dir, shot)
        self._update_md_card(shots_dir, shot)

        print(f"[+] [ShotManager] Image regenerated for shot {shot_id} (model={model}, style={style})")
        return True

    async def recreate_shot(self, shot_id: str, episode_folder: str,
                       model: Optional[str] = None,
                       style: Optional[str] = None) -> bool:
        """Full recreate: rebuild prompt + regenerate image.

        Args:
            shot_id: Shot ID to recreate.
            episode_folder: Episode folder name.
            model: Model name for regeneration.
            style: Style profile ID for regeneration.

        Returns:
            True if both steps succeeded.
        """
        print(f"[~] [ShotManager] Full recreate for shot {shot_id}...")

        # Update model/style in shot before rebuild
        if model or style:
            shots_dir = _episode_shots_dir(self.base_dir, episode_folder)
            shot = self._load_single_shot(shots_dir, shot_id)
            if shot:
                if model:
                    shot.setdefault("render_pipeline", {})["current_model"] = model
                if style:
                    shot.setdefault("style", {})["profile_id"] = style
                self._save_shot(shots_dir, shot)

        if not await self.rebuild_prompt(shot_id, episode_folder):
            return False
        if not self.regenerate_image(shot_id, episode_folder, model=model, style=style):
            return False

        # Mark as complete
        shots_dir = _episode_shots_dir(self.base_dir, episode_folder)
        shot = self._load_single_shot(shots_dir, shot_id)
        if shot:
            shot["status"] = STATUS_COMPLETE
            self._save_shot(shots_dir, shot)
            self._update_md_card(shots_dir, shot)

        print(f"[+] [ShotManager] Shot {shot_id} fully recreated")
        return True

    async def checkup(self, episode_folder: str) -> dict[str, int]:
        """Scan all shots by status and auto-trigger rebuild/regenerate/recreate.

        Args:
            episode_folder: Episode folder name.

        Returns:
            Dict with counts: {total, complete, rebuild, regenerate, recreate, errors}
        """
        print(f"[+] [ShotManager] Running checkup on {episode_folder}...")

        shots_list = _load_shots_list(self.base_dir, episode_folder)
        if not shots_list:
            print(f"[-] [ShotManager] No shots found in {episode_folder}")
            return {"total": 0, "complete": 0, "rebuild": 0, "regenerate": 0, "recreate": 0, "errors": 0}

        counts = {"total": len(shots_list), "complete": 0, "rebuild": 0, "regenerate": 0, "recreate": 0, "errors": 0}

        for shot in shots_list:
            sid = shot.get("shot_id", "???")
            status = shot.get("status", STATUS_COMPLETE)

            if status == STATUS_COMPLETE:
                counts["complete"] += 1
                print(f"  [ ] Shot {sid}: complete (skip)")
                continue

            if status == STATUS_REBUILD:
                counts["rebuild"] += 1
                success = await self.rebuild_prompt(sid, episode_folder)
                if success:
                    print(f"  [✓] Shot {sid}: rebuild → regenerate (needs image)")
                    # Status is now REGENERATE
                else:
                    counts["errors"] += 1
                    print(f"  [✗] Shot {sid}: rebuild failed")

            elif status == STATUS_REGENERATE:
                counts["regenerate"] += 1
                success = self.regenerate_image(sid, episode_folder)
                if success:
                    print(f"  [✓] Shot {sid}: regenerate → complete")
                else:
                    counts["errors"] += 1
                    print(f"  [✗] Shot {sid}: regenerate failed")

            elif status == STATUS_RECREATE:
                counts["recreate"] += 1
                success = self.recreate_shot(sid, episode_folder)
                if success:
                    print(f"  [✓] Shot {sid}: recreate → complete")
                else:
                    counts["errors"] += 1
                    print(f"  [✗] Shot {sid}: recreate failed")

        print(f"\n[+] [ShotManager] Checkup complete:")
        print(f"    Total: {counts['total']}, Complete: {counts['complete']}, "
              f"Rebuilt: {counts['rebuild']}, Regenerated: {counts['regenerate']}, "
              f"Recreated: {counts['recreate']}, Errors: {counts['errors']}")

        return counts

    def healthcheck(self, episode_folder: Optional[str] = None) -> dict:
        """Verify analysis consistency with existing shots.

        Checks:
        1. Full Scenario Analysis file exists
        2. All shots mentioned in analysis have corresponding files
        3. Characters and locations match

        Args:
            episode_folder: Episode folder. If None, auto-detect from review file.

        Returns:
            Dict with health status and report messages.
        """
        print(f"[+] [ShotManager] Running healthcheck...")

        results = {
            "analysis_exists": False,
            "shots_in_analysis": 0,
            "shots_on_disk": 0,
            "matching": 0,
            "missing_from_disk": [],
            "missing_from_analysis": [],
            "character_mismatches": [],
            "location_mismatches": [],
            "status": "unknown",
        }

        # Auto-detect episode if not specified
        if episode_folder is None:
            episode_folder = _get_episode_from_review(self.base_dir)
            if episode_folder:
                print(f"[~] [ShotManager] Auto-detected episode: {episode_folder}")
            else:
                # Try to find any episode folder
                shots_base = _shots_base(self.base_dir)
                if os.path.isdir(shots_base):
                    for item in os.listdir(shots_base):
                        item_path = os.path.join(shots_base, item)
                        if os.path.isdir(item_path):
                            # Check for shot files
                            shot_files = glob.glob(os.path.join(item_path, "shot_*.md"))
                            shot_files += glob.glob(os.path.join(item_path, "shot_*.json"))
                            if shot_files:
                                episode_folder = item
                                print(f"[~] [ShotManager] Found episode from shot files: {episode_folder}")
                                break

        if not episode_folder:
            results["status"] = "no_episode_found"
            print("[-] [ShotManager] No episode folder found.")
            return results

        # 1. Check Analysis file
        # Look for analysis in shots dir
        shots_base = _shots_base(self.base_dir)
        analysis_files = glob.glob(os.path.join(shots_base, "*.md"))
        analysis_files = [f for f in analysis_files if "prompts_review" not in os.path.basename(f)]

        if analysis_files:
            analysis_path = analysis_files[0]
            results["analysis_exists"] = True
            print(f"[+] [ShotManager] Analysis found: {os.path.basename(analysis_path)}")

            # Parse analysis shots
            analysis_shots = {}
            try:
                with open(analysis_path, "r", encoding="utf-8") as f:
                    content = f.read()
                for m in re.finditer(r"^## Кадр\s+(\S+).*?\*\*Локация:\*\*\s*(.*?)$", content, re.MULTILINE | re.DOTALL):
                    sid = m.group(1)
                    loc = m.group(2).strip()
                    analysis_shots[sid] = {"location": loc}
                results["shots_in_analysis"] = len(analysis_shots)
                print(f"[+] [ShotManager] Shots in analysis: {len(analysis_shots)}")
            except Exception as e:
                print(f"[-] [ShotManager] Error parsing analysis: {e}")
        else:
            print("[-] [ShotManager] No analysis file found.")
            analysis_shots = {}

        # 2. Check shots on disk
        disk_shots = _load_shots_list(self.base_dir, episode_folder)
        disk_shot_ids = {s.get("shot_id", "???") for s in disk_shots}
        results["shots_on_disk"] = len(disk_shot_ids)
        print(f"[+] [ShotManager] Shots on disk: {len(disk_shot_ids)}")

        # 3. Compare
        analysis_ids = set(analysis_shots.keys())
        missing_from_disk = analysis_ids - disk_shot_ids
        missing_from_analysis = disk_shot_ids - analysis_ids

        results["matching"] = len(analysis_ids & disk_shot_ids)
        results["missing_from_disk"] = sorted(missing_from_disk)[:10]
        results["missing_from_analysis"] = sorted(missing_from_analysis)[:10]

        if missing_from_disk:
            print(f"  [!] Shots in analysis but NOT on disk: {missing_from_disk}")
        if missing_from_analysis:
            print(f"  [!] Shots on disk but NOT in analysis: {missing_from_analysis}")

        # 4. Determine overall status
        if not results["analysis_exists"]:
            results["status"] = "no_analysis"
        elif missing_from_disk or missing_from_analysis:
            results["status"] = "mismatch"
        else:
            results["status"] = "healthy"

        print(f"[+] [ShotManager] Healthcheck status: {results['status']}")
        return results

    # ---------- Internal Helpers ----------

    def _load_single_shot(self, shots_dir: str, shot_id: str) -> Optional[dict]:
        """Load a single shot by ID from directory (delegates to serializer)."""
        return load_shot_json(shots_dir, shot_id)

    def _save_shot(self, shots_dir: str, shot: dict):
        """Save shot as .json (delegates to serializer)."""
        ensure_status_field(shot)
        save_shot_json(shots_dir, shot)

    def _update_md_card(self, shots_dir: str, shot: dict):
        """Update the .md card for a shot (if it exists)."""
        sid = shot.get("shot_id", "unknown")
        md_path = os.path.join(shots_dir, f"shot_{sid}.md")
        if not os.path.exists(md_path):
            return

        final_prompt = shot.get("final_prompt", "")

        # Update the prompt inside ```text block
        try:
            with open(md_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception:
            return

        if final_prompt:
            # Replace existing prompt block
            new_content = re.sub(
                r"### ✏️.*?\n```text\n.*?```",
                f"### ✏️ Собранный финальный промпт\n```text\n{final_prompt}\n```",
                content,
                flags=re.DOTALL,
            )
            if new_content != content:
                try:
                    with open(md_path, "w", encoding="utf-8") as f:
                        f.write(new_content)
                    print(f"[~] [ShotManager] Updated .md card: {os.path.basename(md_path)}")
                except Exception as e:
                    print(f"[-] [ShotManager] Error updating {md_path}: {e}")

        # Update status in frontmatter
        status = shot.get("status")
        if status:
            content = re.sub(
                r'^status:\s*\w+',
                f'status: {status}',
                content,
                flags=re.MULTILINE,
            )
            if status not in content:
                # Add status line after shot_id
                content = re.sub(
                    r'^(shot_id:\s*".*?")\s*$',
                    f'\\1\nstatus: {status}',
                    content,
                    flags=re.MULTILINE,
                )
            try:
                with open(md_path, "w", encoding="utf-8") as f:
                    f.write(content)
            except Exception as e:
                print(f"[-] [ShotManager] Error updating status in {md_path}: {e}")