from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///cornholio.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# ---------------------
# Models
# ---------------------

tournament_players = db.Table(
    'tournament_players',
    db.Column('tournament_id', db.Integer, db.ForeignKey('tournament.id')),
    db.Column('player_id', db.Integer, db.ForeignKey('player.id'))
)

class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    surname = db.Column(db.String(100))
    image = db.Column(db.String(200), nullable=True)

class Tournament(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200))
    mode = db.Column(db.String(10))  # '1v1' or '2v2'
    groups = db.Column(db.Integer)
    lanes = db.Column(db.Integer)
    players = db.relationship("Player", secondary=tournament_players, backref="tournaments")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tournament_id = db.Column(db.Integer, db.ForeignKey("tournament.id"))
    players = db.relationship("Player", secondary="team_players")
    name = db.Column(db.String(100))

class TeamPlayers(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"))
    player_id = db.Column(db.Integer, db.ForeignKey("player.id"))

class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tournament_id = db.Column(db.Integer, db.ForeignKey("tournament.id"))
    team1_id = db.Column(db.Integer, db.ForeignKey("team.id"))
    team2_id = db.Column(db.Integer, db.ForeignKey("team.id"))
    lane = db.Column(db.Integer)
    score1 = db.Column(db.Integer, default=0)
    score2 = db.Column(db.Integer, default=0)
    finished = db.Column(db.Boolean, default=False)
    stage = db.Column(db.String(20), default="group")  # group or KO

    team1 = db.relationship("Team", foreign_keys=[team1_id])
    team2 = db.relationship("Team", foreign_keys=[team2_id])

# ---------------------
# Initialize DB
# ---------------------

with app.app_context():
    db.create_all()

# ---------------------
# Routes
# ---------------------

@app.route("/")
def index():
    return render_template("index.html")

# ----- Players -----
@app.route("/players")
def players():
    all_players = Player.query.all()
    return render_template("players.html", players=all_players)

@app.route("/players/add", methods=["POST"])
def add_player():
    name = request.form.get("name")
    surname = request.form.get("surname")
    image = request.form.get("image")
    if name and surname:
        p = Player(name=name, surname=surname, image=image)
        db.session.add(p)
        db.session.commit()
        if request.headers.get("HX-Request") == "true":
            # Return the new player HTML snippet for HTMX
            return f'''
            <div class="flex items-center space-x-4 mb-2 bg-gray-700 p-2 rounded">
                {'<img src="'+image+'" class="w-12 h-12 rounded-full object-cover">' if image else ''}
                <span class="text-white font-semibold">{name} {surname}</span>
            </div>
            '''
    return redirect(url_for("players"))

# ----- Tournaments -----
@app.route("/tournaments")
def tournaments():
    tournaments = Tournament.query.order_by(Tournament.id.desc()).all()
    return render_template("tournaments.html", tournaments=tournaments)

@app.route("/tournament/new", methods=["GET", "POST"])
def new_tournament():
    if request.method == "POST":
        name = request.form.get("name")
        mode = request.form.get("mode")
        groups = int(request.form.get("groups"))
        lanes = int(request.form.get("lanes"))
        player_ids = request.form.getlist("players")  # list of player IDs
        tournament = Tournament(name=name, mode=mode, groups=groups, lanes=lanes)
        db.session.add(tournament)
        db.session.commit()
        for pid in player_ids:
            player = Player.query.get(int(pid))
            if player:
                tournament.players.append(player)
        db.session.commit()
        # create teams and schedule games
        create_teams_and_schedule(tournament)
        return redirect(url_for("tournaments"))
    else:
        all_players = Player.query.all()
        return render_template("new_tournament.html", players=all_players)

# ----- Live -----
@app.route("/tournament/<int:tournament_id>/live")
def live_tournament(tournament_id):
    tournament = Tournament.query.get_or_404(tournament_id)
    games = Game.query.filter_by(tournament_id=tournament.id).order_by(Game.lane.asc()).all()
    if request.headers.get("HX-Request") == "true":
        return render_template("live_games_partial.html", games=games, tournament=tournament)
    return render_template("live_games.html", tournament=tournament)

@app.route("/tournament/<int:tournament_id>/update_score/<int:game_id>", methods=["POST"])
def update_score(tournament_id, game_id):
    game = Game.query.get_or_404(game_id)
    score1 = int(request.form.get("score1", 0))
    score2 = int(request.form.get("score2", 0))
    game.score1 = score1
    game.score2 = score2
    # mark finished if a team reached 21
    if score1 >= 21 or score2 >= 21:
        game.finished = True
    db.session.commit()
    tournament = Tournament.query.get_or_404(tournament_id)
    games = Game.query.filter_by(tournament_id=tournament.id).order_by(Game.lane.asc()).all()
    return render_template("live_games_partial.html", games=games, tournament=tournament)

# ----- Schedule -----
@app.route("/tournament/<int:tournament_id>/schedule")
def tournament_schedule(tournament_id):
    tournament = Tournament.query.get_or_404(tournament_id)
    games = Game.query.filter_by(tournament_id=tournament.id).order_by(Game.id.asc()).all()
    return render_template("schedule.html", tournament=tournament, games=games)

# ----- Results -----
@app.route("/tournament/<int:tournament_id>/results")
def tournament_results(tournament_id):
    tournament = Tournament.query.get_or_404(tournament_id)
    games = Game.query.filter_by(tournament_id=tournament.id).order_by(Game.id.asc()).all()
    group_standings = get_standings(tournament)

    if not isinstance(group_standings, dict):
        group_standings = {}  # fallback to empty dict

    return render_template(
        "results.html",
        tournament=tournament,
        games=games,
        group_standings=group_standings
    )

@app.route("/players/<int:player_id>/edit", methods=["GET", "POST"])
def edit_player(player_id):
    player = Player.query.get_or_404(player_id)

    if request.method == "POST":
        player.name = request.form["name"]
        player.surname = request.form["surname"]
        player.image = request.form["image"]  # optional image URL
        db.session.commit()
        return redirect(url_for("players"))

    return render_template("edit_player.html", player=player)

@app.route("/players/<int:player_id>/delete", methods=["POST"])
def delete_player(player_id):
    player = Player.query.get_or_404(player_id)
    db.session.delete(player)
    db.session.commit()
    return redirect(url_for("players"))


# ---------------------
# Tournament Logic
# ---------------------

def create_teams_and_schedule(tournament):
    import random
    players = tournament.players[:]
    random.shuffle(players)
    # Create teams
    teams = []
    if tournament.mode == "1v1":
        for p in players:
            t = Team(tournament_id=tournament.id, name=f"{p.name}")
            db.session.add(t)
            db.session.commit()
            t.players.append(p)
            db.session.commit()
            teams.append(t)
    else:  # 2v2
        for i in range(0, len(players), 2):
            if i+1 < len(players):
                t = Team(tournament_id=tournament.id, name=f"{players[i].name}/{players[i+1].name}")
                db.session.add(t)
                db.session.commit()
                t.players.extend([players[i], players[i+1]])
                db.session.commit()
                teams.append(t)
    # Round-robin group stage
    group_size = len(teams) // tournament.groups
    groups = [teams[i*group_size:(i+1)*group_size] for i in range(tournament.groups)]
    for g_idx, group in enumerate(groups):
        for i in range(len(group)):
            for j in range(i+1, len(group)):
                game = Game(
                    tournament_id=tournament.id,
                    team1_id=group[i].id,
                    team2_id=group[j].id,
                    lane=(i % tournament.lanes) + 1,
                    stage="group"
                )
                db.session.add(game)
    db.session.commit()
    # TODO: Generate KO phase

def get_standings(tournament):
    """
    Returns a dictionary of standings for a tournament.
    Structure: { "Group 1": { "Team A": points, ... }, "No Group": {...} }
    """
    groups = {}

    games = Game.query.filter_by(tournament_id=tournament.id).all()
    for game in games:
        # Use a default group name, since Game.group does not exist
        group_name = f"Group {game.group_id}" if hasattr(game, "group_id") else "All Groups"

        if group_name not in groups:
            groups[group_name] = {}

        for team in [game.team1, game.team2]:
            if not team:
                continue
            if team.name not in groups[group_name]:
                groups[group_name][team.name] = 0

        if game.finished:
            if game.score1 > game.score2:
                groups[group_name][game.team1.name] += 2
            elif game.score2 > game.score1:
                groups[group_name][game.team2.name] += 2
            else:
                groups[group_name][game.team1.name] += 1
                groups[group_name][game.team2.name] += 1

    return groups


# ---------------------
# Run App
# ---------------------
if __name__ == "__main__":
    app.run(debug=True)
