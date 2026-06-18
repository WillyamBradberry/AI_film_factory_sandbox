/**
 * Detail View — split-pane editor for a single shot.
 *
 * Features:
 *   - Split layout: image (60%) + editor (40%)
 *   - Image display from render_pipeline.stage_b_final
 *   - Prompt editor with Generated/Edited/Active tabs
 *   - Character tags with add/remove
 *   - Metadata editor (shot_number, title, camera, etc.)
 *   - Style selector
 *   - Approve / Archive buttons
 *   - Back to grid navigation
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
        const episodeId = this.currentEpisode;  // Save before clearing
        this.currentShot = null;
        this.currentEpisode = null;

        // Restore grid layout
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
                btn.addEventListener('click', function() {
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

        // Reload episode data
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

        // Get image URL
        const stageB = shot.render_pipeline?.stage_b_final || {};
        const stageA = shot.render_pipeline?.stage_a_blocking || {};
        const imageFile = stageB.image_file || shot.generated_image || '';
        const imageUrl = imageFile ? `/shots-media/${this.currentEpisode}/${imageFile}` : '';
        const hasStageA = stageA.image_file ? true : false;

        // Render style editor asynchronously (loads styles from API)
        const styleEditorHtml = await this.renderStyleEditor(shot);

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
                    <div class="w-3/5 flex flex-col bg-dark-900 border-r border-dark-600">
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

                        <!-- Image display -->
                        <div id="detail-image-container" class="flex-1 flex items-center justify-center p-4 overflow-hidden">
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
                        </div>
                    </div>

                    <!-- Right: Editor (40%) -->
                    <div class="w-2/5 flex flex-col bg-dark-800 overflow-y-auto">
                        <div class="p-4 space-y-4">
                            ${this.renderPromptEditor(shot)}
                            ${this.renderCharacterEditor(shot)}
                            ${this.renderMetadataEditor(shot)}
                            ${styleEditorHtml}
                            ${this.renderActionButtons(shot)}
                        </div>
                    </div>
                </div>
            </div>
        `;

        // Bind events (await since refresh button handler needs async)
        await this.bindEvents(shot);
    }

    /**
     * Render prompt editor section.
     */
    renderPromptEditor(shot) {
        const prompt = shot.prompt || { generated: '', edited: '', active: 'generated' };
        const active = prompt.active || 'generated';

        // Determine which text to show in textarea
        let displayText;
        if (active === 'edited' && prompt.edited) {
            displayText = prompt.edited;
        } else {
            displayText = prompt.generated;
        }

        return `
            <div class="prompt-editor">
                <h3 class="text-sm font-bold text-white mb-2">✏️ Prompt</h3>
                <div id="prompt-active-indicator" class="flex gap-2 mb-2">
                    <label class="inline-flex items-center gap-1 cursor-pointer">
                        <input type="radio" name="prompt-active" value="generated" ${active === 'generated' ? 'checked' : ''} disabled>
                        <span class="text-xs text-gray-400">${active === 'generated' ? '● Generated' : 'Generated'}</span>
                    </label>
                    <label class="inline-flex items-center gap-1 cursor-pointer">
                        <input type="radio" name="prompt-active" value="edited" ${active === 'edited' ? 'checked' : ''} disabled>
                        <span class="text-xs text-gray-400">${active === 'edited' ? '● Edited' : 'Edited'}</span>
                    </label>
                </div>
                <textarea id="prompt-textarea" 
                          data-mode="${active}"
                          class="w-full h-48 bg-dark-900 text-gray-200 font-mono text-sm p-3 rounded border border-dark-600 focus:border-blue-500 outline-none resize-none">${displayText}</textarea>
                <div class="flex gap-2 mt-2">
                    <button id="btn-undo-prompt" class="px-3 py-1 bg-gray-700 rounded text-xs hover:bg-gray-600">Undo</button>
                    <button id="btn-copy-prompt" class="px-3 py-1 bg-dark-700 rounded text-xs hover:bg-dark-600">Copy</button>
                    <button id="btn-save-prompt" class="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-500">Save</button>
                </div>
                <div id="prompt-feedback" class="mt-2 hidden"></div>
            </div>
        `;
    }

    /**
     * Render character editor section.
     */
    renderCharacterEditor(shot) {
        const characters = shot.main_characters || [];
        const enemies = shot.enemies || [];

        const charTags = characters.map(c =>
            `<span class="inline-flex items-center gap-1 px-2 py-1 rounded bg-blue-900 text-blue-200 text-xs">
                ${c}
                <button class="remove-char text-blue-400 hover:text-white" data-type="main_characters" data-char="${c}">×</button>
            </span>`
        ).join('');

        const enemyTags = enemies.map(e =>
            `<span class="inline-flex items-center gap-1 px-2 py-1 rounded bg-red-900 text-red-200 text-xs">
                ${e}
                <button class="remove-char text-red-400 hover:text-white" data-type="enemies" data-char="${e}">×</button>
            </span>`
        ).join('');

        return `
            <div class="character-editor">
                <h3 class="text-sm font-bold text-white mb-2">👤 Characters</h3>
                <div class="flex flex-wrap gap-2 mb-2 min-h-[2rem]" id="char-tags-container">
                    ${charTags}
                    ${enemyTags}
                    ${!charTags && !enemyTags ? '<span class="text-gray-600 text-xs">No characters assigned</span>' : ''}
                </div>
                <div class="flex gap-2">
                    <select id="char-dropdown" class="flex-1 bg-dark-900 text-gray-300 text-sm rounded px-2 py-1 border border-dark-600">
                        <option value="">+ Add character...</option>
                    </select>
                    <select id="enemy-dropdown" class="flex-1 bg-dark-900 text-gray-300 text-sm rounded px-2 py-1 border border-dark-600">
                        <option value="">+ Add enemy...</option>
                    </select>
                </div>
            </div>
        `;
    }

    /**
     * Render metadata editor section.
     */
    renderMetadataEditor(shot) {
        return `
            <div class="metadata-editor">
                <h3 class="text-sm font-bold text-white mb-2">📋 Metadata</h3>
                <div class="grid grid-cols-2 gap-2">
                    <div>
                        <label class="text-xs text-gray-500">Shot Number</label>
                        <input type="number" id="meta-shot-number" value="${shot.shot_number || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                    <div>
                        <label class="text-xs text-gray-500">Title</label>
                        <input type="text" id="meta-title" value="${shot.title || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                    <div>
                        <label class="text-xs text-gray-500">Camera</label>
                        <input type="text" id="meta-camera" value="${shot.camera || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                    <div>
                        <label class="text-xs text-gray-500">Lighting</label>
                        <input type="text" id="meta-lighting" value="${shot.lighting || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                    <div class="col-span-2">
                        <label class="text-xs text-gray-500">Location</label>
                        <input type="text" id="meta-location" value="${shot.location || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                </div>
                <button id="btn-save-metadata" class="mt-2 px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-500">Save Metadata</button>
            </div>
        `;
    }

    /**
     * Render style editor section.
     */
    async renderStyleEditor(shot) {
        const style = shot.style || { profile_id: 'comic_black_white', override_tags: '' };
        const models = ['flux2', 'sdxl'];

        // Load styles dynamically from stylesheet.md API
        let stylesFromApi = [];
        try {
            const resp = await fetch('/api/stylesheet');
            const data = await resp.json();
            if (data.styles && Array.isArray(data.styles)) {
                stylesFromApi = data.styles.map(name => ({
                    display: name,
                    slug: this._slugify(name)
                }));
            }
        } catch (err) {
            console.error('Failed to load styles:', err);
        }

        // Use config default as fallback if no styles loaded or current not found
        const defaultStyle = 'terminator-1'; // from config.json.web.default_style
        let selectedSlug = style.profile_id || defaultStyle;

        const modelOptions = models.map(m =>
            `<option value="${m}" ${(shot.render_pipeline?.current_model || 'flux2') === m ? 'selected' : ''}>${m.toUpperCase()}</option>`
        ).join('');

        // Build style options from API data
        let styleOptions = '';
        if (stylesFromApi.length > 0) {
            for (const s of stylesFromApi) {
                const selected = s.slug === selectedSlug ? 'selected' : '';
                styleOptions += `<option value="${s.slug}" ${selected}>${s.display}</option>`;
            }
        } else {
            // Fallback: show current selection even if API failed
            styleOptions = `<option value="${selectedSlug}">${this._slugifyToDisplay(selectedSlug)}</option>`;
        }

        return `
            <div class="style-editor">
                <h3 class="text-sm font-bold text-white mb-2">🎨 Model & Style</h3>
                <div class="grid grid-cols-2 gap-2">
                    <div>
                        <label class="text-xs text-gray-500">Model</label>
                        <select id="style-model" class="w-full bg-dark-900 text-gray-300 text-sm rounded px-2 py-1 border border-dark-600">
                            ${modelOptions}
                        </select>
                    </div>
                    <div>
                        <label class="text-xs text-gray-500 mb-1 block">Style Profile</label>
                        <div class="flex gap-2 items-center">
                            <select id="style-profile" class="flex-1 bg-dark-900 text-gray-300 text-sm rounded px-2 py-1 border border-dark-600">
                                ${styleOptions}
                            </select>
                            <button id="btn-refresh-styles" 
                                    title="Refresh styles from stylesheet.md"
                                    class="w-8 h-8 flex items-center justify-center bg-dark-700 text-gray-400 rounded hover:bg-blue-600 hover:text-white transition-colors">
                                🔄
                            </button>
                        </div>
                    </div>
                    <div class="col-span-2">
                        <label class="text-xs text-gray-500">Override Tags</label>
                        <input type="text" id="style-override" value="${style.override_tags || ''}" 
                               class="w-full bg-dark-900 text-gray-200 text-sm rounded px-2 py-1 border border-dark-600 focus:border-blue-500 outline-none">
                    </div>
                </div>
                <button id="btn-save-style" class="mt-2 px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-500">Save Style</button>
            </div>
        `;
    }

    /**
     * Convert display name to kebab-case slug.
     */
    _slugify(name) {
        return name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');
    }

    /**
     * Convert slug back to display name (for fallback).
     */
    _slugifyToDisplay(slug) {
        return slug.split('-').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
    }

    /**
     * Render action buttons section.
     */
    renderActionButtons(shot) {
        const state = shot.state || 'ready';
        const status = shot.status || 'complete';

        return `
            <div class="action-buttons">
                <h3 class="text-sm font-bold text-white mb-2">⚡ Actions</h3>
                <div class="flex flex-wrap gap-2">
                    <button id="btn-rebuild" class="px-4 py-2 bg-yellow-700 text-yellow-200 rounded text-sm hover:bg-yellow-600 ${status !== 'complete' ? 'opacity-50 cursor-not-allowed' : ''}"
                            ${status !== 'complete' ? 'disabled' : ''}>
                        🔧 Rebuild
                    </button>
                    <button id="btn-regenerate" class="px-4 py-2 bg-blue-700 text-blue-200 rounded text-sm hover:bg-blue-600 ${status !== 'complete' ? 'opacity-50 cursor-not-allowed' : ''}"
                            ${status !== 'complete' ? 'disabled' : ''}>
                        🎨 Regenerate
                    </button>
                    <button id="btn-recreate" class="px-4 py-2 bg-red-700 text-red-200 rounded text-sm hover:bg-red-600 ${status !== 'complete' ? 'opacity-50 cursor-not-allowed' : ''}"
                            ${status !== 'complete' ? 'disabled' : ''}>
                        🔄 Recreate
                    </button>
                    <button id="btn-approve" class="px-4 py-2 bg-green-700 text-green-200 rounded text-sm hover:bg-green-600 ${state === 'approved' ? 'opacity-50' : ''}"
                            ${state === 'approved' ? 'disabled' : ''}>
                        ✅ Approve
                    </button>
                    <button id="btn-archive" class="px-4 py-2 bg-gray-700 text-gray-300 rounded text-sm hover:bg-gray-600 ${state === 'archived' ? 'opacity-50' : ''}"
                            ${state === 'archived' ? 'disabled' : ''}>
                        📦 Archive
                    </button>
                </div>
                <div id="action-feedback" class="mt-2 hidden"></div>
            </div>
        `;
    }

    /**
     * Bind DOM events for the detail view.
     */
    async bindEvents(shot) {
        const episode = this.currentEpisode;
        const shotId = shot.shot_id;

        // Back button
        document.getElementById('btn-back')?.addEventListener('click', () => this.close());

        // --- Prompt: Undo ---
        document.getElementById('btn-undo-prompt')?.addEventListener('click', () => {
            const textarea = document.getElementById('prompt-textarea');
            if (!textarea) return;
            const mode = textarea.dataset.mode;
            const prompt = shot.prompt || { generated: '', edited: '' };

            if (mode === 'edited') {
                // Show generated, switch to original mode
                textarea.value = prompt.generated || '';
                textarea.dataset.mode = 'original';
            } else {
                // Show edited, switch to edited mode
                textarea.value = prompt.edited || '';
                textarea.dataset.mode = 'edited';
            }
        });

        // --- Prompt: Save ---
        document.getElementById('btn-save-prompt')?.addEventListener('click', async () => {
            const textarea = document.getElementById('prompt-textarea');
            if (!textarea) return;
            const mode = textarea.dataset.mode;
            const value = textarea.value;

            if (mode === 'original') {
                // User is viewing generated prompt — apply it as edited
                textarea.dataset.mode = 'edited';
            }

            try {
                const result = await api.updatePrompt(episode, shotId, {
                    edited: value,
                    active: 'edited'
                });
                this.currentShot = result;
                // Re-render to update radio buttons and display text
                await this.render();
                this.showFeedback('prompt-feedback', 'Prompt saved!', 'success');
            } catch (err) {
                this.showFeedback('prompt-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Prompt: Copy ---
        document.getElementById('btn-copy-prompt')?.addEventListener('click', () => {
            const textarea = document.getElementById('prompt-textarea');
            if (!textarea) return;
            navigator.clipboard.writeText(textarea.value).then(() => {
                this.showFeedback('prompt-feedback', 'Copied!', 'success');
            }).catch(() => {
                this.showFeedback('prompt-feedback', 'Failed to copy', 'error');
            });
        });

        // --- Characters ---
        await this.loadCharacterDropdowns(shot);

        document.querySelectorAll('.remove-char').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                const type = e.target.dataset.type;
                const char = e.target.dataset.char;
                const newList = (shot[type] || []).filter(c => c !== char);
                const update = { main_characters: shot.main_characters || [], enemies: shot.enemies || [] };
                update[type] = newList;
                try {
                    const result = await api.updateCharacters(episode, shotId, update);
                    this.currentShot = result;
                    await this.render();
                } catch (err) {
                    this.showFeedback('char-tags-container', `Error: ${err.message}`, 'error');
                }
            });
        });

        document.getElementById('char-dropdown')?.addEventListener('change', async (e) => {
            const value = e.target.value;
            if (!value) return;
            e.target.value = '';
            const newChars = [...(shot.main_characters || []), value];
            try {
                const result = await api.updateCharacters(episode, shotId, {
                    main_characters: newChars,
                    enemies: shot.enemies || []
                });
                this.currentShot = result;
                await this.render();
            } catch (err) {
                this.showFeedback('char-tags-container', `Error: ${err.message}`, 'error');
            }
        });

        document.getElementById('enemy-dropdown')?.addEventListener('change', async (e) => {
            const value = e.target.value;
            if (!value) return;
            e.target.value = '';
            const newEnemies = [...(shot.enemies || []), value];
            try {
                const result = await api.updateCharacters(episode, shotId, {
                    main_characters: shot.main_characters || [],
                    enemies: newEnemies
                });
                this.currentShot = result;
                await this.render();
            } catch (err) {
                this.showFeedback('char-tags-container', `Error: ${err.message}`, 'error');
            }
        });

        // --- Metadata ---
        document.getElementById('btn-save-metadata')?.addEventListener('click', async () => {
            const update = {
                shot_number: parseInt(document.getElementById('meta-shot-number').value) || undefined,
                title: document.getElementById('meta-title').value || undefined,
                camera: document.getElementById('meta-camera').value || undefined,
                lighting: document.getElementById('meta-lighting').value || undefined,
                location: document.getElementById('meta-location').value || undefined,
            };
            // Remove undefined values
            Object.keys(update).forEach(k => update[k] === undefined && delete update[k]);
            if (Object.keys(update).length === 0) return;
            try {
                const result = await api.updateMetadata(episode, shotId, update);
                this.currentShot = result;
                this.showFeedback('action-feedback', 'Metadata saved!', 'success');
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Style ---
        document.getElementById('btn-save-style')?.addEventListener('click', async () => {
            const profileSelect = document.getElementById('style-profile');
            const overrideInput = document.getElementById('style-override');
            if (!profileSelect || !overrideInput) return;
            const update = {
                profile_id: profileSelect.value,
                override_tags: overrideInput.value || '',
            };
            try {
                const result = await api.updateStyle(episode, shotId, update);
                this.currentShot = result;
                this.showFeedback('action-feedback', 'Style saved!', 'success');
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Refresh Styles (new button next to dropdown) ---
        document.getElementById('btn-refresh-styles')?.addEventListener('click', async () => {
            try {
                const resp = await fetch('/api/stylesheet');
                const data = await resp.json();
                if (!data.styles || data.styles.length === 0) {
                    this.showFeedback('action-feedback', 'No styles found in stylesheet.md', 'error');
                    return;
                }

                // Convert style names to kebab-case for profile_id values
                const slugify = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');

                // Store the loaded styles on this instance so renderStyleEditor can use them
                this._stylesFromStylesheet = data.styles.map(slugify);

                // Re-render to get updated style options
                await this.render();

                const count = data.styles.length;
                this.showFeedback('action-feedback', `Styles refreshed: ${count} styles loaded`, 'success');
            } catch (err) {
                this.showFeedback('action-feedback', `Error refreshing styles: ${err.message}`, 'error');
            }
        });

        // --- Actions ---
        document.getElementById('btn-approve')?.addEventListener('click', async () => {
            try {
                const result = await api.approveShot(episode, shotId);
                this.currentShot.state = 'approved';
                this.showFeedback('action-feedback', 'Shot approved! ✅', 'success');
                await this.render();
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        document.getElementById('btn-archive')?.addEventListener('click', async () => {
            try {
                const result = await api.archiveShot(episode, shotId);
                this.currentShot.state = 'archived';
                this.showFeedback('action-feedback', 'Shot archived 📦', 'info');
                await this.render();
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Rebuild ---
        document.getElementById('btn-rebuild')?.addEventListener('click', async () => {
            try {
                const result = await api.rebuildShot(episode, shotId);
                this.showFeedback('action-feedback', 'Rebuild queued! 🔧', 'success');
                this.currentShot.status = 'rebuild';
                await this.render();
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Regenerate ---
        document.getElementById('btn-regenerate')?.addEventListener('click', async () => {
            try {
                const model = document.querySelector('#style-model')?.value || 'flux2';
                const style = document.querySelector('#style-profile')?.value || 'comic_black_white';
                const result = await api.regenerateShot(episode, shotId, model, style);
                this.showFeedback('action-feedback', 'Regenerate queued! 🎨', 'success');
                this.currentShot.status = 'regenerate';
                await this.render();
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // --- Recreate ---
        document.getElementById('btn-recreate')?.addEventListener('click', async () => {
            try {
                const model = document.querySelector('#style-model')?.value || 'flux2';
                const style = document.querySelector('#style-profile')?.value || 'comic_black_white';
                const result = await api.recreateShot(episode, shotId, model, style);
                this.showFeedback('action-feedback', 'Recreate queued! 🔄', 'success');
                this.currentShot.status = 'recreate';
                await this.render();
            } catch (err) {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        });

        // Stage tabs (Phase 4 stub)
        document.querySelectorAll('.stage-tab').forEach(tab => {
            tab.addEventListener('click', (e) => {
                const stage = e.target.dataset.stage;
                if (stage === 'a' && !shot.render_pipeline?.stage_a_blocking?.image_file) {
                    this.showFeedback('detail-image-container', 'Stage A not available yet (v1.1)', 'info');
                    return;
                }
                document.querySelectorAll('.stage-tab').forEach(t => {
                    t.className = 'px-3 py-1 text-xs rounded bg-dark-700 text-gray-400 hover:bg-dark-600';
                });
                e.target.className = 'px-3 py-1 text-xs rounded bg-blue-600 text-white';
            });
        });
    }

    /**
     * Load character/enemy dropdown options from API.
     */
    async loadCharacterDropdowns(shot) {
        try {
            const chars = await api.getCharacters();
            const charSelect = document.getElementById('char-dropdown');
            const enemySelect = document.getElementById('enemy-dropdown');
            if (!charSelect || !enemySelect) return;

            const existingChars = new Set([...(shot.main_characters || []), ...(shot.enemies || [])]);

            let charOptions = '<option value="">+ Add character...</option>';
            let enemyOptions = '<option value="">+ Add enemy...</option>';

            chars.forEach(c => {
                if (!existingChars.has(c.id)) {
                    const label = c.name || c.id;
                    const isEnemy = c.type === 'monster' || c.type === 'enemy';
                    charOptions += `<option value="${c.id}">${label}</option>`;
                    if (isEnemy) {
                        enemyOptions += `<option value="${c.id}">${label}</option>`;
                    }
                }
            });

            charSelect.innerHTML = charOptions;
            enemySelect.innerHTML = enemyOptions;
        } catch (err) {
            console.error('Failed to load characters:', err);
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