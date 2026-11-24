const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const input = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const script of input.scripts) new vm.Script(script);

function dom() {
    const elements = new Map();
    class Element {
        constructor() {
            this.style = {};
            this.listeners = {};
            this.children = [];
            this.textContent = '';
            this.value = '';
            this.disabled = false;
            this.checked = true;
            this.clientWidth = 900;
            this.clientHeight = 600;
            const classes = new Set();
            this.classList = {
                add: value => classes.add(value),
                remove: value => classes.delete(value),
                contains: value => classes.has(value),
                toggle(value, force = !classes.has(value)) {
                    force ? classes.add(value) : classes.delete(value);
                    return force;
                },
            };
        }
        set id(value) { this._id = value; elements.set(value, this); }
        get id() { return this._id; }
        addEventListener(name, handler) { this.listeners[name] = handler; }
        setAttribute(name, value) { this[name] = value; }
        focus() {}
        appendChild(child) { this.children.push(child); child.parent = this; }
        remove() {
            if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this);
            elements.delete(this.id);
        }
    }
    function element(id) {
        if (!elements.has(id)) { const item = new Element(); item.id = id; }
        return elements.get(id);
    }
    const document = {
        documentElement: { dataset: { theme: 'light' } },
        getElementById: id => id === 'typing-indicator' ? elements.get(id) || null : element(id),
        querySelectorAll: () => [],
        querySelector: () => element('dot'),
        createElement: () => new Element(),
        addEventListener() {},
    };
    return { document, element };
}

async function checkChat() {
    const { document, element } = dom();
    let calls = 0;
    let release;
    let sentBody;
    const pending = new Promise(resolve => { release = resolve; });
    const context = vm.createContext({
        document,
        window: { matchMedia: () => ({ matches: false }) },
        setTimeout, clearTimeout, AbortController,
        fetch: (url, options) => { calls++; sentBody = JSON.parse(options.body); return pending; },
    });
    vm.runInContext(input.base, context);
    const chat = context.window.SahelUI;
    const first = chat.sendMessage('  first question  ');
    const second = chat.sendMessage('second question');
    assert.equal(calls, 1, 'Double submission must not issue a second request');
    assert.equal(sentBody.question, 'first question');
    assert.equal(element('chat-send').disabled, true);
    release({ ok: true, json: async () => ({ answer: 'Answer' }) });
    await Promise.all([first, second]);
    assert.equal(element('chat-send').disabled, false);
    assert.equal(document.getElementById('typing-indicator'), null);
    await chat.sendMessage('  ');
    assert.equal(calls, 1);
}

async function checkMap(ok) {
    const { document, element } = dom();
    element('map-config').textContent = JSON.stringify(input.mapConfig);
    element('year-start').value = '2020';
    element('year-end').value = '2025';
    element('apply-btn').disabled = true;
    const data = [
        { la: 15, lo: -2, et: 'Battles', fa: 1, yr: 2020, dt: '2020-01-01', co: 'Mali', r: 'Region', lc: '<script>unsafe</script>', ac: 'Actor' },
        { la: 16, lo: -3, et: 'New category', fa: 2, yr: 2023, dt: '2023-01-01', co: 'Mali', r: 'Region', lc: 'Town', ac: 'Actor' },
    ];
    let selectedLayer = 'incidents';
    let rendered;
    const countries = ['Mali','Niger','Burkina Faso'].map(value => { const input = element(value); input.value = value; return input; });
    const incidents = element('incidents'); incidents.value = 'incidents';
    const heatmap = element('heatmap'); heatmap.value = 'heatmap';
    document.querySelectorAll = selector => selector.startsWith('.country-cb') ? countries.filter(input => !selector.includes(':checked') || input.checked) : selector.includes('map-type') ? [incidents, heatmap] : [];
    document.querySelector = selector => selector.includes('value=') ? incidents : { value: selectedLayer };
    const context = vm.createContext({
        document,
        window: { location: { search: '' } }, URLSearchParams, setTimeout, clearTimeout,
        fetch: async () => ({ ok, json: async () => data }),
        Plotly: { react: async (target, traces) => { rendered = traces; }, relayout: async () => {} },
    });
    vm.runInContext(input.map, context);
    await new Promise(setImmediate);
    if (!ok) {
        assert.equal(rendered, undefined);
        assert.equal(element('apply-btn').disabled, true);
        assert.equal(element('map-status').textContent, 'Failed to load the incident data');
        return;
    }
    assert.equal(rendered.reduce((sum, trace) => sum + trace.lat.length, 0), 2, 'Unknown event categories must remain visible');
    assert.equal(rendered.every(trace => trace.type === 'scattermap'), true);
    const hover = rendered.find(trace => trace.name === 'Battles').text[0];
    assert.equal(hover.includes('<script>'), false, 'Dataset strings must be escaped in hover HTML');
    assert.equal(hover.includes('&lt;script&gt;'), true);
    assert.equal(element('apply-btn').disabled, false);
    element('year-start').value = '2023';
    await element('apply-btn').listeners.click();
    assert.equal(rendered.reduce((sum, trace) => sum + trace.lat.length, 0), 1);
    selectedLayer = 'heatmap';
    await element('apply-btn').listeners.click();
    assert.equal(rendered[0].type, 'densitymap');
    assert.equal(rendered[0].z[0], 2);
}

(async () => {
    await checkChat();
    await checkMap(true);
    await checkMap(false);
    process.stdout.write('JavaScript syntax, chat submission, map filters and error states passed.\n');
})().catch(error => { process.stderr.write(error.stack + '\n'); process.exitCode = 1; });
