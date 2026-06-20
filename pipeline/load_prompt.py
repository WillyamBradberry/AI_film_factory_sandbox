"""
load_prompt — utility for loading system prompts from external Markdown files.

Usage:
    from load_prompt import load_prompt, load_prompt_with_rules

    system = load_prompt("skills/director/system_prompt.md")
    no_reasoning = load_prompt("skills/shared/no_reasoning.md")
    combined = system + "\\n\\n" + no_reasoning

    # Or load multiple files at once:
    full = load_prompt_with_rules(
        "skills/director/system_prompt.md",
        ["skills/shared/no_reasoning.md", "skills/shared/output_rules.md"],
    )
"""

import os
import re
from typing import Optional

print("\033[36m    [!] load_prompt init...\033[0m")

def load_prompt(relative_path: str, base_dir: str | None = None) -> str:
    """Load prompt content from a Markdown file.

    Args:
        relative_path: Path relative to the project root (AI_Film_Factory_Sandbox/).
                      Example: "skills/director/system_prompt.md"
        base_dir: Base directory. If None, auto-detects from __file__ context.

    Returns:
        The content of the file as a string, with YAML frontmatter stripped.
        Returns empty string if file not found.
    """
    print(f"[load_prompt] Called with: {relative_path}", flush=True)
    
    # If path is already absolute, use it directly (skip _find_project_root)
    if os.path.isabs(relative_path):
        abs_path = os.path.normpath(relative_path)
        print(f"[load_prompt] Path is absolute, using directly: {abs_path}", flush=True)
    else:
        if base_dir is None:
            # Auto-detect: climb up to find AI_Film_Factory_Sandbox/
            base_dir = _find_project_root()
        print(f"[load_prompt] base_dir: {base_dir}", flush=True)
        abs_path = os.path.normpath(os.path.join(base_dir, relative_path))
        print(f"[load_prompt] abs_path: {abs_path}", flush=True)

    if not os.path.exists(abs_path):
        print(f"[-] load_prompt: file not found: {abs_path}")
        return ""

    print(f"[load_prompt] File exists, reading...", flush=True)
    try:
        with open(abs_path, "r", encoding="utf-8") as f:
            content = f.read()
        print(f"[load_prompt] Read {len(content)} bytes", flush=True)
    except Exception as e:
        print(f"[-] load_prompt: error reading {abs_path}: {e}")
        return ""

    print(f"[load_prompt] Stripping frontmatter...", flush=True)
    # Strip YAML frontmatter if present
    content = re.sub(r"^---\s*\n.*?\n---\s*\n", "", content, flags=re.DOTALL).strip()
    print(f"[load_prompt] Returning {len(content)} chars", flush=True)
    return content


def load_prompt_with_metadata(relative_path: str, base_dir: str | None = None) -> dict:
    """Load prompt content along with its YAML frontmatter metadata.

    Args:
        relative_path: Path relative to the project root.
        base_dir: Base directory. Auto-detected if None.

    Returns:
        dict with keys:
            - "content": the body text (frontmatter stripped)
            - "metadata": dict of frontmatter fields (or empty dict if none)
            - "path": the resolved absolute path
            - "found": True if file exists, False otherwise
    """
    if base_dir is None:
        base_dir = _find_project_root()

    abs_path = os.path.normpath(os.path.join(base_dir, relative_path))
    result = {
        "content": "",
        "metadata": {},
        "path": abs_path,
        "found": False,
    }

    if not os.path.exists(abs_path):
        print(f"[-] load_prompt: file not found: {abs_path}")
        return result

    result["found"] = True

    try:
        with open(abs_path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception as e:
        print(f"[-] load_prompt: error reading {abs_path}: {e}")
        return result

    # Extract YAML frontmatter
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, re.DOTALL)
    if fm_match:
        yaml_text = fm_match.group(1)
        for line in yaml_text.splitlines():
            line = line.strip()
            if ":" in line:
                key, _, val = line.partition(":")
                result["metadata"][key.strip()] = val.strip().strip('"').strip("'")

    # Strip frontmatter for content
    content = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, flags=re.DOTALL).strip()
    result["content"] = content

    return result


def load_prompt_with_rules(
    main_prompt_path: str,
    rule_paths: list[str],
    base_dir: str | None = None,
    separator: str = "\n\n",
) -> str:
    """Load a main prompt and concatenate it with additional rule files.

    Args:
        main_prompt_path: Path to the main system prompt.
        rule_paths: Paths to additional rule files to append.
        base_dir: Base directory. Auto-detected if None.
        separator: Separator between concatenated sections.

    Returns:
        Combined prompt string.
    """
    if base_dir is None:
        base_dir = _find_project_root()

    parts = [load_prompt(main_prompt_path, base_dir)]
    for rule_path in rule_paths:
        rule_content = load_prompt(rule_path, base_dir)
        if rule_content:
            parts.append(rule_content)

    return separator.join(p for p in parts if p)


def _find_project_root() -> str:
    """Auto-detect the AI_Film_Factory_Sandbox project root.

    Walks up from the current working directory looking for a known marker
    (the app/ directory or the skills/ directory).
    """
    cwd = os.getcwd()

    # Check common locations
    candidates = [
        cwd,  # current working directory
        os.path.join(cwd, "AI_Film_Factory_Sandbox"),  # direct subfolder
    ]

    # Also try walking up from cwd
    parent = os.path.dirname(cwd)
    while parent and parent != cwd:
        candidates.append(os.path.join(parent, "AI_Film_Factory_Sandbox"))
        parent = os.path.dirname(parent)

    for candidate in candidates:
        if os.path.isdir(candidate):
            # Verify by checking for known subdirectories
            if os.path.isdir(os.path.join(candidate, "pipeline")):
                return candidate
            if os.path.isdir(os.path.join(candidate, "skills")):
                return candidate
            if os.path.isdir(os.path.join(candidate, "database")):
                return candidate

    # Fallback: assume we're in or near the project
    # Check if cwd itself is the sandbox
    if os.path.isdir(os.path.join(cwd, "pipeline", "director_agent.py")):
        return cwd

    # Last resort: return cwd/AI_Film_Factory_Sandbox if it exists, else cwd
    if os.path.isdir(os.path.join(cwd, "AI_Film_Factory_Sandbox")):
        return os.path.join(cwd, "AI_Film_Factory_Sandbox")
    return cwd