"use strict";
document.addEventListener('DOMContentLoaded', () => {
    const {$, request} = App;
    async function refresh() {
        const button=$('settings-refresh'); button.disabled=true;
        $('settings-db-status').textContent='Checking…'; $('settings-ai-status').textContent='Checking…';
        try {
            const data=await request('/api/health/');
            $('settings-db-status').textContent=({connected:'Connected',offline:'Offline',unconfigured:'Not configured'})[data.database]||data.database;
            $('settings-ai-status').textContent=({preset_demo:'Preset SQL demo — no LLM connected',ready:'Model ready',offline:'Offline',model_missing:'Configured model is not installed'})[data.ai]||data.ai;
        } catch(e) { $('settings-db-status').textContent=e.message; $('settings-ai-status').textContent='Unavailable'; }
        finally {button.disabled=false;}
    }
    $('settings-refresh').addEventListener('click',refresh); refresh();
});
