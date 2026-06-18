"""
Entities API — CRUD operations for characters and monsters (entities).

Endpoints:
    GET  /api/entities                     — List all entities
    GET  /api/entities/{entity_id}          — Get entity detail by id or alias
    GET  /api/entities/characters           — List only character entities
    GET  /api/entities/monsters             — List only monster entities
    GET  /api/entities/search               — Search entities by query string
"""

import os
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["entities"])


def _get_registry(request: Request):
    """Get the CharacterRegistry from app state."""
    return request.app.state.registry


@router.get("/entities")
async def list_all_entities(request: Request):
    """List all registered entities (characters + monsters)."""
    registry = _get_registry(request)
    entities = registry.list_all_entities()
    return JSONResponse(status_code=200, content={"count": len(entities), "entities": entities})


@router.get("/entities/characters")
async def list_characters(request: Request):
    """List only character entities."""
    registry = _get_registry(request)
    characters = registry.get_entities_by_type("character")
    return JSONResponse(status_code=200, content={"count": len(characters), "entities": characters})


@router.get("/entities/monsters")
async def list_monsters(request: Request):
    """List only monster entities."""
    registry = _get_registry(request)
    monsters = registry.get_entities_by_type("monster")
    return JSONResponse(status_code=200, content={"count": len(monsters), "entities": monsters})


@router.get("/entities/search")
async def search_entities(request: Request, query: str = Query(..., alias="q", min_length=1)):
    """Search entities by name or alias.

    Returns all entities whose canonical id or any alias contains the query string (case-insensitive).
    """
    registry = _get_registry(request)
    q_lower = query.lower().replace(" ", "").replace("-", "")
    
    results = []
    for entity in registry.list_all_entities():
        eid = entity.get("id", "").lower().replace(" ", "").replace("-", "")
        aliases_raw = [a.lower().replace(" ", "").replace("-", "") for a in entity.get("aliases", [])]
        
        if q_lower in eid or any(q_lower in a for a in aliases_raw):
            results.append(entity)
    
    return JSONResponse(status_code=200, content={
        "query": query,
        "count": len(results),
        "entities": results
    })


@router.get("/entities/{entity_id}")
async def get_entity_detail(entity_id: str, request: Request):
    """Get entity detail by canonical id or any known alias.

    Returns full entity data including description and image path (if available).
    """
    registry = _get_registry(request)
    
    # Try lookup by id first
    entity = registry.get_entity_by_id(entity_id)
    
    # Fall back to name/alias lookup
    if not entity:
        entity = registry.get_entity_by_name(entity_id)
    
    if not entity:
        return JSONResponse(
            status_code=404,
            content={"error": f"Entity '{entity_id}' not found"}
        )
    
    # Enrich with image path for characters
    enriched = dict(entity)
    if entity.get("type") == "character":
        img_path = registry.get_entity_image_path(entity_id)
        if img_path:
            enriched["image_path"] = os.path.relpath(img_path, request.app.state.project_root)
    
    # Get description (from entity data or fallback)
    desc = registry.get_entity_description(entity_id)
    if desc and "description" not in enriched:
        enriched["description"] = desc
    
    return JSONResponse(status_code=200, content=enriched)
