"""Group playoff games from the shared MBCC snapshot into rounds."""
import re
from html import escape

from web_app.data import parse_time

PLAYOFF_ROUNDS = ("First round", "Quarterfinals", "Semifinals", "Championship")


def advancement_paths_html():
    """The CFP seed paths, independent of unconfirmed bowl assignments.

    Source: https://collegefootballplayoff.com/sports/2026/8/9/bracket-place-holder
    SVG lines sit behind a text grid so labels can wrap and grow with browser text.
    """
    seeds = ((5, 12, 4), (8, 9, 1), (6, 11, 3), (7, 10, 2))
    nodes = []
    for index, (higher, lower, bye) in enumerate(seeds):
        nodes.append((0, index * 2 + 1, f"First round {index + 1}",
                      f"No. {higher}", f"No. {lower}", f"Quarterfinal {index + 1}"))
        nodes.append((1, index * 2 + 1, f"Quarterfinal {index + 1}",
                      f"No. {bye} · First-round bye", f"First round {index + 1} winner", f"Semifinal {index // 2 + 1}"))
    for index in range(2):
        nodes.append((2, index * 4 + 2, f"Semifinal {index + 1}",
                      f"Quarterfinal {index * 2 + 1} winner", f"Quarterfinal {index * 2 + 2} winner", "Championship"))
    nodes.append((3, 4, "Championship", "Semifinal 1 winner", "Semifinal 2 winner", None))

    # The grid uses eight equal rows. These y coordinates follow row centers;
    # preserveAspectRatio=none keeps the lines aligned as text height changes.
    connectors = []
    for column, source_rows, target_rows in (
        (0, (100, 300, 500, 700), (100, 300, 500, 700)),
        (1, (100, 300, 500, 700), (200, 200, 600, 600)),
        (2, (200, 600), (400, 400)),
    ):
        start = column * 276 + 224
        end = start + 52
        middle = start + 26
        for source, target in zip(source_rows, target_rows):
            connectors.append(f'<path d="M {start} {source} H {middle} V {target} H {end} '
                              f'M {end - 6} {target - 6} L {end} {target} L {end - 6} {target + 6}"/>')
    svg = ('<svg class="seed-path-lines" viewBox="0 0 1052 800" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
           + ''.join(connectors) + '</svg>')
    cards = []
    for column, row, title, first, second, destination in sorted(nodes):
        advancement = f"Winner advances to {destination}." if destination else "Winner is the national champion."
        label = escape(f"{title}: {first} versus {second}. {advancement}", quote=True)
        cards.append(f'<article class="seed-path-node" style="grid-column:{column + 1};grid-row:{row}/span 2" aria-label="{label}">'
                     f'<p class="eyebrow">{escape(title)}</p><p class="seed-path-team">{escape(first)}</p>'
                     f'<p class="seed-path-team">{escape(second)}</p></article>')
    return ('<div class="bracket-scroll" role="region" aria-label="Playoff advancement paths" tabindex="0">'
            '<div class="seed-path-grid">' + svg + ''.join(cards) + '</div></div>')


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
