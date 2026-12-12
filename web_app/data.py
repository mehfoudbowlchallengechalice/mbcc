"""The same display rules as ios/MBCC/Models.swift, without UI dependencies."""
import json
import base64
import hashlib
import math
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
DEFAULT_ENDPOINT = "https://mbcc-api-jarvycxodq-ue.a.run.app/api/snapshot"
GROUP_LABELS = {"default": "Main group", "sub": "Subgroup", "default+sub": "Main group + subgroup"}
KEYWORD_HEADER = "X-MBCC-Keyword"
ROOT = Path(__file__).resolve().parents[1]
CHECKED_FIELDS = (
    ("name", "Game name"),
    ("startTime", "Kickoff"), ("awayTeam", "Away team"), ("homeTeam", "Home team"),
    ("awayScore", "Away score"), ("homeScore", "Home score"), ("pointDifference", "Score difference"),
)


class SnapshotError(ValueError):
    pass


def display_name(value):
    """Show original names while keeping combined-group lookup keys distinct."""
    value = str(value)
    for suffix in (" [Main]", " [Sub]"):
        if value.endswith(suffix):
            return value[:-len(suffix)]
    return value


def normalize_keyword(value):
    # The API alone resolves arbitrary private values. Do not classify them here.
    return (value or "").strip()


def connection_endpoint(endpoint):
    """Remove legacy selectors; private entries are sent only in a header."""
    parts = urlsplit(endpoint)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key not in {"group", "keyword"}]
    return urlunsplit(parts._replace(query=urlencode(query)))


def keyword_identity(value):
    return hashlib.sha256(normalize_keyword(value).encode("utf-8")).hexdigest()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None  # Never forward a private header to a redirect target.


def urlopen(request, timeout):
    return build_opener(_NoRedirect).open(request, timeout=timeout)


def parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def valid_endpoint(value):
    try:
        parts = urlsplit(value)
        port = parts.port
        return bool(parts.hostname and not parts.username and not parts.password and not parts.fragment
                    and (parts.scheme == "https" or parts.scheme == "http"
                         and parts.hostname in {"localhost", "127.0.0.1", "::1"})
                    and (port is None or 0 < port < 65536))
    except ValueError:
        return False


def validate_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        raise SnapshotError("The connection did not return an MBCC snapshot.")
    for key in ("players", "standings", "games", "progress", "history", "careers", "seasons"):
        if not isinstance(snapshot.get(key), list):
            raise SnapshotError("The connection returned an incomplete MBCC snapshot.")
    if not snapshot["players"]:
        raise SnapshotError("The snapshot has no players.")
    if snapshot.get("isDemo") is not True and snapshot.get("gamesSource") != "live_scores_and_games":
        raise SnapshotError("This connection is serving the old game list. Deploy the updated MBCC backend and try again.")
    if not isinstance(snapshot.get("season"), str) or not parse_time(snapshot.get("updatedAt")):
        raise SnapshotError("The snapshot is missing its season or update time.")
    schemas = {
        "standings": {"player": str, "correct": int, "overallScore": float, "pointDifference": float},
        "games": {"id": str, "name": str, "startTime": str, "homeTeam": str, "awayTeam": str, "picks": dict},
        "progress": {"gameIndex": int, "correct": dict, "pointDifference": dict},
        "history": {"player": str, "season": str, "award": str, "correct": int, "games": int, "percentage": float, "current": bool},
        "careers": {"player": str, "wins": int, "losses": int, "percentage": float, "active": bool},
        "seasons": {"season": str, "wins": int, "losses": int, "percentage": float},
    }
    if any(not isinstance(player, str) or not player for player in snapshot["players"]):
        raise SnapshotError("The snapshot contains an invalid player.")
    for collection, fields in schemas.items():
        for row in snapshot[collection]:
            if not isinstance(row, dict):
                raise SnapshotError("The snapshot contains an invalid record.")
            for key, kind in fields.items():
                value = row.get(key)
                if kind is float:
                    valid = type(value) in (int, float) and math.isfinite(value)
                elif kind in (int, bool):
                    valid = type(value) is kind
                else:
                    valid = isinstance(value, kind)
                if not valid:
                    raise SnapshotError("The snapshot contains incomplete or invalid results.")
    if any(not parse_time(game["startTime"]) for game in snapshot["games"]):
        raise SnapshotError("The snapshot contains an invalid kickoff time.")
    playoff_rows = snapshot.get("playoffStandings")
    if playoff_rows is not None:
        if not isinstance(playoff_rows, list):
            raise SnapshotError("The snapshot contains invalid playoff standings.")
        names = set()
        for row in playoff_rows:
            if not isinstance(row, dict) or not isinstance(row.get("player"), str) or not row["player"].strip() or row["player"] in names:
                raise SnapshotError("The snapshot contains invalid playoff standings.")
            names.add(row["player"])
            for key in ("correctPlayoff", "correctUnknownPlayoff"):
                value = row.get(key)
                if value is not None and (type(value) is not int or value < 0):
                    raise SnapshotError("The snapshot contains invalid playoff totals.")
    return snapshot


def fetch_api(endpoint, keyword=""):
    endpoint = connection_endpoint(endpoint)
    keyword = normalize_keyword(keyword)
    if not valid_endpoint(endpoint):
        raise SnapshotError("Enter an HTTPS snapshot URL (local HTTP is supported for development).")
    request = Request(endpoint, headers={"Accept": "application/json", "User-Agent": "MBCC-Streamlit/1.0"})
    if keyword:
        request.add_header(KEYWORD_HEADER, base64.b64encode(keyword.encode("utf-8")).decode("ascii"))
    try:
        with urlopen(request, timeout=20) as response:
            payload = response.read(16 * 1024 * 1024 + 1)
    except HTTPError as error:
        if error.code == 429:
            raise SnapshotError("Too many requests. Please wait a minute before refreshing again.") from None
        if 500 <= error.code < 600:
            raise SnapshotError(f"The MBCC backend couldn’t load the selected group (HTTP {error.code}). Check its spreadsheet settings and backend logs.") from None
        if error.code == 409:
            try:
                message = json.loads(error.read(4096)).get("error")
            except (ValueError, AttributeError):
                message = None
            if isinstance(message, str) and message:
                raise SnapshotError(message[:1000]) from None
        raise
    if len(payload) > 16 * 1024 * 1024:
        raise SnapshotError("The snapshot is too large to load.")
    snapshot = validate_snapshot(json.loads(payload))
    group = snapshot.get("group", "default")
    if group not in GROUP_LABELS or not keyword and group != "default":
        raise SnapshotError("The backend returned an unexpected group. Check Data Connection and try again.")
    if keyword and snapshot.get("keywordRouting") is not True:
        raise SnapshotError("Update the MBCC backend to recognize private group keywords.")
    return snapshot


def filter_current_players(snapshot, current_only=True):
    """Filter player data for every screen without changing the cached snapshot."""
    if not current_only:
        return snapshot
    # Career Active is the player-level status. Fall back to History Current,
    # then the season roster for players without a historical status yet.
    status = {row["player"]: row["current"] for row in snapshot["history"]}
    status.update({row["player"]: row["active"] for row in snapshot["careers"]})
    current = {name for name, active in status.items() if active}
    current.update(name for name in snapshot["players"] if name not in status)
    filtered = dict(snapshot)
    filtered["players"] = [name for name in snapshot["players"] if name in current]
    for key in ("standings", "history", "careers", "playoffStandings"):
        if key in snapshot and snapshot[key] is not None:
            filtered[key] = [row for row in snapshot[key] if row["player"] in current]
    filtered["games"] = [dict(game, pickCounts=team_pick_counts(game),
                              picks={name: pick for name, pick in game["picks"].items() if name in current})
                         for game in snapshot["games"]]
    filtered["progress"] = [dict(point, **{field: {name: value for name, value in point[field].items() if name in current}
                                          for field in ("correct", "pointDifference")})
                            for point in snapshot["progress"]]
    return filtered


def read_demo():
    return validate_snapshot(json.loads((ROOT / "ios/MBCC/demo.json").read_text()))


def is_final(game):
    live = game.get("live")
    return (live is None or live.get("status") == "final") and game.get("winner") not in (None, "", "TBD")


def pick_result(game, player):
    pick = game.get("picks", {}).get(player) if player else None
    if not pick:
        return None
    if not is_final(game):
        return "pending"
    return "correct" if pick == game["winner"] else "incorrect"


def verified_pick_result(game, player, now=None):
    """Only confirmed final scores can give a personal card a win/loss border."""
    if not is_final(game) or verification(game, now=now) != "verified":
        return None
    return pick_result(game, player)


def team_pick_counts(game):
    # Retain the full roster's counts when the current-player filter hides picks.
    if game.get("pickCounts") is not None:
        return game["pickCounts"]
    return {team: sum(pick == team for pick in game.get("picks", {}).values())
            for team in (game["homeTeam"], game["awayTeam"])}


def team_pick_style(game, team):
    home, away = game["homeTeam"], game["awayTeam"]
    if home == away or any(name.upper() in {"", "TBD", "TBA"} for name in (home, away)) or team not in (home, away):
        return ""
    counts = team_pick_counts(game)
    count, other = counts[team], counts[away if team == home else home]
    if count >= other:
        return ""
    if game.get("unanimous") is True and count == 0:
        return "team-unpicked"
    return "team-upset" if game.get("upset") is True else ""


def viewer_player(snapshot):
    viewer = snapshot.get("viewerPlayer")
    return viewer if viewer in snapshot["players"] else None


def ranked(snapshot, margin=False):
    metric = "pointDifference" if margin else "overallScore"
    return sorted(snapshot["standings"], key=lambda row: (-row[metric], row["player"]))


def rank_number(standings, entry, margin=False):
    metric = "pointDifference" if margin else "overallScore"
    return 1 + sum(row[metric] > entry[metric] for row in standings)


def filtered_games(games, mode, now=None):
    today = (now or datetime.now(timezone.utc)).astimezone(EASTERN).date()
    ordered = sorted(games, key=lambda game: parse_time(game["startTime"]) or datetime.min.replace(tzinfo=timezone.utc))
    if mode == "All":
        return ordered
    future = [game for game in ordered if parse_time(game["startTime"]) and
              parse_time(game["startTime"]).astimezone(EASTERN).date() >= today]
    if mode == "Future" or not future:
        return future
    first = parse_time(future[0]["startTime"]).astimezone(EASTERN).date()
    return [game for game in future if parse_time(game["startTime"]).astimezone(EASTERN).date() == first]


def update_posts(snapshot, now=None):
    # An explicit empty array clears an older single-post response.
    posts = snapshot.get("updates")
    if posts is None:
        posts = [snapshot["todaysUpdate"]] if snapshot.get("todaysUpdate") else []
    today = (now or datetime.now(timezone.utc)).astimezone(EASTERN).date()
    published = []
    for post in posts:
        try:
            if date.fromisoformat(post["publishedDate"]) <= today:
                published.append(post)
        except (KeyError, ValueError, TypeError):
            continue
    # Keep the backend's ordering for posts published on the same day.
    return sorted(published, key=lambda post: post["publishedDate"], reverse=True)


def youtube_video(value):
    try:
        parts = urlsplit((value or "").strip())
        if parts.scheme.lower() != "https" or parts.username is not None or parts.password is not None or parts.port not in (None, 443):
            return None
        host = (parts.hostname or "").lower()
        path = [part for part in parts.path.split("/") if part]
        video_id = None
        if host in {"youtu.be", "www.youtu.be"} and len(path) == 1:
            video_id = path[0]
        elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
            if path == ["watch"]:
                video_id = parse_qs(parts.query).get("v", [None])[0]
            elif len(path) == 2 and path[0] in {"shorts", "embed", "live"}:
                video_id = path[1]
        if not video_id or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            return None
        return {"url": value.strip(), "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"}
    except ValueError:
        return None


def field_status(check, now=None):
    now = now or datetime.now(timezone.utc)
    if check.get("status") == "pending" and check.get("updatedAt") is None:
        return "pending"
    fetched = parse_time(check.get("updatedAt"))
    if fetched is None or (now - fetched).total_seconds() < -60:
        return "unavailable"
    max_age = check.get("maxAgeSeconds")
    if max_age is not None and (now - fetched).total_seconds() > max_age:
        return "unavailable"
    return check.get("status") if check.get("status") in {"verified", "pending", "mismatch"} else "unavailable"


def verification(game, for_game=False, now=None):
    now = now or datetime.now(timezone.utc)
    checks = game.get("fieldVerification")
    if checks is not None:
        keys = ("name", "startTime", "homeTeam", "awayTeam") if for_game else ("homeScore", "awayScore", "pointDifference")
        statuses = [field_status(checks[key], now) if key in checks else "unavailable" for key in keys]
        return next((status for status in ("unavailable", "mismatch", "pending") if status in statuses), "verified")
    live = game.get("live") or {}
    fetched = parse_time(live.get("updatedAt"))
    if for_game or fetched is None:
        return "unavailable"
    age = (now - fetched).total_seconds()
    settled = live.get("status") == "final" and game.get("verification") == "verified" and game.get("gameVerification") == "verified"
    if age < -60 or not settled and age > (48 * 3600 if live.get("status") == "final" else 600):
        return "unavailable"
    return game.get("verification", "unavailable")


def verification_label(status, for_game=False):
    if status == "verified":
        return "Game matches" if for_game else "Scores match"
    if status == "mismatch":
        return "Game mismatch" if for_game else "Score mismatch"
    return "Game not verified" if for_game else "Scores not verified"


def elimination(snapshot, player):
    possible = [game for game in snapshot["games"] if not is_final(game)
                and game.get("picks", {}).get(player) and
                (game["homeTeam"] == "TBD" or game["awayTeam"] == "TBD"
                 or game["picks"][player] in (game["homeTeam"], game["awayTeam"]))]
    comparisons = []
    for other in snapshot["players"]:
        current = next((row["correct"] for row in snapshot["standings"] if row["player"] == other), 0)
        shared = sum(game.get("picks", {}).get(other) == game["picks"][player] for game in possible)
        comparisons.append({"player": other, "correct": current + shared})
    own = next((row["correct"] for row in comparisons if row["player"] == player), 0)
    return {"best": own, "comparisons": comparisons, "eliminated": any(row["correct"] > own for row in comparisons)}


def is_winner(entry):
    return entry.get("award", "").strip().lower() in {"winner", "co-winner"}


def championships(snapshot, *, count_shared_wins=False):
    names = set(snapshot["players"]) | {row["player"] for row in snapshot["history"] + snapshot["careers"]}
    records = []
    for player in names:
        seasons = defaultdict(list)
        for entry in snapshot["history"]:
            if entry["player"] == player and is_winner(entry):
                seasons[entry["season"]].append(entry)
        full = sum(any(row["award"].strip().lower() == "winner" for row in rows) for rows in seasons.values())
        half_trophies = len(seasons) - full if count_shared_wins else 0
        records.append({"player": player, "fullWins": full, "sharedWins": len(seasons) - full,
                        "halfTrophyCount": half_trophies, "trophyCount": full + half_trophies * 0.5})
    return sorted(records, key=lambda row: (-row["trophyCount"], row["player"].casefold()))


def score(value):
    if value is None:
        return "—"
    number = float(value)
    if not math.isfinite(number):
        return "—"
    return f"{number:,.0f}" if number.is_integer() else f"{number:,.3f}".rstrip("0").rstrip(".")


def kickoff_label(game):
    moment = parse_time(game.get("startTime"))
    if moment is None:
        return "Kickoff TBD"
    local = moment.astimezone(EASTERN)
    if game.get("kickoffTimeKnown") is False:
        return local.strftime("%b %d, %Y") + " · Time TBD"
    return local.strftime("%b %d · %I:%M %p %Z").replace(" 0", " ")
