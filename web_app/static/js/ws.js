/**
 * WebSocket client for progress updates.
 *
 * Connects to /ws/progress, subscribes to an episode,
 * and dispatches progress/complete/error events to the UI.
 *
 * Usage:
 *   const ws = new ProgressSocket();
 *   ws.subscribe('epizod_1');
 *   ws.onProgress = (shotId, percent, message) => { ... };
 *   ws.onComplete = (shotId, imageUrl) => { ... };
 *   ws.onError = (shotId, message) => { ... };
 */

class ProgressSocket {
    constructor() {
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 10;
        this.reconnectDelay = 1000;
        this.subscribedEpisode = null;
        this.isConnected = false;

        // Callbacks
        this.onProgress = null;
        this.onComplete = null;
        this.onError = null;
        this.onStatusChange = null;
        this.onConnected = null;

        /** Active generation state store (persists outside DOM). Map<shotId, {percent, message, stage}> */
        this.activeGenerations = new Map();

        // Hook for Grid View to inject progress into newly rendered cards.
        this.onCardRendered = null;
    }

    /**
     * Connect to the WebSocket server.
     */
    connect() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            return;
        }

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const url = `${protocol}//${window.location.host}/ws/progress`;

        try {
            this.ws = new WebSocket(url);
        } catch (err) {
            console.error('[WS] Failed to create WebSocket:', err);
            this.scheduleReconnect();
            return;
        }

        this.ws.onopen = () => {
            console.log('[WS] Connected');
            this.isConnected = true;
            this.reconnectAttempts = 0;

            // Clear any stale active generations from a previous connection.
            // WebSocket events are NOT replayed on reconnect, so any in-flight
            // progress data from before the disconnect is now invalid.
            this.activeGenerations.clear();

            // Re-subscribe if we had a subscription
            if (this.subscribedEpisode) {
                this.subscribe(this.subscribedEpisode);
            }

            if (this.onConnected) {
                this.onConnected();
            }
        };

        this.ws.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                this.handleMessage(msg);
            } catch (err) {
                console.error('[WS] Failed to parse message:', err);
            }
        };

        this.ws.onclose = () => {
            console.log('[WS] Disconnected');
            this.isConnected = false;
            this.scheduleReconnect();
        };

        this.ws.onerror = (err) => {
            console.error('[WS] Error:', err);
        };
    }

    /**
     * Subscribe to progress updates for an episode.
     */
    subscribe(episode) {
        this.subscribedEpisode = episode;
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.send({
                type: 'subscribe',
                episode: episode,
            });
            console.log(`[WS] Subscribed to ${episode}`);
        }
    }

    /**
     * Unsubscribe from an episode.
     */
    unsubscribe(episode) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.send({
                type: 'unsubscribe',
                episode: episode,
            });
        }
        if (this.subscribedEpisode === episode) {
            this.subscribedEpisode = null;
        }
    }

    /**
     * Send a ping to keep the connection alive.
     */
    ping() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.send({ type: 'ping' });
        }
    }

    /**
     * Disconnect from the server.
     */
    disconnect() {
        this.subscribedEpisode = null;
        this.reconnectAttempts = this.maxReconnectAttempts; // Prevent reconnect
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
        this.isConnected = false;
    }

    /**
     * Send a JSON message.
     */
    send(data) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify(data));
        }
    }

    /**
     * Handle incoming messages.
     */
    handleMessage(msg) {
        // Normalize shot_id to string once — server may send number, DOM/Map expects string.
        const progressShotId = msg.shot_id !== undefined ? String(msg.shot_id) : null;

        switch (msg.type) {
            case 'connected':
                console.log('[WS] Server:', msg.message);
                break;

            case 'subscribed':
                console.log(`[WS] Subscribed to ${msg.episode}`);
                break;

            case 'progress':
                if (progressShotId === null) break;
                // Persist generation state outside DOM so progress survives re-renders.
                this.activeGenerations.set(progressShotId, {
                    percent: msg.percent,
                    message: msg.message || '',
                    stage: msg.stage || '',
                });

                if (this.onProgress) {
                    this.onProgress(progressShotId, msg.percent, msg.message, msg.stage);
                }
                this.updateProgressUI(progressShotId, msg.percent, msg.message);
                break;

            case 'complete':
                if (progressShotId === null) break;
                // Remove from active generations store.
                this.activeGenerations.delete(progressShotId);

                if (this.onComplete) {
                    this.onComplete(progressShotId, msg.image_url);
                }
                this.handleComplete(progressShotId, msg.image_url);
                break;

            case 'error':
                if (progressShotId === null) break;
                // Remove from active generations store on error.
                this.activeGenerations.delete(progressShotId);

                if (this.onError) {
                    this.onError(progressShotId, msg.message);
                }
                this.handleError(progressShotId, msg.message);
                break;

            case 'status_change':
                const statusShotId = String(msg.shot_id);
                if (this.onStatusChange) {
                    this.onStatusChange(statusShotId, msg.status);
                }
                this.updateStatusUI(statusShotId, msg.status);
                break;

            case 'pong':
                // Heartbeat response — nothing to do
                break;

            default:
                console.log('[WS] Unknown message type:', msg.type);
        }
    }

    /**
     * Schedule a reconnection attempt with exponential backoff.
     */
    scheduleReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.log('[WS] Max reconnection attempts reached');
            return;
        }

        const delay = this.reconnectDelay * Math.pow(1.5, this.reconnectAttempts);
        this.reconnectAttempts++;

        console.log(`[WS] Reconnecting in ${Math.round(delay)}ms (attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})`);

        setTimeout(() => {
            if (!this.isConnected) {
                this.connect();
            }
        }, delay);
    }

    // --- UI Update Helpers ---

    /**
     * Update the progress bar for a shot card.
     */
    updateProgressUI(shotId, percent, message) {
        // Update ALL grid cards matching this shotId (grid view may show them)
        const cards = document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"]`);
        for (const card of cards) {
            // Show "processing" without a specific percentage when we only have the initial 10% event.
            // The server only sends one progress event at 10% before the long ComfyUI call.
            const isProcessing = percent <= 10 && (!message || message.includes('Regenerating') || message.includes('Starting'));

            let progressBar = card.querySelector('.progress-bar');
            if (!isProcessing) {
                if (!progressBar) {
                    progressBar = document.createElement('div');
                    progressBar.className = 'progress-bar absolute bottom-0 left-0 h-1 bg-blue-500 transition-all duration-300';
                    card.style.position = 'relative';
                    card.appendChild(progressBar);
                }
                progressBar.style.width = `${percent}%`;
            } else {
                // Remove progress bar for "processing" state — just show spinner
                if (progressBar) progressBar.remove();
            }

            // Update status badge to show generating state on the card itself
            const badge = card.querySelector('[data-status]');
            if (badge) {
                badge.className = 'absolute top-2 right-2 px-2 py-1 text-xs rounded bg-blue-600 text-white status-badge';
                badge.textContent = isProcessing ? `\uD83C\uDFA8 processing` : `\uD83C\uDFA8 ${Math.round(percent)}%`;
                badge.dataset.status = 'generating';
            }

            // Add a small spinner overlay if not present
            let spinnerOverlay = card.querySelector('.progress-overlay');
            if (!spinnerOverlay) {
                spinnerOverlay = document.createElement('div');
                spinnerOverlay.className = 'progress-overlay absolute inset-0 bg-black/20 flex items-center justify-center pointer-events-none';
                card.appendChild(spinnerOverlay);
            }
            spinnerOverlay.innerHTML = isProcessing ? `
                <div class="flex items-center gap-2 bg-dark-900/80 px-3 py-2 rounded-lg">
                    <div class="loading-spinner !w-5 !h-5"></div>
                    <span class="text-white text-sm font-bold">${message || 'Processing...'}</span>
                </div>
            ` : `
                <div class="flex items-center gap-2 bg-dark-900/80 px-3 py-2 rounded-lg">
                    <div class="loading-spinner !w-5 !h-5"></div>
                    <span class="text-white text-sm font-bold">${message || 'Generating...'} ${Math.round(percent)}%</span>
                </div>
            `;
        }

        // Update detail view if open
        const detailContainer = document.getElementById('detail-image-container');
        if (detailContainer && detailView && String(detailView.currentShot?.shot_id) === shotId) {
            const isProcessing = percent <= 10 && (!message || message.includes('Regenerating') || message.includes('Starting'));
            let progressDiv = detailContainer.querySelector('.generation-progress');
            if (!progressDiv) {
                progressDiv = document.createElement('div');
                progressDiv.className = 'generation-progress absolute bottom-4 left-4 right-4 bg-dark-800/90 rounded p-3';
                detailContainer.style.position = 'relative';
                detailContainer.appendChild(progressDiv);
            }
            progressDiv.innerHTML = isProcessing ? `
                <div class="flex items-center gap-2 mb-1">
                    <div class="loading-spinner !w-4 !h-4"></div>
                    <span class="text-xs text-gray-300">${message || 'Processing...'}</span>
                </div>
                <div class="w-full bg-dark-600 rounded h-2">
                    <div class="bg-blue-500 h-2 rounded" style="width: 100%"></div>
                </div>
                <div class="text-right text-xs text-gray-500 mt-1">working...</div>
            ` : `
                <div class="flex items-center gap-2 mb-1">
                    <div class="loading-spinner !w-4 !h-4"></div>
                    <span class="text-xs text-gray-300">${message || 'Processing...'}</span>
                </div>
                <div class="w-full bg-dark-600 rounded h-2">
                    <div class="bg-blue-500 h-2 rounded transition-all duration-300" style="width: ${percent}%"></div>
                </div>
                <div class="text-right text-xs text-gray-500 mt-1">${Math.round(percent)}%</div>
            `;
        }
    }

    /**
     * Handle task completion — refresh image, update all grid cards.
     */
    async handleComplete(shotId, imageUrl) {
        // Remove progress bars and overlay from ALL matching cards
        document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"] .progress-bar`).forEach(el => el.remove());
        document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"] .progress-overlay`).forEach(el => el.remove());

        const detailContainer = document.getElementById('detail-image-container');
        if (detailContainer) {
            detailContainer.querySelectorAll('.generation-progress').forEach(el => el.remove());
        }

        // Reload shot data from the server to get fresh thumbnail URLs with updated cache busters.
        // This ensures grid cards re-render with new thumbnails instead of stale cached ones.
        try {
            const episode = document.getElementById('episode-selector')?.value;
            if (episode && typeof api !== 'undefined' && api.getShots) {
                const shots = await api.getShots(episode);

                // Update the grid's internal shot data and re-render so all thumbnails use fresh cache-busted URLs.
                if (typeof gridView !== 'undefined' && gridView) {
                    gridView.shots = shots;
                    gridView.applyFilter();
                }

                // Update DOM images for the completed shot with a fresh cache buster to bypass any in-flight browser cache.
                const cards = document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"]`);
                for (const card of cards) {
                    const img = card.querySelector('img');
                    if (img && imageUrl) {
                        // Use a unique timestamp to ensure the request is never cached.
                        img.src = imageUrl + (imageUrl.includes('?') ? '&' : '?') + 'ts=' + Date.now();
                    }
                    // Remove generating overlay if still present
                    const overlay = card.querySelector('.progress-overlay');
                    if (overlay) overlay.remove();

                    // Update status badge back to complete
                    const badge = card.querySelector('[data-status]');
                    if (badge) {
                        badge.className = 'absolute top-2 right-2 px-2 py-1 text-xs rounded bg-green-600 text-white status-badge';
                        badge.textContent = '\u2713 complete';
                        badge.dataset.status = 'complete';
                    }
                }

                // Update the toast with the new image URL for consistency.
                if (imageUrl) {
                    showToast(`✅ Shot ${shotId} complete`, 'success');
                    return;
                }
            }
        } catch (err) {
            console.error('[WS] Failed to reload shot data after completion:', err);
        }

        // Fallback: if reload failed or episode not available, do a direct DOM update.
        const cards = document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"]`);
        for (const card of cards) {
            const img = card.querySelector('img');
            if (img && imageUrl) {
                img.src = imageUrl + '?ts=' + Date.now();
            }
            // Remove generating overlay if still present
            const overlay = card.querySelector('.progress-overlay');
            if (overlay) overlay.remove();

            // Update status badge back to complete
            const badge = card.querySelector('[data-status]');
            if (badge) {
                badge.className = 'absolute top-2 right-2 px-2 py-1 text-xs rounded bg-green-600 text-white status-badge';
                badge.textContent = '\u2713 complete';
                badge.dataset.status = 'complete';
            }
        }

        // Refresh detail view if open
        if (detailView && String(detailView.currentShot?.shot_id) === shotId) {
            setTimeout(() => {
                if (detailView.currentEpisode && shotId) {
                    detailView.open(detailView.currentEpisode, shotId);
                }
            }, 500);
        }

        // Show toast
        showToast(`✅ Shot ${shotId} complete`, 'success');
    }

    /**
     * Handle error — show toast.
     */
    handleError(shotId, message) {
        // Remove progress bars
        document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"] .progress-bar`).forEach(el => el.remove());

        const detailContainer = document.getElementById('detail-image-container');
        if (detailContainer) {
            detailContainer.querySelectorAll('.generation-progress').forEach(el => {
                el.innerHTML = `
                    <div class="text-xs text-red-400">⚠️ ${message}</div>
                `;
                setTimeout(() => el.remove(), 5000);
            });
        }

        showToast(`❌ Shot ${shotId}: ${message}`, 'error');
    }

    /**
     * Update status badge on card.
     */
    updateStatusUI(shotId, status) {
        const card = document.querySelector(`.shot-card[data-shot-id="${shotId}"]`);
        if (card) {
            const badge = card.querySelector('[data-status]');
            if (badge) {
                const badges = {
                    'complete': { emoji: '✓', color: 'bg-green-600', text: 'text-white' },
                    'rebuild': { emoji: '🔧', color: 'bg-yellow-600', text: 'text-white' },
                    'regenerate': { emoji: '🎨', color: 'bg-blue-600', text: 'text-white' },
                    'recreate': { emoji: '🔄', color: 'bg-red-600', text: 'text-white' },
                };
                const b = badges[status] || { emoji: '?', color: 'bg-gray-600', text: 'text-white' };
                badge.className = `absolute top-2 right-2 px-2 py-1 text-xs rounded ${b.color} ${b.text} status-badge`;
                badge.textContent = `${b.emoji} ${status}`;
                badge.dataset.status = status;
            }
        }
    }

    // --- Active Generation Persistence Helpers ---

    /** Check whether a shot is currently being generated. */
    isGenerating(shotId) {
        return this.activeGenerations.has(shotId);
    }

    /** Get the current generation state for a shot (returns null if not generating). */
    getGenerationState(shotId) {
        return this.activeGenerations.get(shotId) || null;
    }

    /**
     * Inject active progress UI into a single card DOM element.
     * Called by GridView after rendering each card during re-render.
     */
    injectProgressIntoCard(card) {
        const shotId = card.getAttribute('data-shot-id');
        if (!shotId || !this.activeGenerations.has(shotId)) return;

        const state = this.activeGenerations.get(shotId);
        const percent = Math.round(state.percent);
        const message = state.message || 'Generating...';
        const isQueued = state.stage === 'queued' || state.percent === 0;

        // Progress bar at bottom of card (only if we have real progress)
        if (!isQueued) {
            let progressBar = card.querySelector('.progress-bar');
            if (!progressBar) {
                progressBar = document.createElement('div');
                progressBar.className = 'progress-bar absolute bottom-0 left-0 h-1 bg-blue-500 transition-all duration-300';
                card.style.position = 'relative';
                card.appendChild(progressBar);
            }
            progressBar.style.width = `${state.percent}%`;
        } else {
            // Remove any stale progress bar
            const oldBar = card.querySelector('.progress-bar');
            if (oldBar) oldBar.remove();
        }

        // Status badge — showing generating state
        const badge = card.querySelector('[data-status]');
        if (badge) {
            badge.className = 'absolute top-2 right-2 px-2 py-1 text-xs rounded bg-blue-600 text-white status-badge';
            badge.textContent = isQueued ? `\uD83C\uDFA8 queued` : `\uD83C\uDFA8 ${percent}%`;
            badge.dataset.status = 'generating';
        }

        // Spinner overlay if not present
        let spinnerOverlay = card.querySelector('.progress-overlay');
        if (!spinnerOverlay) {
            spinnerOverlay = document.createElement('div');
            spinnerOverlay.className = 'progress-overlay absolute inset-0 bg-black/20 flex items-center justify-center pointer-events-none';
            card.appendChild(spinnerOverlay);
        }
        spinnerOverlay.innerHTML = isQueued ? `
            <div class="flex items-center gap-2 bg-dark-900/80 px-3 py-2 rounded-lg">
                <div class="loading-spinner !w-5 !h-5"></div>
                <span class="text-white text-sm font-bold">${message}</span>
            </div>
        ` : `
            <div class="flex items-center gap-2 bg-dark-900/80 px-3 py-2 rounded-lg">
                <div class="loading-spinner !w-5 !h-5"></div>
                <span class="text-white text-sm font-bold">${message} ${percent}%</span>
            </div>
        `;
    }

    /**
     * Refresh progress UI for all currently visible cards.
     * Called by GridView after every re-render to restore progress on generating shots.
     */
    refreshAllProgressUI() {
        if (this.activeGenerations.size === 0) return;

        const generatingShotIds = Array.from(this.activeGenerations.keys());
        for (const shotId of generatingShotIds) {
            const cards = document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"]`);
            for (const card of cards) {
                this.injectProgressIntoCard(card);
            }
        }
    }

    /**
     * Called by GridView after each render to re-apply progress indicators.
     */
    onGridRerendered() {
        if (this.activeGenerations.size === 0) return;

        const allCards = document.querySelectorAll('.shot-card');
        for (const card of allCards) {
            this.injectProgressIntoCard(card);
        }
    }
}

// Global instance
let progressSocket = null;

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => {
    progressSocket = new ProgressSocket();
    progressSocket.onConnected = () => {
        const episode = document.getElementById('episode-selector')?.value;
        if (episode) {
            progressSocket.subscribe(episode);
        }
    };
    progressSocket.connect();

    // Re-subscribe when episode changes
    const selector = document.getElementById('episode-selector');
    if (selector) {
        selector.addEventListener('change', (e) => {
            if (progressSocket) {
                if (progressSocket.subscribedEpisode) {
                    progressSocket.unsubscribe(progressSocket.subscribedEpisode);
                }
                if (e.target.value) {
                    progressSocket.subscribe(e.target.value);
                }
            }
        });
    }
});