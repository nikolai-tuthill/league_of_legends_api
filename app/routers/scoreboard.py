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
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #0a0e1a; color: #e0e6f0; font-family: 'Segoe UI', sans-serif; padding: 24px; }
  h1 { text-align: center; color: #c89b3c; font-size: 1.6rem; margin-bottom: 8px; letter-spacing: 2px; text-transform: uppercase; }
  #date { text-align: center; color: #7a8ca0; font-size: 0.85rem; margin-bottom: 24px; }
  #loading { text-align: center; color: #7a8ca0; padding: 48px; }
  #error { text-align: center; color: #e05c5c; padding: 48px; }
  .league-group { margin-bottom: 32px; }
  .league-title { font-size: 0.75rem; font-weight: 700; letter-spacing: 3px; text-transform: uppercase;
    color: #c89b3c; border-bottom: 1px solid #1e2d40; padding-bottom: 8px; margin-bottom: 12px; }
  .match { display: flex; align-items: center; justify-content: space-between;
    background: #0f1829; border: 1px solid #1e2d40; border-radius: 8px;
    padding: 14px 20px; margin-bottom: 8px; }
  .match.live { border-color: #c89b3c; }
  .match.completed { opacity: 0.75; }
  .team { display: flex; align-items: center; gap: 10px; width: 38%; }
  .team.right { flex-direction: row-reverse; text-align: right; }
  .team-code { font-size: 1rem; font-weight: 700; color: #e0e6f0; min-width: 36px; }
  .team-name { font-size: 0.8rem; color: #7a8ca0; }
  .score { display: flex; align-items: center; gap: 12px; font-size: 1.4rem; font-weight: 700; }
  .score-num { min-width: 24px; text-align: center; }
  .score-sep { color: #3a4a5c; font-size: 1rem; }
  .status { font-size: 0.65rem; text-align: center; text-transform: uppercase;
    letter-spacing: 1px; color: #7a8ca0; margin-top: 4px; }
  .status.live { color: #c89b3c; }
  .winner { color: #c8e063; }
  .no-matches { text-align: center; color: #7a8ca0; padding: 48px; }
  .time { font-size: 0.7rem; color: #4a5a6c; text-align: center; margin-top: 2px; }
</style>
</head>
<body>
<h1>LoL Esports Scoreboard</h1>
<div id="date"></div>
<div id="content"><div id="loading">Loading matches...</div></div>
<script>
  document.getElementById('date').textContent = new Date().toLocaleDateString('en-US', {weekday:'long',year:'numeric',month:'long',day:'numeric'});

  async function load() {
    try {
      const res = await fetch('/esports/schedule/today');
      const { matches } = await res.json();
      const content = document.getElementById('content');

      if (!matches.length) {
        content.innerHTML = '<div class="no-matches">No matches scheduled for today.</div>';
        return;
      }

      const byLeague = {};
      for (const m of matches) {
        if (!byLeague[m.league]) byLeague[m.league] = [];
        byLeague[m.league].push(m);
      }

      let html = '';
      for (const [league, leagueMatches] of Object.entries(byLeague)) {
        html += `<div class="league-group"><div class="league-title">${league}</div>`;
        for (const m of leagueMatches) {
          const isLive = m.state === 'inProgress';
          const isDone = m.state === 'completed';
          const aWin = isDone && m.team_a.wins > m.team_b.wins;
          const bWin = isDone && m.team_b.wins > m.team_a.wins;
          const time = new Date(m.start_time).toLocaleTimeString('en-US', {hour:'2-digit',minute:'2-digit'});
          html += `
            <div class="match ${isLive ? 'live' : isDone ? 'completed' : ''}">
              <div class="team">
                <span class="team-code ${aWin ? 'winner' : ''}">${m.team_a.code}</span>
                <span class="team-name">${m.team_a.name}</span>
              </div>
              <div>
                <div class="score">
                  <span class="score-num ${aWin ? 'winner' : ''}">${isDone || isLive ? m.team_a.wins : ''}</span>
                  <span class="score-sep">${isDone || isLive ? ':' : 'vs'}</span>
                  <span class="score-num ${bWin ? 'winner' : ''}">${isDone || isLive ? m.team_b.wins : ''}</span>
                </div>
                <div class="status ${isLive ? 'live' : ''}">${isLive ? '● LIVE' : isDone ? 'Final' : ''}</div>
                <div class="time">${time}</div>
              </div>
              <div class="team right">
                <span class="team-code ${bWin ? 'winner' : ''}">${m.team_b.code}</span>
                <span class="team-name">${m.team_b.name}</span>
              </div>
            </div>`;
        }
        html += '</div>';
      }
      content.innerHTML = html;
    } catch(e) {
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
