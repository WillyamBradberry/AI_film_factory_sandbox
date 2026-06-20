## 4. Frontend Changes (static/js/detail.js)


function renderActions(shotId, episode) {
    // ... existing code ...
    
    const container = document.createElement('div');
    container.className = 'flex gap-2 mb-4'; // Moved to top of detail view
    
    // Helper for buttons
    const btnClass = "px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50";

    // --- NEW BUTTONS (Moved here) ---
    
    // Rebuild AI (Refactor prompt)
    const rebuildBtn = document.createElement('button');
    rebuildBtn.className = btnClass;
    rebuildBtn.textContent = '🔄 AI Rebuild';
    rebuildBtn.onclick = () => handleAction(shotId, episode, 'rebuild');
    
    // Regenerate Image (Only image)
    const regenBtn = document.createElement('button');
    regenBtn.className = btnClass + " bg-green-600 hover:bg-green-700";
    regenBtn.textContent = '🖼️ AI Generate';
    regenBtn.onclick = () => handleAction(shotId, episode, 'regenerate');

    // Recreate (Full)
    const recreBtn = document.createElement('button');
    recreBtn.className = btnClass + " bg-red-600 hover