"use strict";
window.App = (() => {
    const $ = (id) => document.getElementById(id);
    function csrf() {
        return document.querySelector('input[name=csrfmiddlewaretoken]')?.value ||
            decodeURIComponent(document.cookie.split('; ').find(s => s.startsWith('csrftoken='))?.slice(10) || '');
    }
    async function request(url, options = {}) {
        const method = options.method || 'GET';
        const headers = {Accept: 'application/json'};
        if (method !== 'GET') headers['X-CSRFToken'] = csrf();
        if (options.body !== undefined) headers['Content-Type'] = 'application/json';
        const response = await fetch(url, {method, headers, credentials: 'same-origin',
            body: options.body === undefined ? undefined : JSON.stringify(options.body), signal: options.signal});
        if (response.status === 401 || response.redirected) {
            location.assign('/login/?next=' + encodeURIComponent(location.pathname));
            throw new Error('Please sign in again.');
        }
        const type = response.headers.get('Content-Type') || '';
        if (!type.includes('application/json')) throw new Error('Unexpected response. Refresh the page and retry.');
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Request failed.');
        return data;
    }
    function status(id, text) {
        const el = $(id);
        if (el) { el.textContent = text || ''; el.hidden = !text; }
    }
    function navigateSettings(id) {
        $(id)?.addEventListener('click', () => { location.href = '/settings/'; });
    }
    document.addEventListener('DOMContentLoaded', () => {
        const menu = $('nav-menu-dropdown'), button = $('nav-menu'), profile = $('nav-profile');
        const toggle = (event) => { event.stopPropagation(); menu.hidden = !menu.hidden; button.setAttribute('aria-expanded', String(!menu.hidden)); };
        if (menu) {
            button.addEventListener('click', toggle); profile.addEventListener('click', toggle);
            document.addEventListener('click', e => { if (!menu.contains(e.target)) { menu.hidden = true; button.setAttribute('aria-expanded', 'false'); } });
            document.addEventListener('keydown', e => { if (e.key === 'Escape') { menu.hidden = true; button.setAttribute('aria-expanded', 'false'); } });
        }
        navigateSettings('settings-button'); navigateSettings('database-settings-button');
    });
    return {$, request, status};
})();
