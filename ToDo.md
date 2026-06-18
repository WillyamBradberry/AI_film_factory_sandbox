
📋 Task: Fix Character Registry Integration (Web App)
Problem
Web app reads characters from the wrong source. CLI pipeline uses pipeline/character_registry.py which scans database/characters/descriptions/. Web app must use the same logic.


Step 1: Update API Endpoint — GET /api/characters
File: web_app/api/characters.py
Action:

    Replace current logic with pipeline.character_registry.CharacterRegistry
    Registry must scan:
        database/characters/descriptions/ (characters)
        database/characters/monsters/ (monsters, if exists)
    Return JSON array:

    [
  {"id": "komandante", "name": "Komandante", "type": "character", "aliases": ["commander", "komandante", "comandante", "Команданте"]},
  {"id": "hell-dog", "name": "Hell Dog", "type": "monster", class: "enemy"}
]

Acceptance:

    GET /api/characters returns all entries from database/characters/descriptions/
    Names resolved through character_registry.py (with alias support)

---

Step 2: Add "Refresh Character List" Button
File: web_app/static/js/detail.js
Action:

    Add button next to character dropdown:
        <button id="btn-refresh-characters" 
            title="Refresh characters"
            class="w-8 h-8 flex items-center justify-center bg-dark-700 text-gray-400 rounded hover:bg-blue-600 hover:text-white transition-colors">
            🔄
        </button>

    On click:
        fetch('/api/characters')
        Update character dropdown options
        Save result to localStorage cache
        Show toast: "Characters updated: N found"

Acceptance:

    Button visible in Detail View (next to "Add Character")
    Click refreshes list from registry
    New characters from database/characters/descriptions/ appear immediately

---

Step 3: Create Registry Snapshot Cache
File: database/registry/characters.json (new)
Action:

    When GET /api/characters is called (or Refresh button clicked):
        Scan database/characters/descriptions/ via CharacterRegistry
        Save snapshot to database/registry/characters.json
        Format:
        {
            "updated": "2026-06-19T01:10:00",
            "characters": [...],
            "monsters": [...]
        }

Acceptance:

    File created on first request
    Contains all characters and monsters (enemies) from descriptions
    Used as fast cache for subsequent reads


---

Step 4: Unify Data Flow
Architecture:

database/characters/descriptions/  →  character_registry.py  →  GET /api/characters  →  Web UI
                                              ↓
                                    database/registry/characters.json (cache)

Rule: character_registry.py is the single source of truth for both CLI and Web.

---

Step 5: Testing Checklist

    [ ] GET /api/characters returns correct list from database/characters/descriptions/
    [ ] Refresh button updates dropdown in real-time
    [ ] database/registry/characters.json created and populated
    [ ] New character file in database/characters/descriptions/ appears after Refresh
    [ ] CLI --checkup and Web UI show identical character lists

---
Execution Order for Cline

1. Update web_app/api/characters.py (use CharacterRegistry)
2. Add button + logic in web_app/static/js/detail.js
3. Add snapshot saving to database/registry/characters.json
4. Test: GET /api/characters returns correct data