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
  body{background:#0a0e1a;color:#e0e6f0;font-family:'Segoe UI',sans-serif;padding:24px}
  h1{text-align:center;color:#c89b3c;font-size:1.6rem;margin-bottom:8px;letter-spacing:2px;text-transform:uppercase}
  #date{text-align:center;color:#7a8ca0;font-size:.85rem;margin-bottom:24px}
  #loading,#error{text-align:center;color:#7a8ca0;padding:48px}
  #error{color:#e05c5c}
  .league-group{margin-bottom:32px}
  .league-title{font-size:.75rem;font-weight:700;letter-spacing:3px;text-transform:uppercase;color:#c89b3c;border-bottom:1px solid #1e2d40;padding-bottom:8px;margin-bottom:12px}
  .match{display:flex;align-items:center;justify-content:space-between;background:#0f1829;border:1px solid #1e2d40;border-radius:8px;padding:14px 20px;margin-bottom:8px;cursor:pointer;transition:border-color .15s,background .15s}
  .match:hover{border-color:#3a5a7a;background:#121e30}
  .match.live{border-color:#c89b3c}
  .match.completed{opacity:.8}
  .team{display:flex;align-items:center;gap:10px;width:38%}
  .team.right{flex-direction:row-reverse;text-align:right}
  .team-code{font-size:1rem;font-weight:700;color:#e0e6f0;min-width:36px}
  .team-name{font-size:.8rem;color:#7a8ca0}
  .score{display:flex;align-items:center;gap:12px;font-size:1.4rem;font-weight:700}
  .score-num{min-width:24px;text-align:center}
  .score-sep{color:#3a4a5c;font-size:1rem}
  .status{font-size:.65rem;text-align:center;text-transform:uppercase;letter-spacing:1px;color:#7a8ca0;margin-top:4px}
  .status.live{color:#c89b3c}
  .winner{color:#c8e063}
  .datetime{font-size:.7rem;color:#4a5a6c;text-align:center;margin-top:2px}
  .no-matches{text-align:center;color:#7a8ca0;padding:48px}

  /* Modal */
  .modal-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.75);z-index:100;overflow-y:auto;padding:24px}
  .modal-bg.open{display:flex;align-items:flex-start;justify-content:center}
  .modal{background:#0f1829;border:1px solid #1e2d40;border-radius:12px;width:100%;max-width:900px;padding:24px;position:relative}
  .modal-close{position:absolute;top:16px;right:16px;background:none;border:none;color:#7a8ca0;font-size:1.4rem;cursor:pointer;line-height:1}
  .modal-close:hover{color:#e0e6f0}
  .modal-header{text-align:center;margin-bottom:20px}
  .modal-teams{font-size:1.3rem;font-weight:700;margin-bottom:4px}
  .modal-series{font-size:.8rem;color:#7a8ca0}
  .tabs{display:flex;gap:6px;margin-bottom:20px;flex-wrap:wrap}
  .tab{padding:6px 14px;border-radius:6px;border:1px solid #1e2d40;background:none;color:#7a8ca0;font-size:.8rem;cursor:pointer;transition:all .15s}
  .tab:hover{border-color:#3a5a7a;color:#e0e6f0}
  .tab.active{background:#c89b3c;border-color:#c89b3c;color:#0a0e1a;font-weight:700}
  .tab.aggregate{border-style:dashed}
  .tab-content{display:none}
  .tab-content.active{display:block}
  .game-teams{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media(max-width:600px){.game-teams{grid-template-columns:1fr}}
  .team-box{background:#0a0e1a;border:1px solid #1e2d40;border-radius:8px;overflow:hidden}
  .team-box-header{padding:10px 14px;font-weight:700;font-size:.85rem;display:flex;align-items:center;gap:8px;background:#121e30}
  .team-box-header .win-badge{font-size:.65rem;background:#c8e063;color:#0a0e1a;padding:2px 6px;border-radius:4px;font-weight:700}
  table{width:100%;border-collapse:collapse;font-size:.78rem}
  th{padding:6px 10px;text-align:left;color:#4a5a6c;font-weight:600;border-bottom:1px solid #1e2d40;white-space:nowrap}
  td{padding:6px 10px;border-bottom:1px solid #0f1829;white-space:nowrap}
  tr:last-child td{border-bottom:none}
  .role-icon{font-size:.7rem;color:#4a5a6c;min-width:28px}
  .kda-ratio{color:#c89b3c;font-weight:600}
  .loading-box{text-align:center;padding:32px;color:#7a8ca0}
</style>
</head>
<body>
<h1>LoL Esports Scoreboard</h1>
<div id="date"></div>
<div id="content"><div id="loading">Loading matches...</div></div>

<div class="modal-bg" id="modal-bg">
  <div class="modal">
    <button class="modal-close" onclick="closeModal()">&#x2715;</button>
    <div class="modal-header">
      <div class="modal-teams" id="modal-title"></div>
      <div class="modal-series" id="modal-series"></div>
    </div>
    <div class="tabs" id="modal-tabs"></div>
    <div id="modal-body"></div>
  </div>
</div>

<script>
const ROLES = {top:'Top',jungle:'Jng',mid:'Mid',middle:'Mid',bot:'ADC',adc:'ADC',bottom:'ADC',support:'Sup',utility:'Sup'};

document.getElementById('date').textContent = new Date().toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'numeric'});

function fmtDatetime(iso){
  const d = new Date(iso);
  return d.toLocaleDateString('en-US',{month:'short',day:'numeric'}) + ' · ' +
         d.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'});
}

function kda(k,d,a){
  const ratio = (k+a)/Math.max(d,1);
  return ratio.toFixed(2);
}

function playerRow(p){
  const role = ROLES[p.role] || p.role || '—';
  return `<tr>
    <td class="role-icon">${role}</td>
    <td>${p.name}</td>
    <td>${p.champion}</td>
    <td>${p.kills}/${p.deaths}/${p.assists}</td>
    <td class="kda-ratio">${kda(p.kills,p.deaths,p.assists)}</td>
  </tr>`;
}

function teamBox(team){
  const winBadge = team.win ? '<span class="win-badge">WIN</span>' : '';
  const rows = (team.players||[]).map(playerRow).join('');
  return `<div class="team-box">
    <div class="team-box-header">${team.code} — ${team.name} ${winBadge}</div>
    <table>
      <thead><tr><th>Lane</th><th>Player</th><th>Champion</th><th>K/D/A</th><th>KDA</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  </div>`;
}

function renderTab(content, id){
  const el = document.getElementById('modal-body');
  el.querySelectorAll('.tab-content').forEach(t=>t.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  document.querySelector(`.tab[data-tab="${id}"]`).classList.add('active');
  el.querySelector(`#tab-${id}`).classList.add('active');
}

async function openModal(eventId, titleText, seriesText){
  document.getElementById('modal-title').textContent = titleText;
  document.getElementById('modal-series').textContent = seriesText;
  document.getElementById('modal-tabs').innerHTML = '';
  document.getElementById('modal-body').innerHTML = '<div class="loading-box">Loading box scores...</div>';
  document.getElementById('modal-bg').classList.add('open');

  let data;
  try {
    const res = await fetch(`/esports/event/${eventId}/boxscore`);
    data = await res.json();
  } catch(e){
    document.getElementById('modal-body').innerHTML = '<div class="loading-box">Failed to load box scores.</div>';
    return;
  }

  const tabs = document.getElementById('modal-tabs');
  const body = document.getElementById('modal-body');
  let tabsHtml = '';
  let contentsHtml = '';

  // Individual game tabs
  (data.games||[]).forEach((g,i)=>{
    const id = `game${g.number}`;
    const label = `Game ${g.number}`;
    tabsHtml += `<button class="tab${i===0?' active':''}" data-tab="${id}" onclick="renderTab(null,'${id}')">${label}</button>`;
    const inner = g.state==='completed'
      ? `<div class="game-teams">${(g.teams||[]).map(teamBox).join('')}</div>`
      : `<div class="loading-box">Not yet played</div>`;
    contentsHtml += `<div class="tab-content${i===0?' active':''}" id="tab-${id}">${inner}</div>`;
  });

  // Aggregate tabs
  if(data.combined?.maps_1_2){
    const id = 'agg12';
    tabsHtml += `<button class="tab aggregate" data-tab="${id}" onclick="renderTab(null,'${id}')">Maps 1+2</button>`;
    const inner = `<div class="game-teams">${data.combined.maps_1_2.map(teamBox).join('')}</div>`;
    contentsHtml += `<div class="tab-content" id="tab-${id}">${inner}</div>`;
  }
  if(data.combined?.maps_1_3){
    const id = 'agg13';
    tabsHtml += `<button class="tab aggregate" data-tab="${id}" onclick="renderTab(null,'${id}')">Maps 1-3</button>`;
    const inner = `<div class="game-teams">${data.combined.maps_1_3.map(teamBox).join('')}</div>`;
    contentsHtml += `<div class="tab-content" id="tab-${id}">${inner}</div>`;
  }

  tabs.innerHTML = tabsHtml;
  body.innerHTML = contentsHtml;
}

function closeModal(){
  document.getElementById('modal-bg').classList.remove('open');
}
document.getElementById('modal-bg').addEventListener('click', e=>{
  if(e.target===document.getElementById('modal-bg')) closeModal();
});

async function load(){
  try{
    const res = await fetch('/esports/schedule/today');
    const {matches} = await res.json();
    const content = document.getElementById('content');
    if(!matches.length){
      content.innerHTML='<div class="no-matches">No matches scheduled for today.</div>';
      return;
    }
    const byLeague={};
    for(const m of matches){
      if(!byLeague[m.league]) byLeague[m.league]=[];
      byLeague[m.league].push(m);
    }
    let html='';
    for(const [league,lms] of Object.entries(byLeague)){
      html+=`<div class="league-group"><div class="league-title">${league}</div>`;
      for(const m of lms){
        const isLive=m.state==='inProgress';
        const isDone=m.state==='completed';
        const aWin=isDone&&m.team_a.wins>m.team_b.wins;
        const bWin=isDone&&m.team_b.wins>m.team_a.wins;
        const boLabel=m.best_of>1?`BO${m.best_of}`:'';
        const title=`${m.team_a.code} vs ${m.team_b.code}`;
        const series=`${boLabel} · ${m.league}`;
        html+=`<div class="match ${isLive?'live':isDone?'completed':''}"
          onclick="openModal('${m.event_id}','${title}','${series}')">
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
            <div class="status ${isLive?'live':''}">${isLive?'● LIVE':isDone?'Final':boLabel}</div>
            <div class="datetime">${fmtDatetime(m.start_time)}</div>
          </div>
          <div class="team right">
            <span class="team-code ${bWin?'winner':''}">${m.team_b.code}</span>
            <span class="team-name">${m.team_b.name}</span>
          </div>
        </div>`;
      }
      html+='</div>';
    }
    content.innerHTML=html;
  }catch(e){
    document.getElementById('content').innerHTML='<div id="error">Failed to load matches.</div>';
  }
}

load();
setInterval(load,60000);
</script>
</body>
</html>"""


@router.get("/scoreboard", response_class=HTMLResponse)
async def scoreboard():
    return HTML
