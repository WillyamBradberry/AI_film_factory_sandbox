"""
Tests for md2json parser — validates parsing of story analysis and shot detail markdown.
"""

import sys
import os

# Add parent to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from md2json import (
    parse_story_analysis,
    parse_shot_detail,
    markdown_to_json,
    validate_scene_list,
    validate_shot_list,
)


def test_parse_story_analysis():
    """Test parsing a simple story analysis markdown."""
    markdown = """# Story Analysis: Episode 1

## Scene 001 — Hero Enters the House
- **Characters**: Иван, Мария
- **Location**: Abandoned house
- **Time**: Sunset
- **Dramatic beat**: Hero decides to enter dangerous place
"""
    scenes = parse_story_analysis(markdown)
    assert len(scenes) == 1, f"Expected 1 scene, got {len(scenes)}"
    assert scenes[0]["scene_id"] == "001"
    assert scenes[0]["title"] == "Hero Enters the House"
    assert "Иван" in scenes[0]["characters"]
    assert "Мария" in scenes[0]["characters"]
    assert scenes[0]["location"] == "Abandoned house"
    assert scenes[0]["time"] == "Sunset"
    print("[PASS] test_parse_story_analysis")


def test_parse_story_analysis_multiple_scenes():
    """Test parsing multiple scenes."""
    markdown = """# Story Analysis: Episode 1

## Scene 001 — First Scene
- **Characters**: Hero
- **Location**: Forest
- **Time**: Day
- **Dramatic beat**: Hero walks through forest

## Scene 002 — Second Scene
- **Characters**: Hero, Villain
- **Location**: Cave
- **Time**: Night
- **Dramatic beat**: Confrontation begins
"""
    scenes = parse_story_analysis(markdown)
    assert len(scenes) == 2, f"Expected 2 scenes, got {len(scenes)}"
    assert scenes[0]["scene_id"] == "001"
    assert scenes[1]["scene_id"] == "002"
    assert scenes[1]["dramatic_beat"] == "Confrontation begins"
    print("[PASS] test_parse_story_analysis_multiple_scenes")


def test_parse_shot_detail():
    """Test parsing a simple shot detail markdown."""
    markdown = """# Shot Details for Scene 001

## Shot 001a — Wide establishing
- **Camera**: wide shot
- **Angle**: eye level
- **Lighting**: warm golden hour
- **Composition**: rule of thirds
- **Characters**: Hero (foreground center), Sidekick (background left)
- **Environment**: overgrown garden
- **Emotion**: tense anticipation
"""
    shots = parse_shot_detail(markdown)
    assert len(shots) == 1, f"Expected 1 shot, got {len(shots)}"
    assert shots[0]["shot_id"] == "001a"
    assert shots[0]["camera"] == "wide shot"
    assert shots[0]["angle"] == "eye level"
    assert len(shots[0]["characters"]) == 2
    assert shots[0]["characters"][0]["name"] == "Hero"
    assert shots[0]["characters"][0]["position"] == "foreground center"
    print("[PASS] test_parse_shot_detail")


def test_parse_shot_detail_with_positions():
    """Test parsing character positions."""
    markdown = """## Shot 001a — Test
- **Camera**: medium
- **Angle**: low
- **Lighting**: natural
- **Composition**: centered
- **Characters**: Ivan (left), Maria (right)
"""
    shots = parse_shot_detail(markdown)
    assert len(shots) == 1
    assert len(shots[0]["characters"]) == 2
    assert shots[0]["characters"][0]["name"] == "Ivan"
    assert shots[0]["characters"][0]["position"] == "left"
    assert shots[0]["characters"][1]["name"] == "Maria"
    assert shots[0]["characters"][1]["position"] == "right"
    print("[PASS] test_parse_shot_detail_with_positions")


def test_parse_empty_markdown():
    """Test handling of empty or invalid markdown."""
    assert parse_story_analysis("") == []
    assert parse_story_analysis("No headings here") == []
    assert parse_shot_detail("") == []
    assert parse_shot_detail("Just some text") == []
    print("[PASS] test_parse_empty_markdown")


def test_validate_scene_list():
    """Test scene validation."""
    valid_scenes = [
        {"scene_id": "001", "characters": ["Hero"], "location": "Forest", "title": "Test"},
    ]
    errors = validate_scene_list(valid_scenes)
    assert len(errors) == 0, f"Expected no errors, got: {errors}"

    invalid_scenes = [
        {"scene_id": "", "characters": [], "location": ""},
    ]
    errors = validate_scene_list(invalid_scenes)
    assert len(errors) >= 1, "Expected validation errors"
    print("[PASS] test_validate_scene_list")


def test_validate_shot_list():
    """Test shot validation."""
    valid_shots = [
        {"shot_id": "001a", "characters": [{"name": "Hero"}], "camera": "wide"},
    ]
    errors = validate_shot_list(valid_shots)
    assert len(errors) == 0, f"Expected no errors, got: {errors}"

    invalid_shots = [{"shot_id": "", "characters": []}]
    errors = validate_shot_list(invalid_shots)
    assert len(errors) >= 1, "Expected validation errors"
    print("[PASS] test_validate_shot_list")


def test_markdown_to_json_auto_detect():
    """Test auto-detection between story analysis and shot detail."""
    story_md = """## Scene 001 — Test
- **Characters**: Hero
- **Location**: Forest
"""
    result = markdown_to_json(story_md)
    assert '"scene_id"' in result
    assert '"characters"' in result

    shot_md = """## Shot 001a — Test
- **Camera**: wide
- **Angle**: eye
"""
    result = markdown_to_json(shot_md)
    assert '"shot_id"' in result
    assert '"camera"' in result
    print("[PASS] test_markdown_to_json_auto_detect")


def test_yaml_frontmatter_stripped():
    """Test that YAML frontmatter is stripped before parsing."""
    markdown = """---
type: story_analysis
episode: 1
---

## Scene 001 — Test
- **Characters**: Hero
- **Location**: City
- **Time**: Night
- **Dramatic beat**: Action
"""
    scenes = parse_story_analysis(markdown)
    assert len(scenes) == 1
    assert scenes[0]["location"] == "City"
    print("[PASS] test_yaml_frontmatter_stripped")


if __name__ == "__main__":
    test_parse_story_analysis()
    test_parse_story_analysis_multiple_scenes()
    test_parse_shot_detail()
    test_parse_shot_detail_with_positions()
    test_parse_empty_markdown()
    test_validate_scene_list()
    test_validate_shot_list()
    test_markdown_to_json_auto_detect()
    test_yaml_frontmatter_stripped()
    print("\n=== All tests passed ===")