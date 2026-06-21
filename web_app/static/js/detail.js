/**
 * Detail View — Core Class
 *
 * Lifecycle, rendering orchestration, and utility methods.
 * Render methods are in detail-renderers.js.
 * Event binding methods are in detail-events.js.
 */

class DetailView {
    constructor() {
        this.container = null;
        this.currentEpisode = null;
        this.currentShot = null;
    }

    /**
     * Open detail view for a specific shot.
     */
    async open(episode, shotId) {
        this.currentEpisode = episode;
        this.container = document.getElementById('main-content');
        if (!this.container) return;

        this.showLoading();

        try {
            this.currentShot = await api.getShotDetail(episode, shotId);
            this.render();
        } catch (err) {
            this.showError(`Failed to load shot: ${err.message}`);
        }
    }

    /**
     * Close detail view and return to grid.
     */
    close() {
        const episodeId = this.currentEpisode;
        this.currentShot = null;
        this.currentEpisode = null;

        const main = document.getElementById('main-content');
        if (main) {
            main.innerHTML = `
                <div id="filter-bar" class="p-6 pb-0 flex-shrink-0">
                    <div class="flex items-center gap-3 mb-6 flex-wrap">
                        <div class="flex gap-2">
                            <button class="filter-btn active" data-filter="all">All</button>
                            <button class="filter-btn" data-filter="approved">Approved</button>
                            <button class="filter-btn" data-filter="generated">Generated</button>
                            <button class="filter-btn" data-filter="draft">Draft</button>
                            <button class="filter-btn" data-filter="archived">Archived</button>
                        </div>
                        <div class="flex-1"></div>
                        <button id="scan-entities-btn" class="text-xs text-gray-500 hover:text-gray-300 px-3 py-1 border border-dark-600 rounded">
                            🔍 Scan for new entities
                        </button>
                    </div>
                </div>
                <div id="shot-grid" class="flex-1 overflow-y-auto px-6 pb-6">
                    <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
                        <div class="col-span-full flex items-center justify-center py-20">
                            <div class="loading-spinner mr-3"></div>
                            <span class="text-gray-500">Loading storyboard...</span>
                        </div>
                    </div>
                </div>
            `;

            if (gridView) {
                gridView.container = document.getElementById('shot-grid');
                gridView.activeFilter = 'all';
            }

            document.querySelectorAll('.filter-btn').forEach(btn => {
                btn.addEventListener('click', function () {
                    document.querySelectorAll('.filter-btn').forEach(b => {
                        b.className = 'px-3 py-1 text-xs rounded bg-dark-700 text-gray-400 hover:bg-dark-600';
                    });
                    this.className = 'px-3 py-1 text-xs rounded bg-blue-600 text-white';
                    if (gridView) {
                        gridView.setFilter(this.dataset.filter);
                    }
                });
            });

            document.getElementById('scan-entities-btn')?.addEventListener('click', () => {
                showToast('🔍 Entity discovery available in v1.1', 'info');
            });
        }

        if (gridView && episodeId) {
            gridView.loadEpisode(episodeId);
        }
    }

    /**
     * Render the detail view layout.
     */
    async render() {
        if (!this.container || !this.currentShot) return;

        const shot = this.currentShot;
        const shotId = shot.shot_id || '?';
        const shotNumber = shot.shot_number || parseInt(shotId) || '?';
        const title = shot.title || `Shot ${shotNumber}`;

        // Image URL resolution
        const stageB = shot.render_pipeline?.stage_b_final || {};
        const fullImageFile = stageB.image_file || shot.generated_image || '';
        let imageUrl = '';

        if (fullImageFile) {
            imageUrl = `/shots-media/${this.currentEpisode}/${fullImageFile}`;
        } else {
            imageUrl = shot.thumbnail_url || '';
        }

        if (imageUrl && !imageUrl.includes('?')) {
            imageUrl += '?v=' + Date.now();
        }

        const progressState = (typeof progressSocket !== 'undefined' && progressSocket)
            ? progressSocket.getGenerationState(String(shotId))
            : null;
        const isGenerating = !!progressState || ['rebuild', 'regenerate', 'recreate'].includes(shot.status);

        const stageA = shot.render_pipeline?.stage_a_blocking || {};
        const hasStageA = stageA.image_file ? true : false;

        // Build images array for thumbnail strip
        const images = [];
        if (imageUrl) {
            images.push({ url: imageUrl, alt: `Shot ${shotNumber} — Stage B Final` });
            if (stageA.image_file) {
                const stageAUrl = `/shots-media/${this.currentEpisode}/${stageA.image_file}`;
                images.push({ url: stageAUrl, alt: `Shot ${shotNumber} — Stage A Blocking` });
            }
            const stageBVariants = shot.render_pipeline?.stage_b_final?.variants || [];
            stageBVariants.forEach((variant, i) => {
                if (variant.image_file) {
                    images.push({
                        url: `/shots-media/${this.currentEpisode}/${variant.image_file}`,
                        alt: `Shot ${shotNumber} — Variant ${i + 1}`
                    });
                }
            });
        }

        // Supplement with any additional images found on disk via API
        try {
            const apiResult = await api.listShotImages(this.currentEpisode, shotId);
            if (apiResult.images && Array.isArray(apiResult.images)) {
                const existingUrls = new Set(images.map(img => img.url.split('?')[0]));
                apiResult.images.forEach((apiImg) => {
                    const normalizedUrl = apiImg.url.split('?')[0];
                    if (!existingUrls.has(normalizedUrl)) {
                        let alt = `Shot ${shotNumber} — Generated Image`;
                        if (apiImg.is_stage_a) {
                            alt = `Shot ${shotNumber} — Stage A (disk)`;
                        } else if (apiImg.metadata?.seed) {
                            alt = `Shot ${shotNumber} — Seed ${apiImg.metadata.seed}`;
                        }
                        images.push({ url: apiImg.url, alt });
                        existingUrls.add(normalizedUrl);
                    }
                });
            }
        } catch (err) {
            console.error('Failed to load shot images from API:', err);
        }

        this._thumbnailImages = images;
        this._currentImageIndex = 0;

        // Render sub-sections
        const styleEditorHtml = await this.renderStyleEditor(shot);
        const thumbnailStripHtml = images.length > 1 ? this.renderThumbnailStrip(images, 0) : '';

        this.container.innerHTML = `
            <div class="flex flex-col h-full">
                <!-- Top bar -->
                <div class="bg-dark-800 border-b border-dark-600 px-6 py-3 flex items-center gap-4">
                    <button id="btn-back" class="text-gray-400 hover:text-white text-sm flex items-center gap-1">
                        ← Back
                    </button>
                    <span class="text-white font-bold">Shot ${shotNumber}</span>
                    <span class="text-gray-400 text-sm truncate">${title}</span>
                    <span class="text-xs px-2 py-0.5 rounded ${this.getStateColor(shot.state)}">${shot.state || 'ready'}</span>
                    <div class="flex-1"></div>
                    <span class="text-xs text-gray-500">ID: ${shotId}</span>
                </div>

                <!-- Split content -->
                <div class="flex flex-1 overflow-hidden">
                    <!-- Left: Image (60%) -->
                    <div class="w-3/5 flex flex-col bg-dark-900 border-r border-dark-600 items-start">
                        <!-- Stage tabs -->
                        <div class="flex gap-2 px-4 py-2 bg-dark-800 border-b border-dark-600">
                            <button class="stage-tab px-3 py-1 text-xs rounded ${!hasStageA ? 'bg-dark-700 text-gray-500 cursor-not-allowed' : 'bg-dark-700 text-gray-400 hover:bg-dark-600'}"
                                    data-stage="a" ${!hasStageA ? 'disabled' : ''}>
                                Stage A: Blocking
                            </button>
                            <button class="stage-tab px-3 py-1 text-xs rounded bg-blue-600 text-white"
                                    data-stage="b">
                                Stage B: Final
                            </button>
                        </div>

                        <!-- Image container -->
                        <div class="flex-1 overflow-auto flex items-start justify-center relative p-4">
                            ${imageUrl ? `
                                <img id="detail-image" src="${imageUrl}"
                                     class="max-w-full max-h-full object-contain cursor-pointer rounded"
                                     onclick="detailView.openLightbox('${imageUrl}')"
                                     alt="Shot ${shotNumber}">
                            ` : `
                                <div class="text-gray-600 text-center">
                                    <div class="text-4xl mb-2">🎨</div>
                                    <div>No image generated yet</div>
                                </div>
                            `}
                            ${isGenerating ? `
                                <div class="generation-progress absolute bottom-4 left-4 right-4 bg-dark-800/90 rounded p-3">
                                    <div class="flex items-center gap-2 mb-1">
                                        <div class="loading-spinner !w-4 !h-4"></div>
                                        <span class="text-xs text-gray-300">Queued... awaiting progress</span>
                                    </div>
                                    <div class="w-full bg-dark-600 rounded h-2">
                                        <div class="bg-blue-500 h-2 rounded" style="width: 2%"></div>
                                    </div>
                                    <div class="text-right text-xs text-gray-500 mt-1">...</div>
                                </div>
                            ` : ''}
                        </div>

                        <!-- Thumbnail strip -->
                        ${thumbnailStripHtml}
                    </div>

                    <!-- Right: Editor (40%) -->
                    <div class="w-2/5 flex flex-col bg-dark-800 overflow-y-auto">
                        <div class="p-4 space-y-4">
                            ${this.renderPromptEditor(shot)}
                            ${this.renderHeaderActionPanel(shot)}
                            ${this.renderCharacterEditor(shot)}
                            ${this.renderMetadataEditor(shot)}
                            ${styleEditorHtml}
                            ${this.renderActionButtons(shot)}
                        </div>
                    </div>
                </div>
            </div>
        `;

        await this.bindEvents(shot);

        if (typeof progressSocket !== 'undefined' && progressSocket && progressSocket.isGenerating(String(shotId))) {
            const state = progressSocket.getGenerationState(String(shotId));
            if (state) {
                progressSocket.updateProgressUI(String(shotId), state.percent, state.message);
            }
        }
    }

    /**
     * Show feedback message in a container.
     */
    showFeedback(containerId, message, type = 'info') {
        const container = document.getElementById(containerId);
        if (!container) return;
        container.className = `mt-2 text-xs px-3 py-2 rounded ${
            type === 'error' ? 'bg-red-900 text-red-200' :
            type === 'success' ? 'bg-green-900 text-green-200' :
            'bg-blue-900 text-blue-200'
        }`;
        container.textContent = message;
        container.classList.remove('hidden');
        setTimeout(() => container.classList.add('hidden'), 3000);
    }

    /**
     * Navigate to a specific image in the thumbnail strip.
     */
    navigateToImage(index) {
        if (!this._thumbnailImages || index < 0 || index >= this._thumbnailImages.length) return;
        
        this._currentImageIndex = index;
        const img = this._thumbnailImages[index];
        
        // Update main image
        const mainImg = document.getElementById('detail-image');
        if (mainImg) {
            mainImg.src = img.url;
            mainImg.alt = img.alt;
        }
        
        // Update thumbnail strip active states
        document.querySelectorAll('.thumbnail-item').forEach((item, i) => {
            item.classList.toggle('active', i === index);
        });
        
        // Update dots
        document.querySelectorAll('.detail-dots-indicator .dots-dot').forEach((dot, i) => {
            dot.classList.toggle('active', i === index);
        });
        
        // Scroll thumbnail into view
        const activeThumb = document.querySelector('.thumbnail-item.active');
        if (activeThumb) {
            activeThumb.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
        }
    }

    /**
     * Open image lightbox.
     */
    openLightbox(imageUrl) {
        const lightbox = document.createElement('div');
        lightbox.className = 'fixed inset-0 z-50 bg-black/90 flex items-center justify-center cursor-pointer';
        lightbox.innerHTML = `
            <img src="${imageUrl}" class="max-w-[95vw] max-h-[95vh] object-contain">
            <button class="absolute top-4 right-4 text-white text-2xl hover:text-gray-300">&times;</button>
        `;
        lightbox.addEventListener('click', () => lightbox.remove());
        lightbox.querySelector('button')?.addEventListener('click', (e) => {
            e.stopPropagation();
            lightbox.remove();
        });
        document.body.appendChild(lightbox);
    }

    /**
     * Get state color class.
     */
    getStateColor(state) {
        switch (state) {
            case 'approved': return 'bg-green-700 text-green-200';
            case 'generated': return 'bg-blue-700 text-blue-200';
            case 'archived': return 'bg-gray-700 text-gray-400';
            default: return 'bg-yellow-700 text-yellow-200';
        }
    }

    /**
     * Show loading state.
     */
    showLoading() {
        if (!this.container) return;
        this.container.innerHTML = `
            <div class="flex items-center justify-center h-full py-20">
                <div class="loading-spinner mr-3"></div>
                <span class="text-gray-500">Loading shot details...</span>
            </div>
        `;
    }

    /**
     * Show error.
     */
    showError(message) {
        if (!this.container) return;
        this.container.innerHTML = `
            <div class="flex flex-col items-center justify-center h-full py-20 text-red-400">
                <span class="text-4xl mb-3">⚠️</span>
                <span>${message}</span>
                <button onclick="detailView.close()" class="mt-4 px-4 py-2 bg-blue-600 rounded text-sm hover:bg-blue-500">
                    Back to Grid
                </button>
            </div>
        `;
    }
}

// Global instance
let detailView = null;

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => {
    detailView = new DetailView();
});