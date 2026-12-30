const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const {JSDOM}=require('jsdom');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'aidb-dom-'));
let fixtures;
before(()=>{
    execFileSync(process.env.PYTHON||'python',['tests/render_frontend_fixtures.py',dir]);
    fixtures=JSON.parse(fs.readFileSync(path.join(dir,'data.json'),'utf8'));
});
after(()=>fs.rmSync(dir,{recursive:true,force:true}));
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function setup(page,handler,search=''){
    const dom=new JSDOM(fs.readFileSync(path.join(dir,page+'.html'),'utf8'),{url:'http://localhost/'+page+'/'+search,runScripts:'outside-only'});
    const w=dom.window, calls=[], issues=[];
    w.addEventListener('error',e=>issues.push(e.error||e.message));
    w.confirm=()=>true;w.navigator.clipboard={writeText:async()=>{}};
    w.URL.createObjectURL=()=> 'blob:mock';w.URL.revokeObjectURL=()=>{};
    w.HTMLAnchorElement.prototype.click=function(){};
    w.fetch=async(url,opts={})=>{
        calls.push({url,opts});
        const data=handler(url,opts);
        return {ok:true,status:200,redirected:false,headers:{get:()=> 'application/json'},json:async()=>data};
    };
    const asset=name=>fs.readFileSync('core/static/core/js/'+name+'.js','utf8');
    w.eval(asset('api'));w.eval(asset(page==='database_viewer'?'database_viewer':page));
    const $=id=>w.document.getElementById(id);
    return {w,$,calls,issues,dom};
}
test('chat interaction: input, submit, history, feedback, regeneration, new and delete',async()=>{
    let chats=[];
    const response={chat:{id:1,title:'List customers',updated_at:'Today'},html:fixtures.message_html,query_status:200};
    const {w,$,calls,issues,dom}=setup('chat',(url,opts)=>{
        if(url==='/api/health/')return {database:'connected',ai:'ready'};
        if(url.startsWith('/api/chats/?'))return {chats};
        if(url==='/api/chats/send/'){chats=[response.chat];return response;}
        if(url==='/api/chats/'&&opts.method==='POST'){chats.push({id:3,title:'New conversation',updated_at:'Today'});return {chat:chats[1]};}
        if(url==='/api/chats/1/')return {...response,messages:[]};
        if(url==='/api/chats/3/'&&opts.method==='DELETE'){chats=chats.filter(c=>c.id!==3);return {};}
        if(url.endsWith('/feedback/'))return {feedback:JSON.parse(opts.body).feedback};
        if(url.endsWith('/regenerate/'))return {...response,html:fixtures.message_html.replaceAll('-2','-4')};
        throw new Error(url);
    });
    try{
        await wait(30);
        assert.equal($('chat-send-button').disabled,true);
        $('chat-textarea').value='List customers';
        $('chat-textarea').dispatchEvent(new w.Event('input',{bubbles:true}));
        assert.equal($('chat-send-button').disabled,false);
        $('chat-input-form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
        await wait(50);
        assert.equal($('active-chat-title').textContent,'List customers');
        assert.equal($('chat-textarea').value,'');
        assert.ok($('database-result-card-2'));
        assert.equal($('database-result-card-2').querySelector('img'),null);
        $('message-thumbs-up-2').click();await wait(20);
        assert.equal($('message-thumbs-up-2').getAttribute('aria-pressed'),'true');
        $('message-regenerate-2').click();await wait(30);
        assert.ok($('message-assistant-4'));
        $('new-chat-button').click();await wait(30);
        assert.equal($('active-chat-title').textContent,'New conversation');
        w.document.querySelector('[data-delete-id="3"]').click();await wait(30);
        assert.ok(calls.some(c=>c.opts.method==='DELETE'));
        w.document.querySelector('[data-chat-id="1"]').click();await wait(30);
        assert.equal($('active-chat-title').textContent,'List customers');
        assert.deepEqual(issues,[]);
    }finally{dom.window.close();}
});
test('database interaction: selecting, pagination, sorting, filtering, hiding and selecting columns/rows',async()=>{
    const {w,$,calls,issues,dom}=setup('database_viewer',(url)=>{
        if(url==='/api/database/tables/')return {tables:[{name:'customers'}]};
        if(url.includes('/rows/')){const q=new URL(url,'http://localhost').searchParams;return {...fixtures,total_rows:51,total_pages:2,page:Number(q.get('page'))};}
        throw Error(url);
    });
    try{
        await wait(40);
        assert.equal($('database-selected-table-name').textContent,'customers');
        assert.ok($('database-table-main'));assert.equal($('database-table-main').querySelector('img'),null);
        $('next-page').click();await wait(20);assert.ok($('page-number').textContent.startsWith('2'));
        $('previous-page').click();await wait(20);
        w.document.querySelector('[data-action="sort"]').click();await wait(30);
        assert.ok(calls.some(c=>c.url.includes('sort=name')));
        $('database-filter-button').click();
        const filter=$('database-filter-panel').querySelector('input');filter.value='Alice';
        $('database-filter-panel').querySelector('form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));await wait(30);
        assert.ok(calls.some(c=>decodeURIComponent(c.url).includes('"name":"Alice"')));
        $('column-selector').click();const checkbox=$('database-column-panel').querySelector('input');checkbox.click();
        assert.equal(w.document.querySelector('th[data-column="name"]').hidden,true);
        $('select-all-rows').click();assert.ok([...w.document.querySelectorAll('.row-select-checkbox')].every(c=>c.checked));
        assert.deepEqual(issues,[]);
    }finally{dom.window.close();}
});
test('settings health and menu controls',async()=>{
    const {w,$,issues,dom}=setup('settings',()=>({database:'connected',ai:'ready'}));
    try{await wait(30);assert.equal($('settings-db-status').textContent,'Connected');$('nav-profile').click();assert.equal($('nav-menu-dropdown').hidden,false);w.document.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape'}));assert.equal($('nav-menu-dropdown').hidden,true);assert.deepEqual(issues,[]);}
    finally{dom.window.close();}
});
test('retry after table failure disables stale export and filter controls',async()=>{
    let fail=false;
    const {w,$,issues,dom}=setup('database_viewer',url=>{
        if(url==='/api/database/tables/')return {tables:[{name:'customers'}]};
        if(url.includes('/rows/')){
            if(fail)throw Error('Connection lost');
            return {...fixtures,total_rows:1,total_pages:1,page:1};
        }
        throw Error(url);
    });
    try{
        await wait(40);
        assert.equal($('database-export-button').disabled,false);
        fail=true;$('database-refresh-button').click();await wait(30);
        assert.equal($('database-export-button').disabled,true);
        assert.equal($('database-filter-button').disabled,true);
        assert.equal($('column-selector').disabled,true);
        assert.equal($('database-refresh-button').disabled,false);
        fail=false;$('database-refresh-button').click();await wait(30);
        assert.equal($('database-export-button').disabled,false);
        assert.deepEqual(issues,[]);
    }finally{dom.window.close();}
});
test('compact sidebar opens, closes on Escape and synchronizes accessibility state',async()=>{
    const {w,$,issues,dom}=setup('settings',()=>({database:'connected',ai:'ready'}));
    try{
        await wait(30);
        $('sidebar-toggle').click();
        assert.equal($('sidebar-toggle').getAttribute('aria-expanded'),'true');
        assert.equal($('sidebar-backdrop').hidden,false);
        assert.ok($('app-body').classList.contains('sidebar-open'));
        w.document.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape'}));
        assert.equal($('sidebar-backdrop').hidden,true);
        assert.equal($('sidebar-toggle').getAttribute('aria-expanded'),'false');
        assert.deepEqual(issues,[]);
    }finally{dom.window.close();}
});
