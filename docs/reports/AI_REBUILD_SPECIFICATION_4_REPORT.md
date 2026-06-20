# Implementation Report: AI Rebuild UX & Auto-Save (Spec 4)

## Overview
Implemented header action panel with auto-save integration for the Shot Detail View in `web_app/static/js/detail.js`.

## Changes Made

### 1. Header Action Panel (`renderHeaderActionPanel`)
- Created new method `renderHeaderActionPanel(shot)` that renders two action buttons:
  - **🔄 AI Rebuild** (indigo background)
  - **🖼️ AI Generate** (emerald/green background)
- Buttons are placed at the top of the editor panel, immediately above the prompt textarea
- Disabled state applied when shot status is not "complete"
- Uses Tailwind-compatible inline styles for consistent appearance

### 2. Auto-Save Logic (`autoSavePrompt`)
- Created new method `autoSavePrompt(shot)` that:
  - Extracts current value from the prompt textarea
  - Compares against saved state to detect changes
  - Silently saves edited prompt to API before executing any AI action
  - Throws error on failure (propagated to caller for proper feedback)

### 3. Auto-Save Integration in Button Handlers
- Added new click event handlers for `btn-ai-rebuild` and `btn-ai-generate`:
  - Both call `autoSavePrompt(shot)` before triggering their respective API calls
  - Show "⏳ Saving..." spinner during auto-save process
  - Display appropriate success/error feedback messages
  - Re-render detail view after action completes

### 4. Layout Updates
- Modified `render()` method to include `${this.renderHeaderActionPanel(shot)}` at the top of the editor section
- Panel uses dark background (`bg-dark-800`) with border bottom for visual separation

## Files Modified
| File | Changes |
|------|---------|
| `web_app/static/js/detail.js` | Added `renderHeaderActionPanel()`, `autoSavePrompt()` methods; updated `bindEvents()` and `render()` |

## Key Design Decisions
1. **Auto-save triggers silently** - User does not see a save notification unless there's an error
2. **Error propagation** - If auto-save fails, the AI action is NOT executed to prevent saving stale data
3. **Disabled state during processing** - Button shows "⏳ Saving..." to indicate ongoing work
4. **Preserved existing buttons** - Original action buttons (🔧 Rebuild, 🎨 Regenerate) remain unchanged below

## Testing Checklist
- [ ] Open shot detail view for a complete shot
- [ ] Verify AI Rebuild and AI Generate buttons appear at top of editor panel
- [ ] Edit prompt text manually
- [ ] Click AI Rebuild button - verify prompt is auto-saved before action
- [ ] Click AI Generate button - verify prompt is auto-saved before action
- [ ] Test with unmodified prompt (no changes) - should skip save silently
- [ ] Verify disabled state when shot status != "complete"