"""
Tests for the new structured prompt builder architecture:
- PromptValidator
- PromptAdapter (controlled vocabulary, conflict resolution, monster suffix)
- PromptBuilder (7-block structured assembly + validation)
"""

import os
import sys
import json

# Prefer `APP_DIR` from `conftest.py`. If not present (direct run), compute it.
if 'APP_DIR' not in globals():
    APP_DIR = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    sys.path.insert(0, APP_DIR)

# BASE_DIR is the AI_Film_Factory_Sandbox root (parent of tests/)
TEST_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(TEST_DIR)


def test_prompt_validator_character_coverage():
    """Test that character coverage validation works."""
    print("=" * 60)
    print("TEST: Validator — Character Coverage")
    print("=" * 60)

    from pipeline.prompt_validator import (
        validate_character_coverage,
        CharacterDescriptionMissingError,
    )

    # Test 1: All characters have descriptions → no errors
    characters = ["Komandante", "Tor"]
    found = {"Komandante": "A rugged man", "Tor": "A young boy"}
    errors = validate_character_coverage(characters, found)
    assert len(errors) == 0, f"Expected 0 errors, got {len(errors)}"
    print("[+] All characters have descriptions: OK")

    # Test 2: Missing description → error
    characters = ["Komandante", "UnknownCharacter"]
    found = {"Komandante": "A rugged man", "UnknownCharacter": None}
    errors = validate_character_coverage(characters, found)
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}"
    assert isinstance(errors[0], CharacterDescriptionMissingError)
    assert "UnknownCharacter" in str(errors[0])
    print(f"[+] Missing character detected: {errors[0]}")
    print("[+] Character coverage validator: OK")


def test_prompt_validator_character_prefix():
    """Test that 'character:' prefix is detected."""
    print("\n" + "=" * 60)
    print("TEST: Validator — Character Prefix")
    print("=" * 60)

    from pipeline.prompt_validator import validate_no_character_prefix, CharacterPrefixError

    # Test 1: Clean text → no errors
    text = "Komandante aims his rifle"
    errors = validate_no_character_prefix(text)
    assert len(errors) == 0, f"Expected 0 errors, got {len(errors)}"
    print("[+] Clean text: OK")

    # Test 2: 'character:' prefix → error
    text = "character: Komandante"
    errors = validate_no_character_prefix(text)
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}"
    assert isinstance(errors[0], CharacterPrefixError)
    print(f"[+] character: prefix detected: {errors[0]}")
    print("[+] Character prefix validator: OK")


def test_prompt_validator_mixed_language():
    """Test that mixed language detection works."""
    print("\n" + "=" * 60)
    print("TEST: Validator — Mixed Language")
    print("=" * 60)

    from pipeline.prompt_validator import validate_single_language

    # Test 1: Pure English → no errors
    text = "Komandante stands in the ruined garage aiming his rifle"
    errors = validate_single_language(text)
    assert len(errors) == 0, f"Expected 0 errors, got {len(errors)}"
    print("[+] Pure English: OK")

    # Test 2: Pure Cyrillic → no errors (but will be flagged later)
    text = "Команданте стоит в разрушенном гараже"
    errors = validate_single_language(text)
    assert len(errors) == 0, f"Expected 0 errors for single language, got {len(errors)}"
    print("[+] Pure Cyrillic: OK")

    # Test 3: Mixed → error (need >10 of each alphabet)
    text = "Komandante стоит в разрушенном гараже ruined garage aiming rifle"
    errors = validate_single_language(text)
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}. Text has mixed content."
    print(f"[+] Mixed language detected: {errors[0]}")
    print("[+] Mixed language validator: OK")


def test_prompt_adapter_controlled_vocabulary():
    """Test that shot types are normalized to controlled vocabulary."""
    print("\n" + "=" * 60)
    print("TEST: Adapter — Controlled Shot Type Vocabulary")
    print("=" * 60)

    from pipeline.prompt_adapter import normalize_shot_type, CONTROLLED_SHOT_TYPES

    # Test mappings
    test_cases = [
        ("medium shot", "Above the waist shot"),
        ("close-up", "Close-up"),
        ("mcu", "Medium close-up"),
        ("full body", "Full body shot"),
        ("wide", "Wide shot"),
        ("garbage angle", None),
    ]

    for raw, expected in test_cases:
        result = normalize_shot_type(raw)
        status = "OK" if result == expected else "FAIL"
        print(f"  [{status}] '{raw}' → '{result}' (expected '{expected}')")
        assert result == expected, f"'{raw}' → '{result}' != '{expected}'"

    print("[+] Controlled vocabulary: OK")


def test_prompt_adapter_monster_suffix():
    """Test that monster suffix is added for canine monsters."""
    print("\n" + "=" * 60)
    print("TEST: Adapter — Monster Suffix")
    print("=" * 60)

    from pipeline.prompt_adapter import get_monster_suffix

    # Test known canine monsters
    for name in ["hell-dog", "hellhound", "barghest", "hellcat"]:
        suffix = get_monster_suffix(name)
        assert suffix is not None, f"Expected suffix for {name}"
        assert "quadrupedal" in suffix
        assert "never humanoid" in suffix
        print(f"  [+] {name}: suffix present")

    # Test non-canine entities
    for name in ["Komandante", "Tor", "human"]:
        suffix = get_monster_suffix(name)
        assert suffix is None, f"Expected no suffix for {name}, got '{suffix}'"
        print(f"  [+] {name}: no suffix (correct)")

    print("[+] Monster suffix: OK")


def test_prompt_adapter_conflict_resolution():
    """Test conflict resolution for categories."""
    print("\n" + "=" * 60)
    print("TEST: Adapter — Conflict Resolution")
    print("=" * 60)

    from pipeline.prompt_adapter import resolve_conflicts

    # Test 1: Single value → keep as-is
    result = resolve_conflicts("lighting", ["harsh daylight"])
    assert result == "harsh daylight"
    print(f"  [+] Single value: OK → '{result}'")

    # Test 2: Multiple same value → dedup, keep one
    result = resolve_conflicts("lighting", ["harsh daylight", "harsh daylight"])
    assert result == "harsh daylight"
    print(f"  [+] Duplicate values: OK → '{result}'")

    # Test 3: Conflicting values → keep first
    result = resolve_conflicts("lighting", ["harsh daylight", "soft light"])
    assert result == "harsh daylight"
    print(f"  [+] Conflicting values: OK → '{result}'")

    # Test 4: Empty → None
    result = resolve_conflicts("lighting", [])
    assert result is None
    print(f"  [+] Empty: OK → None")

    print("[+] Conflict resolution: OK")


def test_prompt_builder_structured_output():
    """Test that PromptBuilder produces structured 7-block output."""
    print("\n" + "=" * 60)
    print("TEST: PromptBuilder — Structured Output")
    print("=" * 60)

    from pipeline.prompt_builder import PromptBuilder

    builder = PromptBuilder(BASE_DIR)

    # Test with a shot that has all fields
    test_shot = {
        "shot_id": "001",
        "cinematic_description": "Komandante stands up from behind cover and aims his rifle at the oncoming hell-dog.",
        "reusable_prompt": (
            "[Composition]: Komandante in foreground, aiming right. Hell-dog charging from background.\n"
            "[Subject]: Komandante\n"
            "[Enemies]: hell-dog-white-death\n"
            "[Lighting]: harsh daylight"
        ),
        "main_characters": ["Komandante"],
        "enemies": ["hell-dog-white-death"],
        "location": "Ruined Garage",
    }

    try:
        prompt = builder.build_prompt(
            test_shot,
            screenplay_characters=["Komandante", "Tor"],
            screenplay_monsters=["hell-dog-white-death"],
            style_block="Create the image as a black and white line art comic book panel.",
        )
    except Exception as e:
        print(f"[-] BUILD ERROR: {e}")
        import traceback
        traceback.print_exc()
        assert False, f"PromptBuilder raised exception: {e}"

    print(f"\n[+] Generated prompt ({len(prompt)} chars):\n")
    print(prompt)
    print("\n---")

    # Verify blocks are present
    assert "[Scene Action]:" in prompt, "Missing [Scene Action] block"
    assert "[Character Definitions]:" in prompt, "Missing [Character Definitions] block"
    assert "[Composition]:" in prompt, "Missing [Composition] block"
    assert "[Camera]:" in prompt, "Missing [Camera] block"
    assert "[Location]:" in prompt, "Missing [Location] block"
    assert "[Style]:" in prompt, "Missing [Style] block"
    assert "[Lighting]:" in prompt, "Missing [Lighting] block"

    # Verify no 'character:' prefix
    assert "character: Komandante" not in prompt, "Found 'character:' prefix in output"
    assert "character: hell-dog" not in prompt, "Found 'character:' prefix for monster"

    # Verify monster suffix
    assert "quadrupedal" in prompt, "Missing monster suffix (quadrupedal)"

    print("[+] All 7 blocks present and validated!")
    print("[+] Character: prefix absent (correct)")
    print("[+] Monster suffix present (correct)")


def test_prompt_builder_missing_character_raises():
    """Test that missing character description raises validation error."""
    print("\n" + "=" * 60)
    print("TEST: PromptBuilder — Missing Character Raises Error")
    print("=" * 60)

    from pipeline.prompt_builder import PromptBuilder
    from pipeline.prompt_validator import CharacterDescriptionMissingError

    builder = PromptBuilder(BASE_DIR)

    # Use a character that doesn't exist in the registry
    test_shot = {
        "shot_id": "999",
        "cinematic_description": "A character with no description appears.",
        "reusable_prompt": "[Composition]: Empty room",
        "main_characters": ["NonexistentCharacter"],
        "location": "Nowhere",
    }

    try:
        prompt = builder.build_prompt(test_shot)
        print(f"[-] ERROR: Expected CharacterDescriptionMissingError but got prompt:\n{prompt}")
        assert False, "Should have raised CharacterDescriptionMissingError"
    except CharacterDescriptionMissingError as e:
        print(f"[+] Correctly raised CharacterDescriptionMissingError: {e}")
    except Exception as e:
        print(f"[-] Wrong exception type: {type(e).__name__}: {e}")
        assert False, f"Expected CharacterDescriptionMissingError, got {type(e).__name__}"


def test_prompt_validator_artistic_injection():
    """Test detection of garbage artistic text."""
    print("\n" + "=" * 60)
    print("TEST: Validator — Artistic Injection Detection")
    print("=" * 60)

    from pipeline.prompt_validator import validate_allowed_sources, ArtisticInjectionError

    # Test 1: Clean text → no errors
    text = "Komandante aims his rifle in the ruined garage"
    errors = validate_allowed_sources(text)
    assert len(errors) == 0, f"Expected 0 errors for clean text, got {len(errors)}"
    print("[+] Clean text: OK")

    # Test 2: Garbage text → errors
    text = "A terrifying depiction of Komandante in extreme angle and distorted perspective"
    errors = validate_allowed_sources(text)
    assert len(errors) > 0, f"Expected errors for garbage text, got 0"
    print(f"[+] Garbage text detected: {len(errors)} errors")
    for err in errors:
        print(f"    - {err}")

    print("[+] Artistic injection detector: OK")


def main():
    print("TESTING NEW STRUCTURED PROMPT ARCHITECTURE")
    print(f"Base directory: {BASE_DIR}")

    tests = [
        ("Character Coverage", test_prompt_validator_character_coverage),
        ("Character Prefix", test_prompt_validator_character_prefix),
        ("Mixed Language", test_prompt_validator_mixed_language),
        ("Controlled Vocabulary", test_prompt_adapter_controlled_vocabulary),
        ("Monster Suffix", test_prompt_adapter_monster_suffix),
        ("Conflict Resolution", test_prompt_adapter_conflict_resolution),
        ("Artistic Injection", test_prompt_validator_artistic_injection),
        ("Structured Output", test_prompt_builder_structured_output),
        ("Missing Character Error", test_prompt_builder_missing_character_raises),
    ]

    passed = 0
    failed = 0

    for name, func in tests:
        print(f"\n{'=' * 60}")
        print(f"RUNNING: {name}")
        print(f"{'=' * 60}")
        try:
            func()
            print(f"\n[✓] PASS: {name}")
            passed += 1
        except Exception as e:
            print(f"\n[✗] FAIL: {name}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'=' * 60}")
    print(f"RESULTS: {passed} passed, {failed} failed out of {len(tests)} tests")
    print(f"{'=' * 60}")

    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)