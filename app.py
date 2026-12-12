"""MBCC's Streamlit interface, matching the native iPhone app's screens.

Run: streamlit run app.py
Data: the same fixed, live snapshot API as iPhone.
"""
import html
import importlib
import inspect
import json
import os
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from web_app import data, playoffs

ROOT = Path(__file__).resolve().parent
PAGES = ["Live", "Standings", "Bracket", "Season", "History", "Info"]
COLORS = ["#387bc4", "#bb612d", "#248363", "#8764ae", "#c2527a", "#248b96", "#5b68af", "#8a674b", "#c34b46", "#4d94ae"]
TROPHY = '<svg viewBox="0 0 24 28" aria-hidden="true"><path d="M6 2h12v8c0 5-2.5 8-6 8s-6-3-6-8V2Zm0 2H2v5c0 4 2 6 6 6M18 4h4v5c0 4-2 6-6 6M12 18v6M7 26h10" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>'


def esc(value):
    return html.escape(str(value), quote=True)


def name_label(value, snapshot=None):
    label = esc(data.display_name(value))
    viewer = data.viewer_player(snapshot) if snapshot else None
    if not viewer:
        return label
    style = "selected-player" if value == viewer else "other-player"
    return f'<span class="player-name {style}">{label}</span>'


def setting(name, default=None):
    if name.upper() in os.environ:
        return os.environ[name.upper()]
    try:
        return st.secrets.get("mbcc", {}).get(name.removeprefix("mbcc_"), default)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return default


def ensure_data_helpers():
    """Refresh an older module retained across a hosted source update."""
    global data

    def ready():
        try:
            inspect.signature(getattr(data, "championships", None)).bind(None, count_shared_wins=False)
        except (TypeError, ValueError):
            return False
        return (isinstance(getattr(data, "GROUP_LABELS", None), dict)
                and getattr(data, "KEYWORD_HEADER", None) == "X-MBCC-Keyword"
                and callable(getattr(data, "normalize_keyword", None))
                and callable(getattr(data, "keyword_identity", None))
                and callable(getattr(data, "pick_result", None))
                and callable(getattr(data, "verified_pick_result", None))
                and callable(getattr(data, "team_pick_style", None))
                and callable(getattr(data, "viewer_player", None))
                and callable(getattr(data, "display_name", None)))

    if ready():
        return
    importlib.invalidate_caches()
    data = importlib.reload(data)
    if not ready():
        st.error("The app update is incomplete. Publish app.py and web_app/data.py from the same commit, then reboot the Streamlit app from Manage app.")
        st.stop()


def ensure_playoff_helpers():
    """Recover a cached playoff module before calling newly deployed helpers."""
    global playoffs

    def ready():
        return all(callable(getattr(playoffs, name, None)) for name in
                   ("playoff_games", "playoff_standings", "bracket_nodes", "bracket_lines_html"))

    if ready():
        return
    importlib.invalidate_caches()
    try:
        playoffs = importlib.reload(playoffs)
    except ImportError:
        pass
    if not ready():
        st.error("The bracket update is incomplete. Publish app.py and web_app/playoffs.py from the same commit, then reboot the Streamlit app from Manage app.")
        st.stop()


@st.cache_data(ttl=60, show_spinner=False)
def fetch_snapshot(keyword=""):
    snapshot = data.fetch_api(data.DEFAULT_ENDPOINT, keyword=keyword) if keyword else data.fetch_api(data.DEFAULT_ENDPOINT)
    if snapshot.get("isDemo") is True:
        raise data.SnapshotError("Live results are temporarily unavailable. Try refreshing again.")
    return snapshot


def change_page():
    st.session_state.pop("detail", None)


def open_detail(kind, identifier=None):
    st.session_state.detail = (kind, identifier)


def settings():
    # Discard connection controls saved by older versions of the app.
    st.session_state.pop("data_source", None)
    st.session_state.pop("snapshot_url", None)
    with st.sidebar:
        st.header("Preferences")
        keyword = st.text_input("Keyword", value=setting("mbcc_group_keyword", ""), key="group_keyword",
                                type="password", placeholder="Enter keyword")
        st.divider()
        st.header("Player filters")
        st.toggle("Current players only", value=True, key="current_players_only")
        st.caption("Applies to every tab and game details. Turn off to include former players.")
        st.divider()
        st.caption("All dates and times use Eastern Time (ET).")
        if st.button("Refresh now", width="stretch"):
            fetch_snapshot.clear()
        st.caption("Results refresh every minute while this page is open.")
    return data.normalize_keyword(keyword)


def load_data(keyword=""):
    identity = ("iPhone backend", data.DEFAULT_ENDPOINT, data.keyword_identity(keyword))
    if st.session_state.get("source_identity") != identity:
        st.session_state.source_identity = identity
        st.session_state.pop("last_snapshot", None)
        st.session_state.pop("detail", None)
        for key in ("game_filter", "season_players", "game_players", "elimination_player", "history_player", "bracket_player", "bracket_saved_player", "bracket_game"):
            st.session_state.pop(key, None)
    try:
        snapshot = fetch_snapshot(keyword)
        previous = st.session_state.get("last_snapshot")
        if previous and previous.get("viewerPlayer") != snapshot.get("viewerPlayer"):
            if st.session_state.get("bracket_player") == previous.get("viewerPlayer"):
                st.session_state.pop("bracket_player", None)
                st.session_state.pop("bracket_saved_player", None)
        st.session_state.last_snapshot = snapshot
        return snapshot, None
    except Exception as error:
        message = str(error) if isinstance(error, data.SnapshotError) else "Couldn’t refresh MBCC. Check your internet connection and try again."
        saved = st.session_state.get("last_snapshot")
        if saved and saved.get("isDemo") is True:
            st.session_state.pop("last_snapshot", None)
            saved = None
        if saved:
            message += " Showing the last saved results for this connection."
        return saved, message


def date_label(value):
    try:
        return date.fromisoformat(value).strftime("%B %d, %Y").replace(" 0", " ")
    except (ValueError, TypeError):
        return value or ""


def card(key):
    return st.container(border=False, key="mbcc_card_" + key)


def avatar(player):
    return f'<span class="avatar" aria-hidden="true">{esc(player[:1])}</span>'


def post(update, latest=False, preview=False):
    if latest:
        st.markdown('<p class="eyebrow">LATEST UPDATE</p>', unsafe_allow_html=True)
    st.caption(date_label(update.get("publishedDate")))
    st.subheader(update.get("title") or "Today’s Update")
    if update.get("message"):
        message = esc(update["message"]).replace("\n", "<br>")
        copy_class = "post-copy post-preview" if preview else "post-copy"
        st.markdown(f'<div class="{copy_class}">{message}</div>', unsafe_allow_html=True)
    video = data.youtube_video(update.get("youtubeURL"))
    if video:
        label = esc(f'Watch {update.get("title", "the update")} on YouTube')
        st.markdown(f'''<a class="video-card" href="{esc(video['url'])}" target="_blank" rel="noopener noreferrer" aria-label="{label}">
<div class="video-picture"><img src="{esc(video['thumbnail'])}" alt="YouTube video thumbnail" loading="lazy"><span class="play" aria-hidden="true">▶</span></div>
<div class="video-footer"><span>Watch on YouTube</span><span aria-hidden="true">↗</span></div></a>''', unsafe_allow_html=True)
        st.caption("Opens in YouTube or your browser.")
    elif update.get("youtubeURL"):
        st.caption("The video is unavailable right now. Check back soon.")


def updates_view(snapshot):
    if st.button("← Back to Live", key="back_updates"):
        st.session_state.pop("detail", None)
        st.rerun()
    st.title("Today’s Update")
    posts = data.update_posts(snapshot)
    if not posts:
        st.info("No update yet. Check back for the latest MBCC news and videos.")
    for index, update in enumerate(posts):
        if index == 1:
            st.subheader("Previous updates")
        with card(f"post_{index}"):
            post(update, latest=index == 0)


def verification_badge(game, for_game=False):
    status = data.verification(game, for_game)
    symbol = "☑" if status == "verified" else "□"
    return f'<span class="verification {esc(status)}">{symbol} {esc(data.verification_label(status, for_game))}</span>'


def game_card(game, viewer=None):
    status = (game.get("live") or {}).get("status", "final" if data.is_final(game) else "scheduled").upper()
    verified_result = data.verified_pick_result(game, viewer)
    result_badge = ('<span class="personal-result won">✓ Won</span>' if verified_result == "correct" else
                    '<span class="personal-result lost">✕ Lost</span>' if verified_result == "incorrect" else "")
    lines = [f'<div class="game-heading"><strong>{esc(game["name"])}</strong><span class="game-status">{esc(status)}{result_badge}</span></div>']
    for side in ("away", "home"):
        team = game[f"{side}Team"]
        picked = viewer and game.get("picks", {}).get(viewer) == team
        outcome = (verified_result or "pending") if picked else None
        pick_class = f" viewer-pick pick-{outcome}" if picked else ""
        winner = game.get("winner") == team
        team_style = data.team_pick_style(game, team)
        label = f' aria-label="{esc(team)}; your pick; {esc(outcome)}"' if picked else ""
        lines.append(f'<div class="team-row{pick_class}"{label}><span class="team-name {team_style}">{esc(team)}{" <span aria-label=Winner>🏆</span>" if winner else ""}</span><strong>{esc(data.score(game.get(side + "Score")))}</strong></div>')
    pick = game.get("picks", {}).get(viewer) if viewer else None
    if pick and pick not in (game["homeTeam"], game["awayTeam"]):
        lines.append(f'<p class="personal-pick viewer-pick pick-{verified_result or "pending"}">Your pick: <strong>{esc(pick)}</strong></p>')
    if game.get("pointDifference") is not None:
        lines.append(f'<p class="small muted">Score difference: {esc(data.score(game["pointDifference"]))}</p>')
    lines.append(verification_badge(game))
    lines.append(f'<p class="game-meta"><span>{esc(data.kickoff_label(game))}</span><span>{esc(game.get("network", ""))}</span></p>')
    lines.append(verification_badge(game, for_game=True))
    playoff_round = playoffs.playoff_round(game["name"])
    if playoff_round is not None:
        lines.append(f'<p class="playoff-badge"><span aria-hidden="true">🏆</span> Playoff · {esc(playoffs.PLAYOFF_ROUNDS[playoff_round])}</p>')
    flags = []
    if game.get("upset") is True:
        flags.append("⚡ Upset pick game")
    if game.get("unanimous") is True:
        flags.append("Unanimous pick")
    if flags:
        lines.append('<p class="small muted">' + ' · '.join(esc(flag) for flag in flags) + '</p>')
    markup = ''.join(lines)
    result_class = " card-won" if verified_result == "correct" else " card-lost" if verified_result == "incorrect" else ""
    st.markdown(f'<div class="personalized-game{result_class}">{markup}</div>' if viewer else markup, unsafe_allow_html=True)
    fetched = data.parse_time((game.get("live") or {}).get("updatedAt"))
    if fetched:
        st.caption(f'{(game.get("live") or {}).get("source", "Live")} updated {fetched.astimezone(data.EASTERN).strftime("%b %d, %I:%M %p %Z")}')


def player_filter(snapshot, key):
    players = snapshot["players"]
    selected = st.session_state.get(key, players)
    valid = [name for name in selected if name in players]
    if key not in st.session_state or valid != selected:
        st.session_state[key] = valid
    return st.multiselect("Players", players, key=key, format_func=data.display_name)


def game_view(snapshot, identifier):
    origin = st.session_state.get("primary_nav_value", "Live")
    if st.button(f"← Back to {origin}", key="back_game"):
        st.session_state.pop("detail", None)
        st.rerun()
    st.title("Game details")
    game = next((item for item in snapshot["games"] if item["id"] == identifier), None)
    if game is None:
        st.info("This game is no longer in the current schedule.")
        return
    with card("game_detail"):
        game_card(game, data.viewer_player(snapshot))
    checks = game.get("fieldVerification")
    if checks:
        with st.expander("Compare with original entries", expanded=True):
            st.caption("Game verification checks the game name, kickoff and both opponents. Score verification checks both scores and their absolute difference.")
            for key, label in data.CHECKED_FIELDS:
                check = checks.get(key)
                if not check:
                    continue
                st.markdown(f'**{label}**')
                st.text(f'Live: {check["value"]}\n{check["source"]}: {check["originalValue"]}')
                if data.field_status(check) != "verified":
                    st.caption("Not verified: invalid, unavailable or outdated data." if data.field_status(check) == "unavailable" else check["reason"])
    if game.get("venue"):
        st.caption(game["venue"])
    espn_id = str(game.get("espnID") or "")
    if espn_id and espn_id.isascii() and espn_id.isdigit():
        st.link_button("Open ESPN Gamecast ↗", f"https://www.espn.com/college-football/game?gameId={espn_id}")
    st.subheader("Everyone’s picks")
    selected = player_filter(snapshot, "game_players")
    if not selected:
        st.info("Choose players to see their picks.")
    with card("game_picks"):
        for player in selected:
            pick = game.get("picks", {}).get(player)
            result = ""
            if data.is_final(game) and pick:
                correct = pick == game["winner"]
                result = f'<span class="pick-result {"correct" if correct else "incorrect"}">{"✓ Correct" if correct else "✕ Incorrect"}</span>'
            st.markdown(f'<div class="list-row">{avatar(player)}<strong>{name_label(player, snapshot)}</strong><div class="row-value">{esc(pick or "No pick")}{result}</div></div>', unsafe_allow_html=True)


def live_view(snapshot):
    posts = data.update_posts(snapshot)
    with card("latest_update"):
        st.markdown('<p class="eyebrow">◖ TODAY’S UPDATE</p>', unsafe_allow_html=True)
        if posts:
            post(posts[0], latest=True, preview=True)
        else:
            st.subheader("No update yet")
            st.write("Check back here for the latest MBCC news and videos.")
        st.button("View all updates →", key="all_updates", on_click=open_detail, args=("updates",), width="stretch")
    completed = sum(data.is_final(game) for game in snapshot["games"])
    total = len(snapshot["games"])
    progress = 100 * completed / max(total, 1)
    st.markdown(f'''<section class="season-hero"><div class="hero-top"><span>BOWL SEASON</span>{TROPHY}</div>
<h2>{esc(snapshot['season'])}</h2><p>Every game. Every pick. One chalice.</p>
<div class="season-totals"><span><strong>{completed}</strong> games in</span><span>{total - completed} to go</span></div>
<div class="season-progress" role="progressbar" aria-label="Season completion" aria-valuenow="{completed}" aria-valuemin="0" aria-valuemax="{max(total, 1)}"><span style="width:{progress}%"></span></div></section>''', unsafe_allow_html=True)
    standings = data.ranked(snapshot)
    if standings:
        leader = standings[0]
        with card("leader"):
            st.markdown(f'<div class="list-row">{avatar(leader["player"])}<div><p class="eyebrow">SETTING THE PACE</p><strong>{name_label(leader["player"], snapshot)}</strong></div><div class="row-value"><strong class="large-score">{leader["correct"]}</strong> <span class="muted">({esc(data.score(leader["overallScore"]))})</span><small>correct picks</small></div></div>', unsafe_allow_html=True)
    st.subheader("The games")
    viewer = data.viewer_player(snapshot)
    st.caption(f"Picks for {data.display_name(viewer)}" if viewer else "Scores and everyone’s picks, in one place.")
    if viewer:
        st.caption("Your pick is bold. Verified final results: green border = won; blue border = lost.")
    if "game_filter" not in st.session_state:
        st.session_state.game_filter = "Today" if data.filtered_games(snapshot["games"], "Today") else "All"
    mode = st.radio("Show games", ["Today", "Future", "All"], horizontal=True, key="game_filter", label_visibility="collapsed")
    if mode == "Today":
        st.caption("Today shows the next game day when there are no games today.")
    st.caption("All dates and times use Eastern Time (ET).")
    games = data.filtered_games(snapshot["games"], mode)
    if not games:
        st.info("No upcoming games. Switch to All to see this season’s results and picks.")
    for game in games:
        with card(f'game_{game["id"]}'):
            game_card(game, viewer)
            st.button("Everyone’s picks →", key=f'game_{game["id"]}', on_click=open_detail, args=("game", game["id"]), width="stretch")


def bracket_view(snapshot, *, users_loaded):
    bracket_games_view(snapshot)
    st.subheader("All-time playoff standings")
    if snapshot.get("group") == "sub" or snapshot.get("playoffHistoryScope") == "none":
        st.info("All-time playoff history is not tracked for these results.")
        return
    combined = snapshot.get("group") == "default+sub"
    error = snapshot.get("playoffStandingsError")
    # Older group-aware backends reported the intentionally absent subgroup
    # history as an error. Keep their valid main-group totals visible as well.
    if error and not (combined and error == "All-time playoff standings unavailable for: Subgroup."):
        st.warning(error if isinstance(error, str) and error.startswith("playoff_picks ")
                   else "Couldn’t load all-time playoff standings from the history spreadsheet.")
        if not snapshot.get("playoffStandings"):
            return
    rows = playoffs.playoff_standings(snapshot)
    if not rows:
        if users_loaded is None:
            st.info("The iPhone backend has not supplied playoff history. Deploy the updated backend to load it.")
        elif users_loaded:
            st.info(f"Loaded {users_loaded} historical users, but none match Current players only. Turn off that sidebar filter to see their standings.")
        else:
            st.info("The playoff worksheet returned no users. Check that playoff_picks has user names in its first row.")
        st.caption(f"Historical users loaded: {users_loaded if users_loaded is not None else 'not supplied'} · Users shown: 0")
        read = snapshot.get("playoffHistoryRead")
        if read:
            st.caption(f"Worksheet: {read['worksheet']} · Rows read: {read['rows']} · Columns read: {read['columns']}")
        return
    st.caption("All-time correct picks. Click a column heading to sort.")
    frame = pd.DataFrame({"player": [data.display_name(row["player"]) for row in rows],
                          "correctPlayoff": pd.array([row.get("correctPlayoff") for row in rows], dtype="Int64"),
                          "correctUnknownPlayoff": pd.array([row.get("correctUnknownPlayoff") for row in rows], dtype="Int64")})
    viewer = data.viewer_player(snapshot)
    if viewer:
        selected_rows = [row["player"] == viewer for row in rows]
        frame = frame.style.apply(lambda row: ["font-weight: bold" if selected_rows[row.name] else "font-weight: normal"] * len(row), axis=1)
    st.dataframe(frame, hide_index=True, width="stretch", row_height=38,
                 height=min(40 + len(rows) * 38, 640), key="playoff_standings_table",
                 column_config={
                     "player": st.column_config.TextColumn("User", width=140),
                     "correctPlayoff": st.column_config.NumberColumn("Correct playoff games", width=180, format="%d",
                                                     help="Correct playoff games, all time"),
                     "correctUnknownPlayoff": st.column_config.NumberColumn("Correct unknown playoff games", width=230, format="%d",
                                                     help="Correct unknown playoff games, all time"),
                 })


def bracket_games_view(snapshot):
    st.subheader("The road to the championship")
    st.caption(snapshot["season"])
    rounds = playoffs.playoff_games(snapshot)
    games = [game for _, entries in rounds for game in entries]
    if not games:
        st.info("The playoff bracket isn’t available yet. Games will appear here when the schedule includes playoff rounds.")
        return
    players = snapshot["players"]
    if "bracket_player" not in st.session_state:
        st.session_state.bracket_player = st.session_state.get("bracket_saved_player", data.viewer_player(snapshot) or "")
    if st.session_state.get("bracket_player") not in [""] + players:
        st.session_state.pop("bracket_player", None)
    player = st.selectbox("Show picks for", [""] + players, format_func=lambda value: data.display_name(value) if value else "Results only", key="bracket_player")
    st.session_state.bracket_saved_player = player
    completed = sum(data.is_final(game) for game in games)
    st.caption(f"{completed} of {len(games)} playoff games complete · Swipe or scroll sideways to see every round.")
    nodes = playoffs.bracket_nodes(snapshot)
    by_id = {node["game"]["id"]: node for node in nodes}
    headings, columns = [], []
    for index, (title, entries) in enumerate(rounds):
        cards = []
        for node in [node for node in nodes if node["round"] == index]:
            game = node["game"]
            position = f'grid-column:{index + 1};grid-row:{node["row"] + 1}/span 2'
            status = (game.get("live") or {}).get("status", "final" if data.is_final(game) else "scheduled").upper()
            lines = [f'<article class="bracket-game" style="{position}" data-game-id="{esc(game["id"])}"><p class="eyebrow">{esc(status)}</p><h3>{esc(game["name"])}</h3>']
            for side in ("away", "home"):
                team = game[side + "Team"]
                won = data.is_final(game) and team == game.get("winner")
                picked = player and game.get("picks", {}).get(player) == team
                pick_class = f" viewer-pick pick-{data.pick_result(game, player)}" if picked else ""
                team_style = data.team_pick_style(game, team)
                lines.append(f'<div class="bracket-team {"bracket-winner" if won else ""}{pick_class}"><span class="{team_style}">{esc(team)}{" <span aria-label=Winner>✓</span>" if won else ""}</span><strong>{esc(data.score(game.get(side + "Score")))}</strong></div>')
            lines.append(f'<p class="small muted">{esc(data.kickoff_label(game))}</p>')
            lines.append(verification_badge(game))
            if player:
                pick = game.get("picks", {}).get(player)
                result, style = "", ""
                if pick and data.is_final(game):
                    correct = pick == game["winner"]
                    result, style = (" · ✓ Correct", "correct") if correct else (" · ✕ Incorrect", "incorrect")
                lines.append(f'<p class="bracket-pick {style}">Pick: <strong>{esc(pick or "No pick")}</strong>{result}</p>')
            destination = by_id.get(node["destination"])
            if destination:
                lines.append(f'<p class="bracket-advance">Winner → {esc(destination["game"]["name"])}</p>')
            elif index == 3:
                lines.append('<p class="bracket-advance">Winner is the national champion</p>')
            lines.append('</article>')
            cards.append(''.join(lines))
        if not entries:
            cards.append(f'<div class="bracket-empty muted" style="grid-column:{index + 1};grid-row:1">Awaiting the schedule</div>')
        headings.append(f'<div class="bracket-round-heading" role="heading" aria-level="2"><p class="eyebrow">ROUND {index + 1}</p><p class="bracket-round-title">{esc(title)}</p></div>')
        columns.append(f'<section class="bracket-round" aria-label="{esc(title)}">{"".join(cards)}</section>')
    row_count = max([8] + [node["row"] + 2 for node in nodes])
    st.markdown(f'<div class="bracket-scroll" role="region" aria-label="Playoff bracket by round" tabindex="0"><div class="bracket-board"><div class="bracket-headings">{"".join(headings)}</div><div class="playoff-bracket" style="grid-template-rows:repeat({row_count},1fr)">{playoffs.bracket_lines_html(nodes)}{"".join(columns)}</div></div></div>', unsafe_allow_html=True)
    st.caption("Follow the arrows to see where each winner advances. Matchups and scores update with the published schedule.")
    final = rounds[-1][1]
    if len(final) == 1 and data.is_final(final[0]):
        st.success(f'🏆 National champion: {final[0]["winner"]}')
    st.subheader("Explore a game")
    by_id = {game["id"]: game for game in games}
    if st.session_state.get("bracket_game") not in by_id:
        st.session_state.pop("bracket_game", None)
    identifier = st.selectbox("Playoff game", list(by_id), format_func=lambda value: by_id[value]["name"], key="bracket_game")
    st.button("Game details and everyone’s picks →", key="bracket_details", on_click=open_detail, args=("game", identifier), width="stretch")


def standings_view(snapshot):
    st.subheader("The race/run/walk/crawl for the trophy")
    completed = sum(data.is_final(game) for game in snapshot["games"])
    st.caption(f'{len(snapshot["players"])} players · {completed} of {len(snapshot["games"])} games complete')
    margin = st.radio("Leaderboard", ["Correct picks", "Point difference"], horizontal=True, key="standings_metric", label_visibility="collapsed") == "Point difference"
    standings = data.ranked(snapshot, margin)
    with card("standings"):
        for entry in standings:
            rank = data.rank_number(standings, entry, margin)
            if margin:
                value = esc(data.score(entry["pointDifference"]))
                subtitle = f'{entry["correct"]} correct picks'
            else:
                value = f'{entry["correct"]} <span class="secondary-score">({esc(data.score(entry["overallScore"]))})</span>'
                subtitle = "Correct picks"
            st.markdown(f'<div class="list-row"><span class="rank {"leading" if rank == 1 else ""}">{rank}</span>{avatar(entry["player"])}<div><strong>{name_label(entry["player"], snapshot)}</strong><small>{subtitle}</small></div><div class="row-value large-score">{value}</div></div>', unsafe_allow_html=True)
    st.caption("Points gained in wins, minus points lost in losses, for each player’s picks." if margin else "Correct picks are the official score. The smaller value in parentheses is the MBCC score from the spreadsheet.")


def chart_theme(chart):
    return chart.configure_view(strokeWidth=0).configure_axis(gridColor="#e5e3df", labelColor="#6b7280", titleColor="#6b7280").configure_legend(orient="bottom", title=None)


def season_view(snapshot):
    st.subheader("CHARTS!!")
    selected = player_filter(snapshot, "season_players")
    viewer = data.viewer_player(snapshot)
    labels = {player: data.display_name(player) for player in snapshot["players"]}
    label_expression = f'({json.dumps(labels)})[datum.label] || datum.label'
    label_weight = alt.ExprRef(expr=f"datum.value === {json.dumps(viewer)} ? 'bold' : 'normal'") if viewer else "normal"
    color = alt.Color("player:N", scale=alt.Scale(domain=snapshot["players"], range=COLORS), legend=alt.Legend(title=None, labelExpr=label_expression, labelFontWeight=label_weight))
    with card("correct_chart"):
        st.subheader("Correct picks")
        rows = [dict(row, playerLabel=data.display_name(row["player"])) for row in snapshot["standings"] if row["player"] in selected]
        if rows:
            chart = alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                x=alt.X("player:N", title=None, sort=selected, axis=alt.Axis(labelExpr=label_expression, labelFontWeight=label_weight)), y=alt.Y("correct:Q", title="Correct picks", axis=alt.Axis(tickMinStep=1)),
                stroke=alt.condition(alt.datum.player == viewer, alt.value("#172432"), alt.value("transparent")),
                strokeWidth=alt.condition(alt.datum.player == viewer, alt.value(2.5), alt.value(0)),
                color=color, tooltip=[alt.Tooltip("playerLabel:N", title="Player"), alt.Tooltip("correct:Q", title="Correct picks")]).properties(height=240)
            st.altair_chart(chart_theme(chart), use_container_width=True)
        else:
            st.info("Choose players to see the charts.")
    metric = st.radio("Progress metric", ["Correct picks", "Point chaos"], horizontal=True, key="progress_metric")
    field = "pointDifference" if metric == "Point chaos" else "correct"
    with card("progress_chart"):
        st.subheader("Point Chaos Argyle" if field == "pointDifference" else "Argyle chart")
        st.caption("Progress after each completed game")
        points = [{"player": player, "playerLabel": data.display_name(player), "game": point["gameIndex"], "value": point[field][player]}
                  for point in snapshot["progress"] for player in selected if player in point[field]]
        if points:
            chart = alt.Chart(pd.DataFrame(points)).mark_line(point=True).encode(
                x=alt.X("game:Q", title="Games completed", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y("value:Q", title=metric), color=color,
                strokeWidth=alt.condition(alt.datum.player == viewer, alt.value(4), alt.value(1.8 if viewer else 2.5)),
                tooltip=[alt.Tooltip("playerLabel:N", title="Player"), alt.Tooltip("game:Q", title="Game"), alt.Tooltip("value:Q", title=metric)]).properties(height=280)
            st.altair_chart(chart_theme(chart), use_container_width=True)
        else:
            st.info("Choose players to see the charts." if not selected else "Charts appear after the first result.")
    st.subheader("Elimination check")
    st.caption("Who can still reach the top?")
    if not snapshot["players"]:
        st.info("No players match the sidebar filter.")
        return
    if st.session_state.get("elimination_player") not in snapshot["players"]:
        st.session_state.pop("elimination_player", None)
    with card("elimination"):
        player = st.selectbox("Player", snapshot["players"], key="elimination_player", format_func=data.display_name)
        result = data.elimination(snapshot, player)
        (st.warning if result["eliminated"] else st.success)("Eliminated" if result["eliminated"] else "Not yet eliminated")
        st.write(f'{result["best"]} correct picks in {data.display_name(player)}’s best case')
        for comparison in result["comparisons"]:
            st.markdown(f'<div class="comparison-row"><span>{name_label(comparison["player"], snapshot)}</span><strong>{comparison["correct"]}</strong></div>', unsafe_allow_html=True)
        st.caption("Assumes this player wins every remaining possible pick, then compares the shared picks others would also win. Ties remain alive. Like the iPhone app, this check does not solve every possible playoff bracket.")
    with st.expander("Full elimination matrix"):
        matrix = {name: {row["player"]: row["correct"] for row in data.elimination(snapshot, name)["comparisons"]} for name in snapshot["players"]}
        frame = pd.DataFrame.from_dict(matrix, orient="index").rename_axis("Best case for ↓")
        viewer = data.viewer_player(snapshot)
        if viewer:
            # Style by stable IDs before hiding internal suffixes in labels.
            frame = frame.style.apply(lambda row: ["font-weight: bold" if row.name == viewer or name == viewer else "font-weight: normal" for name in row.index], axis=1)
            frame.data.index = frame.data.index.map(data.display_name)
        else:
            frame = frame.rename(index=data.display_name)
        st.dataframe(frame, width="stretch",
                     column_config={name: st.column_config.NumberColumn(label=data.display_name(name)) for name in frame.columns})


def history_view(snapshot):
    st.subheader("Summaries going back over a decade")
    st.caption("Mehfoud Bowl Challenge Chalice")
    with card("history_filters"):
        players = ["All Players"] + sorted({row["player"] for row in snapshot["history"] + snapshot["careers"]})
        if st.session_state.get("history_player") not in players:
            st.session_state.pop("history_player", None)
        player = st.selectbox("Player", players, key="history_player", format_func=data.display_name)
        more = st.toggle("Show more than winners", key="history_more")
    st.subheader("Player season breakdown")
    entries = [row for row in snapshot["history"] if (more or data.is_winner(row)) and (player == "All Players" or row["player"] == player)]
    if not entries:
        st.info("No matching results. Try changing the sidebar player filter or showing more than winners.")
    for index, row in enumerate(sorted(entries, key=lambda row: row["season"], reverse=True)):
        with card(f"history_{index}"):
            st.markdown(f'<div class="comparison-row"><span class="eyebrow">{name_label(row["season"])}</span><span class="small muted">{esc(row["award"])}</span></div><div class="list-row"><strong>{name_label(row["player"], snapshot)}</strong><strong class="row-value">{row["percentage"]:.1%}</strong></div><p class="small muted">{row["correct"]} correct of {row["games"]} picks</p>', unsafe_allow_html=True)
    st.subheader("Player career breakdown")
    with card("careers"):
        for row in snapshot["careers"]:
            if player == "All Players" or row["player"] == player:
                st.markdown(f'<div class="list-row"><strong>{name_label(row["player"], snapshot)}</strong><div class="row-value"><strong>{row["percentage"]:.1%}</strong><small>{row["wins"]} W · {row["losses"]} L</small></div></div>', unsafe_allow_html=True)
    st.subheader("MBCC season breakdown")
    with card("seasons"):
        for row in sorted(snapshot["seasons"], key=lambda row: row["season"], reverse=True):
            st.markdown(f'<div class="list-row"><div><strong>{name_label(row["season"])}</strong><small>{row["wins"]} W · {row["losses"]} L</small></div><strong class="row-value">{row["percentage"]:.1%}</strong></div>', unsafe_allow_html=True)


def info_view(snapshot, *, count_shared_wins=False):
    with card("info_intro"):
        st.markdown(f'<div class="info-trophy">{TROPHY}</div>', unsafe_allow_html=True)
        st.subheader("Decision making at its finest, with a name as good as it should be: MBCC")
        st.write("Pick the most games correctly to win. Root for your teams to win big—or lose by as little as possible—to build your point difference.")
    if snapshot.get("group", "default") == "default":
        st.subheader("Tiebreakers")
        st.caption("In order, to decide first versus second")
        rules = ["Point spread", "Correct upset picks", "Correct playoff bracket picks", "Potential upset picks attempted", "Point spread of correct upset picks", "Point spread of playoff bracket picks", "Point spread of all attempted upset picks", "MBCC commemorative coin flip"]
        with card("tiebreakers"):
            for index, rule in enumerate(rules, 1):
                st.markdown(f'<div class="rule-row"><strong>{index}</strong><span>{rule}</span></div>', unsafe_allow_html=True)
        st.subheader("The winnings")
        st.caption("Rules carried over from the 2025–26 app")
        with card("winnings"):
            for title, amount, detail in [("First place", "$300", "Most correct picks, tiebreakers if needed, and a name on the trophy."), ("Second place", "~$150", "Best point difference; prize is whatever is in the change jar."), ("Hokie Prize", "$300", "Split between those who beat Papa Smurf’s number of wins.")]:
                st.markdown(f'<div class="comparison-row"><strong>{title}</strong><strong class="prize">{amount}</strong></div>', unsafe_allow_html=True)
                st.write(detail)
    with card("trophies"):
        st.subheader("The trophy cabinet")
        st.caption("Current players" if st.session_state.get("current_players_only", True) else "Every player, past and present")
        for record in data.championships(snapshot, count_shared_wins=count_shared_wins):
            trophies = TROPHY * record["fullWins"] + ''.join(f'<span class="half-trophy">{TROPHY}</span>' for _ in range(record["halfTrophyCount"]))
            kids_trophies = snapshot.get("group") == "sub" or (
                snapshot.get("group") == "default+sub" and record["player"].endswith(" [Sub]"))
            trophy_class = "trophy-row row-value kids-trophies" if kids_trophies else "trophy-row row-value"
            description = f'{record["fullWins"]} outright championships'
            if count_shared_wins:
                description += f', {record["sharedWins"]} shared championships'
            st.markdown(f'<div class="list-row"><strong>{name_label(record["player"], snapshot)}</strong><span class="{trophy_class}" role="img" aria-label="{esc(description)}">{trophies}</span></div>', unsafe_allow_html=True)
        st.caption("Half trophies mark shared championships. Nicholas and Joseph shared the first MBCC."
                   if count_shared_wins else "Ties aren't wins.")
    with card("about_data"):
        st.subheader("About the data")
        st.write("The app refreshes every minute while open. Standings and history retain their spreadsheet calculations.")
        st.caption("All dates and times use Eastern Time (ET).")


@st.fragment(run_every=60)
def current_screen(keyword=""):
    snapshot, error = load_data(keyword)
    page = st.session_state.get("primary_nav_value", "Live")
    detail = st.session_state.get("detail")
    if not detail:
        st.title("MBCC" if page == "Live" else page)
    if error:
        st.warning(error)
    if snapshot is None:
        st.subheader("Connect to MBCC")
        st.write("Check your internet connection, then use Refresh now in the sidebar to try again.")
        return
    history_rows = snapshot.get("playoffStandings")
    users_loaded = len(history_rows) if history_rows is not None else None
    snapshot = data.filter_current_players(snapshot, st.session_state.get("current_players_only", True))
    if detail and detail[0] == "updates":
        updates_view(snapshot)
    elif detail and detail[0] == "game":
        game_view(snapshot, detail[1])
    elif page == "Live":
        live_view(snapshot)
    elif page == "Standings":
        standings_view(snapshot)
    elif page == "Bracket":
        bracket_view(snapshot, users_loaded=users_loaded)
    elif page == "Season":
        season_view(snapshot)
    elif page == "History":
        history_view(snapshot)
    else:
        info_view(snapshot)
    updated = data.parse_time(snapshot["updatedAt"])
    st.caption(f'Updated {updated.astimezone(data.EASTERN).strftime("%b %d, %Y · %I:%M %p %Z")}')


def main():
    st.set_page_config(page_title="MBCC", page_icon="🏆", layout="centered", initial_sidebar_state="collapsed")
    ensure_data_helpers()
    ensure_playoff_helpers()
    st.markdown('<style>' + (ROOT / "web_app/styles.css").read_text() + '</style>', unsafe_allow_html=True)
    keyword = settings()
    with st.container(key="primary_nav"):
        st.radio("Main navigation", PAGES, horizontal=True, key="primary_nav_value", label_visibility="collapsed", on_change=change_page, width="stretch")
    current_screen(keyword)


if __name__ == "__main__":
    main()
