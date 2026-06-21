/**
 * Detail View — Render Methods
 *
 * Pure HTML-generating functions attached to DetailView.prototype.
 * No DOM side effects — each method returns an HTML string.
 */

/**
 * Render prompt editor section.
 */
DetailView.prototype.renderPromptEditor = function (shot) {
    const prompt = shot.prompt || { generated: '', edited: '' };

    // Determine initial active tab based on content availability
    let initialTab = 'final';
    if (prompt.edited && prompt.edited !== prompt.generated) {
        initialTab = 'edited';
    } else if (prompt.generated) {
        initialTab = 'generated';
    }

    // Check availability of each tab's content
    const hasFinal = !!(shot.final_prompt || shot.render_pipeline?.stage_a_blocking?.final_prompt);
    const hasGenerated = !!prompt.generated;
    const hasEdited = !!prompt.edited && prompt.edited !== prompt.generated;

    // Helper for tab class names matching the design spec
    const getTabClass = (tab, isActive) => {
        if (isActive) return 'bg-orange-600 text-white hover:bg-orange-500 ring-2 ring-orange-400/30 cursor-default';

        let hasContent = false;
        if (tab === 'final') hasContent = !!hasFinal;
        else if (tab === 'generated') hasContent = !!hasGenerated;
        else if (tab === 'edited') hasContent = !!hasEdited;

        if (hasContent) {
            return 'bg-teal-700 text-gray-300 opacity-50 cursor-not-allowed'; // Inactive with content
        }
        return 'bg-dark-700 text-gray-600 opacity-30 cursor-not-allowed'; // No content
    };

    const tabClassFinal = getTabClass('final', initialTab === 'final');
    const tabClassGenerated = getTabClass('generated', initialTab === 'generated');
    const tabClassEdited = getTabClass('edited', initialTab === 'edited');

    return `
        <div class="prompt-editor">
            <h3 class="text-sm font-bold text-white mb-2">✏️ Prompt</h3>
            <!-- Tab buttons: Final | Generated | Edited -->
            <div id="prompt-tabs" class="flex gap-2 mb-2">
                <button class="prompt-tab px-3 py-1 text-xs rounded transition-all duration-200 ${tabClassFinal}"
                        data-tab="final" ${!hasFinal ? 'disabled' : ''}>
                    Final
                </button>
                <button class="prompt-tab px-3 py-1 text-xs rounded transition-all duration-200 ${tabClassGenerated}"
                        data-tab="generated" ${!hasGenerated ? 'disabled' : ''}>
                    Generated
                </button>
                <button class="prompt-tab px-3 py-1 text-xs rounded transition-all duration-200 ${tabClassEdited}"
                        data-tab="edited" ${!hasEdited ? 'disabled' : ''}>
                    Edited
                </button>
            </div>
            <textarea id="prompt-textarea"
                      data-mode="${initialTab}"
                      class="w-full h-48 bg-dark-900 text-gray-200 font-mono text-sm p-3 rounded border border-dark-600 focus:border-blue-500 outline-none resize-none">${this._getPromptDisplayText(shot, initialTab)}</textarea>
            <div class="flex gap-2 mt-2">
                <button id="btn-copy-prompt"
                        class="px-3 py-1 ${hasEdited ? 'bg-dark-700 text-gray-300' : 'bg-dark-800 text-gray-600'} rounded text-xs hover:bg-dark-600 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-200"
                        ${!hasEdited ? 'disabled' : ''}>
                    Copy
                </button>
                <button id="btn-save-prompt"
                        class="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-500 transition-all duration-200">
                    Save
                </button>
            </div>
            <div id="prompt-feedback" class="mt-2 hidden"></div>
        </div>
    `;
};

/**
 * Get display text for a given tab mode.
 */
DetailView.prototype._getPromptDisplayText = function (shot, mode) {
    const prompt = shot.prompt || {};
    if (mode === 'final') {
        return shot.final_prompt || '';
    } else if (mode === 'generated') {
        return prompt.generated || '';
    } else if (mode === 'edited') {
        return prompt.edited || '';
    }
    return '';
};

/**
 * Render character editor section.
 */
DetailView.prototype.renderCharacterEditor = function (shot) {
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
            <div class="flex items-center justify-between mb-2">
                <h3 class="text-sm font-bold text-white">👤 Characters & Entities</h3>
                <button id="btn-manage-entities" class="ml-auto text-xs px-2 py-1 bg-dark-700 rounded hover:bg-blue-600 hover:text-white transition-colors">Manage</button>
            </div>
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
};

/**
 * Render metadata editor section.
 */
DetailView.prototype.renderMetadataEditor = function (shot) {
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
};

/**
 * Render style editor section.
 */
DetailView.prototype.renderStyleEditor = async function (shot) {
    const style = shot.style || { profile_id: '', override_tags: '' };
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
};

/**
 * Convert display name to kebab-case slug.
 */
DetailView.prototype._slugify = function (name) {
    return name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');
};

/**
 * Convert slug back to display name (for fallback).
 */
DetailView.prototype._slugifyToDisplay = function (slug) {
    return slug.split('-').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
};

/**
 * Render action buttons section.
 */
DetailView.prototype.renderActionButtons = function (shot) {
    const state = shot.state || 'ready';

    return `
        <div class="action-buttons">
            <h3 class="text-sm font-bold text-white mb-2">⚡ Actions</h3>
            <div class="flex flex-wrap gap-2">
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
};

/**
 * Render thumbnail strip, dots indicator, and navigation buttons below the main image.
 * @param {Array} images - Array of image objects with {url, alt} properties.
 * @param {number} currentIndex - Index of the currently displayed image.
 */
DetailView.prototype.renderThumbnailStrip = function (images, currentIndex = 0) {
    if (!images || images.length === 0) return '';

    const total = images.length;

    // Thumbnail items
    const thumbnails = images.map((img, i) => `
        <div class="thumbnail-item ${i === currentIndex ? 'active' : ''}" data-index="${i}">
            <img src="${img.url}" alt="${img.alt || `Thumbnail ${i + 1}`}" loading="lazy">
        </div>
    `).join('');

    // Dots only (no arrow buttons)
    const dots = images.map((_, i) => `
        <span class="dots-dot ${i === currentIndex ? 'active' : ''}" data-index="${i}"></span>
    `).join('');

    return `
        <div class="detail-thumbnail-strip">
            <div class="thumbnail-scroll">
                ${thumbnails}
            </div>
            <div class="detail-dots-indicator">
                ${dots}
            </div>
        </div>
    `;
};

/**
 * Render the top action panel with Auto-Save integration.
 * Moves AI Rebuild and AI Generate buttons to the top of the editor panel.
 */
DetailView.prototype.renderHeaderActionPanel = function (shot) {
    const status = shot.status || 'complete';
    const isDisabled = status !== 'complete';
    const disabledClass = isDisabled ? 'opacity-50 cursor-not-allowed' : '';
    const disabledAttr = isDisabled ? 'disabled' : '';

    return `
        <div id="header-action-panel" class="flex gap-3 mb-4 p-3 bg-dark-800 rounded-lg justify-start border-b border-dark-600">
            <button id="btn-ai-rebuild"
                    class="px-4 py-2 font-semibold text-sm rounded shadow transition duration-150 ${disabledClass}"
                    style="background-color: #4f46e5; color: #e0e7ff;"
                    ${disabledAttr}>
                🔧 Rebuild
            </button>
            <button id="btn-ai-generate"
                    class="px-4 py-2 font-semibold text-sm rounded shadow transition duration-150 ${disabledClass}"
                    style="background-color: #059669; color: #d1fae5;"
                    ${disabledAttr}>
                🎨 Regenerate
            </button>
        </div>
    `;
};