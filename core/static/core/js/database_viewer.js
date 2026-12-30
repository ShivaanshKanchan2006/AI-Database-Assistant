"use strict";
document.addEventListener('DOMContentLoaded', () => {
    const {$, request, status} = App;
    const list=$('table-list'), toolbar=$('table-toolbar'), search=$('database-search-input');
    const filterPanel=$('database-filter-panel'), columnPanel=$('database-column-panel');
    let selected=null, columns=[], dataRows=[], page=1, pages=1, total=0, size=50,
        sort='', direction='asc', filters={}, hidden=new Set(), selectedRows=new Set(),
        widths=new Map(), controller, revision=0, searchTimer, loading=false, loaded=false;
    const url=()=>'/api/database/tables/'+encodeURIComponent(selected)+'/';
    const params=()=>new URLSearchParams({page:String(page),page_size:String(size),search:search.value,
        sort,direction,filters:JSON.stringify(filters)});
    function enable(value) {
        toolbar.querySelectorAll('button,input').forEach(b=>b.disabled=!value);
        $('database-filter-button').disabled=!value||loading||!loaded;
        $('column-selector').disabled=!value||loading||!loaded;
        $('rows-per-page').disabled=!value;
        $('previous-page').disabled=!value||loading||page<=1;
        $('next-page').disabled=!value||loading||page>=pages;
        $('database-export-button').disabled=!value||loading||!loaded;
    }
    function indicators(connected, text) {
        const badge=$('database-connection-status');
        badge.classList.toggle('badge-success',connected); badge.classList.toggle('badge-accent',!connected);
        badge.textContent=text;
    }
    function emptyTable(text) {
        const wrap=$('table-wrapper'); wrap.replaceChildren();
        const div=document.createElement('div'); div.className='empty-state';
        const p=document.createElement('p'); p.className='empty-state-title'; p.textContent=text;
        div.append(p); wrap.append(div);
    }
    function showLoadError(message, retry) {
        const node=$('database-error-template').content.cloneNode(true);
        const description=node.querySelector('.error-card-description');
        description.textContent=message;
        node.querySelector('button')?.addEventListener('click',retry);
        $('table-wrapper').replaceChildren(node);
    }
    function updateSummary() {
        $('database-row-total').textContent=total.toLocaleString()+' total rows';
        $('pagination-summary').textContent='Showing '+(total ? (page-1)*size+1 : 0)+'–'+Math.min(page*size,total)+' of '+total.toLocaleString()+' rows';
        $('page-number').textContent=page+' / '+pages;
        $('previous-page').disabled=loading||page<=1; $('next-page').disabled=loading||page>=pages;
    }
    function applyColumns() {
        $('table-wrapper').querySelectorAll('[data-column]').forEach(el=>{
            el.hidden=hidden.has(el.dataset.column);
            if(el.tagName==='TH' && widths.has(el.dataset.column)) el.style.width=el.style.minWidth=widths.get(el.dataset.column)+'px';
        });
        $('table-wrapper').querySelectorAll('th[data-column]').forEach(th=>th.setAttribute('aria-sort', th.dataset.column===sort?(direction==='asc'?'ascending':'descending'):'none'));
    }
    function updateSelection() {
        const checks=[...$('table-wrapper').querySelectorAll('.row-select-checkbox')];
        const all=$('select-all-rows');
        if(all){all.checked=checks.length>0&&checks.every(c=>c.checked);all.indeterminate=checks.some(c=>c.checked)&&!all.checked;}
        $('database-export-button').title=selectedRows.size?'Export selected visible rows':'Export all filtered rows';
    }
    async function load() {
        if(!selected)return;
        clearTimeout(searchTimer); controller?.abort(); controller=new AbortController(); const current=++revision;
        loading=true; loaded=false; selectedRows.clear(); enable(true);
        $('table-wrapper').querySelectorAll('input[type=checkbox]').forEach(box=>box.disabled=true);
        filterPanel.hidden=true; columnPanel.hidden=true; $('column-selector').setAttribute('aria-expanded','false');
        $('table-wrapper').classList.add('is-loading'); status('database-status','Loading table…');
        try {
            const data=await request(url()+'rows/?'+params(),{signal:controller.signal});
            if(current!==revision)return;
            pages=data.total_pages; total=data.total_rows;
            if(page>pages){ page=pages; return load(); }
            columns=data.table.columns; dataRows=data.rows; loaded=true;
            // The fragment is rendered by our same-origin Django template with autoescaping enabled.
            $('table-wrapper').outerHTML=data.html;
            applyColumns(); updateSelection(); indicators(true,'Connected');
            const item=[...list.querySelectorAll('.table-list-item')].find(el=>el.dataset.tableName===selected);
            if(item&&!search.value&&!Object.keys(filters).length)item.querySelector('.table-list-item-count').textContent=total.toLocaleString();
            status('database-status',''); updateSummary();
        }catch(err){
            if(err.name==='AbortError'||current!==revision)return;
            loaded=false; dataRows=[]; columns=[]; indicators(false,'Unavailable'); showLoadError(err.message,load); total=0;pages=1;page=1;
            status('database-status','');updateSummary();
        }finally{
            if(current===revision){loading=false;$('table-wrapper').classList.remove('is-loading');enable(true);}
        }
    }
    function select(name){
        clearTimeout(searchTimer); selected=name; loaded=false; page=1;pages=1;total=0;sort='';direction='asc';filters={};hidden.clear();widths.clear();columns=[];dataRows=[];
        search.value='';filterPanel.hidden=true;columnPanel.hidden=true;
        $('database-selected-table-name').textContent=name;search.placeholder='Search '+name;
        list.querySelectorAll('.table-list-item').forEach(el=>{const active=el.dataset.tableName===name;el.classList.toggle('is-selected',active);el.setAttribute('aria-current',String(active));});
        const href=new URL(location.href);href.searchParams.set('table',name);history.replaceState(null,'',href);
        $('table-wrapper').replaceChildren($('database-loading-template').content.cloneNode(true));updateSummary();enable(true);load();
    }
    async function listTables(){
        try{
            const data=await request('/api/database/tables/');
            list.replaceChildren();list.hidden=false;$('no-permissions-empty-state').hidden=!!data.tables.length;
            for(const table of data.tables){
                const node=$('table-item-template').content.cloneNode(true),button=node.querySelector('button');
                button.dataset.tableName=table.name;node.querySelector('.table-list-item-name').textContent=table.name;list.append(node);
            }
            if(data.tables.length){
                const name=new URLSearchParams(location.search).get('table');
                select(data.tables.find(t=>t.name===name)?.name||data.tables[0].name);
            }else{indicators(false,'No authorized tables');emptyTable('No authorized tables');status('database-status','Contact an administrator to obtain table access.');}
        }catch(err){indicators(false,'Unavailable');$('no-permissions-empty-state').hidden=true;status('database-status','');showLoadError(err.message,listTables);}
    }
    list.addEventListener('click',e=>{const button=e.target.closest('[data-table-name]');if(button)select(button.dataset.tableName);});
    search.addEventListener('input',()=>{clearTimeout(searchTimer);controller?.abort();revision++;loaded=false;selectedRows.clear();enable(true);searchTimer=setTimeout(()=>{page=1;load();},250);});
    $('database-refresh-button').addEventListener('click',load);
    $('rows-per-page').addEventListener('change',e=>{size=Number(e.target.value);page=1;load();});
    $('previous-page').addEventListener('click',()=>{if(page>1){page--;load();}});
    $('next-page').addEventListener('click',()=>{if(page<pages){page++;load();}});
    function field(label,value=''){
        const row=document.createElement('label'); row.className='app-field';
        const name=document.createElement('span');name.textContent=label;
        const input=document.createElement('input');input.type='search';input.maxLength=200;input.value=value;
        row.append(name,input);return [row,input];
    }
    function action(label,fn){
        const b=document.createElement('button');b.type='button';b.className='btn btn-secondary';b.textContent=label;b.addEventListener('click',fn);return b;
    }
    function openFilters(focus){
        columnPanel.hidden=true;filterPanel.hidden=false;filterPanel.replaceChildren();
        const form=document.createElement('form');form.className='filter-fields';const fields=new Map();
        for(const col of columns){const [row,input]=field(col.name,Object.hasOwn(filters,col.name)?filters[col.name]:'');fields.set(col.name,input);form.append(row);}
        const apply=document.createElement('button');apply.type='submit';apply.className='btn btn-primary';apply.textContent='Apply filters';
        form.append(apply,action('Clear',()=>{filters={};page=1;filterPanel.hidden=true;load();}),action('Close',()=>{filterPanel.hidden=true;}));
        form.addEventListener('submit',e=>{e.preventDefault();filters=Object.fromEntries([...fields].filter(([,i])=>i.value.trim()).map(([k,i])=>[k,i.value.trim()]));page=1;filterPanel.hidden=true;load();});
        filterPanel.append(form);fields.get(focus)?.focus();
    }
    $('database-filter-button').addEventListener('click',()=>{if(!filterPanel.hidden)filterPanel.hidden=true;else openFilters();});
    $('column-selector').addEventListener('click',()=>{
        columnPanel.hidden=!columnPanel.hidden;filterPanel.hidden=true;$('column-selector').setAttribute('aria-expanded',String(!columnPanel.hidden));
        if(columnPanel.hidden)return;
        columnPanel.replaceChildren();
        for(const col of columns){
            const label=document.createElement('label');label.className='app-field';
            const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=!hidden.has(col.name);
            const text=document.createElement('span');text.textContent=col.name;label.append(checkbox,text);
            checkbox.addEventListener('change',()=>{if(!checkbox.checked&&hidden.size>=columns.length-1){checkbox.checked=true;return;}
                if(checkbox.checked)hidden.delete(col.name);else hidden.add(col.name);applyColumns();});
            columnPanel.append(label);
        }
        columnPanel.append(action('Show all',()=>{hidden.clear();applyColumns();columnPanel.hidden=true;$('column-selector').setAttribute('aria-expanded','false');}));
    });
    $('database-view').addEventListener('click',e=>{
        const button=e.target.closest('[data-action]');if(!button||loading||!loaded)return;
        const col=button.closest('th')?.dataset.column;if(!col)return;
        if(button.dataset.action==='sort'){direction=sort===col&&direction==='asc'?'desc':'asc';sort=col;page=1;load();}
        if(button.dataset.action==='filter')openFilters(col);
    });
    $('database-view').addEventListener('change',e=>{
        if(loading||!loaded)return;
        if(e.target.id==='select-all-rows'){
            $('table-wrapper').querySelectorAll('.row-select-checkbox').forEach((c,i)=>{c.checked=e.target.checked;if(c.checked)selectedRows.add(i);else selectedRows.delete(i);});
        }else if(e.target.classList.contains('row-select-checkbox')){
            const idx=[...$('table-wrapper').querySelectorAll('.row-select-checkbox')].indexOf(e.target);
            if(e.target.checked)selectedRows.add(idx);else selectedRows.delete(idx);
        }else return;
        updateSelection();
    });
    $('database-view').addEventListener('pointerdown',e=>{
        const handle=e.target.closest('[data-action=resize]');if(!handle||loading||!loaded)return;
        e.preventDefault();const th=handle.closest('th'),start=e.clientX,initial=th.getBoundingClientRect().width;
        handle.setPointerCapture(e.pointerId);
        const move=event=>{const width=Math.max(60,Math.min(600,initial+event.clientX-start));widths.set(th.dataset.column,width);th.style.width=width+'px';th.style.minWidth=width+'px';};
        const end=()=>{handle.removeEventListener('pointermove',move);handle.removeEventListener('pointerup',end);handle.removeEventListener('pointercancel',end);};
        handle.addEventListener('pointermove',move);handle.addEventListener('pointerup',end);handle.addEventListener('pointercancel',end);
    });
    function download(blob){
        const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='table-export.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    }
    function csv(value){
        let s=value==null?'':typeof value==='object'?JSON.stringify(value):String(value);
        if(typeof value==='string'&&(/^[\s]*[=+@-]/.test(s)||/^[\t\r\n]/.test(s)))s="'"+s;
        return '"'+s.replaceAll('"','""')+'"';
    }
    $('database-export-button').addEventListener('click',async()=>{
        if(!selected||loading||!loaded)return;
        if(selectedRows.size){
            const indices=columns.map((c,i)=>hidden.has(c.name)?-1:i).filter(i=>i>=0);
            if([...selectedRows].some(r=>indices.some(i=>typeof dataRows[r][i]==='string'&&dataRows[r][i].endsWith('… [truncated]')))){
                status('database-status','Selected values contain truncated previews. Clear selection and export all filtered rows for full values.'); return;
            }
            const lines=[indices.map(i=>csv(columns[i].name)).join(','),...[...selectedRows].sort((a,b)=>a-b).map(r=>indices.map(i=>csv(dataRows[r][i])).join(','))];
            download(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));return;
        }
        try{
            const response=await fetch(url()+'export/?'+params(),{credentials:'same-origin'});
            if(response.status===401||response.redirected){location.assign('/login/?next='+encodeURIComponent(location.pathname+location.search));return;}
            if(!response.ok){const data=await response.json();throw new Error(data.error||'Export failed.');}
            if(!response.headers.get('content-type')?.includes('text/csv'))throw new Error('Export unavailable. Sign in again.');
            download(await response.blob());
        }catch(err){status('database-status',err.message);}
    });
    enable(false);emptyTable('Select an authorized table');listTables();
});
