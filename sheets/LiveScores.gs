/** @OnlyCurrentDoc
 * Score updater for the manually uploaded live_scores_and_games tab.
 * Run startMBCCLiveUpdates once. No sheets, headers or schedules are created.
 */
const MBCC = {
  live: 'live_scores_and_games', schedule: 'unlive_games', scores: 'scores',
  startAt: '2026-11-30T00:00:00-05:00',
  frequentPregameChecksAt: '2026-12-05T00:00:00-05:00',
  maxGamesPerRefresh: 1, // Keep requests to one game per timer run.
  relayEndpoint: 'https://mbcc-api-jarvycxodq-ue.a.run.app/api/game-feed/', // Cloud Run game response verified November 30.
  endpoint: 'https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=',
  headers: ['game_id', 'game_name', 'game_date', 'game_time', 'game_venue', 'game_network',
    'game_home_team', 'game_away_team', 'home_team_score', 'away_team_score', 'winner',
    'upset_indicator', 'unanimous_indicator', 'team_focus_indicator', 'status', 'source',
    'last_fetched_at', 'fetch_error', 'last_attempted_at', 'verified', 'verification',
    'verification_reason', 'schedule_source', 'schedule_fetched_at', 'point_difference',
    'game_verified', 'game_verification', 'game_verification_reason'],
  formulas: ['upset_indicator', 'unanimous_indicator', 'team_focus_indicator', 'point_difference']
};

function onOpen() {
  SpreadsheetApp.getUi().createMenu('MBCC scores')
    .addItem('Schedule score updates', 'startMBCCLiveUpdates')
    .addItem('Check games and scores now', 'refreshMBCCLiveScores')
    .addItem('Stop score updates', 'stopMBCCLiveUpdates').addToUi();
}

function mbccText(value) { return value == null ? '' : String(value).trim(); }
function mbccFeedURL(id) {
  return MBCC.relayEndpoint ? MBCC.relayEndpoint.replace(/\/?$/, '/') + mbccID(id) : MBCC.endpoint + mbccID(id);
}
function mbccID(value) {
  const id = mbccText(value);
  if (!/^\d+$/.test(id)) throw new Error('Missing or invalid ESPN game ID.');
  return id;
}
function mbccScore(value) {
  if (!mbccText(value) || typeof value === 'boolean') throw new Error('Missing score.');
  const score = Number(value);
  if (!Number.isInteger(score) || score < 0) throw new Error('Invalid score.');
  return score;
}
function mbccTable(sheet, required) {
  if (!sheet) throw new Error('Upload the required MBCC tabs before starting score updates.');
  const range = sheet.getDataRange(), values = range.getValues(), display = range.getDisplayValues();
  const headers = values[0].map(mbccText);
  if (required.some(key => !headers.includes(key)) || new Set(headers.filter(Boolean)).size !== headers.filter(Boolean).length) {
    throw new Error('Missing or duplicate column headers in ' + sheet.getName());
  }
  return {headers, rows: values.slice(1).map((row, index) => ({row: index + 2,
    data: Object.fromEntries(headers.map((key, col) => [key, row[col]])),
    display: Object.fromEntries(headers.map((key, col) => [key, display[index + 1][col]]))
  })).filter(item => sheet.getName() === MBCC.live
    ? ['game_id', 'game_name', 'game_date'].some(key => mbccText(item.data[key]))
    : Object.values(item.data).some(value => mbccText(value)))};
}
function mbccBook() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const id = PropertiesService.getScriptProperties().getProperty('MBCC_SPREADSHEET_ID');
  if (!book || book.getId() !== id) throw new Error('Run startMBCCLiveUpdates from this spreadsheet first.');
  return book;
}

function startMBCCLiveUpdates() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  mbccTable(book.getSheetByName(MBCC.live), MBCC.headers);
  PropertiesService.getScriptProperties().setProperty('MBCC_SPREADSHEET_ID', book.getId());
  stopMBCCLiveUpdates();
  if (Date.now() < Date.parse(MBCC.startAt)) {
    ScriptApp.newTrigger('beginMBCCScoreChecks').timeBased().at(new Date(MBCC.startAt)).create();
    book.toast('Game and score checks scheduled for ' + MBCC.startAt + '.', 'MBCC scores');
  } else {
    beginMBCCScoreChecks();
  }
}
function beginMBCCScoreChecks() {
  if (Date.now() < Date.parse(MBCC.startAt)) return;
  mbccBook();
  stopMBCCLiveUpdates();
  if (Date.now() < Date.parse(MBCC.frequentPregameChecksAt)) {
    ScriptApp.newTrigger('startMBCCRefreshCycle').timeBased().everyHours(12).create();
    ScriptApp.newTrigger('beginMBCCScoreChecks').timeBased().at(new Date(MBCC.frequentPregameChecksAt)).create();
    console.info('MBCC schedule: 12-hour cycles; one game every five minutes; normal polling starts ' + MBCC.frequentPregameChecksAt);
    return startMBCCRefreshCycle();
  }
  ScriptApp.newTrigger('refreshMBCCLiveScores').timeBased().everyMinutes(5).create();
  console.info('MBCC schedule: normal five-minute dispatcher; two-hour pregame checks.');
  const last = Number(PropertiesService.getScriptProperties().getProperty('MBCC_LAST_CYCLE_REQUEST_AT'));
  // A phase transition must not place a second request immediately after a cycle step.
  if (!last || Date.now() - last >= 300000) return refreshMBCCLiveScores();
}
function stopMBCCLiveUpdates() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) throw new Error('A refresh is still running. Run stopMBCCLiveUpdates again after it finishes.');
  try {
    mbccRemoveTriggers(['beginMBCCScoreChecks', 'refreshMBCCLiveScores', 'startMBCCRefreshCycle', 'continueMBCCRefreshCycle']);
    PropertiesService.getScriptProperties().deleteProperty('MBCC_REFRESH_CYCLE');
  } finally { lock.releaseLock(); }
}
function mbccRemoveTriggers(handlers) {
  ScriptApp.getProjectTriggers().filter(trigger => handlers
    .includes(trigger.getHandlerFunction())).forEach(trigger => ScriptApp.deleteTrigger(trigger));
}
function mbccScheduleCycleStep(delay = 300000) {
  mbccRemoveTriggers(['continueMBCCRefreshCycle']);
  ScriptApp.newTrigger('continueMBCCRefreshCycle').timeBased().after(Math.max(1, delay)).create();
}
function startMBCCRefreshCycle() {
  if (Date.now() < Date.parse(MBCC.startAt)) return;
  // An already-delivered old cycle trigger cannot restart cycles after December 5.
  if (Date.now() >= Date.parse(MBCC.frequentPregameChecksAt)) return;
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    mbccBook();
    const properties = PropertiesService.getScriptProperties();
    const existing = JSON.parse(properties.getProperty('MBCC_REFRESH_CYCLE') || 'null');
    if (existing && existing.gameIDs.length) {
      console.info('MBCC cycle: already active; ' + existing.gameIDs.length + ' games remain.');
      if (!ScriptApp.getProjectTriggers().some(trigger => trigger.getHandlerFunction() === 'continueMBCCRefreshCycle')) {
        mbccScheduleCycleStep();
      }
      return;
    }
    const {due} = mbccRefreshInputs(true);
    if (!due.length) {
      console.info('MBCC cycle: no eligible games.');
      return;
    }
    properties.setProperty('MBCC_REFRESH_CYCLE', JSON.stringify({
      startedAt: new Date().toISOString(), gameIDs: due.map(item => mbccID(item.data.game_id))}));
    console.info('MBCC cycle: started with ' + due.length + ' games.');
  } finally { lock.releaseLock(); }
  return continueMBCCRefreshCycle();
}
function continueMBCCRefreshCycle() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) { mbccScheduleCycleStep(); return; }
  try {
    const properties = PropertiesService.getScriptProperties();
    const cycle = JSON.parse(properties.getProperty('MBCC_REFRESH_CYCLE') || 'null');
    mbccRemoveTriggers(['continueMBCCRefreshCycle']);
    if (!cycle || !cycle.gameIDs.length) return;
    if (Date.now() >= Date.parse(MBCC.frequentPregameChecksAt)) {
      properties.deleteProperty('MBCC_REFRESH_CYCLE');
      return; // The boundary trigger installs the normal dispatcher.
    }
    const last = Number(properties.getProperty('MBCC_LAST_CYCLE_REQUEST_AT'));
    const wait = 300000 - (Date.now() - last);
    if (last && wait > 0) { mbccScheduleCycleStep(wait); return; }
    // Claim the slot while holding the same lock as the network request and queue update.
    properties.setProperty('MBCC_LAST_CYCLE_REQUEST_AT', String(Date.now()));
    let report;
    try {
      report = mbccRefreshGames({gameID: cycle.gameIDs[0], remainingCycle: cycle.gameIDs.length - 1});
    } catch (error) {
      mbccScheduleCycleStep(); // Retain the queued game if a sheet operation failed.
      throw error;
    }
    cycle.gameIDs.shift();
    if (cycle.gameIDs.length) {
      properties.setProperty('MBCC_REFRESH_CYCLE', JSON.stringify(cycle));
      mbccScheduleCycleStep();
    } else {
      properties.deleteProperty('MBCC_REFRESH_CYCLE');
      console.info('MBCC cycle: completed; waiting for the next 12-hour start.');
    }
    return report;
  } finally { lock.releaseLock(); }
}

function checkMBCCESPNConnection() {
  // One request for the last rejected bowl; no spreadsheet access or timer changes.
  const id = '401874420';
  const report = {game_id: id, via: MBCC.relayEndpoint ? 'Cloud Run' : 'direct ESPN'};
  try {
    const response = UrlFetchApp.fetch(mbccFeedURL(id),
      {muteHttpExceptions: true, headers: {Accept: 'application/json'}});
    report.httpStatus = response.getResponseCode();
    const headers = response.getAllHeaders();
    const header = name => Object.entries(headers).find(([key]) => key.toLowerCase() === name)?.[1] || '';
    report.contentType = header('content-type');
    report.retryAfter = header('retry-after');
    const body = response.getContentText();
    if (report.httpStatus === 200) {
      const updated = mbccParseESPN(JSON.parse(body), {game_id: id});
      report.game_name = updated.game_name || '';
      report.status = updated.status;
    } else {
      report.bodyPreview = body.replace(/\s+/g, ' ').slice(0, 600);
    }
  } catch (error) {
    report.error = String(error.message).slice(0, 300);
  }
  console.info('MBCC ESPN connection: ' + JSON.stringify(report));
  return report;
}

function mbccDay(value, zone) {
  if (value instanceof Date && !isNaN(value)) return Utilities.formatDate(value, zone, 'yyyy-MM-dd');
  const text = mbccText(value);
  if (/^\d{4}-\d{2}-\d{2}/.test(text)) return text.slice(0, 10);
  const match = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (match) return match[3] + '-' + match[1].padStart(2, '0') + '-' + match[2].padStart(2, '0');
  throw new Error('Use a spreadsheet date or YYYY-MM-DD for game_date.');
}
function mbccComplete(game) {
  const checked = value => value === true || mbccText(value).toLowerCase() === 'true';
  return game.status === 'final' && checked(game.verified) && checked(game.game_verified) && !game.fetch_error;
}
function mbccScheduleSet(game, zone) {
  // The initial upload has no last_fetched_at; require a successful feed check first.
  if (!game.schedule_source || !Number.isFinite(Date.parse(game.schedule_fetched_at || ''))
      || !Number.isFinite(Date.parse(game.last_fetched_at || ''))
      || [game.game_home_team, game.game_away_team].some(value => !mbccText(value)
        || ['TBD', 'TBA'].includes(mbccText(value).toUpperCase()))) return false;
  try { mbccDay(game.game_date, zone); mbccMinutes(game.game_time, zone); return true; }
  catch (error) { return false; }
}
function mbccDue(game, now, zone) {
  const day = mbccDay(game.game_date, zone), today = Utilities.formatDate(now, zone, 'yyyy-MM-dd');
  if (mbccComplete(game)) return false;
  // Carry games across midnight, and keep unresolved finals eligible for confirmation.
  if (day < today && !['live', 'delayed', 'suspended', 'final'].includes(game.status)) return false;
  const attempted = Date.parse(game.last_attempted_at || game.last_fetched_at || '');
  const pregameInterval = now.getTime() < Date.parse(MBCC.frequentPregameChecksAt) ? 43200000 : 7200000;
  const interval = day > today ? pregameInterval : 300000; // 12h before Dec 5, then 2h; 5m on game day.
  return !Number.isFinite(attempted) || now.getTime() - attempted >= interval;
}
function mbccUnique(rows, key) {
  const result = new Map();
  rows.forEach(item => {
    const name = mbccText(item.data[key]);
    if (name) result.set(name, result.has(name) ? null : item.data);
  });
  return result;
}
function mbccVerify(live, human, now) {
  const age = now.getTime() - Date.parse(live.last_fetched_at || '');
  if (live.fetch_error || !live.source || !Number.isFinite(age) || age < -60000
      || (!mbccComplete(live) && age > (live.status === 'final' ? 172800000 : 600000))) {
    return ['Unable to verify', 'Feed unavailable or outdated; last scores retained.'];
  }
  if ([live.home_team_score, live.away_team_score, live.point_difference,
       human.home_team_score, human.away_team_score, human.point_difference]
      .some(value => !mbccText(value))) return ['Not verified', 'Waiting for both live and human-entered scores.'];
  try {
    return mbccScore(live.home_team_score) === mbccScore(human.home_team_score)
      && mbccScore(live.away_team_score) === mbccScore(human.away_team_score)
      && mbccScore(live.point_difference) === mbccScore(human.point_difference)
      ? ['Verified', 'Both scores and point difference match scores.']
      : ['Score mismatch', 'Scores or point difference differ from scores.'];
  } catch (error) { return ['Not verified', 'Enter both scores as nonnegative whole numbers.']; }
}

function mbccMinutes(value, zone) {
  if (value instanceof Date && !isNaN(value)) value = Utilities.formatDate(value, zone, 'HH:mm');
  if (typeof value === 'number' && value >= 0 && value < 1) return Math.round(value * 1440) % 1440;
  const time = mbccText(value).replace(/^\d{4}-\d{2}-\d{2}[ T]/, '');
  const match = time.match(/^(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM)?$/i);
  if (!match || Number(match[2]) > 59) throw new Error('Missing or invalid kickoff time.');
  let hour = Number(match[1]);
  if (match[3]) {
    if (hour < 1 || hour > 12) throw new Error('Invalid kickoff hour.');
    hour = hour % 12 + (match[3].toUpperCase() === 'PM' ? 12 : 0);
  } else if (hour > 23) throw new Error('Invalid kickoff hour.');
  return hour * 60 + Number(match[2]);
}

function mbccVerifyGame(live, original, now, zone) {
  const age = now.getTime() - Date.parse(live.schedule_fetched_at || '');
  const settledUpcoming = mbccScheduleSet(live, zone) && mbccDay(live.game_date, zone) > Utilities.formatDate(now, zone, 'yyyy-MM-dd');
  if (!live.schedule_source || !Number.isFinite(age) || age < -60000
      || (!mbccComplete(live) && !settledUpcoming && age > 172800000)) {
    return ['Unable to verify', 'The schedule update is unavailable or outdated.'];
  }
  if (!original || [live.game_name, original.game_name, live.game_home_team, live.game_away_team, original.game_home_team, original.game_away_team]
      .some(value => !mbccText(value) || ['TBD', 'TBA'].includes(mbccText(value).toUpperCase()))) {
    return ['Not verified', 'Waiting for the game name, both opponents and the original game entry.'];
  }
  try {
    const matches = mbccText(live.game_name) === mbccText(original.game_name)
      && mbccDay(live.game_date, zone) === mbccDay(original.game_date, zone)
      && mbccMinutes(live.game_time, zone) === mbccMinutes(original.game_time, zone)
      && mbccText(live.game_home_team) === mbccText(original.game_home_team)
      && mbccText(live.game_away_team) === mbccText(original.game_away_team);
    return matches ? ['Verified', 'Game name, kickoff time and both opponents match unlive_games.']
      : ['Game mismatch', 'Game name, kickoff time or opponents differ from unlive_games.'];
  } catch (error) { return ['Not verified', 'Waiting for valid kickoff times in both entries.']; }
}

function mbccBowlName(header, competition) {
  // gameNote contains the bowl title; matchup names and news headlines are not titles.
  const candidates = [header.gameNote, ...(Array.isArray(competition.notes)
    ? competition.notes.filter(note => note.type === 'event').map(note => note.headline) : [])];
  return candidates.map(value => typeof value === 'string' ? value.trim() : '').find(name =>
    name.length <= 200 && !/[\r\n]/.test(name) && !/^[=+@-]/.test(name)
    && !/^(?:bowl(?: game)?|tbd|tba)$/i.test(name)
    && !/\b(?:vs\.?|versus)\b|\s@\s/i.test(name)
    && (!/\s+at\s+/i.test(name) || /\b(?:quarterfinal|semifinal)\s+at\s+/i.test(name))
    && /\bbowl\b|\b(?:college football playoff|cfp)\b.*\b(?:round|quarterfinal|semifinal|championship)\b|\bnational championship\b/i.test(name)) || '';
}

function mbccParseESPN(payload, game) {
  const header = payload.header || {}, id = mbccID(game.game_id);
  if (mbccText(header.id) !== id) throw new Error('ESPN returned another game.');
  if (!Array.isArray(header.competitions) || header.competitions.length !== 1) throw new Error('Ambiguous ESPN game.');
  const competition = header.competitions[0], competitors = competition.competitors || [];
  const side = name => {
    const matches = competitors.filter(team => team.homeAway === name);
    if (matches.length !== 1) throw new Error('Missing ESPN home/away teams.');
    return matches[0];
  };
  const home = side('home'), away = side('away');
  const teamName = competitor => mbccText((competitor.team || {}).location
    || (competitor.team || {}).shortDisplayName || (competitor.team || {}).displayName) || 'TBD';
  const type = (competition.status || {}).type || {};
  const special = {STATUS_POSTPONED: 'postponed', STATUS_CANCELED: 'canceled', STATUS_CANCELLED: 'canceled',
    STATUS_DELAYED: 'delayed', STATUS_SUSPENDED: 'suspended'};
  const status = special[type.name] || (type.completed === true && type.state === 'post' ? 'final'
    : type.state === 'in' ? 'live' : type.state === 'pre' ? 'scheduled' : null);
  if (!status) throw new Error('Unrecognized ESPN game status.');
  const scored = ['live', 'final', 'delayed', 'suspended'].includes(status);
  const homeScore = scored ? mbccScore(home.score) : '', awayScore = scored ? mbccScore(away.score) : '';
  if (status === 'final' && homeScore === awayScore) throw new Error('A final football game cannot be tied.');
  const updated = {game_home_team: teamName(home), game_away_team: teamName(away),
    home_team_score: homeScore, away_team_score: awayScore, status,
    winner: status === 'final' ? teamName(homeScore > awayScore ? home : away) : 'TBD'};
  const bowlName = mbccBowlName(header, competition);
  if (bowlName) {
    // ESPN uses the same generic title for all four first-round games.
    // Keep the imported ID suffix so names remain distinct in manual pick tables.
    updated.game_name = /^(?:college football playoff|cfp)\s+first[- ]round(?:\s+game)?$/i.test(bowlName)
      ? 'College Football Playoff First Round Game (' + id + ')' : bowlName;
  }
  if (competition.date && Number.isFinite(Date.parse(competition.date))) {
    const date = new Date(competition.date);
    updated.game_date = Utilities.formatDate(date, 'America/New_York', 'yyyy-MM-dd');
    updated.game_time = header.timeValid === false ? 'TBD' : Utilities.formatDate(date, 'America/New_York', 'yyyy-MM-dd HH:mm:ss');
  }
  const venue = (payload.gameInfo || {}).venue;
  if (venue && mbccText(venue.fullName)) {
    const address = venue.address || {};
    const location = [mbccText(address.city), mbccText(address.state) || mbccText(address.country)]
      .filter(Boolean).join(', ');
    updated.game_venue = mbccText(venue.fullName) + (location ? ' — ' + location : '');
  }
  if (Array.isArray(competition.broadcasts)) updated.game_network = [...new Set(competition.broadcasts
    .map(item => mbccText((item.media || {}).shortName)).filter(Boolean))].join(' / ');
  return updated;
}

function mbccRefreshInputs(allUpcoming = false) {
    const book = mbccBook(), sheet = book.getSheetByName(MBCC.live);
    const live = mbccTable(sheet, MBCC.headers);
    const schedule = mbccUnique(mbccTable(book.getSheetByName(MBCC.schedule),
      ['game_id', 'game_name', 'game_date', 'game_time', 'game_home_team', 'game_away_team']).rows, 'game_id');
    const scores = mbccUnique(mbccTable(book.getSheetByName(MBCC.scores),
      ['game', 'home_team_score', 'away_team_score', 'point_difference']).rows, 'game');
    const ids = live.rows.map(item => mbccID(item.data.game_id));
    if (new Set(ids).size !== ids.length) throw new Error('Duplicate game ID in live_scores_and_games.');
    const now = new Date(), zone = book.getSpreadsheetTimeZone();
    const due = live.rows.filter(item => {
      const reference = schedule.get(mbccID(item.data.game_id));
      const human = reference ? scores.get(mbccText(reference.game_name)) || {} : {};
      // Recompare references before skipping a final, so later edits can reopen it.
      const checked = {...item.data,
        verified: mbccVerify(item.data, human, now)[0] === 'Verified',
        game_verified: mbccVerifyGame(item.data, reference, now, zone)[0] === 'Verified'};
      // Cycle cadence controls future games, so later positions in the previous
      // four-hour cycle are not excluded by their individual fetch timestamps.
      if (allUpcoming && mbccDay(item.data.game_date, zone) > Utilities.formatDate(now, zone, 'yyyy-MM-dd')
          && !mbccComplete(checked)) return true;
      return mbccDue(checked, now, zone);
    });
    // Keep today's and ongoing games ahead of the upcoming-game backlog.
    const today = Utilities.formatDate(now, zone, 'yyyy-MM-dd');
    const priority = game => mbccDay(game.game_date, zone) === today
      || ['live', 'delayed', 'suspended'].includes(game.status) ? 0 : 1;
    due.sort((a, b) => priority(a.data) - priority(b.data)
      || (Date.parse(a.data.last_attempted_at) || 0) - (Date.parse(b.data.last_attempted_at) || 0));
    return {book, sheet, live, schedule, scores, now, zone, due};
}
function refreshMBCCLiveScores() {
  if (Date.now() < Date.parse(MBCC.startAt)) return;
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try { return mbccRefreshGames(); }
  finally { lock.releaseLock(); }
}
function mbccRefreshGames({gameID = null, remainingCycle = null} = {}) {
    const {sheet, live, schedule, scores, now, zone, due: candidates} = mbccRefreshInputs(Boolean(gameID));
    const due = gameID ? candidates.filter(item => mbccID(item.data.game_id) === gameID) : candidates;
    const selected = new Set(due.slice(0, MBCC.maxGamesPerRefresh).map(item => item.row));
    const report = {attempted: selected.size, succeeded: 0, unchangedNames: 0, missingNames: 0,
      remainingDue: remainingCycle === null ? Math.max(0, due.length - selected.size) : remainingCycle, nameChanges: [], errors: []};
    live.rows.forEach(item => {
      const record = {...item.data}, id = mbccID(record.game_id);
      let fetched = false, suppliedName = false;
      if (selected.has(item.row)) {
        record.last_attempted_at = new Date().toISOString();
        try {
          const response = UrlFetchApp.fetch(mbccFeedURL(id), {muteHttpExceptions: true, headers: {Accept: 'application/json'}});
          if (response.getResponseCode() !== 200) throw new Error('ESPN game ' + id + ': HTTP ' + response.getResponseCode());
          const updated = mbccParseESPN(JSON.parse(response.getContentText()), record);
          suppliedName = Boolean(updated.game_name);
          Object.assign(record, updated, {
            source: 'ESPN', last_fetched_at: new Date().toISOString(), fetch_error: '',
            schedule_source: 'ESPN', schedule_fetched_at: new Date().toISOString()});
          fetched = true;
        } catch (error) {
          record.fetch_error = String(error.message).slice(0, 160);
          report.errors.push({game_id: id, error: record.fetch_error});
        }
      }
      const reference = schedule.get(id), human = reference ? scores.get(mbccText(reference.game_name)) || {} : {};
      // Write feed values first so the spreadsheet can recalculate point_difference.
      const verificationColumns = ['verified', 'verification', 'verification_reason',
        'game_verified', 'game_verification', 'game_verification_reason'];
      MBCC.headers.filter(key => !MBCC.formulas.includes(key) && !verificationColumns.includes(key)).forEach(key => {
        if (record[key] !== item.data[key]) sheet.getRange(item.row, live.headers.indexOf(key) + 1).setValue(record[key] == null ? '' : record[key]);
      });
      if (record.home_team_score !== item.data.home_team_score || record.away_team_score !== item.data.away_team_score) {
        SpreadsheetApp.flush();
        record.point_difference = sheet.getRange(item.row, live.headers.indexOf('point_difference') + 1).getValue();
      }
      [record.verification, record.verification_reason] = mbccVerify(record, human, now);
      record.verified = record.verification === 'Verified';
      [record.game_verification, record.game_verification_reason] = mbccVerifyGame(record, reference, now, zone);
      record.game_verified = record.game_verification === 'Verified';
      // Preserve row order, user-added columns, formatting and the manually supplied game list.
      verificationColumns.forEach(key => {
        if (record[key] !== item.data[key]) sheet.getRange(item.row, live.headers.indexOf(key) + 1).setValue(record[key] == null ? '' : record[key]);
      });
      if (fetched) {
        report.succeeded++;
        if (record.game_name !== item.data.game_name) {
          report.nameChanges.push({game_id: id, before: item.data.game_name, after: record.game_name});
        } else if (suppliedName) {
          report.unchangedNames++;
        } else {
          report.missingNames++;
        }
      }
    });
    console.info('MBCC refresh: ' + JSON.stringify(report));
    return report;
}
