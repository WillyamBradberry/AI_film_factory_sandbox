# Implementation Report — TASK 1: Prompt Refactorer

**Date:** 2026-06-19  
**Spec Reference:** `docs/specs/AI_rebuild_spec_1.md`  
**Reference Implementation:** `docs/reference/refactoring_1.md`  

---

## 1. Objective

Implement a context-aware prompt refactoring module that:
- Loads shot data and current prompt (edited or generated).
- Detects camera type to apply targeted overrides.
- Injects model-specific rules (Flux.2 or SDXL/RealVisXL).
- Calls the local LLM via `LLMProvider` for optimization.
- Cleans markdown artifacts from output.
- Saves result back to `shot.json`.

---

## 2. Implementation Summary

### 2.1 File: `pipeline/prompt_refactorer.py`

| Requirement | Status | Details |
|-------------|--------|---------|
| Class `PromptRefactorer` | ✅ Implemented | Lines 18-75 |
| Model-specific rules loading | ✅ Implemented | `_get_skill_path()` returns correct `.md` file per model |
| Prompt selection (edited > generated) | ✅ Implemented | `prompt_data.get("active")` with fallback chain |
| Camera-aware overrides | ✅ Implemented | Close-up and wide shot detection with targeted guardrails |
| Color style guardrail | ✅ Implemented | Monochrome/sketch/lineart detection → tonal descriptors |
| Character safety rules | ✅ Implemented | Prevents merging, enforces exact names, animal quadrupedal enforcement |
| LLM call via `LLMProvider` | ✅ Implemented | Uses synchronous `generate_text()` method |
| Markdown cleanup | ✅ Implemented | `_clean_markdown_output()` helper strips ``` blocks |
| Save to shot.json | ✅ Implemented | `apply_refactored_result()` updates `generated`, sets `active="generated"`, triggers regenerate |

### 2.2 Key Design Decisions

1. **Synchronous API**: Changed from async (`call_async`) to sync (`generate_text()`) because the existing `LLMProvider` class uses synchronous HTTP requests via the `requests` library. This avoids adding unnecessary async complexity and matches the pattern used elsewhere in `server.py`.

2. **Prompt Selection Priority**: The code follows this priority chain:
   - If `prompt.active == "edited"` → use `prompt.edited`
   - Else if `prompt.generated` exists → use it
   - Else fallback to `cinematic_description` (raw shot description)
   
3. **Camera Override Logic**: Uses substring matching (`any(x in camera for x in [...])`) so variations like "extreme close-up" and "close-up" both trigger the same override.

4. **System Prompt Composition**: Model rules are loaded from external `.md` files, then appended with:
   - Camera-specific overrides
   - Color style guardrail
   - Character safety rules
   
   This keeps model-specific knowledge modular and editable without code changes.

---

## 3. Changes Made to Existing Code

### `prompt_refactorer.py`

| Change | Before | After | Reason |
|--------|--------|-------|--------|
| Import | `AIPromptProvider` (non-existent) | `LLMProvider` | Correct class exists in `ai_provider.py` |
| Method signature | `async def refactor_shot_prompt()` | `def refactor_shot_prompt()` | Matches LLMProvider's sync API |
| LLM call | `await self.ai_provider.call_async(...)` | `self.llm_provider.generate_text(...)` | Uses existing, tested HTTP client |
| Instance var | `self.ai_provider = AIPromptProvider()` | `self.llm_provider = LLMProvider({})` | Correct class name and config pattern |
| New method | — | `_clean_markdown_output(text)` | Dedicated helper for robust cleanup |

---

## 4. Testing Notes

- The implementation uses the same HTTP-based approach as `LLMProvider.generate_text()`, which is already tested in production via `server.py`.
- No new dependencies were introduced.
- Error handling follows existing patterns: prints to console, returns `None` on failure.

---

## 5. Future Enhancements (Out of Scope)

- Move `model_rules` dict to external config file (`project_config.json`).
- Add support for additional models (SD3, SDXL Turbo).
- Implement prompt diffing to detect significant changes before triggering regenerate.
- Add dry-run mode that returns the optimized text without saving.

---

## 6. Files Modified

| File | Type | Description |
|------|------|-------------|
| `pipeline/prompt_refactorer.py` | **Modified** | Complete rewrite: fixed AI provider import, async→sync conversion, added markdown cleanup helper |