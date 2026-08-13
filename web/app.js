const $ = (q) => document.querySelector(q);
let latestState = {board: [], boards: {}};
let editors = {friendly: [], opponent: []};

document.querySelectorAll('.tab').forEach(button => button.onclick = () => {
  document.querySelectorAll('.tab,.view').forEach(el => el.classList.remove('active'));
  button.classList.add('active'); $(`#${button.dataset.view}`).classList.add('active');
  if (button.dataset.view === 'cards') loadCards();
});

const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = value => `${(value * 100).toFixed(1)}%`;
const keywordNames = {taunt:'嘲讽',divine_shield:'圣盾',poisonous:'剧毒',venomous:'烈毒',windfury:'风怒',mega_windfury:'超级风怒',reborn:'复生',deathrattle:'亡语'};

function minionHtml(m) {
  const keys = (m.keywords || []).map(k => keywordNames[k] || k).join(' · ');
  return `<div class="minion"><div><strong>${esc(m.name || m.name_en || m.card_id)}</strong><div class="keywords">等级 ${m.tier || '?'}${keys ? ' · '+esc(keys) : ''}</div></div><div class="minion-stats">${m.attack || 0} / ${m.health || 0}</div></div>`;
}

async function refreshState() {
  try {
    const response = await fetch('/api/state'); latestState = await response.json();
    $('#connection').textContent = latestState.log_found ? 'Power.log 实时读取中' : '等待炉石日志';
    $('#connection').className = `status ${latestState.log_found ? 'ok' : 'waiting'}`;
    $('#build').textContent = latestState.card_build; $('#player').textContent = latestState.local_player_id || '未识别';
    $('#entities').textContent = latestState.entity_count; $('#reconnects').textContent = latestState.reconnect_snapshots || 0;
    $('#log-path').textContent = latestState.log_found ? latestState.log_path : '没有找到 /Applications/Hearthstone/Logs/Hearthstone_*/Power.log';
    $('#board').innerHTML = latestState.board.length ? latestState.board.map(minionHtml).join('') : '尚未识别到本方场面';
    $('#board').classList.toggle('empty', !latestState.board.length);
    $('#seen').innerHTML = latestState.seen.length ? latestState.seen.slice(0,80).map(c => `<div class="seen-item"><span>${esc(c.name || c.card_id)}</span><strong>× ${c.count}</strong></div>`).join('') : '等待日志事件';
    const other = Object.entries(latestState.boards || {}).filter(([id,b]) => Number(id)!==latestState.local_player_id && b.length);
    $('#detected-boards').innerHTML = other.length ? other.map(([id,b]) => `<div class="detected-row"><span>控制者 ${id} · ${b.length} 个随从</span><button onclick="useBoard('opponent','${id}')">复制为对手</button></div>`).join('') : '<div class="empty">当前未检测到其他完整场面</div>';
  } catch (error) { $('#connection').textContent='本地服务未连接'; $('#connection').className='status error'; }
}

window.useBoard = (side, id) => { editors[side] = (latestState.boards[id] || []).map(x=>({...x})); renderEditor(side); document.querySelector('[data-view="simulator"]').click(); };
$('#copy-friendly').onclick = () => { editors.friendly = latestState.board.map(x=>({...x})); renderEditor('friendly'); document.querySelector('[data-view="simulator"]').click(); };

async function loadCards() {
  const q=encodeURIComponent($('#card-query').value), tier=$('#card-tier').value, race=encodeURIComponent($('#card-race').value);
  const data=await fetch(`/api/cards?q=${q}&tier=${tier}&race=${race}`).then(r=>r.json());
  $('#card-summary').textContent=`数据 build ${data.build} · ${data.cards.length} 张池内随从`;
  $('#card-grid').innerHTML=data.cards.map(c=>`<article class="card"><h3>${esc(c.name)}</h3><div class="en">${esc(c.name_en)} · ${esc(c.card_id)}</div><div class="stats">等级 ${c.tier}　${c.attack} / ${c.health}</div><div>${(c.races||[]).map(r=>`<span class="pill">${esc(r)}</span>`).join('')}</div><p>${c.text || '—'}</p></article>`).join('');
}
for(let i=1;i<=7;i++) $('#card-tier').insertAdjacentHTML('beforeend',`<option value="${i}">${i} 级</option>`);
['#card-query','#card-race'].forEach(q=>$(q).addEventListener('input',()=>setTimeout(loadCards,100))); $('#card-tier').onchange=loadCards;

function renderEditor(side) {
  const root=$(`#${side}-editor`); root.innerHTML=editors[side].map((m,i)=>`<div class="editor-row"><input value="${esc(m.name||m.card_id||'随从')}" data-key="name"><input type="number" value="${m.attack||0}" data-key="attack" title="攻击"><input type="number" value="${m.health||1}" data-key="health" title="生命"><button data-remove="${i}">×</button></div>`).join('') || '<div class="empty">尚未添加随从</div>';
  root.querySelectorAll('.editor-row').forEach((row,i)=>row.querySelectorAll('input').forEach(input=>input.oninput=()=>editors[side][i][input.dataset.key]=input.type==='number'?Number(input.value):input.value));
  root.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{editors[side].splice(Number(b.dataset.remove),1);renderEditor(side)});
}
document.querySelectorAll('[data-add]').forEach(b=>b.onclick=()=>{const side=b.dataset.add;if(editors[side].length<7){editors[side].push({name:'随从',attack:1,health:1,tier:1});renderEditor(side)}});
$('#run-simulation').onclick=async()=>{
  const payload={friendly:editors.friendly,opponent:editors.opponent,iterations:Number($('#iterations').value),seed:Number($('#seed').value)};
  const result=await fetch('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}).then(r=>r.json());
  $('#result').classList.remove('hidden'); $('#result').innerHTML=`<div class="rates"><div class="rate win"><span>胜</span><strong>${pct(result.win)}</strong></div><div class="rate tie"><span>平</span><strong>${pct(result.tie)}</strong></div><div class="rate loss"><span>负</span><strong>${pct(result.loss)}</strong></div></div><p>机制覆盖率：<b>${pct(result.coverage)}</b> · ${result.iterations} 次 · seed ${result.seed}</p><p class="muted">${result.approximate?'近似结果；未完整支持：'+result.unsupported_cards.map(esc).join('、'):'当前输入只使用已支持机制。'}</p>`;
};
renderEditor('friendly'); renderEditor('opponent'); refreshState(); setInterval(refreshState,1000);
