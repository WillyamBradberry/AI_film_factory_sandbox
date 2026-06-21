/**
 * Detail View — Entity Manager
 *
 * Self-contained modal dialog for managing entity assignments on a shot.
 */

/**
 * Open entity manager modal/panel for the current shot.
 */
DetailView.prototype.openEntityManager = async function (shot) {
    const episode = this.currentEpisode;
    const shotId = shot.shot_id;

    // Fetch all entities from API
    let entities = [];
    try {
        const resp = await fetch(`/api/entities?episode=${encodeURIComponent(episode)}`);
        if (!resp.ok) throw new Error('Failed to load entities');
        const data = await resp.json();
        entities = Array.isArray(data.entities) ? data.entities : [];
    } catch (err) {
        console.error('Error loading entities:', err);
        this.showFeedback('action-feedback', `Could not load entities: ${err.message}`, 'error');
        return;
    }

    // Current entity IDs assigned to this shot
    const currentChars = new Set(shot.main_characters || []);
    const currentEnemies = new Set(shot.enemies || []);

    // Build entity rows
    let entityRows = entities.map(e => {
        const isMainChar = currentChars.has(e.id);
        const isEnemy = currentEnemies.has(e.id);
        const assignedClass = e.type === 'monster' ? 'bg-red-900 text-red-200' : 'bg-blue-900 text-blue-200';
        const toggleBtnText = isMainChar || isEnemy ? 'Remove' : 'Add';
        const toggleBtnClass = isMainChar || isEnemy
            ? 'px-2 py-1 bg-red-700 hover:bg-red-600 text-white rounded text-xs'
            : 'px-2 py-1 bg-green-700 hover:bg-green-600 text-white rounded text-xs';

        return `
            <tr class="border-b border-dark-700">
                <td class="py-2 pr-3 text-sm">
                    <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded ${assignedClass} text-xs">
                        ${e.type === 'monster' ? '👹' : '👤'} ${e.id}
                    </span>
                </td>
                <td class="py-2 pr-3 text-sm text-gray-400">${e.name || ''}</td>
                <td class="py-2 pr-3 text-sm text-gray-500">${e.description ? (e.description.length > 60 ? e.description.substring(0, 60) + '...' : e.description) : '-'}</td>
                <td class="py-2 pl-3 text-right">
                    <button class="${toggleBtnClass} entity-toggle-btn"
                            data-entity-id="${e.id}"
                            data-is-enemy="${e.type === 'monster'}">
                        ${toggleBtnText}
                    </button>
                </td>
            </tr>
        `;
    }).join('');

    const modal = document.createElement('div');
    modal.className = 'fixed inset-0 z-[100] bg-black/80 flex items-center justify-center p-4';
    modal.innerHTML = `
        <div class="bg-dark-800 rounded-xl shadow-2xl w-full max-w-3xl max-h-[90vh] flex flex-col">
            <!-- Header -->
            <div class="flex items-center justify-between px-6 py-4 border-b border-dark-700">
                <h2 class="text-lg font-bold text-white">👥 Manage Entities — Shot ${shot.shot_number || shotId}</h2>
                <button id="btn-close-entity-modal" class="text-gray-400 hover:text-white text-xl">&times;</button>
            </div>
            <!-- Body -->
            <div class="flex-1 overflow-y-auto px-6 py-4">
                <p class="text-xs text-gray-500 mb-3">Click "Add" or "Remove" to toggle entity assignment for this shot.</p>
                <table class="w-full text-left">
                    <thead>
                        <tr class="text-xs text-gray-500 border-b border-dark-700">
                            <th class="py-2 pr-3 font-medium">Entity</th>
                            <th class="py-2 pr-3 font-medium">Name</th>
                            <th class="py-2 pr-3 font-medium flex-1">Description</th>
                            <th class="py-2 pl-3 text-right font-medium">Action</th>
                        </tr>
                    </thead>
                    <tbody id="entity-list-body">
                        ${entityRows}
                    </tbody>
                </table>
            </div>
            <!-- Footer -->
            <div class="flex justify-end gap-3 px-6 py-4 border-t border-dark-700">
                <button id="btn-close-entity-modal-footer" class="px-4 py-2 bg-dark-700 text-gray-300 rounded hover:bg-dark-600 text-sm">Close</button>
            </div>
        </div>
    `;

    document.body.appendChild(modal);

    // Close handlers
    const close = () => {
        if (modal.parentNode) modal.remove();
    };
    modal.querySelector('#btn-close-entity-modal')?.addEventListener('click', close);
    modal.querySelector('#btn-close-entity-modal-footer')?.addEventListener('click', close);
    modal.addEventListener('click', (e) => {
        if (e.target === modal) close();
    });

    // Toggle handlers
    modal.querySelectorAll('.entity-toggle-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const entityId = btn.dataset.entityId;
            const isEnemy = btn.dataset.isEnemy === 'true';
            const currentChars = new Set(this.currentShot.main_characters || []);
            const currentEnemies = new Set(this.currentShot.enemies || []);

            let update = { main_characters: [...currentChars], enemies: [...currentEnemies] };

            if (isMainChar(entityId, currentChars, currentEnemies)) {
                update.main_characters = update.main_characters.filter(c => c !== entityId);
                update.enemies = update.enemies.filter(e => e !== entityId);
                btn.textContent = 'Add';
                btn.className = 'px-2 py-1 bg-green-700 hover:bg-green-600 text-white rounded text-xs entity-toggle-btn';
            } else {
                if (isEnemy) {
                    update.enemies.push(entityId);
                } else {
                    update.main_characters.push(entityId);
                }
                btn.textContent = 'Remove';
                btn.className = 'px-2 py-1 bg-red-700 hover:bg-red-600 text-white rounded text-xs entity-toggle-btn';
            }

            try {
                const result = await api.updateCharacters(episode, shotId, update);
                this.currentShot = result;
                const charContainer = document.getElementById('char-tags-container');
                if (charContainer) {
                    const newCharTags = this.currentShot.main_characters.map(c =>
                        `<span class="inline-flex items-center gap-1 px-2 py-1 rounded bg-blue-900 text-blue-200 text-xs">
                            ${c}
                            <button class="remove-char text-blue-400 hover:text-white" data-type="main_characters" data-char="${c}">×</button>
                        </span>`
                    ).join('');
                    const newEnemyTags = this.currentShot.enemies.map(e =>
                        `<span class="inline-flex items-center gap-1 px-2 py-1 rounded bg-red-900 text-red-200 text-xs">
                            ${e}
                            <button class="remove-char text-red-400 hover:text-white" data-type="enemies" data-char="${e}">×</button>
                        </span>`
                    ).join('');
                    charContainer.innerHTML = newCharTags + newEnemyTags || '<span class="text-gray-600 text-xs">No characters assigned</span>';
                }
            } catch (err) {
                console.error('Error updating entity assignment:', err);
            }

            function isMainChar(id, chars, enemies) {
                return chars.has(id) || enemies.has(id);
            }
        });
    });
};

/**
 * Load character/enemy dropdown options from API.
 */
DetailView.prototype.loadCharacterDropdowns = async function (shot) {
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
};