"""
AI Film Factory — main pipeline orchestrator.

This file coordinates the 4 pipeline stages:
  1. Analysis   — reads draft, splits into scenes, analyzes with DirectorAgent
  2. Detail     — validates shots, saves analysis .md
  3. Prompt     — builds final prompts for each shot
  4. Render     — generates images via ComfyUI, saves shot cards

Each stage is independently callable from its own module,
allowing selective reruns for debugging or partial execution.
"""

import os
import sys
import json
import re

from pipeline.server_utils import load_config, extract_title_from_draft, extract_episode_number, sanitize_filename
from pipeline.stages.stage_analysis import run_stage_analysis
from pipeline.stages.stage_detail import run_stage_detail
from pipeline.stages.stage_prompt import run_stage_prompt
from pipeline.stages.stage_render import run_stage_render
from pipeline.canvas_layout import CanvasGenerator
from pipeline.reference_manager import ReferenceManager

# --- Path constants ---
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

BASE_DIR = PROJECT_ROOT
PIPELINE_DIR = os.path.dirname(os.path.abspath(__file__))
DRAFTS_DIR = os.path.join(BASE_DIR, "drafts")
STORYBOARDS_DIR = os.path.join(BASE_DIR, "storyboards")
SHOTS_DIR_BASE = os.path.join(BASE_DIR, "shots")
CONFIG_DIR = os.path.join(BASE_DIR, "config")


def inject_entity_prompts(text: str, ref_manager: ReferenceManager) -> str:
    """Replace [[entity_key]] in text with optimized prompt from card."""
    def _replace_match(match):
        entity_key = match.group(1).strip().lower()
        prompt = ref_manager.get_prompt_from_card(entity_key)
        return prompt if prompt else match.group(0)
    return re.sub(r"\[\[([\w\-]+)\]\]", _replace_match, text)


def run_pipeline(draft_filename=None):
    """Main pipeline entry point — orchestrates all 4 stages."""
    print("[+] ЗАПУСК СИСТЕМЫ AI FILM FACTORY")

    config = load_config(CONFIG_DIR)
    if not config:
        print("[-] Не удалось загрузить конфигурацию. Прекращаю.")
        return

    if draft_filename is None:
        draft_filename = config.get("draft_filename", "ideas_test.md")
    print(f"[+] Черновик: {draft_filename}")

    # --- Read draft ---
    draft_path = os.path.join(DRAFTS_DIR, draft_filename)
    if not os.path.exists(draft_path):
        print(f"[-] Файл черновика не найден: {draft_path}")
        return

    with open(draft_path, "r", encoding="utf-8") as f:
        draft_content = f.read()

    title = extract_title_from_draft(draft_content)
    episode_num = extract_episode_number(draft_content)
    print(f"[+] Заголовок: '{title}'")
    print(f"[+] Эпизод: {episode_num}")

    # --- Stage 1: Analysis ---
    stage1 = run_stage_analysis(draft_content, config, BASE_DIR, draft_filename)
    shots_list = stage1["shots_list"]
    episode_folder = stage1["episode_folder"]
    canvas_name = stage1["canvas_name"]

    if not shots_list:
        print("[-] Этап 1 не дал результатов. Прекращаю.")
        return

    # --- Stage 2: Detail ---
    stage2 = run_stage_detail(shots_list, title, episode_folder, draft_filename, BASE_DIR)

    # --- Stage 3: Prompt ---
    stage3 = run_stage_prompt(shots_list, config, BASE_DIR)

    # --- Stage 4: Render ---
    stage4 = run_stage_render(shots_list, config, BASE_DIR, episode_folder, canvas_name, draft_filename)

    # --- Build Canvas ---
    print(f"[+] Сборка холста-сетки Obsidian Canvas...")
    canvas_gen = CanvasGenerator(columns=6, row_gap=200)
    actual_filenames = stage4.get("actual_filenames", {})
    canvas_ready_shots = []

    for shot in shots_list:
        if not isinstance(shot, dict):
            continue
        sid = shot.get("shot_id") or shot.get("id") or "000"
        filenames = actual_filenames.get(sid, {})
        md_filename = filenames.get("md_filename", f"shot_{sid}.md")
        img_filename = filenames.get("img_filename", f"shot_{sid}_lineart.jpg")
        canvas_ready_shots.append({
            "shot_id": sid,
            "md_path": f"AI_Film_Factory_Sandbox/shots/{episode_folder}/{md_filename}",
            "img_path": f"AI_Film_Factory_Sandbox/shots/{episode_folder}/{img_filename}",
        })

    canvas_path = stage4["canvas_path"]
    analysis_rel_path = stage4["analysis_rel_path"]
    canvas_gen.generate_storyboard(canvas_ready_shots, canvas_path, analysis_md_path=analysis_rel_path)

    print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ КАРТОЧКИ И ГРАФИКА ОТПРАВЛЕНЫ В OBSIDIAN!")


if __name__ == "__main__":
    run_pipeline()