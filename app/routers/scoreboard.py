from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LoL Esports Scoreboard</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:#08071a;color:#e2dfff;font-family:'Segoe UI',sans-serif;padding:24px}
  h1{text-align:center;color:#8b7aff;font-size:1.6rem;margin-bottom:8px;letter-spacing:2px;text-transform:uppercase}
  #date{text-align:center;color:#5c5490;font-size:.85rem;margin-bottom:24px}
  #loading,#error{text-align:center;color:#5c5490;padding:48px}
  #error{color:#e05c8a}
  .league-group{margin-bottom:32px}
  .league-title{font-size:.75rem;font-weight:700;letter-spacing:3px;text-transform:uppercase;
    color:#6250F8;border-bottom:1px solid #2a2450;padding-bottom:8px;margin-bottom:12px}
  .match{display:flex;align-items:center;justify-content:space-between;
    background:#100e26;border:1px solid #2a2450;border-radius:8px;
    padding:14px 20px;margin-bottom:8px;cursor:pointer;transition:border-color .15s,background .15s}
  .match:hover{border-color:#6250F8;background:#15122e}
  .match.live{border-color:#6250F8;box-shadow:0 0 12px rgba(98,80,248,.25)}
  .match.completed{opacity:.85}
  .team{display:flex;align-items:center;gap:10px;width:38%}
  .team.right{flex-direction:row-reverse;text-align:right}
  .team-code{font-size:1rem;font-weight:700;color:#e2dfff;min-width:36px}
  .team-name{font-size:.8rem;color:#5c5490}
  .score{display:flex;align-items:center;gap:12px;font-size:1.4rem;font-weight:700}
  .score-num{min-width:24px;text-align:center}
  .score-sep{color:#2a2450;font-size:1rem}
  .match-status{font-size:.65rem;text-align:center;text-transform:uppercase;letter-spacing:1px;color:#5c5490;margin-top:4px}
  .match-status.live{color:#8b7aff}
  .winner{color:#7dff89}
  .datetime{font-size:.7rem;color:#3d3660;text-align:center;margin-top:2px}
  .no-matches{text-align:center;color:#5c5490;padding:48px}

  /* Modal */
  .modal-bg{display:none;position:fixed;inset:0;background:rgba(4,3,14,.85);z-index:100;overflow-y:auto;padding:24px}
  .modal-bg.open{display:flex;align-items:flex-start;justify-content:center}
  .modal{background:#100e26;border:1px solid #2a2450;border-radius:12px;width:100%;max-width:920px;padding:24px;position:relative}
  .modal-close{position:absolute;top:16px;right:16px;background:none;border:none;color:#5c5490;font-size:1.4rem;cursor:pointer;line-height:1}
  .modal-close:hover{color:#e2dfff}
  .modal-header{text-align:center;margin-bottom:20px}
  .modal-teams{font-size:1.3rem;font-weight:700;margin-bottom:4px;color:#e2dfff}
  .modal-meta{font-size:.8rem;color:#5c5490;display:flex;align-items:center;justify-content:center;gap:10px}
  .live-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#6250F8;
    box-shadow:0 0 6px #6250F8;animation:pulse 1.2s ease-in-out infinite}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
  .live-label{color:#8b7aff;font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:1px}
  .refresh-ts{font-size:.7rem;color:#3d3660}

  .tabs{display:flex;gap:6px;margin-bottom:20px;flex-wrap:wrap}
  .tab{padding:6px 14px;border-radius:6px;border:1px solid #2a2450;background:none;
    color:#5c5490;font-size:.8rem;cursor:pointer;transition:all .15s}
  .tab:hover{border-color:#6250F8;color:#e2dfff}
  .tab.active{background:#6250F8;border-color:#6250F8;color:#fff;font-weight:700}
  .tab.live-tab{border-color:#6250F8;color:#8b7aff}
  .tab.aggregate{border-style:dashed}
  .tab-content{display:none}
  .tab-content.active{display:block}

  .game-teams{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media(max-width:620px){.game-teams{grid-template-columns:1fr}}
  .team-box{background:#08071a;border:1px solid #2a2450;border-radius:8px;overflow:hidden}
  .team-box-header{padding:10px 14px;font-weight:700;font-size:.85rem;
    display:flex;align-items:center;justify-content:space-between;background:#0e0c22}
  .win-badge{font-size:.65rem;background:#7dff89;color:#08071a;padding:2px 8px;border-radius:4px;font-weight:800}
  .loss-badge{font-size:.65rem;background:#3a2040;color:#e05c8a;padding:2px 8px;border-radius:4px;font-weight:800;border:1px solid #e05c8a}
  table{width:100%;border-collapse:collapse;font-size:.78rem}
  th{padding:6px 10px;text-align:left;color:#3d3660;font-weight:600;border-bottom:1px solid #1e1a3a;white-space:nowrap}
  td{padding:5px 10px;border-bottom:1px solid #100e26;color:#c8c4f0;vertical-align:middle}
  tr:last-child td{border-bottom:none}
  tr:hover td{background:#0f0d28}
  .champ-icons{display:flex;gap:3px;align-items:center}
  .champ-icon{width:30px;height:30px;border-radius:4px;display:block;flex-shrink:0}
  .loading-box{text-align:center;padding:32px;color:#5c5490}
  .error-box{text-align:center;padding:32px;color:#e05c8a;font-size:.85rem}
  .not-played{text-align:center;padding:24px;color:#3d3660;font-size:.85rem}
</style>
</head>
<body>
<h1>LoL Esports Scoreboard</h1>
<div id="date"></div>
<div id="content"><div id="loading">Loading matches…</div></div>

<div class="modal-bg" id="modal-bg">
  <div class="modal">
    <button class="modal-close" onclick="closeModal()">&#x2715;</button>
    <div class="modal-header">
      <div class="modal-teams" id="modal-title"></div>
      <div class="modal-meta">
        <span id="modal-series"></span>
        <span id="modal-live-badge" style="display:none">
          <span class="live-dot"></span>
          <span class="live-label">Live</span>
        </span>
        <span class="refresh-ts" id="modal-refresh-ts"></span>
      </div>
    </div>
    <div class="tabs" id="modal-tabs"></div>
    <div id="modal-body"></div>
  </div>
</div>

<script>
let ddVersion = '15.10.1';
(async () => {
  try {
    const r = await fetch('https://ddragon.leagueoflegends.com/api/versions.json');
    const v = await r.json();
    if (v?.[0]) ddVersion = v[0];
  } catch(e) {}
})();

document.getElementById('date').textContent = new Date().toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'numeric'});

function fmtDatetime(iso){
  const d = new Date(iso);
  return d.toLocaleDateString('en-US',{month:'short',day:'numeric'}) + ' · ' + d.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'});
}

function champIcon(id){
  return `<img class="champ-icon" src="https://ddragon.leagueoflegends.com/cdn/${ddVersion}/img/champion/${id}.png" alt="${id}" title="${id}" onerror="this.style.display='none'">`;
}

function champIcons(p){
  const list = p.champions?.length ? p.champions : (p.champion ? [p.champion] : []);
  return `<div class="champ-icons">${list.filter(Boolean).map(champIcon).join('')}</div>`;
}

function playerRow(p, statsAvailable){
  const kda = statsAvailable
    ? `${p.kills}/${p.deaths}/${p.assists}`
    : `<span style="color:#3d3660">—</span>`;
  return `<tr>
    <td style="width:${(p.champions?.length||1)*34}px">${champIcons(p)}</td>
    <td>${p.name||'—'}</td>
    <td style="color:#a89fff;white-space:nowrap">${kda}</td>
  </tr>`;
}

function teamBox(team, statsAvailable=true){
  let badge = '';
  if (team.win === true) badge = '<span class="win-badge">WIN</span>';
  else if (team.win === false) badge = '<span class="loss-badge">LOSS</span>';
  const rows = team.players?.length
    ? team.players.map(p => playerRow(p, statsAvailable)).join('')
    : '<tr><td colspan="3" style="text-align:center;color:#3d3660;padding:16px">No data</td></tr>';
  const notice = !statsAvailable
    ? `<div style="font-size:11px;color:#3d3660;text-align:center;padding:4px 0 2px">Live stats not tracked for this game</div>`
    : '';
  return `<div class="team-box">
    <div class="team-box-header"><span>${team.code} — ${team.name}</span>${badge}</div>
    ${notice}
    <table>
      <thead><tr><th></th><th>Player</th><th>K/D/A</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </div>`;
}

function activateTab(id){
  document.querySelectorAll('.tab-content').forEach(t=>t.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  document.querySelector(`.tab[data-tab="${id}"]`)?.classList.add('active');
  document.getElementById('tab-'+id)?.classList.add('active');
}

// --- Modal state ---
let modalEventId = null;
let liveInterval = null;
let activeTabId = null;

function renderBoxScore(data){
  const isLive = data.live;
  document.getElementById('modal-live-badge').style.display = isLive ? 'inline-flex' : 'none';
  document.getElementById('modal-refresh-ts').textContent = isLive
    ? 'Updated ' + new Date().toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit',second:'2-digit'})
    : '';

  const tabs = document.getElementById('modal-tabs');
  const body = document.getElementById('modal-body');
  const prevTab = activeTabId;

  // Auto-follow the live game: if the live game changed (or none was selected),
  // switch to whichever game is currently in progress.
  const liveGameId = data.games.find(g => g.live) ? `game${data.games.find(g => g.live).number}` : null;
  const prevTabWasLive = prevTab && data.games.some(g => g.live && `game${g.number}` === prevTab);
  const targetTab = liveGameId && !prevTabWasLive ? liveGameId : (prevTab || 'game1');

  let tabsHtml = '', contentsHtml = '';
  data.games.forEach((g, i) => {
    const id = `game${g.number}`;
    const isGameLive = g.live;
    const defaultActive = targetTab === id || (!prevTab && i === 0 && !liveGameId);
    tabsHtml += `<button class="tab${defaultActive?' active':''}${isGameLive?' live-tab':''}" data-tab="${id}" onclick="setTab('${id}')">
      Game ${g.number}${isGameLive?' ●':''}
    </button>`;
    const statsAvailable = g.stats_available !== false;
    const inner = (g.state==='completed'||g.state==='inProgress') && g.teams?.length
      ? `<div class="game-teams">${g.teams.map(t => teamBox(t, statsAvailable)).join('')}</div>`
      : `<div class="not-played">Not yet played</div>`;
    contentsHtml += `<div class="tab-content${defaultActive?' active':''}" id="tab-${id}">${inner}</div>`;
  });

  if(data.combined?.maps_1_2){
    const active = prevTab === 'agg12';
    tabsHtml += `<button class="tab aggregate${active?' active':''}" data-tab="agg12" onclick="setTab('agg12')">Maps 1+2</button>`;
    contentsHtml += `<div class="tab-content${active?' active':''}" id="tab-agg12"><div class="game-teams">${data.combined.maps_1_2.map(t => teamBox(t)).join('')}</div></div>`;
  }
  if(data.combined?.maps_1_3){
    const active = prevTab === 'agg13';
    tabsHtml += `<button class="tab aggregate${active?' active':''}" data-tab="agg13" onclick="setTab('agg13')">Maps 1-3</button>`;
    contentsHtml += `<div class="tab-content${active?' active':''}" id="tab-agg13"><div class="game-teams">${data.combined.maps_1_3.map(t => teamBox(t)).join('')}</div></div>`;
  }

  tabs.innerHTML = tabsHtml;
  body.innerHTML = contentsHtml;
}

function setTab(id){
  activeTabId = id;
  activateTab(id);
}

async function fetchBoxScore(){
  if(!modalEventId) return;
  try {
    const res = await fetch(`/esports/event/${modalEventId}/boxscore`);
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail||'API error');
    renderBoxScore(data);
    // Keep polling if still live
    if(!data.live && liveInterval){
      clearInterval(liveInterval);
      liveInterval = null;
    }
  } catch(e) {
    document.getElementById('modal-refresh-ts').textContent = 'Refresh failed';
  }
}

async function openModal(eventId, titleText, seriesText, isLive){
  modalEventId = eventId;
  activeTabId = null;
  if(liveInterval){ clearInterval(liveInterval); liveInterval = null; }

  document.getElementById('modal-title').textContent = titleText;
  document.getElementById('modal-series').textContent = seriesText;
  document.getElementById('modal-live-badge').style.display = 'none';
  document.getElementById('modal-refresh-ts').textContent = '';
  document.getElementById('modal-tabs').innerHTML = '';
  document.getElementById('modal-body').innerHTML = '<div class="loading-box">Loading box scores…</div>';
  document.getElementById('modal-bg').classList.add('open');

  if(!eventId){
    document.getElementById('modal-body').innerHTML = '<div class="error-box">No event ID available.</div>';
    return;
  }

  let data;
  try {
    const res = await fetch(`/esports/event/${eventId}/boxscore`);
    data = await res.json();
    if(!res.ok) throw new Error(data.detail||'API error');
  } catch(e) {
    document.getElementById('modal-body').innerHTML = `<div class="error-box">Failed to load: ${e.message}</div>`;
    return;
  }

  if(!data.games?.length){
    document.getElementById('modal-body').innerHTML = '<div class="error-box">No game data returned.</div>';
    return;
  }

  renderBoxScore(data);

  // Auto-refresh every 30s while match is live
  if(isLive || data.live){
    liveInterval = setInterval(fetchBoxScore, 30000);
  }
}

function closeModal(){
  document.getElementById('modal-bg').classList.remove('open');
  if(liveInterval){ clearInterval(liveInterval); liveInterval = null; }
  modalEventId = null;
  activeTabId = null;
}

document.getElementById('modal-bg').addEventListener('click', e => {
  if(e.target === document.getElementById('modal-bg')) closeModal();
});

async function load(){
  try {
    const res = await fetch('/esports/schedule/today');
    const {matches} = await res.json();
    const content = document.getElementById('content');
    if(!matches.length){
      content.innerHTML = '<div class="no-matches">No matches scheduled for today.</div>';
      return;
    }
    const byLeague = {};
    for(const m of matches){
      if(!byLeague[m.league]) byLeague[m.league] = [];
      byLeague[m.league].push(m);
    }
    let html = '';
    for(const [league, lms] of Object.entries(byLeague)){
      html += `<div class="league-group"><div class="league-title">${league}</div>`;
      for(const m of lms){
        const isLive = m.state==='inProgress';
        // Treat as done if the API says completed OR if wins are recorded
        // (some leagues e.g. LCK Challengers leave state as "unstarted" after games finish)
        const hasWins = m.team_a.wins > 0 || m.team_b.wins > 0;
        const isDone = m.state==='completed' || (!isLive && hasWins);
        const aWin = isDone && m.team_a.wins > m.team_b.wins;
        const bWin = isDone && m.team_b.wins > m.team_a.wins;
        const boLabel = m.best_of > 1 ? `BO${m.best_of}` : '';
        html += `<div class="match ${isLive?'live':isDone?'completed':''}"
          onclick="openModal('${m.event_id}','${m.team_a.code} vs ${m.team_b.code}','${boLabel} · ${m.league}',${isLive})">
          <div class="team">
            <span class="team-code ${aWin?'winner':''}">${m.team_a.code}</span>
            <span class="team-name">${m.team_a.name}</span>
          </div>
          <div>
            <div class="score">
              <span class="score-num ${aWin?'winner':''}">${isDone||isLive?m.team_a.wins:''}</span>
              <span class="score-sep">${isDone||isLive?':':'vs'}</span>
              <span class="score-num ${bWin?'winner':''}">${isDone||isLive?m.team_b.wins:''}</span>
            </div>
            <div class="match-status ${isLive?'live':''}">${isLive?'● LIVE':isDone?'Final':boLabel}</div>
            <div class="datetime">${fmtDatetime(m.start_time)}</div>
          </div>
          <div class="team right">
            <span class="team-code ${bWin?'winner':''}">${m.team_b.code}</span>
            <span class="team-name">${m.team_b.name}</span>
          </div>
        </div>`;
      }
      html += '</div>';
    }
    content.innerHTML = html;
  } catch(e){
    document.getElementById('content').innerHTML = '<div id="error">Failed to load matches.</div>';
  }
}

load();
setInterval(load, 60000);
</script>
</body>
</html>"""


@router.get("/scoreboard", response_class=HTMLResponse)
async def scoreboard():
    return HTML
