# Task 01: Thumbnail Strip CSS Styles

## Goal
Add CSS styles for thumbnail preview strip, dots indicators, and navigation buttons below the main image in detail view.

## Changes Required

### File: `AI_Film_Factory_Sandbox/web_app/static/css/detail.css` (new file or inline in detail.js)
Add these new CSS classes:

```css
/* Thumbnail Strip Container */
.thumbnail-strip {
    position: relative;
    width: 100%;
    height: 80px;
    overflow-x: auto;
    overflow-y: hidden;
    padding: 8px 4px 4px 4px;
    background: rgba(26, 28, 37, 0.9);
    border-top: 1px solid #2f3347;
}

.thumbnail-strip::-webkit-scrollbar {
    height: 4px;
}

.thumbnail-strip::-webkit-scrollbar-track {
    background: transparent;
}

.thumbnail-strip::-webkit-scrollbar-thumb {
    background: #3f4357;
    border-radius: 2px;
}

/* Individual Thumbnail Item */
.thumbnail-item {
    flex-shrink: 0;
    width: 64px;
    height: 48px;
    cursor: pointer;
    border: 2px solid transparent;
    border-radius: 4px;
    overflow: hidden;
    transition: all 0.15s ease;
}

.thumbnail-item:hover {
    border-color: #3b82f6;
    transform: scale(1.1);
}

.thumbnail-item.active {
    border-color: #f97316;
    box-shadow: 0 0 8px rgba(249, 115, 22, 0.4);
}

.thumbnail-item img {
    width: 100%;
    height: 100%;
    object-fit: cover;
}

/* Dots Indicator Container */
.dots-indicator {
    display: flex;
    justify-content: center;
    gap: 8px;
    padding: 6px 0;
}

.dots-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background-color: #3f4357;
    cursor: pointer;
    transition: all 0.2s ease;
}

.dots-dot.active {
    background-color: #f97316;
    transform: scale(1.3);
    box-shadow: 0 0 6px rgba(249, 115, 22, 0.5);
}

.dots-dot:hover:not(.active) {
    background-color: #5b6378;
}

/* Navigation Buttons Row */
.image-nav-buttons {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 12px;
    padding: 8px 4px;
    background: rgba(26, 28, 37, 0.7);
}

.image-nav-btn {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: #2f3347;
    color: #e5e7eb;
    border: 1px solid #4b5069;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.15s ease;
}

.image-nav-btn:hover:not(:disabled) {
    background: #3b82f6;
    border-color: #60a5fa;
}

.image-nav-btn:disabled {
    opacity: 0.3;
    cursor: not-allowed;
}

.image-nav-btn svg {
    width: 16px;
    height: 16px;
}

/* Image count label */
.image-count-label {
    font-size: 0.7rem;
    color: #9ca3af;
    padding: 0 8px;
}

/* Hover overlay for select button */
.select-overlay {
    position: absolute;
    inset: 0;
    background: rgba(0, 0, 0, 0.4);
    display: flex;
    align-items: center;
    justify-content: center;
    opacity: 0;
    transition: opacity 0.2s ease;
    pointer-events: none;
}

.image-container:hover .select-overlay {
    opacity: 1;
    pointer-events: auto;
}

.select-btn {
    padding: 8px 20px;
    background: #f97316;
    color: white;
    border-radius: 6px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
    box-shadow: 0 2px 8px rgba(249, 115, 22, 0.4);
}

.select-btn:hover {
    background: #ea580c;
    transform: scale(1.05);
}
```

### File: `AI_Film_Factory_Sandbox/web_app/static/js/detail.js`
Add these JavaScript methods to DetailView class:
- `renderThumbnailStrip()` — generates HTML for thumbnail strip + dots + nav buttons
- `bindThumbnailEvents()` — handles all event bindings for the new UI elements

## Acceptance Criteria
- [ ] CSS classes compile and apply correctly in browser
- [ ] Thumbnail strip displays horizontally scrollable bar below main image
- [ ] Dots show count of images with current one highlighted in orange
- [ ] Navigation buttons are centered between thumbnail strip and dots
- [ ] Hover effects work on thumbnails and buttons
- [ ] Select overlay appears on image hover

## Dependencies
- Depends on: task_02 (API endpoint for shot images)
- Used by: task_03, task_04, task_05