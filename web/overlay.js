const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[character]));
const imageUrl = (cardId, kind) => `/api/card-image?card_id=${encodeURIComponent(cardId)}&kind=${kind}`;

let latestState = {};
let cardPool = {};
let selectedTier = 1;
let hoveredPlace = 0;
let failedRequests = 0;
let lastSimulationKey = '';
let tooltipCardId = '';
let tileObserver = null;
let lastPoolKey = '';
let cardById = new Map();
let poolRailCollapsed = false;

const raceNames = {
  Beast:'野兽', Demon:'恶魔', Dragon:'龙', Elemental:'元素', Mech:'机械', Murloc:'鱼人',
  Naga:'纳迦', Pirate:'海盗', Quilboar:'野猪人', Undead:'亡灵', All:'融合怪', '无种族':'其他'
};
const raceOrder = ['野兽','恶魔','龙','元素','机械','鱼人','纳迦','海盗','野猪人','亡灵','融合怪','其他'];

function primaryRace(card) {
  const raw = (card.races || [])[0] || '无种族';
  return raceNames[raw] || (/^\d+$/.test(String(raw)) ? '融合怪' : String(raw));
}

function poolRow(card) {
  const cardId = esc(card.card_id);
  return `<div class="pool-card" data-card-id="${cardId}"><img class="pool-tile" data-src="${imageUrl(card.card_id, 'tile')}" alt=""><span class="pool-name">${esc(card.name || card.name_en || card.card_id)}</span><b><span>${Number(card.attack) || 0}</span>/<i>${Number(card.health) || 0}</i></b></div>`;
}

function observeVisibleTiles() {
  tileObserver?.disconnect();
  const root = $('#pool-list');
  tileObserver = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      const image = entry.target;
      if (image.dataset.src) { image.src = image.dataset.src; delete image.dataset.src; }
      tileObserver.unobserve(image);
    }
  }, {root, rootMargin:'80px 0px', threshold:0.01});
  root.querySelectorAll('img[data-src]').forEach(image => tileObserver.observe(image));
}

function renderPool() {
  const cards = cardPool[String(selectedTier)] || [];
  $('#tier-tabs').innerHTML = [1,2,3,4,5,6].map(tier => `<button class="${tier === selectedTier ? 'active' : ''}" data-tier="${tier}">${tier}本</button>`).join('');
  const groups = new Map();
  for (const card of cards) {
    const race = primaryRace(card);
    if (!groups.has(race)) groups.set(race, []);
    groups.get(race).push(card);
  }
  const ordered = [...groups].sort((a,b) => {
    const ai = raceOrder.indexOf(a[0]), bi = raceOrder.indexOf(b[0]);
    return (ai < 0 ? 99 : ai) - (bi < 0 ? 99 : bi) || a[0].localeCompare(b[0], 'zh-CN');
  });
  $('#pool-list').innerHTML = ordered.map(([race, items]) => `<section class="race-group"><h3>${esc(race)}</h3>${items.map(poolRow).join('')}</section>`).join('') || '<p class="empty">当前等级没有随从</p>';
  $('#pool-list').scrollTop = 0;
  observeVisibleTiles();
}

window.setPoolTier = tier => {
  const wanted = Math.min(6, Math.max(1, Number(tier) || 1));
  if (wanted !== selectedTier) { selectedTier = wanted; hideTooltip(); renderPool(); }
};

window.setPoolRailCollapsed = collapsed => {
  poolRailCollapsed = Boolean(collapsed);
  document.body.classList.toggle('pool-collapsed', poolRailCollapsed);
  if (poolRailCollapsed) hideTooltip();
};

function opponentCard(card) {
  const kind = card.golden ? 'golden' : 'normal';
  return `<div class="opponent-card ${card.golden ? 'is-golden' : ''}" data-card-id="${esc(card.card_id)}"><img src="${imageUrl(card.card_id, kind)}" alt="${esc(card.name || card.card_id)}"><b>${Number(card.attack) || 0}/${Number(card.health) || 0}</b></div>`;
}

function historyForPlace(place) {
  const player = (latestState.leaderboard || []).find(item => Number(item.place) === Number(place));
  if (!player || player.is_local) return {player, history:null};
  return {player, history:(latestState.opponent_history || {})[player.hero_card_id] || null};
}

function renderTopPanel() {
  const odds = $('#combat-odds');
  const board = $('#opponent-board');
  if (!hoveredPlace) { board.classList.add('hidden'); odds.classList.remove('hidden'); return; }
  odds.classList.add('hidden'); board.classList.remove('hidden');
  const {player, history} = historyForPlace(hoveredPlace);
  if (!player) board.innerHTML = '<div class="opponent-title">该玩家尚未识别</div>';
  else if (player.is_local) board.innerHTML = `<div class="opponent-title">${esc(player.hero_name)} · 这是你自己</div>`;
  else if (!history?.board?.length) board.innerHTML = `<div class="opponent-title">${hoveredPlace} 名 · ${esc(player.hero_name)}</div><div class="no-scout">尚未交战，暂无可见场面</div>`;
  else board.innerHTML = `<div class="opponent-title">${hoveredPlace} 名 · ${esc(player.hero_name)} <small>最近一次可见 · ${history.tavern_tier || player.tavern_tier || '?'} 本</small></div><div class="opponent-cards">${history.board.map(opponentCard).join('')}</div>`;
}

window.setHoveredLeaderboardPlace = place => { hoveredPlace = Number(place) || 0; hideTooltip(); renderTopPanel(); };

function showTooltip(cardId) {
  if (!cardId || cardId === tooltipCardId) return;
  tooltipCardId = cardId;
  const card = cardById.get(cardId) || {};
  const shell = $('#golden-shell');
  shell.classList.add('art');
  shell.classList.remove('full');
  $('#normal-card').src = imageUrl(cardId, 'normal');
  $('#golden-card').src = imageUrl(cardId, 'golden');
  $('#golden-card').onerror = () => { $('#golden-card').src = imageUrl(cardId, 'normal'); };
  $('#golden-tier').textContent = `${Number(card.tier) || '?'}本`;
  $('#golden-name').textContent = card.name || card.name_en || cardId;
  $('#golden-text').innerHTML = esc(card.golden_text || card.text || '').replace(/&lt;(\/?)b&gt;/g, '<$1b>').replace(/&lt;(\/?)i&gt;/g, '<$1i>').replace(/\n/g, '<br>');
  $('#golden-effect').innerHTML = `<b>${Number(card.golden_attack) || 0}/${Number(card.golden_health) || 0}</b> · ${esc(card.golden_text || card.text || '').replace(/&lt;(\/?)b&gt;/g, '<$1b>').replace(/&lt;(\/?)i&gt;/g, '<$1i>').replace(/\n/g, '<br>')}`;
  const keywordAssets = {taunt:'taunt_premium',reborn:'reborn',deathrattle:'deathrattle',poisonous:'poisonous',venomous:'venomous',divine_shield:'divine-shield'};
  $('#golden-keywords').innerHTML = (card.keywords || []).filter(keyword => keywordAssets[keyword]).map(keyword => `<img src="/assets/minion-frame/${keywordAssets[keyword]}.png" alt="">`).join('');
  $('#golden-attack').textContent = Number(card.golden_attack) || (Number(card.attack) || 0) * 2;
  $('#golden-health').textContent = Number(card.golden_health) || (Number(card.health) || 0) * 2;
  $('#card-tooltip').classList.remove('hidden');
}
function hideTooltip() { tooltipCardId = ''; $('#card-tooltip').classList.add('hidden'); }

window.setOverlayPointer = (x, y) => {
  if (x < 0 || y < 0) { hideTooltip(); return; }
  x = Number(x); y = Number(y);
  const pool = $('#pool-list');
  const poolRect = pool.getBoundingClientRect();
  if (!poolRailCollapsed && x >= poolRect.left && x <= poolRect.right && y >= poolRect.top && y <= poolRect.bottom) {
    const edge = Math.min(70, poolRect.height * .16);
    if (y < poolRect.top + edge) pool.scrollTop -= 44;
    else if (y > poolRect.bottom - edge) pool.scrollTop += 44;
  }
  const element = document.elementFromPoint(x, y);
  const tierButton = poolRailCollapsed ? null : element?.closest?.('[data-tier]');
  if (tierButton?.dataset.tier) window.setPoolTier(tierButton.dataset.tier);
  const card = poolRailCollapsed ? null : element?.closest?.('[data-card-id]');
  if (card?.dataset.cardId) showTooltip(card.dataset.cardId); else hideTooltip();
};

function setSync(kind, text) {
  const root = $('#sync'); root.className = `sync ${kind}`; root.querySelector('span').textContent = text;
}

async function updateSimulation() {
  const friendly = latestState.board || [], opponent = latestState.active_opponent?.board || [];
  const key = JSON.stringify([friendly.map(c=>[c.entity_id,c.attack,c.health]),opponent.map(c=>[c.entity_id,c.attack,c.health])]);
  if (!friendly.length || !opponent.length) { $('#combat-odds').innerHTML='<span>等待当前对手场面…</span>'; return; }
  if (key === lastSimulationKey) return;
  lastSimulationKey = key;
  try {
    const result = await fetch('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({friendly,opponent,iterations:2500,seed:20260813})}).then(r=>r.json());
    const pct = value => `${(Number(value)*100).toFixed(0)}%`;
    $('#combat-odds').innerHTML=`<div class="odd win"><span>胜</span><b>${pct(result.win)}</b></div><div class="odd tie"><span>平</span><b>${pct(result.tie)}</b></div><div class="odd loss"><span>负</span><b>${pct(result.loss)}</b></div><small>${result.approximate?`近似 · 机制覆盖 ${pct(result.coverage)}`:'本地战斗模拟'}</small>`;
  } catch (_) { $('#combat-odds').innerHTML='<span>胜率模拟暂不可用</span>'; }
}

function renderState(state) {
  latestState=state;
  if(state.loading)setSync('waiting','正在重建当前战局…');
  else if(!state.log_found)setSync('error','未找到 Power.log');
  else if(state.game_complete)setSync('waiting','本局已结束 · 等待下一局');
  else if(!state.local_player_id)setSync('waiting','日志已连接 · 等待识别玩家');
  else setSync('',state.reconnect_snapshots?`日志同步 · 已恢复 ${state.reconnect_snapshots} 次重连快照`:'日志实时同步');
  renderTopPanel(); updateSimulation();
}

async function loadPool(){
  const data=await fetch('/api/card-pool',{cache:'no-store'}).then(r=>r.json());
  const key=JSON.stringify([data.build,data.source,data.races,Object.values(data.tiers||{}).map(cards=>cards.length)]);
  const labels={current_game:'本局',previous_game:'上一局',global:'全局'};
  $('#pool-source').textContent=labels[data.source]||'全局';
  $('#pool-source').title=data.source==='previous_game'?'当前局读取失败，继续显示上一局卡池':data.source==='current_game'?'直接读取本局可用种族':'尚无上一局记录，显示当前版本全局卡池';
  $('#pool-build').textContent=data.build||'—';
  if(key===lastPoolKey)return;
  lastPoolKey=key;cardPool=data.tiers||{};
  cardById = new Map(Object.values(cardPool).flat().map(card => [card.card_id, card]));
  renderPool();
}
async function refresh(){try{const response=await fetch('/api/state',{cache:'no-store'});if(!response.ok)throw new Error();renderState(await response.json());failedRequests=0;}catch(_){if(++failedRequests>=2)setSync('error','本地服务暂时未连接');}}
loadPool().catch(()=>{$('#pool-list').innerHTML='<p class="empty">卡池加载失败</p>';});refresh();setInterval(refresh,500);setInterval(()=>loadPool().catch(()=>{}),2000);
