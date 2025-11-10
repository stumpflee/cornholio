import sqlite3
import random
import itertools
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from datetime import datetime
import uvicorn
import csv
from pathlib import Path

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

DB_FILE = "tournament.db"
EXPORT_DIR = Path("export")
EXPORT_DIR.mkdir(exist_ok=True)

# ------------------------------------------------------------------
# DB Helpers
# ------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.executescript("""
        -- [Same schema as CLI version]
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            groups INTEGER,
            lanes INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS player_group (
            player_id INTEGER,
            group_id INTEGER,
            FOREIGN KEY(player_id) REFERENCES players(id) ON DELETE CASCADE,
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE,
            UNIQUE(player_id, group_id)
        );
        CREATE TABLE IF NOT EXISTS games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER,
            lane INTEGER,
            team1_p1 INTEGER,
            team1_p2 INTEGER,
            team2_p1 INTEGER,
            team2_p2 INTEGER,
            score_team1 INTEGER,
            score_team2 INTEGER,
            played_at TEXT,
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
        );
        """)

# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    init_db()
    with get_db() as conn:
        cfg = conn.execute("SELECT * FROM config WHERE id=1").fetchone()
        # sqlite3.Cursor doesn't have .scalar(); use fetchone()[0]
        pending_row = conn.execute("SELECT COUNT(*) FROM games WHERE score_team1 IS NULL").fetchone()
        pending = pending_row[0] if pending_row else 0
        completed_row = conn.execute("SELECT COUNT(*) FROM games WHERE score_team1 IS NOT NULL").fetchone()
        completed = completed_row[0] if completed_row else 0
    return templates.TemplateResponse("dashboard.html", {
        "request": request, "cfg": cfg, "pending": pending, "completed": completed
    })

# ── Players ───────────────────────────────────────────────────────
@app.get("/players", response_class=HTMLResponse)
async def players_page(request: Request):
    with get_db() as conn:
        players = conn.execute("SELECT * FROM players ORDER BY name").fetchall()
        groups = conn.execute("SELECT * FROM groups").fetchall()
        assignments = conn.execute("""
            SELECT p.id, p.name, g.id AS gid, g.name AS gname
            FROM players p
            LEFT JOIN player_group pg ON p.id = pg.player_id
            LEFT JOIN groups g ON pg.group_id = g.id
        """).fetchall()
    return templates.TemplateResponse("players.html", {
        "request": request, "players": players, "groups": groups, "assignments": assignments
    })

@app.post("/players/add")
async def add_player(name: str = Form(...)):
    try:
        with get_db() as conn:
            conn.execute("INSERT INTO players (name) VALUES (?)", (name,))
        return RedirectResponse("/players", status_code=303)
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Player already exists")

@app.post("/players/assign")
async def assign_player(player_id: int = Form(...), group_id: int = Form(...)):
    try:
        with get_db() as conn:
            conn.execute("INSERT INTO player_group (player_id, group_id) VALUES (?, ?)", (player_id, group_id))
    except sqlite3.IntegrityError:
        pass  # already assigned
    return RedirectResponse("/players", status_code=303)

# ── Setup ─────────────────────────────────────────────────────────
@app.get("/setup", response_class=HTMLResponse)
async def setup_page(request: Request):
    with get_db() as conn:
        cfg = conn.execute("SELECT * FROM config WHERE id=1").fetchone()
    return templates.TemplateResponse("setup.html", {"request": request, "cfg": cfg})

@app.post("/setup")
async def setup_tournament(groups: int = Form(...), lanes: int = Form(...)):
    with get_db() as conn:
        conn.execute("DELETE FROM config")
        conn.execute("INSERT INTO config (id, groups, lanes, created_at) VALUES (1, ?, ?, ?)",
                     (groups, lanes, datetime.now().isoformat()))
        conn.execute("DELETE FROM groups")
        for i in range(1, groups + 1):
            conn.execute("INSERT INTO groups (name) VALUES (?)", (f"Group {i}",))
    return RedirectResponse("/", status_code=303)

# ── Schedule ──────────────────────────────────────────────────────
@app.get("/schedule", response_class=HTMLResponse)
async def schedule_page(request: Request):
    with get_db() as conn:
        games = conn.execute("""
            SELECT g.*, gr.name AS gname,
                   p1.name AS t1p1, p2.name AS t1p2,
                   p3.name AS t2p1, p4.name AS t2p2
            FROM games g
            JOIN groups gr ON g.group_id = gr.id
            LEFT JOIN players p1 ON g.team1_p1 = p1.id
            LEFT JOIN players p2 ON g.team1_p2 = p2.id
            LEFT JOIN players p3 ON g.team2_p1 = p3.id
            LEFT JOIN players p4 ON g.team2_p2 = p4.id
            ORDER BY g.id
        """).fetchall()
    return templates.TemplateResponse("schedule.html", {"request": request, "games": games})

@app.post("/schedule/generate")
async def generate_schedule():
    with get_db() as conn:
        cfg = conn.execute("SELECT groups, lanes FROM config WHERE id=1").fetchone()
        if not cfg:
            raise HTTPException(400, "Create tournament first")
        groups_cnt, lanes = cfg["groups"], cfg["lanes"]
        conn.execute("DELETE FROM games")

        for gid in range(1, groups_cnt + 1):
            players = conn.execute("""
                SELECT p.id, p.name FROM players p
                JOIN player_group pg ON p.id = pg.player_id
                WHERE pg.group_id = ?
            """, (gid,)).fetchall()
            if len(players) < 2:
                continue
            random.shuffle(players)
            teams = [players[i:i+2] for i in range(0, len(players), 2)]
            if len(teams[-1]) == 1:
                teams.pop()
            matchups = list(itertools.combinations(teams, 2))
            random.shuffle(matchups)
            lane_cycle = itertools.cycle(range(1, lanes + 1))
            for team_a, team_b in matchups:
                lane = next(lane_cycle)
                t1p1, t1p2 = team_a[0]["id"], team_a[1]["id"] if len(team_a)>1 else None
                t2p1, t2p2 = team_b[0]["id"], team_b[1]["id"] if len(team_b)>1 else None
                conn.execute("""
                    INSERT INTO games
                    (group_id, lane, team1_p1, team1_p2, team2_p1, team2_p2)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (gid, lane, t1p1, t1p2, t2p1, t2p2))
    return RedirectResponse("/schedule", status_code=303)

# ── Record Score ──────────────────────────────────────────────────
@app.get("/record/{game_id}", response_class=HTMLResponse)
async def record_form(request: Request, game_id: int):
    with get_db() as conn:
        game = conn.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
        if not game or game["score_team1"] is not None:
            raise HTTPException(404)
        team1 = f"{player_name(game['team1_p1'])}" + (f" & {player_name(game['team1_p2'])}" if game['team1_p2'] else "")
        team2 = f"{player_name(game['team2_p1'])}" + (f" & {player_name(game['team2_p2'])}" if game['team2_p2'] else "")
    return templates.TemplateResponse("record.html", {
        "request": request, "game": game, "team1": team1, "team2": team2
    })

@app.post("/record/{game_id}")
async def record_score(game_id: int, score1: int = Form(...), score2: int = Form(...)):
    with get_db() as conn:
        conn.execute("""
            UPDATE games SET score_team1=?, score_team2=?, played_at=?
            WHERE id=?
        """, (score1, score2, datetime.now().isoformat(), game_id))
    return RedirectResponse("/scoreboard", status_code=303)

def player_name(pid):
    if not pid:
        return "—"
    with get_db() as conn:
        row = conn.execute("SELECT name FROM players WHERE id=?", (pid,)).fetchone()
        return row["name"] if row else "???"

# ── Scoreboard ────────────────────────────────────────────────────
@app.get("/scoreboard", response_class=HTMLResponse)
async def scoreboard_page(request: Request):
    standings = compute_standings()
    return templates.TemplateResponse("scoreboard.html", {
        "request": request, "standings": standings
    })

def compute_standings():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT gr.name AS gname,
                   p1.name AS t1p1, p2.name AS t1p2,
                   p3.name AS t2p1, p4.name AS t2p2,
                   g.score_team1, g.score_team2
            FROM games g
            JOIN groups gr ON g.group_id = gr.id
            LEFT JOIN players p1 ON g.team1_p1 = p1.id
            LEFT JOIN players p2 ON g.team1_p2 = p2.id
            LEFT JOIN players p3 ON g.team2_p1 = p3.id
            LEFT JOIN players p4 ON g.team2_p2 = p4.id
            WHERE g.score_team1 IS NOT NULL
        """).fetchall()

    standings = {}
    for r in rows:
        g = r["gname"]
        if g not in standings:
            standings[g] = {}
        team1 = tuple(sorted([r["t1p1"], r["t1p2"] if r["t1p2"] else None]))
        team2 = tuple(sorted([r["t2p1"], r["t2p2"] if r["t2p2"] else None]))
        for team, score, opp_score in [(team1, r["score_team1"], r["score_team2"]),
                                       (team2, r["score_team2"], r["score_team1"])]:
            key = tuple(p for p in team if p)
            if not key: continue
            if key not in standings[g]:
                standings[g][key] = {"wins":0, "losses":0, "pf":0, "pa":0, "name": ""}
            s = standings[g][key]
            s["pf"] += score
            s["pa"] += opp_score
            s["wins"] += 1 if score > opp_score else 0
            s["losses"] += 1 if score < opp_score else 0
            if not s["name"]:
                s["name"] = " & ".join(player_name(p) for p in key if p)

    # Sort
    for g in standings:
        standings[g] = sorted(
            standings[g].values(),
            key=lambda x: (-x["wins"], x["pf"] - x["pa"]),
        )
    return standings

# ── Export ───────────────────────────────────────────────────────
@app.get("/export/games")
async def export_games():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EXPORT_DIR / f"games_{timestamp}.csv"
    with get_db() as conn, open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["game_id","group","lane","team1","team2","score1","score2","played_at"])
        rows = conn.execute("""
            SELECT g.id, gr.name, g.lane,
                   p1.name||COALESCE(' & '||p2.name,'') AS team1,
                   p3.name||COALESCE(' & '||p4.name,'') AS team2,
                   g.score_team1, g.score_team2, g.played_at
            FROM games g
            JOIN groups gr ON g.group_id=gr.id
            LEFT JOIN players p1 ON g.team1_p1=p1.id
            LEFT JOIN players p2 ON g.team1_p2=p2.id
            LEFT JOIN players p3 ON g.team2_p1=p3.id
            LEFT JOIN players p4 ON g.team2_p2=p4.id
        """).fetchall()
        for r in rows:
            writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5] or "", r[6] or "", r[7] or ""])
    return FileResponse(path, filename=path.name, media_type="text/csv")

@app.get("/export/standings")
async def export_standings():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EXPORT_DIR / f"standings_{timestamp}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["group","team","wins","losses","points_for","points_against"])
        standings = compute_standings()
        for g, teams in standings.items():
            for t in teams:
                writer.writerow([g, t["name"], t["wins"], t["losses"], t["pf"], t["pa"]])
    return FileResponse(path, filename=path.name, media_type="text/csv")

# ------------------------------------------------------------------
# Run
# ------------------------------------------------------------------
if __name__ == "__main__":
    init_db()
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

