# MBCC for iPhone

A native, read-only SwiftUI app and a matching mobile Streamlit interface.
`app.py` follows the iPhone app’s six screens, cards, game details, standings,
season charts, history, trophy cabinet, and Today’s Update blog. The iPhone
project is in `ios/MBCC.xcodeproj`. Both apps always connect to the current
Cloud Run backend. Connection settings contain the private keyword and player
filter, with no demo selector or editable backend URL.

## Run the Streamlit app

Use Python 3.11 or newer for a new installation:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Streamlit is pinned to the renderer used for the browser checks. Rerun those
checks when upgrading it because the fixed navigation uses custom CSS.

The responsive layout uses a fixed bottom navigation bar for **Live**, **Standings**,
**Bracket**, **Season**, **History**, and **Info**, plus game and blog detail screens. The newest
post appears at the top of Live; **View all updates** shows the complete published
archive. YouTube thumbnails open external video links. Scores display correct
picks with the spreadsheet’s MBCC score in smaller parentheses; ranking keeps
the MBCC score ordering, including shared ranks. The Info screen includes full
and half championship trophies from the same history rules as the iPhone app.

The sidebar also has a **Current players only** filter, enabled by default.
It applies to every tab and game details, including standings, player choices,
season charts and elimination, historical records, all-time playoff standings,
and the trophy cabinet. Turn it off to include former players. Current status
uses `agg_history.Active`, then `basic_history.Current` when no career record
exists; new players without either record use the current season roster.
History keeps its individual player and winner filters. Season-wide historical
totals retain the spreadsheet's original aggregate calculations.

In the sidebar's **Preferences** settings, enter a masked **Keyword**. The API
resolves the entry using its runtime configuration:

| Keyword | Results shown |
| --- | --- |
| Blank or unmatched entry | Main group from the existing challenge spreadsheet |
| Value configured as `MBCC_SUB_KEYWORD` | Subgroup from the second challenge spreadsheet |
| Value configured as `MBCC_COMBINED_KEYWORD` | Both rosters together, with a shared standings ranking |
| Value configured as `MBCC_[NAME]_KEYWORD` | Main group, with that player's schedule picks highlighted |

Set distinct, nonblank values for these variables directly in the `mbcc-api`
Cloud Run container (or reference Secret Manager secrets as environment variables).
Do not put the values in source files, `cloudrun/env.yaml`, or the deployment ZIP.
Missing or ambiguous keyword configuration exposes only the main group.
Keywords ignore case and surrounding spaces; unmatched entries silently select
the main group. Both apps send the entered value to the API without a local
keyword lookup table, so changing keywords requires no app rebuild.
Add the nine player variables using their roster names, such as
`MBCC_CHRISTOPHER_KEYWORD` and `MBCC_NICHOLAS_KEYWORD`. Names are matched without
case, spaces, punctuation, or accents; the name must identify one current roster
entry. No list of player codes is hardcoded in either app.
Everyone remains visible in standings and other screens. The selected player's
name is bold in standings, game picks, historical records, and the trophy cabinet.
Their season chart line is thicker, with bold chart labels. The web bar chart
outlines their bar, and the iPhone bar chart labels their score. Their schedule pick is bold.
Final games with verified scores show a thick green card border and Won label for
a correct pick, or a thin blue card border and Lost label for an incorrect pick.
Pending games and unverified finals have no personal result border or badge.
Bracket selection starts with that player and remains
adjustable. Unknown or ambiguous player names leave the ordinary main view.
Both apps mask the keyword field and omit accepted values from on-screen hints,
placeholders, and validation messages. Group indicators and internal group
suffixes are hidden throughout both apps.
The selection applies to every screen, player filter, game pick, chart, history,
and trophy cabinet. Changing groups clears displayed results, player selections,
and open game details. A failed subgroup load never displays main-group data
as the subgroup.

On iPhone, open the gear button's **Data Connection**, enter the same **Keyword**,
and tap **Save connection**. The selection is saved between launches.
The iPhone stores the entered keyword in Keychain, and cache files contain only
its fingerprint. Saved results are reused only for the same endpoint and entry.
Both apps check that the API supports private keyword routing, so an older
backend cannot silently ignore a nonblank entry.

To add the subgroup spreadsheet:

1. Use the same tab names and column layout as the main workbook, with the
   subgroup's players and statistics. For a combined view, use the same season,
   game schedule and row order, and keep scores and tracker rows synchronized.
2. Share the second workbook with the backend's `mbcc-sheet-reader` service
   account as **Viewer**.
3. Set `MBCC_SUB_CHALLENGE_SHEET_ID` in `cloudrun/env.yaml` (or `backend/.env`
   locally) to the second spreadsheet's ID. Its three history tabs are read
   from that workbook by default. Set `MBCC_SUB_HISTORY_SHEET_ID` only if they
   are in a separate subgroup history workbook.
4. Deploy the updated backend using `bash cloudrun/update-live-source.sh`,
   and publish/reboot the updated Streamlit app. Then enter your configured
   subgroup or combined-view keyword in the sidebar or iPhone Data Connection.

To keep the second workbook's live game data current, install the dedicated
[subgroup sync script](sheets/SUBGROUP-SYNC.md). It reads the main workbook every
five minutes, preserves local indicator/point-difference formulas and verifies
against the second workbook's references. The main workbook keeps the ESPN
updater; copying its live tab alone does not keep the second workbook updated.

The combined view shows original player and season names without bracketed
group labels. Internal keys keep each entry's picks and stats separate, even
when names match across groups. Games appear once and
combine both rosters' picks. Scores and standings values remain those from each
spreadsheet; both spreadsheets must use comparable scoring formulas. Historical
awards and season aggregate rows stay with their original group.
The main group's updates supply the combined news feed. Incompatible
seasons, schedules, results, or trackers show a message instead of a partial merge.

The subgroup does not track all-time playoff history and needs no
`playoff_history` / `playoff_picks` worksheet. The API skips that read, and both
apps explain that this history is not tracked rather than showing a load error.
In the combined view, all-time playoff standings show main-group history only.
Main-group playoff totals are never
copied into the subgroup. Any old `MBCC_SUB_PLAYOFF_HISTORY_SHEET_ID` setting is
ignored. `MBCC_SUB_UPDATES_ENABLED=1` enables a subgroup
`todays_update` tab; it defaults to off. Optional `MBCC_SUB_SEASON` and
`MBCC_SUB_WORKSHEET_TITLES` override the main backend's season and tab mapping.
`MBCC_GROUP_KEYWORD` or `[mbcc].group_keyword` sets Streamlit's initial selection.
The API defaults to the main group. Apps send UTF-8 keywords base64-encoded in
the `X-MBCC-Keyword` header, keeping them out of request URLs. The response's
`group` is a non-secret scope identifier, and `keywordRouting: true` confirms the
protocol is supported. Legacy `group` and `keyword` query parameters are ignored;
they cannot bypass the private runtime mapping. Clients do not follow redirects
with keyword headers. Deploy the backend before publishing the updated clients.
The API's optional `viewerPlayer` identifies the selected player per response;
it never stores this selection in the shared group snapshot cache.

The deployment scripts update only the non-secret settings in `env.yaml` and
preserve the keyword variables or Secret Manager references already configured
in Cloud Run. The config helper refuses keyword values in `env.yaml`.

Open preferences using the sidebar control at the upper left. Both apps use the
fixed **iPhone backend** for all live scores, picks, standings, charts, blog posts,
history, and playoff totals, requiring no Google credentials in Streamlit.
Only the private keyword and player filter are configurable. Older saved demo
and custom endpoint choices are discarded. `MBCC_DEMO`, `MBCC_DATA_SOURCE`,
`MBCC_ENDPOINT`, and their old Streamlit secrets equivalents are ignored.
Demo API responses and cached demo snapshots cannot appear as live results.
`.streamlit/secrets.toml.example` documents the optional initial keyword.
Old `[connections.gsheets]` credentials are ignored and can be removed from web
hosting. The backend owns season, workbook, and
worksheet settings, including `MBCC_SEASON` and `MBCC_WORKSHEET_TITLES`.
There is no hardcoded end-of-season game filter cutoff.

The API limits all readers and both apps together to 30 data requests in a
rolling minute. Excess requests receive HTTP 429, and both clients ask the user
to wait a minute while retaining saved results for the same keyword.
The Cloud Run update script configures an email alert for the Google account
signed into Cloud Shell when the API starts returning 429 responses. See
`cloudrun/README.md` for deployment, the in-memory limit's restart/scaling
boundaries, email setup, and how to stop public access after an alert.

Live data refreshes every minute while the browser session is open.
The last successful snapshot is retained **for that browser session and
keyword** if a refresh fails, with a warning. Changing keywords clears it.
Unlike the iPhone app’s on-disk cache, the web copy does not persist after a new
session. The web loader and API may each cache data for up to a minute.
Verification freshness is recomputed on every render, including saved results.
All dates and times use Eastern Time (ET), including kickoffs and update times.
The time zone is fixed in both apps and follows Eastern daylight saving changes.

This emulates the native app’s content and navigation in a browser; system
controls, browser links, and the connection sidebar remain Streamlit controls.
The web app has its own deployment. Deploying the Cloud Run API ZIP does not
deploy `app.py` or its new `web_app` package. On Streamlit hosting, publish the
updated repository files and reinstall `requirements.txt`.

Streamlit checks, including navigation, shared API loading and legacy settings,
archive behavior, connection failures, and model parity:

```sh
.venv/bin/python -m unittest discover -s tests -q
```

Optional browser checks use Playwright (`pip install playwright` and
`python -m playwright install chromium`). Run
`.venv/bin/python tools/check_streamlit_browser.py`. Its isolated test harness
supplies fictional API responses and saves screenshots for 320 px, 390 px, and
1440 px widths in `outputs/streamlit`.

## Run the iPhone app

1. Open `ios/MBCC.xcodeproj` in Xcode.
2. Select the **MBCC** scheme and an iPhone simulator, then Run.
3. For a physical iPhone, select your Apple development team in Signing & Capabilities and choose your device. Minimum supported version: iOS 17.

The live endpoint is [MBCC Cloud Run](https://mbcc-api-jarvycxodq-ue.a.run.app/api/snapshot).
It was verified on October 29, 2026 with `isDemo: false`, 10 players, 48 games,
133 history rows, and 14 seasons. Existing saved keyword and player-filter preferences
remain in effect; the gear button lets you change them.

The updated app requires `live_scores_and_games` for real game data and ignores
cached game lists from the previous source. Deploy the current backend using
`cloudrun/update-live-source.sh`, then build/run this Xcode project. Until that
deployment, the hosted service still returns its previous game list. Freshly
imported games show “Game not verified” and “Scores not verified” until a
successful automatic feed check supplies the comparison data.

The app has Live, Standings, Bracket, Season, History, and Info tabs. On compact iPhone tab bars, History and Info are accessible through More. Tap a game to see everyone’s picks and its ESPN link when an ESPN game ID exists. Season includes player filters, the correct-picks bar chart, both Argyle charts, the elimination check, and a horizontally scrolling elimination matrix. History keeps the player and winner filters, career totals, and season totals. The gear button opens Data Connection, where **Current players only** matches the web sidebar: enabled by default and applied immediately across every tab and game details, including all-time playoff standings. The iPhone app saves this preference between launches and retains the complete snapshot so turning the filter off restores former players and their historical totals. There is no pick submission or sign-in flow.

The iPhone and Streamlit **Bracket** tabs show one bracket with scheduled games
and player picks in four horizontally scrolling rounds: First round,
Quarterfinals, Semifinals, and Championship. Arrows and “Winner →” labels
connect each matchup to its next-round game. Both interfaces reuse
the existing snapshot, scores, verification, refresh, and game-detail screens.
Choose a player to see their picks and final pick results; Results only hides
the picks. Missing opponents remain TBD and missing scores display a dash.
The champion appears only after a completed championship game. With no playoff
games, the tab shows an empty state (including the older bundled demo season).

Games must include `College Football Playoff` or `CFP` and a round name in their
existing game title. Ordinary bowl names are excluded because bowl assignments
change by season. The connected layout follows the
[official 2026–27 CFP bracket](https://collegefootballplayoff.com/sports/2026/8/9/bracket),
using ESPN event IDs to place games on their paths. Rose and Peach feed Orange;
Cotton and Fiesta feed Sugar; both semifinal winners reach the championship.
The connectors resize with the cards, including when picks or larger text are
shown. Optional `playoffSlot` values can supply explicit paths for another schedule
(`FR_5_12`, `FR_8_9`, `FR_6_11`, `FR_7_10`, `QF_4`, `QF_1`, `QF_3`, `QF_2`,
`SF_1_4`, `SF_2_3`, `FINAL`). Unknown, missing, or duplicate slots do not get
invented connections. Displaying the bracket uses the existing schedule and
does not require a new worksheet.

At the bottom of Bracket, **All-time playoff standings** lists every historical
user, correct playoff games all time, and correct unknown playoff games all
time. The source is the **`playoff_picks`** tab in the separate history workbook
(`1Iwl1WEzLEXu05ZtFcfZovWwQsECNy8LH3II760C-w2E`). Only its first three rows are
read: user names across row 1, and rows labeled `Overall` and `Overall Unknown`
below them. The sheet uses a count/percentage column pair for each user; only
the counts are displayed. Leading spacer columns and names centered across the
pairs are supported, as is the compact one-count-column-per-user layout.
Those totals are used
directly; season rows below them are not added again. All users are included,
independent of the current season or selected pick filter. Rows sort by correct
playoff games, then correct unknown playoff games, then name. Missing totals
remain unavailable, and zero remains zero. The table appears even without a
current bracket. Streamlit uses a native interactive dataframe with two-tier
headers; click a column heading to sort, and use its built-in fullscreen or
resize controls as needed. The iPhone table fits all three columns to the screen
with wrapping headers and names. Tap a heading to sort; tap it again to reverse
the order.

Both apps receive these totals through the shared API. Existing overall history
remains in the challenge workbook. The API reads the separate playoff workbook when
`MBCC_PLAYOFF_HISTORY_ENABLED=1`, using `MBCC_PLAYOFF_HISTORY_SHEET_ID`. Both are
set in the supplied Cloud Run configuration. Use `MBCC_WORKSHEET_TITLES` to override
the `playoff_history` tab alias if needed. The API's `mbcc-sheet-reader` service
account needs Viewer access to the history workbook. A failed playoff-history
read leaves the other app content available
and displays an unavailable message rather than invented standings.

Publish and reboot the web app, deploy the updated backend with
`bash cloudrun/update-live-source.sh`, and rebuild the iPhone app to ship the
table. Older API responses remain readable and display a playoff-history
unavailable state until the backend is updated.

Info includes a trophy cabinet for every current and former player, ordered by outright championship total. Each outright winning season earns one trophy; ties don't count. Players without outright championships appear by name without trophies. Totals come from the history records, counting each player’s outright winning season once. The footer below the trophy rows says “Ties don’t count.”

Shared-win counting and half-trophy rendering remain available for a future user preference. Both apps default to excluding ties. Pass `count_shared_wins=True` to the web app’s `info_view` (or `data.championships`), or `countSharedWins: true` to the iPhone app’s `InformationView` (or `championshipRecords`), to include shared championships as half trophies. This option also updates trophy ordering, accessibility text, and the cabinet footer; no user-facing setting is exposed yet.

The Live leader card and Standings show correct picks as the official score, with the spreadsheet’s calculated MBCC score in smaller parentheses beside it. Standings preserve the spreadsheet’s MBCC score ordering and point difference. The elimination check ports the original pairwise best-case logic, including still-possible picks for unresolved bracket slots and ties that remain alive. It is not an exhaustive playoff scenario solver.

## Today’s Update

The **Live** tab starts with a **Today’s Update** card showing the newest post
in full, including its date, headline, message, and optional video thumbnail.
**View all updates** opens a dedicated page with a blog feed: the newest post
at the top, followed by previous posts. Each
post has its own publication date, headline, message, and optional YouTube
thumbnail with a play button. Messages preserve paragraph breaks.
Tapping the thumbnail opens the original link in YouTube or the browser. No
YouTube API key is needed. A failed thumbnail still leaves a working play button.

To publish updates from the existing challenge workbook:

1. Add a worksheet named **`todays_update`** with these headers in row 1:
   `published_date`, `title`, `message`, `youtube_url`.
2. Add an update row. Format `published_date` as **plain text** in `YYYY-MM-DD`
   form (for example, `2026-11-20`), then enter your headline, optional message,
   and the full HTTPS YouTube video link. Regular watch links, `youtu.be` share
   links, Shorts, and live video links are supported. Message and URL cells can
   be blank; a blank title defaults to “Today’s Update”.
3. Set **`MBCC_UPDATES_ENABLED: "1"`** in `cloudrun/env.yaml` and deploy the backend
   using `bash cloudrun/update-live-source.sh`. For local development, set
   `MBCC_UPDATES_ENABLED=1` in `backend/.env` instead. Build/run the updated app.

After that one-time setup, **append a row for each new post** to retain the
earlier posts. No app rebuild or backend redeployment is needed for content
changes. All published posts appear in reverse date order, with their original
dates and thumbnails. Dates use **Eastern Time**; future rows stay hidden until
their date arrives. For multiple posts on the same date, later worksheet rows
appear first and all posts remain visible. Worksheet row order otherwise does
not affect date sorting. Blank or invalid date rows are ignored. Edit an
existing row to revise a post, or delete its row to remove it from the feed.

The blog feed requires the updated backend and app. The app can also read the
earlier single-update response until the new backend is deployed.

Changes appear on a subsequent refresh, normally within about two minutes while
the app is active, allowing for the server cache. With no published update,
the page shows “No update yet”. The supplied Cloud Run configuration now enables
updates because the worksheet has been set up. For another workbook, create
the tab before enabling updates; the local `.env.example` leaves them off. An old backend without
this feature also shows the empty state. Unavailable or invalid video links show
an availability message while retaining the briefing text.

## Connect the challenge spreadsheet

For the hosted setup, follow [the Cloud Run deployment guide](cloudrun/README.md).
Cloud Run can use its assigned service account without copying a private key
from Streamlit. The instructions below are for local development.

The supplied files are:

- **Challenge:** `1jKYvXmWIB39FPGsEIGatP_KTY_VK53TnDxNSBVokfVs`
- **Separate history file:** `1Iwl1WEzLEXu05ZtFcfZovWwQsECNy8LH3II760C-w2E`

The owner confirmed that **all worksheets read by Streamlit are in the challenge
file**, including `basic_history`, `agg_history`, and `season_history`. Both
spreadsheet variables in `backend/.env.example` and `cloudrun/env.yaml` therefore
point to the challenge file. The separate history file is now queried only for
`playoff_picks`; the three existing overall history tabs stay in the challenge
file.

The backend reads the private challenge file using the dedicated runtime service
account. The owner granted it Viewer access. All nine required tab names were
confirmed by the owner, and the live snapshot was successfully loaded after
correcting workbook routing and the kickoff date/time format.

The server reads the files through the Google Sheets API with a read-only scope. Credentials remain on the server and never go into the iPhone app.

1. Enable the Google Sheets API in your Google Cloud project.
2. Use the existing Streamlit service account if appropriate, or a dedicated service account. Give that account **Viewer** access to the challenge spreadsheet. Configure its credentials locally using Application Default Credentials; do not paste a private key into chat or commit it.
3. Create a virtual environment and install the backend dependencies:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

4. Edit `backend/.env` to set `GOOGLE_APPLICATION_CREDENTIALS` to your local credential file. The example routes all required tabs to the challenge workbook. Then load the environment and run the local server:

```sh
set -a
source backend/.env
set +a
.venv/bin/python -m backend.server
```

5. Inspect the local server directly with `curl http://localhost:8000/api/snapshot`.
   The shipping apps always use the current Cloud Run backend; their connection
   screens have no endpoint field. Native transport tests inject a mock URLSession.

You can test the HTTP bridge without any Google credentials using:

```sh
python3 -m backend.server --demo
```

This development endpoint marks its payload as demo data. The apps reject demo
responses; fixtures are available only through the automated test harnesses.

For hosted use, run the WSGI app behind HTTPS, for example `gunicorn backend.server:application`. The built-in local server binds only to localhost and is for development. The owner deployed the backend to Cloud Run with a public, read-only endpoint and no player sign-in. A private deployment would need a deliberate authentication design; a shared secret embedded in an app is not sufficient.

## Worksheet mapping

For live scores and automatic checked/unchecked comparison against human-entered
scores (including ongoing games), see [score updater instructions](sheets/README.md).
Manually upload the supplied `live_scores_and_games` tab into the existing
spreadsheet. The updater starts checking on November 30, 2026, and leaves
`scores` and `unlive_games` unchanged. Once enabled, the combined tab supplies
every game detail, score and winner in the iPhone app. Two checkboxes verify each
game: game name, kickoff and both opponents against `unlive_games`, and both scores plus
`point_difference` against `scores`. Upset and unanimous indicators come directly from
`pick_summary`: column V, **Upset Pick**, and column W, **Unanimous Pick** (1/0).
They join by the original schedule game name, using the ESPN ID to retain the link
when a live bowl title changes. Blank or invalid results remain unknown; the API
does not fall back to indicator columns in `live_scores_and_games` or `scores`.
Team focus continues to use `team_focus_indicator` in the game data. These formula
outputs display without verification. Apps Script needs no change to populate the
indicators: the API reads the existing cells. Deploy the updated Cloud Run backend
to enable this source in both apps. Playoff games also show a trophy and round label
on Live game cards in both apps; publish Streamlit and rebuild iPhone for that UI.
For games flagged as upset picks, the team with fewer picks is blue. For games
flagged as unanimous picks, the team with no picks is light gray. These name colors
apply to Live, game details and the bracket. Counts use the full roster, so hiding
former players does not change the highlighted team. Ties and unresolved matchups
have no pick-based team color. This display change needs only the Streamlit update
and iPhone rebuild; no additional Cloud Run or Apps Script update is needed.
Standings, progress and history keep their existing
summary sources. The backend now enables the combined tab by default. The updater
contains no spreadsheet creation or schedule import functions. Direct ESPN
requests from Apps Script returned HTTP 403; the Cloud Run relay and an Apps
Script refresh through it were verified successfully on November 30.
Through December 4, refresh cycles start every 12 hours and check all eligible
games one at a time, with at least five minutes between requests. Once the
queue is finished, follow-up executions stop until the next cycle. At December
5 midnight Eastern, the normal five-minute dispatcher resumes automatically:
one eligible game per run, with two-hour pregame checks. Each refresh logs
successful requests, bowl-name changes with before/after names, and feed errors.
ESPN score polling runs every five minutes for that day's games, with ongoing games
carrying over past midnight. Finals stop polling when both verification checks
pass, retain verification without an expiry countdown, and reopen for checking
if a later reference edit creates a mismatch.

| File | Worksheet | Data used |
| --- | --- | --- |
| Challenge | `current_pick_success` | `Situation`, one column per player; `Correct`, `mbcc_score`, `point_difference` rows |
| Challenge | `unlive_games` | `game_name`, `game_date`, `game_time`, `game_home_team`, `game_away_team`, optional `game_id`, `game_venue`, `game_network` |
| Challenge | `scores` | `game`, `home_team_score`, `away_team_score`, `winner`, optional focus indicator for legacy games |
| Challenge | `pick_summary` | Game name (`Game`, `game`, `game_name`, or the first column); V: `Upset Pick`, W: `Unanimous Pick`, calculated 1/0 values |
| Challenge | `live_scores_and_games` | Primary game list/details/scores/winner and calculated `point_difference`, with game and score verification against the original two tabs |
| Challenge | `picks` | `Game`, one column per player |
| Challenge | `live_tracker_binary` | `gametracker`, one column per player; initial zero baseline then cumulative correct picks |
| Challenge | `live_tracker_complex` | Same rows/flags, cumulative point difference |
| Challenge | `basic_history` | `MBCC`, `Player`, `Picks`, `Games`, `PercentageCorrect`, `Winner`, `Current` |
| Challenge | `agg_history` | `Player`, `LiveWins`, `LiveLosses`, `LivePercentage`, `Active` |
| Challenge | `season_history` | `Season`, `TotalWins`, `TotalLosses`, `Percentage` |

In live mode, games join reference schedules by ESPN ID, then use the reference
game name to find human scores and picks. New games remain visible without
reference entries or picks, with unchecked verification. Game and score groups
are independent; blank live values never fall back to originals. Without live
mode, the earlier name-based mapping remains available during setup. Malformed
calculated summary numbers still produce errors instead of inventing standings.
Sheet dates/times and all app displays use Eastern Time (ET).

The server caches one snapshot for 60 seconds. The iPhone app refreshes on launch, foregrounding, pull-to-refresh, and every minute while active. A failed refresh retains the last successful live snapshot for the same keyword, with a warning; switching keywords clears displayed data.

The rules, prize amounts, and winner photo are carried over from the original **2025–26** app. Update these before a new season, along with `MBCC_SEASON` and the source worksheet data. Demo games intentionally have no ESPN IDs, since they are fictional.

## Validation

Backend adapter/API tests (no Google access required):

```sh
python3 -m unittest discover -s tests -v
```

Swift model checks (macOS with Xcode):

```sh
swiftc ios/MBCC/Models.swift tests/ModelChecks.swift -o /tmp/mbcc-model-checks
/tmp/mbcc-model-checks ios/MBCC/demo.json
```

iPhone connection checks with an isolated mock API (no Google access required):

```sh
swiftc -swift-version 5 ios/MBCC/Models.swift ios/MBCC/AppStore.swift \
  tests/AppStoreChecks.swift -o /tmp/mbcc-appstore-checks
/tmp/mbcc-appstore-checks
```

These cover keyword requests and URL encoding, saved selections, group-specific
cache validation, failed connections, demo restrictions, older API responses,
and a slow response completing after the user switches groups.

Xcode simulator build:

```sh
xcodebuild -project ios/MBCC.xcodeproj -scheme MBCC \
  -configuration Debug -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath /tmp/MBCCDerivedData CODE_SIGNING_ALLOWED=NO build
```

Run the **MBCCUITests** target using Product → Test to check navigation, game picks,
standings, history, charts/elimination, hidden connection controls, and the deployed
backend. The Debug-only `--ui-testing` argument resets test preferences and injects
a fixture for repeatable UI checks; adding `--live-data` tests the real backend.
`--ui-testing-preserve-state` keeps the saved keyword for relaunch checks. These
fixture hooks are absent from Release builds and have no in-app controls.

The app icon uses diagonal MBCC lettering and the app’s `trophy.fill` SF Symbol. Regenerate its 1024-pixel asset from the repository root with `swift tools/generate_app_icon.swift`.

This is a working first version for review, not an App Store release. Remaining release work includes Apple signing, testing on a physical device, and TestFlight/App Store preparation.
