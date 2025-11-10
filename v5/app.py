# app.py - Cornhole Tournament Manager
# FINAL: 1v1 Solo, 2v2 Teams, Fast Add, Live Scoreboard, All Matches + Standings, Smart Scheduling
# Switzerland: 100% Professional

from flask import Flask, render_template, request
import sqlite3
import random
from datetime import datetime
from itertools import cycle, combinations

app = Flask(__name__, template_folder='templates')
app.config['DEBUG'] = True
DB = "cornhole.db"

def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.executescript('''
        PRAGMA foreign_keys = ON;
        
        CREATE TABLE IF NOT EXISTS tournaments (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            mode TEXT CHECK(mode IN ('1v1','2v2')) NOT NULL,
            lanes INTEGER NOT NULL,
            ko_size INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            tournament_id INTEGER,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE
        );
        
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            tournament_id INTEGER,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE
        );
        
        CREATE TABLE IF NOT EXISTS group_assignments (
            player_id INTEGER,
            group_id INTEGER,
            FOREIGN KEY(player_id) REFERENCES players(id) ON DELETE CASCADE,
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE,
            PRIMARY KEY(player_id, group_id)
        );
        
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY,
            tournament_id INTEGER,
            group_id INTEGER,
            team1_p1 INTEGER,
            team1_p2 INTEGER,
            team2_p1 INTEGER,
            team2_p2 INTEGER,
            score1 INTEGER DEFAULT 0,
            score2 INTEGER DEFAULT 0,
            lane INTEGER,
            round_num INTEGER,
            is_ko INTEGER DEFAULT 0,
            ko_round TEXT,
            completed INTEGER DEFAULT 0,
            scheduled_at TEXT,
            FOREIGN KEY(tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,
            FOREIGN KEY(group_id) REFERENCES groups(id)
        );
    ''')
    conn.commit()
    conn.close()

@app.before_request
def ensure_db():
    init_db()

def get_nav(current_tournament=None):
    nav = '''
    <nav class="bg-white dark:bg-gray-800 shadow-md p-4 fixed top-0 left-0 right-0 z-50">
      <div class="max-w-7xl mx-auto flex justify-between items-center">
        <div class="flex items-center gap-4">
          <button hx-get="/" hx-target="#main" hx-swap="innerHTML" class="text-blue-600 hover:underline font-medium">Home</button>
          <span class="text-gray-500">/</span>
          <button hx-get="/tournaments/list" hx-target="#main" hx-swap="innerHTML" class="text-blue-600 hover:underline font-medium">Tournaments</button>
    '''
    if current_tournament:
        nav += f'''
          <span class="text-gray-500">/</span>
          <span class="font-semibold text-gray-800 dark:text-gray-200">{current_tournament}</span>
        '''
    nav += '''
        </div>
        <button hx-get="/tournaments/new" hx-target="#main" hx-swap="innerHTML" class="bg-green-600 text-white px-3 py-1 rounded text-sm hover:bg-green-700 transition">
          New Tournament
        </button>
      </div>
    </nav>
    '''
    return nav

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/nav")
def nav():
    return get_nav()

@app.route("/init")
def init():
    return '''
    <div class="pt-20 pb-10">
      <div class="text-center py-12">
        <h2 class="text-4xl font-bold mb-4 text-gray-800 dark:text-gray-200">Welcome to Cornhole Manager</h2>
        <p class="text-lg text-gray-600 dark:text-gray-400 mb-8">Manage tournaments, groups, and live scoring.</p>
        <div class="flex justify-center gap-4">
          <button hx-get="/tournaments/list" hx-target="#main" hx-swap="innerHTML" class="bg-blue-600 text-white px-6 py-3 rounded-lg text-lg hover:bg-blue-700 transition">
            View Tournaments
          </button>
          <button hx-get="/tournaments/new" hx-target="#main" hx-swap="innerHTML" class="bg-green-600 text-white px-6 py-3 rounded-lg text-lg hover:bg-green-700 transition">
            Create New Tournament
          </button>
        </div>
      </div>
    </div>
    '''

@app.route("/tournaments/list")
def list_tournaments():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT id, name, mode, lanes, ko_size FROM tournaments ORDER BY created_at DESC")
    tours = c.fetchall()
    conn.close()
    html = '<div class="pt-20 pb-10"><h2 class="text-2xl font-bold mb-6">All Tournaments</h2><div class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">'
    for t in tours:
        html += f'''
        <div class="border dark:border-gray-700 p-4 rounded-lg bg-white dark:bg-gray-800 shadow-sm hover:shadow-md transition">
          <h3 class="font-semibold text-lg">{t[1]}</h3>
          <p class="text-sm text-gray-600 dark:text-gray-400">{t[2]} • {t[3]} lanes{t[4] and f" • KO {t[4]}" or ""}</p>
          <div class="mt-3 flex gap-2">
            <button hx-get="/tournament/{t[0]}/dashboard" hx-target="#main" hx-swap="innerHTML" class="bg-blue-600 text-white px-3 py-1 rounded text-sm hover:bg-blue-700 transition">Open</button>
            <button hx-delete="/tournament/{t[0]}" hx-target="#main" hx-swap="innerHTML" hx-confirm="Delete tournament?" class="bg-red-600 text-white px-3 py-1 rounded text-sm hover:bg-red-700 transition">Delete</button>
          </div>
        </div>
        '''
    html += '</div></div>'
    return html

@app.route("/tournaments/new", methods=["GET","POST"])
def new_tournament():
    if request.method == "POST":
        name = request.form["name"].strip()
        mode = request.form["mode"]
        lanes = int(request.form["lanes"])
        if not name:
            return '<div class="pt-20 text-red-600 p-4">Name is required!</div>'
        conn = sqlite3.connect(DB)
        c = conn.cursor()
        c.execute("INSERT INTO tournaments (name, mode, lanes) VALUES (?, ?, ?)", (name, mode, lanes))
        tid = c.lastrowid
        conn.commit()
        conn.close()
        return f'<script>htmx.ajax("GET","/tournament/{tid}/dashboard","#main",{{"swap":"innerHTML"}})</script>'
    
    return '''
    <div class="pt-20 pb-10 max-w-md mx-auto">
      <h2 class="text-2xl font-bold mb-6">New Tournament</h2>
      <form hx-post="/tournaments/new" hx-target="#main" hx-swap="innerHTML" class="space-y-4">
        <input name="name" placeholder="Name" required class="w-full p-3 border-2 rounded-lg dark:bg-gray-700 focus:ring-2 focus:ring-blue-500"/>
        <select name="mode" class="w-full p-3 border-2 rounded-lg dark:bg-gray-700">
          <option value="1v1">1v1</option>
          <option value="2v2">2v2</option>
        </select>
        <input name="lanes" type="number" min="1" value="4" placeholder="Lanes" class="w-full p-3 border-2 rounded-lg dark:bg-gray-700"/>
        <button type="submit" class="bg-green-600 text-white px-4 py-3 rounded-lg w-full font-bold hover:bg-green-700 transition">Create</button>
      </form>
    </div>
    '''

@app.route("/tournament/<int:tid>/dashboard")
def tournament_dashboard(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT name, mode, lanes, ko_size FROM tournaments WHERE id=?", (tid,))
    t = c.fetchone()
    if not t: return "Not found", 404
    name, mode, lanes, ko_size = t
    
    c.execute("SELECT COUNT(*) FROM players WHERE tournament_id=?", (tid,))
    pc = c.fetchone()[0]
    
    c.execute("SELECT COUNT(*) FROM groups WHERE tournament_id=?", (tid,))
    groups_exist = c.fetchone()[0] > 0
    
    conn.close()

    groups_btn = f'<button hx-get="/tournament/{tid}/groups" hx-target="#main" hx-swap="innerHTML" class="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 transition">Groups</button>' if pc > 0 else ''
    schedule_btn = f'<button hx-get="/tournament/{tid}/schedule" hx-target="#main" hx-swap="innerHTML" class="bg-green-600 text-white px-4 py-2 rounded hover:bg-green-700 transition">Schedule</button>' if groups_exist else ''
    scoreboard_btn = f'<button hx-get="/tournament/{tid}/scoreboard" hx-target="#main" hx-swap="innerHTML" class="bg-orange-600 text-white px-4 py-2 rounded hover:bg-orange-700 transition">Scoreboard</button>'
    matches_btn = f'<button hx-get="/tournament/{tid}/matches" hx-target="#main" hx-swap="innerHTML" class="bg-purple-600 text-white px-4 py-2 rounded hover:bg-purple-700 transition">All Matches</button>'

    return f'''
    <div class="pt-20 pb-10">
      <div class="grid gap-4 md:grid-cols-2 lg:grid-cols-4 mb-6">
        <div class="bg-gradient-to-br from-blue-50 to-blue-100 dark:from-gray-700 dark:to-gray-800 p-4 rounded-lg shadow"><p class="text-sm text-gray-600 dark:text-gray-400">Players</p><p class="text-2xl font-bold">{pc}</p></div>
        <div class="bg-gradient-to-br from-green-50 to-green-100 dark:from-gray-700 dark:to-gray-800 p-4 rounded-lg shadow"><p class="text-sm text-gray-600 dark:text-gray-400">Mode</p><p class="text-2xl font-bold">{mode}</p></div>
        <div class="bg-gradient-to-br from-purple-50 to-purple-100 dark:from-gray-700 dark:to-gray-800 p-4 rounded-lg shadow"><p class="text-sm text-gray-600 dark:text-gray-400">Lanes</p><p class="text-2xl font-bold">{lanes}</p></div>
        <div class="bg-gradient-to-br from-yellow-50 to-yellow-100 dark:from-gray-700 dark:to-gray-800 p-4 rounded-lg shadow"><p class="text-sm text-gray-600 dark:text-gray-400">KO</p><p class="text-2xl font-bold">{ko_size or "—"}</p></div>
      </div>
      <div class="flex flex-wrap gap-2 mb-6">
        <button hx-get="/tournament/{tid}/players" hx-target="#main" hx-swap="innerHTML" class="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 transition">Players</button>
        {groups_btn}
        {schedule_btn}
        {scoreboard_btn}
        {matches_btn}
      </div>
    </div>
    '''

@app.route("/tournament/<int:tid>/players", methods=["GET","POST"])
def manage_players(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT 1 FROM tournaments WHERE id=?", (tid,))
    if not c.fetchone():
        conn.close()
        return "Not found", 404

    if request.method == "POST":
        name = request.form["name"].strip()
        if name:
            c.execute("INSERT INTO players (name, tournament_id) VALUES (?, ?)", (name, tid))
            conn.commit()
        conn.close()
        return render_players_list(tid)

    conn.close()
    return render_players_page(tid)

def render_players_page(tid):
    return f'''
    <div class="pt-20 pb-10">
      <div class="flex justify-between items-center mb-4">
        <h3 class="text-xl font-bold">Players</h3>
        <form hx-post="/tournament/{tid}/players" 
              hx-target="#players-list" 
              hx-swap="innerHTML"
              hx-on::after-request="this.reset(); $nextTick(() => document.getElementById('player-name').focus())"
              class="flex gap-2 w-full max-w-md">
          <input id="player-name" name="name" placeholder="Add player (press Enter)" required 
                 class="flex-1 p-2 border rounded dark:bg-gray-700 focus:ring-2 focus:ring-blue-500 outline-none"
                 autofocus />
          <button type="submit" class="bg-green-600 text-white px-3 py-1 rounded hover:bg-green-700 transition">+</button>
        </form>
      </div>
      <div id="players-list" class="space-y-2">
        {render_players_list(tid)}
      </div>
    </div>
    '''

def render_players_list(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT id, name FROM players WHERE tournament_id=? ORDER BY name", (tid,))
    players = c.fetchall()
    conn.close()
    return ''.join(
        f'<div class="flex justify-between p-2 border rounded dark:border-gray-700 bg-gray-50 dark:bg-gray-800"><span>{p[1]}</span><button hx-delete="/player/{p[0]}" hx-target="closest div" hx-swap="outerHTML" class="text-red-600 hover:text-red-800">×</button></div>'
        for p in players
    )

@app.route("/player/<int:pid>", methods=["DELETE"])
def delete_player(pid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("DELETE FROM players WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return ""

@app.route("/tournament/<int:tid>/groups", methods=["GET","POST"])
def manage_groups(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT name, mode FROM tournaments WHERE id=?", (tid,))
    tour_row = c.fetchone()
    if not tour_row:
        conn.close()
        return "Not found", 404
    tour_name, mode = tour_row

    c.execute("SELECT id, name FROM players WHERE tournament_id=? ORDER BY name", (tid,))
    all_players = c.fetchall()
    player_count = len(all_players)

    teams_per_group = 3

    if request.method == "POST":
        try:
            teams_per_group = int(request.form["teams_per_group"])
        except (ValueError, KeyError):
            teams_per_group = 3

        min_players = teams_per_group * 2
        if player_count < min_players:
            conn.close()
            return f'<div class="pt-20 text-red-600 p-4">Not enough players! Need at least {min_players}.</div>'

        random.shuffle(all_players)

        if mode == "1v1":
            teams = [(p[0], None) for p in all_players]
        else:
            teams = []
            for i in range(0, len(all_players), 2):
                p1 = all_players[i][0]
                p2 = all_players[i+1][0] if i+1 < len(all_players) else None
                teams.append((p1, p2))

        random.shuffle(teams)

        total_teams = len(teams)
        num_groups = max(1, (total_teams + teams_per_group - 1) // teams_per_group)
        num_groups = min(num_groups, total_teams)

        groups = [[] for _ in range(num_groups)]
        for idx, team in enumerate(teams):
            group_idx = idx % num_groups
            groups[group_idx].append(team)

        c.execute("DELETE FROM group_assignments WHERE group_id IN (SELECT id FROM groups WHERE tournament_id=?)", (tid,))
        c.execute("DELETE FROM groups WHERE tournament_id=?", (tid,))

        for i, group_teams in enumerate(groups):
            if not group_teams: continue
            group_name = f"Group {chr(65 + i)}"
            c.execute("INSERT INTO groups (name, tournament_id) VALUES (?, ?)", (group_name, tid))
            gid = c.lastrowid
            for team in group_teams:
                p1, p2 = team
                c.execute("INSERT INTO group_assignments (player_id, group_id) VALUES (?, ?)", (p1, gid))
                if p2 is not None:
                    c.execute("INSERT INTO group_assignments (player_id, group_id) VALUES (?, ?)", (p2, gid))
        conn.commit()

    current_teams_per_group = teams_per_group

    c.execute("SELECT id, name FROM groups WHERE tournament_id=? ORDER BY name", (tid,))
    groups = c.fetchall()
    group_html = ""

    if groups:
        group_html += f'<h3 class="text-xl font-bold mb-4">Current Groups – {tour_name} ({mode})</h3>'
        for gid, gname in groups:
            c.execute("""SELECT p.id, p.name FROM group_assignments ga JOIN players p ON ga.player_id = p.id WHERE ga.group_id=? ORDER BY p.name""", (gid,))
            group_players = c.fetchall()
            teams_html = ""
            for i in range(0, len(group_players), 2 if mode == "2v2" else 1):
                p1 = group_players[i]
                p2 = group_players[i + 1] if (i + 1 < len(group_players) and mode == "2v2") else None
                if mode == "1v1":
                    team_display = p1[1]
                else:
                    team_names = sorted([p1[1], p2[1]]) if p2 else [p1[1]]
                    team_display = " / ".join(team_names)
                team_index = i // (2 if mode == "2v2" else 1)
                teams_html += f'<div class="flex items-center p-2 border-b last:border-b-0 bg-gray-50 dark:bg-gray-700 rounded"><span class="font-medium">Team {chr(65 + team_index)}</span><span class="ml-auto font-semibold">{team_display}</span></div>'
            group_html += f'''
            <div class="border dark:border-gray-700 p-4 rounded-lg mb-4 bg-white dark:bg-gray-800 shadow-sm">
              <h4 class="font-bold text-xl mb-3">{gname}</h4>
              <div class="space-y-1 text-sm">{teams_html}</div>
            </div>
            '''
        group_html += f'''
        <div class="mt-8 p-4 border-2 border-dashed border-yellow-300 dark:border-yellow-700 rounded-lg bg-yellow-50 dark:bg-yellow-900/20">
          <form hx-post="/tournament/{tid}/groups" hx-target="#groups-section" hx-swap="outerHTML" class="space-y-2">
            <input name="teams_per_group" type="hidden" value="{current_teams_per_group}">
            <button class="bg-gradient-to-r from-yellow-500 to-orange-500 hover:from-yellow-600 hover:to-orange-600 text-white px-6 py-3 rounded-lg w-full font-bold text-lg shadow-lg transform hover:-translate-y-0.5 transition-all">
              Re-randomize Groups
            </button>
          </form>
        </div>
        '''
    else:
        group_html = f'''
        <div class="text-center py-12">
          <h3 class="text-2xl font-bold mb-6">Create Groups ({mode})</h3>
          <p class="text-lg mb-8">Players: <span class="font-bold">{player_count}</span></p>
          <form hx-post="/tournament/{tid}/groups" hx-target="#groups-section" hx-swap="outerHTML" class="space-y-4 max-w-md mx-auto">
            <label class="block text-left">
              <span class="text-sm font-medium mb-2 block">Teams per group:</span>
              <input name="teams_per_group" type="number" min="1" value="{current_teams_per_group}" class="w-full p-3 border-2 border-gray-200 dark:border-gray-600 rounded-lg dark:bg-gray-700 text-lg"/>
            </label>
            <button class="bg-gradient-to-r from-green-500 to-green-600 hover:from-green-600 hover:to-green-700 text-white px-8 py-3 rounded-lg w-full font-bold text-lg shadow-lg transform hover:-translate-y-0.5 transition-all">
              Create Balanced Groups
            </button>
          </form>
        </div>
        '''

    conn.close()
    return f'<div class="pt-20 pb-10" id="groups-section">{group_html}</div>'

@app.route("/tournament/<int:tid>/schedule", methods=["GET","POST"])
def schedule_matches(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT lanes, mode FROM tournaments WHERE id=?", (tid,))
    tour_row = c.fetchone()
    if not tour_row:
        conn.close()
        return "Tournament not found", 404
    lanes, mode = tour_row
    
    if request.method == "POST":
        c.execute("DELETE FROM matches WHERE tournament_id=? AND is_ko=0", (tid,))
        c.execute("SELECT id FROM groups WHERE tournament_id=?", (tid,))
        groups = c.fetchall()
        if not groups:
            conn.close()
            return '<div class="pt-20 text-yellow-600 p-4">No groups found!</div>'

        all_matches = []

        for (gid,) in groups:
            c.execute("SELECT player_id FROM group_assignments WHERE group_id=?", (gid,))
            pids = [row[0] for row in c.fetchall()]
            if len(pids) < 2: continue

            if mode == "1v1":
                teams = [(pid, None) for pid in pids]
            else:
                teams = [(pids[i], pids[i+1] if i+1 < len(pids) else None) for i in range(0, len(pids), 2)]

            for (t1_p1, t1_p2), (t2_p1, t2_p2) in combinations(teams, 2):
                all_matches.append((gid, t1_p1, t1_p2, t2_p1, t2_p2))

        random.shuffle(all_matches)

        player_lane = {}
        active_lanes = [None] * lanes

        for match in all_matches:
            gid, t1_p1, t1_p2, t2_p1, t2_p2 = match
            players = {p for p in [t1_p1, t1_p2, t2_p1, t2_p2] if p is not None}

            available_lane = None
            for lane_idx in range(lanes):
                if active_lanes[lane_idx] is None:
                    if not any(p in player_lane and player_lane[p] != lane_idx for p in players):
                        available_lane = lane_idx
                        break

            if available_lane is not None:
                lane = available_lane + 1
                active_lanes[available_lane] = match
                for p in players:
                    player_lane[p] = available_lane

                c.execute("""INSERT INTO matches 
                             (tournament_id, group_id, team1_p1, team1_p2, team2_p1, team2_p2, 
                              lane, round_num, scheduled_at, is_ko)
                             VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 0)""",
                          (tid, gid, t1_p1, t1_p2, t2_p1, t2_p2, lane, datetime.now()))

        conn.commit()
        conn.close()
        filled = sum(1 for m in active_lanes if m is not None)
        return f'<div class="pt-20 bg-green-100 dark:bg-green-900 p-4 rounded">Smart schedule: {filled}/{lanes} lanes filled!</div>'
    
    c.execute("SELECT COUNT(*) FROM matches WHERE tournament_id=? AND is_ko=0", (tid,))
    count = c.fetchone()[0]
    conn.close()
    
    return f'''
    <div class="pt-20 pb-10">
      <h3 class="text-xl font-bold mb-4">Schedule Group Matches</h3>
      { '<p class="text-green-600 mb-4">Active: {count} matches</p>' if count else '' }
      <form hx-post="/tournament/{tid}/schedule" hx-target="#main" hx-swap="innerHTML">
        <button class="bg-green-600 text-white px-6 py-3 rounded-lg font-bold hover:bg-green-700 transition">
          Fill All Lanes (No Overlap)
        </button>
      </form>
    </div>
    '''

def render_lane_html(tid, lane):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("""SELECT m.id, p1.name, p2.name, p3.name, p4.name, m.score1, m.score2, 
                        m.completed, m.is_ko, m.ko_round, g.name
                 FROM matches m
                 LEFT JOIN players p1 ON m.team1_p1 = p1.id
                 LEFT JOIN players p2 ON m.team1_p2 = p2.id
                 LEFT JOIN players p3 ON m.team2_p1 = p3.id
                 LEFT JOIN players p4 ON m.team2_p2 = p4.id
                 LEFT JOIN groups g ON m.group_id = g.id
                 WHERE m.lane=? AND m.tournament_id=? AND m.completed=0
                 ORDER BY m.id ASC LIMIT 1""", (lane, tid))
    match = c.fetchone()
    conn.close()

    if not match:
        return f'''
        <div id="lane{lane}" class="border border-dashed dark:border-gray-700 p-8 rounded-lg text-center text-gray-500">
          Lane {lane}<br><small>Waiting</small>
        </div>
        '''

    mid, n1, n2, n3, n4, s1, s2, done, is_ko, ko_round, group_name = match
    team1 = f"{n1} {n2}".strip() if n2 else n1
    team2 = f"{n3} {n4}".strip() if n4 else n3
    label = group_name or "Group"

    end_button = ''
    if s1 >= 21 or s2 >= 21:
        end_button = f'''
        <button hx-post="/match/{mid}/end"
                hx-target="#lane{lane}"
                hx-swap="outerHTML"
                class="bg-green-600 text-white px-3 py-1 rounded text-sm w-full mt-2 hover:bg-green-700 transition">
          End Match
        </button>
        '''

    return f'''
    <div id="lane{lane}" class="border dark:border-gray-700 p-4 rounded-lg bg-white dark:bg-gray-800 shadow-sm">
      <div class="flex justify-between items-center mb-2">
        <h4 class="font-semibold">Lane {lane} <span class="text-xs text-gray-500">({label})</span></h4>
      </div>
      <div class="space-y-3">
        <div class="flex justify-between items-center">
          <span class="font-medium">{team1}</span>
          <div class="flex gap-1">
            <button hx-post="/match/{mid}/score" hx-vals='{{"team":1,"points":1}}' hx-target="#lane{lane}" hx-swap="outerHTML" class="bg-blue-600 text-white w-8 h-8 rounded hover:bg-blue-700">+</button>
            <button hx-post="/match/{mid}/score" hx-vals='{{"team":1,"points":3}}' hx-target="#lane{lane}" hx-swap="outerHTML" class="bg-blue-700 text-white w-8 h-8 rounded hover:bg-blue-800">+3</button>
            <span class="text-2xl font-bold w-12 text-center">{s1}</span>
          </div>
        </div>
        <div class="flex justify-between items-center">
          <span class="font-medium">{team2}</span>
          <div class="flex gap-1">
            <button hx-post="/match/{mid}/score" hx-vals='{{"team":2,"points":1}}' hx-target="#lane{lane}" hx-swap="outerHTML" class="bg-red-600 text-white w-8 h-8 rounded hover:bg-red-700">+</button>
            <button hx-post="/match/{mid}/score" hx-vals='{{"team":2,"points":3}}' hx-target="#lane{lane}" hx-swap="outerHTML" class="bg-red-700 text-white w-8 h-8 rounded hover:bg-red-800">+3</button>
            <span class="text-2xl font-bold w-12 text-center">{s2}</span>
          </div>
        </div>
        {end_button}
      </div>
    </div>
    '''

@app.route("/tournament/<int:tid>/scoreboard")
def scoreboard(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT lanes FROM tournaments WHERE id=?", (tid,))
    lanes = c.fetchone()[0]
    conn.close()
    
    html = '<div class="pt-20 pb-10"><h3 class="text-xl font-bold mb-4">Live Scoreboard</h3><div class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">'
    for lane in range(1, lanes+1):
        html += render_lane_html(tid, lane)
    html += '</div></div>'
    return html

@app.route("/match/<int:mid>/score", methods=["POST"])
def add_score(mid):
    team = request.form.get("team")
    points = request.form.get("points")
    try:
        team = int(team)
        points = int(points)
    except (TypeError, ValueError):
        return "", 400
    if team not in (1, 2) or points not in (1, 3):
        return "", 400

    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT score1, score2, lane, tournament_id FROM matches WHERE id=?", (mid,))
    row = c.fetchone()
    if not row: 
        conn.close()
        return "", 404
    s1, s2, lane, tid = row
    if team == 1: s1 += points
    else: s2 += points
    c.execute("UPDATE matches SET score1=?, score2=? WHERE id=?", (s1, s2, mid))
    conn.commit()
    conn.close()
    return render_lane_html(tid, lane)

@app.route("/match/<int:mid>/end", methods=["POST"])
def end_match(mid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    
    c.execute("""SELECT score1, score2, lane, tournament_id, 
                        team1_p1, team1_p2, team2_p1, team2_p2 
                 FROM matches WHERE id=?""", (mid,))
    row = c.fetchone()
    if not row: 
        conn.close()
        return "", 404
    s1, s2, lane, tid, t1_p1, t1_p2, t2_p1, t2_p2 = row
    
    c.execute("UPDATE matches SET completed=1 WHERE id=?", (mid,))

    c.execute("""SELECT team1_p1, team1_p2, team2_p1, team2_p2, lane 
                 FROM matches 
                 WHERE tournament_id=? AND completed=0 AND lane IS NOT NULL""", (tid,))
    active = c.fetchall()
    player_lane = {}
    for p1, p2, p3, p4, l in active:
        for p in [p1, p2, p3, p4]:
            if p: player_lane[p] = l

    c.execute("""SELECT id, group_id, team1_p1, team1_p2, team2_p1, team2_p2 
                 FROM matches 
                 WHERE tournament_id=? AND lane IS NULL AND completed=0 
                 ORDER BY id ASC""", (tid,))
    queued = c.fetchall()

    for qid, gid, qt1_p1, qt1_p2, qt2_p1, qt2_p2 in queued:
        q_players = {p for p in [qt1_p1, qt1_p2, qt2_p1, qt2_p2] if p}
        if not any(p in player_lane for p in q_players):
            c.execute("""UPDATE matches 
                         SET lane=?, scheduled_at=? 
                         WHERE id=?""", (lane, datetime.now(), qid))
            for p in q_players:
                player_lane[p] = lane
            break

    conn.commit()
    conn.close()
    return render_lane_html(tid, lane)

@app.route("/tournament/<int:tid>/matches")
def matches_list(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT name, mode, lanes FROM tournaments WHERE id=?", (tid,))
    tour = c.fetchone()
    if not tour:
        conn.close()
        return "Not found", 404
    name, mode, lanes = tour

    c.execute("""SELECT m.id, m.completed, m.lane, m.score1, m.score2,
                        p1.name, p2.name, p3.name, p4.name, g.id, g.name
                 FROM matches m
                 LEFT JOIN players p1 ON m.team1_p1 = p1.id
                 LEFT JOIN players p2 ON m.team1_p2 = p2.id
                 LEFT JOIN players p3 ON m.team2_p1 = p3.id
                 LEFT JOIN players p4 ON m.team2_p2 = p4.id
                 LEFT JOIN groups g ON m.group_id = g.id
                 WHERE m.tournament_id=? AND m.is_ko=0
                 ORDER BY m.completed ASC, m.id ASC""", (tid,))
    matches = c.fetchall()

    c.execute("SELECT id FROM groups WHERE tournament_id=?", (tid,))
    group_ids = [row[0] for row in c.fetchall()]
    standings = {gid: {} for gid in group_ids}

    for m in matches:
        if m[10] is None: continue
        gid = m[10]
        if gid not in standings:
            standings[gid] = {}

        team1_players = [p for p in [m[5], m[6]] if p]
        team2_players = [p for p in [m[7], m[8]] if p]
        team1_key = tuple(sorted(team1_players))
        team2_key = tuple(sorted(team2_players))

        if not team1_key or not team2_key:
            continue

        for t in [team1_key, team2_key]:
            if t not in standings[gid]:
                standings[gid][t] = {"wins": 0, "losses": 0, "points_for": 0, "points_against": 0, "played": 0}

        s1, s2 = m[3], m[4]
        if m[1]:
            standings[gid][team1_key]["played"] += 1
            standings[gid][team2_key]["played"] += 1
            standings[gid][team1_key]["points_for"] += s1
            standings[gid][team1_key]["points_against"] += s2
            standings[gid][team2_key]["points_for"] += s2
            standings[gid][team2_key]["points_against"] += s1
            if s1 > s2:
                standings[gid][team1_key]["wins"] += 1
                standings[gid][team2_key]["losses"] += 1
            else:
                standings[gid][team2_key]["wins"] += 1
                standings[gid][team1_key]["losses"] += 1

    standings_html = ""
    for gid in group_ids:
        c.execute("SELECT name FROM groups WHERE id=?", (gid,))
        g_row = c.fetchone()
        if not g_row: continue
        gname = g_row[0]

        if gid not in standings or not standings[gid]:
            standings_html += f'<p class="text-gray-500">No matches in {gname}</p>'
            continue

        team_stats = []
        for team_key, stats in standings[gid].items():
            team_name = " / ".join(team_key) if len(team_key) > 1 else team_key[0]
            win_pct = stats["wins"] / max(stats["played"], 1)
            diff = stats["points_for"] - stats["points_against"]
            team_stats.append((win_pct, stats["wins"], diff, stats["points_for"], stats["points_against"], stats["played"], team_name))

        team_stats.sort(key=lambda x: (-x[0], -x[1], -x[2]), reverse=True)

        rows = ""
        for rank, (_, wins, _, pf, pa, played, tname) in enumerate(team_stats, 1):
            rows += f'''
            <tr class="border-b dark:border-gray-700">
              <td class="p-3 text-center font-bold">{rank}</td>
              <td class="p-3 font-medium">{tname}</td>
              <td class="p-3 text-center">{played}</td>
              <td class="p-3 text-center">{wins}</td>
              <td class="p-3 text-center">{pf}</td>
              <td class="p-3 text-center">{pa}</td>
              <td class="p-3 text-center text-sm text-gray-600">+{pf-pa}</td>
            </tr>
            '''

        standings_html += f'''
        <div class="bg-white dark:bg-gray-800 rounded-lg shadow-sm border dark:border-gray-700 mb-6">
          <div class="bg-purple-100 dark:bg-purple-900 p-3 rounded-t-lg">
            <h5 class="font-bold text-purple-800 dark:text-purple-200">{gname} Standings</h5>
          </div>
          <table class="w-full text-sm">
            <thead class="bg-gray-50 dark:bg-gray-700 text-xs uppercase text-gray-600 dark:text-gray-300">
              <tr>
                <th class="p-3 text-center">#</th>
                <th class="p-3 text-left">Team</th>
                <th class="p-3 text-center">GP</th>
                <th class="p-3 text-center">W</th>
                <th class="p-3 text-center">PF</th>
                <th class="p-3 text-center">PA</th>
                <th class="p-3 text-center">DIFF</th>
              </tr>
            </thead>
            <tbody>
              {rows or '<tr><td colspan="7" class="p-8 text-center text-gray-500">No matches played</td></tr>'}
            </tbody>
          </table>
        </div>
        '''

    played = []
    upcoming = []

    for m in matches:
        mid, completed, lane, s1, s2, n1, n2, n3, n4, gid, gname = m
        if gid is None: continue
        team1 = f"{n1} {n2}".strip() if n2 else n1
        team2 = f"{n3} {n4}".strip() if n4 else n3
        group = gname or "—"
        score = f"{s1}–{s2}" if completed else "—"
        lane_str = f"Lane {lane}" if lane else "Queued"

        row = f'''
        <tr class="border-b dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700">
          <td class="p-3">{group}</td>
          <td class="p-3 font-medium">{team1}</td>
          <td class="p-3 text-center">{score}</td>
          <td class="p-3 font-medium">{team2}</td>
          <td class="p-3 text-sm text-gray-500 dark:text-gray-400">{lane_str}</td>
        </tr>
        '''
        if completed:
            played.append(row)
        else:
            upcoming.append(row)

    played_html = ''.join(played) or '<tr><td colspan="5" class="p-8 text-center text-gray-500">No matches played yet</td></tr>'
    upcoming_html = ''.join(upcoming) or '<tr><td colspan="5" class="p-8 text-center text-gray-500">No upcoming matches</td></tr>'

    return f'''
    <div class="pt-20 pb-10">
      <div class="flex justify-between items-center mb-6">
        <h3 class="text-2xl font-bold">Tournament Overview – {name}</h3>
        <button hx-get="/tournament/{tid}/dashboard" hx-target="#main" hx-swap="innerHTML"
                class="text-blue-600 hover:underline">Back</button>
      </div>

      <div class="mb-10">
        <h4 class="text-xl font-bold mb-4 text-purple-600">Group Standings</h4>
        {standings_html or '<p class="text-gray-500">No groups or matches yet.</p>'}
      </div>

      <div class="grid gap-8 md:grid-cols-2">
        <div class="bg-white dark:bg-gray-800 rounded-lg shadow-sm border dark:border-gray-700">
          <div class="bg-green-100 dark:bg-green-900 p-3 rounded-t-lg">
            <h4 class="font-bold text-green-800 dark:text-green-200">Played ({len(played)})</h4>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="bg-gray-50 dark:bg-gray-700 text-xs uppercase text-gray-600 dark:text-gray-300">
                <tr>
                  <th class="p-3 text-left">Group</th>
                  <th class="p-3 text-left">Team 1</th>
                  <th class="p-3 text-center">Score</th>
                  <th class="p-3 text-left">Team 2</th>
                  <th class="p-3 text-left">Lane</th>
                </tr>
              </thead>
              <tbody>
                {played_html}
              </tbody>
            </table>
          </div>
        </div>

        <div class="bg-white dark:bg-gray-800 rounded-lg shadow-sm border dark:border-gray-700">
          <div class="bg-blue-100 dark:bg-blue-900 p-3 rounded-t-lg">
            <h4 class="font-bold text-blue-800 dark:text-blue-200">To Play ({len(upcoming)})</h4>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="bg-gray-50 dark:bg-gray-700 text-xs uppercase text-gray-600 dark:text-gray-300">
                <tr>
                  <th class="p-3 text-left">Group</th>
                  <th class="p-3 text-left">Team 1</th>
                  <th class="p-3 text-center">Score</th>
                  <th class="p-3 text-left">Team 2</th>
                  <th class="p-3 text-left">Lane</th>
                </tr>
              </thead>
              <tbody>
                {upcoming_html}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="mt-6 text-center">
        <button hx-get="/tournament/{tid}/scoreboard" hx-target="#main" hx-swap="innerHTML"
                class="bg-orange-600 text-white px-6 py-2 rounded-lg hover:bg-orange-700 transition">
          Live Scoreboard
        </button>
      </div>
    </div>
    '''

@app.route("/tournament/<int:tid>", methods=["DELETE"])
def delete_tournament(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("DELETE FROM tournaments WHERE id=?", (tid,))
    conn.commit()
    conn.close()
    return '<script>htmx.ajax("GET","/init","#main",{"swap":"innerHTML"})</script>'

if __name__ == "__main__":
    app.run(debug=True)