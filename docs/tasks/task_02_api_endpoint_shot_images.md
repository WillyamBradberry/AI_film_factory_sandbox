# Task 02: Backend API Endpoint for Listing Shot Images

## Goal
Add a new API endpoint to list all available images generated for a specific shot. This will be used by the thumbnail strip and navigation features.

## Changes Required

### File: `AI_Film_Factory_Sandbox/web_app/api/shots.py`
Add new endpoint:

```python
@bp.route('/shots/<episode_id>/<shot_id>/images', methods=['GET'])
def list_shot_images(episode_id, shot_id):
    """List all images generated for a specific shot.
    
    Returns JSON array of image info objects with:
    - id: unique identifier (filename without extension)
    - filename: full filename
    - path: relative path for URL construction
    - url: full API URL to the image
    - thumbnail_url: URL to a thumbnail/small preview version
    - is_stage_a: boolean indicating if this is from Stage A (blocking)
    - metadata: extracted PNG metadata if available, null otherwise
    """
    # 1. Validate episode exists
    # 2. Get shot JSON to find render pipeline directories
    # 3. Scan stage_a_blocking and stage_b_final directories
    # 4. For each image file, extract metadata from PNG tEXt chunks if possible
    # 5. Return sorted list of image info dicts
    
    pass
```

### Implementation Details:

1. **Path Resolution:**
   - Base path: `AI_Film_Factory_Sandbox/render_pipeline/{episode_id}/`
   - Stage A dir: `stage_a_blocking/{shot_id}/`
   - Stage B dir: `stage_b_final/{shot_id}/`
   - Also check `shots-media/{episode_id}/` as fallback

2. **Image Discovery:**
   - Look for common image extensions: `.png`, `.jpg`, `.jpeg`
   - Skip temporary files (starting with `.` or `_`)

3. **Metadata Extraction:**
   - Use Python's `Pillow` library to read PNG tEXt chunks
   - Extract key-value pairs where keys include: `prompt`, `negative_prompt`, `seed`, etc.
   - Return as dict, or null if extraction fails

4. **Response Format:**
```json
{
    "shot_id": "shot_15",
    "episode_id": "ideas_test",
    "images": [
        {
            "id": "abc123",
            "filename": "abc123.png",
            "path": "stage_b_final/shot_15/abc123.png",
            "url": "/api/shots-media/ideas_test/stage_b_final/shot_15/abc123.png",
            "thumbnail_url": "/api/shots/ideas_test/shot_15/thumbnails/abc123.jpg",
            "is_stage_a": false,
            "metadata": {
                "prompt": "...",
                "negative_prompt": "...",
                "seed": 1234567890
            }
        },
        ...
    ],
    "total": 5
}
```

## Acceptance Criteria
- [ ] Endpoint returns 200 with valid JSON for existing shot
- [ ] Returns 404 if episode or shot not found
- [ ] All image files in render pipeline dirs are discovered
- [ ] Metadata extraction works for PNG files
- [ ] Images are sorted by creation time (oldest first)

## Dependencies
- Used by: task_03, task_04, task_05, task_06

## Notes
- Consider caching the image list to avoid repeated filesystem scans
- Thumbnail generation may need Pillow or img2data library
- Handle permission errors gracefully