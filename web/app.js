"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const paths = {
  focus:'M4 8V4h4m8 0h4v4m0 8v4h-4M8 20H4v-4M8 8h8v8H8z',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  sliders:'M4 7h6m4 0h6M4 17h10m4 0h2M10 4v6m4 4v6',
  shield:'M12 3 4 6v6c0 5 8 9 8 9s8-4 8-9V6zM8 12l3 3 5-6',
  help:'M9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
  folder:'M3 7V5h7l2 2h9v12H3zM3 10h18',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
  search:'M10 17a7 7 0 1 1 0-14 7 7 0 0 1 0 14m5-2 6 6',
  refresh:'M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 13-3l2 3M4 16l2 3a8 8 0 0 0 13-3',
  keyboard:'M3 6h18v12H3zM6 9h.01M9 9h.01M12 9h.01M15 9h.01M18 9h.01M6 12h.01M9 12h.01M12 12h.01M15 12h.01M18 12h.01M8 15h8',
  image:'M3 3h18v18H3zM3 17l6-6 4 4 3-3 5 5M15 7h.01',
  cursor:'M5 3v17l5-5 4 6 3-2-4-6 7-1z',
  rectangle:'M4 4h16v16H4zM3 3h2v2H3zM19 19h2v2h-2z',
  polygon:'m5 4 15 3-3 13L3 15zM4 3h2v2H4zM19 6h2v2h-2zM16 19h2v2h-2zM2 14h2v2H2z',
  point:'M12 3v5m0 8v5M3 12h5m8 0h5M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  hand:'M8 13V5a2 2 0 0 1 4 0v7-9a2 2 0 0 1 4 0v9-6a2 2 0 0 1 4 0v8c0 5-3 8-7 8-3 0-5-2-7-5l-3-4a2 2 0 0 1 3-3l2 3',
  undo:'M9 5 3 11l6 5M3 11h11a6 6 0 0 1 6 6v2',
  redo:'m15 5 6 6-6 5m6-5H10a6 6 0 0 0-6 6v2',
  eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  expand:'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5',
  plus:'M12 5v14M5 12h14',
  trash:'M3 6h18M5 6l1 15h12l1-15M9 6V3h6v3M10 10v7m4-7v7',
  check:'m5 12 4 4L19 6',
  'check-circle':'m8 12 3 3 5-6M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
  tag:'M3 3h8l10 10-8 8L3 11zM7 7h.01',
  arrows:'M3 7h17m-5-5 5 5-5 5M21 17H4m5-5-5 5 5 5',
  close:'m6 6 12 12M6 18 18 6',
};
function icon(name) { return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name] || paths.image}"/></svg>`; }
function paintIcons(root=document) { root.querySelectorAll('[data-icon]').forEach(el => el.innerHTML=icon(el.dataset.icon)); }
paintIcons();
const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clone = x => structuredClone(x);
const state = {project:null, projects:[], record:null, doc:null, img:null, selected:-1, label:'目标', custom:[],
  filter:'all', query:'', tool:'select', dirty:false, change:0, history:[], future:[], draft:[], hover:null,
  scale:1, ox:0, oy:0, hidden:false, drag:null, space:false, quality:null, view:'workbench', busy:false, saving:null};
const palette = ['#72a15b','#c99955','#6f9da6','#b58291','#9c91ba','#77a795','#c58d6b'];
const labels = () => [...new Set([...(state.project?.images.flatMap(r=>Object.keys(r.labels))||[]), ...state.custom, ...(state.doc?.shapes.map(s=>s.label)||[])])].sort((a,b)=>a.localeCompare(b,'zh-CN'));
const color = label => palette[Math.max(0, labels().indexOf(label)) % palette.length];
const imageURL = (r, p=state.project) => `/api/image?project=${p.id}&image=${r.id}`;
const statusText = s => ({pending:'待标注',annotated:'待复核',reviewed:'已复核'}[s]);
let toastTimer;
function toast(message,error=false) { const el=$('#toast');el.textContent=message;el.classList.toggle('error',error);el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,error?7000:3500); }
async function api(path,body) {
  const res=await fetch('/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json(); if(!res.ok) throw Error(data.error || '请求失败'); return data;
}
function run(fn) { return async (...args) => { try { await fn(...args); } catch(e) { toast(e.message,true); } }; }
function on(selector,event,fn) { $(selector).addEventListener(event,run(fn)); }
function requireProject() { if(!state.project?.images.length) { toast('请先导入包含图片的数据集');return false; }return true; }
function modal(title,content,actions='',eyebrow='WORKSPACE') {
  $('#modal-title').textContent=title;$('#modal-content').innerHTML=content;$('#modal-actions').innerHTML=actions;$('#modal-eyebrow').textContent=eyebrow;paintIcons($('#modal'));if(!$('#modal').open) $('#modal').showModal();
}
$('#modal-form').addEventListener('submit',e=>e.preventDefault());
on('#modal-close','click',()=>{if(!state.busy)$('#modal').close();});
$('#modal').addEventListener('cancel',e=>{if(state.busy)e.preventDefault();});
function savingUI(message) { $('#save-status').textContent=message;$('#save-dot').classList.toggle('dirty',state.dirty);$('#dirty-indicator').textContent=state.dirty?'●':''; }
function markDirty() { state.dirty=true;state.change++;savingUI('有未保存的修改');state.quality=null;renderObjects();draw(); }
function checkpoint() { state.history.push(clone(state.doc.shapes));if(state.history.length>80)state.history.shift();state.future=[]; }
function undo(redo=false) {
  if(!state.doc)return;const from=redo?state.future:state.history,to=redo?state.history:state.future;if(!from.length)return;
  to.push(clone(state.doc.shapes));state.doc.shapes=from.pop();state.selected=-1;state.draft=[];markDirty();renderLabels();
}
function updateProject(meta) {
  state.project=meta;state.projects=state.projects.map(p=>p.id===meta.id?meta:p);
  state.custom=meta.custom_labels||state.custom;
  $('#project-name').textContent=meta.name;$('#total-count').textContent=meta.images.length;
  const reviewed=meta.images.filter(r=>r.status==='reviewed').length;
  $('#progress-text').textContent=`${reviewed} / ${meta.images.length} 已复核`;$('#progress-fill').style.width=`${reviewed/Math.max(1,meta.images.length)*100}%`;
  if(state.record)state.record=meta.images.find(r=>r.id===state.record.id)||state.record;
  renderImageList();renderLabels();renderRenameOptions();
}
function renderImageList() {
  const records=state.project?.images||[];const filtered=records.filter(r=>(state.filter==='all'||r.status===state.filter)&&(!state.query||`${r.name} ${r.path} ${Object.keys(r.labels).join(' ')}`.toLowerCase().includes(state.query)));
  $('#image-list').innerHTML=filtered.length?filtered.map(r=>`<button class="image-row ${r.id===state.record?.id?'active':''}" data-id="${r.id}" title="${esc(r.path)}"><img class="thumbnail" loading="lazy" src="${imageURL(r)}" alt=""><span class="image-info"><strong>${esc(r.name)}</strong><span class="row-details"><span class="state-pill ${r.status}"><i></i>${statusText(r.status)}</span><span>${r.count} 个对象</span></span></span><span class="row-index">${String(records.indexOf(r)+1).padStart(2,'0')}</span></button>`).join(''):`<div class="loading-text">${records.length?'没有符合条件的图片':'你的图像会出现在这里'}</div>`;
  $$('#image-list .image-row').forEach(el=>el.onclick=run(()=>selectImage(el.dataset.id)));
}
function renderLabels() {
  const items=labels();if(!items.length)items.push('目标');if(!items.includes(state.label))state.label=items[0];
  $('#labels').innerHTML=items.map((label,i)=>`<button class="label-row ${label===state.label?'active':''}" data-label="${esc(label)}"><span class="color-square" style="--color:${color(label)}"></span><span class="label-name">${esc(label)}</span>${i<9?`<kbd>${i+1}</kbd>`:''}</button>`).join('');
  $$('#labels .label-row').forEach(el=>el.onclick=()=>{state.label=el.dataset.label;renderLabels();});
  const select=$('#object-label');select.innerHTML=items.map(label=>`<option value="${esc(label)}">${esc(label)}</option>`).join('');
  if(state.doc?.shapes[state.selected])select.value=state.doc.shapes[state.selected].label;
}
function renderObjects() {
  const shapes=state.doc?.shapes||[];$('#shape-count').textContent=`${shapes.length} 个对象`;$('#object-total').textContent=shapes.length;
  $('#objects').innerHTML=shapes.length?shapes.map((s,i)=>`<button class="object-row ${state.selected===i?'active':''}" data-index="${i}" style="--color:${color(s.label)}"><span data-icon="${{rectangle:'rectangle',polygon:'polygon',point:'point'}[s.shape_type]||'focus'}"></span><span class="obj-label">${esc(s.label)}</span><span class="obj-number">${String(i+1).padStart(2,'0')}</span></button>`).join(''):'<div class="object-empty">还没有标注对象<br>选择一种工具开始绘制</div>';
  paintIcons($('#objects'));$$('#objects button').forEach(el=>el.onclick=()=>{state.selected=Number(el.dataset.index);setTool('select');renderObjects();renderLabels();draw();});
  $('#object-properties').hidden=!shapes[state.selected];$('#undo').disabled=!state.history.length;$('#redo').disabled=!state.future.length;$('#review').disabled=!state.doc;
  if(shapes[state.selected])$('#object-label').value=shapes[state.selected].label;
}
async function save(reviewed=false) {
  if(state.saving)await state.saving;
  if(!state.doc)return;
  if(!state.dirty&&!reviewed)return;
  const project=state.project.id,image=state.record.id,change=state.change,document=clone(state.doc);
  savingUI('正在保存…');$('#save').disabled=true;$('#review').disabled=true;
  state.saving=api('save',{project,image,document,revision:state.record.revision,reviewed}).then(meta=>{
    if(state.project.id===project){updateProject(meta);if(state.record.id===image){state.dirty=state.change!==change;savingUI(state.dirty?'有未保存的修改':'已保存至本机 · 修改前已自动备份');}}
  }).catch(e=>{savingUI('保存失败 · 修改仍留在当前页面');throw e;}).finally(()=>{state.saving=null;$('#save').disabled=false;$('#review').disabled=!state.doc;});
  return state.saving;
}
async function loadProject(meta) {
  if(state.draft.length)throw Error('请先按 Enter 完成多边形，或按 Esc 取消');
  await save();state.project=meta;state.record=null;state.doc=null;state.img=null;state.custom=[];state.quality=null;state.filter='all';state.query='';$('#search').value='';
  $$('#image-filters button').forEach(b=>b.classList.toggle('active',b.dataset.filter==='all'));
  updateProject(meta);await switchView('workbench');
  if(meta.images.length)await selectImage(meta.images[0].id);
  else{$('#empty-state').hidden=false;$('#file-name').textContent='尚未选择图像';$('#image-counter').textContent='开始你的第一个项目';$('#dimensions').textContent='—';renderObjects();draw();}
}
async function selectImage(id) {
  if(state.busy||state.record?.id===id)return;
  if(state.draft.length)throw Error('请先按 Enter 完成多边形，或按 Esc 取消');
  state.busy=true;
  try{
    await save();
    const data=await api(`annotation?project=${state.project.id}&image=${id}`);
    const img=new Image();img.src=imageURL(data.record);await img.decode();
    state.record=data.record;state.doc=data.document;state.img=img;state.dirty=false;state.selected=-1;state.draft=[];state.history=[];state.future=[];state.drag=null;
    $('#empty-state').hidden=true;$('#file-name').textContent=state.record.name;$('#dimensions').textContent=`${state.record.width} × ${state.record.height}`;
    $('#image-counter').textContent=`第 ${state.project.images.findIndex(r=>r.id===id)+1} / ${state.project.images.length} 张`;
    $('#review-tip').textContent=state.record.issue?'导入提示：'+state.record.issue+'。核对后完成复核可消除此提示。':'空图也可复核，作为负样本保留';
    savingUI('已载入 · Ctrl S 保存修改');renderImageList();renderLabels();renderObjects();renderRenameOptions();fit();setTool(state.tool);
    $('#image-list .active')?.scrollIntoView({block:'nearest'});
  } finally{state.busy=false;}
}
async function nextImage(delta=1) {
  if(!state.record)return;const index=state.project.images.findIndex(r=>r.id===state.record.id),next=state.project.images[index+delta];if(next)await selectImage(next.id);else toast(delta>0?'已经是最后一张图片':'已经是第一张图片');
}
async function review() {
  if(!state.doc||state.busy)return;
  if(state.draft.length){toast('请先按 Enter 完成多边形，或按 Esc 取消');return;}
  await save(true);toast('已完成复核');await nextImage();
}
async function switchView(view) {
  if(state.busy)return;
  if(view!=='workbench'&&state.draft.length)throw Error('请先按 Enter 完成多边形，或按 Esc 取消');
  if(view!=='workbench'){await save();state.draft=[];}
  state.view=view;$$('.view').forEach(el=>el.classList.toggle('active',el.id==='view-'+view));$$('.nav').forEach(el=>el.classList.toggle('active',el.dataset.view===view));
  if(view==='dataset')await renderDatasets();
  if(view==='tools')renderRenameOptions();
  if(view==='quality')await renderQuality();
  if(view==='workbench')requestAnimationFrame(resizeCanvas);
}
$$('.nav').forEach(el=>el.onclick=run(()=>switchView(el.dataset.view)));
function stat(label,value,unit='') {return `<div class="stat-card"><span>${label}</span><strong>${value}<small>${unit}</small></strong></div>`;}
async function renderDatasets() {
  state.projects=await api('projects');const records=state.projects.flatMap(p=>p.images);
  $('#dataset-stats').innerHTML=stat('数据集',state.projects.length,'个')+stat('图像总数',records.length,'张')+stat('标注对象',records.reduce((n,r)=>n+r.count,0),'个')+stat('已完成复核',records.filter(r=>r.status==='reviewed').length,'张');
  $('#project-list').innerHTML=state.projects.map(p=>{const reviewed=p.images.filter(r=>r.status==='reviewed').length;return `<article class="project-card"><button class="project-open" data-id="${p.id}" aria-label="打开数据集 ${esc(p.name)}"><div class="project-cover">${p.images.length?p.images.slice(0,3).map(r=>`<img loading="lazy" src="${imageURL(r,p)}" alt="">`).join(''):'<span data-icon="folder"></span>'}</div><div class="project-detail"><h3>${esc(p.name)}</h3><p>${p.images.length} 张图像 · ${reviewed} 张已复核 · ${p.created.slice(0,10)}</p><div class="progress-track"><i style="width:${reviewed/Math.max(1,p.images.length)*100}%"></i></div></div></button><div class="project-card-actions"><span>${p.id===state.project?.id?'当前数据集':'本地数据集'}</span><button class="text-button project-delete" data-id="${p.id}" aria-label="删除数据集 ${esc(p.name)}"><span data-icon="trash"></span>删除</button></div></article>`;}).join('')||'<div class="loading-text">还没有数据集，导入图片开始吧。</div>';
  paintIcons($('#project-list'));$$('.project-open').forEach(el=>el.onclick=run(async()=>loadProject(await api('project?project='+el.dataset.id))));
  $$('.project-delete').forEach(el=>el.onclick=run(()=>confirmDeleteProject(el.dataset.id)));
}

function clearCurrentProject() {
  Object.assign(state,{project:null,record:null,doc:null,img:null,selected:-1,label:'目标',custom:[],filter:'all',query:'',dirty:false,history:[],future:[],draft:[],hover:null,drag:null,space:false,quality:null,scale:1,ox:0,oy:0,hidden:false});
  $('#project-name').textContent='图像标注工作台';$('#total-count').textContent='0';$('#progress-text').textContent='0 / 0 已复核';$('#progress-fill').style.width='0%';
  $('#search').value='';$('#file-name').textContent='尚未选择图像';$('#image-counter').textContent='开始你的第一个项目';$('#dimensions').textContent='—';
  $('#review-tip').textContent='空图也可复核，作为负样本保留';$('#coordinates').textContent='X — · Y —';$('#empty-state').hidden=false;
  $('#toggle-shapes').classList.remove('active');$$('#image-filters button').forEach(b=>b.classList.toggle('active',b.dataset.filter==='all'));
  $('#quality-stats').innerHTML='';$('#quality-results').innerHTML='<div class="table-empty">选择数据集后开始检查</div>';$('#import-warnings').textContent='';
  renderImageList();renderLabels();renderObjects();renderRenameOptions();setTool('select');savingUI('就绪 · 文件仅保存在本机');draw();
}

async function confirmDeleteProject(id) {
  if(state.busy)return;
  const project=state.projects.find(p=>p.id===id);if(!project)return;
  if(state.project?.id===id){
    if(state.draft.length)throw Error('请先完成或取消当前多边形');
    await save();
  }
  modal('删除这个数据集？',`<p class="modal-copy">即将移入回收站：</p><div class="delete-project-summary"><strong>${esc(project.name)}</strong><span>${project.images.length} 张图片 · ${project.images.reduce((n,r)=>n+r.count,0)} 个标注对象</span></div><p class="modal-notice">删除后将从数据集列表移除，可随时在“回收站”恢复。导入前的源文件不受影响。</p>`, '<button type="button" class="button" id="delete-project-cancel">取消</button><button type="button" class="button danger" id="delete-project-confirm"><span data-icon="trash"></span>移入回收站</button>', 'MANAGE DATASET');
  on('#delete-project-cancel','click',()=>$('#modal').close());
  on('#delete-project-confirm','click',async()=>{
    if(state.busy)return;
    state.busy=true;$('#delete-project-confirm').disabled=true;$('#modal-close').disabled=true;$('#delete-project-cancel').disabled=true;
    try{
      await api('projects/delete',{project:id});
      if(state.project?.id===id)clearCurrentProject();
      $('#modal').close();await renderDatasets();toast('数据集已移入回收站，可随时恢复');
    }finally{state.busy=false;$('#modal-close').disabled=false;$('#delete-project-confirm').disabled=false;$('#delete-project-cancel').disabled=false;}
  });
}

async function openTrash() {
  if(state.busy)return;
  const projects=await api('trash');
  modal('数据集回收站',`<p class="modal-copy">可恢复图片、标注、备份和复核状态；彻底删除会释放应用内的文件占用，且无法恢复。</p><div class="trash-list">${projects.length?projects.map(p=>`<div class="trash-row"><div><strong>${esc(p.name)}</strong><span>${p.images.length} 张图片 · 删除于 ${esc(p.deleted_at.replace('T',' '))}</span></div><div class="trash-row-actions"><button type="button" class="button trash-restore" data-id="${p.id}" aria-label="恢复数据集 ${esc(p.name)}">恢复</button><button type="button" class="button danger trash-purge" data-id="${p.id}" aria-label="彻底删除数据集 ${esc(p.name)}">彻底删除</button></div></div>`).join(''):'<div class="table-empty">回收站是空的</div>'}</div>`, '', 'RECYCLE BIN');
  $$('.trash-restore').forEach(button=>button.onclick=run(async()=>{
    if(state.busy)return;state.busy=true;button.disabled=true;$('#modal-close').disabled=true;
    try{await api('projects/restore',{project:button.dataset.id});await renderDatasets();state.busy=false;await openTrash();toast('数据集已恢复');}
    finally{state.busy=false;button.disabled=false;$('#modal-close').disabled=false;}
  }));
  $$('.trash-purge').forEach(button=>button.onclick=run(()=>confirmPurgeProject(projects.find(p=>p.id===button.dataset.id))));
}

function confirmPurgeProject(project) {
  if(state.busy||!project)return;
  modal('彻底删除这个数据集？',`<p class="modal-copy">即将永久删除以下数据集在应用中保存的全部文件：</p><div class="delete-project-summary"><strong>${esc(project.name)}</strong><span>${project.images.length} 张图片 · ${project.images.reduce((n,r)=>n+r.count,0)} 个标注对象</span></div><p class="purge-warning">图片副本、标注、历史备份和项目记录都会从磁盘删除，操作无法撤销，回收站也无法恢复。</p><p class="modal-copy">导入前的源文件不受影响。</p>`, '<button type="button" class="button" id="purge-cancel">取消</button><button type="button" class="button danger" id="purge-confirm"><span data-icon="trash"></span>确认彻底删除</button>', 'PERMANENT DELETE');
  on('#purge-cancel','click',openTrash);
  on('#purge-confirm','click',async()=>{
    if(state.busy)return;
    state.busy=true;$('#purge-confirm').disabled=true;$('#purge-cancel').disabled=true;$('#modal-close').disabled=true;
    try{
      await api('projects/purge',{project:project.id,confirmed:true});
      if(state.project?.id===project.id)clearCurrentProject();
      await renderDatasets();state.busy=false;await openTrash();toast('数据集已彻底删除，磁盘文件已移除');
    }finally{state.busy=false;$('#modal-close').disabled=false;const confirm=$('#purge-confirm'),cancel=$('#purge-cancel');if(confirm)confirm.disabled=false;if(cancel)cancel.disabled=false;}
  });
}
on('#open-trash','click',openTrash);
function renderRenameOptions() {
  const previous=$('#rename-old').value;$('#rename-old').innerHTML=labels().map(l=>`<option>${esc(l)}</option>`).join('');if(labels().includes(previous))$('#rename-old').value=previous;$('#rename-result').hidden=true;
}
async function previewRename() {
  if(!requireProject())return;await save();const old=$('#rename-old').value,newName=$('#rename-new').value.trim();
  const report=await api('rename',{project:state.project.id,old,new:newName,preview:true});
  const el=$('#rename-result');el.hidden=false;el.innerHTML=`将修改 <strong>${report.files}</strong> 张图片中的 <strong>${report.shapes}</strong> 个标注。<br>“${esc(old)}” → “${esc(newName)}”<br>工作副本会自动备份，受影响图片将重新等待复核。${report.files?'<button class="button primary full" id="rename-apply">确认并执行修改</button>':''}`;
  if(report.files)on('#rename-apply','click',async()=>{
    $('#rename-apply').disabled=true;try{const result=await api('rename',{project:state.project.id,old,new:newName});const id=state.record?.id;state.custom=state.custom.filter(l=>l!==old);state.label=newName;updateProject(result.project);state.record=null;if(id)await selectImage(id);state.quality=null;$('#rename-new').value='';toast(`已修改 ${result.files} 张图片，备份已保留`);}finally{const b=$('#rename-apply');if(b)b.disabled=false;}
  });
}
async function renderQuality(force=false) {
  if(!requireProject())return;
  $('#quality-results').innerHTML='<div class="table-empty">正在核对标注与图像文件…</div>';
  if(force||!state.quality)state.quality=await api('quality?project='+state.project.id);
  const {issues,warnings}=state.quality;
  $('#quality-stats').innerHTML=stat('已检查图片',state.project.images.length,'张')+stat('需要修正',issues.filter(i=>i.level==='error').length,'项')+stat('待确认',issues.filter(i=>i.level==='warning').length,'项')+stat('同名多实例',issues.filter(i=>i.level==='info').length,'项');
  $('#quality-results').innerHTML=issues.length?issues.map(i=>`<button class="issue-row" data-id="${i.id}"><span class="severity ${i.level}">${{error:'需修正',warning:'待确认',info:'提示'}[i.level]}</span><strong>${esc(i.name)}</strong><span class="message">${esc(i.message)}</span><span>↗</span></button>`).join(''):'<div class="table-empty">✓ 本次自动检查未发现问题。交付前请人工核对类别和边界。</div>';
  $$('.issue-row').forEach(el=>el.onclick=run(async()=>{await switchView('workbench');await selectImage(el.dataset.id);}));
  $('#import-warnings').textContent=warnings.length?'导入提示（原始文件已保留）：\n'+warnings.join('\n'):'';
}
function downloadJSON(data,name) {const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));downloadURL(url,name);setTimeout(()=>URL.revokeObjectURL(url),1000);}
function downloadURL(url,name) {const a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();}
function openImport() {
  if(state.busy)return;
  modal('把图像带进工作台',`<p class="modal-copy">选择图像文件夹，可一起导入已有 LabelMe JSON。同目录优先配对，支持 images / json 分目录。文件将复制到本地工作区。</p><label class="modal-field">数据集名称<input id="import-name" placeholder="例如：手掌图像 · 第一期" maxlength="100"></label><div class="import-zone"><span data-icon="folder"></span><button type="button" class="button primary" id="choose-folder">选择文件夹</button><button type="button" class="text-button" id="choose-files">或选择多个文件</button><p>JPG / PNG / WebP / BMP / GIF + LabelMe JSON<br>每个文件最多 100 MB · 文件夹支持递归导入</p></div>`, '', 'IMPORT YOUR DATA');
  on('#choose-folder','click',()=>{$('#folder-input').value='';$('#folder-input').click();});on('#choose-files','click',()=>{$('#files-input').value='';$('#files-input').click();});
}
async function imageSize(blob) {
  const url=URL.createObjectURL(blob);try{const img=new Image();img.src=url;await img.decode();return {width:img.naturalWidth,height:img.naturalHeight};}finally{URL.revokeObjectURL(url);}
}
async function importFiles(files,defaultName='') {
  if(!files.length)return;
  await save();const allowed=/\.(jpe?g|png|webp|bmp|gif|json)$/i;
  const selected=files.filter(f=>allowed.test(f.name));
  if(!selected.some(f=>!f.name.toLowerCase().endsWith('.json')))throw Error('请选择至少一张支持的图片');
  if(selected.some(f=>f.size>100*1024*1024))throw Error('单个文件不可超过 100 MB');
  const name=$('#import-name')?.value.trim()||defaultName||(files[0].webkitRelativePath?.split('/')[0])||'我的数据集';
  state.busy=true;$('#modal-close').disabled=true;
  modal('正在整理你的数据',`<p class="modal-copy" id="import-status">正在创建本地项目…</p><div class="busy-progress"><i id="import-progress" style="width:0%"></i></div><p class="modal-notice">正在复制图片与标注。完成后可以直接开始标注，原文件保持在原位置。</p>`,'','A NEW BEGINNING');
  try{
    const project=await api('projects',{name}),dimensions={};
    for(let i=0;i<selected.length;i++){
      const file=selected[i],path=file.webkitRelativePath||file.relativePath||file.name;
      $('#import-status').textContent=`${i+1} / ${selected.length} · ${file.name}`;
      if(!file.name.toLowerCase().endsWith('.json')){try{dimensions[path]=await imageSize(file);}catch{dimensions[path]={width:0,height:0};}}
      const res=await fetch(`/api/upload?project=${project.id}&path=${encodeURIComponent(path)}`,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
      if(!res.ok)throw Error((await res.json()).error);
      $('#import-progress').style.width=`${(i+1)/selected.length*95}%`;
    }
    const meta=await api('index',{project:project.id,dimensions});state.busy=false;state.projects.unshift(meta);await loadProject(meta);$('#modal').close();
    toast(`已导入 ${meta.images.length} 张图像${meta.warnings.length?' · 有导入提示，请在质检页查看':''}`);
  }catch(e){$('#modal').close();throw e;}finally{state.busy=false;$('#modal-close').disabled=false;}
}
async function demo() {
  if(state.busy)return;toast('正在读取脚本库中的手掌图片…');const samples=await api('samples');
  if(!samples.length)throw Error('脚本库中未找到示例图片');
  const files=[];for(const s of samples){const res=await fetch(s.url);if(!res.ok)throw Error('示例图片读取失败');files.push(new File([await res.blob()],s.name,{type:'image/jpeg'}));}
  await importFiles(files,'手掌图像 · 体验项目');await api('labels',{project:state.project.id,label:'手掌'});updateProject(await api('labels',{project:state.project.id,label:'指尖'}));state.label='手掌';renderLabels();setTool('rectangle');toast('示例图片已载入，选择“手掌”后拖拽绘制第一个框');
}
async function openExport() {
  if(!requireProject())return;await save();
  modal('为下一步，准备好数据',`<p class="modal-copy">导出将同时打包图片和标注。每张图片独立存放，避免同名覆盖。格式限制和跳过记录会写入 export_report.json。</p><label class="modal-field">导出格式<select id="export-format"><option value="labelme">LabelMe · 原生 JSON（保留全部类型）</option><option value="yolo">YOLO · 仅矩形检测框 TXT</option><option value="studio">Label Studio · 矩形 / 多边形 / 关键点</option></select></label><label class="modal-field">筛选包含指定标签的图片<select id="export-label"><option value="">全部图片（含空标注）</option>${labels().map(l=>`<option value="${esc(l)}">${esc(l)}</option>`).join('')}</select></label><div class="modal-notice" id="export-notice">保持 LabelMe 结构；每个 JSON 与图片位于同一目录。原始自定义字段会保留。</div>`, '<button type="button" class="button" id="export-cancel">取消</button><button type="button" class="button primary" id="export-submit"><span data-icon="download"></span>下载 ZIP</button>', 'READY TO DELIVER');
  on('#export-cancel','click',()=>$('#modal').close());
  on('#export-format','change',()=>{$('#export-notice').textContent={labelme:'保持 LabelMe 结构；每个 JSON 与图片位于同一目录。原始自定义字段会保留。',yolo:'仅转换有效矩形框；多边形、关键点等会跳过并写入报告。类别顺序见 classes.txt。训练前需自行划分 images / labels 与数据集。',studio:'转换矩形、多边形和关键点；其他类型记录为跳过。解压至 Label Studio 本地文件目录，配置 label_config.xml 后导入 tasks.json。'}[$('#export-format').value];});
  on('#export-submit','click',async()=>{
    const button=$('#export-submit');button.disabled=true;button.textContent='正在打包…';
    try{const format=$('#export-format').value,label=$('#export-label').value;const res=await fetch(`/api/export?project=${state.project.id}&format=${format}&label=${encodeURIComponent(label)}`);if(!res.ok)throw Error((await res.json()).error);const url=URL.createObjectURL(await res.blob());downloadURL(url,`annota-${format}.zip`);setTimeout(()=>URL.revokeObjectURL(url),60000);$('#modal').close();toast('导出完成，请查看压缩包内的转换报告');}finally{button.disabled=false;button.textContent='下载 ZIP';}
  });
}

// Canvas uses native image pixels for annotations, CSS pixels for its viewport.
const canvas=$('#canvas'),ctx=canvas.getContext('2d'),area=$('#canvas-area');
let width=0,height=0;
function resizeCanvas() {const rect=area.getBoundingClientRect();if(!rect.width||!rect.height)return;width=rect.width;height=rect.height;canvas.width=Math.round(width*devicePixelRatio);canvas.height=Math.round(height*devicePixelRatio);draw();}
new ResizeObserver(resizeCanvas).observe(area);
function fit() {resizeCanvas();if(!state.img)return;state.scale=Math.min((width-70)/state.record.width,(height-65)/state.record.height);state.ox=(width-state.record.width*state.scale)/2;state.oy=(height-state.record.height*state.scale)/2;draw();}
function zoom(factor,x=width/2,y=height/2) {if(!state.img)return;const next=Math.max(.015,Math.min(15,state.scale*factor));state.ox=x-(x-state.ox)*next/state.scale;state.oy=y-(y-state.oy)*next/state.scale;state.scale=next;draw();}
function viewPoint(e) {const rect=canvas.getBoundingClientRect();return {x:e.clientX-rect.left,y:e.clientY-rect.top};}
function world(p,clamp=true) {let x=(p.x-state.ox)/state.scale,y=(p.y-state.oy)/state.scale;if(clamp){x=Math.max(0,Math.min(state.record.width,x));y=Math.max(0,Math.min(state.record.height,y));}return [Number(x.toFixed(2)),Number(y.toFixed(2))];}
function shapePath(s) {
  const p=s.points,kind=s.shape_type||'polygon';ctx.beginPath();
  if(kind==='rectangle')ctx.rect(p[0][0],p[0][1],p[1][0]-p[0][0],p[1][1]-p[0][1]);
  else if(kind==='point')ctx.arc(p[0][0],p[0][1],4/state.scale,0,Math.PI*2);
  else if(kind==='circle')ctx.arc(p[0][0],p[0][1],Math.hypot(p[1][0]-p[0][0],p[1][1]-p[0][1]),0,Math.PI*2);
  else{p.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));if(kind==='polygon')ctx.closePath();}
}
function drawShape(s,index,preview=false) {
  const c=color(s.label),selected=index===state.selected&&!preview,kind=s.shape_type||'polygon';
  shapePath(s);ctx.strokeStyle=c;ctx.lineWidth=(selected?2:1.5)/state.scale;ctx.fillStyle=c+'17';if(!['line','linestrip'].includes(kind))ctx.fill();ctx.stroke();
  const [x,y]=s.points[0];ctx.font=`${10/state.scale}px "Segoe UI", "Microsoft YaHei", sans-serif`;const w=ctx.measureText(s.label).width+13/state.scale;
  ctx.fillStyle=c;ctx.fillRect(x,y-20/state.scale,w,18/state.scale);ctx.fillStyle='#fff';ctx.fillText(s.label,x+6/state.scale,y-7/state.scale);
  if(selected){s.points.forEach(([px,py])=>{ctx.fillStyle='white';ctx.strokeStyle=c;ctx.lineWidth=1.5/state.scale;ctx.beginPath();ctx.rect(px-3/state.scale,py-3/state.scale,6/state.scale,6/state.scale);ctx.fill();ctx.stroke();});}
}
function draw() {
  if(!width||!height)return;ctx.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0);ctx.clearRect(0,0,width,height);
  $('#zoom-value').textContent=`${Math.round(state.scale*100)}%`;
  if(!state.img)return;
  ctx.save();ctx.translate(state.ox,state.oy);ctx.scale(state.scale,state.scale);ctx.shadowColor='#273b2020';ctx.shadowBlur=15/state.scale;ctx.drawImage(state.img,0,0,state.record.width,state.record.height);ctx.shadowBlur=0;
  if(!state.hidden)state.doc.shapes.forEach((s,i)=>drawShape(s,i));
  if(state.drag?.type==='rectangle'&&state.hover)drawShape({label:state.label,shape_type:'rectangle',points:[state.drag.start,state.hover]},-2,true);
  if(state.draft.length){const points=[...state.draft,...(state.hover?[state.hover]:[])];ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.strokeStyle=color(state.label);ctx.lineWidth=1.5/state.scale;ctx.stroke();state.draft.forEach(([x,y])=>{ctx.beginPath();ctx.arc(x,y,3/state.scale,0,Math.PI*2);ctx.fillStyle=color(state.label);ctx.fill();});}
  ctx.restore();
}
function setTool(tool) {
  if(state.draft.length&&tool!=='polygon'){state.draft=[];draw();}state.tool=tool;$$('#drawing-tools button').forEach(b=>b.classList.toggle('active',b.dataset.tool===tool));
  canvas.style.cursor={select:'default',rectangle:'crosshair',polygon:'crosshair',point:'crosshair',pan:'grab'}[tool];
  const hints={select:'点击选择对象 · 拖拽移动对象或顶点',rectangle:'拖拽绘制矩形框',polygon:'逐点点击 · Enter 或双击完成 · Esc 取消',point:'点击添加关键点',pan:'拖拽平移 · 滚轮缩放'};
  $('#canvas-hint').textContent=hints[tool];$('#canvas-hint').hidden=!state.img;
}
function pushShape(kind,points) {checkpoint();state.doc.shapes.push({label:state.label,points,group_id:null,shape_type:kind,flags:{}});state.selected=state.doc.shapes.length-1;markDirty();renderLabels();}
function polygonFinish() {
  if(state.draft.length<3){toast('多边形至少需要三个顶点');return;}
  const p=state.draft,area=Math.abs(p.reduce((n,[x,y],i)=>n+x*p[(i+1)%p.length][1]-p[(i+1)%p.length][0]*y,0))/2;
  if(area<1){toast('多边形面积过小，请补充有效顶点');return;}pushShape('polygon',clone(state.draft));state.draft=[];draw();
}
function hitShape(point) {
  ctx.save();ctx.setTransform(1,0,0,1,0,0);
  for(let i=state.doc.shapes.length-1;i>=0;i--){const s=state.doc.shapes[i];shapePath(s);ctx.lineWidth=12/state.scale;const closed=!['line','linestrip'].includes(s.shape_type);if((closed&&ctx.isPointInPath(point[0],point[1]))||ctx.isPointInStroke(point[0],point[1])){ctx.restore();return i;}}
  ctx.restore();
  return -1;
}
canvas.addEventListener('pointerdown',e=>{
  if(!state.doc||state.busy||e.button!==0)return;const pos=viewPoint(e),p=world(pos,false);canvas.setPointerCapture(e.pointerId);
  if(state.tool==='pan'||state.space){state.drag={type:'pan',x:pos.x,y:pos.y,ox:state.ox,oy:state.oy};canvas.style.cursor='grabbing';return;}
  if(p[0]<0||p[1]<0||p[0]>state.record.width||p[1]>state.record.height)return;
  state.hover=p;
  if(state.tool==='rectangle')state.drag={type:'rectangle',start:p};
  if(state.tool==='polygon'){const last=state.draft.at(-1);if(!last||Math.hypot(last[0]-p[0],last[1]-p[1])*state.scale>4)state.draft.push(p);draw();}
  if(state.tool==='point')pushShape('point',[p]);
  if(state.tool==='select'&&!state.hidden){
    const shape=state.doc.shapes[state.selected];let vertex=-1;if(shape)vertex=shape.points.findIndex(v=>Math.hypot(v[0]-p[0],v[1]-p[1])*state.scale<9);
    if(vertex>=0){state.drag={type:'vertex',vertex,index:state.selected,start:p,original:clone(shape.points),changed:false};}
    else{state.selected=hitShape(p);if(state.selected>=0)state.drag={type:'move',index:state.selected,start:p,original:clone(state.doc.shapes[state.selected].points),changed:false};}
    renderObjects();renderLabels();draw();
  }
});
canvas.addEventListener('pointermove',e=>{
  if(!state.doc)return;const pos=viewPoint(e),p=world(pos);state.hover=p;$('#coordinates').textContent=`X ${Math.round(p[0])} · Y ${Math.round(p[1])}`;
  const d=state.drag;
  if(d?.type==='pan'){state.ox=d.ox+pos.x-d.x;state.oy=d.oy+pos.y-d.y;}
  if(d&&['vertex','move'].includes(d.type)){
    if(!d.changed){if(Math.hypot(p[0]-d.start[0],p[1]-d.start[1])*state.scale<2)return;checkpoint();d.changed=true;}
    const shape=state.doc.shapes[d.index];
    if(d.type==='vertex')shape.points[d.vertex]=p;
    else{let dx=p[0]-d.start[0],dy=p[1]-d.start[1];const xs=d.original.map(p=>p[0]),ys=d.original.map(p=>p[1]);dx=Math.max(-Math.min(...xs),Math.min(state.record.width-Math.max(...xs),dx));dy=Math.max(-Math.min(...ys),Math.min(state.record.height-Math.max(...ys),dy));shape.points=d.original.map(([x,y])=>[Number((x+dx).toFixed(2)),Number((y+dy).toFixed(2))]);}
    markDirty();
  }
  draw();
});
function endPointer() {
  const d=state.drag;if(d?.type==='rectangle'&&state.hover){const a=d.start,b=state.hover;if(Math.abs(a[0]-b[0])>=1&&Math.abs(a[1]-b[1])>=1)pushShape('rectangle',[[Math.min(a[0],b[0]),Math.min(a[1],b[1])],[Math.max(a[0],b[0]),Math.max(a[1],b[1])]]);else toast('矩形宽高至少需要 1 像素');}
  state.drag=null;canvas.style.cursor=state.tool==='pan'?'grab':state.tool==='select'?'default':'crosshair';draw();
}
canvas.addEventListener('pointerup',endPointer);
canvas.addEventListener('pointercancel',()=>{if(state.drag?.original&&state.doc){state.doc.shapes[state.drag.index].points=state.drag.original;draw();}state.drag=null;});
canvas.addEventListener('dblclick',()=>{if(state.tool==='polygon'&&state.draft.length)polygonFinish();});
canvas.addEventListener('wheel',e=>{e.preventDefault();const p=viewPoint(e);zoom(e.deltaY>0?.9:1.1,p.x,p.y);},{passive:false});
function deleteShape() {if(!state.doc||state.selected<0)return;checkpoint();state.doc.shapes.splice(state.selected,1);state.selected=-1;markDirty();renderLabels();}

$$('#drawing-tools button').forEach(b=>b.onclick=()=>setTool(b.dataset.tool));
on('#save','click',()=>save());on('#review','click',review);on('#undo','click',()=>undo());on('#redo','click',()=>undo(true));on('#fit','click',fit);on('#zoom-in','click',()=>zoom(1.2));on('#zoom-out','click',()=>zoom(1/1.2));
on('#toggle-shapes','click',()=>{state.hidden=!state.hidden;$('#toggle-shapes').classList.toggle('active',state.hidden);draw();});
on('#delete-shape','click',deleteShape);
on('#object-label','change',()=>{if(state.doc?.shapes[state.selected]){checkpoint();state.doc.shapes[state.selected].label=$('#object-label').value;markDirty();renderLabels();}});
on('#add-label','click',()=>{
  modal('添加一个标签', '<label class="modal-field">类别名称<input id="new-label-name" maxlength="100" placeholder="例如：手掌"></label>', '<button type="button" class="button primary" id="new-label-submit">添加类别</button>', 'MAKE IT CLEAR');
  $('#new-label-name').focus();on('#new-label-submit','click',async()=>{const name=$('#new-label-name').value.trim();if(!name)throw Error('请输入类别名称');if(state.project)updateProject(await api('labels',{project:state.project.id,label:name}));else if(!state.custom.includes(name))state.custom.push(name);state.label=name;renderLabels();$('#modal').close();});
});
on('#search','input',()=>{state.query=$('#search').value.trim().toLowerCase();renderImageList();});
$$('#image-filters button').forEach(b=>b.onclick=()=>{state.filter=b.dataset.filter;$$('#image-filters button').forEach(t=>t.classList.toggle('active',t===b));renderImageList();});
on('#refresh','click',async()=>{if(!state.project)return;await save();const id=state.record?.id;updateProject(await api('project?project='+state.project.id));state.record=null;if(id)await selectImage(id);toast('项目已刷新');});
for(const selector of ['#import','#empty-import','#new-project'])on(selector,'click',openImport);
for(const selector of ['#export','#tools-export'])on(selector,'click',openExport);
for(const selector of ['#folder-input','#files-input'])on(selector,'change',e=>importFiles([...e.target.files]));
on('#demo','click',demo);on('#rename-preview','click',previewRename);on('#run-quality','click',()=>switchView('quality'));on('#quality-refresh','click',()=>renderQuality(true));
on('#download-report','click',async()=>{if(!requireProject())return;if(!state.quality)await renderQuality(true);downloadJSON({project:state.project.name,created:new Date().toISOString(),...state.quality},'annota-quality.json');});
on('#help','click',()=>modal('留在画布上，工作更流畅',`<div class="help-grid">${[['选择 / 移动','V'],['矩形框','R'],['多边形','P'],['关键点','K'],['平移','H / 空格'],['适应画布','F'],['上 / 下一张','A / D'],['选择标签','1 – 9'],['保存','Ctrl S'],['撤销 / 重做','Ctrl Z / Y'],['删除选中','Delete'],['完成多边形','Enter']].map(([l,k])=>`<span>${l}<kbd>${k}</kbd></span>`).join('')}</div><p class="modal-notice">多边形逐点绘制，双击或 Enter 闭合；Esc 取消。滚轮以鼠标位置为中心缩放。切换图片前会保存修改；关闭页面前请按 Ctrl S。原始文件保留，保存和批量改名前会备份工作副本。</p>`, '', 'A FEW GOOD SHORTCUTS'));
document.addEventListener('keydown',run(async e=>{
  if(['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)||$('#modal').open)return;
  const key=e.key.toLowerCase();
  if((e.ctrlKey||e.metaKey)&&key==='s'){e.preventDefault();await save();return;}
  if(state.view!=='workbench'||state.busy)return;
  if((e.ctrlKey||e.metaKey)&&key==='z'){e.preventDefault();undo(e.shiftKey);return;}
  if((e.ctrlKey||e.metaKey)&&key==='y'){e.preventDefault();undo(true);return;}
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  if(key===' '){e.preventDefault();state.space=true;canvas.style.cursor='grab';return;}
  if(key==='escape'){state.draft=[];state.selected=-1;renderObjects();draw();return;}
  if(key==='enter'&&state.draft.length){polygonFinish();return;}
  if(key==='delete'||key==='backspace'){e.preventDefault();deleteShape();return;}
  if(state.draft.length&&['a','d'].includes(key)){toast('请先完成或取消当前多边形');return;}
  if(key==='a')await nextImage(-1);if(key==='d')await nextImage(1);if(key==='f')fit();
  const tool={v:'select',r:'rectangle',p:'polygon',k:'point',h:'pan'}[key];if(tool)setTool(tool);
  if(/^[1-9]$/.test(key)){const list=labels();if(list[Number(key)-1]){state.label=list[Number(key)-1];renderLabels();}}
}));
document.addEventListener('keyup',e=>{if(e.code==='Space'){state.space=false;canvas.style.cursor=state.tool==='pan'?'grab':state.tool==='select'?'default':'crosshair';}});
window.addEventListener('blur',()=>{state.space=false;});
window.addEventListener('beforeunload',e=>{if(state.dirty||state.busy||state.draft.length){e.preventDefault();e.returnValue='';}});
run(async()=>{state.projects=await api('projects');if(state.projects.length)await loadProject(state.projects[0]);else{renderImageList();renderLabels();renderObjects();resizeCanvas();}})();
