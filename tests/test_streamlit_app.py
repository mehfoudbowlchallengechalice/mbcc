"""Exercise real Streamlit screens without Google access or a running backend."""
import copy
import importlib.util
import io
import json
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from web_app import data, playoffs
from backend.groups import combine_snapshots
from test_web_models import playoff_fixture

AVAILABLE = importlib.util.find_spec("streamlit") is not None
if AVAILABLE:
    import streamlit as st
    from streamlit.testing.v1 import AppTest


@unittest.skipUnless(AVAILABLE, "Install requirements.txt to run Streamlit interaction checks")
class StreamlitModuleReloadTests(unittest.TestCase):
    def test_stale_playoff_module_is_reloaded_before_bracket_renders(self):
        st.cache_data.clear()
        try:
            playoffs.__dict__.pop("bracket_nodes", None)
            live = playoff_fixture(data.read_demo())
            live.update(isDemo=False, gamesSource="live_scores_and_games", group="default", keywordRouting=True)
            with patch("web_app.data.fetch_api", return_value=live):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
                self.assertEqual([error.message for error in app.exception], [])
                app.radio(key="primary_nav_value").set_value("Bracket").run()
                self.assertEqual([error.message for error in app.exception], [])
                markup = "\n".join(item.value for item in app.markdown)
                self.assertNotIn('aria-label="Playoff advancement paths"', markup)
                self.assertEqual(markup.count('aria-label="Playoff bracket by round"'), 1)
                self.assertEqual(markup.count('<article class="bracket-game" '), 11)
            self.assertTrue(callable(playoffs.bracket_nodes))
        finally:
            importlib.reload(playoffs)
            st.cache_data.clear()

    def test_incomplete_playoff_source_displays_recovery_steps_without_crashing(self):
        st.cache_data.clear()
        try:
            playoffs.__dict__.pop("bracket_nodes", None)
            with patch("importlib.reload", return_value=playoffs):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
            self.assertEqual([error.message for error in app.exception], [])
            self.assertIn("Publish app.py and web_app/playoffs.py from the same commit", app.error[0].value)
            self.assertFalse(app.text_input)
        finally:
            importlib.reload(playoffs)
            st.cache_data.clear()

    def test_failed_playoff_reload_displays_recovery_steps_without_crashing(self):
        st.cache_data.clear()
        try:
            playoffs.__dict__.pop("bracket_nodes", None)
            with patch("importlib.reload", side_effect=ImportError("Incomplete source update")):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
            self.assertEqual([error.message for error in app.exception], [])
            self.assertIn("Publish app.py and web_app/playoffs.py from the same commit", app.error[0].value)
            self.assertFalse(app.text_input)
        finally:
            importlib.reload(playoffs)
            st.cache_data.clear()

    def test_stale_championship_helper_is_reloaded_before_info_renders(self):
        st.cache_data.clear()
        try:
            live = data.read_demo()
            live.update(isDemo=False, gamesSource="live_scores_and_games", group="default", keywordRouting=True)
            # The earlier module still has all group helpers, but accepts no tie option.
            def legacy_championships(snapshot):
                return []
            data.championships = legacy_championships
            with patch("urllib.request.OpenerDirector.open", side_effect=lambda *args, **kwargs: io.BytesIO(json.dumps(live).encode())):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
                self.assertFalse(app.exception)
                app.radio(key="primary_nav_value").set_value("Info").run()
                self.assertEqual([error.message for error in app.exception], [])
                self.assertIn("The trophy cabinet", [heading.value for heading in app.subheader])
                self.assertIn("Ties aren't wins.", [caption.value for caption in app.caption])
        finally:
            importlib.reload(data)
            st.cache_data.clear()

    def test_stale_data_module_is_reloaded_before_settings_render(self):
        st.cache_data.clear()
        try:
            # Simulate a running app retaining the imported module from before
            # the group feature, while app.py and the files on disk are updated.
            for name in ("GROUP_LABELS", "KEYWORD_HEADER", "normalize_keyword"):
                data.__dict__.pop(name, None)
            live = data.read_demo()
            live.update(isDemo=False, gamesSource="live_scores_and_games", group="default", keywordRouting=True)
            with patch("urllib.request.OpenerDirector.open", side_effect=lambda *args, **kwargs: io.BytesIO(json.dumps(live).encode())):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.text_input(key="group_keyword").value, "")
                app.text_input(key="group_keyword").set_value("sub").run()
                self.assertFalse(app.exception)
                self.assertFalse(app.warning)
            self.assertIsInstance(data.GROUP_LABELS, dict)
            self.assertTrue(callable(data.normalize_keyword))
            self.assertEqual(data.KEYWORD_HEADER, "X-MBCC-Keyword")
        finally:
            importlib.reload(data)
            st.cache_data.clear()

    def test_missing_championship_update_displays_recovery_steps_before_rendering(self):
        st.cache_data.clear()
        try:
            data.championships = lambda snapshot: []
            with patch("importlib.reload", return_value=data):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertIn("Publish app.py and web_app/data.py from the same commit", app.error[0].value)
            self.assertFalse(app.text_input)
        finally:
            importlib.reload(data)
            st.cache_data.clear()

    def test_incomplete_source_update_displays_recovery_steps_without_crashing(self):
        st.cache_data.clear()
        try:
            data.__dict__.pop("GROUP_LABELS", None)
            with patch("importlib.reload", return_value=data), patch.dict(os.environ, {"MBCC_DEMO": "1"}):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertIn("Publish app.py and web_app/data.py from the same commit", app.error[0].value)
            self.assertFalse(app.text_input)
        finally:
            importlib.reload(data)
            st.cache_data.clear()


@unittest.skipUnless(AVAILABLE, "Install requirements.txt to run Streamlit interaction checks")
class StreamlitAppTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.environment = patch.dict(os.environ, {"MBCC_DEMO": "1"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.snapshot = data.read_demo()
        self.snapshot.update(isDemo=False, gamesSource="live_scores_and_games")
        self.snapshot["updates"] = [
            {"title": "Latest briefing", "publishedDate": "2026-11-19", "message": "First paragraph.\n\nSecond paragraph.", "youtubeURL": "https://youtu.be/dQw4w9WgXcQ"},
            {"title": "Previous briefing", "publishedDate": "2026-11-18", "message": "Earlier news", "youtubeURL": "https://youtu.be/abcdefghijk"},
        ]
        self.demo_patch = patch("web_app.data.fetch_api", return_value=self.snapshot)
        self.demo_patch.start()
        self.addCleanup(self.demo_patch.stop)
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
        self.assert_clean()

    def assert_clean(self):
        self.assertEqual([error.message for error in self.app.exception], [])

    def refresh(self):
        st.cache_data.clear()
        return self.app.run()

    def page(self, name):
        self.app.radio(key="primary_nav_value").set_value(name).run()
        self.assert_clean()

    def text(self):
        return "\n".join(element.value for element in self.app.markdown)

    def playoff_users(self):
        return self.app.dataframe[0].value.iloc[:, 0].tolist() if self.app.dataframe else []

    def test_game_team_colors_use_minority_and_unpicked_opponents(self):
        game = self.snapshot["games"][0]
        game.update(homeTeam="Majority", awayTeam="Minority", upset=True, unanimous=False,
                    picks=dict(zip(self.snapshot["players"][:3], ["Majority", "Majority", "Minority"])))
        self.refresh()
        self.app.radio(key="game_filter").set_value("All").run()
        self.assertIn('<span class="team-name team-upset">Minority', self.text())
        self.assertNotIn('<span class="team-name team-upset">Majority', self.text())
        game.update(upset=False, unanimous=True, picks={name: "Majority" for name in self.snapshot["players"]})
        self.refresh()
        self.assert_clean()
        self.assertIn('<span class="team-name team-unpicked">Minority', self.text())
        self.assertNotIn('<span class="team-name team-unpicked">Majority', self.text())

    def test_live_game_cards_mark_playoff_rounds_without_marking_regular_bowls(self):
        self.snapshot["games"] = playoff_fixture(self.snapshot)["games"]
        self.refresh()
        self.app.radio(key="game_filter").set_value("All").run()
        self.assert_clean()
        cards = [item.value for item in self.app.markdown if 'class="game-heading"' in item.value]
        playoff_cards = [markup for markup in cards if "College Football Playoff" in markup]
        regular_cards = [markup for markup in cards if "College Football Playoff" not in markup]
        self.assertEqual(len(playoff_cards), 11)
        self.assertTrue(regular_cards)
        self.assertTrue(all('class="playoff-badge"' in markup and "🏆" in markup for markup in playoff_cards))
        self.assertTrue(all('class="playoff-badge"' not in markup for markup in regular_cards))
        for title in playoffs.PLAYOFF_ROUNDS:
            self.assertIn("Playoff · " + title, self.text())

    def test_player_filters_preserve_selections_without_duplicate_state_warnings(self):
        for key in ("season_players", "game_players"):
            with self.subTest(key=key), patch("streamlit.elements.lib.policies._shown_default_value_warning", False):
                if key == "season_players":
                    self.page("Season")
                else:
                    self.page("Live")
                    game = data.filtered_games(self.snapshot["games"], "All")[0]
                    self.app.button(key="game_" + game["id"]).click().run()
                self.assert_clean()
                self.assertEqual(self.app.multiselect(key=key).value, self.snapshot["players"])
                selected = self.snapshot["players"][:1]
                self.app.multiselect(key=key).set_value(selected).run()
                self.assert_clean()
                self.assertEqual(self.app.multiselect(key=key).value, selected)
                self.assertFalse(any("default value" in item.value for item in self.app.warning))
                self.app.multiselect(key=key).set_value([]).run()
                self.app.run()
                self.assert_clean()
                self.assertEqual(self.app.multiselect(key=key).value, [])
                self.assertFalse(any("default value" in item.value for item in self.app.warning))

    def test_keyword_is_masked_and_hints_do_not_list_accepted_values(self):
        from streamlit.proto.TextInput_pb2 import TextInput
        field = self.app.text_input(key="group_keyword")
        self.assertEqual(field.proto.type, TextInput.PASSWORD)
        self.assertEqual(field.proto.placeholder, "Enter keyword")
        self.assertFalse(field.proto.help)
        for item in self.app.caption:
            self.assertNotIn("default+sub", item.value)
            self.assertNotIn("Blank / default", item.value)
        field.set_value("incorrect-private-value").run()
        self.assert_clean()
        self.assertFalse(self.app.warning)
        self.assertEqual(self.app.session_state["source_identity"][-1], data.keyword_identity("incorrect-private-value"))

    def test_eastern_time_is_fixed_even_with_an_old_saved_selection(self):
        self.app.session_state["time_zone"] = "America/Los_Angeles"
        self.app.run()
        self.assert_clean()
        self.assertFalse(any(field.label == "Kickoff time zone" for field in self.app.selectbox))
        self.assertTrue(any("All dates and times use Eastern Time (ET)." in item.value for item in self.app.caption))
        self.assertIn(data.kickoff_label(self.snapshot["games"][0]), self.text())
        expected = data.parse_time(self.snapshot["updatedAt"]).astimezone(data.EASTERN).strftime("%b %d, %Y · %I:%M %p %Z")
        self.assertTrue(any(item.value == "Updated " + expected for item in self.app.caption))

    def test_group_indicators_are_hidden_on_every_screen(self):
        for group in ("default", "sub", "default+sub"):
            self.snapshot["group"] = group
            st.cache_data.clear()
            for page in ("Live", "Standings", "Bracket", "Season", "History", "Info"):
                self.page(page)
                visible = self.text() + "\n" + "\n".join(item.value for kind in (self.app.caption, self.app.info, self.app.warning) for item in kind)
                self.assertNotRegex(visible.lower(), r"main[- ]group|subgroup|\[main\]|\[sub\]")

    def test_personal_player_is_emphasized_in_lists_tables_and_charts(self):
        self.snapshot["viewerPlayer"] = "Christopher"
        self.snapshot["playoffStandings"] = [
            {"player": "Christopher", "correctPlayoff": 4, "correctUnknownPlayoff": 1},
            {"player": "Nicholas", "correctPlayoff": 5, "correctUnknownPlayoff": 2},
        ]
        st.cache_data.clear()
        for page in ("Standings", "History", "Info"):
            self.page(page)
            if page == "History":
                self.app.toggle(key="history_more").set_value(True).run()
            self.assertIn('class="player-name selected-player">Christopher</span>', self.text())
            self.assertIn('class="player-name other-player">Nicholas</span>', self.text())
        self.page("Season")
        charts = self.app.get("arrow_vega_lite_chart")
        progress = json.loads(charts[1].proto.spec)
        widths = progress["encoding"]["strokeWidth"]
        self.assertEqual(widths["condition"]["value"], 4)
        self.assertIn("Christopher", widths["condition"]["test"])
        self.assertLess(widths["value"], widths["condition"]["value"])
        self.page("Bracket")
        styles = self.app.dataframe[0].proto.styler.styles
        self.assertIn("font-weight: bold", styles)
        self.assertEqual(set(self.playoff_users()), {"Christopher", "Nicholas"})
        self.assertNotIn("incorrect-private-value", self.text())

    def test_navigation_scores_charts_filters_history_and_trophy_cabinet(self):
        self.assertIn("Latest briefing", [heading.value for heading in self.app.subheader])
        self.assertFalse(self.app.info)
        self.page("Standings")
        self.assertTrue(any("Correct picks are the official score" in item.value for item in self.app.caption))
        self.app.radio(key="standings_metric").set_value("Point difference").run()
        self.assert_clean()
        self.page("Season")
        self.assertTrue(self.app.get("arrow_vega_lite_chart"))
        self.app.radio(key="progress_metric").set_value("Point chaos").run()
        self.app.multiselect(key="season_players").set_value([]).run()
        self.assert_clean()
        self.assertTrue(any("Choose players" in item.value for item in self.app.info))
        self.page("History")
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.app.toggle(key="history_more").set_value(True).run()
        self.assert_clean()
        self.assertIn("Player career breakdown", [heading.value for heading in self.app.subheader])
        self.page("Info")
        self.assertIn("The trophy cabinet", [heading.value for heading in self.app.subheader])
        self.assertIn("Ties aren't wins.", [caption.value for caption in self.app.caption])

    def test_blog_archive_and_game_detail_navigation(self):
        self.app.button(key="all_updates").click().run()
        self.assert_clean()
        headings = [heading.value for heading in self.app.subheader]
        self.assertIn("Previous briefing", headings)
        self.assertIn("Previous updates", headings)
        self.assertIn('target="_blank"', self.text())
        self.app.button(key="back_updates").click().run()
        self.assert_clean()
        game = data.filtered_games(self.snapshot["games"], "All")[0]
        self.app.button(key="game_" + game["id"]).click().run()
        self.assert_clean()
        self.assertIn("Everyone’s picks", [heading.value for heading in self.app.subheader])
        self.assertEqual(len(self.app.multiselect(key="game_players").value), len(self.snapshot["players"]))
        self.page("Standings")
        self.assertEqual(self.app.title[0].value, "Standings")

    def test_bracket_results_player_picks_and_return_from_game_details(self):
        self.page("Bracket")
        self.assertTrue(any("isn’t available yet" in item.value for item in self.app.info))
        self.assertNotIn('class="bracket-scroll"', self.text())
        self.snapshot.update(playoff_fixture(self.snapshot))
        st.cache_data.clear()
        self.app.run()
        self.assert_clean()
        text = self.text()
        for title in playoffs.PLAYOFF_ROUNDS:
            self.assertIn(title, text)
        self.assertEqual(text.count('class="bracket-scroll"'), 1)
        self.assertNotIn('aria-label="Playoff advancement paths"', text)
        self.assertEqual(text.count('<article class="bracket-game" '), 11)
        self.assertEqual(text.count("<path data-from="), 10)
        self.assertIn("Winner → College Football Playoff Quarterfinal at the Peach Bowl", text)
        self.assertIn("<strong>0</strong>", text)
        self.assertIn("TBD", text)
        self.assertNotIn("National champion:", text)
        self.app.selectbox(key="bracket_player").set_value("Christopher").run()
        self.assert_clean()
        self.assertIn("✓ Correct", self.text())
        self.assertEqual(self.text().count("<path data-from="), 10)
        self.app.selectbox(key="bracket_player").set_value("Elise").run()
        self.assertIn("✕ Incorrect", self.text())
        self.app.selectbox(key="bracket_player").set_value("Emma").run()
        self.assertIn("No pick", self.text())
        self.app.button(key="bracket_details").click().run()
        self.assert_clean()
        self.assertEqual(self.app.title[0].value, "Game details")
        self.assertEqual(self.app.button(key="back_game").label, "← Back to Bracket")
        self.app.button(key="back_game").click().run()
        self.assert_clean()
        self.assertEqual(self.app.title[0].value, "Bracket")
        self.assertEqual(self.app.selectbox(key="bracket_player").value, "Emma")

    def test_all_time_playoff_table_works_without_current_bracket_and_keeps_all_users(self):
        self.snapshot["playoffStandings"] = [
            {"player": "Former <player>", "correctPlayoff": 12, "correctUnknownPlayoff": 4},
            {"player": "Christopher", "correctPlayoff": 17, "correctUnknownPlayoff": 0},
            {"player": "Elise", "correctPlayoff": None, "correctUnknownPlayoff": 2},
        ]
        st.cache_data.clear()
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.page("Bracket")
        self.assertIn("All-time playoff standings", [item.value for item in self.app.subheader])
        table = self.app.dataframe[0].value
        self.assertEqual(table.iloc[:, 0].tolist(), ["Christopher", "Former <player>", "Elise"])
        self.assertEqual(table.iloc[0, 2], 0)
        self.assertTrue(table.iloc[:, 1].isna().iloc[2])
        self.assertEqual(table.iloc[:, 1].dtype.name, "Int64")
        self.snapshot.update(playoff_fixture(self.snapshot))
        st.cache_data.clear()
        self.app.run()
        self.app.selectbox(key="bracket_player").set_value("Christopher").run()
        self.assert_clean()
        self.assertIn("Former <player>", self.playoff_users())

    def test_sidebar_current_player_filter_applies_across_tabs_and_details(self):
        self.snapshot.update(playoff_fixture(self.snapshot))
        for row in self.snapshot["history"]:
            if row["player"] == "Christopher":
                row["current"] = False
        for row in self.snapshot["careers"]:
            if row["player"] == "Christopher":
                row["active"] = False
        self.snapshot["standings"][0].update(player="Christopher", correct=999, overallScore=999)
        self.snapshot["playoffStandings"] = [
            {"player": name, "correctPlayoff": 12, "correctUnknownPlayoff": 4}
            for name in ("Christopher", "Elise", "Former")
        ]
        st.cache_data.clear()
        self.app.run()
        self.assertNotIn("Christopher", self.text())  # Live leader
        self.assertTrue(self.app.sidebar.toggle(key="current_players_only").value)
        self.page("Standings")
        self.assertNotIn("Christopher", self.text())
        self.page("Bracket")
        self.assertNotIn("Christopher", self.app.selectbox(key="bracket_player").options)
        self.assertNotIn("Former", self.playoff_users())
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.assertIn("Former", self.playoff_users())
        self.app.selectbox(key="bracket_player").set_value("Christopher").run()
        self.app.sidebar.toggle(key="current_players_only").set_value(True).run()
        self.assert_clean()
        self.assertEqual(self.app.selectbox(key="bracket_player").value, "")
        self.app.button(key="bracket_details").click().run()
        self.assertNotIn("Christopher", self.app.multiselect(key="game_players").options)
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.assertIn("Christopher", self.app.multiselect(key="game_players").options)
        self.page("Season")
        self.app.selectbox(key="elimination_player").set_value("Christopher").run()
        self.app.sidebar.toggle(key="current_players_only").set_value(True).run()
        self.assert_clean()
        self.assertNotIn("Christopher", self.app.multiselect(key="season_players").value)
        self.assertNotIn("Christopher", self.app.selectbox(key="elimination_player").options)
        self.assertNotIn("Christopher", self.text())
        self.page("History")
        self.assertNotIn("Include former players", [item.label for item in self.app.toggle])
        self.assertNotIn("Christopher", self.app.selectbox(key="history_player").options)
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.app.selectbox(key="history_player").set_value("Christopher").run()
        self.app.sidebar.toggle(key="current_players_only").set_value(True).run()
        self.assert_clean()
        self.assertEqual(self.app.selectbox(key="history_player").value, "All Players")
        self.assertNotIn("Christopher", self.text())
        self.page("Info")
        self.assertNotIn("Christopher", self.text())
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.assertIn("Christopher", self.text())
        self.page("Standings")
        self.assertIn("Christopher", self.text())
        self.page("Live")
        self.assertIn("Christopher", self.text())

    def test_empty_playoff_table_distinguishes_filtered_users_from_missing_backend_data(self):
        self.snapshot["playoffStandings"] = [{"player": "Former", "correctPlayoff": 12, "correctUnknownPlayoff": 4}]
        st.cache_data.clear()
        self.page("Bracket")
        self.assertTrue(any("Loaded 1 historical users" in item.value for item in self.app.info))
        self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
        self.assert_clean()
        self.assertIn("Former", self.playoff_users())
        old = copy.deepcopy(self.snapshot)
        old.pop("playoffStandings")
        old.update(isDemo=False, gamesSource="live_scores_and_games")
        with patch("web_app.data.fetch_api", return_value=old):
            self.refresh()
        self.assert_clean()
        self.assertTrue(any("backend has not supplied playoff history" in item.value for item in self.app.info))

    def test_failed_live_connection_never_uses_demo_and_switching_clears_saved_data(self):
        with patch("web_app.data.fetch_api", side_effect=OSError("private upstream error")):
            self.app.text_input(key="group_keyword").set_value("different-entry").run()
        self.assert_clean()
        self.assertIn("Connect to MBCC", [heading.value for heading in self.app.subheader])
        self.assertFalse(self.app.info)
        self.assertNotIn("private upstream", " ".join(item.value for item in self.app.warning))

    def test_group_keyword_switches_rosters_and_combines_every_screen(self):
        main = copy.deepcopy(self.snapshot)
        main.update(isDemo=False, gamesSource="live_scores_and_games", group="default")
        sub = copy.deepcopy(main)
        sub["group"] = "sub"
        sub["standings"][0]["correct"] = 0
        combined = combine_snapshots(main, sub)
        def response(endpoint, keyword=""):
            return {"FixtureSub42": sub, "FixtureBoth42": combined}.get(keyword, main)
        with patch("web_app.data.fetch_api", side_effect=response) as api:
            self.refresh()
            self.page("Season")
            self.app.multiselect(key="season_players").set_value([main["players"][0]]).run()
            self.app.text_input(key="group_keyword").set_value(" FixtureSub42 ").run()
            self.assert_clean()
            self.assertEqual(self.app.session_state["last_snapshot"]["group"], "sub")
            self.assertEqual(self.app.multiselect(key="season_players").value, sub["players"])
            self.app.text_input(key="group_keyword").set_value("FixtureBoth42").run()
            self.assert_clean()
            self.assertEqual(len(self.app.multiselect(key="season_players").options), 2 * len(main["players"]))
            self.assertEqual(self.app.multiselect(key="season_players").options.count("Christopher"), 2)
            self.assertIn("Christopher [Main]", self.app.multiselect(key="season_players").value)
            self.assertIn("Christopher [Sub]", self.app.multiselect(key="season_players").value)
            for page in ("Standings", "Bracket", "History", "Info", "Live"):
                self.page(page)
                self.assertNotIn("[Main]", self.text())
                self.assertNotIn("[Sub]", self.text())
            self.assertEqual(self.app.session_state["last_snapshot"]["group"], "default+sub")
            self.app.text_input(key="group_keyword").set_value("misspelled-private-keyword").run()
            self.assert_clean()
            self.assertFalse(self.app.warning)
            self.assertEqual(self.app.session_state["last_snapshot"]["group"], "default")
            self.app.text_input(key="group_keyword").set_value("").run()
            self.assert_clean()
            self.assertEqual(self.app.session_state["last_snapshot"]["group"], "default")
            self.assertEqual(api.call_count, 4)

    def test_arbitrary_keywords_are_sent_to_the_api_without_local_resolution(self):
        for keyword in ("arbitrary-private-entry", "sub", ""):
            self.app.text_input(key="group_keyword").set_value(keyword).run()
            self.assert_clean()
            self.assertFalse(self.app.warning)
            self.assertIn("The games", [heading.value for heading in self.app.subheader])

    def test_personal_schedule_styles_picks_and_keeps_every_player_visible(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot.update(group="default", keywordRouting=True, viewerPlayer="Christopher")
        viewer = "Christopher"
        snapshot["games"][0].update(winner="Home", homeTeam="Home", awayTeam="Away", live=None,
                                    picks={name: "Home" if name == viewer else "Away" for name in snapshot["players"]})
        snapshot["games"][1].update(winner="Home", homeTeam="Home", awayTeam="Away", live=None,
                                    picks={name: "Away" for name in snapshot["players"]})
        snapshot["games"][2].update(winner=None, homeTeam="Home", awayTeam="Away", live=None,
                                    picks={name: "Home" for name in snapshot["players"]})
        for game in snapshot["games"][:2]:
            game["fieldVerification"] = {key: {"status": "verified", "updatedAt": datetime.now(timezone.utc).isoformat(),
                                               "maxAgeSeconds": None}
                                         for key in ("homeScore", "awayScore", "pointDifference")}
        with patch("web_app.data.fetch_api", return_value=snapshot):
            self.refresh()
            self.app.text_input(key="group_keyword").set_value("fixture-personal-code").run()
            self.app.radio(key="game_filter").set_value("All").run()
        self.assert_clean()
        self.assertIn("viewer-pick pick-correct", self.text())
        self.assertIn("viewer-pick pick-incorrect", self.text())
        self.assertIn("viewer-pick pick-pending", self.text())
        self.assertIn('personalized-game card-won', self.text())
        self.assertIn('personalized-game card-lost', self.text())
        self.assertIn('✓ Won', self.text())
        self.assertIn('✕ Lost', self.text())
        self.page("Standings")
        self.assertIn("Christopher", self.text())
        self.assertIn("Elise", self.text())
        self.assertEqual(len(self.app.session_state["last_snapshot"]["players"]), len(snapshot["players"]))

    def test_backend_keyword_routing_failure_does_not_show_saved_main_results(self):
        old = copy.deepcopy(self.snapshot)
        old.update(isDemo=False, gamesSource="live_scores_and_games")
        with patch("web_app.data.fetch_api", return_value=old):
            self.refresh()
        with patch("web_app.data.fetch_api", side_effect=data.SnapshotError("Update the MBCC backend to recognize private group keywords.")):
            self.app.text_input(key="group_keyword").set_value("FixtureSub42").run()
        self.assert_clean()
        self.assertIn("private group keywords", self.app.warning[0].value)
        self.assertIn("Connect to MBCC", [heading.value for heading in self.app.subheader])

    def test_combined_playoff_table_keeps_available_group_with_missing_subgroup_totals(self):
        main = copy.deepcopy(self.snapshot)
        main.update(isDemo=False, gamesSource="live_scores_and_games", group="default")
        sub = copy.deepcopy(main)
        main["playoffStandings"] = [{"player": "Christopher", "correctPlayoff": 4, "correctUnknownPlayoff": 0}]
        sub["playoffStandings"] = None
        combined = combine_snapshots(main, sub)
        with patch("web_app.data.fetch_api", side_effect=lambda endpoint, keyword="": combined if keyword else main):
            self.refresh()
            self.app.text_input(key="group_keyword").set_value("default+sub").run()
            self.page("Bracket")
        self.assertFalse(self.app.warning)
        self.assertFalse(any("Main-group" in caption.value for caption in self.app.caption))
        self.assertEqual(self.playoff_users(), ["Christopher"])

    def test_subgroup_playoff_history_is_not_expected_even_from_an_older_backend(self):
        sub = copy.deepcopy(self.snapshot)
        sub.update(isDemo=False, gamesSource="live_scores_and_games", group="sub")
        sub["playoffStandings"] = None
        sub["playoffStandingsError"] = "Old backend could not load history"
        with patch("web_app.data.fetch_api", return_value=sub):
            self.app.text_input(key="group_keyword").set_value("sub").run()
            self.refresh()
            self.page("Bracket")
        self.assertFalse(self.app.warning)
        self.assertFalse(self.app.dataframe)
        self.assertTrue(any("not tracked for these results" in item.value for item in self.app.info))

    def test_combined_older_backend_subgroup_history_warning_is_suppressed(self):
        main = copy.deepcopy(self.snapshot)
        main.update(isDemo=False, gamesSource="live_scores_and_games", group="default")
        main["playoffStandings"] = [{"player": "Christopher", "correctPlayoff": 4, "correctUnknownPlayoff": 0}]
        combined = combine_snapshots(main, copy.deepcopy(main))
        combined["playoffStandingsError"] = "All-time playoff standings unavailable for: Subgroup."
        with patch("web_app.data.fetch_api", side_effect=lambda endpoint, keyword="": combined if keyword else main):
            self.refresh()
            self.app.text_input(key="group_keyword").set_value("default+sub").run()
            self.page("Bracket")
        self.assertFalse(self.app.warning)
        self.assertEqual(self.playoff_users(), ["Christopher"])

    def test_failed_refresh_retains_the_same_connection_and_recomputes_verification(self):
        fresh = copy.deepcopy(self.snapshot)
        fresh["isDemo"] = False
        fresh["gamesSource"] = "live_scores_and_games"
        with patch("web_app.data.fetch_api", return_value=fresh):
            self.refresh()
        self.assert_clean()
        st.cache_data.clear()
        with patch("web_app.data.fetch_api", side_effect=OSError("network unavailable")):
            self.app.run()
        self.assert_clean()
        self.assertIn("last saved results", self.app.warning[0].value)
        self.assertIn("The games", [heading.value for heading in self.app.subheader])

    def test_api_supplies_blog_history_and_playoff_standings(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot.update(isDemo=False, gamesSource="live_scores_and_games")
        snapshot["playoffStandings"] = [
            {"player": "Christopher", "correctPlayoff": 23, "correctUnknownPlayoff": 9},
            {"player": "Former", "correctPlayoff": 12, "correctUnknownPlayoff": 0},
        ]
        with patch("web_app.data.fetch_api", return_value=snapshot) as api, \
                patch("streamlit.connection") as sheets:
            self.refresh()
            self.assert_clean()
            self.assertFalse(self.app.warning)
            self.assertIn("Latest briefing", [heading.value for heading in self.app.subheader])
            self.assertFalse(any(field.label == "Data source" for field in self.app.radio))
            self.app.sidebar.toggle(key="current_players_only").set_value(False).run()
            self.page("Bracket")
            table = self.app.dataframe[0].value
            self.assertEqual(table.iloc[:, 0].tolist(), ["Christopher", "Former"])
            self.assertEqual(table.iloc[:, 1].tolist(), [23, 12])
            self.assertEqual(table.iloc[:, 2].tolist(), [9, 0])
            for name in ("Standings", "Season", "History", "Info"):
                self.page(name)
            api.assert_called_once_with(data.DEFAULT_ENDPOINT)
            sheets.assert_not_called()

    def test_default_and_legacy_sheets_settings_use_api_with_existing_credentials(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot.update(isDemo=False, gamesSource="live_scores_and_games")
        for legacy in (False, True):
            with self.subTest(legacy=legacy), \
                    patch.dict(os.environ, {"MBCC_DEMO": "0"}), \
                    patch("web_app.data.fetch_api", return_value=snapshot) as api, \
                    patch("streamlit.connection") as sheets:
                st.cache_data.clear()
                os.environ.pop("MBCC_DATA_SOURCE", None)
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
                app.secrets["connections"] = {"gsheets": {"spreadsheet": "unused"}}
                if legacy:
                    app.secrets["mbcc"] = {"data_source": "sheets"}
                app.run()
                self.assertFalse(app.exception)
                self.assertFalse(any(field.label == "Data source" for field in app.radio))
                self.assertFalse(app.info)
                api.assert_called_once_with(data.DEFAULT_ENDPOINT)
                sheets.assert_not_called()

    def test_saved_google_sheets_selection_migrates_to_api(self):
        st.cache_data.clear()
        snapshot = copy.deepcopy(self.snapshot)
        snapshot.update(isDemo=False, gamesSource="live_scores_and_games")
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
        app.session_state["data_source"] = "Google Sheets"
        with patch("web_app.data.fetch_api", return_value=snapshot) as api, \
                patch("streamlit.connection") as sheets:
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(any(field.label == "Data source" for field in app.radio))
            self.assertFalse(app.warning)
            api.assert_called_once_with(data.DEFAULT_ENDPOINT)
            sheets.assert_not_called()

    def test_connection_controls_are_hidden_and_legacy_demo_settings_are_ignored(self):
        st.cache_data.clear()
        with patch.dict(os.environ, {"MBCC_DEMO": "1", "MBCC_DATA_SOURCE": "demo", "MBCC_ENDPOINT": "https://old.example/api/snapshot"}), \
                patch("web_app.data.fetch_api", return_value=self.snapshot) as api, \
                patch("web_app.data.read_demo") as demo:
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
            app.session_state["data_source"] = "Demo"
            app.session_state["snapshot_url"] = "https://saved.example/api/snapshot"
            app.secrets["mbcc"] = {"data_source": "demo", "endpoint": "https://secret-setting.example/api/snapshot"}
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual([field.label for field in app.text_input], ["Keyword"])
            self.assertFalse(any(field.label == "Data source" for field in app.radio))
            api.assert_called_once_with(data.DEFAULT_ENDPOINT)
            demo.assert_not_called()

    def test_demo_payloads_and_saved_demo_results_are_never_displayed(self):
        sample = copy.deepcopy(self.snapshot)
        sample["isDemo"] = True
        self.app.session_state["last_snapshot"] = sample
        st.cache_data.clear()
        with patch("web_app.data.fetch_api", return_value=sample):
            self.app.run()
        self.assert_clean()
        self.assertIn("Connect to MBCC", [heading.value for heading in self.app.subheader])
        self.assertNotIn("The games", [heading.value for heading in self.app.subheader])
        self.assertNotIn("DEMO", self.text())
