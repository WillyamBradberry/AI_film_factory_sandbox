/**
 * Grid View — renders the storyboard shot grid.
 *
 * Features:
 *   - Responsive CSS Grid (2-6 columns)
 *   - Lazy loading images via IntersectionObserver
 *   - Hover overlay with metadata
 *   - Status badges
 *   - Episode selector integration
 *   - Filter by state, character, location
 *   - Dot strip overlay + mouse navigation for multi-image shots
 */

class GridView {
    constructor() {
        this.container = document.getElementById('shot-grid');
        this.currentEpisode = null;
        this.shots = [];
        this.filteredShots = [];
        this.activeFilter = 'all';
        this.observer = null;
    }

    /**
     * Initialize IntersectionObserver for lazy loading.
     */
    initObserver() {
        if (this.observer) {
            this.observer.disconnect();
        }

        this.observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const img = entry.target.querySelector('img[data-src]');
                    if (img) {
                        img.src = img.dataset.src;
                        img.removeAttribute('data-src');
                    }
                    this.observer.unobserve(entry.target);
                }
            });
        }, {
            rootMargin: '200px 0px',
        });
    }

    /**
     * Load shots for an episode and render the grid.
     */
    async loadEpisode(episodeId) {
        if (!episodeId) return;

        this.currentEpisode = episodeId;
        this.showLoading();

        try {
            this.shots = await api.getShots(episodeId);
            this.applyFilter();
        } catch (err) {
            this.showError(`Failed to load shots: ${err.message}`);
        }
    }

    /**
     * Apply the current filter and re-render.
     */
    applyFilter() {
        const filter = this.activeFilter;

        if (filter === 'all') {
            this.filteredShots = [...this.shots];
        } else {
            this.filteredShots = this.shots.filter(shot => {
                return shot.state === filter;
            });
        }

        this.render();
    }

    /**
     * Set the active filter and re-render.
     */
    setFilter(filter) {
        this.activeFilter = filter;
        this.applyFilter();
    }

    /**
     * Render the grid with filtered shots.
     */
    render() {
        if (!this.container) return;

        if (this.filteredShots.length === 0) {
            this.container.innerHTML = `
                <div class="col-span-full flex flex-col items-center justify-center py-20 text-gray-500">
                    <span class="text-4xl mb-3">🎬</span>
                    <span>No shots found</span>
                </div>
            `;
            return;
        }

        this.initObserver();

        // Build grid HTML
        let html = '';
        for (const shot of this.filteredShots) {
            html += this.renderCard(shot);
        }

        this.container.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
                ${html}
            </div>
        `;

        // Observe all cards for lazy loading
        this.container.querySelectorAll('.shot-card').forEach(card => {
            this.observer.observe(card);
        });

        // Init dot strip navigation for each card
        this.container.querySelectorAll('.shot-card').forEach(card => {
            this._initCardDotNav(card);
        });

        // Re-apply active progress indicators so they survive the re-render.
        if (typeof progressSocket !== 'undefined' && progressSocket) {
            progressSocket.onGridRerendered();
        }
    }

    /**
     * Initialize dot strip navigation on a card (mouse move = frame switching).
     */
    _initCardDotNav(card) {
        const imgArea = card.querySelector('.card-image-area');
        const dotsContainer = card.querySelector('.card-dots');
        const images = card._cardImages;
        if (!images || images.length < 2) return;

        // Mouse move over the image area
        imgArea?.addEventListener('mousemove', (e) => {
            const rect = imgArea.getBoundingClientRect();
            const x = e.clientX - rect.left;
            const pct = x / rect.width;
            const idx = Math.min(Math.floor(pct * images.length), images.length - 1);
            _updateCardImage(card, idx);
        });

        // Click on dots also changes frame
        dotsContainer?.addEventListener('click', (e) => {
            const dot = e.target.closest('.card-dot');
            if (!dot) return;
            const idx = parseInt(dot.dataset.index);
            _updateCardImage(card, idx);
        });
    }

    /**
     * Render a single shot card.
     */
    renderCard(shot) {
        const shotNumber = shot.shot_number || parseInt(shot.shot_id) || '?';
        const title = shot.title || `Shot ${shotNumber}`;
        let thumbUrl = shot.thumbnail_url || '';

        // The server provides mtime-based cache busters via _add_cache_buster().
        if (thumbUrl && !thumbUrl.includes('?')) {
            thumbUrl += '?v=0';
        }

        let status = shot.status || 'complete';
        let state = shot.state || 'ready';

        // Override with generating if there's an active WebSocket generation.
        if (typeof progressSocket !== 'undefined' && progressSocket && progressSocket.isGenerating(String(shot.shot_id))) {
            status = 'generating';
        }

        // Status badge
        const statusBadge = this.getStatusBadge(status, state);

        const progressState = (typeof progressSocket !== 'undefined' && progressSocket)
            ? progressSocket.getGenerationState(String(shot.shot_id))
            : null;
        const isGenerating = !!progressState;
        const generatingOverlay = isGenerating ? `
            <div class="progress-overlay absolute inset-0 bg-black/20 flex items-center justify-center pointer-events-none">
                <div class="flex items-center gap-2 bg-dark-900/80 px-3 py-2 rounded-lg">
                    <div class="loading-spinner !w-5 !h-5"></div>
                    <span class="text-white text-sm font-bold">${progressState ? `${progressState.message || 'Generating...'} ${Math.round(progressState.percent)}%` : 'Generating...'}</span>
                </div>
            </div>
        ` : '';

        // Characters
        const charTags = (shot.characters || []).map(c =>
            `<span class="px-2 py-0.5 rounded bg-blue-900 text-blue-200 text-xs">#${c}</span>`
        ).join('');

        // Enemies
        const enemyTags = (shot.enemies || []).map(e =>
            `<span class="px-2 py-0.5 rounded bg-red-900 text-red-200 text-xs">#${e}</span>`
        ).join('');

        // Preload all images for this shot (async, non-blocking)
        const cardId = `card-${shot.shot_id}-${Date.now()}`;
        setTimeout(() => this._loadCardImages(cardId, shot), 0);

        return `
            <div class="shot-card group relative rounded-lg overflow-hidden bg-dark-800 hover:ring-2 hover:ring-blue-500 cursor-pointer"
                 data-uuid="${shot.uuid || ''}"
                 data-shot-id="${shot.shot_id}"
                 data-episode="${this.currentEpisode}">

                <div class="card-image-area relative w-full aspect-video bg-dark-700">
                    ${thumbUrl ? `
                        <img id="${cardId}-img" src="${thumbUrl}"
                             class="w-full h-full object-cover"
                             alt="${title}"
                             loading="lazy">
                    ` : `
                        <div class="w-full h-full flex items-center justify-center text-gray-600 text-sm">
                            No image
                        </div>
                    `}

                    <!-- Status badge -->
                    ${statusBadge}

                    <!-- State badge -->
                    <div class="absolute top-2 left-2 px-2 py-1 text-xs rounded
                        ${state === 'approved' ? 'bg-green-700 text-green-200' :
                          state === 'generated' ? 'bg-blue-700 text-blue-200' :
                          state === 'archived' ? 'bg-gray-700 text-gray-400' :
                          'bg-yellow-700 text-yellow-200'} status-badge">
                        ${state}
                    </div>

                    ${generatingOverlay}

                    <!-- Dot strip (overlaid at bottom of image) -->
                    <div class="card-dots absolute bottom-1 left-0 right-0 flex justify-center gap-1.5 px-2 py-1">
                        <span class="card-dot active" data-index="0"></span>
                    </div>
                </div>

                <!-- Info bar -->
                <div class="p-2">
                    <div class="text-sm font-bold text-white">Shot ${shotNumber}</div>
                    <div class="text-xs text-gray-400 truncate">${title}</div>
                </div>

                <!-- Info button (bottom-right corner) -->
                <button class="info-btn absolute bottom-2 right-2 w-6 h-6 rounded-full bg-dark-900/80 text-white text-xs font-bold hover:bg-blue-600 transition-colors"
                        title="Shot info">
                    ?
                </button>

                <!-- Hover overlay (appears on info button hover) -->
                <div class="info-overlay absolute bottom-8 right-2 bg-dark-900/95 border border-dark-600 rounded-lg p-3 opacity-0 pointer-events-none transition-opacity z-10 w-48 shadow-xl">
                    ${charTags || enemyTags ? `
                        <div class="text-xs text-gray-300 mb-1">Characters:</div>
                        <div class="flex flex-wrap gap-1 mb-2">
                            ${charTags}
                            ${enemyTags}
                        </div>
                    ` : ''}
                    ${shot.location ? `<div class="text-xs text-gray-300">📍 ${shot.location}</div>` : ''}
                    ${shot.style ? `<div class="text-xs text-gray-300">🎨 ${shot.style}</div>` : ''}
                    ${shot.model ? `<div class="text-xs text-gray-300">🤖 ${shot.model}</div>` : ''}
                </div>
            </div>
        `;
    }

    /**
     * Load all images for a card and setup dot nav.
     */
    async _loadCardImages(cardId, shot) {
        if (!this.currentEpisode) return;
        try {
            const result = await api.listShotImages(this.currentEpisode, shot.shot_id);
            if (!result.images || result.images.length < 2) return;

            const images = result.images;
            const card = document.getElementById(`${cardId}-img`)?.closest('.shot-card');
            if (!card) return;

            // Store images on the card
            card._cardImages = images;

            // Update dots container
            const dotsContainer = card.querySelector('.card-dots');
            if (dotsContainer) {
                let dotsHtml = '';
                images.forEach((_, i) => {
                    dotsHtml += `<span class="card-dot ${i === 0 ? 'active' : ''}" data-index="${i}"></span>`;
                });
                dotsContainer.innerHTML = dotsHtml;
            }

            // Init nav
            this._initCardDotNav(card);
        } catch (err) {
            // silently ignore — single image only
        }
    }

    /**
     * Get status badge HTML based on shot status.
     */
    getStatusBadge(status, state) {
        const badges = {
            'complete': { emoji: '\u2713', color: 'bg-green-600', text: 'text-white' },
            'rebuild': { emoji: '\uD83D\uDD27', color: 'bg-yellow-600', text: 'text-white' },
            'regenerate': { emoji: '\uD83C\uDFA8', color: 'bg-blue-600', text: 'text-white' },
            'recreate': { emoji: '\uD83D\uDD04', color: 'bg-red-600', text: 'text-white' },
            'generating': { emoji: '\uD83C\uDFA8', color: 'bg-blue-600', text: 'text-white' },
        };

        const badge = badges[status] || { emoji: '?', color: 'bg-gray-600', text: 'text-white' };

        return `
            <div class="absolute top-2 right-2 px-2 py-1 text-xs rounded ${badge.color} ${badge.text} status-badge"
                 data-status="${status}">
                ${badge.emoji} ${status}
            </div>
        `;
    }

    /**
     * Show loading spinner.
     */
    showLoading() {
        if (!this.container) return;
        this.container.innerHTML = `
            <div class="col-span-full flex items-center justify-center py-20">
                <div class="loading-spinner mr-3"></div>
                <span class="text-gray-500">Loading storyboard...</span>
            </div>
        `;
    }

    /**
     * Show error message.
     */
    showError(message) {
        if (!this.container) return;
        this.container.innerHTML = `
            <div class="col-span-full flex flex-col items-center justify-center py-20 text-red-400">
                <span class="text-4xl mb-3">⚠️</span>
                <span>${message}</span>
                <button onclick="gridView.loadEpisode(gridView.currentEpisode)" class="mt-4 px-4 py-2 bg-blue-600 rounded text-sm hover:bg-blue-500">
                    Retry
                </button>
            </div>
        `;
    }
}

/**
 * Update a card's displayed image to a specific index.
 */
function _updateCardImage(card, idx) {
    const images = card._cardImages;
    if (!images || !images[idx]) return;
    const img = card.querySelector('.card-image-area img');
    if (!img) return;
    img.src = images[idx].url;

    // Update dots
    card.querySelectorAll('.card-dot').forEach(dot => {
        dot.classList.toggle('active', parseInt(dot.dataset.index) === idx);
    });
}

// Global instance
let gridView = null;

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => {
    gridView = new GridView();

    // Episode selector change
    const selector = document.getElementById('episode-selector');
    if (selector) {
        selector.addEventListener('change', (e) => {
            if (gridView) {
                gridView.loadEpisode(e.target.value);
            }
        });
    }

    // Filter buttons
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            const filter = this.dataset.filter;
            document.querySelectorAll('.filter-btn').forEach(b => {
                b.className = 'px-3 py-1 text-xs rounded bg-dark-700 text-gray-400 hover:bg-dark-600';
            });
            this.className = 'px-3 py-1 text-xs rounded bg-blue-600 text-white';
            if (gridView) {
                gridView.setFilter(filter);
            }
        });
    });
});