import sqlite3
import random
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)
DB = "tournament.db"

# -----------------------
# DB setup (create tables)
# -----------------------
def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS tournaments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS players(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS tournament_players(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tournament_id INTEGER,
        player_id INTEGER
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS matches(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tournament_id INTEGER,
        team1_p1 INTEGER,
        team1_p2 INTEGER,
        team2_p1 INTEGER,
        team2_p2 INTEGER,
        score1 INTEGER DEFAULT 0,
        score2 INTEGER DEFAULT 0,
        lane INTEGER,
        completed INTEGER DEFAULT 0,
        is_ko INTEGER DEFAULT 0,
        ko_round TEXT
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS groups(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tournament_id INTEGER,
        name TEXT
    )""")
    c.execute("""
    CREATE TABLE IF NOT EXISTS group_assignments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_id INTEGER,
        player_id INTEGER
    )""")
    conn.commit()
    conn.close()

init_db()

# -----------------------
# Start page
# -----------------------
@app.route("/")
def index():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT id, name FROM tournaments ORDER BY id DESC")
    tournaments = c.fetchall()
    conn.close()
    return render_template("index.html", tournaments=tournaments)

# -----------------------
# Create new tournament
# -----------------------
@app.route("/tournament/new", methods=["POST"])
def new_tournament():
    name = request.form.get("name")
    if not name: name = "Tournament "+str(random.randint(100,999))
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("INSERT INTO tournaments(name) VALUES (?)", (name,))
    tid = c.lastrowid
    conn.commit()
    conn.close()
    return redirect(url_for("tournament_dashboard", tid=tid))

# -----------------------
# Tournament dashboard
# -----------------------
@app.route("/tournament/<int:tid>")
def tournament_dashboard(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT name FROM tournaments WHERE id=?", (tid,))
    t = c.fetchone()
    conn.close()
    if not t: return "Tournament not found", 404
    return render_template("dashboard.html", tournament={"id":tid,"name":t[0]})

# -----------------------
# Add players
# -----------------------
@app.route("/tournament/<int:tid>/add_player", methods=["POST"])
def add_player(tid):
    pname = request.form.get("name")
    if not pname: pname = "Player "+str(random.randint(1,999))
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("INSERT INTO players(name) VALUES (?)", (pname,))
    pid = c.lastrowid
    c.execute("INSERT INTO tournament_players(tournament_id,player_id) VALUES (?,?)", (tid,pid))
    conn.commit()
    conn.close()
    return redirect(url_for("tournament_dashboard", tid=tid))

# -----------------------
# Generate round-robin matches
# -----------------------
@app.route("/tournament/<int:tid>/generate_rr", methods=["POST"])
def generate_rr(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT player_id FROM tournament_players WHERE tournament_id=?", (tid,))
    players = [p[0] for p in c.fetchall()]
    random.shuffle(players)
    lanes = 1
    for i in range(len(players)):
        for j in range(i+1,len(players)):
            c.execute("""INSERT INTO matches(tournament_id,team1_p1,team2_p1,lane) 
                         VALUES (?,?,?,?)""",(tid,players[i],players[j],lanes))
            lanes += 1
    conn.commit()
    conn.close()
    return redirect(url_for("tournament_dashboard", tid=tid))

# -----------------------
# Generate KO bracket
# -----------------------
@app.route("/tournament/<int:tid>/generate_ko", methods=["POST"])
def generate_ko(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()

    # Simple KO: take all winners (highest score1-score2) from matches
    c.execute("SELECT id, team1_p1, team1_p2, team2_p1, team2_p2, score1, score2 FROM matches WHERE tournament_id=? AND completed=1 AND is_ko=0", (tid,))
    winners = []
    for m in c.fetchall():
        mid,t1p1,t1p2,t2p1,t2p2,s1,s2 = m
        if s1>=s2:
            winners.append((t1p1,t1p2))
        else:
            winners.append((t2p1,t2p2))

    # Generate first KO round
    random.shuffle(winners)
    round_num = 1
    for i in range(0,len(winners),2):
        t1 = winners[i]
        t2 = winners[i+1] if i+1<len(winners) else (None,None)
        c.execute("""INSERT INTO matches(tournament_id,team1_p1,team1_p2,team2_p1,team2_p2,is_ko,ko_round)
                     VALUES (?,?,?,?,?,1,?)""",(tid,t1[0],t1[1],t2[0],t2[1],f"R{round_num}"))
    conn.commit()
    conn.close()
    return redirect(url_for("tournament_dashboard", tid=tid))

# -----------------------
# Add score (live-editable)
# -----------------------
@app.route("/match/<int:mid>/score", methods=["POST"])
def add_score(mid):
    team = int(request.form.get("team"))
    points = int(request.form.get("points"))
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT score1, score2, lane, tournament_id, is_ko, ko_round, team1_p1, team1_p2, team2_p1, team2_p2 FROM matches WHERE id=?", (mid,))
    row = c.fetchone()
    if not row: return "Match not found", 404
    s1,s2,lane,tid,is_ko,ko_round,t1p1,t1p2,t2p1,t2p2 = row
    if team==1: s1+=points
    else: s2+=points

    completed = 0
    if s1>=21 or s2>=21:
        completed = 1
        if is_ko:
            # Advance winner
            winner1,winner2 = t1p1,t1p2
            if s2>=21:
                winner1,winner2 = t2p1,t2p2
            if winner1:
                next_round_num = int(ko_round[1:])+1
                c.execute("""INSERT INTO matches(tournament_id,team1_p1,team1_p2,is_ko,ko_round)
                             VALUES (?,?,?,?,?)""",(tid,winner1,winner2,1,f"R{next_round_num}"))

    c.execute("UPDATE matches SET score1=?, score2=?, completed=? WHERE id=?",(s1,s2,completed,mid))
    conn.commit()
    conn.close()
    return f"OK"

# -----------------------
# Render live matches
# -----------------------
@app.route("/tournament/<int:tid>/live")
def live_matches(tid):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("""SELECT m.id, p1.name, p2.name, p3.name, p4.name, m.score1, m.score2, m.completed, m.is_ko, m.ko_round
                 FROM matches m
                 LEFT JOIN players p1 ON m.team1_p1 = p1.id
                 LEFT JOIN players p2 ON m.team1_p2 = p2.id
                 LEFT JOIN players p3 ON m.team2_p1 = p3.id
                 LEFT JOIN players p4 ON m.team2_p2 = p4.id
                 WHERE m.tournament_id=? ORDER BY m.id""",(tid,))
    matches = c.fetchall()
    conn.close()
    return render_template("live.html", matches=matches, tid=tid)

# -----------------------
# Run server
# -----------------------
if __name__=="__main__":
    app.run(debug=True)
