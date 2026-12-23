'use strict';
const byId = id => document.getElementById(id);
const token = document.querySelector('meta[name=session]').content;
const buttons = Array.from(document.querySelectorAll('[data-id]'));
const color = v => ['Healthy','Verified',0,200].includes(v)?'good':
  ['Degraded',1].includes(v)?'bad':'wait';
const short = digest => digest ? digest.slice(0,19)+'…'+digest.slice(-8) : '—';
const clock = iso => iso ? iso.slice(11,19) : '—';
let busy=false, latest=null, version='';
function show(id,value,cls=''){
  const el=byId(id);
  el.textContent=value;
  el.className=cls;
}
function append(parent,tag,value,cls=''){
  const el=document.createElement(tag);
  el.textContent=value;
  el.className=cls;
  parent.append(el);
  return el;
}
function logTable(entries){
  const rows=byId('rows');
  rows.replaceChildren();
  for(const e of entries){
    const row=document.createElement('tr');
    rows.append(row);
    append(row,'td',clock(e.time));
    append(row,'td',e.title);
    append(row,'td',e.revision?.slice(0,8)||'—');
    append(row,'td',e.http.http??'Сбой',e.http.ok?'good':'bad');
    append(row,'td',e.name?e.name+' · '+e.observed.slice(7,15):'—');
    append(row,'td',e.phase,color(e.phase));
    append(row,'td',e.health,color(e.health));
    append(row,'td',e.code==null?'—':e.code===0?'0 · принят':'1 · отказ',e.code==null?'':color(e.code));
    const button=append(append(row,'td',''),'button','JSON');
    button.onclick=()=>{show('json',JSON.stringify(e,null,2));document.querySelector('dialog').showModal()};
  }
}
const levels={critical:'Критический',high:'Высокий',warning:'Предупреждение',info:'Информация'};
const sources={negnu_audit_observer:'Наблюдатель',negnu_audit_panel:'Панель',negnu_audit_checks:'Испытания',negnu_audit_cli:'Проверка подписи'};
const titles={
  approval_result:'Разрешение выпуска',verification_result:'Проверка отчёта',observation:'Наблюдение',status_confirmed:'Статус записан',status_failed:'Ошибка записи статуса',
  observer_error:'Ошибка наблюдателя',transport_event:'Связь с API',rollback_intent:'Намерение отката',
  action_requested:'Запрос',action_error:'Ошибка операции',inventory:'Состав образов Syft',
  policy_changed:'Изменение настройки',git_published:'Публикация в Git',
  transport_check:'Тест TLS / HTTP',availability_check:'Доступность сервиса',check_error:'Прерванный тест'
};
let auditVersion='', auditPage=0, auditStarts=[0], auditRequest=0, searchDelay;
const investigation=byId('investigation');
let activeTrace='', caseRequest=0;
function describeEvent(entry){
  const {kind,payload:p}=entry.body;
  const name=p.title||titles[kind]||kind;
  if(kind==='action_requested'){
    const action={a:'выпуск A',b:'выпуск B',scan:'сканирование',restore:'возврат к A',down:'сбой готовности',sample:'замер',pause:'автозамер',policy:'автооткат',edit:'изменение отчёта',sign:'чужая подпись',replay:'повторная проверка'};
    return name+' · '+(action[p.case]||p.case);
  }
  if(kind==='rollback_intent')return name;
  if(kind==='observation' && p.status?.phase==='Degraded')return 'Наблюдение · проверка отклонена';
  if(kind==='inventory')return name+' · '+(p.added||[]).length+' новых компонентов';
  if(kind==='policy_changed')return name+' · '+p.case+' · '+(p.enabled?'вкл.':'выкл.');
  if(kind==='availability_check' && p.metrics)return name+' · '+p.metrics.success+'/'+p.metrics.requests;
  if(p.title || kind==='inventory')return name;
  return [name,p.reason||p.case||p.release].filter(Boolean).join(' · ');
}
function eventResult(entry){
  const p=entry.body.payload;
  if(entry.body.actor==='negnu_audit_cli')return p.passed?'Принято':'Отказ';
  if(p.initiator==='authentication')return p.passed?'Успешно':'Отказ';
  if(p.passed!==undefined)return p.passed?'Тест пройден':'Сбой теста';
  if(p.recovery)return p.recovery.status==='verified'?'Восстановлено':'Откат остановлен';
  if(p.code===1)return 'Отказ';
  return p.phase||p.status?.phase||p.revision?.slice(0,8)||p.reason||'—';
}
async function searchAudit(filters){
  const response=await fetch('/audit-search',{method:'POST',headers:{'Content-Type':'application/json','X-Session':token},body:JSON.stringify(filters)});
  if(!response.ok)throw Error('Ошибка чтения PostgreSQL');
  return response.json();
}
function badge(parent,level){
  append(parent,'span',levels[level]||level,'level '+level);
}
function renderAudit(entries){
  const rows=byId('audit-rows');
  rows.replaceChildren();
  for(const entry of entries){
    const b=entry.body, row=append(rows,'tr','');
    append(row,'td',entry.seq);
    append(row,'td',b.time.slice(0,19).replace('T',' '));
    badge(append(row,'td',''),entry.severity);
    append(row,'td',[sources[b.actor]||b.actor,b.payload.operator].filter(Boolean).join(' · '));
    append(row,'td',describeEvent(entry));
    append(row,'td',eventResult(entry));
    const button=append(append(row,'td',''),'button','Разобрать');
    button.onclick=()=>investigate(entry);
  }
  if(!entries.length)append(append(rows,'tr',''),'td','По выбранным условиям событий нет').colSpan=7;
}
async function loadAudit(){
  const request=++auditRequest;
  const filters={severity:byId('severity').value,actor:byId('actor').value,
                 search:byId('search').value.trim(),before:auditStarts[auditPage]};
  try{
    const data=await searchAudit(filters);
    if(request!==auditRequest)return;
    renderAudit(data.events);
    if(data.more)auditStarts[auditPage+1]=data.events.at(-1).seq;
    byId('older').disabled=!data.more;
    byId('newer').disabled=auditPage===0;
    show('page','Страница '+(auditPage+1));
  }catch(error){
    if(request!==auditRequest)return;
    byId('audit-rows').replaceChildren();
    show('page','Не удалось загрузить журнал','bad');
    auditVersion='';
  }
}
function firstPage(){
  auditPage=0;
  auditStarts=[0];
  loadAudit();
}
byId('severity').onchange=byId('actor').onchange=firstPage;
byId('search').oninput=()=>{clearTimeout(searchDelay);searchDelay=setTimeout(firstPage,300)};
byId('clear').onclick=()=>{
  for(const id of ['severity','actor','search'])byId(id).value='';
  firstPage();
};
byId('older').onclick=()=>{auditPage++;loadAudit()};
byId('newer').onclick=()=>{auditPage--;loadAudit()};
function auditTable(data){
  if(!data)return;
  const key=[data.entries,data.head,data.valid,data.error,data.queued].join('|');
  if(key===auditVersion)return;
  auditVersion=key;
  show('audit-health',data.valid?'Цепочка цела':'Ошибка аудита',data.valid?'good':'bad');
  show('audit-summary',data.error||('Записей в БД '+data.entries+' · SHA-256 '+data.head.slice(0,16)+'…'+
    (data.checkpoint_valid?' · контрольная точка совпадает':'')+(data.queued?' · ожидают записи '+data.queued:'')));
  if(!data.valid){
    ++auditRequest;
    byId('audit-rows').replaceChildren();
    show('page','Проверьте аудит','bad');
  }else if(!auditPage)loadAudit();
  if(investigation.open)loadTrace();
}
function investigate(entry){
  activeTrace=entry.trace;
  show('trace',activeTrace);
  byId('timeline').replaceChildren();
  investigation.showModal();
  loadTrace(entry.seq);
}
async function loadTrace(focusSeq){
  const request=++caseRequest, trace=activeTrace;
  byId('case-export').disabled=true;
  try{
    let before=0, more=true;
    const entries=[];
    while(more){
      const page=await searchAudit({trace,before});
      if(request!==caseRequest || !investigation.open)return;
      entries.push(...page.events);
      before=page.events.at(-1)?.seq;
      more=page.more;
    }
    entries.reverse();
    const timeline=byId('timeline');
    const opened=new Set(Array.from(timeline.querySelectorAll('details[open]'),d=>d.dataset.seq));
    timeline.replaceChildren();
    const last=entries.at(-1);
    const first=entries[0];
    if(!last)throw Error();
    const span=(Date.parse(last.body.time)-Date.parse(first.body.time))/1000;
    show('case-summary',entries.length+' событий · '+span.toFixed(1)+' с · последнее событие — '+describeEvent(last));
    for(const entry of entries){
      const b=entry.body,p=b.payload;
      const item=append(timeline,'details','');
      item.dataset.seq=String(entry.seq);
      const head=append(item,'summary','');
      append(head,'small','#'+entry.seq+' · '+b.time.slice(11,19)+' UTC');
      badge(head,entry.severity);
      append(head,'b',describeEvent(entry));
      append(head,'span',eventResult(entry));
      const facts=[b.actor,b.subject,p.operator,p.role,p.login_session,p.claimed_name,p.account,p.capability,p.initiator,p.revision,p.podUID,p.imageID,p.incident];
      append(item,'p',facts.filter(Boolean).join(' · '));
      append(item,'pre',JSON.stringify(entry,null,2));
      item.open=entry.seq===focusSeq||opened.has(item.dataset.seq);
    }
    byId('case-export').disabled=false;
    byId('case-export').onclick=()=>{
      const link=document.createElement('a');
      link.href=URL.createObjectURL(new Blob(entries.map(e=>JSON.stringify(e)+'\n'),{type:'application/x-ndjson'}));
      link.download='incident-'+trace+'.jsonl';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    };
  }catch(error){
    if(request===caseRequest)show('case-summary','Не удалось получить цепочку событий','bad');
  }
}
byId('done').onclick=()=>investigation.close();
function controls(){
  for(const button of buttons){
    const needsReport=['edit','sign','replay'].includes(button.dataset.id);
    button.disabled=busy||!latest?.audit.valid||!latest.user.actions.includes(button.dataset.id)||(!!latest.pending && button.dataset.id!=="policy")||(needsReport&&!latest.hasReport);
  }
}
function draw(state){
  latest=state;
  const {name,title,actions}=state.user;
  show('identity',name+' · '+title);
  byId('audit-panel').hidden=!actions.includes('audit');
  for(const link of document.querySelectorAll('a[download],a[href^="/syft"]'))
    link.hidden=!actions.includes('export');
  const point=state.audit.external;
  show('external',point && state.audit.valid
    ? 'Подпись Ed25519 проверена · журнал до № '+point.entries+' · '+new Date(point.created).toLocaleString('ru-RU')
    : 'Внешняя сверка не пройдена. Действия заблокированы.',state.audit.valid?'good':'bad');
  if(actions.includes('audit'))auditTable(state.audit);
  const r=state.result,d=state.detail;
  const until=r.until?Math.max(0,Math.ceil(r.until+1-state.now)):null;
  const expired=until===0;
  const rev=sha=>sha.slice(0,8);
  const plan=state.pending, last=state.recovery, good=state.good;
  show('policy',state.enabled?'Автооткат включён':'Ручной возврат',state.enabled?'good':'wait');
  byId('toggle').textContent=state.enabled?'Отключить автооткат':'Включить автооткат';
  if(plan){
    const seconds=Math.max(0,Math.ceil(plan.at-state.now));
    show('target','Подмена '+rev(plan.bad)+' · возврат к '+rev(plan.good)+
      (seconds?' через '+seconds+' с':' · повторная проверка…'),'bad');
  }else if(last?.status==='stopped' && r.phase!=='Verified'){
    show('target','Откат остановлен · '+last.error,'bad');
  }else if(!good || good.until<=state.now){
    show('target','Нет свежей точки возврата. Получите подтверждение A.','wait');
  }else if(last?.status==='verified' && last.commit===r.revision){
    show('target','Откат подтверждён · '+rev(last.bad)+' → '+rev(last.commit)+' · восстановлено содержимое '+rev(last.good),'good');
  }else{
    show('target','Проверенный коммит '+rev(good.revision)+' · '+(state.enabled?'при подмене возврат через 12 с':'возврат по кнопке'));
  }
  show('session','Профиль выпуска · '+state.rev);
  show('git',r.revision?.slice(0,8)||'—');
  show('sync',r.sync||'—',r.sync==='Synced'?'good':'wait');
  show('pod',r.pod||'—');
  show('node',r.node||'—');
  show('ready',r.ready?'1/1':'0/1',r.ready?'good':'wait');
  byId('pause').textContent=state.auto?'Приостановить автозамер':'Включить автозамер';
  show('clock',new Date(state.now*1000).toLocaleTimeString('ru-RU'));
  byId('warning').hidden=!state.error;
  show('warning',state.error||'');
  show('http',state.live.http?'HTTP '+state.live.http:'Недоступен',state.live.ok?'good':'bad');
  show('latency',state.live.ok?'Проба с kubectl · '+state.live.ms+' мс':'Нет корректного ответа');
  show('phase',r.phase||'Нет данных',expired?'wait':color(r.phase));
  show('observed','Замер в '+clock(r.observation)+' · once '+(r.once??'—'));
  show('argo',r.health||'—',expired?'wait':color(r.health));
  show('age',expired?'Срок истёк · повторите verify':until?'Срок отчёта ещё '+until+' с':'Последний замер',expired?'wait':'');
  show('verify',d.code==null?'Нет отчёта':d.code?'Отказ':'Принят',expired?'wait':color(d.code));
  show('control',d.code==null?'Свидетельство не выдано':d.control===0?'Копия · код 1  /  Оригинал · код 0':'Последний verify · код '+d.code);
  const e=state.events[0]||{};
  const key=state.session+'-'+e.n+'-'+expired+'-'+state.auto+'-'+state.error;
  if(version!==key){
    version=key;
    const img=byId('images'), packages=byId('packages');
    img.replaceChildren();packages.replaceChildren();
    const same=r.observed===state.images.A.digest;
    show('match',!r.observed?'Нет образа':same?'Совпадает':'Расхождение',!r.observed?'wait':same?'good':'bad');
    for(const [label,digest] of [['Разрешён A',state.images.A.digest],['Kubelet · '+(r.name||'—'),r.observed]]){
      const line=append(img,'div','');
      append(line,'label',label);
      append(line,'code',short(digest),digest&&!same&&digest===r.observed?'bad':'').title=digest||'';
    }
    show('syft','Syft '+state.scans.A.version);
    for(const name of ['A','B']){
      const line=append(packages,'div','');
      append(line,'b',name);
      for(const item of state.scans[name].items)
        append(line,'code',item.split('/').pop(),state.scans.A.items.includes(item)?'':'bad').title=item;
    }
    const hints={
      a:'Образ A разрешён. Проверены подписи выпуска и отчёта наблюдателя.',
      b:'Git синхронизирован. В Pod запущен B, а разрешён A. Наблюдатель отклонил расхождение и не выдал отчёт.',
      scan:'Syft проверил оба OCI-архива. В B найден дополнительный компонент extra. Полный состав доступен в SBOM.',
      sign:'Данные совпадают. Копия подписана другим тестовым ключом. Оригинал принят, копия отклонена.',
      edit:'В копии изменён ContainerID. Подпись сохранена. Оригинал принят, копия отклонена.',
      down:'Проверка готовности Pod не проходит. У Service нет готовой реплики. Проверьте события kubelet.',
      rollback:last?.status==='verified'?'Argo CD развернул проверенную версию. Новый Pod получил подписанный отчёт.':'Возврат не подтверждён. Проверьте JSON события.',
      restore:'Снова запущен A. После нового измерения получено свежее свидетельство.',
      replay:d.code===0?'Сохранённый оригинал действителен. Повторите проверку после истечения срока.':'Сохранённый отчёт отклонён. Для нового свидетельства нажмите «Новый замер».',
      sample:'Наблюдатель повторно прочитал состояние. Подробности и код выхода доступны в журнале.'
    };
    show('note',expired&&!(e.case==='replay'&&d.code===1)?'Истёк срок последнего замера. Нажмите «Повторить verify» для проверки старого отчёта.':hints[e.case]||'');
    if(!expired && r.phase==='Progressing') show('note',hints.down);
    if(!expired && r.phase==='Degraded' && e.case!=='scan') show('note',r.name==='B'?hints.b:'NeGNU отклонила состояние выпуска. Подробности в JSON.');
    if(expired)show('verify','Истёк срок','wait');
    logTable(state.events);
    show('footer','Сеанс '+state.session+'   ·   UID запроса '+state.uid+'   ·   Kubernetes Service · HTTP каждые 2 с. Автозамер каждые 35 с.');
  }
  controls();
}
async function refresh(action){
  if(busy)return;
  busy=true;
  if(action)controls();
  if(action){
    version='';
    show('note',['a','b','restore','down'].includes(action)?'Локальный Git → синхронизация Argo CD → запуск Pod → проверка NeGNU…':'Выполняется проверка…');
  }
  try{
    const response=await fetch(action?'/run/'+action:'/state',
      action?{method:'POST',headers:{'X-Session':token}}:{});
    if(response.status===401){location.replace('/');return;}
    if(!response.ok)throw Error('HTTP '+response.status);
    draw(await response.json());
  }catch(error){
    byId('warning').hidden=false;
    show('warning','Нет связи со стендом. Показаны последние данные. Проверьте терминал и обновите страницу.');
    latest=null;version='';
  }finally{busy=false;controls()}
}
buttons.forEach(button=>button.onclick=()=>refresh(button.dataset.id));
byId('close').onclick=()=>document.querySelector('dialog').close();
refresh();
setInterval(()=>refresh(),2000);

byId('logout').onclick=async()=>{
  try{
    const response=await fetch('/logout',{method:'POST',headers:{'X-Session':token}});
    if(response.ok||response.status===401){location.replace('/');return;}
  }catch{}
  byId('warning').hidden=false;
  show('warning','Выход не подтверждён. Повторите попытку.');
};
