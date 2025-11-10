from flask import Flask, render_template, request, redirect, url_for
import random
import itertools
import json
import os

app = Flask(__name__)

# --- Globals ---
players = []
games = []

lanes = 2
groups_count = 2
mode = "2v2"       # 1v1 or 2v2
team_type = "random"  # random or fixed teams
GAMES_FILE = "games.json"
PLAYERS_FILE = "players.json"



# --- Helpers ---

def load_players():
    if os.path.exists(PLAYERS_FILE):
        with open(PLAYERS_FILE, "r") as f:
            return json.load(f)
    return []

def save_players(players_list):
    with open(PLAYERS_FILE, "w") as f:
        json.dump(players_list, f, indent=2)

def save_games():
    with open(GAMES_FILE, "w") as f:
        json.dump(games, f)

def load_games():
    global games
    if os.path.exists(GAMES_FILE):
        with open(GAMES_FILE, "r") as f:
            games[:] = json.load(f)  # modify global list in-place

def load_games_file():
    if os.path.exists(GAMES_FILE):
        with open(GAMES_FILE, "r") as f:
            return json.load(f)
    return []

def save_games_file(games_data):
    with open(GAMES_FILE, "w") as f:
        json.dump(games_data, f)


def split_into_groups(players_list, num_groups):
    """Split players evenly into groups."""
    shuffled = players_list.copy()
    random.shuffle(shuffled)
    groups = [[] for _ in range(num_groups)]
    for idx, player in enumerate(shuffled):
        groups[idx % num_groups].append(player)
    return groups

def generate_group_stage():
    """Create round-robin games within groups."""
    global games
    games.clear()
    lane_counter = 0

    groups_list = split_into_groups(players, groups_count)
    for group_idx, group_players in enumerate(groups_list, start=1):
        team_size = 1 if mode == "1v1" else 2
        teams = [group_players[i:i+team_size] for i in range(0, len(group_players), team_size)]

        # Round-robin matchups
        for t1, t2 in itertools.combinations(teams, 2):
            lane_counter = (lane_counter % lanes) + 1
            games.append({
                "team1": t1,
                "team2": t2,
                "group": group_idx,
                "lane": lane_counter,
                "score1": 0,
                "score2": 0,
                "active": False,
                "stage": "group"
            })

def get_standings(games_data):
    """Compute standings per group from the provided games list."""
    standings = {}
    for game in games_data:
        if game.get("stage") != "group":
            continue
        group = game.get("group")
        if group not in standings:
            standings[group] = {}
        # compute scores
        team1 = tuple(game["team1"])
        team2 = tuple(game["team2"])
        standings[group][team1] = standings[group].get(team1, 0) + game.get("score1", 0)
        standings[group][team2] = standings[group].get(team2, 0) + game.get("score2", 0)
    # convert to sorted lists
    sorted_standings = {g: sorted(teams.items(), key=lambda x: x[1], reverse=True) for g, teams in standings.items()}
    return sorted_standings


def generate_KO_phase(top_per_group=2):
    """Create KO bracket from group stage standings."""
    global games
    lane_counter = 0
    KO_teams = []

    standings = get_standings()
    for group, teams in standings.items():
        for team, _ in teams[:top_per_group]:
            KO_teams.append(list(team))

    # Pair teams for KO
    for i in range(0, len(KO_teams), 2):
        if i+1 < len(KO_teams):
            lane_counter = (lane_counter % lanes) + 1
            games.append({
                "team1": KO_teams[i],
                "team2": KO_teams[i+1],
                "group": None,
                "lane": lane_counter,
                "score1": 0,
                "score2": 0,
                "active": False,
                "stage": "KO"
            })

# app.py - add helper
def get_teams():
    """Return list of teams based on current mode."""
    team_size = 1 if mode == "1v1" else 2
    teams = [players[i:i+team_size] for i in range(0, len(players), team_size)]
    return teams

# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/setup", methods=["GET", "POST"])
def setup():
    global lanes, groups_count, mode, team_type
    if request.method == "POST":
        lanes = int(request.form.get("lanes"))
        groups_count = int(request.form.get("groups"))
        mode = request.form.get("mode")
        team_type = request.form.get("team_type")
    return render_template("setup.html", lanes=lanes, groups_count=groups_count, mode=mode, team_type=team_type)

@app.route("/players", methods=["GET", "POST"])
def manage_players():
    all_players = load_players()
    
    if request.method == "POST":
        new_player = request.form.get("player_name", "").strip()
        if new_player and new_player not in all_players:
            all_players.append(new_player)
            save_players(all_players)
    
    return render_template("players.html", players=all_players)


@app.route("/schedule")
def schedule_view():
    """Show all scheduled games (group + KO)."""
    # Generate group stage if not already generated
    if not any(g["stage"] == "group" for g in games):
        generate_group_stage()
    return render_template("schedule.html", games=games)


@app.route("/live")
def live_games_view():
    current_games = load_games_file()
    return render_template("live_games.html", games=current_games, lanes=lanes)

@app.route("/update_score/<int:game_idx>", methods=["POST"])
def update_score_live(game_idx):
    games_data = load_games_file()
    try:
        score1 = int(request.form.get("score1", 0))
        score2 = int(request.form.get("score2", 0))
        games_data[game_idx]["score1"] = score1
        games_data[game_idx]["score2"] = score2
        # End game if score >= 21
        if score1 >= 21 or score2 >= 21:
            games_data[game_idx]["active"] = False
    except ValueError:
        pass
    save_games_file(games_data)
    return render_template("live_games_partial.html", games=games_data)

@app.route("/start_ko", methods=["POST"])
def start_ko():
    generate_KO_phase()
    return render_template("live_games_partial.html", games=games)

# app.py - update route
@app.route("/teams")
def view_teams():
    return render_template("teams.html", players=players, teams=get_teams())

@app.route("/results")
def results():
    current_games = load_games_file()
    group_standings = get_standings(current_games)
    ko_games = [g for g in current_games if g.get("stage") == "KO"]
    return render_template("results.html", group_standings=group_standings, ko_games=ko_games)

@app.route("/toggle_game/<int:game_idx>", methods=["POST"])
def toggle_game(game_idx):
    games_data = load_games_file()
    games_data[game_idx]["active"] = not games_data[game_idx]["active"]
    save_games_file(games_data)
    return render_template("live_games_partial.html", games=games_data)

@app.route("/setup_tournament", methods=["POST"])
def setup_tournament():
    selected_players = request.form.getlist("selected_players")
    if not selected_players:
        return "No players selected!", 400

    global players, games
    players = selected_players  # players in this tournament
    games = []  # reset games
    save_games_file(games)  # reset saved games

    # Redirect to setup page
    return redirect("/setup")  # or redirect(url_for("setup")) if your route is named 'setup'



if __name__ == "__main__":
    app.run(debug=True)
