"""
Tests for ComfyUI workflow loading and injection.
"""
import json
import os
import tempfile
from pipeline.comfy_client import ComfyUIClient


API_WORKFLOW = {
    "12": {
        "class_type": "UNETLoader",
        "inputs": {"unet_name": "flux-2-klein-9b-fp8.safetensors", "weight_dtype": "default"},
        "_meta": {"title": "Load Diffusion Model"},
    },
    "14": {
        "class_type": "CLIPTextEncode",
        "inputs": {"text": "old prompt", "clip": ["16", 0]},
        "_meta": {"title": "Positive Prompt"},
    },
    "8": {
        "class_type": "CLIPTextEncode",
        "inputs": {"text": "", "clip": ["16", 0]},
        "_meta": {"title": "Negative Prompt"},
    },
    "25": {
        "class_type": "RandomNoise",
        "inputs": {"noise_seed": 42},
        "_meta": {"title": "Random Noise"},
    },
    "17": {
        "class_type": "SaveImage",
        "inputs": {"filename_prefix": "ComfyUI", "images": ["6", 0]},
        "_meta": {"title": "Save Image"},
    },
}


def test_load_api_workflow():
    """Test loading API format workflow directly."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(API_WORKFLOW, f)
        f.flush()
        path = f.name

    try:
        wf = ComfyUIClient.load_workflow_from_file(path)
        assert wf is not None
        assert "12" in wf
        assert wf["12"]["class_type"] == "UNETLoader"
    finally:
        os.unlink(path)


def test_inject_prompt():
    """Test prompt injection into CLIPTextEncode nodes."""
    wf = ComfyUIClient.inject_prompt(API_WORKFLOW, "new prompt here", "bad quality")
    assert wf["14"]["inputs"]["text"] == "new prompt here"
    assert wf["8"]["inputs"]["text"] == "bad quality"


def test_inject_prompt_does_not_mutate_original():
    """Test that inject_prompt does not mutate the original workflow."""
    original = json.dumps(API_WORKFLOW)
    ComfyUIClient.inject_prompt(API_WORKFLOW, "injected", "")
    assert json.dumps(API_WORKFLOW) == original


def test_inject_model():
    """Test model name injection into UNETLoader."""
    wf = ComfyUIClient.inject_model(API_WORKFLOW, "new_model.safetensors")
    assert wf["12"]["inputs"]["unet_name"] == "new_model.safetensors"


def test_inject_seed():
    """Test seed injection into RandomNoise node."""
    wf = ComfyUIClient.inject_seed(API_WORKFLOW, 12345)
    assert wf["25"]["inputs"]["noise_seed"] == 12345


def test_inject_references():
    """Test adding LoadImage nodes for reference images."""
    # Create temp files to simulate images
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img1 = f.name
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img2 = f.name

    try:
        wf = ComfyUIClient.inject_references(API_WORKFLOW, [img1, img2])
        # Should have added 2 new nodes (IDs 100 and 101 based on max existing ID)
        load_nodes = {k: v for k, v in wf.items() if v.get("class_type") == "LoadImage"}
        assert len(load_nodes) == 2
    finally:
        os.unlink(img1)
        os.unlink(img2)


def test_inject_references_skips_missing():
    """Test that missing reference images are skipped."""
    wf = ComfyUIClient.inject_references(API_WORKFLOW, ["/nonexistent/image.png"])
    load_nodes = {k: v for k, v in wf.items() if v.get("class_type") == "LoadImage"}
    assert len(load_nodes) == 0


def test_inject_references_empty_list():
    """Test that empty reference list returns unchanged workflow."""
    wf = ComfyUIClient.inject_references(API_WORKFLOW, [])
    # Should be a deep copy but same content
    assert "12" in wf
    load_nodes = {k: v for k, v in wf.items() if v.get("class_type") == "LoadImage"}
    assert len(load_nodes) == 0


def test_inject_references_max_limit():
    """Test that reference limit is respected."""
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        img = f.name

    try:
        wf = ComfyUIClient.inject_references(API_WORKFLOW, [img] * 10, max_refs=3)
        load_nodes = {k: v for k, v in wf.items() if v.get("class_type") == "LoadImage"}
        assert len(load_nodes) == 3
    finally:
        os.unlink(img)


if __name__ == "__main__":
    test_load_api_workflow()
    test_inject_prompt()
    test_inject_prompt_does_not_mutate_original()
    test_inject_model()
    test_inject_seed()
    test_inject_references()
    test_inject_references_skips_missing()
    test_inject_references_empty_list()
    test_inject_references_max_limit()
    print("All workflow loader tests passed!")