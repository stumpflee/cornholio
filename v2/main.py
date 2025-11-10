from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import uuid
import random

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# ----------------
# In-memory data
# ----------------
players = []  # [{id, name}]
teams = []    # [{id, players, name}]
groups = []   # [{id, members, matches}]
schedule = [] # [{id, a, b, scoreA, scoreB, lane, timeslot}]
standings = {} # {id: {wins, losses, pointsFor, pointsAgainst}}
mode = '1v1'
groups_count = 2
lanes = 2

# ----------------
# Utilities
# ----------------
def uid():
    return str(uuid.uuid4())[:8]

def shuffle(lst):
    a = lst[:]
    random.shuffle(a)
    return a

def round_robin(ids):
    matches = []
    n = len(ids)
    for i in range(n):
        for j in range(i+1, n):
            matches.append({'id': uid(), 'a': ids[i], 'b': ids[j], 'scoreA': None, 'scoreB': None, 'winner': None, 'status': 'pending'})
    return matches

def recompute_standings():
    global standings
    st = {}
    for g in groups:
        for m in g['members']:
            st[m['id']] = {'id': m['id'], 'name': m.get('name') or ' & '.join(p['name'] for p in m.get('players', [])), 'wins': 0, 'losses': 0, 'pointsFor': 0, 'pointsAgainst': 0}
        for match in g['matches']:
            if match['status'] != 'played':
                continue
            a = st[match['a']]
            b = st[match['b']]
            a['pointsFor'] += match['scoreA']
            a['pointsAgainst'] += match['scoreB']
            b['pointsFor'] += match['scoreB']
            b['pointsAgainst'] += match['scoreA']
            if match['winner'] == match['a']:
                a['wins'] +=1
                b['losses'] +=1
            elif match['winner'] == match['b']:
                b['wins'] +=1
                a['losses'] +=1
    standings = st

# ----------------
# Routes
# ----------------

@app.get('/', response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "players": players, "teams": teams, "groups": groups, "schedule": schedule, "standings": standings, "mode": mode, "groups_count": groups_count, "lanes": lanes})

# Players section
@app.post('/add_player', response_class=HTMLResponse)
def add_player(request: Request, name: str = Form(...)):
    players.append({'id': uid(), 'name': name})
    return templates.TemplateResponse("players.html", {"request": request, "players": players})

@app.post('/remove_player', response_class=HTMLResponse)
def remove_player(request: Request, id: str = Form(...)):
    global players
    players = [p for p in players if p['id'] != id]
    return templates.TemplateResponse("players.html", {"request": request, "players": players})

# Mode section
@app.post('/set_mode', response_class=HTMLResponse)
def set_mode(request: Request, new_mode: str = Form(...), lanes_input: int = Form(None)):
    global mode, lanes
    mode = new_mode
    if lanes_input:
        lanes = max(1, lanes_input)
    return templates.TemplateResponse("mode.html", {"request": request, "mode": mode, "lanes": lanes})

# Teams section
@app.post('/create_teams', response_class=HTMLResponse)
def create_teams(request: Request, randomize: bool = Form(True)):
    global teams
    if mode != '2v2':
        teams = []
    else:
        roster = shuffle(players) if randomize else players[:]
        t = []
        for i in range(0, len(roster), 2):
            if i+1 >= len(roster):
                break
            a = roster[i]
            b = roster[i+1]
            t.append({'id': uid(), 'players':[a,b], 'name': f"{a['name']} & {b['name']}"})
        teams = t
    return templates.TemplateResponse("teams.html", {"request": request, "teams": teams})

# Groups section
@app.post('/generate_schedule', response_class=HTMLResponse)
def generate_schedule(request: Request):
    global schedule
    all_matches = []
    for g in groups:
        for m in g['matches']:
            all_matches.append({**m, 'group': g['id']})

    remaining = all_matches[:]
    s = []
    timeslot = 0

    while remaining:
        slot_matches = []
        used_players = set()

        # Keep looping until we fill the slot or no matches can fit
        while len(slot_matches) < lanes:
            scheduled_this_round = False
            for m in remaining[:]:  # iterate over a copy
                a_players = set([m['a']])
                b_players = set([m['b']])
                if not (a_players & used_players or b_players & used_players):
                    slot_matches.append({**m, 'lane': len(slot_matches)+1, 'timeslot': timeslot})
                    used_players.update(a_players)
                    used_players.update(b_players)
                    remaining.remove(m)
                    scheduled_this_round = True
                    if len(slot_matches) >= lanes:
                        break
            if not scheduled_this_round:
                # No more matches can fit in this timeslot due to conflicts
                break

        timeslot += 1
        s.extend(slot_matches)

    schedule = s
    return templates.TemplateResponse("schedule.html", {"request": request, "schedule": schedule, "standings": standings})# Update match
@app.post('/update_match', response_class=HTMLResponse)
def update_match(request: Request, match_id: str = Form(...), scoreA: int = Form(...), scoreB: int = Form(...)):
    updated = False
    for g in groups:
        for m in g['matches']:
            if m['id'] == match_id:
                m['scoreA'] = scoreA
                m['scoreB'] = scoreB
                m['winner'] = m['a'] if scoreA > scoreB else (m['b'] if scoreB>scoreA else None)
                m['status']='played'
                updated = True
    if updated:
        recompute_standings()
    return templates.TemplateResponse("groups.html", {"request": request, "groups": groups, "standings": standings})
@app.post('/create_groups', response_class=HTMLResponse)
def create_groups(request: Request):
    global groups
    items = players if mode=='1v1' else teams
    if not items:
        return templates.TemplateResponse("groups.html", {"request": request, "groups": []})
    pool = shuffle(items)
    k = max(1, groups_count)
    g = [{'id': f'G{i+1}', 'members': [], 'matches': []} for i in range(k)]
    for idx,it in enumerate(pool):
        g[idx % k]['members'].append(it)
    for group in g:
        ids = [m['id'] for m in group['members']]
        group['matches'] = round_robin(ids)
    groups = g
    recompute_standings()
    return templates.TemplateResponse("groups.html", {"request": request, "groups": groups, "standings": standings})