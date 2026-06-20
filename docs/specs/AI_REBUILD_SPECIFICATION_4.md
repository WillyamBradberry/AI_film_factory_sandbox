# TASK 4: Frontend AI Rebuild UX & Auto-Save Specification

## Overview
**Goal:** Improve the User Experience (UX) in the Shot Detail View by optimizing action button placement and implementing an automatic save mechanism before executing LLM tasks.

## Scope
*   **Target File:** `web_app/static/js/detail.js`
*   **Constraint:** Frontend updates only. Do not modify backend logic or queue handling.

## Requirements

### 1. UI Layout Updates
*   Move the action buttons (**🔄 AI Rebuild** and **🖼️ AI Generate**) to the top of the shot detail panel, placing them immediately above the text editor/prompt area.
*   Use existing styling conventions (Tailwind CSS).

### 2. Auto-Save Implementation
*   Replace manual save workflow with automatic triggers before actions.
*   **Logic:** Before executing any action (`triggerTaskAction`), automatically extract the current value from the prompt editor and dispatch a silent auto-save payload to `shot.json`.
*   This ensures the LLM receives the user's latest manual modifications without explicit user interaction.

### 3. Functionality Preservation
*   Preserve existing API calls and queue logic structure.
*   Ensure "disabled" states are handled correctly during processing.

## Implementation Guide (Step-by-Step)

1.  **Locate Renderer:** Open `web_app/static/js/detail.js`. Find the container where action buttons are rendered (e.g., inside `renderActions` or the main detail view render method).
2.  **Create Header Panel:** Implement a function to render a header panel containing the action buttons.
3.  **Implement Auto-Save Interceptor:** In the click event of both buttons, call the auto-save logic *before* triggering the task action.

### Reference Code Template

Use the following pattern for the button rendering and event handling:

```javascript
// ... inside web_app/static/js/detail.js ...

/**
 * Renders the top action panel with Auto-Save integration
 */
function renderHeaderActionPanel(shotId, episode) {
    const actionPanel = document.createElement('div');
    // Styling: Top placement, gray background border bottom separation
    actionPanel.className = 'flex gap-3 mb-4 p-3 bg-gray-800 rounded-lg justify-start border-b border-gray-700';

    const baseBtnStyle = "px-4 py-2 font-semibold text-sm rounded shadow transition duration-150 disabled:opacity-50";

    // --- Rebuild Button ---
    const rebuildBtn = document.createElement('button');
    rebuildBtn.className = `${baseBtnStyle} bg-indigo-600 hover:bg-indigo-700 text-white`;
    rebuildBtn.innerHTML = '🔄 AI Rebuild';
    
    rebuildBtn.onclick = async () => {
        // 1. Auto-save current edits first
        await saveCurrentEditsToJSON(shotId, episode);
        // 2. Trigger the action
        triggerTaskAction(shotId, episode, 'rebuild');
    };

    // --- Generate Button ---
    const generateBtn = document.createElement('button');
    generateBtn.className = `${baseBtnStyle} bg-emerald-600 hover:bg-emerald-700 text-white`;
    generateBtn.innerHTML = '🖼️ AI Generate';
    
    generateBtn.onclick = async () => {
        // 1. Auto-save current edits first
        await saveCurrentEditsToJSON(shotId, episode);
        // 2. Trigger the action
        triggerTaskAction(shotId, episode, 'regenerate');
    };

    actionPanel.appendChild(rebuildBtn);
    actionPanel.appendChild(generateBtn);
    
    return actionPanel;
}

// NOTE: Ensure this panel is prepended at the very top of your detail layout node.
```

## Deliverables
1.  **Updated `detail.js`**: Refactored to include the header panel and auto-save logic.
2.  **Implementation Report**: Brief description of changes made (specifically regarding the auto-save interception).
3.  **List of Modified Files**.
