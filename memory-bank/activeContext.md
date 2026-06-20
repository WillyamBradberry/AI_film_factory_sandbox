# Active Context — AI Film Factory

## Current Session Status (2026-06-20)

### Completed Work

1-28. (All previous bug fixes remain)

29. **Resolved: Regenerate now works after server restart**
    - Error "name 'load_shot_json' is not defined" was caused by stale Python bytecode cache (.pyc)
    - Import was present in shot_manager.py all along
    - Solution: Full server restart (Ctrl+C → python pipeline/server.py --app)
    - Regenerate button now works correctly

### Current State

All bugs fixed. All features working:
- Rebuild: sends data to LLM, extracts clean prompt, saves to shot.json
- Regenerate: calls ComfyUI, generates image, updates shot.json
- Ctrl+C: graceful shutdown
- Status reset: completes after successful operations

### Next Steps

1. Consider removing excessive debug logging for production
2. User testing and validation

---

## Previous Session Summary (v3 Bug Fixes)

### Current Objective

Bug fixes for Web UI (v3 — all root causes fixed):
1. **Progress bar in detail view** — type mismatch (number vs string) prevented progress updates
2. **Progress lost after navigation** — scoping bug + no seed from API + stale sessionStorage
3. **Grid sort order** — numeric sort with fallback by shot_id

### Bug Fixes Applied (v3)

#### Bug 1: Progress bar not visible in detail view
- **Root cause 1 (type mismatch)**: `updateProgressUI()` compared `detailView.currentShot?.shot_id === shotId` — number vs string
- **Root cause 2 (fallback 5%)**: Inline HTML in `render()` showed hardcoded 5% placeholder which was never overwritten
- **Fix 1**: `String(detailView.currentShot?.shot_id) === shotId` in both `updateProgressUI()` and `handleComplete()`
- **Fix 2**: Changed inline placeholder to show "Queued... awaiting progress" with 2% (replaced by real data when WS message arrives)

#### Bug 2: Progress lost after navigation
- **Root cause 1 (scoping)**: `const progressShotId` inside `case 'progress':` referenced in `case 'complete':` → ReferenceError
- **Root cause 2 (no seed)**: After page reload, `activeGenerations` was empty — no way to know which shots were in progress
- **Root cause 3 (sessionStorage)**: Previously added persistence restored stale data, making progress stuck
- **Fix 1**: Moved `progressShotId` to function scope before switch
- **Fix 2**: `grid.js:loadEpisode()` now scans API results for shots with non-complete status (`rebuild`/`regenerate`/`recreate`) and seeds them into `activeGenerations` with `{percent:0, message:'Queued...'}`
- **Fix 3**: Removed broken `sessionStorage` persistence entirely

**Restored flow after navigation:**
1. Page reloads → `activeGenerations` empty
2. `gridView.loadEpisode()` fetches shots → finds shot with `status:'regenerate'` → seeds `{0%, 'Queued...'}`
3. Grid renders with progress overlay showing "Queued..."
4. WebSocket connects, subscribes, sends `progress` → overlay updates with real percent
5. WebSocket sends `complete` → overlay removed, image refreshed

#### Bug 3: Grid sort order (shot_1, shot_10, shot_2...)
- **Fix**: `shots.sort(key=lambda s: (s.get("shot_number") is None, s.get("shot_number", 0) or 0, int(s.get("shot_id", 0))))` — shots without shot_number go last, then numeric sort with fallback by shot_id

### Files Modified
| File | Changes |
|------|---------|
| `web_app/api/shots.py` | Added sort in `list_shots()` |
| `web_app/static/js/ws.js` | Fixed scoping bug, removed sessionStorage, fixed type comparison |
| `web_app/static/js/detail.js` | Fixed inline progress placeholder (no hardcoded 5%) |
| `web_app/static/js/grid.js` | Added seed of activeGenerations from API results |

### Важно для тестирования
1. **Перезапустить сервер**: Ctrl+C → `python pipeline/server.py --app`
2. **Hard refresh браузера (Ctrl+F5)**
3. В DevTools → Console проверить отсутствие ReferenceError
4. Запустить генерацию шота → перейти в detail view → проверить полоску прогресса
5. Нажать ← назад → проверить что прогресс остался на thumbnail

---

*Last updated: 2026-06-20 (Memory Bank consolidation)*