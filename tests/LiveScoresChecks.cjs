// Run: node tests/LiveScoresChecks.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
let now = Date.parse('2026-10-29T18:00:00Z');
class ClockDate extends Date {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return now; }
}
let writes = 0, reads = 0, fetchCount = 0, statusCode = 200, locked = false, lockHeld = false;
class Range {
  constructor(sheet, row, col, rows = 1, cols = 1) { Object.assign(this, {sheet, row, col, rows, cols}); }
  getValues() { reads++; return Array.from({length: this.rows}, (_, r) => Array.from({length: this.cols}, (_, c) => {
    const row = this.sheet.values[this.row + r - 1], value = row?.[this.col + c - 1] ?? '';
    if (typeof value === 'string' && value.includes('ABS(I')) return row[8] === '' || row[9] === '' ? '' : Math.abs(row[8] - row[9]);
    return value;
  })); }
  getValue() { return this.getValues()[0][0]; }
  getDisplayValues() { return this.getValues().map(row => row.map(String)); }
  setValue(value) { writes++; this.sheet.values[this.row - 1][this.col - 1] = value; }
}
class Sheet {
  constructor(name, values) { Object.assign(this, {name, values}); }
  getName() { return this.name; }
  getDataRange() { return new Range(this, 1, 1, this.values.length, this.values[0].length); }
  getRange(...args) { return new Range(this, ...args); }
}
const sheets = new Map(), properties = new Map(), triggers = [];
const book = {getId: () => 'test-book', getSheetByName: name => sheets.get(name),
  getSpreadsheetTimeZone: () => 'America/New_York', toast() {}};
const payload = {header: {id: '401234567', gameNote: 'New Sponsor Bowl', timeValid: true, competitions: [{
  date: '2026-12-12T17:00:00Z', status: {type: {state: 'in', completed: false, name: 'STATUS_IN_PROGRESS'}},
  competitors: [{homeAway: 'away', score: '7', team: {location: 'Away'}},
    {homeAway: 'home', score: '14', team: {location: 'Home'}}],
  broadcasts: [{media: {shortName: 'ABC'}}]}]}, gameInfo: {venue: {fullName: 'Live venue'}}};
const context = vm.createContext({Date: ClockDate, console,
  SpreadsheetApp: {getActiveSpreadsheet: () => book, flush() {}},
  PropertiesService: {getScriptProperties: () => ({getProperty: key => properties.get(key),
    setProperty: (key, value) => properties.set(key, value), deleteProperty: key => properties.delete(key)})},
  LockService: {getScriptLock: () => ({tryLock() {
    if (locked || lockHeld) return false;
    lockHeld = true; return true;
  }, releaseLock() { lockHeld = false; }})},
  ScriptApp: {getProjectTriggers: () => [...triggers], deleteTrigger: trigger => triggers.splice(triggers.indexOf(trigger), 1),
    newTrigger(handler) { const trigger = {handler, getHandlerFunction: () => handler}; const builder = {
      timeBased: () => builder, at: date => { trigger.at = date; return builder; },
      after: milliseconds => { trigger.afterMs = milliseconds; trigger.at = new ClockDate(now + milliseconds); return builder; },
      everyHours: hours => { trigger.hours = hours; return builder; },
      everyMinutes: minutes => { trigger.minutes = minutes; return builder; }, create: () => triggers.push(trigger)}; return builder; }},
  Utilities: {formatDate(date, zone, pattern) {
    if (pattern === 'yyyy-MM-dd HH:mm:ss') {
      const day = new Intl.DateTimeFormat('en-CA', {timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit'}).format(date);
      const time = new Intl.DateTimeFormat('en-GB', {timeZone: zone, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'}).format(date);
      return day + ' ' + time;
    }
    return new Intl.DateTimeFormat(pattern === 'yyyy-MM-dd' ? 'en-CA' : 'en-US',
    {timeZone: zone, ...(pattern === 'yyyy-MM-dd' ? {year: 'numeric', month: '2-digit', day: '2-digit'} : {hour: 'numeric', minute: '2-digit', hour12: true})}).format(date); }},
  UrlFetchApp: {fetch(url) {
    fetchCount++;
    const response = structuredClone(payload);
    if (url.endsWith('401999999')) {
      response.header.id = '401999999';
      response.header.gameNote = 'Future Sponsor Bowl';
      response.header.timeValid = true;
      response.header.competitions[0].date = '2027-01-01T17:00:00Z';
      response.header.competitions[0].status.type = {state: 'pre', completed: false, name: 'STATUS_SCHEDULED'};
      response.header.competitions[0].competitors.forEach(team => { team.team.location = team.homeAway === 'home' ? 'Future home' : 'Future away'; });
    }
    return {getResponseCode: () => statusCode, getContentText: () => JSON.stringify(response)};
  }}
});
vm.runInContext(fs.readFileSync(path.join(__dirname, '../sheets/LiveScores.gs'), 'utf8'), context);
assert.equal(vm.runInContext('MBCC.maxGamesPerRefresh', context), 1);
assert.equal(vm.runInContext('mbccFeedURL("401874420")', context),
  'https://mbcc-api-jarvycxodq-ue.a.run.app/api/game-feed/401874420');
// Exercise direct-request diagnostics too; relay behavior is covered below.
vm.runInContext('MBCC.relayEndpoint = ""', context);
// Use two games for the lifecycle checks, then verify the one-game testing limit below.
vm.runInContext('MBCC.maxGamesPerRefresh = 2', context);
const invoke = (name, ...args) => context[name](...args);
const firstRoundNames = new Set();
for (const id of ['401874295', '401874296', '401874297', '401874298']) {
  const sample = structuredClone(payload);
  sample.header.id = id;
  sample.header.gameNote = 'College Football Playoff First Round Game';
  const expected = 'College Football Playoff First Round Game (' + id + ')';
  const parsed = invoke('mbccParseESPN', sample, {game_id: id, game_name: expected});
  assert.equal(parsed.game_name, expected);
  firstRoundNames.add(parsed.game_name);
}
assert.equal(firstRoundNames.size, 4);
// Full timestamps retain the Eastern date across UTC midnight and DST changes.
for (const [utc, expected, minutes] of [
  ['2026-12-22T18:30:00Z', '2026-12-22 13:30:00', 810],
  ['2026-12-23T02:30:00Z', '2026-12-22 21:30:00', 1290],
  ['2026-07-01T17:30:00Z', '2026-07-01 13:30:00', 810]
]) {
  const sample = structuredClone(payload);
  sample.header.competitions[0].date = utc;
  const parsed = invoke('mbccParseESPN', sample, {game_id: payload.header.id});
  assert.equal(parsed.game_time, expected);
  assert.equal(parsed.game_date, expected.slice(0, 10));
  assert.equal(invoke('mbccMinutes', parsed.game_time, 'America/New_York'), minutes);
}
// ESPN supplies a country rather than a state for Puerto Rico venues.
for (const [venue, expected] of [
  [{fullName: 'Mercedes-Benz Stadium', address: {city: 'Atlanta', state: 'GA', country: 'USA'}},
    'Mercedes-Benz Stadium — Atlanta, GA'],
  [{fullName: 'Juan Ramón Loubriel Stadium', address: {city: 'Bayamon', country: 'Puerto Rico'}},
    'Juan Ramón Loubriel Stadium — Bayamon, Puerto Rico'],
  [{fullName: 'Live venue'}, 'Live venue'],
  [{address: {city: 'Atlanta', state: 'GA'}}, undefined]
]) {
  const sample = structuredClone(payload);
  sample.gameInfo.venue = venue;
  assert.equal(invoke('mbccParseESPN', sample, {game_id: payload.header.id}).game_venue, expected);
}
const headers = [...vm.runInContext('MBCC.headers', context)];
const row = data => headers.map(key => data[key] ?? '');
const live = new Sheet('live_scores_and_games', [headers,
  row({game_id: '401234567', game_name: 'Bowl', game_date: '2026-12-12', game_time: '12:00 PM',
    game_home_team: 'TBD', game_away_team: 'TBD', status: 'scheduled', winner: 'TBD', verified: false,
    upset_indicator: '=UPSET_FORMULA()', unanimous_indicator: '=UNANIMOUS_FORMULA()', team_focus_indicator: '=FOCUS_FORMULA()',
    point_difference: '=IF(OR(I2="",J2=""),"",ABS(I2-J2))'}),
  row({game_id: '401999999', game_name: 'Future game', game_date: '2027-01-01', status: 'scheduled', verified: false})]);
const source = new Sheet('unlive_games', [['game_name', 'game_id', 'game_date', 'game_time', 'game_home_team', 'game_away_team'],
  ['Latest Sponsor Bowl', '401234567', '2026-12-12', '12:00 PM', 'Home', 'Away']]);
const human = new Sheet('scores', [['game', 'home_team_score', 'away_team_score', 'upset_indicator', 'untouched_formula', 'point_difference'],
  ['Latest Sponsor Bowl', 14, 7, 1, '=SUM(1,2)', 7]]);
sheets.set(live.name, live); sheets.set(source.name, source); sheets.set(human.name, human);
const originals = JSON.stringify([source.values, human.values]);
const value = key => live.values[1][headers.indexOf(key)];
invoke('startMBCCLiveUpdates');
assert.equal(triggers.length, 1);
assert.equal(triggers[0].handler, 'beginMBCCScoreChecks');
assert.equal(triggers[0].at.toISOString(), '2026-11-30T05:00:00.000Z');
invoke('startMBCCLiveUpdates');
assert.equal(triggers.length, 1);
reads = 0;
invoke('refreshMBCCLiveScores'); invoke('beginMBCCScoreChecks');
assert.equal(reads, 0); assert.equal(writes, 0); assert.equal(fetchCount, 0);

now = Date.parse('2026-11-30T04:59:59.999Z');
invoke('refreshMBCCLiveScores'); invoke('beginMBCCScoreChecks');
assert.equal(reads, 0); assert.equal(writes, 0); assert.equal(fetchCount, 0);
now += 1; // November 30, midnight Eastern.
payload.header.timeValid = false;
payload.header.competitions[0].status.type = {state: 'pre', completed: false, name: 'STATUS_SCHEDULED'};
payload.header.competitions[0].competitors.forEach(team => { team.team.location = 'TBD'; });
const firstRefresh = invoke('refreshMBCCLiveScores');
assert.equal(firstRefresh.attempted, 2);
assert.equal(firstRefresh.succeeded, 2);
assert.equal(firstRefresh.nameChanges.length, 2);
assert.equal(firstRefresh.nameChanges[0].before, 'Bowl');
assert.equal(firstRefresh.nameChanges[0].after, 'New Sponsor Bowl');
assert.equal(value('game_name'), 'New Sponsor Bowl');
assert.equal(value('game_id'), '401234567');
assert.equal(fetchCount, 2); // Both uploaded games are eligible for pregame schedule discovery.
assert.equal(value('game_time'), 'TBD');
assert.equal(value('home_team_score'), ''); // Pregame responses cannot create a fake score.
assert.equal(value('away_team_score'), '');
assert.equal(value('verified'), false);
assert.equal(value('game_verified'), false);
now += 43200000 - 1;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 2);
now += 1;
payload.header.timeValid = true;
payload.header.competitions[0].competitors.forEach(team => { team.team.location = team.homeAway === 'home' ? 'Home' : 'Away'; });
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 4); // Before Dec 5, both unresolved and settled upcoming games refresh every 12 hours.
assert.equal(value('game_time'), '2026-12-12 12:00:00');
assert.equal(value('game_verified'), false); // Opponents and kickoff match, but the sponsor name differs.
assert.equal(value('game_verification'), 'Game mismatch');
assert.equal(value('verified'), false);
now += 3 * 86400000;
payload.header.gameNote = 'Latest Sponsor Bowl';
const laterRefresh = invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 6); // Settled schedules keep checking for later names and times.
assert.equal(value('game_name'), 'Latest Sponsor Bowl');
assert.equal(laterRefresh.nameChanges.length, 1);
assert.equal(laterRefresh.unchangedNames, 1);
assert.equal(value('game_verified'), true); // A settled upcoming schedule does not expire.
assert.equal(value('verified'), false);

now = Date.parse('2026-12-12T18:00:00Z');
fetchCount = 0;
payload.header.competitions[0].status.type = {state: 'in', completed: false, name: 'STATUS_IN_PROGRESS'};
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 2); // Game-day polling begins, and the future game's two-hour check is due.
assert.equal(value('game_home_team'), 'Home'); // TBD slots resolve by event ID and side.
assert.equal(value('game_away_team'), 'Away');
assert.equal(value('home_team_score'), 14);
assert.equal(value('verified'), true);
assert.equal(value('game_verified'), true);
// Full-column checkboxes and formulas below the schedule do not create games.
const rowsBeforeBlank = live.values.length;
live.values.push(row({verified: false, game_verified: false, point_difference: 0,
  upset_indicator: 0, unanimous_indicator: 0, team_focus_indicator: 0, winner: 'TBD', status: 'scheduled'}));
const fetchesBeforeBlank = fetchCount, blankBefore = JSON.stringify(live.values.at(-1));
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, fetchesBeforeBlank);
assert.equal(JSON.stringify(live.values.at(-1)), blankBefore);
live.values.length = rowsBeforeBlank;
assert.equal(value('point_difference'), '=IF(OR(I2="",J2=""),"",ABS(I2-J2))');
assert.equal(value('upset_indicator'), '=UPSET_FORMULA()');
assert.equal(value('unanimous_indicator'), '=UNANIMOUS_FORMULA()');
assert.equal(value('team_focus_indicator'), '=FOCUS_FORMULA()');
assert.equal(live.values.length, 3); // Uploaded rows/order are preserved.
assert.equal(live.values[2][headers.indexOf('game_id')], '401999999');
human.values[1][1] = 0;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 2);
assert.equal(value('verified'), false);
assert.equal(value('verification'), 'Score mismatch');
assert.equal(value('game_verified'), true);
human.values[1][1] = 14;
human.values[1][5] = 8; // The formula result participates in the same score checkbox.
invoke('refreshMBCCLiveScores');
assert.equal(value('verified'), false);
assert.equal(value('game_verified'), true);
human.values[1][5] = 7;
source.values[1][3] = '1:00 PM';
invoke('refreshMBCCLiveScores');
assert.equal(value('verified'), true);
assert.equal(value('game_verified'), false);
source.values[1][3] = '12:00 PM';
now += 299999;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 2); // Manual invocation cannot poll before five minutes.
now += 1;
statusCode = 403;
const lastGood = value('last_fetched_at');
const failedRefresh = invoke('refreshMBCCLiveScores');
assert.equal(failedRefresh.succeeded, 0);
assert.equal(failedRefresh.errors.length, 1);
assert.equal(failedRefresh.nameChanges.length, 0);
assert.equal(value('game_name'), 'Latest Sponsor Bowl');
assert.equal(value('home_team_score'), 14);
assert.equal(value('last_fetched_at'), lastGood);
assert.match(value('fetch_error'), /401234567: HTTP 403/);
assert.equal(value('verified'), false);
assert.equal(value('verification'), 'Unable to verify');
assert.equal(value('upset_indicator'), '=UPSET_FORMULA()');
assert.equal(value('unanimous_indicator'), '=UNANIMOUS_FORMULA()');
assert.equal(value('team_focus_indicator'), '=FOCUS_FORMULA()');
assert.equal(JSON.stringify([source.values, human.values]), originals);

// Finals stop only after both verification groups match, and do not age out.
statusCode = 200;
payload.header.competitions[0].status.type = {state: 'post', completed: true, name: 'STATUS_FINAL'};
now += 300000;
invoke('refreshMBCCLiveScores');
assert.equal(value('status'), 'final');
assert.equal(value('verified'), true);
assert.equal(value('game_verified'), true);
const confirmedFetches = fetchCount, confirmedAt = value('last_fetched_at');
now += 3 * 86400000;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 1); // Only the upcoming game is checked again.
assert.equal(value('last_fetched_at'), confirmedAt);
assert.equal(value('verified'), true);
assert.equal(value('game_verified'), true);
human.values[1][5] = 8;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 2); // Reference edits reopen a final.
assert.equal(value('verified'), false);
assert.equal(value('game_verified'), true);
human.values[1][5] = 7;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 2);
assert.equal(value('verified'), true);
source.values[1][3] = '1:00 PM';
now += 300000;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 3);
assert.equal(value('game_verified'), false);
source.values[1][3] = '12:00 PM';
invoke('refreshMBCCLiveScores');
assert.equal(value('game_verified'), true);
// A name edit also reopens a confirmed final; scores remain independently verified.
source.values[1][0] = 'Different Sponsor Bowl';
human.values[1][0] = 'Different Sponsor Bowl';
now += 300000;
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 4);
assert.equal(value('game_verified'), false);
assert.equal(value('verified'), true);
assert.match(value('game_verification_reason'), /Game name/);
source.values[1][0] = 'Latest Sponsor Bowl';
human.values[1][0] = 'Latest Sponsor Bowl';
invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, confirmedFetches + 4); // Matching saved data verifies without another request.
assert.equal(value('game_verified'), true);
assert.equal(JSON.stringify([source.values, human.values]), originals);
locked = true;
const before = writes;
invoke('refreshMBCCLiveScores');
assert.equal(writes, before);
locked = false;
invoke('stopMBCCLiveUpdates');
assert.equal(triggers.length, 0);
assert.equal(context.setupMBCCLiveScores, undefined);
assert.equal(context.useMBCC2026BowlSchedule, undefined);
assert.equal(context.mbccDiscoverBowls, undefined);

const zeros = {status: 'live', source: 'ESPN', last_fetched_at: new ClockDate().toISOString(), home_team_score: 0, away_team_score: 0, point_difference: 0};
assert.equal(invoke('mbccVerify', zeros, zeros, new ClockDate())[0], 'Verified');
assert.equal(invoke('mbccVerify', zeros, {home_team_score: '', away_team_score: 0}, new ClockDate())[0], 'Not verified');
assert.equal(invoke('mbccVerify', {...zeros, last_fetched_at: new ClockDate(now - 11 * 60000).toISOString()}, zeros, new ClockDate())[0], 'Unable to verify');
assert.equal(invoke('mbccVerify', {...zeros, last_fetched_at: new ClockDate(now - 6 * 60000).toISOString()}, zeros, new ClockDate())[0], 'Verified');
const dueAt = new ClockDate('2026-12-13T05:01:00Z'), zone = 'America/New_York';
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'live'}, dueAt, zone), true); // Past midnight.
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'scheduled'}, dueAt, zone), false);
assert.equal(invoke('mbccDue', {game_date: '2026-12-14', status: 'scheduled'}, dueAt, zone), true);
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'final', verified: true, game_verified: false}, dueAt, zone), true);
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'final', verified: true, game_verified: true}, dueAt, zone), false);
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'final', verified: 'FALSE', game_verified: 'TRUE'}, dueAt, zone), true);
assert.throws(() => invoke('mbccParseESPN', payload, {game_id: '9'}), /another game/);
const tied = structuredClone(payload);
tied.header.competitions[0].status.type = {state: 'post', completed: true, name: 'STATUS_FINAL'};
tied.header.competitions[0].competitors[1].score = '7';
assert.throws(() => invoke('mbccParseESPN', tied, {game_id: '401234567'}), /cannot be tied/);
const game = {game_id: '401234567', game_name: 'Saved Bowl'};
const missingName = structuredClone(payload);
delete missingName.header.gameNote;
missingName.header.name = 'Home vs. Away';
missingName.header.shortName = 'HOME @ AWAY';
assert.equal(invoke('mbccParseESPN', missingName, game).game_name, undefined);
for (const invalidName of ['', 'TBD', 'Bowl', 'Home vs. Away', 'Bowling Green at Boston College', '=IMPORTXML("Bowl")']) {
  missingName.header.gameNote = invalidName;
  assert.equal(invoke('mbccParseESPN', missingName, game).game_name, undefined);
}
missingName.header.gameNote = '';
missingName.header.competitions[0].notes = [{type: 'event', headline: 'CURE Auto Insurance Boca Raton Bowl'}];
assert.equal(invoke('mbccParseESPN', missingName, game).game_name, 'CURE Auto Insurance Boca Raton Bowl');
missingName.header.gameNote = 'College Football Playoff Quarterfinal at the Vrbo Fiesta Bowl';
assert.equal(invoke('mbccParseESPN', missingName, game).game_name, missingName.header.gameNote);
// The shipped test setting makes only one request and leaves the next game queued.
vm.runInContext('MBCC.maxGamesPerRefresh = 1', context);
locked = false;
now = Date.parse('2026-11-30T18:00:00Z');
live.values = [headers,
  row({game_id: '401234567', game_name: 'Bowl', game_date: '2026-12-12', status: 'scheduled'}),
  row({game_id: '401999999', game_name: 'Future game', game_date: '2027-01-01', status: 'scheduled'})];
fetchCount = 0;
statusCode = 403;
const oneGameFailure = invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 1);
assert.equal(oneGameFailure.attempted, 1);
assert.equal(oneGameFailure.remainingDue, 1);
assert.equal(oneGameFailure.errors.length, 1);
assert.equal(live.values[2][headers.indexOf('last_attempted_at')], '');
now += 300000;
statusCode = 200;
const nextGameRefresh = invoke('refreshMBCCLiveScores');
assert.equal(fetchCount, 2);
assert.equal(nextGameRefresh.attempted, 1);
assert.equal(nextGameRefresh.succeeded, 1);
assert.equal(nextGameRefresh.nameChanges[0].game_id, '401999999');
// Connection diagnostics issue exactly one request, even during a polling cooldown.
const originalFetch = context.UrlFetchApp.fetch;
const readsBeforeDiagnostic = reads, writesBeforeDiagnostic = writes;
const triggersBeforeDiagnostic = triggers.length;
let diagnosticFetches = 0;
context.UrlFetchApp.fetch = (url, options) => {
  diagnosticFetches++;
  assert.ok(url.endsWith('event=401874420'));
  assert.equal(options.muteHttpExceptions, true);
  return {getResponseCode: () => 403, getAllHeaders: () => ({'Content-Type': 'text/html', 'Retry-After': '120'}),
    getContentText: () => '<html>Access Denied\n  on this server.</html>' + 'x'.repeat(1000)};
};
const deniedConnection = invoke('checkMBCCESPNConnection');
assert.equal(diagnosticFetches, 1);
assert.equal(deniedConnection.httpStatus, 403);
assert.equal(deniedConnection.contentType, 'text/html');
assert.equal(deniedConnection.retryAfter, '120');
assert.match(deniedConnection.bodyPreview, /Access Denied on this server/);
assert.equal(deniedConnection.bodyPreview.length, 600);
context.UrlFetchApp.fetch = () => {
  diagnosticFetches++;
  const response = structuredClone(payload);
  response.header.id = '401874420';
  return {getResponseCode: () => 200, getAllHeaders: () => ({'content-type': 'application/json'}),
    getContentText: () => JSON.stringify(response)};
};
const acceptedConnection = invoke('checkMBCCESPNConnection');
assert.equal(diagnosticFetches, 2);
assert.equal(acceptedConnection.httpStatus, 200);
assert.equal(acceptedConnection.game_name, 'Latest Sponsor Bowl');
context.UrlFetchApp.fetch = () => { diagnosticFetches++; throw new Error('Network unavailable'); };
assert.equal(invoke('checkMBCCESPNConnection').error, 'Network unavailable');
assert.equal(diagnosticFetches, 3);
assert.equal(reads, readsBeforeDiagnostic);
assert.equal(writes, writesBeforeDiagnostic);
assert.equal(triggers.length, triggersBeforeDiagnostic);
context.UrlFetchApp.fetch = originalFetch;
// Both the diagnostic and real refresh can use a tested relay without changing the parser.
vm.runInContext('MBCC.relayEndpoint = "https://mbcc.example/api/game-feed"', context);
assert.equal(invoke('mbccFeedURL', '401874420'), 'https://mbcc.example/api/game-feed/401874420');
assert.throws(() => invoke('mbccFeedURL', '../other'), /invalid ESPN game ID/);
context.UrlFetchApp.fetch = url => {
  assert.equal(url, 'https://mbcc.example/api/game-feed/401874420');
  const response = structuredClone(payload);
  response.header.id = '401874420';
  return {getResponseCode: () => 200, getAllHeaders: () => ({}), getContentText: () => JSON.stringify(response)};
};
assert.equal(invoke('checkMBCCESPNConnection').via, 'Cloud Run');
context.UrlFetchApp.fetch = url => {
  assert.equal(url, 'https://mbcc.example/api/game-feed/401234567');
  return originalFetch(url);
};
now += 43200000;
assert.equal(invoke('refreshMBCCLiveScores').succeeded, 1);
context.UrlFetchApp.fetch = originalFetch;
vm.runInContext('MBCC.relayEndpoint = ""', context);
// Pregame policy switches at midnight Eastern on December 5, without a timer restart.
const futureGame = {game_date: '2026-12-12', status: 'scheduled', last_attempted_at: '2026-12-03T12:00:00-05:00'};
assert.equal(invoke('mbccDue', futureGame, new ClockDate('2026-12-03T23:59:59.999-05:00'), zone), false);
assert.equal(invoke('mbccDue', futureGame, new ClockDate('2026-12-04T00:00:00-05:00'), zone), true);
const cutoffGame = {...futureGame, last_attempted_at: '2026-12-04T22:00:00-05:00'};
assert.equal(invoke('mbccDue', cutoffGame, new ClockDate('2026-12-04T23:59:59.999-05:00'), zone), false);
assert.equal(invoke('mbccDue', cutoffGame, new ClockDate('2026-12-05T00:00:00-05:00'), zone), true);
const recentGame = {...futureGame, last_attempted_at: '2026-12-04T23:00:00-05:00'};
assert.equal(invoke('mbccDue', recentGame, new ClockDate('2026-12-05T00:59:59.999-05:00'), zone), false);
assert.equal(invoke('mbccDue', recentGame, new ClockDate('2026-12-05T01:00:00-05:00'), zone), true);
// Failed attempts share the same cooldown, and game-day polling stays at five minutes.
assert.equal(invoke('mbccDue', {...futureGame, fetch_error: 'HTTP 403'},
  new ClockDate('2026-12-03T14:00:00-05:00'), zone), false);
const earlyGameDay = {game_date: '2026-12-04', status: 'live', last_attempted_at: '2026-12-04T12:00:00-05:00'};
assert.equal(invoke('mbccDue', earlyGameDay, new ClockDate('2026-12-04T12:04:59.999-05:00'), zone), false);
assert.equal(invoke('mbccDue', earlyGameDay, new ClockDate('2026-12-04T12:05:00-05:00'), zone), true);
assert.equal(invoke('mbccDue', {game_date: '2026-12-12', status: 'scheduled'},
  new ClockDate('2026-11-30T18:00:00-05:00'), zone), true);
// A 12-hour cycle processes all 48 games, one every five minutes, then goes idle.
now = Date.parse('2026-11-30T12:00:00-05:00');
const cycleStart = now;
live.values = [headers, ...Array.from({length: 48}, (_, index) => row({
  game_id: String(401000000 + index), game_name: 'Saved Bowl ' + index,
  game_date: '2026-12-12', game_time: '12:00 PM', status: 'scheduled'}))];
const cycleFetches = [];
context.UrlFetchApp.fetch = url => {
  const id = url.split('event=').at(-1);
  cycleFetches.push({id, at: now});
  const response = structuredClone(payload);
  response.header.id = id;
  response.header.gameNote = 'Updated Bowl ' + id;
  response.header.competitions[0].status.type = {state: 'pre', completed: false, name: 'STATUS_SCHEDULED'};
  return {getResponseCode: () => 200, getContentText: () => JSON.stringify(response)};
};
const triggerFor = handler => triggers.find(trigger => trigger.handler === handler);
invoke('startMBCCLiveUpdates');
assert.equal(cycleFetches.length, 1);
assert.equal(triggerFor('startMBCCRefreshCycle').hours, 12);
assert.equal(triggerFor('beginMBCCScoreChecks').at.toISOString(), '2026-12-05T05:00:00.000Z');
assert.equal(triggerFor('continueMBCCRefreshCycle').afterMs, 300000);
assert.equal(JSON.parse(properties.get('MBCC_REFRESH_CYCLE')).gameIDs.length, 47);
invoke('startMBCCRefreshCycle'); // No overlapping cycle or immediate second request.
locked = true;
invoke('continueMBCCRefreshCycle'); // A busy sheet operation must not lose the continuation.
locked = false;
assert.equal(triggerFor('continueMBCCRefreshCycle').afterMs, 300000);
invoke('continueMBCCRefreshCycle');
assert.equal(cycleFetches.length, 1);
assert.equal(triggers.filter(trigger => trigger.handler === 'continueMBCCRefreshCycle').length, 1);
now += 299999;
invoke('continueMBCCRefreshCycle');
assert.equal(cycleFetches.length, 1);
assert.equal(triggerFor('continueMBCCRefreshCycle').afterMs, 1);
now += 1;
invoke('continueMBCCRefreshCycle');
for (let index = 2; index < 48; index++) {
  now += 300000;
  const result = invoke('continueMBCCRefreshCycle');
  assert.equal(result.attempted, 1);
  assert.equal(result.remainingDue, 47 - index);
}
assert.equal(cycleFetches.length, 48);
assert.equal(new Set(cycleFetches.map(item => item.id)).size, 48);
assert.ok(cycleFetches.slice(1).every((item, index) => item.at - cycleFetches[index].at >= 300000));
assert.equal(properties.has('MBCC_REFRESH_CYCLE'), false);
assert.equal(triggerFor('continueMBCCRefreshCycle'), undefined);
assert.equal(triggerFor('refreshMBCCLiveScores'), undefined); // No idle five-minute dispatcher before Dec 5.
assert.equal(triggers.length, 2); // Only the 12-hour kickoff and December 5 switch remain.
invoke('continueMBCCRefreshCycle');
assert.equal(cycleFetches.length, 48);
now = cycleStart + 43200000;
invoke('startMBCCRefreshCycle');
assert.equal(cycleFetches.length, 49);
assert.equal(JSON.parse(properties.get('MBCC_REFRESH_CYCLE')).gameIDs.length, 47);
// Later games fetched less than 12 hours ago still belong to the next complete cycle.
assert.equal(live.values[48][headers.indexOf('game_id')], '401000047');
locked = true;
assert.throws(() => invoke('stopMBCCLiveUpdates'), /refresh is still running/);
assert.equal(properties.has('MBCC_REFRESH_CYCLE'), true);
locked = false;
invoke('stopMBCCLiveUpdates');
assert.equal(triggers.length, 0);
assert.equal(properties.has('MBCC_REFRESH_CYCLE'), false);

// At December 5, abandon any old cycle and resume the original eligibility dispatcher.
now = Date.parse('2026-12-04T23:59:00-05:00');
invoke('startMBCCLiveUpdates');
const beforeTransition = cycleFetches.length;
assert.equal(triggerFor('startMBCCRefreshCycle').hours, 12);
now = Date.parse('2026-12-05T00:00:00-05:00');
invoke('beginMBCCScoreChecks');
assert.equal(triggers.length, 1);
assert.equal(triggerFor('refreshMBCCLiveScores').minutes, 5);
assert.equal(triggerFor('startMBCCRefreshCycle'), undefined);
assert.equal(triggerFor('continueMBCCRefreshCycle'), undefined);
assert.equal(properties.has('MBCC_REFRESH_CYCLE'), false);
assert.equal(cycleFetches.length, beforeTransition); // Avoid a second request within five minutes.
invoke('startMBCCRefreshCycle'); // An old, already-delivered kickoff cannot recreate the queue.
assert.equal(properties.has('MBCC_REFRESH_CYCLE'), false);
now += 300000;
assert.equal(invoke('refreshMBCCLiveScores').attempted, 1);
invoke('startMBCCLiveUpdates');
assert.equal(triggers.length, 1); // Restarting never duplicates the dispatcher.
invoke('stopMBCCLiveUpdates');
assert.equal(triggers.length, 0);
console.log('Score updater checks passed: 48-game cycles every 12 hours, one request per five minutes, idle after completion, no overlapping cycles, December 5 normal-polling transition, safe bowl renames and formula preservation.');
