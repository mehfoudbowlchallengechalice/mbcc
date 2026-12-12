import Foundation

@main
struct ModelChecks {
    static func main() throws {
        precondition("Alice [Main]".groupDisplayName == "Alice")
        precondition("Alice [Sub]".groupDisplayName == "Alice")
        precondition("2026–27 [Sub]".groupDisplayName == "2026–27")
        precondition("Alice [Other]".groupDisplayName == "Alice [Other]")
        let entry = " Arbitrary + ünicode value "
        let encoded = SnapshotConnection.encodedKeyword(entry)!
        precondition(String(data: Data(base64Encoded: encoded)!, encoding: .utf8) == entry.trimmingCharacters(in: .whitespacesAndNewlines))
        precondition(SnapshotConnection.encodedKeyword("  ") == nil)
        let groupEndpoint = URL(string: "https://example.com/api/snapshot?other=&group=sub&keyword=old&other=a%2Bb&literal=x+y")!
        let privateURL = SnapshotConnection.snapshotURL(from: groupEndpoint)!
        precondition(privateURL.absoluteString.contains("other=a%2Bb&literal=x+y"))
        precondition(!privateURL.absoluteString.contains("group=") && !privateURL.absoluteString.contains("keyword="))
        let demo = URL(fileURLWithPath: CommandLine.arguments[1])
        let original = try Data(contentsOf: demo)
        let snapshot = try JSONDecoder().decode(Snapshot.self, from: original)
        var timeObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        var timeGame = (timeObject["games"] as! [[String: Any]])[0]
        let originalTimeZone = NSTimeZone.default
        for (start, abbreviation) in [("2027-01-02T00:30:00Z", "EST"), ("2027-07-02T00:30:00Z", "EDT")] {
            timeGame["startTime"] = start
            timeGame["kickoffTimeKnown"] = true
            timeObject["games"] = [timeGame]
            let game = try decode(timeObject).games[0]
            NSTimeZone.default = TimeZone(identifier: "Asia/Tokyo")!
            let label = game.kickoffText
            precondition(label.hasSuffix(abbreviation))
            NSTimeZone.default = TimeZone(identifier: "America/Los_Angeles")!
            precondition(game.kickoffText == label)
            timeGame["kickoffTimeKnown"] = false
            timeObject["games"] = [timeGame]
            let unknownGame = try decode(timeObject).games[0]
            let unknownLabel = unknownGame.kickoffText
            NSTimeZone.default = TimeZone(identifier: "Asia/Tokyo")!
            precondition(unknownGame.kickoffText == unknownLabel && unknownLabel.hasSuffix("Time TBD"))
        }
        NSTimeZone.default = originalTimeZone
        precondition(snapshot.players.count == 10)
        precondition(snapshot.completed == 5 && snapshot.remaining == 3)
        precondition(snapshot.progress.last?.gameIndex == 5)
        precondition(snapshot.games[0].date != .distantPast)
        precondition(!snapshot.hasLiveGameSource) // The old/demo contract is not a live-tab cache.
        precondition(snapshot.todaysUpdate == nil) // Compatible with existing servers and caches.
        precondition(snapshot.updatePosts.isEmpty)
        precondition(snapshot.playoffStandings == nil && snapshot.rankedPlayoffStandings.isEmpty)
        precondition(snapshot.tracksPlayoffHistory && !snapshot.mainGroupPlayoffHistoryOnly)
        precondition(SnapshotConnection.accepts(snapshot, keyword: ""))
        precondition(!SnapshotConnection.accepts(snapshot, keyword: "arbitrary-private-value"))
        var personalObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        personalObject["viewerPlayer"] = "Christopher"
        var personalGameRow = (personalObject["games"] as! [[String: Any]])[0]
        personalGameRow["homeTeam"] = "Home"
        personalGameRow["awayTeam"] = "Away"
        personalGameRow["winner"] = "Home"
        personalGameRow["picks"] = ["Christopher": "Home", "Elise": "Away"]
        personalGameRow.removeValue(forKey: "live")
        personalObject["games"] = [personalGameRow]
        let personal = try decode(personalObject)
        precondition(personal.personalizedPlayer == "Christopher")
        precondition(personal.players.count == snapshot.players.count && personal.standings.count == snapshot.standings.count)
        precondition(personal.games[0].pickOutcome(for: "Christopher") == .correct)
        precondition(personal.games[0].pickOutcome(for: "Elise") == .incorrect)
        precondition(personal.games[0].pickOutcome(for: "Missing") == nil)
        let personalNow = Date(timeIntervalSince1970: 1_800_000_000)
        let personalStamp = ISO8601DateFormatter().string(from: personalNow)
        var verifiedPersonalRow = personalGameRow
        verifiedPersonalRow["live"] = ["status": "final", "source": "ESPN", "updatedAt": personalStamp]
        var personalChecks = Dictionary(uniqueKeysWithValues: ["homeScore", "awayScore", "pointDifference"].map {
            ($0, ["status": "verified", "updatedAt": personalStamp, "maxAgeSeconds": 600,
                  "value": "7", "originalValue": "7", "source": "scores", "reason": "Matches"] as [String: Any])
        })
        verifiedPersonalRow["fieldVerification"] = personalChecks
        var verifiedPersonalObject = personalObject
        verifiedPersonalObject["games"] = [verifiedPersonalRow]
        let confirmedPersonal = try decode(verifiedPersonalObject).games[0]
        precondition(confirmedPersonal.verifiedPickOutcome(for: "Christopher", at: personalNow) == .correct)
        precondition(confirmedPersonal.verifiedPickOutcome(for: "Elise", at: personalNow) == .incorrect)
        precondition(confirmedPersonal.verifiedPickOutcome(for: nil, at: personalNow) == nil)
        precondition(confirmedPersonal.verifiedPickOutcome(for: "Missing", at: personalNow) == nil)
        precondition(confirmedPersonal.verifiedPickOutcome(for: "Christopher", at: personalNow.addingTimeInterval(601)) == nil)
        for state in ["pending", "mismatch", "unavailable"] {
            personalChecks["pointDifference"]!["status"] = state
            verifiedPersonalRow["fieldVerification"] = personalChecks
            verifiedPersonalObject["games"] = [verifiedPersonalRow]
            let unconfirmed = try decode(verifiedPersonalObject).games[0]
            precondition(unconfirmed.verifiedPickOutcome(for: "Christopher", at: personalNow) == nil)
            precondition(unconfirmed.verifiedPickOutcome(for: "Elise", at: personalNow) == nil)
        }
        personalChecks["pointDifference"]!["status"] = "verified"
        verifiedPersonalRow["fieldVerification"] = personalChecks
        for state in ["live", "scheduled", "delayed", "suspended"] {
            verifiedPersonalRow["live"] = ["status": state, "source": "ESPN", "updatedAt": personalStamp]
            verifiedPersonalObject["games"] = [verifiedPersonalRow]
            let ongoing = try decode(verifiedPersonalObject).games[0]
            precondition(ongoing.verifiedPickOutcome(for: "Christopher", at: personalNow) == nil)
        }
        var colorObject = personalObject
        var colorGame = personalGameRow
        colorGame["upset"] = true
        colorGame["unanimous"] = false
        colorGame["focusTeam"] = "Home" // Colors use counts, not the old focus indicator.
        colorGame["picks"] = ["Christopher": "Home", "Elise": "Home", "Emma": "Away", "Unknown": "TBD"]
        colorObject["games"] = [colorGame]
        let upsetGame = try decode(colorObject).games[0]
        precondition(upsetGame.teamPickStyle(for: "Away") == .upset)
        precondition(upsetGame.teamPickStyle(for: "Home") == nil)
        let filteredColorGame = try decode(colorObject).filteringCurrentPlayers(true).games[0]
        precondition(filteredColorGame.teamPickStyle(for: "Away") == .upset)
        colorGame["upset"] = false
        colorGame["unanimous"] = true
        colorGame["picks"] = ["Christopher": "Away", "Elise": "Away"]
        colorObject["games"] = [colorGame]
        let unanimousGame = try decode(colorObject).games[0]
        precondition(unanimousGame.teamPickStyle(for: "Home") == .unpicked)
        precondition(unanimousGame.teamPickStyle(for: "Away") == nil)
        for picks in [[String: String](), ["Christopher": "Home", "Elise": "Away"], ["Unknown": "TBD"]] {
            colorGame["picks"] = picks
            colorObject["games"] = [colorGame]
            let game = try decode(colorObject).games[0]
            precondition(game.teamPickStyle(for: "Home") == nil && game.teamPickStyle(for: "Away") == nil)
        }
        colorGame["homeTeam"] = "TBD"
        colorGame["awayTeam"] = "TBD"
        colorObject["games"] = [colorGame]
        let unresolvedGame = try decode(colorObject).filteringCurrentPlayers(true).games[0]
        precondition(unresolvedGame.teamPickStyle(for: "TBD") == nil)
        personalGameRow["winner"] = NSNull()
        personalObject["games"] = [personalGameRow]
        let pendingPersonal = try decode(personalObject)
        precondition(pendingPersonal.games[0].pickOutcome(for: "Christopher") == .pending)
        var historyTotals = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        historyTotals["playoffStandings"] = [
            ["player": "Zoe", "correctPlayoff": 3, "correctUnknownPlayoff": 1],
            ["player": "Bob", "correctPlayoff": 3, "correctUnknownPlayoff": 2],
            ["player": "Missing", "correctPlayoff": NSNull(), "correctUnknownPlayoff": NSNull()],
            ["player": "Zero", "correctPlayoff": 0, "correctUnknownPlayoff": 0],
            ["player": "Alice", "correctPlayoff": 3, "correctUnknownPlayoff": 2],
        ]
        let allTime = try decode(historyTotals).rankedPlayoffStandings
        precondition(allTime.map(\.player) == ["Alice", "Bob", "Zoe", "Zero", "Missing"])
        precondition(allTime.last?.correctPlayoff == nil)
        var subgroupHistory = historyTotals
        subgroupHistory["group"] = "sub"
        subgroupHistory["keywordRouting"] = true
        subgroupHistory["playoffStandingsError"] = "Old backend could not load history"
        let subgroup = try decode(subgroupHistory)
        precondition(SnapshotConnection.accepts(subgroup, keyword: "arbitrary-private-value"))
        precondition(!SnapshotConnection.accepts(subgroup, keyword: ""))
        precondition(!subgroup.tracksPlayoffHistory && !subgroup.playoffHistoryUnavailable)
        precondition(subgroup.rankedPlayoffStandings.isEmpty)
        subgroupHistory.removeValue(forKey: "group")
        subgroupHistory["playoffHistoryScope"] = "none"
        let explicitScope = try decode(subgroupHistory)
        precondition(!explicitScope.tracksPlayoffHistory)
        var combinedHistory = historyTotals
        combinedHistory["group"] = "default+sub"
        combinedHistory["playoffStandingsError"] = "All-time playoff standings unavailable for: Subgroup."
        let combined = try decode(combinedHistory)
        precondition(combined.tracksPlayoffHistory && combined.mainGroupPlayoffHistoryOnly)
        precondition(!combined.playoffHistoryUnavailable)
        precondition(combined.rankedPlayoffStandings.count == allTime.count)
        combinedHistory["playoffStandingsError"] = "Main-group history failed"
        let failedMainHistory = try decode(combinedHistory)
        precondition(failedMainHistory.playoffHistoryUnavailable)
        // The app-wide player setting follows the web filter and preserves
        // source snapshots, game results, and historical playoff totals.
        var filterObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        var filterCareers = filterObject["careers"] as! [[String: Any]]
        filterCareers[0]["active"] = false // Career status takes precedence over history.
        filterObject["careers"] = filterCareers
        filterObject["playoffStandings"] = [
            ["player": "Christopher", "correctPlayoff": 40, "correctUnknownPlayoff": 8],
            ["player": "Elise", "correctPlayoff": 30, "correctUnknownPlayoff": 7],
            ["player": "Former", "correctPlayoff": 20, "correctUnknownPlayoff": 0],
        ]
        let fullRoster = try decode(filterObject)
        let currentRoster = fullRoster.filteringCurrentPlayers(true)
        precondition(!currentRoster.players.contains("Christopher"))
        precondition(currentRoster.players.contains("Elise"))
        precondition(currentRoster.standings.allSatisfy { $0.player != "Christopher" })
        precondition(currentRoster.history.allSatisfy { $0.player != "Christopher" })
        precondition(currentRoster.careers.allSatisfy { $0.player != "Christopher" })
        precondition(currentRoster.games.allSatisfy { $0.picks["Christopher"] == nil })
        precondition(currentRoster.progress.allSatisfy { $0.correct["Christopher"] == nil && $0.pointDifference["Christopher"] == nil })
        precondition(currentRoster.championships.allSatisfy { $0.player != "Christopher" })
        precondition(currentRoster.elimination(for: "Elise").comparisons.allSatisfy { $0.player != "Christopher" })
        precondition(currentRoster.rankedPlayoffStandings.map(\.player) == ["Elise"])
        precondition(currentRoster.rankedPlayoffStandings[0].correctPlayoff == 30)
        precondition(currentRoster.rankedPlayoffStandings[0].correctUnknownPlayoff == 7)
        precondition(currentRoster.games.map(\.id) == fullRoster.games.map(\.id))
        precondition(currentRoster.completed == fullRoster.completed)
        precondition(currentRoster.seasons.map(\.wins) == fullRoster.seasons.map(\.wins))
        precondition(fullRoster.players.contains("Christopher"))
        precondition(fullRoster.filteringCurrentPlayers(false).rankedPlayoffStandings.map(\.player) == ["Christopher", "Elise", "Former"])
        filterObject["careers"] = []
        var filterHistory = filterObject["history"] as! [[String: Any]]
        filterHistory = filterHistory.filter { $0["player"] as? String == "Christopher" }
        for index in filterHistory.indices { filterHistory[index]["current"] = false }
        filterObject["history"] = filterHistory
        let fallbackRoster = try decode(filterObject).filteringCurrentPlayers(true)
        precondition(!fallbackRoster.players.contains("Christopher"))
        precondition(fallbackRoster.players.contains("Emma")) // New roster player without history.
        precondition(snapshot.playoffRounds.allSatisfy { snapshot.playoffGames(in: $0).isEmpty })
        for (name, round) in [("CFP First-Round", PlayoffRound.first), ("CFP 1st Round", .first),
                              ("College Football Playoff Quarterfinal at the Rose Bowl", .quarterfinals),
                              ("CFP Semi-final", .semifinals), ("College Football Playoff National Championship", .championship)] {
            precondition(PlayoffRound.classify(name) == round)
        }
        for name in ["Cotton Bowl", "Orange Bowl", "Chalice Championship", "FCS National Championship"] {
            precondition(PlayoffRound.classify(name) == nil)
        }
        var bracketObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        let baseGame = (bracketObject["games"] as! [[String: Any]])[0]
        let roundNames = ["First Round", "Quarterfinal", "Semifinal", "National Championship"]
        var bracketGames: [[String: Any]] = []
        for (index, count) in [4, 4, 2, 1].enumerated() {
            for number in 0..<count {
                var game = baseGame
                game["id"] = "\(index)-\(number)"
                game["name"] = "College Football Playoff \(roundNames[index])"
                game["startTime"] = "2026-12-\(10 + number)T20:00:00-05:00"
                bracketGames.insert(game, at: 0)
            }
        }
        bracketObject["games"] = bracketGames + [baseGame]
        let bracket = try decode(bracketObject)
        precondition(bracket.playoffRounds.map { bracket.playoffGames(in: $0).count } == [4, 4, 2, 1])
        precondition(bracket.playoffGames(in: .first).map(\.id) == ["0-0", "0-1", "0-2", "0-3"])
        // Event IDs follow verified CFP paths even when kickoff order changes.
        let eventIDs = ["401874295", "401874296", "401874297", "401874298", "401874299", "401874320", "401874321", "401874342", "401874300", "401874301", "401874322"]
        var connectedGames: [[String: Any]] = []
        for (index, event) in eventIDs.enumerated() {
            var game = baseGame
            let stage = index < 4 ? 0 : index < 8 ? 1 : index < 10 ? 2 : 3
            game["id"] = "event-\(index)"
            game["espnID"] = event
            game["name"] = "College Football Playoff \(roundNames[stage])"
            game["startTime"] = "2026-12-\(10 + index)T20:00:00-05:00"
            connectedGames.append(game)
        }
        bracketObject["games"] = connectedGames.reversed().map { $0 }
        let connected = try decode(bracketObject)
        let nodes = connected.playoffBracketNodes
        precondition(nodes.count == 11)
        precondition(nodes.filter { $0.destinationID != nil }.count == 10)
        let destinations = [0: 7, 1: 5, 2: 6, 3: 4, 4: 9, 5: 9, 6: 8, 7: 8, 8: 10, 9: 10]
        for (source, target) in destinations {
            precondition(nodes.first { $0.id == "event-\(source)" }?.destinationID == "event-\(target)")
        }
        precondition(nodes.filter { $0.round == 0 }.map(\.id) == ["event-2", "event-0", "event-1", "event-3"])
        precondition(nodes.filter { $0.round == 2 }.map(\.row) == [0.5, 2.5])
        precondition(nodes.last?.row == 1.5 && nodes.last?.destinationID == nil)
        // Missing, duplicate, other-season and wrong-round events do not invent links.
        bracketObject["games"] = connectedGames.filter { $0["id"] as? String != "event-7" }
        let missingTarget = try decode(bracketObject)
        precondition(missingTarget.playoffBracketNodes.first { $0.id == "event-0" }?.destinationID == nil)
        var duplicate = connectedGames[0]
        duplicate["id"] = "duplicate"
        bracketObject["games"] = connectedGames + [duplicate]
        let duplicates = try decode(bracketObject).playoffBracketNodes
        precondition(duplicates.count == 12)
        precondition(duplicates.filter { ["event-0", "duplicate"].contains($0.id) }.allSatisfy { $0.destinationID == nil })
        var unmapped = connectedGames[0]
        unmapped["startTime"] = "2027-12-18T20:00:00-05:00"
        bracketObject["games"] = [unmapped]
        let unknownPath = try decode(bracketObject)
        precondition(unknownPath.games[0].advancementPath == nil)
        unmapped["playoffSlot"] = "FR_8_9"
        bracketObject["games"] = [unmapped]
        let explicitPath = try decode(bracketObject)
        precondition(explicitPath.games[0].advancementPath?.slot == "FR_8_9")
        unmapped["playoffSlot"] = "QF_1"
        bracketObject["games"] = [unmapped]
        let wrongRound = try decode(bracketObject)
        precondition(wrongRound.games[0].advancementPath == nil)
        for link in [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s",
            "https://youtu.be/dQw4w9WgXcQ?si=shared",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/shorts/dQw4w9WgXcQ",
            "https://youtube.com/live/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        ] {
            let video = YouTubeVideo(link)!
            precondition(video.id == "dQw4w9WgXcQ")
            precondition(video.url.absoluteString == link)
            precondition(video.thumbnailURL.absoluteString == "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg")
        }
        for link in ["http://youtube.com/watch?v=dQw4w9WgXcQ", "https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ",
                     "https://youtube.com@evil.test/watch?v=dQw4w9WgXcQ", "https://user@youtube.com/watch?v=dQw4w9WgXcQ",
                     "https://youtube.com/watch?v=short", "https://youtu.be/dQw4w9WgXc!", "javascript:alert(1)",
                     "https://youtube.com/playlist?list=example", "https://youtu.be/dQw4w9WgXcQ/extra"] {
            precondition(YouTubeVideo(link) == nil)
        }
        var updateObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        updateObject["todaysUpdate"] = ["title": "Bowl briefing", "message": "The latest from MBCC.",
                                       "publishedDate": "2026-11-20", "youtubeURL": "https://youtu.be/dQw4w9WgXcQ"]
        let update = try decode(updateObject).todaysUpdate!
        precondition(update.title == "Bowl briefing" && update.video != nil)
        precondition(!update.dateLabel.isEmpty)
        let legacyUpdate = try decode(updateObject)
        precondition(legacyUpdate.updatePosts.count == 1) // Earlier single-post API.
        updateObject["updates"] = [
            ["title": "Newest post", "message": "First paragraph.\n\nSecond paragraph.",
             "publishedDate": "2026-11-20", "youtubeURL": "https://youtu.be/dQw4w9WgXcQ"],
            ["title": "Previous post", "message": "Earlier news", "publishedDate": "2026-11-19"],
        ]
        let posts = try decode(updateObject).updatePosts
        precondition(posts.map(\.title) == ["Newest post", "Previous post"])
        precondition(posts[0].message.contains("\n\n") && posts[1].video == nil)
        updateObject["updates"] = []
        let clearedUpdates = try decode(updateObject)
        precondition(clearedUpdates.updatePosts.isEmpty) // Explicitly cleared feed.
        precondition(snapshot.ranked(by: false).first!.overallScore >= snapshot.ranked(by: false).last!.overallScore)
        precondition(snapshot.ranked(by: true).first!.pointDifference >= snapshot.ranked(by: true).last!.pointDifference)

        // Trophy totals count unique outright wins, ignore ties, and retain non-winners.
        var trophyObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        trophyObject["players"] = ["Nicholas", "Joseph", "No wins"]
        trophyObject["careers"] = []
        func championship(_ season: String, _ player: String, _ award: String) -> [String: Any] {
            ["season": season, "player": player, "award": award, "correct": 1,
             "games": 1, "percentage": 1.0, "current": player != "Former winner"]
        }
        trophyObject["history"] = [
            championship("First", "Nicholas", "Co-Winner"),
            championship("First", "Joseph", "Co-Winner"),
            championship("Second", "Joseph", "Winner"),
            championship("Second", "Joseph", "Winner"),
            championship("Third", "Former winner", " Winner "),
        ]
        let trophies = try decode(trophyObject).championships
        precondition(trophies.map(\.player) == ["Former winner", "Joseph", "Nicholas", "No wins"])
        precondition(trophies[1].fullWins == 1 && trophies[1].sharedWins == 1 && trophies[1].trophyCount == 1)
        precondition(trophies[2].fullWins == 0 && trophies[2].sharedWins == 1 && trophies[2].trophyCount == 0)
        precondition(trophies[3].trophyCount == 0)
        precondition(trophies[1].halfTrophyCount == 0 && trophies[2].halfTrophyCount == 0)
        let sharedTrophies = try decode(trophyObject).championshipRecords(countSharedWins: true)
        precondition(sharedTrophies.map(\.player) == ["Joseph", "Former winner", "Nicholas", "No wins"])
        precondition(sharedTrophies[0].trophyCount == 1.5 && sharedTrophies[0].halfTrophyCount == 1)
        precondition(sharedTrophies[2].trophyCount == 0.5 && sharedTrophies[2].halfTrophyCount == 1)

        // A checked comparison can describe an ongoing game without finalizing it.
        var liveObject = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        var ongoing = (liveObject["games"] as! [[String: Any]])[5]
        ongoing["winner"] = NSNull()
        ongoing["homeScore"] = 0
        ongoing["awayScore"] = 7
        ongoing["pointDifference"] = 7
        ongoing["live"] = ["status": "live", "homeScore": 0, "awayScore": 7,
                           "source": "ESPN", "updatedAt": "2026-10-29T18:00:00.123Z"]
        ongoing["verification"] = "verified"
        ongoing["fieldVerification"] = [
            "name": ["status": "verified", "value": "Bowl", "originalValue": "Bowl", "source": "unlive_games",
                     "reason": "Matches", "updatedAt": "2026-10-29T18:00:00Z", "maxAgeSeconds": 172800],
            "homeScore": ["status": "verified", "value": "0", "originalValue": "0", "source": "scores",
                          "reason": "Matches", "updatedAt": "2026-10-29T18:00:00.123Z", "maxAgeSeconds": 300],
            "awayScore": ["status": "verified", "value": "7", "originalValue": "7", "source": "scores",
                          "reason": "Matches", "updatedAt": "2026-10-29T18:00:00.123Z", "maxAgeSeconds": 300],
            "pointDifference": ["status": "verified", "value": "7", "originalValue": "7", "source": "scores",
                          "reason": "Matches", "updatedAt": "2026-10-29T18:00:00.123Z", "maxAgeSeconds": 300],
            "homeTeam": ["status": "verified", "value": "Home", "originalValue": "Home", "source": "unlive_games",
                      "reason": "Matches", "updatedAt": "2026-10-29T18:00:00Z", "maxAgeSeconds": 172800],
            "awayTeam": ["status": "verified", "value": "Away", "originalValue": "Away", "source": "unlive_games",
                      "reason": "Matches", "updatedAt": "2026-10-29T18:00:00Z", "maxAgeSeconds": 172800],
            "startTime": ["status": "verified", "value": "Kickoff", "originalValue": "Kickoff", "source": "unlive_games",
                      "reason": "Matches", "updatedAt": "2026-10-29T18:00:00Z", "maxAgeSeconds": 172800],
        ]
        liveObject["games"] = [ongoing]
        let liveGame = try decode(liveObject).games[0]
        let checkedAt = ISO8601DateFormatter().date(from: "2026-10-29T18:01:00Z")!
        precondition(!liveGame.isFinal)
        precondition(liveGame.gameStatus == "LIVE")
        precondition(liveGame.displayedHomeScore == 0)
        precondition(liveGame.verificationStatus(at: checkedAt) == "verified")
        precondition(liveGame.verificationLabel(at: checkedAt) == "Scores match")
        precondition(liveGame.verificationStatus(at: checkedAt.addingTimeInterval(301)) == "unavailable")
        precondition(liveGame.fieldVerification!["homeScore"]!.currentStatus(at: checkedAt) == "verified")
        precondition(liveGame.fieldVerification!["awayScore"]!.currentStatus(at: checkedAt) == "verified")
        precondition(liveGame.fieldVerification!["homeScore"]!.currentStatus(at: checkedAt.addingTimeInterval(301)) == "unavailable")
        precondition(liveGame.verificationStatus(at: checkedAt.addingTimeInterval(301), forGame: true) == "verified")
        precondition(liveGame.verificationLabel(at: checkedAt, forGame: true) == "Game matches")
        precondition(liveGame.pointDifference == 7)
        var checks = ongoing["fieldVerification"] as! [String: [String: Any]]
        checks["pointDifference"]!["status"] = "mismatch"
        checks["pointDifference"]!["originalValue"] = "8"
        ongoing["fieldVerification"] = checks
        liveObject["games"] = [ongoing]
        let mismatch = try decode(liveObject).games[0]
        precondition(mismatch.verificationStatus(at: checkedAt) == "mismatch")
        precondition(mismatch.verificationStatus(at: checkedAt, forGame: true) == "verified")
        precondition(Set(BowlGame.checkedFields.map(\.key)) == Set(["name", "startTime", "homeTeam", "awayTeam", "homeScore", "awayScore", "pointDifference"]))
        var nameChecks = checks
        nameChecks["pointDifference"]!["status"] = "verified"
        nameChecks["name"]!["status"] = "mismatch"
        ongoing["fieldVerification"] = nameChecks
        liveObject["games"] = [ongoing]
        let nameMismatch = try decode(liveObject).games[0]
        precondition(nameMismatch.verificationStatus(at: checkedAt, forGame: true) == "mismatch")
        precondition(nameMismatch.verificationStatus(at: checkedAt) == "verified")
        nameChecks.removeValue(forKey: "name")
        ongoing["fieldVerification"] = nameChecks
        liveObject["games"] = [ongoing]
        let missingNameCheck = try decode(liveObject).games[0]
        precondition(missingNameCheck.verificationStatus(at: checkedAt, forGame: true) == "unavailable")
        // Confirmed finals no longer need polling or a freshness countdown.
        ongoing["live"] = ["status": "final", "homeScore": 0, "awayScore": 7,
                           "source": "ESPN", "updatedAt": "2026-10-29T18:00:00.123Z"]
        ongoing["winner"] = ongoing["awayTeam"]
        ongoing["fieldVerification"] = checks.mapValues { check -> [String: Any] in
            var confirmed = check
            confirmed["status"] = "verified"
            confirmed["maxAgeSeconds"] = NSNull()
            return confirmed
        }
        liveObject["games"] = [ongoing]
        let confirmed = try decode(liveObject).games[0]
        precondition(confirmed.isFinal)
        let nextMonth = checkedAt.addingTimeInterval(30 * 86400)
        precondition(confirmed.verificationStatus(at: nextMonth) == "verified")
        precondition(confirmed.verificationStatus(at: nextMonth, forGame: true) == "verified")
        // A fresh import shows two unchecked groups, with no fabricated scores.
        ongoing["live"] = ["status": "scheduled", "source": "ESPN", "updatedAt": NSNull(),
                           "homeScore": NSNull(), "awayScore": NSNull()]
        ongoing["homeScore"] = NSNull(); ongoing["awayScore"] = NSNull(); ongoing["winner"] = NSNull()
        ongoing["fieldVerification"] = checks.mapValues { check -> [String: Any] in
            var pending = check
            pending["status"] = "pending"
            pending["updatedAt"] = NSNull()
            return pending
        }
        liveObject["games"] = [ongoing]
        liveObject["gamesSource"] = "live_scores_and_games"
        let imported = try decode(liveObject)
        precondition(imported.hasLiveGameSource)
        precondition(imported.games[0].verificationLabel(at: checkedAt) == "Scores not verified")
        precondition(imported.games[0].verificationLabel(at: checkedAt, forGame: true) == "Game not verified")
        precondition(snapshot.games[0].verificationStatus(at: checkedAt) == "unavailable")

        // Distinct final-game picks: a trailing player can tie, so remains alive.
        var data = try JSONSerialization.jsonObject(with: original) as! [String: Any]
        data["players"] = ["Alice", "Bob"]
        data["standings"] = [
            ["player": "Alice", "correct": 0, "overallScore": 0, "pointDifference": 0],
            ["player": "Bob", "correct": 1, "overallScore": 1, "pointDifference": 7],
        ]
        var game = (data["games"] as! [[String: Any]])[5]
        game["homeTeam"] = "Home"; game["awayTeam"] = "Away"
        game["picks"] = ["Alice": "Home", "Bob": "Away"]
        data["games"] = [game]
        var subject = try decode(data)
        precondition(!subject.elimination(for: "Alice").eliminated)
        precondition(subject.elimination(for: "Alice").best == 1)

        // Shared pick gives the leader the same extra win: trailing player eliminated.
        game["picks"] = ["Alice": "Home", "Bob": "Home"]
        data["games"] = [game]
        subject = try decode(data)
        precondition(subject.elimination(for: "Alice").eliminated)

        // Impossible bracket picks cannot increase the player's best case.
        game["picks"] = ["Alice": "Eliminated team", "Bob": "Home"]
        data["games"] = [game]
        subject = try decode(data)
        precondition(subject.elimination(for: "Alice").best == 0)
        // Unset bracket slots still allow a potential pick.
        game["homeTeam"] = "TBD"
        data["games"] = [game]
        subject = try decode(data)
        precondition(subject.elimination(for: "Alice").best == 1)

        // The backend contract and bundled fixture must both decode in Swift.
        if CommandLine.arguments.count > 2 {
            let path = URL(fileURLWithPath: CommandLine.arguments[2])
            let adapted = try JSONDecoder().decode(Snapshot.self, from: Data(contentsOf: path))
            precondition(adapted.players == ["Alice", "Bob"])
            precondition(adapted.games[0].espnURL != nil)
            precondition(adapted.games[1].homeScore == nil)
        }
        if CommandLine.arguments.count > 3 {
            let path = URL(fileURLWithPath: CommandLine.arguments[3])
            let liveData = try Data(contentsOf: path)
            let live = try JSONDecoder().decode(Snapshot.self, from: liveData)
            precondition(live.isDemo == false)
            precondition(!live.players.isEmpty && !live.games.isEmpty && !live.history.isEmpty)
            precondition(Set(live.games.map(\.id)).count == live.games.count)
            precondition(live.games.allSatisfy { $0.date != .distantPast })
            precondition(Set(live.players) == Set(live.standings.map(\.player)))
            let raw = try JSONSerialization.jsonObject(with: liveData) as! [String: Any]
            precondition(live.history.count == (raw["history"] as! [[String: Any]]).count)
            for player in live.players {
                precondition(live.elimination(for: player).comparisons.count == live.players.count)
            }
            print("Live contract verified: \(live.players.count) players, \(live.games.count) games, \(live.history.count) history rows.")
        }
        print("Model checks passed: decoding, rankings, counts, elimination ties, shared picks and playoff slots.")
    }

    static func decode(_ object: [String: Any]) throws -> Snapshot {
        try JSONDecoder().decode(Snapshot.self, from: JSONSerialization.data(withJSONObject: object))
    }
}
