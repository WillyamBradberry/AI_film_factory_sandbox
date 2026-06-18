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
        switch (msg.type) {
            case 'connected':
                console.log('[WS] Server:', msg.message);
                break;

            case 'subscribed':
                console.log(`[WS] Subscribed to ${msg.episode}`);
                break;

            case 'progress':
                if (this.onProgress) {
                    this.onProgress(msg.shot_id, msg.percent, msg.message, msg.stage);
                }
                this.updateProgressUI(msg.shot_id, msg.percent, msg.message);
                break;

            case 'complete':
                if (this.onComplete) {
                    this.onComplete(msg.shot_id, msg.image_url);
                }
                this.handleComplete(msg.shot_id, msg.image_url);
                break;

            case 'error':
                if (this.onError) {
                    this.onError(msg.shot_id, msg.message);
                }
                this.handleError(msg.shot_id, msg.message);
                break;

            case 'status_change':
                if (this.onStatusChange) {
                    this.onStatusChange(msg.shot_id, msg.status);
                }
                this.updateStatusUI(msg.shot_id, msg.status);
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
        // Update grid card
        const card = document.querySelector(`.shot-card[data-shot-id="${shotId}"]`);
        if (card) {
            let progressBar = card.querySelector('.progress-bar');
            if (!progressBar) {
                progressBar = document.createElement('div');
                progressBar.className = 'progress-bar absolute bottom-0 left-0 h-1 bg-blue-500 transition-all duration-300';
                card.style.position = 'relative';
                card.appendChild(progressBar);
            }
            progressBar.style.width = `${percent}%`;
        }

        // Update detail view if open
        const detailContainer = document.getElementById('detail-image-container');
        if (detailContainer && detailView && detailView.currentShot?.shot_id === shotId) {
            let progressDiv = detailContainer.querySelector('.generation-progress');
            if (!progressDiv) {
                progressDiv = document.createElement('div');
                progressDiv.className = 'generation-progress absolute bottom-4 left-4 right-4 bg-dark-800/90 rounded p-3';
                detailContainer.style.position = 'relative';
                detailContainer.appendChild(progressDiv);
            }
            progressDiv.innerHTML = `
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
     * Handle task completion — refresh image.
     */
    handleComplete(shotId, imageUrl) {
        // Remove progress bars
        document.querySelectorAll(`.shot-card[data-shot-id="${shotId}"] .progress-bar`).forEach(el => el.remove());

        const detailContainer = document.getElementById('detail-image-container');
        if (detailContainer) {
            detailContainer.querySelectorAll('.generation-progress').forEach(el => el.remove());
        }

        // Refresh image in grid
        const card = document.querySelector(`.shot-card[data-shot-id="${shotId}"]`);
        if (card) {
            const img = card.querySelector('img');
            if (img && imageUrl) {
                // Add cache buster
                const cacheBuster = `?ts=${Date.now()}`;
                img.src = imageUrl + cacheBuster;
            }
            // Update status badge
            const badge = card.querySelector('[data-status]');
            if (badge) {
                badge.className = 'absolute top-2 right-2 px-2 py-1 text-xs rounded bg-green-600 text-white status-badge';
                badge.textContent = '✓ complete';
            }
        }

        // Refresh detail view if open
        if (detailView && detailView.currentShot?.shot_id === shotId) {
            // Reload shot data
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