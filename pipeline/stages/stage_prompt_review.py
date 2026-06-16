"""
Stage 3.5: Prompt Review — saves a review digest of all prompts for editor approval.

Creates a Markdown file in the shots/episode_N folder with all final prompts
structured for human review. Includes checkboxes for the editor to confirm.

The pipeline pauses before Stage 4 (Render) until the editor marks review as complete.

Usage:
    1. Pipeline pauses after Stage 3 (Prompt) — saves prompts_review.md
    2. Editor reviews prompts in Obsidian or any Markdown editor
    3. Editor checks the "reviewed" checkbox at the top
    4. Pipeline resumes — Stage 4 (Render) begins

Review file structure:
    - Each shot with all 7 blocks displayed
    - Validation warnings/errors shown inline
    - Characters listed with descriptions
    - Camera/lighting chosen (with conflict resolution notes)
"""

import os
import re
from typing import Optional


REVIEW_FILENAME = "prompts_review.md"


STATUS_ICONS = {
    "complete": "✅",
    "rebuild": "🔧",
    "regenerate": "🎨",
    "recreate": "🔄",
}


def _shot_characters_block(shot: dict) -> str:
    """Build a readable character list for the review."""
    chars = shot.get("main_characters") or shot.get("characters") or []
    enemies = shot.get("enemies") or []
    
    lines = []
    if chars:
        lines.append("**Characters:** " + ", ".join(str(c) for c in chars if c))
    if enemies:
        lines.append("**Enemies/Monsters:** " + ", ".join(str(e) for e in enemies if e))
    
    location = shot.get("location") or ""
    if location:
        lines.append(f"**Location:** {location}")
    
    return "\n".join(lines)


def _shot_metadata_block(shot: dict) -> str:
    """Build metadata block for the review."""
    sid = shot.get("shot_id") or shot.get("id") or "???"
    desc = shot.get("description") or shot.get("cinematic_description") or ""
    
    # Extract camera info from final_prompt if available
    final_prompt = shot.get("final_prompt", "")
    camera_info = ""
    if final_prompt:
        cm_match = re.search(r'\[Camera\]:\s*(.*?)(?=\n\n|\Z)', final_prompt, re.DOTALL)
        if cm_match:
            camera_info = cm_match.group(1).strip()
    
    return f"**Shot ID:** {sid}\n**Camera:** {camera_info}" if camera_info else f"**Shot ID:** {sid}"


def save_prompt_review(
    shots_list: list,
    episode_folder: str,
    base_dir: str,
    validation_errors: Optional[dict] = None,
) -> str:
    """Save a review digest of all prompts for editor approval.

    Args:
        shots_list: List of shot dicts with final_prompt and metadata.
        episode_folder: Episode folder name (e.g., "epizod_1").
        base_dir: Project root directory.
        validation_errors: Optional dict mapping shot_id -> list of error strings.

    Returns:
        Path to the saved review file.
    """
    shots_dir = os.path.join(base_dir, "storyboard", "shots", episode_folder)
    os.makedirs(shots_dir, exist_ok=True)
    
    review_path = os.path.join(shots_dir, REVIEW_FILENAME)
    
    if validation_errors is None:
        validation_errors = {}
    
    lines = []
    
    # Header
    lines.append("---")
    lines.append("type: prompt_review")
    lines.append(f"episode: {episode_folder}")
    lines.append(f"shots_count: {len(shots_list)}")
    lines.append("status: pending_review")
    lines.append("---")
    lines.append("")
    lines.append("# 📋 Prompt Review — Editor Checkpoint")
    lines.append("")
    lines.append(f"**Episode:** {episode_folder}")
    lines.append(f"**Shots to review:** {len(shots_list)}")
    lines.append("")
    lines.append("## ✅ Editor Checklist")
    lines.append("")
    lines.append("Review each shot's prompt below. Check when complete:")
    lines.append("")
    lines.append("- [ ] All prompts reviewed and approved")
    lines.append("")
    lines.append("---")
    lines.append("")
    
    # Per-shot review
    for i, shot in enumerate(shots_list):
        if not isinstance(shot, dict):
            continue
        
        sid = shot.get("shot_id") or shot.get("id") or f"shot_{i+1:03d}"
        desc = shot.get("description") or shot.get("cinematic_description") or "No description"
        final_prompt = shot.get("final_prompt", "")
        status = shot.get("status", "complete")
        status_icon = STATUS_ICONS.get(status, "❓")
        
        lines.append(f"## {status_icon} Shot {sid}  `{status}`")
        lines.append("")
        lines.append(f"### Metadata")
        lines.append(_shot_metadata_block(shot))
        lines.append("")
        lines.append(f"### Characters / Location")
        lines.append(_shot_characters_block(shot))
        lines.append("")
        
        # Show validation errors if any
        shot_errors = validation_errors.get(str(sid), [])
        if shot_errors:
            lines.append("### ⚠️ Validation Warnings")
            for err in shot_errors:
                lines.append(f"- ⚠️ `{err}`")
            lines.append("")
        
        # Show description
        lines.append("### 🎬 Director's Description")
        lines.append(desc)
        lines.append("")
        
        # Show the full structured prompt
        lines.append("### ✏️ Final Prompt")
        lines.append("```text")
        lines.append(final_prompt)
        lines.append("```")
        lines.append("")
        
        # Editor checkbox for this shot
        lines.append(f"- [ ] Shot {sid} reviewed ({status})")
        lines.append("")
        lines.append("---")
        lines.append("")
    
    # Footer with overall approval
    lines.append("## ✅ Approval")
    lines.append("")
    lines.append("Check below when ALL shots are approved and ready for rendering:")
    lines.append("")
    lines.append("- [ ] **ALL SHOTS APPROVED** — proceed to render")
    lines.append("")
    lines.append("---")
    lines.append(f"*Generated by AI Film Factory — {len(shots_list)} shots, episode {episode_folder}*")
    
    content = "\n".join(lines)
    
    with open(review_path, "w", encoding="utf-8") as f:
        f.write(content)
    
    print(f"[+] [Review] Prompt review saved: {review_path}")
    print(f"[+] [Review] Editor should review and check 'ALL SHOTS APPROVED' before render.")
    
    return review_path


def check_review_complete(
    episode_folder: str,
    base_dir: str,
) -> bool:
    """Check if the editor has marked the review as complete.

    Scans the prompts_review.md file for the approval checkbox.
    Returns True if 'ALL SHOTS APPROVED' checkbox is checked.

    Args:
        episode_folder: Episode folder name.
        base_dir: Project root directory.

    Returns:
        True if review is marked complete, False otherwise.
    """
    review_path = os.path.join(base_dir, "storyboard", "shots", episode_folder, REVIEW_FILENAME)
    
    if not os.path.exists(review_path):
        print(f"[-] [Review] Review file not found: {review_path}")
        return False
    
    try:
        with open(review_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"[-] [Review] Error reading review file: {e}")
        return False
    
    # Check for checked approval checkbox
    # The checkbox "- [x] **ALL SHOTS APPROVED**"
    if re.search(r'-\s*\[x\]\s*\*\*ALL SHOTS APPROVED\*\*', content, re.IGNORECASE):
        print(f"[+] [Review] Editor approval confirmed!")
        return True
    
    # Also check status in frontmatter
    status_match = re.search(r'^status:\s*approved\s*$', content, re.MULTILINE)
    if status_match:
        print(f"[+] [Review] Frontmatter status = approved")
        return True
    
    print(f"[-] [Review] Editor has NOT approved yet. Check '{review_path}'")
    print(f"    Find the checkbox '- [ ] **ALL SHOTS APPROVED** — proceed to render'")
    print(f"    and change it to '- [x] **ALL SHOTS APPROVED** — proceed to render'")
    return False


def mark_review_as_complete(
    episode_folder: str,
    base_dir: str,
) -> bool:
    """Programmatically mark the review as complete (set checkbox and status).

    Used by the continue script to auto-approve if editor already confirmed via CLI.

    Args:
        episode_folder: Episode folder name.
        base_dir: Project root directory.

    Returns:
        True if successfully updated.
    """
    review_path = os.path.join(base_dir, "storyboard", "shots", episode_folder, REVIEW_FILENAME)
    
    if not os.path.exists(review_path):
        print(f"[-] [Review] Review file not found: {review_path}")
        return False
    
    try:
        with open(review_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"[-] [Review] Error reading review file: {e}")
        return False
    
    # Update frontmatter status
    content = re.sub(r'^status:\s*pending_review\s*$', 'status: approved', content, flags=re.MULTILINE)
    
    # Update the ALL SHOTS APPROVED checkbox
    content = re.sub(
        r'-\s*\[\s*\]\s*\*\*ALL SHOTS APPROVED\*\*',
        '- [x] **ALL SHOTS APPROVED**',
        content,
        flags=re.IGNORECASE,
    )
    
    try:
        with open(review_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"[+] [Review] Review marked as complete: {review_path}")
        return True
    except Exception as e:
        print(f"[-] [Review] Error updating review file: {e}")
        return False