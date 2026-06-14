"""
Tests for pipeline stages — stage_analysis and stage_detail.
"""
import os
import sys
import json
import tempfile
from pipeline.server_utils import (
    extract_title_from_draft,
    extract_episode_number,
    sanitize_filename,
    is_valid_shot,
    normalize_shots,
    save_full_analysis_md,
    draft_name_to_analysis_filename,
    next_try_suffix,
)


def test_extract_title_from_draft():
    """Test title extraction from markdown."""
    assert extract_title_from_draft("# My Title\nSome text") == "My Title"
    assert extract_title_from_draft("No title here") == "Untitled"
    assert extract_title_from_draft("# КП Эпизод 1\nBody") == "КП Эпизод 1"


def test_extract_episode_number():
    """Test episode number extraction."""
    assert extract_episode_number("Эпизод 3") == "3"
    assert extract_episode_number("KP ep.5") == "5"
    assert extract_episode_number("no episode") == "1"
    assert extract_episode_number("КП 2") == "2"


def test_sanitize_filename():
    """Test filename sanitization."""
    assert sanitize_filename("Hello World!") == "Hello_World!"
    assert sanitize_filename("file<>name") == "filename"
    assert sanitize_filename("") == "Untitled"
    assert sanitize_filename("a__b__c") == "a_b_c"


def test_is_valid_shot():
    """Test shot validation."""
    assert is_valid_shot({"cinematic_description": "A scene"}) == True
    assert is_valid_shot({"main_characters": ["Tor"]}) == True
    assert is_valid_shot({"location": "City"}) == True
    assert is_valid_shot({"location": "Неизвестно"}) == False
    assert is_valid_shot({}) == False
    assert is_valid_shot(None) == False
    assert is_valid_shot("not a dict") == False


def test_normalize_shots():
    """Test shot normalization from various formats."""
    # List format
    shots = normalize_shots([{"shot_id": 1}, {"shot_id": 2}])
    assert len(shots) == 2

    # Dict with "shots" key
    shots = normalize_shots({"shots": [{"shot_id": 1}]})
    assert len(shots) == 1

    # Single dict
    shots = normalize_shots({"shot_id": 1})
    assert len(shots) == 1

    # Empty
    shots = normalize_shots([])
    assert len(shots) == 0


def test_save_full_analysis_md():
    """Test saving analysis to markdown file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "analysis.md")
        shots = [
            {"shot_id": 1, "cinematic_description": "Scene 1", "main_characters": ["Tor"], "location": "City"},
            {"shot_id": 2, "cinematic_description": "Scene 2", "main_characters": [], "location": "Forest"},
        ]
        save_full_analysis_md(shots, path)
        assert os.path.exists(path)
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Кадр 1" in content
        assert "Кадр 2" in content
        assert "Tor" in content


def test_draft_name_to_analysis_filename():
    """Test analysis filename generation."""
    assert draft_name_to_analysis_filename("ideas_test.md") == "KP_epizod_1.md"
    assert draft_name_to_analysis_filename("KP_comicbook_Epizode_3a.md") == "KP_epizod_1.md"
    assert draft_name_to_analysis_filename("KP_comicbook_Epizode_3.md") == "KP_epizod_3.md"


def test_next_try_suffix():
    """Test _tryN suffix generation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        md = os.path.join(tmpdir, "shot_1.md")
        img = os.path.join(tmpdir, "shot_1_lineart.jpg")
        assert next_try_suffix(md, img) == ""

        # Create files
        open(md, "w").close()
        open(img, "w").close()
        suffix = next_try_suffix(md, img)
        assert suffix == "_try2"


if __name__ == "__main__":
    test_extract_title_from_draft()
    test_extract_episode_number()
    test_sanitize_filename()
    test_is_valid_shot()
    test_normalize_shots()
    test_save_full_analysis_md()
    test_draft_name_to_analysis_filename()
    test_next_try_suffix()
    print("All stage analysis tests passed!")