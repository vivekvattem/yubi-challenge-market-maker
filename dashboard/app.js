import {formatSigned, clampIndex, computeDomain} from './utils.mjs';

const $ = id => document.getElementById(id);
const COLORS = {fixed:'#0b997e',inventory:'#4385cc',toxicity:'#b07a19',gjr_garch:'#8c70cf'};
const LABELS = {fixed:'Fixed spread',inventory:'Inventory skew',toxicity:'Toxicity aware',gjr_garch:'GJR-GARCH'};
const ICONS = {
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  play:'<path d="m9 5 10 7-10 7z"/>',pause:'<path d="M9 5v14M16 5v14"/>',
  prev:'<path d="M6 5v14m12-14L8 12l10 7z"/>',next:'<path d="M18 5v14M6 5l10 7-10 7z"/>',
  chart:'<path d="M4 4v16h16M8 15l4-5 4 3 5-7"/>',layers:'<path d="m3 7 9-4 9 4-9 4zm0 5 9 4 9-4M3 17l9 4 9-4"/>',
  activity:'<path d="M2 12h5l3-8 4 16 3-8h5"/>',spread:'<path d="M4 7h16M4 17h16M8 4v6m8 4v6"/>',
  check:'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',shield:'<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6z"/><path d="m8 12 3 3 5-6"/>',
  flask:'<path d="M9 3h6m-5 0v6L4 19c-.5 1 0 2 1 2h14c1 0 1.5-1 1-2L14 9V3M7 15h10"/>',
  github:'<path d="M9 20c-5 1-5-2-7-2m14 4v-4c0-1-.2-1.7-1-2 3-.3 6-1.5 6-6 0-1.2-.4-2.2-1-3 .1-.9.1-2-1-3-2 0-3 1-3 1a12 12 0 0 0-8 0S7 4 5 4C4 5 4 6.1 4 7c-.6.8-1 1.8-1 3 0 4.5 3 5.7 6 6-.8.3-1 1-1 2v4"/>',
  file:'<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 13h8m-8 4h6"/>',
  sliders:'<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3" fill="currentColor" stroke="none"/><circle cx="16" cy="17" r="3" fill="currentColor" stroke="none"/>',
  chevron:'<path d="m7 10 5 5 5-5"/>',database:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 4 16 4 16 0V5M4 12v7c0 4 16 4 16 0v-7"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v1"/>'
};
function icon(name) { return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]||ICONS.activity}</svg>`; }
document.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML=icon(el.dataset.icon); });
let manifest, replay, policy='fixed', index=0, playing=false, requestId=0, animationId=0;
const cache=new Map();
const number=(n,decimals=0)=>Number(n).toLocaleString(undefined,{minimumFractionDigits:decimals,maximumFractionDigits:decimals});
const signed=n=>formatSigned(n,2);
const text=(id,value)=>{$(id).textContent=value;};

async function fetchJson(file) {
  const response=await fetch(new URL(file,import.meta.url));
  if (!response.ok) throw new Error(`Unable to load replay data (${response.status}).`);
  return response.json();
}
function showError(error) {
  pause();$('loading').hidden=true;$('dashboard').hidden=true;$('error').hidden=false;
  $('error').textContent=location.protocol==='file:'?'Open the dashboard through a local HTTP server or Vercel. See dashboard/README.md for the preview command.':`The recorded replay could not be loaded. ${error.message} Refresh to try again.`;
}
async function loadScenario(id) {
  pause();const token=++requestId;$('loading').hidden=false;$('dashboard').hidden=true;$('error').hidden=true;
  try {
    const entry=manifest.scenarios.find(s=>s.id===id);
    if (!entry) throw new Error('Unknown scenario.');
    if (!cache.has(id)) cache.set(id,fetchJson(`./data/${entry.file}`).catch(e=>{cache.delete(id);throw e;}));
    const next=await cache.get(id);
    if(token!==requestId)return;
    if(next.events.length!==entry.frames || !next.strategies[policy])throw new Error('Replay data is incomplete.');
    replay=next;index=replay.events.length-1;
    $('scrub').max=String(index);$('loading').hidden=true;$('dashboard').hidden=false;
    text('replay-meta',`Seed ${replay.seed} · ${replay.steps} steps`);
    render();
  } catch(error) {if(token===requestId)showError(error);}
}
function pause(){playing=false;if(animationId)clearTimeout(animationId);animationId=0;updatePlay();}
function updatePlay(){
  const end=replay && index===replay.events.length-1;
  $('play').innerHTML=`<span>${icon(playing?'pause':'play')}</span><span>${playing?'Pause':end?'Replay':'Play'}</span>`;
  $('play').setAttribute('aria-label',playing?'Pause replay':end?'Replay from the beginning':'Play replay');
}
function setPolicy(id){if(!LABELS[id])return;policy=id;document.querySelectorAll('#policy-switch button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.policy===id)));if(replay)render();}
function render() {
  const frame=replay.strategies[policy].frames[index],event=replay.events[index];
  const [bid,ask]=[frame.quotes.find(q=>q[0]===1),frame.quotes.find(q=>q[0]===-1)];
  text('pnl-value',signed(frame.pnl));$('pnl-value').className=`metric-value ${frame.pnl>0?'positive':frame.pnl<0?'negative':''}`;
  $('pnl-value').title=`${formatSigned(frame.pnl,4)} ticks after ${number(frame.feesTicks,4)} ticks in fees`;
  text('inventory-value',`${frame.pos>0?'+':''}${frame.pos} lots`);
  const limit=manifest.config.limit,ratio=Math.min(1,Math.abs(frame.pos)/limit)*50;
  $('inventory-bar').style.width=`${ratio}%`;$('inventory-bar').style.left=`${frame.pos<0?50-ratio:50}%`;
  text('inventory-context',`Position cap ±${limit} · ${frame.pos>0?'long':frame.pos<0?'short':'flat'}`);
  text('spread-value',bid&&ask?`${ask[1]-bid[1]} ticks`:'—');
  text('spread-context',bid&&ask?'Desired ask minus desired bid':'Quotes suppressed for stale data');
  text('fills-value',number(frame.fillCount));text('filled-context',`${number(frame.filledLots)} lots filled across these executions`);text('fees-value',`${number(frame.feesTicks,2)} ticks`);
  text('bid-price',bid?number(bid[1]):'—');text('ask-price',ask?number(ask[1]):'—');text('bid-size',bid?`${bid[2]} lots proposed`:'No quote');text('ask-size',ask?`${ask[2]} lots proposed`:'No quote');
  text('observed-book',`${number(event.bid)} / ${number(event.ask)}`);text('time-label',`T + ${event.t}`);
  text('fresh-status',event.fresh?'Fresh book':'Stale book');$('fresh-status').className=`live-pill${event.fresh?'':' stale'}`;
  text('order-count',frame.orders.length);$('orders').replaceChildren();
  for(const order of frame.orders){
    const [oid,side,price,quantity,status,canceling]=order;
    const row=document.createElement('div');row.className='order-row';
    const left=document.createElement('div');left.className='order-side';
    const tag=document.createElement('span');tag.className=`side-tag ${side===-1?'sell':''}`;tag.textContent=side===1?'BUY':'SELL';
    const desc=document.createElement('span');desc.textContent=`${quantity} @ ${number(price)}`;left.append(tag,desc);
    const right=document.createElement('span');right.className=`order-status${canceling?' cancel':''}`;right.textContent=canceling?'Cancel pending':status==='pending'?'Awaiting ack':'Live';
    row.title=`Order ${oid}: ${side===1?'buy':'sell'} ${quantity} lots at ${price}; ${right.textContent}`;row.append(left,right);$('orders').append(row);
  }
  if(!frame.orders.length){const empty=document.createElement('div');empty.className='orders-empty';empty.textContent='No outstanding orders';$('orders').append(empty);}
  text('event-type',event.kind==='book'?'Book update':event.kind==='trade'?'Trade print':'Freshness timer');
  text('event-detail',event.trade?`${event.trade.side===1?'Buy':'Sell'} aggressor · ${event.trade.qty} lots at ${number(event.trade.price)} ticks.`:event.kind==='book'?`Observed book: ${event.bid} / ${event.ask} ticks.`:'Check the book age and reserved order exposure.');
  $('fill-event').hidden=!frame.newFills.length;
  if(frame.newFills.length)text('fill-event',frame.newFills.map(f=>`${f[0]===1?'Bought':'Sold'} ${f[2]} lots at ${f[1]} · fee ${number(f[3],4)} ticks`).join(' · '));
  $('scrub').value=String(index);$('scrub').setAttribute('aria-valuetext',`Event ${index+1} of ${replay.events.length}, synthetic time ${event.t}`);
  text('event-count',`${index+1} / ${replay.events.length}`);$('prev').disabled=index===0;$('next').disabled=index===replay.events.length-1;
  updatePlay();renderComparison();renderCharts();
}
function renderComparison(){
  const body=$('comparison-rows');body.replaceChildren();
  for(const id of Object.keys(LABELS)){
    const frame=replay.strategies[id].frames[index];const row=document.createElement('tr');if(id===policy)row.className='selected';
    const label=document.createElement('td');const button=document.createElement('button');button.className='policy-name';button.type='button';button.setAttribute('aria-pressed',String(id===policy));button.setAttribute('aria-label',`Inspect ${LABELS[id]} policy`);
    const dot=document.createElement('i');dot.className='policy-dot';dot.style.background=COLORS[id];button.append(dot,document.createTextNode(LABELS[id]));button.addEventListener('click',()=>setPolicy(id));label.append(button);
    const pnl=document.createElement('td');pnl.textContent=signed(frame.pnl);pnl.style.color=frame.pnl>0?'#08785f':frame.pnl<0?'#a94f4b':'';
    const inv=document.createElement('td');inv.textContent=`${frame.pos>0?'+':''}${frame.pos} lots`;row.append(label,pnl,inv);body.append(row);
  }
}
function renderEvidence(){
  $('evidence-rows').replaceChildren();
  for(const scenario of manifest.scenarios){
    const rows=manifest.evaluation.summary.filter(r=>r.scenario===scenario.id);const best=Math.max(...rows.map(r=>r.net_pnl_ticks));const tr=document.createElement('tr');
    const name=document.createElement('td');name.textContent=scenario.label;tr.append(name);
    for(const id of Object.keys(LABELS)){const value=rows.find(r=>r.policy===id)?.net_pnl_ticks;const cell=document.createElement('td');cell.textContent=Number.isFinite(value)?formatSigned(value,2):'—';if(value===best)cell.className='best';tr.append(cell);}
    $('evidence-rows').append(tr);
  }
}
function chartShell(container,domain){
  const width=Math.max(container.clientWidth,200),height=container.clientHeight;
  const margin={left:49,right:17,top:17,bottom:27};const w=width-margin.left-margin.right,h=height-margin.top-margin.bottom;
  const xmax=replay.events.at(-1).t || 1;const y=value=>margin.top+h-(value-domain[0])/(domain[1]-domain[0])*h;
  const x=t=>margin.left+t/xmax*w;
  let markup=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${container.getAttribute('aria-label')}">`;
  for(let i=0;i<=4;i++){const v=domain[0]+(domain[1]-domain[0])*i/4;const cy=y(v);markup+=`<line class="gridline" x1="${margin.left}" y1="${cy}" x2="${width-margin.right}" y2="${cy}"/><text text-anchor="end" x="${margin.left-9}" y="${cy+4}">${number(v,domain[1]-domain[0]<10?1:0)}</text>`;}
  const tickCount=width<460?2:4;
  for(let i=0;i<=tickCount;i++){const t=Math.round(xmax*i/tickCount);markup+=`<text text-anchor="${i===0?'start':i===tickCount?'end':'middle'}" x="${x(t)}" y="${height-6}">${t}</text>`;}
  if(domain[0]<0&&domain[1]>0)markup+=`<line class="zero-line" x1="${margin.left}" y1="${y(0)}" x2="${width-margin.right}" y2="${y(0)}"/>`;
  return {markup,x,y,width,height,margin};
}
function timePath(values,x,y){let d='',open=false;for(let i=0;i<=index;i++){const v=values[i];if(typeof v!=='number'||!Number.isFinite(v)){open=false;continue;}d+=`${open?'L':'M'}${x(replay.events[i].t).toFixed(2)},${y(v).toFixed(2)}`;open=true;}return d;}
function renderCharts(){
  if(!replay||$('dashboard').hidden)return;
  const frames=replay.strategies[policy].frames,mid=replay.events.map(e=>(e.bid+e.ask)/2);
  const bid=frames.map(f=>f.quotes.find(q=>q[0]===1)?.[1]??null),ask=frames.map(f=>f.quotes.find(q=>q[0]===-1)?.[1]??null);
  const domain=computeDomain([...mid.slice(0,index+1),...bid.slice(0,index+1),...ask.slice(0,index+1)]);
  const p=chartShell($('market-chart'),domain);let svg=p.markup;
  for(const [values,color,dash] of [[mid,'#7d8b9c','4 4'],[bid,'#10a185',''],[ask,'#9476d4','']])svg+=`<path d="${timePath(values,p.x,p.y)}" fill="none" stroke="${color}" stroke-width="1.8" ${dash?`stroke-dasharray="${dash}"`:''} stroke-linejoin="round"/>`;
  for(let i=0;i<=index;i++)for(const fill of frames[i].newFills){const cx=p.x(replay.events[i].t),cy=p.y(fill[1]),side=fill[0],color=side===1?'#0a9478':'#8c6bcd';const points=side===1?`${cx},${cy-4} ${cx-3.5},${cy+3} ${cx+3.5},${cy+3}`:`${cx},${cy+4} ${cx-3.5},${cy-3} ${cx+3.5},${cy-3}`;svg+=`<polygon points="${points}" fill="${color}" stroke="white" stroke-width=".7"><title>${side===1?'Buy':'Sell'} fill: ${fill[2]} lots at ${fill[1]}</title></polygon>`;}
  svg+=`<line class="axisline" x1="${p.x(replay.events[index].t)}" y1="${p.margin.top}" x2="${p.x(replay.events[index].t)}" y2="${p.height-p.margin.bottom}" stroke-dasharray="2 4"/></svg>`;$('market-chart').innerHTML=svg;
  const equityDomain=computeDomain([0,...Object.keys(LABELS).flatMap(id=>replay.strategies[id].frames.slice(0,index+1).map(f=>f.pnl))],.15);
  const eq=chartShell($('equity-chart'),equityDomain);let eqSvg=eq.markup;
  for(const id of Object.keys(LABELS)){const values=replay.strategies[id].frames.map(f=>f.pnl);eqSvg+=`<path d="${timePath(values,eq.x,eq.y)}" fill="none" stroke="${COLORS[id]}" stroke-width="${id===policy?2.2:1.5}" opacity="1" stroke-linejoin="round"/>`;}
  eqSvg+='</svg>';$('equity-chart').innerHTML=eqSvg;
}
$('scenario').addEventListener('change',e=>loadScenario(e.target.value));
document.querySelectorAll('#policy-switch button').forEach(b=>b.addEventListener('click',()=>setPolicy(b.dataset.policy)));
$('scrub').addEventListener('input',e=>{pause();index=clampIndex(Number(e.target.value),replay.events.length);render();});
$('prev').addEventListener('click',()=>{pause();index=clampIndex(index-1,replay.events.length);render();});
$('next').addEventListener('click',()=>{pause();index=clampIndex(index+1,replay.events.length);render();});
$('play').addEventListener('click',()=>{if(!replay)return;if(playing){pause();return;}if(index===replay.events.length-1)index=0;playing=true;render();scheduleTick();});
function scheduleTick(){animationId=setTimeout(tick,80/Number($('speed').value));}
function tick(){animationId=0;if(!playing)return;index=clampIndex(index+1,replay.events.length);if(index===replay.events.length-1)playing=false;render();if(playing)scheduleTick();}
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});
const observer=new ResizeObserver(()=>{if(replay)renderCharts();});observer.observe($('market-chart'));observer.observe($('equity-chart'));
document.querySelectorAll('.sidebar nav a').forEach(a=>a.addEventListener('click',()=>{document.querySelectorAll('.nav-item').forEach(b=>b.classList.toggle('active',b===a));}));
(async()=>{try{manifest=await fetchJson('./data/manifest.json');if(manifest.schema!==1)throw new Error('Unsupported replay format.');$('scenario').replaceChildren();for(const s of manifest.scenarios){const o=document.createElement('option');o.value=s.id;o.textContent=s.label;$('scenario').append(o);}renderEvidence();await loadScenario('normal');}catch(error){showError(error);}})();
