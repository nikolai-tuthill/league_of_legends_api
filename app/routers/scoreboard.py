import json as _json
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

# ---------------------------------------------------------------------------
# Shared CSS injected into both pages
# ---------------------------------------------------------------------------
_SHARED_CSS = """
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:#08071a;color:#e2dfff;font-family:'Segoe UI',sans-serif;padding:24px}
  h1{text-align:center;color:#8b7aff;font-size:1.6rem;margin-bottom:8px;letter-spacing:2px;text-transform:uppercase}
  #loading,#error{text-align:center;color:#9088c8;padding:48px}
  #error{color:#e05c8a}

  .tabs{display:flex;gap:6px;margin-bottom:20px;flex-wrap:wrap}
  .tab{padding:6px 14px;border-radius:6px;border:1px solid #2a2450;background:none;
    color:#9088c8;font-size:.8rem;cursor:pointer;transition:all .15s}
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
  .kills-bar{text-align:center;font-size:1.15rem;font-weight:700;color:#e2dfff;margin-bottom:14px;letter-spacing:1px}
  .kills-sep{color:#7068a0;margin:0 12px;font-weight:400}
  .win-badge{font-size:.65rem;background:#7dff89;color:#08071a;padding:2px 8px;border-radius:4px;font-weight:800}
  .loss-badge{font-size:.65rem;background:#3a2040;color:#e05c8a;padding:2px 8px;border-radius:4px;font-weight:800;border:1px solid #e05c8a}
  table{width:100%;border-collapse:collapse;font-size:.78rem}
  th{padding:6px 10px;text-align:left;color:#7068a0;font-weight:600;border-bottom:1px solid #1e1a3a;white-space:nowrap}
  td{padding:5px 10px;border-bottom:1px solid #100e26;color:#c8c4f0;vertical-align:middle}
  tr:last-child td{border-bottom:none}
  tr:hover td{background:#0f0d28}
  .champ-icons{display:flex;gap:3px;align-items:center}
  .champ-icon{width:30px;height:30px;border-radius:4px;display:block;flex-shrink:0}
  .loading-box{text-align:center;padding:32px;color:#9088c8}
  .error-box{text-align:center;padding:32px;color:#e05c8a;font-size:.85rem}
  .not-played{text-align:center;padding:24px;color:#7068a0;font-size:.85rem}

  #toast-container{position:fixed;top:20px;right:20px;z-index:200;display:flex;flex-direction:column;gap:8px;pointer-events:none;width:260px}
  .toast{background:#15122e;border:1px solid #2a2450;border-left:3px solid #8b7aff;border-radius:6px;
    padding:10px 14px;font-size:.78rem;color:#e2dfff;opacity:0;transform:translateX(20px);
    transition:opacity .25s,transform .25s;pointer-events:auto}
  .toast.toast-in{opacity:1;transform:translateX(0)}

  #mute-btn{position:fixed;bottom:20px;right:20px;z-index:200;background:#15122e;
    border:1px solid #2a2450;border-radius:6px;color:#9088c8;font-size:.75rem;
    padding:6px 12px;cursor:pointer;transition:all .15s}
  #mute-btn:hover{border-color:#6250F8;color:#e2dfff}
  #mute-btn.muted{color:#e05c8a;border-color:#e05c8a}
"""

_SHARED_JS = """
let ddVersion = '15.10.1';
(async () => {
  try {
    const r = await fetch('https://ddragon.leagueoflegends.com/api/versions.json');
    const v = await r.json();
    if (v?.[0]) ddVersion = v[0];
  } catch(e) {}
})();

const audioCtx = typeof AudioContext !== 'undefined' ? new AudioContext() : (typeof webkitAudioContext !== 'undefined' ? new webkitAudioContext() : null);
let muteAudio = false;
document.addEventListener('click', () => { if (audioCtx?.state === 'suspended') audioCtx.resume(); });

function playBeep(freq=440, duration=200, volume=0.18) {
  if (!audioCtx || muteAudio) return;
  if (audioCtx.state === 'suspended') audioCtx.resume();
  try {
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.connect(gain); gain.connect(audioCtx.destination);
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(volume, audioCtx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + duration/1000);
    osc.start(audioCtx.currentTime); osc.stop(audioCtx.currentTime + duration/1000);
  } catch(e) {}
}
function playMapEndSound() {
  if (!audioCtx || muteAudio) return;
  try {
    [[700, 0, 0.5], [500, 0.22, 0.5], [350, 0.42, 0.45]].forEach(([freq, delay, vol]) => {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain); gain.connect(audioCtx.destination);
      osc.type = 'square';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(vol, audioCtx.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + delay + 0.35);
      osc.start(audioCtx.currentTime + delay);
      osc.stop(audioCtx.currentTime + delay + 0.35);
    });
  } catch(e) {}
}
function playInhibitorSound() {
  if (!audioCtx || muteAudio) return;
  try {
    [[440, 0, 0.32], [600, 0.18, 0.32], [800, 0.34, 0.32]].forEach(([freq, delay, vol]) => {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain); gain.connect(audioCtx.destination);
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(vol, audioCtx.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + delay + 0.28);
      osc.start(audioCtx.currentTime + delay);
      osc.stop(audioCtx.currentTime + delay + 0.28);
    });
  } catch(e) {}
}

function showToast(msg, color='#8b7aff', autoClose=4000) {
  const container = document.getElementById('toast-container');
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.style.borderLeftColor = color;
  toast.textContent = msg;
  container.appendChild(toast);
  requestAnimationFrame(() => requestAnimationFrame(() => toast.classList.add('toast-in')));
  setTimeout(() => { toast.classList.remove('toast-in'); setTimeout(() => toast.remove(), 300); }, autoClose);
}

function toggleMute() {
  muteAudio = !muteAudio;
  const btn = document.getElementById('mute-btn');
  btn.textContent = muteAudio ? 'Sound: Off' : 'Sound: On';
  btn.classList.toggle('muted', muteAudio);
  if (!muteAudio && audioCtx?.state === 'suspended') audioCtx.resume();
}

function fmtDatetime(iso){
  const d = new Date(iso);
  return d.toLocaleDateString('en-US',{month:'short',day:'numeric'}) + ' · ' + d.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit'});
}
function fmtStarted(ts) {
  const d = new Date(ts);
  const isToday = d.toDateString() === new Date().toDateString();
  const time = d.toLocaleTimeString('en-US', {hour:'2-digit', minute:'2-digit'});
  const prefix = isToday ? '' : d.toLocaleDateString('en-US', {month:'short', day:'numeric'}) + ' · ';
  return 'Started · ' + prefix + time;
}

function champIcon(id){
  return `<img class="champ-icon" src="https://ddragon.leagueoflegends.com/cdn/${ddVersion}/img/champion/${id}.png" alt="${id}" title="${id}" onerror="this.style.display='none'">`;
}
function champIcons(p){
  const list = p.champions?.length ? p.champions : (p.champion ? [p.champion] : []);
  return `<div class="champ-icons">${list.filter(Boolean).map(champIcon).join('')}</div>`;
}
function playerRow(p, statsAvailable){
  const kda = statsAvailable ? `${p.kills}/${p.deaths}/${p.assists}` : `<span style="color:#7068a0">—</span>`;
  return `<tr><td style="width:${(p.champions?.length||1)*34}px">${champIcons(p)}</td><td>${p.name||'—'}</td><td style="color:#a89fff;white-space:nowrap">${kda}</td></tr>`;
}
function teamBox(team, statsAvailable=true){
  let badge = '';
  if (team.win === true) badge = '<span class="win-badge">WIN</span>';
  else if (team.win === false) badge = '<span class="loss-badge">LOSS</span>';
  const rows = team.players?.length
    ? team.players.map(p => playerRow(p, statsAvailable)).join('')
    : '<tr><td colspan="3" style="text-align:center;color:#7068a0;padding:16px">No data</td></tr>';
  const notice = !statsAvailable ? `<div style="font-size:11px;color:#7068a0;text-align:center;padding:4px 0 2px">Live stats not tracked for this game</div>` : '';
  return `<div class="team-box"><div class="team-box-header"><span>${team.code} — ${team.name}</span>${badge}</div>${notice}<table><thead><tr><th></th><th>Player</th><th>K/D/A</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function activateTab(id){
  document.querySelectorAll('.tab-content').forEach(t=>t.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  document.querySelector(`.tab[data-tab="${id}"]`)?.classList.add('active');
  document.getElementById('tab-'+id)?.classList.add('active');
}
"""

# ---------------------------------------------------------------------------
# Main scoreboard page
# ---------------------------------------------------------------------------
_SCOREBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>LoL Esports Scoreboard</title>
<style>
""" + _SHARED_CSS + """
  #date{text-align:center;color:#9088c8;font-size:.85rem;margin-bottom:24px}
  .league-group{margin-bottom:24px}
  .league-title{font-size:.75rem;font-weight:700;letter-spacing:3px;text-transform:uppercase;
    color:#6250F8;border-bottom:1px solid #2a2450;padding-bottom:8px;margin-bottom:12px}
  .section{margin-bottom:32px}
  .section-header{font-size:.7rem;font-weight:700;letter-spacing:3px;text-transform:uppercase;
    padding:6px 10px;border-radius:4px;display:inline-block;margin-bottom:16px}
  .section-header.live{background:rgba(98,80,248,.15);color:#8b7aff;border:1px solid #6250F8}
  .section-header.upcoming{background:rgba(92,84,144,.1);color:#9088c8;border:1px solid #2a2450}
  .section-header.finished{background:rgba(30,26,58,.5);color:#7068a0;border:1px solid #1e1a3a}
  .match-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px}
  @media(max-width:640px){.match-grid{grid-template-columns:1fr}}
  .match{display:flex;align-items:center;justify-content:space-between;
    background:#100e26;border:1px solid #2a2450;border-radius:8px;
    padding:14px 16px;margin-bottom:8px;cursor:pointer;transition:border-color .15s,background .15s;
    text-decoration:none;color:inherit}
  .match-grid .match{margin-bottom:0}
  .match:hover{border-color:#6250F8;background:#15122e}
  .match.live{border-color:#6250F8;box-shadow:0 0 12px rgba(98,80,248,.25)}
  .match.completed{opacity:.85}
  .team{display:flex;align-items:center;gap:8px;flex:1;min-width:0}
  .team.right{flex-direction:row-reverse;text-align:right}
  .team-code{font-size:1rem;font-weight:700;color:#e2dfff;flex-shrink:0}
  .team-name{font-size:.8rem;color:#9088c8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .center{flex-shrink:0;padding:0 12px;display:flex;flex-direction:column;align-items:center;text-align:center}
  .score{display:flex;align-items:center;justify-content:center;gap:12px;font-size:1.4rem;font-weight:700}
  .score-num{min-width:24px;text-align:center}
  .score-sep{color:#7068a0;font-size:1rem}
  .card-kills{font-size:.8rem;font-weight:600;color:#a89fff;letter-spacing:2px;margin-top:3px}
  .match-status{font-size:.65rem;text-transform:uppercase;letter-spacing:1px;color:#9088c8;margin-top:2px}
  .match-status.live{color:#8b7aff}
  .winner{color:#7dff89}
  .datetime{font-size:.7rem;color:#7068a0;margin-top:2px}
  .no-matches{text-align:center;color:#9088c8;padding:48px}
</style>
</head>
<body>
<h1>LoL Esports Scoreboard</h1>
<div id="date"></div>
<div id="content"><div id="loading">Loading matches…</div></div>
<div id="toast-container"></div>
<button id="mute-btn" onclick="toggleMute()">Sound: On</button>
<script>
""" + _SHARED_JS + """
document.getElementById('date').textContent = new Date().toLocaleDateString('en-US',{weekday:'long',year:'numeric',month:'long',day:'numeric'});

const confirmedLiveEvents = new Set();
const confirmedFinishedEvents = new Set();
const confirmedFinishedAt = {};  // eventId -> Date.now() when first marked finished
const confirmedLiveMap = {};    // eventId -> live map number
const confirmedLiveKills = {};  // eventId -> {teamCode: kills}
const confirmedLiveStart = {};  // eventId -> timestamp (ms) when first detected live
const confirmedSeriesWins = {}; // eventId -> {teamCode: wins} from box score (faster than schedule API)
const notLiveStreak = {};       // eventId -> consecutive not-live poll count (hysteresis)
const liveAgainStreak = {};     // eventId -> consecutive live polls after being marked finished
const FINISHED_GRACE_MS = 20 * 60 * 1000; // 20 minutes

// Seed from localStorage so a page refresh doesn't flash stale schedule-API data
try {
  const saved = JSON.parse(localStorage.getItem('sb_wins') || '{}');
  const savedLive = JSON.parse(localStorage.getItem('sb_live') || '[]');
  Object.assign(confirmedSeriesWins, saved);
  savedLive.forEach(id => confirmedLiveEvents.add(id));
} catch(e) {}

function _persistState() {
  try {
    localStorage.setItem('sb_wins', JSON.stringify(confirmedSeriesWins));
    localStorage.setItem('sb_live', JSON.stringify([...confirmedLiveEvents]));
  } catch(e) {}
}

let reloadTimer = null;
function scheduleReload() {
  if (reloadTimer) return;
  reloadTimer = setTimeout(() => { reloadTimer = null; load(); }, 800);
}

function buildLiveStatus(eventId) {
  const mapNum = confirmedLiveMap[eventId];
  return mapNum ? `● LIVE · Map ${mapNum}` : '● LIVE';
}

function buildKillsLine(eventId, codeA, codeB) {
  const k = confirmedLiveKills[eventId] || {};
  if (codeA && codeB && k[codeA] != null && k[codeB] != null) {
    return `${k[codeA]} — ${k[codeB]}`;
  }
  return '';
}

function markCardLive(eventId) {
  const card = document.querySelector(`.match[data-event-id="${eventId}"]`);
  if (!card) return;
  card.classList.add('live');
  card.classList.remove('completed');
  const codes = [...card.querySelectorAll('.team-code')].map(el => el.textContent.trim());
  const killsLine = card.querySelector('.card-kills');
  if (killsLine) killsLine.textContent = buildKillsLine(eventId, codes[0], codes[1]);
  const status = card.querySelector('.match-status');
  if (status) { status.textContent = buildLiveStatus(eventId); status.classList.add('live'); }
  const sep = card.querySelector('.score-sep');
  if (sep) sep.textContent = ':';
  const dt = card.querySelector('.datetime');
  if (dt && confirmedLiveStart[eventId]) dt.textContent = fmtStarted(confirmedLiveStart[eventId]);
}

async function probeMatchLive(eventId) {
  try {
    const res = await fetch(`/esports/event/${eventId}/boxscore`);
    if (!res.ok) return;
    const data = await res.json();
    if (!confirmedLiveStart[eventId] && data.series_start) {
      confirmedLiveStart[eventId] = new Date(data.series_start).getTime();
    }
    // Cache per-map wins from box score — updated before schedule API reflects them
    const wins = {};
    for (const g of (data.games || [])) {
      if (g.state === 'completed' && g.teams) {
        for (const t of g.teams) {
          if (t.win === true) wins[t.code] = (wins[t.code] || 0) + 1;
        }
      }
    }
    if (Object.keys(wins).length) confirmedSeriesWins[eventId] = wins;
    const wasLive = confirmedLiveEvents.has(eventId);
    const wasFinished = confirmedFinishedEvents.has(eventId);
    const seriesStartMs = confirmedLiveStart[eventId] || (data.series_start ? new Date(data.series_start).getTime() : 0);
    const maxSeriesMs = (data.best_of >= 5 ? 8 : 5) * 3_600_000;
    const tooOld = seriesStartMs > 0 && (Date.now() - seriesStartMs > maxSeriesMs);
    const inGrace = confirmedFinishedEvents.has(eventId) &&
      confirmedFinishedAt[eventId] &&
      (Date.now() - confirmedFinishedAt[eventId]) < FINISHED_GRACE_MS;

    if (data.live && !tooOld) {
      const _liveGs = (data.games || []).filter(g => g.live);
      const liveGame = _liveGs.length ? _liveGs[_liveGs.length - 1] : null;
      if (liveGame) {
        confirmedLiveMap[eventId] = liveGame.number;
        const k = {};
        for (const t of (liveGame.teams || [])) k[t.code] = t.total_kills ?? 0;
        confirmedLiveKills[eventId] = k;
      }
      if (!confirmedLiveStart[eventId]) confirmedLiveStart[eventId] = Date.now();
      notLiveStreak[eventId] = 0;
      if (inGrace) {
        // Require 2 consecutive live polls to reverse a finished decision
        liveAgainStreak[eventId] = (liveAgainStreak[eventId] || 0) + 1;
        if (liveAgainStreak[eventId] >= 2) {
          confirmedFinishedEvents.delete(eventId);
          delete confirmedFinishedAt[eventId];
          liveAgainStreak[eventId] = 0;
          confirmedLiveEvents.add(eventId);
          markCardLive(eventId);
        }
      } else {
        liveAgainStreak[eventId] = 0;
        confirmedLiveEvents.add(eventId);
        markCardLive(eventId);
      }
    } else if (!tooOld && !data.series_decided && data.games?.some(g => g.state === 'completed')) {
      // Between maps: series still in progress, clear stale per-map data but stay live
      notLiveStreak[eventId] = 0;
      liveAgainStreak[eventId] = 0;
      if (!confirmedFinishedEvents.has(eventId)) {
        confirmedLiveEvents.add(eventId);
        delete confirmedLiveMap[eventId];
        delete confirmedLiveKills[eventId];
        markCardLive(eventId);
      }
    } else {
      liveAgainStreak[eventId] = 0;
      notLiveStreak[eventId] = (notLiveStreak[eventId] || 0) + 1;
      // Definitive signals — act immediately without waiting for streak:
      // series_decided, tooOld, or the previously live game now shows completed.
      const prevMapNum = confirmedLiveMap[eventId];
      const prevMapCompleted = prevMapNum != null &&
        data.games?.find(g => g.number === prevMapNum)?.state === 'completed';
      const decidedNow = data.series_decided || tooOld || prevMapCompleted;
      if (decidedNow || notLiveStreak[eventId] >= 2) {
        confirmedLiveEvents.delete(eventId);
        delete confirmedLiveMap[eventId];
        delete confirmedLiveKills[eventId];
        if ((data.series_decided || tooOld) && !confirmedFinishedEvents.has(eventId)) {
          confirmedFinishedEvents.add(eventId);
          confirmedFinishedAt[eventId] = Date.now();
        }
      }
    }
    const isNowLive = confirmedLiveEvents.has(eventId);
    const isNowFinished = confirmedFinishedEvents.has(eventId);
    _persistState();
    if (wasLive !== isNowLive || wasFinished !== isNowFinished) scheduleReload();
  } catch(e) {}
}

function matchCard(m) {
  const aOutcomeWin = m.team_a.outcome === 'win';
  const bOutcomeWin = m.team_b.outcome === 'win';
  const winsNeeded = Math.ceil(m.best_of / 2);
  // When we have box-score-derived wins, use them exclusively (including 0 for
  // teams not in the dict) so Riot's unreliable gameWins field can't bleed in.
  const csw = confirmedSeriesWins[m.event_id];
  const aWins = csw ? (csw[m.team_a.code] ?? 0) : m.team_a.wins;
  const bWins = csw ? (csw[m.team_b.code] ?? 0) : m.team_b.wins;
  const hasWins = aWins >= winsNeeded || bWins >= winsNeeded ||
    (m.best_of === 1 && (aOutcomeWin || bOutcomeWin));
  // Riot's outcome field is set at match completion and is more reliable than
  // state (which lags). Trust it immediately to skip the slow probe cycle,
  // unless the probe has explicitly confirmed this event is currently live.
  const probeConfirmedLive = confirmedLiveEvents.has(m.event_id);
  const outcomeDone = !probeConfirmedLive && hasWins && (aOutcomeWin || bOutcomeWin);
  // isLive: section placement — true if schedule API or probe says inProgress,
  // but suppressed when outcome already signals the series is over.
  const isLive = !confirmedFinishedEvents.has(m.event_id) && !outcomeDone &&
    (m.state === 'inProgress' || probeConfirmedLive);
  // isConfirmed: probe-verified live — drives LIVE badge, kills, border glow
  const isConfirmed = probeConfirmedLive && !confirmedFinishedEvents.has(m.event_id);
  const isDone = confirmedFinishedEvents.has(m.event_id) || outcomeDone || (!isLive && hasWins);
  const aWin = isDone && (aWins > bWins || (aWins === bWins && aOutcomeWin));
  const bWin = isDone && (bWins > aWins || (aWins === bWins && bOutcomeWin));
  const boLabel = `BO${m.best_of}`;
  const title = encodeURIComponent(`${m.team_a.code} vs ${m.team_b.code}`);
  const league = encodeURIComponent(m.league);
  const href = `/scoreboard/match/${m.event_id}?title=${title}&league=${league}&bo=${m.best_of}&start=${encodeURIComponent(m.start_time)}`;
  return {
    isLive, isDone,
    html: `<a class="match ${isConfirmed?'live':isDone?'completed':''}" data-event-id="${m.event_id}" href="${href}" target="_blank">
      <div class="team">
        <span class="team-code ${aWin?'winner':''}">${m.team_a.code}</span>
        <span class="team-name">${m.team_a.name}</span>
      </div>
      <div class="center">
        <div class="score">
          <span class="score-num ${aWin?'winner':''}">${isDone||isLive?aWins:''}</span>
          <span class="score-sep">${isDone||isLive?':':'vs'}</span>
          <span class="score-num ${bWin?'winner':''}">${isDone||isLive?bWins:''}</span>
        </div>
        ${isConfirmed?`<div class="card-kills">${buildKillsLine(m.event_id,m.team_a.code,m.team_b.code)}</div>`:''}
        <div class="match-status ${isConfirmed?'live':''}">${isConfirmed?buildLiveStatus(m.event_id):isDone?'Final':boLabel}</div>
        <div class="datetime">${confirmedLiveStart[m.event_id]?fmtStarted(confirmedLiveStart[m.event_id]):fmtDatetime(m.start_time)}</div>
      </div>
      <div class="team right">
        <span class="team-code ${bWin?'winner':''}">${m.team_b.code}</span>
        <span class="team-name">${m.team_b.name}</span>
      </div>
    </a>`
  };
}

function renderSection(label, cssClass, matches) {
  if (!matches.length) return '';
  const byLeague = {};
  for (const m of matches) {
    if (!byLeague[m.league]) byLeague[m.league] = [];
    byLeague[m.league].push(m);
  }
  let html = `<div class="section"><div class="section-header ${cssClass}">${label}</div>`;
  for (const [league, lms] of Object.entries(byLeague)) {
    html += `<div class="league-group"><div class="league-title">${league}</div>`;
    if (lms.length >= 2) {
      html += '<div class="match-grid">';
      for (const m of lms) html += matchCard(m).html;
      html += '</div>';
    } else {
      html += matchCard(lms[0]).html;
    }
    html += '</div>';
  }
  return html + '</div>';
}

let isLoading = false;
async function load(){
  if (isLoading) return;
  isLoading = true;
  try {
    const res = await fetch('/esports/schedule/today');
    const {matches} = await res.json();
    const content = document.getElementById('content');
    if (!matches.length) {
      content.innerHTML = '<div class="no-matches">No matches in the current window.</div>';
      return;
    }

    // Probe near-start matches in the background — don't block rendering.
    // The +90 min lookahead catches early-starting matches. Probes run
    // concurrently and call scheduleReload() if they detect a state change.
    const now = Date.now();
    const candidates = matches.filter(m => {
      if (confirmedLiveEvents.has(m.event_id)) return false;
      if (new Date(m.start_time).getTime() >= now + 90 * 60000) return false;
      // Include recently-finished events during the grace window for false-ending recovery
      if (confirmedFinishedEvents.has(m.event_id)) {
        return confirmedFinishedAt[m.event_id] &&
          (now - confirmedFinishedAt[m.event_id]) < FINISHED_GRACE_MS;
      }
      return true;
    });
    // Fire probes in the background — don't await before rendering so load()
    // completes on schedule. probeMatchLive calls scheduleReload() on any
    // state change, which re-renders the board within 800ms.
    if (candidates.length) Promise.all(candidates.map(m => probeMatchLive(m.event_id)));

    const live = [], upcoming = [], finished = [];
    for (const m of matches) {
      const { isLive, isDone } = matchCard(m);
      if (isLive) live.push(m);
      else if (isDone) finished.push(m);
      else upcoming.push(m);
    }
    // Finished: most recent first
    finished.sort((a, b) => b.start_time.localeCompare(a.start_time));

    let html = '';
    html += renderSection('● Live', 'live', live);
    html += renderSection('Upcoming', 'upcoming', upcoming);
    html += renderSection('Final', 'finished', finished);
    content.innerHTML = html || '<div class="no-matches">No matches in the current window.</div>';

    for (const eid of confirmedLiveEvents) markCardLive(eid);
    // Re-probe confirmed live events to keep map/kills current (non-blocking)
    for (const eid of confirmedLiveEvents) probeMatchLive(eid);
  } catch(e) {
    document.getElementById('content').innerHTML = '<div id="error">Failed to load matches.</div>';
  } finally {
    isLoading = false;
  }
}

load();
setInterval(load, 30000);
// Probe confirmed live events every 10s independently of the full load cycle.
// This catches map transitions and kill updates without waiting 30s.
setInterval(() => {
  const now = Date.now();
  for (const eid of confirmedLiveEvents) probeMatchLive(eid);
  // Also probe recently-finished events during the grace window
  for (const [eid, finishedAt] of Object.entries(confirmedFinishedAt)) {
    if ((now - finishedAt) < FINISHED_GRACE_MS) probeMatchLive(eid);
  }
}, 10000);
</script>
</body>
</html>"""

# ---------------------------------------------------------------------------
# Match detail page (opened in new tab)
# ---------------------------------------------------------------------------
_MATCH_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Match — LoL Esports</title>
<style>
""" + _SHARED_CSS + """
  .back-link{display:inline-flex;align-items:center;gap:6px;color:#9088c8;font-size:.8rem;
    text-decoration:none;margin-bottom:20px;transition:color .15s}
  .back-link:hover{color:#8b7aff}
  .match-header{text-align:center;margin-bottom:24px}
  .match-title{font-size:1.4rem;font-weight:700;color:#e2dfff;margin-bottom:6px}
  .match-meta{font-size:.8rem;color:#9088c8;display:flex;align-items:center;justify-content:center;gap:10px;flex-wrap:wrap}
  .live-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#6250F8;
    box-shadow:0 0 6px #6250F8;animation:pulse 1.2s ease-in-out infinite}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
  .live-label{color:#8b7aff;font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:1px}
  .refresh-ts{font-size:.7rem;color:#7068a0}
  .winner{color:#7dff89}
  .upcoming-start{text-align:center;padding:56px 24px 48px}
  .upcoming-label{font-size:.7rem;text-transform:uppercase;letter-spacing:1.5px;color:#7068a0;margin-bottom:12px}
  .upcoming-time{font-size:1.6rem;font-weight:700;color:#e2dfff;margin-bottom:10px}
  .upcoming-countdown{font-size:.95rem;color:#8b7aff}
</style>
</head>
<body>
<a class="back-link" href="/scoreboard">← Scoreboard</a>
<div class="match-header">
  <div class="match-title" id="match-title">Loading…</div>
  <div class="match-meta">
    <span id="match-series"></span>
    <span id="match-live-badge" style="display:none">
      <span class="live-dot"></span>
      <span class="live-label">Live</span>
    </span>
    <span class="refresh-ts" id="match-refresh-ts"></span>
  </div>
</div>
<div class="tabs" id="match-tabs"></div>
<div id="match-body"><div class="loading-box">Loading box scores…</div></div>
<div id="toast-container"></div>
<button id="mute-btn" onclick="toggleMute()">Sound: On</button>
<script>
""" + _SHARED_JS + """
const EVENT_ID = __EVENT_ID__;
const params = new URLSearchParams(window.location.search);
const pageTitle = params.get('title') || 'Match';
const league = params.get('league') || '';
const bo = parseInt(params.get('bo') || '1');
const scheduledStart = params.get('start') || '';

document.title = pageTitle + ' — LoL Esports';
document.getElementById('match-title').textContent = pageTitle;
document.getElementById('match-series').textContent = `BO${bo}` + (league ? ` · ${league}` : '');

let activeTabId = null;
let userNavigatedTab = false; // true once the user manually clicks a tab
let liveInterval = null;
let pregameInterval = null; // slow poll used before the match goes live
let notLiveStreakDetail = 0; // consecutive not-live polls on the match detail page
let prevPlayerKills = {};
let prevPlayerDeaths = {};
let prevLiveMaps = new Set();
let notifiedMapStarts = new Set(); // maps we've already fired the "started" toast for
let prevInhibitors = {};

function checkNotifications(data, isFirstLoad=false) {
  const nowLiveMaps = new Set(data.games.filter(g => g.live).map(g => g.number));
  if (!isFirstLoad) {
    for (const num of nowLiveMaps) {
      if (!notifiedMapStarts.has(num)) {
        notifiedMapStarts.add(num);
        const g = data.games.find(g => g.number === num);
        const label = g?.teams?.map(t => t.code).join(' vs ') || '';
        showToast(`Map ${num} started${label ? ': '+label : ''}`, '#8b7aff', 6000);
        playBeep(880, 300);
      }
    }
    // Map ended: was live last poll, now completed
    for (const num of prevLiveMaps) {
      if (!nowLiveMaps.has(num)) {
        const g = data.games.find(g => g.number === num);
        if (g?.state === 'completed') {
          const winner = g.teams?.find(t => t.win === true);
          showToast(winner ? `${winner.code} wins` : `Map ${num} ended`, '#7dff89', 8000);
          playMapEndSound();
        }
      }
    }
    // Collect deaths this poll for kill attribution
    const deathEvents = {};
    for (const g of data.games) {
      if (!g.live || !g.teams) continue;
      deathEvents[g.number] = new Set();
      for (const team of g.teams) {
        if (!team.players) continue;
        for (const player of team.players) {
          const dk = `map${g.number}_${player.name}`;
          const prevD = prevPlayerDeaths[dk] ?? null;
          const currD = player.deaths ?? 0;
          if (prevD !== null && currD > prevD) deathEvents[g.number].add(player.name);
        }
      }
    }
    for (const g of data.games) {
      if (!g.teams) continue;
      for (const team of g.teams) {
        // Inhibitor destroyed
        const inhibKey = `map${g.number}_${team.code}`;
        const prevInh = prevInhibitors[inhibKey] ?? null;
        const currInh = team.inhibitors ?? 0;
        if (prevInh !== null && currInh > prevInh) {
          showToast(`Inhibitor destroyed — ${team.code}`, '#ff9800', 6000);
          playInhibitorSound();
        }
        if (currInh > 0 || prevInh !== null) prevInhibitors[inhibKey] = currInh;
        // Kill notifications (live maps only)
        if (!g.live || !team.players) continue;
        for (const player of team.players) {
          const key = `map${g.number}_${player.name}`;
          const prev = prevPlayerKills[key] ?? null;
          const curr = player.kills ?? 0;
          if (prev !== null && curr > prev) {
            const diff = curr - prev;
            const color = team.side === 'blue' ? '#4fc3f7' : '#ef5350';
            const mapDeaths = deathEvents[g.number] || new Set();
            const enemyTeam = g.teams.find(t => t.code !== team.code);
            const victims = (enemyTeam?.players || []).map(p => p.name).filter(n => mapDeaths.has(n));
            const msg = (diff === 1 && victims.length === 1)
              ? `${player.name} killed ${victims[0]}`
              : `${player.name} +${diff} kill${diff>1?'s':''}`;
            showToast(msg, color, 4000);
            playBeep(team.side === 'blue' ? 660 : 440, 150);
          }
        }
      }
    }
  }
  prevLiveMaps = nowLiveMaps;
  for (const g of data.games) {
    if (!g.live || !g.teams) continue;
    for (const team of g.teams) {
      if (!team.players) continue;
      for (const player of team.players) {
        prevPlayerKills[`map${g.number}_${player.name}`] = player.kills ?? 0;
        prevPlayerDeaths[`map${g.number}_${player.name}`] = player.deaths ?? 0;
      }
    }
  }
}

function setTab(id) {
  activeTabId = id;
  userNavigatedTab = true;
  activateTab(id);
}

function renderBoxScore(data) {
  document.getElementById('match-live-badge').style.display = data.live ? 'inline-flex' : 'none';
  document.getElementById('match-refresh-ts').textContent = data.live
    ? 'Updated ' + new Date().toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit',second:'2-digit'})
    : '';
  const prevTab = activeTabId;
  const liveMapId = data.games.find(g => g.live) ? `map${data.games.find(g => g.live).number}` : null;
  // Auto-advance to the live map only if the user hasn't manually picked a tab yet.
  // Once they've navigated manually, respect their choice — they may be reviewing a
  // previous map while the next one is live.
  const targetTab = (liveMapId && !userNavigatedTab) ? liveMapId : (prevTab || liveMapId || 'map1');
  // Always track the currently displayed tab so the next render doesn't fall back
  // to map1 during a brief between-map gap when liveMapId temporarily goes null.
  activeTabId = targetTab;

  let tabsHtml = '', contentsHtml = '';
  const gamesToShow = data.games.filter(g =>
    g.state !== 'unneeded' && g.state !== 'unstarted'
  );

  if (!data.live && gamesToShow.length === 0) {
    let inner = '<div class="upcoming-start">';
    if (scheduledStart) {
      const d = new Date(scheduledStart);
      const diffMs = d - Date.now();
      let countdown = '';
      if (diffMs > 60000) {
        const h = Math.floor(diffMs / 3600000);
        const m = Math.floor((diffMs % 3600000) / 60000);
        countdown = h > 0 ? `Starts in ${h}h ${m}m` : `Starts in ${m}m`;
      } else if (diffMs > 0) {
        countdown = 'Starting soon';
      }
      inner += `<div class="upcoming-label">Scheduled Start</div>`;
      inner += `<div class="upcoming-time">${fmtDatetime(scheduledStart)}</div>`;
      if (countdown) inner += `<div class="upcoming-countdown">${countdown}</div>`;
    } else {
      inner += `<div class="upcoming-label">Match has not started</div>`;
    }
    inner += '</div>';
    document.title = '🟢 ' + pageTitle + ' — LoL Esports';
    document.getElementById('match-tabs').innerHTML = '';
    document.getElementById('match-body').innerHTML = inner;
    return;
  }

  const anyMapLive = data.games.some(g => g.live);
  const anyCompleted = data.games.some(g => g.state === 'completed');
  const dot = anyMapLive ? '🔵' : (data.series_decided || anyCompleted) ? '🟣' : '🟢';
  const liveGame = data.games.find(g => g.live);
  let killScore = '';
  if (anyMapLive && liveGame?.teams?.length >= 2) {
    const [codeA, codeB] = pageTitle.split(' vs ');
    const tA = liveGame.teams.find(t => t.code === codeA);
    const tB = liveGame.teams.find(t => t.code === codeB);
    if (tA && tB) killScore = ` ${tA.total_kills}:${tB.total_kills}`;
  }
  document.title = dot + ' ' + pageTitle + killScore + ' — LoL Esports';
  gamesToShow.forEach((g, i) => {
    const id = `map${g.number}`;
    const isMapLive = g.live;
    const defaultActive = targetTab === id || (!prevTab && i === 0 && !liveMapId);
    tabsHtml += `<button class="tab${defaultActive?' active':''}${isMapLive?' live-tab':''}" data-tab="${id}" onclick="setTab('${id}')">Map ${g.number}${isMapLive?' ●':''}</button>`;
    const statsAvailable = g.stats_available !== false;
    let inner;
    if ((g.state==='completed'||g.state==='inProgress') && g.teams?.length) {
      const mapStart = g.game_start
        ? `<div style="text-align:center;font-size:.72rem;color:#7068a0;margin-bottom:12px">${fmtStarted(new Date(g.game_start).getTime())}</div>`
        : '';
      const kills = g.teams.every(t => t.total_kills != null)
        ? `<div class="kills-bar">${g.teams[0].total_kills}<span class="kills-sep">—</span>${g.teams[1].total_kills}</div>`
        : '';
      inner = mapStart + kills + `<div class="game-teams">${g.teams.map(t => teamBox(t, statsAvailable)).join('')}</div>`;
    } else {
      // inProgress with no teams = between-maps data gap; show loading rather than "Not yet played"
      inner = g.state === 'inProgress'
        ? `<div class="not-played">Loading…</div>`
        : `<div class="not-played">Not yet played</div>`;
    }
    contentsHtml += `<div class="tab-content${defaultActive?' active':''}" id="tab-${id}">${inner}</div>`;
  });

  if (data.combined?.maps_1_2) {
    const active = prevTab === 'agg12';
    const aggTeams12 = data.combined.maps_1_2;
    const wins12 = {};
    for (const g of (data.games || [])) {
      if (g.number <= 2 && g.state === 'completed' && g.teams) {
        for (const t of g.teams) {
          if (t.win === true) wins12[t.code] = (wins12[t.code] || 0) + 1;
        }
      }
    }
    const scoreRow12 = aggTeams12?.length >= 2
      ? `<div class="kills-bar" style="font-size:1.4rem">${wins12[aggTeams12[0].code]||0}<span class="kills-sep">—</span>${wins12[aggTeams12[1].code]||0}</div>`
      : '';
    tabsHtml += `<button class="tab aggregate${active?' active':''}" data-tab="agg12" onclick="setTab('agg12')">Maps 1+2</button>`;
    contentsHtml += `<div class="tab-content${active?' active':''}" id="tab-agg12">${scoreRow12}<div class="game-teams">${aggTeams12.map(t => teamBox(t)).join('')}</div></div>`;
  }
  if (data.combined?.maps_1_3) {
    const active = prevTab === 'agg13';
    const aggTeams13 = data.combined.maps_1_3;
    const wins13 = {};
    for (const g of (data.games || [])) {
      if (g.number <= 3 && g.state === 'completed' && g.teams) {
        for (const t of g.teams) {
          if (t.win === true) wins13[t.code] = (wins13[t.code] || 0) + 1;
        }
      }
    }
    const scoreRow13 = aggTeams13?.length >= 2
      ? `<div class="kills-bar" style="font-size:1.4rem">${wins13[aggTeams13[0].code]||0}<span class="kills-sep">—</span>${wins13[aggTeams13[1].code]||0}</div>`
      : '';
    tabsHtml += `<button class="tab aggregate${active?' active':''}" data-tab="agg13" onclick="setTab('agg13')">Maps 1-3</button>`;
    contentsHtml += `<div class="tab-content${active?' active':''}" id="tab-agg13">${scoreRow13}<div class="game-teams">${aggTeams13.map(t => teamBox(t)).join('')}</div></div>`;
  }

  document.getElementById('match-tabs').innerHTML = tabsHtml;
  document.getElementById('match-body').innerHTML = contentsHtml;
}

async function fetchBoxScore() {
  try {
    const res = await fetch(`/esports/event/${EVENT_ID}/boxscore`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'API error');
    renderBoxScore(data);
    checkNotifications(data);
    if (data.live) {
      notLiveStreakDetail = 0;
      // Upgrade from slow polling to live polling
      if (pregameInterval) { clearInterval(pregameInterval); pregameInterval = null; }
      if (!liveInterval) liveInterval = setInterval(fetchBoxScore, 2000);
    } else {
      notLiveStreakDetail++;
      // Only stop live polling when the series is definitively over.
      // prevMapNowDone is NOT a safe stop signal — between maps the previous
      // map shows completed but the next map hasn't started yet.
      if (data.series_decided && liveInterval) {
        clearInterval(liveInterval); liveInterval = null;
      }
      // If live polling stopped but the series isn't over (e.g. between maps),
      // fall back to slow polling so we pick up the next map when it starts.
      if (!liveInterval && !data.series_decided && !pregameInterval) {
        pregameInterval = setInterval(fetchBoxScore, 15000);
      }
      if (data.series_decided && pregameInterval) {
        clearInterval(pregameInterval); pregameInterval = null;
      }
    }
  } catch(e) {
    document.getElementById('match-refresh-ts').textContent = 'Refresh failed';
  }
}

(async () => {
  try {
    const res = await fetch(`/esports/event/${EVENT_ID}/boxscore`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'API error');
    if (!data.games?.length) {
      document.getElementById('match-body').innerHTML = '<div class="error-box">No game data returned.</div>';
      return;
    }
    renderBoxScore(data);
    checkNotifications(data, true);
    if (data.live) {
      liveInterval = setInterval(fetchBoxScore, 2000);
    } else if (!data.series_decided) {
      // Match hasn't started yet — poll every 15s to detect when it goes live
      pregameInterval = setInterval(fetchBoxScore, 15000);
    }
  } catch(e) {
    document.getElementById('match-body').innerHTML = `<div class="error-box">Failed to load: ${e.message}</div>`;
  }
})();
</script>
</body>
</html>"""


def _match_page(event_id: str) -> str:
    return _MATCH_HTML_TEMPLATE.replace("__EVENT_ID__", _json.dumps(event_id))


@router.get("/scoreboard", response_class=HTMLResponse)
async def scoreboard():
    return _SCOREBOARD_HTML


@router.get("/scoreboard/match/{event_id}", response_class=HTMLResponse)
async def match_scoreboard(event_id: str):
    return _match_page(event_id)
