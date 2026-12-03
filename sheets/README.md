# Scheduled score updater

Manually copy the supplied workbook's `live_scores_and_games` tab into the existing
challenge spreadsheet. It contains 48 postseason games for 2026–27, including the
Celebration Bowl, with ESPN IDs and published schedule details. Scores are blank;
undecided teams and kickoff times remain `TBD`. Schedule dates and times are Eastern.
After a successful refresh, known `game_time` values include the full Eastern
date and time through seconds, for example `2026-12-22 13:30:00`. Unknown kickoff
times remain `TBD`. Verification also accepts existing time-only reference cells.

`LiveScores.gs` only updates existing rows. It does not create spreadsheets, tabs,
headers or schedules. It preserves the uploaded game list, row order, formatting
and additional columns. The original `unlive_games` and `scores` tabs remain
read-only references for verification.

Unused rows with only checkbox or formula results are ignored by both the
backend and updater. A name, ESPN ID or date identifies a game row. A real game
row with an ID or date but no `game_name` remains a data error; server logs give
its actual spreadsheet row number.

`upset_indicator`, `unanimous_indicator` and `team_focus_indicator` belong to
spreadsheet formulas. The updater never writes into these columns, and the app
displays their calculated results without verification checkboxes.
It also preserves `point_difference`, which participates in score verification.

## Install

1. If an earlier updater is running, run `stopMBCCLiveUpdates` before uploading
   the new tab, so its existing timer cannot overwrite the upload.
2. Import or copy the supplied tab into the challenge spreadsheet. Its name must
   be exactly `live_scores_and_games`, with the supplied headers in row 1. Keep
   the original reference, picks and summary tabs.
3. Open **Extensions → Apps Script**, replace `LiveScores.gs` with this version
   and save. There is no setup or bowl-import function to run.
4. Run **startMBCCLiveUpdates** once and authorize Google's requested access.
   Before November 30, 2026, this schedules a single wakeup for midnight Eastern.
   It makes no ESPN requests. Even manually running `refreshMBCCLiveScores` before
   that date performs no spreadsheet reads, writes or network requests.
5. From November 30 through December 4, starting updates begins a cycle covering
   all eligible games, checking one immediately and the rest one every five
   minutes. New cycles start every 12 hours. From December 5 onward the normal
   five-minute eligibility dispatcher resumes. The **MBCC scores** menu
   provides **Schedule score updates**, **Check games and scores now** and
   **Stop score updates**. Scheduling again replaces this script's previous timers.

November 30 starts pregame checks ahead of the Celebration Bowl on December 12. Google may
run the wakeup shortly after the scheduled time. If you already started the old
version, replace the script and run `startMBCCLiveUpdates` again to move its
existing timer to the current cycle schedule and begin a cycle immediately. To change the start date, edit `MBCC.startAt` and
run `startMBCCLiveUpdates` again.

If Google imports booleans instead of checkboxes, select `T2:T49` (`verified`,
for scores) and `Z2:Z49` (`game_verified`, for the game), then use **Insert → Checkbox**.
There are exactly two verification checkboxes per game.

If you already uploaded the earlier workbook, copy the updated tab or manually
add the four columns `Y:AB`: `point_difference`, `game_verified`,
`game_verification`, `game_verification_reason`. In `Y2`, use
`=IF(COUNT(I2:J2)<2,"",ABS(I2-J2))` and fill down through `Y49`.
This is the absolute-difference calculation from `scores`, with an additional
blank-score guard. The updated workbook already contains these formulas.

## Updates and verification

Through December 4, a **12-hour cycle kickoff** creates a fixed queue of eligible
games. It includes every upcoming game even if its last request was less than
12 hours ago, so later positions in the previous cycle are not skipped. Each
step checks **one game**, then creates a one-time continuation for at least five
minutes later. After the final game, the continuation stops: no five-minute
executions keep running while idle. An already-active cycle is never restarted.
Today's and ongoing games are prioritized, then the oldest attempt. For 48
games, a cycle takes about four hours, followed by about eight hours idle.

At **December 5, 2026, midnight Eastern**, a one-time boundary trigger clears
any pending cycle and installs the normal five-minute dispatcher automatically.
That dispatcher still checks at most **one eligible game per run**. Each upcoming
game is eligible every **two hours**, including after teams and kickoff are
known, so later sponsor and schedule changes can be picked up. A failed pregame
request also waits two hours before retrying. There is no immediate extra
request at the boundary if a cycle step ran less than five minutes earlier.

To install this behavior over the old idle five-minute timer, save the updated
script and run **startMBCCLiveUpdates** once. Saving alone cannot replace an
already-installed trigger. The script removes its old timers before creating
the new schedule, so repeated setup does not create duplicate triggers.

On game day, the game becomes eligible for **five-minute** score checks even if
its pregame schedule was already set. An ongoing, delayed or suspended game can
carry over past midnight. Older games that never started are not requested.

A final game stops ESPN polling once **both** game and score verification pass.
Unverified finals remain eligible for five-minute checks. The updater still
compares the saved results against the original entries, so later edits that
create a mismatch reopen the game for checking. A matching reference edit can
confirm a final without another ESPN request. Failed game-day and unresolved
final requests retry after five minutes. From December 5, the five-minute timer
dispatches both schedules; the two-hour interval prevents extra pregame requests.

When ESPN supplies participants, `TBD` teams resolve using the existing ESPN ID
and the feed's home/away positions. No schedule discovery is needed. Only games
already present in the uploaded tab are updated.

Bowl titles come from ESPN's `header.gameNote` or an event note, using the same
ESPN ID as the saved row. Blank, generic, matchup or invalid titles leave the
saved name intact. ESPN can lag an official sponsor announcement: a successful
request does not guarantee that the name changes. Original names in `unlive_games`,
`scores` and picks remain intact; those references continue to match by game ID.

ESPN's generic first-round playoff title is saved with the game's ESPN ID in
parentheses, for example `College Football Playoff First Round Game (401874295)`.
Keep distinct names for all four games in `unlive_games`, `scores`, and `picks`;
the backend joins human scores and picks through the original schedule name.
Duplicate `Game` names in `picks` prevent the API snapshot from loading. If they
were copied from ESPN's generic titles, restore each row's unique ID-suffixed
name across those manual tabs. The updater never edits those tabs.

`game_venue` includes ESPN's stadium name and available city/state, for example
`Mercedes-Benz Stadium — Atlanta, GA`. If ESPN omits the state, its country is
used instead (for example, `Bayamon, Puerto Rico`). Missing address fields are
omitted; a missing venue name leaves the saved venue unchanged. Save the updated
script in Apps Script to enable this formatting on future refreshes. The apps
display the combined venue text without a backend or app update.

### First-refresh check

After saving the new script, run **startMBCCLiveUpdates**. The execution log
contains an `MBCC refresh` report with attempted and successful request counts,
unchanged or missing name counts, each changed name's ESPN ID and before/after
text, request errors, and the number of due games left for the next timer runs.
Compare the reported changes with `game_name` in `live_scores_and_games`. The
owner has chosen to keep `MBCC.maxGamesPerRefresh: 1`. Before December 5,
`remainingDue` in a cycle step counts games still queued for that cycle. The
Executions list shows `startMBCCRefreshCycle` every 12 hours and
`continueMBCCRefreshCycle` only while the queue is active. Once complete, the
one-time continuation disappears. From December 5 the list instead shows the
normal `refreshMBCCLiveScores` dispatcher every five minutes.
For a single manual test outside a cycle, run **stopMBCCLiveUpdates**, then run
**refreshMBCCLiveScores** once. This manual check respects per-game eligibility.
A report of zero name
changes with successful requests means ESPN supplied matching or missing titles;
zero successful requests means the feed has not been tested successfully.

If a one-game refresh still returns HTTP 403, run **checkMBCCESPNConnection**.
It makes exactly one request for ESPN game `401874420` (68 Ventures Bowl), with
the same request options as the updater. It does not read or write spreadsheet
cells, change timers, or wait for a game's retry interval. The `MBCC ESPN connection`
execution-log report includes the HTTP status, content type, any `Retry-After`
header and the first 600 characters of an error response. A successful response
instead reports the parsed bowl name and game status. This diagnoses the rejection;
it does not change the request source or establish that ESPN permits Apps Script.

A prepared Cloud Run feed endpoint can be tested separately; see the
[Cloud Run test steps](../cloudrun/README.md#test-espn-access-from-cloud-run).
The owner verified that deployed endpoint on November 30, 2026 with HTTP 200
and the correct 68 Ventures Bowl game data. `MBCC.relayEndpoint` now points to
that service's `/api/game-feed/` URL. Copy the current script and run
`checkMBCCESPNConnection` again before resuming updates. The diagnostic
reports whether it used direct ESPN access or Cloud Run. This changes only the
request path; ESPN remains the data source and the main script remains the only
spreadsheet writer.

Verification has two independent groups, including during ongoing games:

- **Game:** game name, kickoff date/time and both opponents must match `unlive_games`.
  Names must match exactly after trimming leading/trailing spaces. Sponsor changes
  or manual matchup titles that differ from the live title leave the game unchecked.
  ESPN IDs still link rows even when the names differ.
- **Score:** both team scores and the formula result in `point_difference` must
  match `scores`. The point difference is included in this checkbox, without a
  separate checkbox of its own.

Both require a matching ESPN ID in `unlive_games`; its reference name locates
`scores`. Names alone cannot connect different seasons. Zero is a valid score;
blank scores cannot verify a score result. No manual approval or final status
is required. The name check uses the existing game checkbox. Venue, network, winners and the three indicator formulas
do not add further verification checkboxes.

A failed or stale feed keeps its last successful scores and timestamp but clears
score verification. Active scores are stale after ten minutes, allowing for the
five-minute timer and delivery delays. Unconfirmed finals and schedule data are
stale after 48 hours. An upcoming schedule confirmed with both opponents and a
known kickoff remains comparable without an expiry countdown between its pregame
checks. The current original entries are still compared; known
schedule details alone do not automatically verify a mismatching original.
Once a final passes both checks, its saved result no longer
expires just because polling has stopped; references are still compared on each
refresh. Game and score verification remain independent. After writing new scores, the script lets the sheet
recalculate `point_difference` before checking the score group. Comparison details
in the app show the six underlying values without extra checkboxes.

Direct ESPN requests from Apps Script returned HTTP 403. The deployed Cloud Run
relay and an Apps Script refresh through it were verified successfully on
November 30, 2026. The current script uses that relay. Failed requests still
record `fetch_error`, retain the last good data and leave verification unchecked.

## iPhone backend

After uploading the tab, deploy the current backend using
`cloudrun/update-live-source.sh`; its configuration has `MBCC_LIVE_SCORES_ENABLED=1`.
Build/run the updated iPhone project as well. The app rejects the old game source
and ignores old-source cached games. Until the first successful automatic check,
imported games show “Game not verified” and “Scores not verified”.
The combined tab then supplies game details, scores, the calculated score
difference and winners. The originals supply the game and score comparisons.
Picks, calculated standings and history use their existing
tabs. Fill in the new season's original entries and picks, and update `MBCC_SEASON`.

## Local checks

```sh
node tests/LiveScoresChecks.cjs
python3 -m unittest discover -s tests -q
```

The script checks simulate November 30 activation, a one-game request limit,
48-game cycles with five-minute spacing and idle periods, prevention of
overlapping cycles, the December 5 normal-dispatcher transition, first-refresh
bowl renames, two-hour pregame eligibility, five-minute game-day polling, confirmed
finals stopping and staying verified, reference edits reopening finals, midnight
carryover, preserved formulas, zero scores and HTTP 403 retention. They do not
prove ESPN access from Google.
