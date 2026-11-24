/* Shared shell: appearance, navigation, charts, tables and the analyst. */
(() => {
    'use strict';
    const root = document.documentElement;
    const $ = id => document.getElementById(id);
    const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const iconSprite = root.dataset.iconSprite || '/static/icons.svg';
    const icon = (name, size = 18) => {
        const id = /^[a-z][a-z0-9-]*$/.test(name) ? name : 'info';
        const dimension = Math.max(12, Math.min(48, Number(size) || 18));
        return `<svg class="icon" data-icon="${id}" width="${dimension}" height="${dimension}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><use href="${iconSprite}#${id}"></use></svg>`;
    };
    const normalize = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase();
    const safeStore = (kind, key, value) => {
        try {
            const storage = window[kind];
            if (value === undefined) return storage.getItem(key);
            storage.setItem(key, value);
        } catch (_) {}
        return null;
    };
    const state = {
        chatOpen: false, sending: false, messages: [], chatRequest: null,
        navigation: null, navigationId: 0, chartRestore: null,
        pageURL: window.location?.href || '',
    };
    const pendingPlots = new Set();
    const resizeObservers = new Set();
    const pageCache = new Map();
    let mapDataPromise = null;
    let resizeFrame = 0;

    function toast(message, tone = 'success') {
        const stack = $('toast-stack');
        if (!stack) return;
        const item = document.createElement('div');
        const status = ['success', 'error', 'info'].includes(tone) ? tone : 'info';
        item.className = `toast toast--${status}`;
        item.innerHTML = icon(status === 'error' ? 'alert' : status === 'info' ? 'info' : 'check-circle', 20);
        const text = document.createElement('span');
        text.textContent = message;
        item.appendChild(text);
        stack.appendChild(item);
        setTimeout(() => item.remove(), 4000);
    }

    /* A single theme reaches Plotly too, including charts drawn after navigation. */
    function chartLayout(layout = {}) {
        const css = getComputedStyle(root);
        const color = token => css.getPropertyValue(token).trim();
        const next = {
            ...layout,
            paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
            font: { ...layout.font, color: color('--ink-2') },
            hoverlabel: { ...layout.hoverlabel, bgcolor: color('--surface-1'), bordercolor: color('--rule-strong'), font: { ...layout.hoverlabel?.font, color: color('--ink-1') } },
            legend: { ...layout.legend, font: { ...layout.legend?.font, color: color('--ink-2') } },
        };
        const axes = new Set(['xaxis', 'yaxis', ...Object.keys(layout).filter(key => /^[xy]axis\d*$/.test(key))]);
        for (const name of axes) {
            const axis = layout[name] || {};
            const title = typeof axis.title === 'string' ? { text: axis.title } : axis.title || {};
            next[name] = {
                ...axis,
                gridcolor: color('--rule-subtle'), zerolinecolor: color('--rule'), linecolor: color('--rule'), tickcolor: color('--rule'),
                tickfont: { ...axis.tickfont, color: color('--ink-3') },
                title: { ...title, font: { ...title.font, color: color('--ink-3') } },
            };
        }
        if (layout.annotations) next.annotations = layout.annotations.map(annotation => ({ ...annotation, font: { ...annotation.font, color: color('--ink-3') } }));
        if (layout.coloraxis) next.coloraxis = { ...layout.coloraxis, colorbar: { ...layout.coloraxis.colorbar, tickfont: { ...layout.coloraxis.colorbar?.tickfont, color: color('--ink-3') } } };
        return next;
    }

    function resizeCharts() {
        if (resizeFrame || !window.Plotly) return;
        resizeFrame = requestAnimationFrame(() => {
            resizeFrame = 0;
            document.querySelectorAll('.js-plotly-plot').forEach(graph => {
                if (graph.isConnected && graph.offsetWidth && graph.offsetHeight) window.Plotly.Plots.resize(graph).catch(() => {});
            });
        });
    }

    function chartButton(name, label, action) {
        const button = document.createElement('button');
        button.type = 'button'; button.className = 'icon-button';
        button.setAttribute('aria-label', label); button.title = label;
        button.innerHTML = icon(name, 18); button.addEventListener('click', action);
        return button;
    }

    function closeChart() {
        if ($('chart-dialog')?.open) $('chart-dialog').close();
    }

    function expandChart(graph, title) {
        const dialog = $('chart-dialog');
        if (!dialog || !graph.isConnected) return;
        closeChart();
        const viewport = graph.closest('[data-chart-viewport]') || graph;
        const placeholder = document.createElement('div');
        viewport.before(placeholder);
        const height = graph.layout.height;
        const opener = document.activeElement;
        $('chart-dialog-title').textContent = title;
        $('chart-dialog-body').appendChild(viewport);
        state.chartRestore = () => {
            placeholder.replaceWith(viewport);
            window.Plotly.relayout(graph, { height }).then(resizeCharts);
            if (opener?.isConnected) opener.focus({ preventScroll: true });
        };
        dialog.showModal();
        window.Plotly.relayout(graph, { height: Math.max(320, $('chart-dialog-body').clientHeight - 30) }).then(resizeCharts);
    }

    function decorateChart(graph) {
        if (!graph.isConnected) return;
        const card = graph.closest('.chart-container');
        if (!card) return;
        const head = card.querySelector('.chart-head');
        if (head && !head.querySelector('.chart-tools')) {
            const title = head.querySelector('.chart-title')?.textContent.trim() || 'Chart';
            const tools = document.createElement('div'); tools.className = 'chart-tools';
            tools.appendChild(chartButton('image-download', `Download ${title} as PNG`, async () => {
                try {
                    await window.Plotly.downloadImage(graph, { format: 'png', filename: 'sahel-' + normalize(title).replace(/[^a-z0-9]+/g, '-'), scale: 2 });
                } catch (_) { toast('The chart could not be exported. Please try again.', 'error'); }
            }));
            tools.appendChild(chartButton('expand', `Enlarge ${title}`, () => expandChart(graph, title)));
            head.appendChild(tools);
        }
        if (typeof ResizeObserver !== 'undefined' && !graph.dataset.resizeObserved) {
            graph.dataset.resizeObserved = 'true';
            let lastWidth = 0;
            const observer = new ResizeObserver(entries => {
                const width = Math.round(entries[0].contentRect.width);
                if (width && width !== lastWidth) { lastWidth = width; resizeCharts(); }
            });
            observer.observe(card); resizeObservers.add(observer);
        }
    }

    function loadMapData() {
        if (!mapDataPromise) mapDataPromise = fetch('/api/data/map-points').then(response => {
            if (!response.ok) throw new Error('Map data unavailable');
            return response.json();
        }).then(data => {
            if (!Array.isArray(data)) throw new Error('Invalid map data');
            return data;
        }).catch(error => { mapDataPromise = null; throw error; });
        return mapDataPromise;
    }

    function exportCSV(headers, records, filename) {
        const escape = value => {
            let text = String(value ?? '').trim();
            if (/^[=+@\t\r]/.test(text) || /^-/.test(text) && !/^-\d+(\.\d+)?$/.test(text)) text = "'" + text;
            return '"' + text.replace(/"/g, '""') + '"';
        };
        const csv = [headers, ...records].map(row => row.map(escape).join(',')).join('\r\n');
        const href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' }));
        const link = document.createElement('a'); link.href = href; link.download = filename;
        link.click(); setTimeout(() => URL.revokeObjectURL(href), 1000);
        toast(`${records.length.toLocaleString('en-US')} ${records.length === 1 ? 'incident' : 'incidents'} exported`);
    }

    if (window.Plotly) {
        for (const method of ['newPlot', 'react']) {
            const original = window.Plotly[method];
            window.Plotly[method] = function (target, data, layout, config) {
                const css = getComputedStyle(root);
                const traces = Array.isArray(data) ? data.map(trace => ['bar', 'scatter'].includes(trace.type) ? {
                    ...trace, textfont: { ...trace.textfont, color: css.getPropertyValue('--ink-2').trim() },
                } : trace) : data;
                const promise = Promise.resolve(original.call(this, target, traces, chartLayout(layout), config)).then(graph => {
                    decorateChart(graph); return graph;
                });
                pendingPlots.add(promise);
                promise.then(() => pendingPlots.delete(promise), () => pendingPlots.delete(promise));
                return promise;
            };
        }
    }

    function updateThemeButton() {
        const dark = root.dataset.theme === 'dark';
        const label = dark ? 'Switch to light mode' : 'Switch to dark mode';
        $('theme-toggle')?.setAttribute('aria-label', label);
        $('theme-toggle')?.setAttribute('title', label);
        $('theme-toggle')?.setAttribute('aria-pressed', String(dark));
    }

    function toggleTheme() {
        root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
        safeStore('localStorage', 'sahel-theme', root.dataset.theme);
        updateThemeButton();
        if (window.Plotly) document.querySelectorAll('.js-plotly-plot').forEach(graph => {
            window.Plotly.relayout(graph, chartLayout(graph.layout)).catch(() => {});
            const indices = (graph.data || []).map((trace, index) => ['bar', 'scatter'].includes(trace.type) ? index : -1).filter(index => index >= 0);
            if (indices.length) window.Plotly.restyle(graph, { 'textfont.color': getComputedStyle(root).getPropertyValue('--ink-2').trim() }, indices).catch(() => {});
        });
        document.dispatchEvent(new CustomEvent('sahel:theme-change'));
    }

    /* Lightweight navigation keeps the shell and conversation in place. */
    function navigable(url) {
        return url.origin === window.location.origin && ['/', '/map', '/trends', '/hotspots', '/bayesian', '/about'].includes(url.pathname);
    }

    function updateShell(parsed, url) {
        const title = parsed.querySelector('meta[name="sahel-page"]')?.content || 'Sahel Security Analysis';
        $('breadcrumb-page').textContent = title;
        $('breadcrumb-section').textContent = parsed.querySelector('meta[name="sahel-section"]')?.content || 'Workspace';
        document.title = parsed.title;
        document.querySelectorAll('.nav-item').forEach(link => {
            const source = parsed.querySelector(`.nav-item[data-endpoint="${link.dataset.endpoint}"]`);
            if (source) link.href = source.getAttribute('href');
            const active = new URL(link.href).pathname === url.pathname;
            link.classList.toggle('active', active);
            if (active) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
        });
        document.querySelectorAll('.command-result').forEach(link => {
            const source = [...parsed.querySelectorAll('.command-result')].find(item => new URL(item.getAttribute('href'), window.location.href).pathname === new URL(link.href).pathname);
            if (source) link.href = source.getAttribute('href');
        });
        $('page-announcement').textContent = `${title} loaded`;
    }

    function runScripts(container) {
        container.querySelectorAll('script').forEach(old => {
            if (old.type && !['text/javascript', 'application/javascript', 'module', 'application/sahel-chart', 'application/sahel-script'].includes(old.type)) return;
            const script = document.createElement('script');
            for (const attribute of old.attributes) script.setAttribute(attribute.name, attribute.value);
            if (old.type.startsWith('application/sahel-')) script.type = 'text/javascript';
            script.textContent = old.textContent;
            old.replaceWith(script);
        });
    }

    async function navigate(destination, options = {}) {
        const url = new URL(destination, window.location.href);
        if (!navigable(url)) { window.location.assign(url.href); return; }
        state.navigation?.abort();
        const controller = new AbortController(); state.navigation = controller;
        const id = ++state.navigationId;
        closeChart(); closeMenu();
        if ($('command-dialog').open) $('command-dialog').close();
        const progress = $('navigation-progress');
        progress.className = 'navigation-progress loading';
        const busyTimer = setTimeout(() => $('main-content').setAttribute('aria-busy', 'true'), 120);
        const timeout = setTimeout(() => controller.abort('timeout'), 20000);
        try {
            const key = url.pathname + url.search;
            const cached = pageCache.get(key);
            let html;
            if (cached && Date.now() - cached.time < 120000) html = cached.html;
            else {
                const response = await fetch(key, { signal: controller.signal, headers: { 'X-Requested-With': 'SahelNavigation' } });
                if (!response.ok || !response.headers.get('content-type')?.includes('text/html')) throw new Error('Page unavailable');
                html = await response.text();
                if (pageCache.size >= 8) pageCache.delete(pageCache.keys().next().value);
                pageCache.set(key, { html, time: Date.now() });
            }
            if (id !== state.navigationId) return;
            const parsed = new DOMParser().parseFromString(html, 'text/html');
            const next = parsed.getElementById('main-content');
            if (!next) throw new Error('Invalid page');
            document.dispatchEvent(new CustomEvent('sahel:before-navigate'));
            resizeObservers.forEach(observer => observer.disconnect()); resizeObservers.clear();
            $('main-content').querySelectorAll('.js-plotly-plot').forEach(graph => window.Plotly?.purge(graph));
            if (options.push !== false) {
                history.replaceState({ ...history.state, scrollY: window.scrollY }, '', state.pageURL || window.location.href);
                history.pushState({ scrollY: 0 }, '', url.href);
            }
            const current = $('main-content');
            current.replaceWith(document.importNode(next, true));
            const nextScripts = parsed.getElementById('page-scripts');
            $('page-scripts').replaceChildren(...(nextScripts ? [...nextScripts.childNodes].map(node => document.importNode(node, true)) : []));
            updateShell(parsed, url); state.pageURL = url.href;
            runScripts($('main-content')); runScripts($('page-scripts'));
            initPage();
            $('main-content').classList.add('page-enter');
            const heading = $('main-content').querySelector('h1');
            if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
            await Promise.allSettled([...pendingPlots]);
            if (id !== state.navigationId) return;
            const anchor = url.hash && document.getElementById(decodeURIComponent(url.hash.slice(1)));
            if (anchor) anchor.scrollIntoView({ behavior: 'instant', block: 'start' });
            else window.scrollTo({ top: options.scroll ?? 0, behavior: 'instant' });
        } catch (error) {
            if (id !== state.navigationId || (controller.signal.aborted && controller.signal.reason !== 'timeout')) return;
            window.location.assign(url.href);
        } finally {
            clearTimeout(busyTimer); clearTimeout(timeout);
            if (id === state.navigationId) {
                $('main-content').removeAttribute('aria-busy');
                progress.className = 'navigation-progress complete';
                setTimeout(() => { if (id === state.navigationId) progress.className = 'navigation-progress'; }, 180);
            }
        }
    }

    function lockBackground() {
        const mobile = window.matchMedia('(max-width: 960px)').matches;
        const blocked = mobile && (state.chatOpen || $('sidebar').classList.contains('open'));
        document.body.style.overflow = blocked ? 'hidden' : '';
        $('workspace').inert = blocked;
        $('overlay').classList.toggle('open', blocked);
    }
    function closeMenu() {
        $('sidebar').classList.remove('open');
        $('hamburger').setAttribute('aria-expanded', 'false');
        lockBackground();
    }
    function toggleMenu() {
        if (state.chatOpen) closeChat();
        const open = $('sidebar').classList.toggle('open');
        $('hamburger').setAttribute('aria-expanded', String(open));
        lockBackground();
        if (open) $('sidebar').querySelector('.nav-item.active')?.focus();
    }

    /* One tab controller is shared by trends and methodology. */
    function initTabs() {
        document.querySelectorAll('.tabs').forEach((group, groupIndex) => {
            const buttons = [...group.querySelectorAll('.tab-btn')];
            group.setAttribute('role', 'tablist');
            group.setAttribute('aria-label', group.closest('main')?.dataset.page === 'about.about' ? 'Methodology sections' : 'Trend views');
            const activate = (button, updateURL = false) => {
                buttons.forEach(item => {
                    const active = item === button;
                    item.classList.toggle('active', active); item.setAttribute('aria-selected', String(active)); item.tabIndex = active ? 0 : -1;
                    const panel = $('tab-' + item.dataset.tab);
                    if (panel) { panel.classList.toggle('active', active); panel.hidden = !active; }
                });
                if (updateURL) {
                    const url = new URL(window.location.href); url.hash = button.dataset.tab;
                    history.replaceState(history.state, '', url.href); state.pageURL = url.href;
                }
                resizeCharts();
            };
            buttons.forEach((button, index) => {
                const panel = $('tab-' + button.dataset.tab);
                button.id = `tab-button-${groupIndex}-${index}`; button.setAttribute('role', 'tab'); button.setAttribute('aria-controls', panel?.id || '');
                panel?.setAttribute('role', 'tabpanel'); panel?.setAttribute('aria-labelledby', button.id);
                button.addEventListener('click', () => activate(button, true));
                button.addEventListener('keydown', event => {
                    let target;
                    if (event.key === 'ArrowRight') target = (index + 1) % buttons.length;
                    if (event.key === 'ArrowLeft') target = (index + buttons.length - 1) % buttons.length;
                    if (event.key === 'Home') target = 0;
                    if (event.key === 'End') target = buttons.length - 1;
                    if (target !== undefined) { event.preventDefault(); activate(buttons[target], true); buttons[target].focus(); }
                });
            });
            activate(buttons.find(button => '#' + button.dataset.tab === window.location.hash) || buttons[0]);
        });
    }

    /* Table controls operate on the displayed records, never an invented dataset. */
    function initTables() {
        document.querySelectorAll('table[data-interactive-table]').forEach((table, tableIndex) => {
            if (table.dataset.enhanced) return;
            table.dataset.enhanced = 'true';
            const card = table.closest('.card');
            const rows = [...table.tBodies[0].rows];
            const headers = [...table.tHead.rows[0].cells].map(cell => cell.textContent.trim());
            const empty = document.createElement('div'); empty.className = 'table-empty'; empty.textContent = 'No matching incidents. Try another search.'; empty.hidden = true;
            const toolbar = document.createElement('div'); toolbar.className = 'table-toolbar';
            toolbar.innerHTML = `<label class="table-search">${icon('search', 17)}<span class="sr-only">Search incidents</span><input type="search" placeholder="Search country, place, event…" aria-label="Search incidents" autocomplete="off"></label>`;
            const exportButton = document.createElement('button'); exportButton.className = 'btn btn-secondary table-export'; exportButton.type = 'button'; exportButton.innerHTML = icon('download', 16) + ' Export table';
            toolbar.appendChild(exportButton); card.prepend(toolbar);
            table.parentNode.appendChild(empty);
            const footer = document.createElement('div'); footer.className = 'table-footer';
            const info = document.createElement('span'); info.setAttribute('aria-live', 'polite'); footer.appendChild(info);
            const controls = document.createElement('div'); controls.className = 'table-pagination';
            controls.innerHTML = `<label class="table-page-size" for="page-size-${tableIndex}">Rows <span class="select-field"><select id="page-size-${tableIndex}" aria-label="Rows per page"><option>10</option><option>25</option><option>50</option></select>${icon('chevron', 16)}</span></label>`;
            const previous = chartButton('previous', 'Previous page', () => { page--; render(); });
            const next = chartButton('next', 'Next page', () => { page++; render(); });
            const pageInfo = document.createElement('span');
            controls.append(previous, pageInfo, next); footer.appendChild(controls); card.appendChild(footer);
            let page = 0, sortColumn = -1, ascending = true, filtered = rows.slice();
            const search = toolbar.querySelector('input'); const size = controls.querySelector('select');
            function render() {
                const query = normalize(search.value.trim());
                filtered = rows.filter(row => normalize(row.textContent).includes(query));
                if (sortColumn >= 0) filtered.sort((a, b) => {
                    const av = a.cells[sortColumn].textContent.trim(), bv = b.cells[sortColumn].textContent.trim();
                    const number = value => /^[-+]?\d[\d,.]*$/.test(value) ? Number(value.replace(/,/g, '')) : NaN;
                    const an = number(av), bn = number(bv);
                    return (Number.isFinite(an) && Number.isFinite(bn) ? an - bn : av.localeCompare(bv, 'en', { numeric: true })) * (ascending ? 1 : -1);
                });
                const count = Number(size.value), pages = Math.max(1, Math.ceil(filtered.length / count));
                page = Math.max(0, Math.min(page, pages - 1));
                rows.forEach(row => { row.hidden = true; });
                filtered.forEach((row, index) => { table.tBodies[0].appendChild(row); row.hidden = index < page * count || index >= (page + 1) * count; });
                const start = filtered.length ? page * count + 1 : 0;
                info.textContent = `${start}–${Math.min((page + 1) * count, filtered.length)} of ${filtered.length} ${filtered.length === 1 ? 'incident' : 'incidents'}`;
                pageInfo.textContent = `${page + 1} / ${pages}`;
                previous.disabled = page === 0; next.disabled = page >= pages - 1; exportButton.disabled = filtered.length === 0;
                empty.hidden = filtered.length > 0;
            }
            search.addEventListener('input', () => { page = 0; render(); });
            size.addEventListener('change', () => { page = 0; render(); });
            [...table.tHead.rows[0].cells].forEach((cell, index) => {
                cell.setAttribute('aria-sort', 'none');
                const button = document.createElement('button'); button.type = 'button';
                const label = document.createElement('span'); label.textContent = headers[index]; button.appendChild(label);
                const indicator = document.createElement('span'); indicator.className = 'sort-indicator'; indicator.innerHTML = icon('sort', 16); indicator.setAttribute('aria-hidden', 'true'); button.appendChild(indicator);
                cell.textContent = ''; cell.appendChild(button);
                button.addEventListener('click', () => {
                    ascending = sortColumn === index ? !ascending : true; sortColumn = index; page = 0;
                    [...table.tHead.rows[0].cells].forEach((head, i) => {
                        const direction = i === index ? ascending ? 'ascending' : 'descending' : 'none';
                        head.setAttribute('aria-sort', direction);
                        head.querySelector('.sort-indicator').innerHTML = icon(direction === 'none' ? 'sort' : `sort-${direction}`, 16);
                    });
                    render();
                });
            });
            exportButton.addEventListener('click', () => {
                exportCSV(headers, filtered.map(row => [...row.cells].map(cell => cell.textContent.trim())), `sahel-${table.dataset.interactiveTable || 'incidents'}.csv`);
            });
            render();
        });
    }

    function initPage() {
        initTabs(); initTables();
        document.querySelectorAll('[data-view-filters]').forEach(form => {
            const submit = () => {
                const url = new URL(form.action, window.location.href); const values = new FormData(form);
                for (const [key, value] of values) if (value) url.searchParams.set(key, value);
                navigate(url.href, { scroll: window.scrollY });
            };
            form.addEventListener('submit', event => { event.preventDefault(); submit(); });
            form.querySelectorAll('select').forEach(select => select.addEventListener('change', submit));
        });
        document.querySelectorAll('.js-plotly-plot').forEach(decorateChart);
        resizeCharts();
    }

    /* The analyst remains mounted while navigating through the research. */
    function saveConversation() { safeStore('sessionStorage', 'sahel-conversation', JSON.stringify(state.messages.slice(-24))); }
    function updateComposer() {
        const input = $('chat-input');
        if ($('chat-count')) $('chat-count').textContent = String(input.value.length);
        input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 150) + 'px';
    }
    function appendMessage(role, text, remember = true) {
        $('chat-welcome')?.remove();
        const message = document.createElement('div'); message.className = `chat-msg ${role}`;
        const bubble = document.createElement('div'); bubble.className = 'chat-bubble'; bubble.textContent = text;
        message.appendChild(bubble);
        if (role === 'assistant') {
            const actions = document.createElement('div'); actions.className = 'message-actions';
            actions.appendChild(chartButton('copy', 'Copy answer', async () => {
                try { await navigator.clipboard.writeText(text); toast('Answer copied'); }
                catch (_) { toast('Select the answer text to copy it.', 'info'); }
            }));
            message.appendChild(actions);
        }
        $('chat-messages').appendChild(message);
        $('chat-messages').scrollTop = $('chat-messages').scrollHeight;
        if (remember) { state.messages.push({ role, text }); saveConversation(); }
    }
    function removeTyping() { $('typing-indicator')?.remove(); }
    async function fetchStatus() {
        try {
            const response = await fetch('/api/chat/status');
            if (!response.ok) throw new Error('Unavailable');
            const status = await response.json();
            $('chat-model-label').textContent = status.available ? 'Available · ACLED study data' : 'Assistant unavailable';
            document.querySelector('.chat-live-dot').className = 'chat-live-dot ' + (status.available ? 'online' : 'offline');
        } catch (_) {
            $('chat-model-label').textContent = 'Unable to connect right now';
            document.querySelector('.chat-live-dot').className = 'chat-live-dot offline';
        }
    }
    function openChat() {
        state.chatOpen = true; closeMenu();
        $('chat-drawer').inert = false; $('chat-drawer').classList.add('open'); $('chat-drawer').setAttribute('aria-hidden', 'false');
        $('chat-trigger').setAttribute('aria-expanded', 'true'); $('chat-fab').setAttribute('aria-expanded', 'true');
        document.body.classList.add('has-chat'); lockBackground();
        setTimeout(() => { if (state.chatOpen) $('chat-input').focus(); }, reducedMotion() ? 0 : 240);
        fetchStatus(); resizeCharts();
    }
    function closeChat() {
        const wasOpen = state.chatOpen; state.chatOpen = false;
        $('chat-drawer').classList.remove('open'); $('chat-drawer').setAttribute('aria-hidden', 'true'); $('chat-drawer').inert = true;
        $('chat-trigger').setAttribute('aria-expanded', 'false'); $('chat-fab').setAttribute('aria-expanded', 'false');
        document.body.classList.remove('has-chat'); lockBackground(); resizeCharts();
        if (wasOpen) ($('chat-fab').offsetWidth ? $('chat-fab') : $('chat-trigger')).focus({ preventScroll: true });
    }
    async function sendMessage(question) {
        question = String(question).trim();
        if (!question || state.sending) return;
        if (question.length > 500) { toast('Keep your question under 500 characters.', 'info'); return; }
        state.sending = true;
        $('chat-suggestions').hidden = true;
        appendMessage('user', question);
        $('chat-input').value = ''; updateComposer(); $('chat-send').disabled = true;
        const typing = document.createElement('div'); typing.id = 'typing-indicator'; typing.className = 'chat-typing'; typing.setAttribute('aria-label', 'The analyst is preparing an answer'); typing.innerHTML = '<span></span><span></span><span></span>';
        $('chat-messages').appendChild(typing); $('chat-messages').scrollTop = $('chat-messages').scrollHeight;
        const controller = new AbortController(); state.chatRequest = controller;
        const timeout = setTimeout(() => controller.abort(), 70000);
        try {
            const response = await fetch('/api/chat/message', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }), signal: controller.signal });
            const data = await response.json();
            if (controller.signal.aborted) return;
            removeTyping();
            if (!response.ok || data.error) {
                appendMessage('assistant', response.status === 503 ? 'The analyst is temporarily unavailable. Please try again later. You can still explore the charts and incident data.' : 'This question could not be answered. Please try again.');
            } else if (typeof data.answer === 'string') appendMessage('assistant', data.answer);
            else appendMessage('assistant', 'No answer was returned. Please try another question.');
        } catch (error) {
            if (!controller.signal.aborted) { removeTyping(); appendMessage('assistant', 'The connection was interrupted. Please try again.'); }
            else if (state.chatRequest === controller) { removeTyping(); appendMessage('assistant', 'The analyst took too long to respond. Please try again.'); }
        } finally {
            clearTimeout(timeout);
            if (state.chatRequest === controller) {
                state.sending = false; state.chatRequest = null; removeTyping(); $('chat-send').disabled = false;
                if (state.chatOpen) $('chat-input').focus();
            }
        }
    }

    function initCommands() {
        const dialog = $('command-dialog'), input = $('command-input');
        const results = [...dialog.querySelectorAll('.command-result')];
        let selected = 0;
        const visible = () => results.filter(link => !link.hidden);
        const select = index => {
            const choices = visible(); selected = Math.max(0, Math.min(index, choices.length - 1));
            results.forEach(link => link.classList.remove('selected'));
            choices[selected]?.classList.add('selected');
            choices[selected]?.scrollIntoView({ block: 'nearest' });
        };
        const open = () => { closeChart(); input.value = ''; results.forEach(link => { link.hidden = false; }); dialog.querySelector('.command-empty').hidden = true; dialog.showModal(); input.focus(); select(0); };
        $('search-trigger').addEventListener('click', open);
        input.addEventListener('input', () => {
            results.forEach(link => { link.hidden = !normalize(link.textContent + ' ' + (link.dataset.keywords || '')).includes(normalize(input.value)); });
            dialog.querySelector('.command-empty').hidden = visible().length > 0; select(0);
        });
        input.addEventListener('keydown', event => {
            if (event.key === 'ArrowDown') { event.preventDefault(); select((selected + 1) % Math.max(1, visible().length)); }
            if (event.key === 'ArrowUp') { event.preventDefault(); select((selected + visible().length - 1) % Math.max(1, visible().length)); }
            if (event.key === 'Enter' && visible()[selected]) { event.preventDefault(); visible()[selected].click(); }
        });
        document.addEventListener('keydown', event => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); if (dialog.open) dialog.close(); else open(); }
        });
    }

    function init() {
        root.classList.add('js-ready');
        const shortcut = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
        $('search-trigger').querySelector('kbd').textContent = shortcut;
        $('search-trigger').title = `Find a page (${shortcut})`;
        if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
        updateThemeButton(); $('theme-toggle').addEventListener('click', toggleTheme);
        $('hamburger').addEventListener('click', toggleMenu);
        $('overlay').addEventListener('click', () => { closeMenu(); if (state.chatOpen) closeChat(); });
        $('chat-trigger').addEventListener('click', () => state.chatOpen ? closeChat() : openChat());
        $('chat-fab').addEventListener('click', openChat); $('chat-close').addEventListener('click', closeChat);
        $('chat-send').addEventListener('click', () => sendMessage($('chat-input').value));
        $('chat-input').addEventListener('input', updateComposer);
        $('chat-input').addEventListener('keydown', event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); sendMessage($('chat-input').value); }
        });
        document.querySelectorAll('.chat-suggestion').forEach(button => button.addEventListener('click', () => sendMessage(button.textContent)));
        $('chat-clear').addEventListener('click', () => {
            state.chatRequest?.abort(); state.chatRequest = null; state.sending = false; state.messages = []; saveConversation();
            $('chat-messages').replaceChildren(); $('chat-suggestions').hidden = false; $('chat-send').disabled = false;
            appendMessage('assistant', 'Conversation cleared. Ask about a country, year or event type.', false); toast('Conversation cleared');
        });
        try {
            const messages = JSON.parse(safeStore('sessionStorage', 'sahel-conversation') || '[]');
            if (Array.isArray(messages)) for (const message of messages.slice(-24)) {
                if (['user', 'assistant'].includes(message.role) && typeof message.text === 'string' && message.text.length <= 10000) appendMessage(message.role, message.text);
            }
            if (state.messages.length) $('chat-suggestions').hidden = true;
        } catch (_) {}
        $('chart-dialog').addEventListener('close', () => { state.chartRestore?.(); state.chartRestore = null; });
        for (const dialog of document.querySelectorAll('dialog')) dialog.addEventListener('click', event => {
            if (event.target !== dialog) return;
            const box = dialog.getBoundingClientRect();
            if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dialog.close();
        });
        document.addEventListener('click', event => {
            const close = event.target.closest('[data-close-dialog]');
            if (close) { $(close.dataset.closeDialog)?.close(); return; }
            if (event.target.closest('[data-open-chat]')) { openChat(); return; }
            const link = event.target.closest('a[href]');
            if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.target || link.hasAttribute('download')) return;
            const url = new URL(link.href, window.location.href);
            if (!navigable(url)) return;
            if (url.pathname === window.location.pathname && url.search === window.location.search) {
                closeMenu();
                if ($('command-dialog').open) $('command-dialog').close();
                if (url.hash) return;
                event.preventDefault(); window.scrollTo({ top: 0, behavior: reducedMotion() ? 'instant' : 'smooth' });
                return;
            }
            event.preventDefault(); navigate(url.href);
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && !$('command-dialog').open && !$('chart-dialog').open) {
                if (state.chatOpen) closeChat();
                else if ($('sidebar').classList.contains('open')) { closeMenu(); $('hamburger').focus(); }
            }
            const mobile = window.matchMedia('(max-width: 960px)').matches;
            const panel = mobile && (state.chatOpen ? $('chat-drawer') : $('sidebar').classList.contains('open') ? $('sidebar') : null);
            if (event.key === 'Tab' && panel) {
                const focusable = [...panel.querySelectorAll('a[href], button, textarea, input, select')].filter(item => !item.disabled && item.offsetWidth);
                if (!focusable.length) return;
                const first = focusable[0], last = focusable[focusable.length - 1];
                if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
                else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
            }
        });
        window.addEventListener('popstate', event => {
            const previous = new URL(state.pageURL, window.location.href);
            if (previous.pathname === window.location.pathname && previous.search === window.location.search) {
                state.pageURL = window.location.href;
                const tab = [...document.querySelectorAll('.tab-btn')].find(button => '#' + button.dataset.tab === window.location.hash);
                if (tab) tab.click();
                else if (!window.location.hash) window.scrollTo({ top: event.state?.scrollY || 0, behavior: 'instant' });
                return;
            }
            navigate(window.location.href, { push: false, scroll: event.state?.scrollY || 0 });
        });
        window.addEventListener('resize', () => { lockBackground(); resizeCharts(); });
        initCommands();
        runScripts($('main-content')); runScripts($('page-scripts'));
        initPage();
    }

    window.SahelUI = { navigate, openChat, closeChat, sendMessage, toggleTheme, toast, resizeCharts, expandChart, loadMapData, exportCSV, icon };
    document.addEventListener('DOMContentLoaded', init, { once: true });
})();
