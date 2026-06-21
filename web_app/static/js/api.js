/**
 * API Client for AI Film Factory Storyboard.
 *
 * Provides typed HTTP methods for all backend endpoints.
 * Automatically handles JSON serialization and error responses.
 */

class API {
    constructor(baseUrl = '') {
        this.baseUrl = baseUrl;
    }

    async request(method, path, body = null) {
        const url = `${this.baseUrl}${path}`;
        const options = {
            method,
            headers: {
                'Content-Type': 'application/json',
            },
        };

        if (body !== null) {
            options.body = JSON.stringify(body);
        }

        const res = await fetch(url, options);

        if (!res.ok) {
            const text = await res.text();
            let detail = text;
            try {
                const json = JSON.parse(text);
                detail = json.detail || json.message || text;
            } catch (e) {
                // plain text error
            }
            const err = new Error(`API ${method} ${path}: ${res.status} — ${detail}`);
            err.status = res.status;
            err.detail = detail;
            throw err;
        }

        return res.json();
    }

    // --- Episodes ---
    async getEpisodes() {
        return this.request('GET', '/api/episodes');
    }

    // --- Shots (Grid) ---
    async getShots(episode) {
        return this.request('GET', `/api/shots/${encodeURIComponent(episode)}`);
    }

    async getShotDetail(episode, shotId) {
        return this.request('GET', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}`);
    }

    async listShotImages(episode, shotId) {
        return this.request('GET', `/api/shots/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/images`);
    }

    // --- PATCH endpoints ---
    async updatePrompt(episode, shotId, data) {
        return this.request('PATCH', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/prompt`, data);
    }

    async updateCharacters(episode, shotId, data) {
        return this.request('PATCH', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/characters`, data);
    }

    async updateMetadata(episode, shotId, data) {
        return this.request('PATCH', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/metadata`, data);
    }

    async updateStyle(episode, shotId, data) {
        return this.request('PATCH', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/style`, data);
    }

    // --- State actions ---
    async approveShot(episode, shotId) {
        return this.request('POST', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/approve`);
    }

    async archiveShot(episode, shotId) {
        return this.request('POST', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/archive`);
    }

    // --- Characters ---
    async getCharacters() {
        return this.request('GET', '/api/characters');
    }

    // --- Actions ---
    async rebuildShot(episode, shotId, force = false) {
        const query = force ? `?force=true` : '';
        return this.request('POST', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/rebuild${query}`);
    }

    async regenerateShot(episode, shotId, model = null, style = null, force = false) {
        const body = { force };
        if (model) body.model = model;
        if (style) body.style = style;
        return this.request('POST', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/regenerate`, body);
    }

    async recreateShot(episode, shotId, model = null, style = null, force = false) {
        const body = { force };
        if (model) body.model = model;
        if (style) body.style = style;
        return this.request('POST', `/api/shot/${encodeURIComponent(episode)}/${encodeURIComponent(shotId)}/recreate`, body);
    }
}

// Global instance
const api = new API();
