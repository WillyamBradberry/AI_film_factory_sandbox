/**
 * Detail View — Event Binding Methods
 *
 * Event handler functions attached to DetailView.prototype.
 * Each method handles one logical domain of the detail view.
 */

/**
 * Auto-save: extract current prompt value and save silently before AI actions.
 * This ensures the LLM receives the user's latest manual modifications.
 */
DetailView.prototype.autoSavePrompt = async function (shot) {
    const textarea = document.getElementById('prompt-textarea');
    if (!textarea) return;

    const currentValue = textarea.value;
    if (currentValue === (shot.prompt?.edited || shot.prompt?.generated)) {
        // No changes to save
        return;
    }

    try {
        await api.updatePrompt(this.currentEpisode, shot.shot_id, {
            edited: currentValue,
            active: 'edited'
        });
        console.log('[Auto-Save] Prompt saved before AI action');
    } catch (err) {
        console.error('[Auto-Save] Failed to save prompt:', err);
        throw err; // Propagate error to caller
    }
};

/**
 * Bind thumbnail strip events (prev/next, dots, thumbnails).
 */
DetailView.prototype._bindThumbnailEvents = function () {
    const images = this._thumbnailImages;
    if (!images || images.length < 2) return;

    const updateActiveStates = (newIndex) => {
        document.querySelectorAll('.thumbnail-item').forEach(el => {
            const idx = parseInt(el.dataset.index);
            el.classList.toggle('active', idx === newIndex);
        });

        document.querySelectorAll('.dots-dot').forEach(el => {
            const idx = parseInt(el.dataset.index);
            el.classList.toggle('active', idx === newIndex);
        });

        const prevBtn = document.getElementById('btn-prev-image');
        const nextBtn = document.getElementById('btn-next-image');
        if (prevBtn) prevBtn.disabled = newIndex === 0;
        if (nextBtn) nextBtn.disabled = newIndex === images.length - 1;

        const countLabel = document.querySelector('.image-count-label');
        if (countLabel) {
            countLabel.textContent = `${newIndex + 1} / ${images.length}`;
        }
    };

    // Thumbnail click
    document.querySelectorAll('.thumbnail-item').forEach(el => {
        el.addEventListener('click', () => {
            const idx = parseInt(el.dataset.index);
            if (idx !== this._currentImageIndex) {
                this._currentImageIndex = idx;
                updateActiveStates(this._currentImageIndex);
                this._updateDetailImage(this._currentImageIndex);
            }
        });
    });

    // Dot click (detail view)
    document.querySelectorAll('.detail-dots-indicator .dots-dot').forEach(el => {
        el.addEventListener('click', () => {
            const idx = parseInt(el.dataset.index);
            if (idx !== this._currentImageIndex) {
                this._currentImageIndex = idx;
                updateActiveStates(this._currentImageIndex);
                this._updateDetailImage(this._currentImageIndex);
            }
        });
    });

    // Mouse move over thumbnail strip for navigation
    const thumbnailScroll = document.querySelector('.thumbnail-scroll');
    thumbnailScroll?.addEventListener('mousemove', (e) => {
        const rect = thumbnailScroll.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const pct = x / rect.width;
        const idx = Math.min(Math.floor(pct * images.length), images.length - 1);
        if (idx !== this._currentImageIndex) {
            this._currentImageIndex = idx;
            updateActiveStates(this._currentImageIndex);
            this._updateDetailImage(this._currentImageIndex);
        }
    });
};

/**
 * Update the main detail image when a thumbnail is selected.
 */
DetailView.prototype._updateDetailImage = function (index) {
    const images = this._thumbnailImages;
    if (!images || !images[index]) return;
    const detailImg = document.getElementById('detail-image');
    if (detailImg) {
        const selectedImage = images[index];
        detailImg.src = selectedImage.url;
        detailImg.onclick = () => detailView.openLightbox(selectedImage.url);
    }
};

/**
 * Bind header action panel events (Rebuild, Regenerate).
 */
DetailView.prototype._bindHeaderActionEvents = function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

    // AI Rebuild
    document.getElementById('btn-ai-rebuild')?.addEventListener('click', async () => {
        const btn = document.getElementById('btn-ai-rebuild');
        if (btn.disabled) return;

        try {
            btn.disabled = true;
            btn.textContent = '⏳ Saving...';
            await this.autoSavePrompt(shot);
            btn.textContent = '🔧 Rebuild';
            await api.rebuildShot(episode, shotId);
            this.showFeedback('action-feedback', 'Rebuild queued! 🔧', 'success');
            this.currentShot.status = 'rebuild';
            await this.render();
        } catch (err) {
            btn.textContent = '🔧 Rebuild';
            if (err.message.includes('prompt')) {
                this.showFeedback('action-feedback', `Auto-save failed: ${err.message}`, 'error');
            } else {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        }
    });

    // AI Generate
    document.getElementById('btn-ai-generate')?.addEventListener('click', async () => {
        const btn = document.getElementById('btn-ai-generate');
        if (btn.disabled) return;

        try {
            btn.disabled = true;
            btn.textContent = '⏳ Saving...';
            await this.autoSavePrompt(shot);
            btn.textContent = '🎨 Regenerate';
            const model = document.querySelector('#style-model')?.value || 'flux2';
            const style = document.querySelector('#style-profile')?.value || '';
            await api.regenerateShot(episode, shotId, model, style);
            this.showFeedback('action-feedback', 'Regenerate queued! 🎨', 'success');
            this.currentShot.status = 'regenerate';
            await this.render();
        } catch (err) {
            btn.textContent = '🎨 Regenerate';
            if (err.message.includes('prompt')) {
                this.showFeedback('action-feedback', `Auto-save failed: ${err.message}`, 'error');
            } else {
                this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
            }
        }
    });
};

/**
 * Bind prompt editor events (tab switching, save, copy).
 */
DetailView.prototype._bindPromptEvents = function (shot) {
    const episode = this.currentEpisode;

    const updatePromptTabUI = (activeMode, shotData) => {
        const prompt = shotData.prompt || {};
        const hasFinal = !!(shotData.final_prompt);
        const hasGenerated = !!prompt.generated;
        const hasEdited = !!prompt.edited && prompt.edited !== prompt.generated;

        document.querySelectorAll('.prompt-tab').forEach(btn => {
            const tab = btn.dataset.tab;
            if (tab === activeMode) {
                btn.className = 'prompt-tab px-3 py-1 text-xs rounded transition-all duration-200 bg-orange-600 text-white hover:bg-orange-500 ring-2 ring-orange-400/30';
            } else {
                const isDisabled = !btn.hasAttribute('disabled');
                btn.className = `prompt-tab px-3 py-1 text-xs rounded transition-all duration-200 ${isDisabled ? 'bg-teal-700 text-gray-300 opacity-50 cursor-not-allowed' : 'bg-dark-700 text-gray-600 opacity-30 cursor-not-allowed'} disabled`;
            }
        });

        const copyBtn = document.getElementById('btn-copy-prompt');
        if (copyBtn && !hasEdited) {
            copyBtn.disabled = true;
            copyBtn.className = 'px-3 py-1 bg-dark-800 text-gray-600 rounded text-xs opacity-50 cursor-not-allowed transition-all duration-200';
        } else if (copyBtn && hasEdited) {
            copyBtn.disabled = false;
            copyBtn.className = 'px-3 py-1 bg-dark-700 text-gray-300 rounded text-xs hover:bg-dark-600 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200';
        }

        const textarea = document.getElementById('prompt-textarea');
        if (textarea) {
            textarea.dataset.mode = activeMode;
            let textContent = '';
            if (activeMode === 'final') {
                textContent = shotData.final_prompt || '';
            } else if (activeMode === 'generated') {
                textContent = prompt.generated || '';
            } else if (activeMode === 'edited') {
                textContent = prompt.edited || '';
            }
            textarea.value = textContent;
        }
    };

    // Tab switching
    document.querySelectorAll('.prompt-tab').forEach(btn => {
        btn.addEventListener('click', async () => {
            const tab = btn.dataset.tab;
            if (btn.disabled) return;

            updatePromptTabUI(tab, shot);

            if (tab === 'edited') {
                const prompt = shot.prompt || {};
                if (!prompt.edited && prompt.generated) {
                    try {
                        await api.updatePrompt(episode, shot.shot_id, {
                            edited: prompt.generated,
                            active: 'edited'
                        });
                        if (!shot.prompt) shot.prompt = {};
                        shot.prompt.edited = prompt.generated;
                        updatePromptTabUI('edited', shot);
                    } catch (err) {
                        console.error('Failed to initialize edited prompt:', err);
                    }
                }
            }

            const textarea = document.getElementById('prompt-textarea');
            if (textarea && textarea.dataset.mode === 'edited') {
                const currentValue = textarea.value;
                const originalEdited = shot.prompt?.edited || '';
                const originalGenerated = shot.prompt?.generated || '';
                if (originalEdited && currentValue !== originalEdited) {
                    try {
                        await api.updatePrompt(episode, shot.shot_id, {
                            edited: currentValue,
                            active: 'edited'
                        });
                        shot.prompt.edited = currentValue;
                    } catch (err) {
                        console.error('Auto-save failed:', err);
                    }
                }
            }

            try {
                this.currentShot = await api.getShotDetail(episode, shot.shot_id);
            } catch (err) {
                console.error('Failed to refresh shot data:', err);
            }
        });
    });

    // Save
    document.getElementById('btn-save-prompt')?.addEventListener('click', async () => {
        const textarea = document.getElementById('prompt-textarea');
        if (!textarea) return;
        const mode = textarea.dataset.mode;
        const value = textarea.value;

        if (mode === 'original') {
            textarea.dataset.mode = 'edited';
        }

        try {
            const result = await api.updatePrompt(episode, shot.shot_id, {
                edited: value,
                active: 'edited'
            });
            this.currentShot = result;
            await this.render();
            this.showFeedback('prompt-feedback', 'Prompt saved!', 'success');
        } catch (err) {
            this.showFeedback('prompt-feedback', `Error: ${err.message}`, 'error');
        }
    });

    // Copy
    document.getElementById('btn-copy-prompt')?.addEventListener('click', () => {
        const textarea = document.getElementById('prompt-textarea');
        if (!textarea) return;
        navigator.clipboard.writeText(textarea.value).then(() => {
            this.showFeedback('prompt-feedback', 'Copied!', 'success');
        }).catch(() => {
            this.showFeedback('prompt-feedback', 'Failed to copy', 'error');
        });
    });
};

/**
 * Bind character editor events (remove, add, dropdowns).
 */
DetailView.prototype._bindCharacterEvents = async function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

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
};

/**
 * Bind style editor events (save, refresh).
 */
DetailView.prototype._bindStyleEvents = function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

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

    document.getElementById('btn-refresh-styles')?.addEventListener('click', async () => {
        try {
            const resp = await fetch('/api/stylesheet');
            const data = await resp.json();
            if (!data.styles || data.styles.length === 0) {
                this.showFeedback('action-feedback', 'No styles found in stylesheet.md', 'error');
                return;
            }

            const slugify = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');
            this._stylesFromStylesheet = data.styles.map(slugify);
            await this.render();
            this.showFeedback('action-feedback', `Styles refreshed: ${data.styles.length} styles loaded`, 'success');
        } catch (err) {
            this.showFeedback('action-feedback', `Error refreshing styles: ${err.message}`, 'error');
        }
    });
};

/**
 * Bind metadata editor events.
 */
DetailView.prototype._bindMetadataEvents = function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

    document.getElementById('btn-save-metadata')?.addEventListener('click', async () => {
        const update = {
            shot_number: parseInt(document.getElementById('meta-shot-number').value) || undefined,
            title: document.getElementById('meta-title').value || undefined,
            camera: document.getElementById('meta-camera').value || undefined,
            lighting: document.getElementById('meta-lighting').value || undefined,
            location: document.getElementById('meta-location').value || undefined,
        };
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
};

/**
 * Bind action button events (approve, archive, manage entities, stage tabs).
 */
DetailView.prototype._bindActionEvents = function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

    // Approve
    document.getElementById('btn-approve')?.addEventListener('click', async () => {
        try {
            await api.approveShot(episode, shotId);
            this.currentShot.state = 'approved';
            this.showFeedback('action-feedback', 'Shot approved! ✅', 'success');
            await this.render();
        } catch (err) {
            this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
        }
    });

    // Archive
    document.getElementById('btn-archive')?.addEventListener('click', async () => {
        try {
            await api.archiveShot(episode, shotId);
            this.currentShot.state = 'archived';
            this.showFeedback('action-feedback', 'Shot archived 📦', 'info');
            await this.render();
        } catch (err) {
            this.showFeedback('action-feedback', `Error: ${err.message}`, 'error');
        }
    });

    // Manage Entities
    document.getElementById('btn-manage-entities')?.addEventListener('click', () => {
        this.openEntityManager(shot);
    });

    // Stage tabs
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
};

/**
 * Master event binding — delegates to all sub-binders.
 */
DetailView.prototype.bindEvents = async function (shot) {
    // Back button
    document.getElementById('btn-back')?.addEventListener('click', () => this.close());

    // Thumbnail events
    if (this._thumbnailImages && this._thumbnailImages.length > 1) {
        this._bindThumbnailEvents();
    }

    // Domain-specific event groups
    this._bindHeaderActionEvents(shot);
    this._bindPromptEvents(shot);
    this._bindCharacterEvents(shot);
    this._bindMetadataEvents(shot);
    this._bindStyleEvents(shot);
    this._bindActionEvents(shot);
};

