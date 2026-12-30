"use strict";
document.addEventListener('DOMContentLoaded', () => {
    const {$, request, status} = App;
    const list = $('chat-list'), conversation = $('conversation-list'), input = $('chat-textarea');
    const send = $('chat-send-button'), search = $('chat-search-input'), title = $('active-chat-title');
    const empty = $('no-messages-empty-state').cloneNode(true);
    const noChats = $('no-chats-empty-state').cloneNode(true);
    let active = null, busy = false, revision = 0, listRevision = 0, searchTimer, readingAttachment = false;
    const params = new URLSearchParams(location.search);
    function setBusy(value) {
        busy = value;
        input.disabled = value;
        $('new-chat-button').disabled = value;
        $('chat-attachment-button').disabled = value;
        syncInput();
    }
    function syncInput() {
        $('chat-character-counter').textContent = input.value.length + ' / 4000';
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 180) + 'px';
        send.disabled = busy || readingAttachment || !input.value.trim() || input.value.length > 4000;
    }
    function setActive(chat) {
        active = chat?.id || null;
        title.textContent = chat?.title || 'New conversation';
        const url = new URL(location.href);
        if (active) url.searchParams.set('chat', active); else url.searchParams.delete('chat');
        history.replaceState(null, '', url);
    }
    function inner() {
        let el = conversation.querySelector('.conversation-inner');
        if (!el) { el = document.createElement('div'); el.className = 'conversation-inner'; conversation.replaceChildren(el); }
        return el;
    }
    function scroll() { conversation.scrollTop = conversation.scrollHeight; }
    function showEmpty() { conversation.replaceChildren(empty.cloneNode(true)); }
    function pending() {
        const el = document.createElement('div'); el.className = 'message message-assistant';
        el.id = 'message-assistant-pending';
        const body = document.createElement('div'); body.className = 'message-body';
        const indicator = document.createElement('div'); indicator.className = 'typing-indicator'; indicator.setAttribute('aria-label','AI Assistant is typing');
        for (let i = 0; i < 3; i++) indicator.append(document.createElement('span'));
        body.append(indicator); el.append(body); inner().append(el); scroll(); return el;
    }
    async function refreshList() {
        const current = ++listRevision;
        try {
            const data = await request('/api/chats/?q=' + encodeURIComponent(search.value));
            if (current !== listRevision) return;
            list.replaceChildren();
            for (const chat of data.chats) {
                const node = $('chat-item-template').content.cloneNode(true);
                const select = node.querySelector('.chat-item'), remove = node.querySelector('.chat-item-delete');
                select.dataset.chatId = chat.id; remove.dataset.deleteId = chat.id;
                select.classList.toggle('is-selected', active === chat.id);
                select.setAttribute('aria-current', String(active === chat.id));
                node.querySelector('.chat-item-title').textContent = chat.title;
                node.querySelector('.chat-item-date').textContent = chat.updated_at;
                list.append(node);
            }
            if (!data.chats.length) { const li = document.createElement('li'); li.append(noChats.cloneNode(true)); list.append(li); }
        } catch(e) { if (current === listRevision) status('chat-status', e.message); }
    }
    function earlierControl(data) {
        if (!data.older_messages || !data.oldest_id) return;
        const button = document.createElement('button'); button.type='button'; button.className='btn btn-secondary';
        button.textContent='Load earlier messages'; button.id='load-earlier-messages';
        button.addEventListener('click', async () => {
            if (busy) return;
            setBusy(true); const previousHeight=conversation.scrollHeight;
            try {
                const older=await request('/api/chats/'+active+'/?before='+data.oldest_id);
                button.remove(); inner().insertAdjacentHTML('afterbegin',older.html); earlierControl(older);
                conversation.scrollTop=conversation.scrollHeight-previousHeight;
            } catch(err){status('chat-status',err.message);}
            finally{setBusy(false);}
        });
        inner().prepend(button);
    }
    async function openChat(id) {
        if (busy || readingAttachment) return;
        const current = ++revision;
        setBusy(true); status('chat-status','Loading conversation…');
        const prior = [...conversation.childNodes];
        conversation.replaceChildren($('chat-loading-template').content.cloneNode(true));
        try {
            const data = await request('/api/chats/' + id + '/');
            if (current !== revision) return;
            setActive(data.chat); conversation.replaceChildren();
            if (data.html) inner().insertAdjacentHTML('beforeend', data.html); else showEmpty();
            earlierControl(data); status('chat-status','');
            scroll(); await refreshList();
        } catch(e) { conversation.replaceChildren(...prior); status('chat-status', e.message); }
        finally { setBusy(false); }
    }
    input.addEventListener('input', syncInput);
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!send.disabled) $('chat-input-form').requestSubmit(); } });
    $('chat-input-form').addEventListener('submit', async e => {
        e.preventDefault();
        const message = input.value.trim(); if (!message || busy || readingAttachment || message.length > 4000) return;
        setBusy(true); status('chat-status','');
        // A temporary escaped user bubble provides immediate feedback.
        const temp = document.createElement('div'); temp.className = 'message message-user';
        const bubble = document.createElement('div'); bubble.className = 'message-user-bubble'; bubble.textContent = message;
        temp.append(bubble); inner().append(temp); const loading = pending();
        try {
            const data = await request(active ? '/api/chats/' + active + '/messages/' : $('chat-container').dataset.newUrl, {method:'POST', body:{message}});
            setActive(data.chat); input.value = '';
            temp.remove(); loading.remove(); inner().insertAdjacentHTML('beforeend', data.html);
            if (data.query_status !== 200) status('chat-status','Query failed. See the response above; regenerate or rephrase.');
            await refreshList(); scroll();
        } catch(e) { temp.remove(); loading.remove(); if (!inner().children.length) showEmpty(); status('chat-status', e.message); }
        finally { setBusy(false); input.focus(); }
    });
    $('new-chat-button').addEventListener('click', async () => {
        if (busy || readingAttachment) return;
        setBusy(true);
        try { const data = await request('/api/chats/',{method:'POST'}); setActive(data.chat); showEmpty(); input.value=''; status('chat-status',''); await refreshList(); }
        catch(e) { status('chat-status',e.message); } finally { setBusy(false); input.focus(); }
    });
    list.addEventListener('click', async e => {
        if (busy || readingAttachment) return;
        const remove = e.target.closest('[data-delete-id]'), select = e.target.closest('[data-chat-id]');
        if (remove) {
            if (!confirm('Delete this conversation? Audit records will be retained.')) return;
            setBusy(true);
            try { await request('/api/chats/'+remove.dataset.deleteId+'/',{method:'DELETE'}); if (active===Number(remove.dataset.deleteId)) { setActive(null); showEmpty(); } await refreshList(); }
            catch(err) { status('chat-status', err.message); } finally { setBusy(false); }
        } else if (select) openChat(select.dataset.chatId);
    });
    search.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer=setTimeout(refreshList,200); });
    conversation.addEventListener('click', async e => {
        const button = e.target.closest('button[id^="message-"]'); if (!button || busy || readingAttachment) return;
        const match = button.id.match(/^message-(copy|regenerate|thumbs-up|thumbs-down)-(\d+)$/);
        if (!match) return;
        const [, action, id] = match;
        try {
            if (action === 'copy') {
                const target = $('message-assistant-content-'+id);
                const text = target.innerText || target.textContent;
                await navigator.clipboard.writeText(text); status('chat-status','Response copied.');
            } else if (action === 'regenerate') {
                setBusy(true); const loading = pending();
                try { const data = await request('/api/messages/'+id+'/regenerate/',{method:'POST'}); loading.remove(); inner().insertAdjacentHTML('beforeend',data.html); await refreshList(); scroll(); }
                finally { loading.remove(); setBusy(false); }
            } else {
                const value = button.getAttribute('aria-pressed') === 'true' ? '' : action === 'thumbs-up' ? 'up' : 'down';
                const buttons = [$('message-thumbs-up-'+id), $('message-thumbs-down-'+id)];
                buttons.forEach(b => b.disabled = true);
                try { const data = await request('/api/messages/'+id+'/feedback/',{method:'POST',body:{feedback:value}});
                    buttons[0].setAttribute('aria-pressed',String(data.feedback==='up'));
                    buttons[1].setAttribute('aria-pressed',String(data.feedback==='down'));
                } finally { buttons.forEach(b => b.disabled = false); }
            }
        } catch(err) { status('chat-status',err.message); }
    });
    $('chat-attachment-button').addEventListener('click', () => $('chat-file-input').click());
    $('chat-file-input').addEventListener('change', async e => {
        const file=e.target.files[0]; e.target.value=''; if (!file || busy || readingAttachment) return;
        readingAttachment = true; $('chat-attachment-button').disabled = true; syncInput();
        try {
            if (!/\.(txt|csv|md|sql|json)$/i.test(file.name) || file.size>16000) throw new Error('Attach a small UTF-8 text, CSV, Markdown, SQL or JSON file.');
            const content = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
            const attached = input.value + '\n\nAttachment (' + file.name + '):\n' + content;
            if (attached.length>4000 || content.includes('\0')) throw new Error('Attachment and question must fit within 4000 characters.');
            input.value=attached; syncInput(); status('chat-status','Attachment added to the message text. Review before sending.');
        } catch(err) { status('chat-status',err.message); }
        finally { readingAttachment = false; $('chat-attachment-button').disabled = busy; syncInput(); }
    });
    request('/api/health/').then(data => {
        $('chat-model-badge').textContent=data.ai==='preset_demo'?'Preset SQL demo (no AI)':data.database==='connected' && data.ai==='ready'?'Database and AI ready':'Check connections in Settings';
    }).catch(() => {$('chat-model-badge').textContent='Connection status unavailable';});
    syncInput();
    if (/^\d+$/.test(params.get('chat')||'')) openChat(params.get('chat')); else refreshList();
});
