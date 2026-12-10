"""Group playoff games from the shared MBCC snapshot into rounds."""
import re
from html import escape

from web_app.data import parse_time

PLAYOFF_ROUNDS = ("First round", "Quarterfinals", "Semifinals", "Championship")


# Verified 2026–27 CFP bracket, keyed by ESPN event rather than kickoff order.
# https://collegefootballplayoff.com/sports/2026/8/9/bracket
# slot: (round, position, next slot, ESPN event)
PLAYOFF_PATHS = {
    "FR_5_12": (0, 0, "QF_4", "401874297"),
    "FR_8_9": (0, 1, "QF_1", "401874295"),
    "FR_6_11": (0, 2, "QF_3", "401874296"),
    "FR_7_10": (0, 3, "QF_2", "401874298"),
    "QF_4": (1, 0, "SF_1_4", "401874321"),
    "QF_1": (1, 1, "SF_1_4", "401874342"),
    "QF_3": (1, 2, "SF_2_3", "401874320"),
    "QF_2": (1, 3, "SF_2_3", "401874299"),
    "SF_1_4": (2, 0, "FINAL", "401874300"),
    "SF_2_3": (2, 1, "FINAL", "401874301"),
    "FINAL": (3, 0, None, "401874322"),
}


def playoff_slot(game):
    round_index = playoff_round(game["name"])
    explicit = game.get("playoffSlot")
    if isinstance(explicit, str) and explicit in PLAYOFF_PATHS and PLAYOFF_PATHS[explicit][0] == round_index:
        return explicit
    event = game.get("espnID") or game["id"].removeprefix("espn:")
    if "2026-07-01" <= game["startTime"][:10] < "2027-07-01":
        return next((slot for slot, (stage, _, _, identifier) in PLAYOFF_PATHS.items()
                     if identifier == event and stage == round_index), None)
    return None


def bracket_nodes(snapshot):
    """Place actual games on their paths; never infer feeders from date order."""
    games = [game for _, entries in playoff_games(snapshot) for game in entries]
    slots = [playoff_slot(game) for game in games]
    unique = {slot: game for slot, game in zip(slots, games) if slot and slots.count(slot) == 1}
    nodes = []
    for stage, (_, entries) in enumerate(playoff_games(snapshot)):
        occupied = {PLAYOFF_PATHS[slot][1] for slot in unique if PLAYOFF_PATHS[slot][0] == stage}
        for game in entries:
            slot = playoff_slot(game)
            path = PLAYOFF_PATHS[slot] if slot in unique else None
            if path:
                position = path[1]
            else:
                position = next(index for index in range(len(entries) + 4) if index not in occupied)
                occupied.add(position)
            row = position * (4 if stage == 2 else 2) + (3 if stage == 3 else 1 if stage == 2 else 0)
            target = unique.get(path[2]) if path else None
            nodes.append(dict(game=game, round=stage, row=row,
                              destination=target["id"] if target else None))
    return sorted(nodes, key=lambda node: (node["round"], node["row"]))


def bracket_lines_html(nodes):
    """Scale the line canvas with the grid so text and picks can change height."""
    by_id = {node["game"]["id"]: node for node in nodes}
    paths = []
    for node in nodes:
        target = by_id.get(node["destination"])
        if not target:
            continue
        start = node["round"] * 302 + 250
        end = start + 52
        source_y, target_y = (node["row"] + 1) * 100, (target["row"] + 1) * 100
        paths.append(f'<path data-from="{escape(node["game"]["id"], quote=True)}" '
                     f'data-to="{escape(target["game"]["id"], quote=True)}" '
                     f'd="M {start} {source_y} H {start + 26} V {target_y} H {end} '
                     f'M {end - 6} {target_y - 6} L {end} {target_y} L {end - 6} {target_y + 6}"/>')
    height = max([8] + [node["row"] + 2 for node in nodes]) * 100
    return (f'<svg class="bracket-lines" viewBox="0 0 1156 {height}" preserveAspectRatio="none" '
            'aria-hidden="true" focusable="false">' + ''.join(paths) + '</svg>')


def playoff_round(name):
    # Require a playoff label: ordinary bowl names can change rounds by season.
    name = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    if "college football playoff" not in name and not re.search(r"\bcfp\b", name):
        return None
    if "quarterfinal" in name or "quarter final" in name:
        return 1
    if "semifinal" in name or "semi final" in name:
        return 2
    if "championship" in name:
        return 3
    if "first round" in name or "1st round" in name:
        return 0
    return None


def playoff_games(snapshot):
    rounds = [[] for _ in PLAYOFF_ROUNDS]
    for game in snapshot["games"]:
        index = playoff_round(game["name"])
        if index is not None:
            rounds[index].append(game)
    for games in rounds:
        games.sort(key=lambda game: (parse_time(game["startTime"]), game["id"]))
    return list(zip(PLAYOFF_ROUNDS, rounds))


def playoff_standings(snapshot):
    if snapshot.get("group") == "sub" or snapshot.get("playoffHistoryScope") == "none":
        return []
    return sorted(snapshot.get("playoffStandings") or [], key=lambda row: (
        -(row["correctPlayoff"] if row.get("correctPlayoff") is not None else -1),
        -(row["correctUnknownPlayoff"] if row.get("correctUnknownPlayoff") is not None else -1),
        row["player"].casefold()))
