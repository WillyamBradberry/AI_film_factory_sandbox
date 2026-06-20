"""
AI Film Factory — main pipeline orchestrator.

This file coordinates the 4 pipeline stages:
  1. Analysis   — reads draft, splits into scenes, analyzes with DirectorAgent
  2. Detail     — validates shots, saves analysis .md
  3. Prompt     — builds final prompts for each shot
  4. Render     — generates images via ComfyUI, saves shot cards

Each stage is independently callable from its own module,
allowing selective reruns for debugging or partial execution.

CLI Usage:
    python pipeline/server.py --stage all          # Run full pipeline (default)
    python pipeline/server.py --stage 1-3           # Run stages 1 through 3 only
    python pipeline/server.py --stage 4             # Run render only (resume)
    python pipeline/server.py --stage prompt_review # Save review digest and pause
"""

import os
import sys
import signal

# Ensure the project root is on sys.path so the package imports work
# when running this file directly as `python pipeline/server.py`.
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import json
import re
import argparse

# Graceful shutdown on Ctrl+C
def _signal_handler(sig, frame):
    print("\n[+] Received shutdown signal (Ctrl+C). Exiting...")
    sys.exit(0)

signal.signal(signal.SIGINT, _signal_handler)

from pipeline.server_utils import load_config, extract_title_from_draft, extract_episode_number, sanitize_filename, draft_name_to_analysis_filename
from pipeline.stages.stage_analysis import run_stage_analysis
from pipeline.stages.stage_detail import run_stage_detail
from pipeline.stages.stage_prompt import run_stage_prompt
from pipeline.stages.stage_render import run_stage_render
from pipeline.stages.stage_prompt_review import save_prompt_review, check_review_complete
from pipeline.shot_manager import ShotManager
from pipeline.shot_serializer import load_all_shots
from pipeline.canvas_layout import CanvasGenerator
from pipeline.reference_manager import ReferenceManager
from pipeline.comfy_client import ComfyUIClient

# --- Path constants ---
BASE_DIR = PROJECT_ROOT
PIPELINE_DIR = os.path.dirname(os.path.abspath(__file__))
DRAFTS_DIR = os.path.join(BASE_DIR, "drafts")
STORYBOARDS_DIR = os.path.join(BASE_DIR, "storyboards")
SHOTS_DIR_BASE = os.path.join(BASE_DIR, "storyboard", "shots")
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

    # --- PRE-FLIGHT: free ComfyUI VRAM before LM Studio loads for analysis ---
    # If ComfyUI has models loaded, they occupy VRAM needed by LM Studio.
    # Free them first, otherwise LM Studio will fail to load qwen3.6-35b-a3b.
    if config.get("providers", {}).get("image_generation", "").lower() == "comfyui":
        print("[~] PRE-FLIGHT: проверка ComfyUI перед загрузкой анализатора...")
        comfy_preflight = ComfyUIClient(
            server_address=config.get("comfyui_api_url", "http://127.0.0.1:8188"),
        )
        if comfy_preflight.is_available(timeout=5):
            if comfy_preflight.is_any_model_loaded(timeout=5):
                print("[~] ComfyUI модели загружены в VRAM. Освобождаю перед стартом LM Studio...")
                comfy_preflight.free_memory()
            else:
                print("[~] VRAM ComfyUI свободна.")
        else:
            print("[~] ComfyUI не запущен — пропускаю очистку.")
    # --- END PRE-FLIGHT ---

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
            "md_path": f"AI_Film_Factory_Sandbox/storyboard/shots/{episode_folder}/{md_filename}",
            "img_path": f"AI_Film_Factory_Sandbox/storyboard/shots/{episode_folder}/{img_filename}",
        })

    canvas_path = stage4["canvas_path"]
    analysis_rel_path = stage4["analysis_rel_path"]
    canvas_gen.generate_storyboard(canvas_ready_shots, canvas_path, analysis_md_path=analysis_rel_path)

    print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ КАРТОЧКИ И ГРАФИКА ОТПРАВЛЕНЫ В OBSIDIAN!")


def run_pipeline_with_stages(
    draft_filename: str = None,
    max_stage: int = 4,
    min_stage: int = 1,
    pause_before_render: bool = True,
) -> None:
    """Run pipeline with stage limits and optional review pause.

    Args:
        draft_filename: Draft filename to process. If None, uses config.
        max_stage: Maximum stage to run (1-4). 4 = full pipeline.
        min_stage: Minimum stage to run (1-4). Used for resume from stage 3/4.
        pause_before_render: If True, save prompt review and wait for editor approval.
    """
    print("[+] ЗАПУСК СИСТЕМЫ AI FILM FACTORY")

    config = load_config(CONFIG_DIR)
    if not config:
        print("[-] Не удалось загрузить конфигурацию. Прекращаю.")
        return

    if draft_filename is None:
        draft_filename = config.get("draft_filename", "ideas_test.md")
    print(f"[+] Черновик: {draft_filename}")

    # --- PRE-FLIGHT: free ComfyUI VRAM before LM Studio loads for analysis ---
    if config.get("providers", {}).get("image_generation", "").lower() == "comfyui":
        print("[~] PRE-FLIGHT: проверка ComfyUI перед загрузкой анализатора...")
        comfy_preflight = ComfyUIClient(
            server_address=config.get("comfyui_api_url", "http://127.0.0.1:8188"),
        )
        if comfy_preflight.is_available(timeout=5):
            if comfy_preflight.is_any_model_loaded(timeout=5):
                print("[~] ComfyUI модели загружены в VRAM. Освобождаю перед стартом LM Studio...")
                comfy_preflight.free_memory()
            else:
                print("[~] VRAM ComfyUI свободна.")
        else:
            print("[~] ComfyUI не запущен — пропускаю очистку.")
    # --- END PRE-FLIGHT ---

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

    shots_list = []
    episode_folder = ""
    canvas_name = ""

    # --- Auto-detect episode_folder and canvas_name from config or draft ---
    if not episode_folder:
        episode_folder = sanitize_filename(os.path.splitext(draft_filename)[0]) if draft_filename else f"epizod_{episode_num}"
    if not canvas_name:
        canvas_name = sanitize_filename(title)

    # --- Stage 1: Analysis ---
    if min_stage <= 1 <= max_stage:
        stage1 = run_stage_analysis(draft_content, config, BASE_DIR, draft_filename)
        shots_list = stage1["shots_list"]
        episode_folder = stage1["episode_folder"]
        canvas_name = stage1["canvas_name"]

        if not shots_list:
            print("[-] Этап 1 не дал результатов. Прекращаю.")
            return
    else:
        print(f"[~] Пропуск Stage 1 (Analysis): min_stage={min_stage}, max_stage={max_stage}")

    # --- Stage 2: Detail ---
    if min_stage <= 2 <= max_stage:
        if not shots_list:
            # If Stage 1 was skipped, try loading from saved .json files
            print("[~] Загрузка кадров из сохранённых .json файлов...")
            shots_list = load_all_shots(BASE_DIR, episode_folder)
            if shots_list:
                print(f"[+] Загружено {len(shots_list)} кадров из {episode_folder}")
        if not shots_list:
            print("[-] Нет кадров для Stage 2 (Detail). Прекращаю.")
            return
        stage2 = run_stage_detail(shots_list, title, episode_folder, draft_filename, BASE_DIR)
    else:
        print(f"[~] Пропуск Stage 2 (Detail): min_stage={min_stage}, max_stage={max_stage}")
        # If skipping stages 1-2, try to load shots from saved .json files
        if not shots_list:
            print("[~] Попытка загрузить кадры из сохранённых .json файлов...")
            shots_list = load_all_shots(BASE_DIR, episode_folder)
            if shots_list:
                print(f"[+] Загружено {len(shots_list)} кадров из {episode_folder}")
            else:
                # Fallback: try analysis .md
                analysis_path = os.path.join(
                    BASE_DIR, "storyboard", "shots",
                    draft_name_to_analysis_filename(draft_filename)
                )
                if os.path.exists(analysis_path):
                    print(f"[~] Найден анализ: {analysis_path}")
                else:
                    print("[-] Ни кадров, ни анализа не найдено. Запустите сначала (min_stage=1).")
                    return

    # --- Stage 3: Prompt ---
    if min_stage <= 3 <= max_stage:
        if not shots_list:
            print("[-] Нет кадров для Stage 3 (Prompt). Прекращаю.")
            return
        stage3 = run_stage_prompt(shots_list, config, BASE_DIR)
        shots_list = stage3.get("shots_list", shots_list)
        # Save updated shots with prompts to JSON
        from pipeline.shot_serializer import save_shot_json
        shots_dir = os.path.join(BASE_DIR, "storyboard", "shots", episode_folder)
        for shot in shots_list:
            if isinstance(shot, dict):
                save_shot_json(shots_dir, shot)
        print(f"[+] Saved {len(shots_list)} shots with prompts to {shots_dir}")
    else:
        print(f"[~] Пропуск Stage 3 (Prompt): min_stage={min_stage}, max_stage={max_stage}")
        # Auto-detect: if shots lack final_prompt, run Stage 3 automatically
        if shots_list:
            has_prompts = any(s.get("final_prompt") for s in shots_list if isinstance(s, dict))
            if not has_prompts:
                print("[~] Кадры без final_prompt — автозапуск Stage 3 (Prompt)...")
                stage3 = run_stage_prompt(shots_list, config, BASE_DIR)
                shots_list = stage3.get("shots_list", shots_list)
                # Save updated shots with prompts to JSON
                from pipeline.shot_serializer import save_shot_json
                shots_dir = os.path.join(BASE_DIR, "storyboard", "shots", episode_folder)
                for shot in shots_list:
                    if isinstance(shot, dict):
                        save_shot_json(shots_dir, shot)
                print(f"[+] Saved {len(shots_list)} shots with prompts to {shots_dir}")
                print(f"[+] Stage 3 выполнен автоматически: {len(shots_list)} промптов собрано")

    # --- Review checkpoint (Stage 3.5) ---
    if pause_before_render and max_stage >= 4:
        if shots_list:
            save_prompt_review(shots_list, episode_folder, BASE_DIR)
            print("")
            print("=" * 60)
            print("  ⏸️  PIPELINE PAUSED: Prompt Review")
            print("")
            print(f"  Review file saved: storyboard/shots/{episode_folder}/prompts_review.md")
            print("")
            print("  1. Open the review file in Obsidian or your editor")
            print("  2. Review each shot's prompt")
            print("  3. Check the approval checkbox when satisfied")
            print("  4. Run with '--stage 4' to resume rendering:")
            print(f"     python pipeline/server.py --stage 4")
            print("")
            print("=" * 60)
            return  # Exit here — wait for editor approval
        else:
            print("[-] Нет кадров для ревью. Пропуск паузы.")

    # --- Check review approval before Stage 4 ---
    if max_stage >= 4 and min_stage <= 4:
        if pause_before_render and episode_folder:
            if not check_review_complete(episode_folder, BASE_DIR):
                print("")
                print("=" * 60)
                print("  ⏸️  REVIEW NOT APPROVED YET")
                print("")
                print(f"  Open storyboard/shots/{episode_folder}/prompts_review.md")
                print("  Check the approval checkbox, then rerun:")
                print("     python pipeline/server.py --stage 4")
                print("")
                print("  Or bypass review with:")
                print("     python pipeline/server.py --stage 4 --no-pause")
                print("=" * 60)
                return

    # --- Stage 4: Render ---
    if min_stage <= 4 <= max_stage:
        if not shots_list:
            print("[-] Нет кадров для Stage 4 (Render). Прекращаю.")
            return
        if not episode_folder:
            print("[-] Не указана папка эпизода для Stage 4. Прекращаю.")
            return
        stage4 = run_stage_render(shots_list, config, BASE_DIR, episode_folder, canvas_name, draft_filename)
    else:
        print(f"[~] Пропуск Stage 4 (Render): max_stage={max_stage}")
        return

    # --- Build Canvas ---
    if max_stage >= 4:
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
                "md_path": f"AI_Film_Factory_Sandbox/storyboard/shots/{episode_folder}/{md_filename}",
                "img_path": f"AI_Film_Factory_Sandbox/storyboard/shots/{episode_folder}/{img_filename}",
            })

        canvas_path = stage4["canvas_path"]
        analysis_rel_path = stage4["analysis_rel_path"]
        canvas_gen.generate_storyboard(canvas_ready_shots, canvas_path, analysis_md_path=analysis_rel_path)

        print("[==>] ПАЙПЛАЙН ЗАВЕРШЕН УСПЕШНО! ВСЕ КАРТОЧКИ И ГРАФИКА ОТПРАВЛЕНЫ В OBSIDIAN!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="AI Film Factory — Pipeline Orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pipeline/server.py --stage all              Full pipeline (default)
  python pipeline/server.py --stage 1-3               Run stages 1-3, pause for review
  python pipeline/server.py --stage 4                 Resume rendering from review
  python pipeline/server.py --stage 4 --no-pause      Skip review check, render immediately
  python pipeline/server.py --stage prompt_review     Save review digest and exit
        """,
    )
    parser.add_argument(
        "--stage", type=str, default="all",
        help="Stage(s) to run: 'all', '1-3', '4', '1', '2', '3', 'prompt_review'"
    )
    parser.add_argument(
        "--no-pause", action="store_true",
        help="Skip the review pause before Stage 4 (Render)"
    )
    parser.add_argument(
        "--draft", type=str, default=None,
        help="Draft filename to process (overrides config)"
    )
    parser.add_argument(
        "--comfy", action="store_true",
        help="Run only image generation (skip analysis, equal to --stage 4 --no-pause)"
    )
    parser.add_argument(
        "--checkhealth", action="store_true",
        help="Health check: verify analysis consistency with existing shots"
    )
    parser.add_argument(
        "--checkup", action="store_true",
        help="Scan all shots by status and auto-trigger rebuild/regenerate/recreate"
    )
    parser.add_argument(
        "--episode", type=str, default=None,
        help="Episode folder (used with --checkup, --checkhealth, --stage 4)"
    )
    parser.add_argument(
        "--app", action="store_true",
        help="Start the web UI (FastAPI + Uvicorn) instead of CLI pipeline"
    )

    args = parser.parse_args()

    config = load_config(CONFIG_DIR)

    # Handle --app (web UI mode)
    if args.app:
        from web_app.core.lock import check_lock
        check_lock()
        print("[+] Starting AI Film Factory Web UI...")
        import uvicorn
        # Ensure web_app is importable
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        from web_app.app import app
        web_config = config.get("web", {})
        port = web_config.get("port", 8080)
        host = web_config.get("host", "0.0.0.0")
        print(f"[+] Web UI available at http://{host}:{port}")
        uvicorn.run(app, host=host, port=port)
        sys.exit(0)

    # Handle --comfy (shortcut for --stage 4 --no-pause)
    if args.comfy:
        run_pipeline_with_stages(
            draft_filename=args.draft,
            min_stage=4,
            max_stage=4,
            pause_before_render=False,
        )
        sys.exit(0)

    # Handle --checkhealth
    if args.checkhealth:
        shot_manager = ShotManager(BASE_DIR, config)
        results = shot_manager.healthcheck(episode_folder=args.episode)
        print(f"\n[+] Healthcheck Results:")
        print(f"    Status: {results['status']}")
        print(f"    Analysis exists: {results['analysis_exists']}")
        print(f"    Shots in analysis: {results['shots_in_analysis']}")
        print(f"    Shots on disk: {results['shots_on_disk']}")
        print(f"    Matching: {results['matching']}")
        if results['missing_from_disk']:
            print(f"    Missing from disk: {results['missing_from_disk']}")
        if results['missing_from_analysis']:
            print(f"    Missing from analysis: {results['missing_from_analysis']}")
        sys.exit(0 if results['status'] == 'healthy' else 1)

    # Handle --checkup
    if args.checkup:
        episode = args.episode
        if not episode:
            # Auto-detect from review
            from pipeline.shot_manager import _get_episode_from_review as _detect
            episode = _detect(BASE_DIR)
            if not episode:
                print("[-] No episode folder specified and couldn't auto-detect.")
                print("    Use --episode episode_folder_name")
                sys.exit(1)
        shot_manager = ShotManager(BASE_DIR, config)
        counts = shot_manager.checkup(episode)
        errors = counts.get("errors", 0)
        sys.exit(0 if errors == 0 else 1)

    # Parse stage argument
    no_pause = args.no_pause

    if args.stage == "all":
        run_pipeline_with_stages(
            draft_filename=args.draft,
            min_stage=1,
            max_stage=4,
            pause_before_render=not no_pause,
        )
    elif args.stage == "prompt_review":
        # Only run stages 1-3, then pause
        run_pipeline_with_stages(
            draft_filename=args.draft,
            min_stage=1,
            max_stage=3,
            pause_before_render=True,
        )
    elif re.match(r'^\d+$', args.stage):
        stage_num = int(args.stage)
        run_pipeline_with_stages(
            draft_filename=args.draft,
            min_stage=stage_num,
            max_stage=stage_num,
            pause_before_render=not no_pause,
        )
    elif re.match(r'^\d+-\d+$', args.stage):
        parts = args.stage.split("-")
        min_s = int(parts[0])
        max_s = int(parts[1])
        run_pipeline_with_stages(
            draft_filename=args.draft,
            min_stage=min_s,
            max_stage=max_s,
            pause_before_render=not no_pause and max_s >= 4,
        )
    else:
        print(f"[-] Unknown --stage value: '{args.stage}'")
        print("    Use: all, 1-3, 4, 1, 2, 3, prompt_review, --comfy, --checkhealth, --checkup")
        sys.exit(1)
