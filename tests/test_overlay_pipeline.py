import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlsplit
from unittest.mock import MagicMock, mock_open, patch

from datatypes import DiveListRecord, DiveMessage, DivePhase, EventType, ListTarget, RankingEntry, RankingStatus
from diverecorder_adapter import adapt_dive, adapt_rankings

sys.modules.setdefault("obspython", MagicMock())

from obs_utils import compact_award
import overlay_controller
import overlay_data
import rankings
import state_controls
import diving_overlays
import obs_utils
from enums import AwardsCommonGrp, CountdownSrc, DiveInfoGrp, EventInfoGrp, RankingsSrc, StartListSrc, TVBannerGrp


def make_message(**values):
    fields = {name: "" for name in DiveMessage.__dataclass_fields__}
    fields.update(
        packet_id="REFEREE", event_ab="a", long_event_name="Test event",
        meet_title="Test meet", number_of_judges="5", synchro_event="False",
        d1_full_name_team="First Diver SSC", d1_first_name="First",
        d1_family_name="Diver", d1_team_code="SSC", start_no="2",
        round="1", rounds_in_event="5", divers_in_event="3",
    )
    fields.update(values)
    return DiveMessage(**fields)


class EventCountdownTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 16, 12, tzinfo=timezone(timedelta(hours=2)))
        self.start = self.now + timedelta(hours=2)
        self.url = ("https://wyomingjarbo.com/countdown/index.html?"
                    "display=compact&units=full&showonend=zero&fontscale=1.3"
                    "&date=2026-11-16T22%3A20%3A00")

    def update(self, url, start=None):
        settings = {"url": url}
        with patch.object(obs_utils, "datetime", wraps=datetime) as clock, \
             patch.multiple(
                 obs_utils.obs,
                 obs_get_source_by_name=MagicMock(return_value="source"),
                 obs_source_get_settings=MagicMock(return_value=settings),
                 obs_data_get_string=MagicMock(side_effect=lambda data, key: data[key]),
                 obs_data_set_string=MagicMock(side_effect=lambda data, key, value: data.update({key: value})),
                 obs_source_update=MagicMock(),
                 obs_data_release=MagicMock(),
                 obs_source_release=MagicMock(),
             ):
            clock.now.return_value = self.now
            obs_utils.update_event_countdown(start or self.start)
            calls = obs_utils.obs.obs_source_update.call_count
            obs_utils.obs.obs_data_release.assert_called_once_with(settings)
            obs_utils.obs.obs_source_release.assert_called_once_with("source")
        return settings["url"], calls

    def test_replaces_all_date_parameters_and_preserves_display_options(self):
        for url in (self.url + "&date=old#timer", self.url.split("&date=")[0] + "#timer"):
            with self.subTest(url=url):
                updated, calls = self.update(url)
                self.assertEqual(calls, 1)
                parts = urlsplit(updated)
                params = parse_qsl(parts.query)
                dates = [value for key, value in params if key == "date"]
                self.assertEqual(len(dates), 1)
                self.assertEqual(datetime.fromisoformat(dates[0]), self.start)
                self.assertEqual(params[:-1], [("display", "compact"), ("units", "full"),
                                              ("showonend", "zero"), ("fontscale", "1.3")])
                self.assertEqual((parts.path, parts.fragment), ("/countdown/index.html", "timer"))

    def test_equivalent_datetime_does_not_reload_browser(self):
        local_start = self.start.astimezone().replace(tzinfo=None).isoformat()
        for date in (local_start, self.start.astimezone(timezone.utc).isoformat()):
            with self.subTest(date=date):
                url = self.url.split("&date=")[0] + "&date=" + date.replace("+", "%2B")
                self.assertEqual(self.update(url), (url, 0))

    def test_only_future_times_on_local_today_are_applied(self):
        local_now = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
        with patch.object(obs_utils, "datetime", wraps=datetime) as clock, \
             patch.object(obs_utils.obs, "obs_get_source_by_name") as lookup:
            clock.now.return_value = local_now
            for start in (local_now, local_now - timedelta(seconds=1),
                          local_now - timedelta(days=1), local_now + timedelta(days=1)):
                obs_utils.update_event_countdown(start)
            lookup.assert_not_called()

    def test_skipped_countdown_logs_reason_and_local_time_only_in_debug_mode(self):
        local_now = self.now.astimezone()
        cases = (
            (local_now - timedelta(days=1), self.url, "start is not today"),
            (local_now + timedelta(days=1), self.url, "start is not today"),
            (local_now - timedelta(seconds=1), self.url, "start is not in the future"),
            (local_now, self.url, "start is not in the future"),
            (self.start, self.url.split("&date=")[0] + "&" +
             "date=" + self.start.isoformat().replace("+", "%2B"), "target already matches"),
        )
        for enabled in (False, True):
            for start, url, reason in cases:
                with self.subTest(debug=enabled, reason=reason, start=start), \
                     patch.object(obs_utils, "datetime", wraps=datetime) as clock, \
                     patch.object(obs_utils.obs, "script_log") as log, \
                     patch.object(obs_utils.obs, "obs_get_source_by_name", return_value="source"), \
                     patch.object(obs_utils.obs, "obs_source_get_settings", return_value={"url": url}), \
                     patch.object(obs_utils.obs, "obs_data_get_string", side_effect=lambda data, key: data[key]), \
                     patch.object(obs_utils.obs, "obs_source_update") as update:
                    clock.now.return_value = self.now
                    obs_utils.update_event_countdown(start, debug_enabled=enabled)
                    update.assert_not_called()
                    if enabled:
                        log.assert_called_once()
                        level, message = log.call_args.args
                        self.assertEqual(level, obs_utils.obs.LOG_INFO)
                        self.assertIn(reason, message)
                        self.assertIn(f"start={start.astimezone().isoformat()}", message)
                        if reason != "target already matches":
                            self.assertIn(f"now={local_now.isoformat()}", message)
                    else:
                        log.assert_not_called()

    def test_timer_applies_countdown_on_obs_thread(self):
        from datatypes import EventStartUpdate
        from update_mailbox import UpdateMailbox

        mailbox = UpdateMailbox()
        mailbox.publish(EventStartUpdate(self.start), 0)
        with patch.object(diving_overlays, "mailbox", mailbox), \
             patch.object(diving_overlays, "startup_reset_pending", True), \
             patch.object(diving_overlays, "startup_reset_attempts", 0), \
             patch.object(diving_overlays, "id_", 0), \
             patch.object(diving_overlays, "activeId", 0), \
             patch.object(diving_overlays, "scoring_source", "divecalc"), \
             patch.object(diving_overlays, "debug", True), \
             patch.object(diving_overlays, "update_event_countdown") as countdown:
            diving_overlays.udp_timer_callback()
            countdown.assert_called_once_with(self.start, debug_enabled=True)


class ScriptPropertiesTests(unittest.TestCase):
    def test_adjusted_marks_default_to_enabled(self):
        settings = object()
        with patch.object(diving_overlays, "dvov_script_defaults"), \
             patch.object(diving_overlays.obs, "obs_data_set_default_bool") as set_default:
            diving_overlays.script_defaults(settings)
            set_default.assert_any_call(settings, "divecalc_adjusted_awards", True)
            set_default.assert_any_call(settings, "validate_on_start", True)

    def test_script_update_tracks_selected_source_before_transport_starts(self):
        settings = {"scoring_source": "divecalc", "divecalc_path": "/divecalc",
                    "divecalc_allowed_ip": "", "rootDir": "."}
        with patch.object(diving_overlays, "script_loaded", False), \
             patch.object(diving_overlays, "selected_scoring_source", "diverecorder"), \
             patch.object(diving_overlays, "dvov_script_update"), \
             patch.object(diving_overlays, "parse_descriptions", return_value={}), \
             patch("builtins.open", mock_open(read_data="")), \
             patch.object(diving_overlays.obs, "obs_data_get_string", side_effect=lambda data, key: data[key]), \
             patch.object(diving_overlays.obs, "obs_data_get_bool", return_value=True), \
             patch.object(diving_overlays.obs, "obs_data_get_int", return_value=8765):
            diving_overlays.script_update(settings)
            self.assertEqual(diving_overlays.selected_scoring_source, "divecalc")

    def test_scoring_source_controls_visibility_without_changing_settings(self):
        props = object()
        properties = {}
        callbacks = {}
        visibility = {}

        def add_property(parent, name, *args):
            self.assertIs(parent, props)
            properties[name] = name
            return name

        def set_callback(prop, callback):
            callbacks[prop] = callback

        settings = {"scoring_source": "divecalc", "divecalc_port": 9000,
                    "divecalc_path": "/custom", "divecalc_allowed_ip": "127.0.0.1",
                    "udp_polling_enabled": False, "divecalc_replay_enabled": False}
        original_settings = settings.copy()
        with patch.object(diving_overlays, "selected_scoring_source", "divecalc"), \
             patch.object(diving_overlays, "replay_enabled", False), \
             patch.object(diving_overlays, "dvov_script_properties"), \
             patch.multiple(
                 diving_overlays.obs,
                 obs_properties_create=MagicMock(return_value=props),
                 obs_properties_add_list=MagicMock(side_effect=add_property),
                 obs_properties_add_bool=MagicMock(side_effect=add_property),
                 obs_properties_add_int=MagicMock(side_effect=add_property),
                 obs_properties_add_text=MagicMock(side_effect=add_property),
                 obs_properties_add_button=MagicMock(),
                 obs_property_set_modified_callback=MagicMock(side_effect=set_callback),
                 obs_properties_get=MagicMock(side_effect=lambda parent, name: properties[name]),
                 obs_property_set_visible=MagicMock(side_effect=lambda prop, visible: visibility.update({prop: visible})),
                 obs_data_get_string=MagicMock(side_effect=lambda data, name: data[name]),
                 obs_data_get_bool=MagicMock(side_effect=lambda data, name: data[name]),
             ):
            self.assertIs(diving_overlays.script_properties(), props)
            diving_overlays.obs.obs_properties_add_bool.assert_any_call(
                props, "validate_on_start", "Validate on start"
            )
            diving_overlays.obs.obs_properties_add_button.assert_not_called()
            self.assertEqual(visibility, {
                "udp_polling_enabled": False,
                "divecalc_port": True,
                "divecalc_path": True,
                "divecalc_allowed_ip": True,
                "divecalc_adjusted_awards": True,
                "divecalc_replay_enabled": True,
                "divecalc_replay_path": False,
                "divecalc_replay_cooldown": False,
            })
            callback = callbacks["scoring_source"]
            for source in ("divecalc", "diverecorder", "", "divecalc"):
                with self.subTest(source=source):
                    settings["scoring_source"] = source
                    self.assertTrue(callback(props, properties["scoring_source"], settings))
                    self.assertEqual(visibility, {
                        "udp_polling_enabled": source in ("diverecorder", ""),
                        "divecalc_port": source == "divecalc",
                        "divecalc_path": source == "divecalc",
                        "divecalc_allowed_ip": source == "divecalc",
                        "divecalc_adjusted_awards": source == "divecalc",
                        "divecalc_replay_enabled": source == "divecalc",
                        "divecalc_replay_path": False,
                        "divecalc_replay_cooldown": False,
                    })
            self.assertEqual(settings, original_settings)
            settings["divecalc_replay_enabled"] = True
            self.assertTrue(callbacks["divecalc_replay_enabled"](props, properties["divecalc_replay_enabled"], settings))
            self.assertTrue(visibility["divecalc_replay_path"])
            self.assertTrue(visibility["divecalc_replay_cooldown"])
            settings["scoring_source"] = "diverecorder"
            callback(props, properties["scoring_source"], settings)
            self.assertFalse(visibility["divecalc_replay_path"])
            self.assertFalse(visibility["divecalc_replay_cooldown"])
            self.assertTrue(settings["divecalc_replay_enabled"])


class SetupValidationTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "Scenes" / "Diving_Streaming_and_Board.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.sources = {source["name"]: source for source in data["sources"]}
        self.groups = {group["name"]: group for group in data["groups"]}

    def items(self, scene):
        return self.sources[scene]["settings"]["items"]

    def validate(self, loaded_modules=None):
        if loaded_modules is None:
            loaded_modules = {
                "gradient-source", "move-transition", "source-dock", "advanced-scene-switcher",
                "dir-watch-media", "osi-branch-output",
            }
        with patch.multiple(
            diving_overlays.obs,
            obs_get_module=MagicMock(side_effect=lambda name: object() if name in loaded_modules else None),
            obs_get_source_by_name=MagicMock(side_effect=self.sources.get),
            obs_scene_from_source=MagicMock(side_effect=lambda source: source if source["id"] == "scene" else None),
            obs_scene_enum_items=MagicMock(side_effect=lambda scene: scene["settings"]["items"] or None),
            obs_sceneitem_is_group=MagicMock(
                side_effect=lambda item: "children" in item or item.get("name") in self.groups
            ),
            obs_sceneitem_group_enum_items=MagicMock(side_effect=lambda item: item["children"]),
            obs_sceneitem_get_source=MagicMock(
                side_effect=lambda item: self.sources.get(item["name"]) or self.groups[item["name"]]
            ),
            obs_sceneitem_visible=MagicMock(side_effect=lambda item: item["visible"]),
            obs_source_get_name=MagicMock(side_effect=lambda source: source["name"]),
            obs_source_get_unversioned_id=MagicMock(side_effect=lambda source: source["id"]),
            obs_source_release=MagicMock(),
            sceneitem_list_release=MagicMock(),
            script_log=MagicMock(),
        ):
            diving_overlays.validate_setup()
            return [call.args for call in diving_overlays.obs.script_log.call_args_list]

    def test_shipped_layout_allows_extra_graphics_and_a_dedicated_replay_camera(self):
        self.items("LiveStream").append({"name": "Diving Art for projector", "visible": True})
        for item in self.items("Video Source for Replay"):
            item["visible"] = item["name"] == "Camera1"

        self.assertEqual(self.validate(), [
            (diving_overlays.obs.LOG_INFO, "Validate setup: No scene or required plugin issues found.")
        ])

    def test_missing_plugins_are_named_and_lib_prefixed_modules_are_recognized(self):
        logs = self.validate({"libgradient-source", "move-transition", "libsource-dock"})
        self.assertEqual(logs, [
            (diving_overlays.obs.LOG_WARNING, "Validate setup: Required plugin "
             f"'{name}' is not loaded. Install or enable it, then restart OBS. "
             "See the OBS log if it still does not load.")
            for name in ("Advanced Scene Switcher", "Directory Watch Media", "Branch Output")
        ])

        logs = self.validate(set())
        self.assertEqual(len(logs), 6)
        for name in ("Gradient Source", "Move Transition", "Source Dock",
                     "Advanced Scene Switcher", "Directory Watch Media", "Branch Output"):
            self.assertTrue(any(f"'{name}' is not loaded" in message for _, message in logs), logs)

    def test_missing_sources_and_numbered_items_are_reported_but_not_prefixes(self):
        del self.sources["Diver"]
        del self.sources["Rnk_Score 10"]
        del self.sources["JE7"]
        logs = self.validate()
        self.assertEqual(len(logs), 1)
        message = logs[0][1]
        self.assertIn("Required sources are missing: Diver, JE7, Rnk_Score 10.", message)
        self.assertNotIn("'path'", message)

    def test_missing_groups_are_checked_in_their_expected_scenes(self):
        overlay = self.items("OverlayEvent")
        overlay[:] = [item for item in overlay if item["name"] != "TVBanner"]
        self.items("BoardEvent").append({"name": "TVBanner", "visible": True})
        rankings = self.items("BoardRankings")
        rankings[:] = [item for item in rankings if item["name"] != "BoardListLine 10"]
        # A non-group item with the expected name must not satisfy the check.
        del self.groups["BoardListLine 10"]
        self.sources["BoardListLine 10"] = {"name": "BoardListLine 10", "id": "image_source"}
        rankings.append({"name": "BoardListLine 10", "visible": True})
        logs = self.validate()
        self.assertEqual(len(logs), 2)
        self.assertIn("'OverlayEvent': Required groups are missing: TVBanner.", logs[0][1])
        self.assertIn("'BoardRankings': Required groups are missing: BoardListLine 10.", logs[1][1])

    def test_missing_group_scene_is_reported(self):
        del self.sources["BoardStartList"]
        projector = self.items("ProjectorScreen Composite")
        projector[:] = [item for item in projector if item["name"] != "BoardStartList"]
        logs = self.validate()
        self.assertTrue(any("Scene 'BoardStartList' is missing or is not a scene" in message
                            for _, message in logs), logs)

    def test_reports_scene_specific_fixes_and_requires_a_visible_camera_device(self):
        stream = self.items("LiveStream")
        stream[:] = [item for item in stream if item["name"] != "ProjectorScreen Composite"]
        next(item for item in stream if item["name"] == "Active Video Source")["visible"] = False
        stream.extend([{"name": "BoardEvent", "visible": True}, {"name": "Main", "visible": False}])
        projector = self.items("ProjectorScreen Composite")
        projector[:] = [item for item in projector if item["name"] not in ("BoardEvent", "BoardCountdown")]
        self.items("Active Video Source").clear()
        for item in self.items("Instant Replay Scene"):
            item["visible"] = False
        del self.sources["Video Source for Replay"]
        self.items("Camera2")[:] = [{
            "visible": False, "children": [{"name": "Iriun Camera 2", "visible": True}],
        }]
        for item in self.items("Camera3"):
            item["visible"] = False

        logs = self.validate()
        for fragment in ("off-screen to trigger redraws", "Make 'Active Video Source' visible",
                         "'BoardEvent' is not a preset subscene", "Move Video Capture Device 'Main'",
                         "BoardEvent, BoardCountdown", "'Active Video Source': Make at least one source visible",
                         "'Instant Replay Scene': Make at least one source visible",
                         "Scene 'Video Source for Replay' is missing", "Camera feed is not set up",
                         "Required sources are missing: Video Source for Replay"):
            with self.subTest(fragment=fragment):
                self.assertTrue(any(fragment in message for _, message in logs), logs)
        self.assertEqual(len(logs), 10)
        self.assertTrue(all(level == diving_overlays.obs.LOG_WARNING for level, _ in logs))

        self.items("Camera2")[0]["visible"] = True
        self.assertEqual(self.validate(), logs[:-1])


class AdapterTests(unittest.TestCase):
    def test_upcoming_dive(self):
        update = adapt_dive(make_message(dive_no="103", pos_code="C", dd="1.6"))
        self.assertEqual(update.phase, DivePhase.Upcoming)
        self.assertEqual(update.banner_name, "First Diver SSC")
        self.assertEqual(update.event.slot, "a")
        self.assertEqual(update.event.round_number, "1")
        self.assertEqual(update.judge_count, 5)
        self.assertEqual(update.dive_number, "103")

    def test_awards_and_penalty(self):
        update = adapt_dive(make_message(j1="0", j2="5.5", penalty_code="2", total="42.00"))
        self.assertEqual(update.phase, DivePhase.Awards)
        self.assertEqual(update.awards[:2], ("0", "5.5"))
        self.assertEqual(len(update.awards), 11)
        self.assertEqual(update.penalty_text, "Restarted (-2 points)")
        self.assertEqual(update.total, "42.00")

    def test_synchro_names_and_event_b(self):
        update = adapt_dive(make_message(
            synchro_event="True", event_ab="b", d2_first_name="Second",
            d2_family_name="Diver", d2_team_code="LTU",
        ))
        self.assertTrue(update.synchro)
        self.assertEqual(update.banner_name, "First Diver + Second Diver SSC/LTU")
        self.assertEqual(update.diver2_name, "Second Diver - LTU")

    def test_guest_semantics_and_immutable_rankings(self):
        records = [
            DiveListRecord(1, "42", "", "First", 2, "SSC"),
            DiveListRecord(-2, "40", "", "Guest", 1, "LTU"),
            DiveListRecord(0, "", "", "Unranked", 3, "SSC"),
        ]
        update = adapt_rankings(records, make_message())
        records.clear()
        self.assertEqual([entry.rank for entry in update.entries], [1, 2, 0])
        self.assertEqual([entry.is_guest for entry in update.entries], [False, True, True])
        self.assertEqual(update.event.name, "Test event")

    def test_compact_award_formatting_accepts_decimal_and_existing_fraction(self):
        cases = {
            "8.5": "8½",
            "8.50": "8½",
            "8,5": "8½",
            "8,50": "8½",
            "8½": "8½",
            " 8½ ": "8½",
            "8": "8",
            "8.0": "8",
            "8.00": "8",
            "8,0": "8",
            "8,00": "8",
            "8.25": "8.25",
            "10.0": "10",
            "": "",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(compact_award(value), expected)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        state_controls.event_ab_is_a = True
        state_controls.current_dive = None
        state_controls.event_complete = False
        state_controls.latest_dives.clear()
        state_controls.completed_slots.clear()
        state_controls.event_names.clear()
        state_controls.event_headers.clear()

    def test_dive_event_labels(self):
        cases = ((EventType.Team, False, "Team Event"),
                 (EventType.Individual, False, "Individual Event"),
                 (EventType.Synchro, True, "Synchro Event"),
                 (None, False, "Individual Event"))
        for event_type, synchro, label in cases:
            with self.subTest(event_type=event_type), \
                 patch.object(state_controls, "set_source_string") as text:
                dive = adapt_dive(make_message())
                dive = replace(dive, synchro=synchro, event=replace(dive.event, event_type=event_type))
                state_controls.dvov_state_store_dive(dive)
                text.assert_any_call(EventInfoGrp.EventType, label)
                text.assert_any_call(EventInfoGrp.NoOfJudges, "5")

    def test_rankings_update_event_label_only_for_selected_known_type(self):
        ranking = adapt_rankings([], make_message())
        with patch.object(state_controls, "set_event_type") as set_type, \
             patch.object(overlay_controller, "dvov_rank_set_divers"):
            for event_type in (EventType.Team, EventType.Individual, EventType.Synchro):
                overlay_controller.apply_rankings(replace(ranking, event=replace(ranking.event, event_type=event_type)))
                set_type.assert_called_with(event_type)
            overlay_controller.apply_rankings(ranking)
            set_type.assert_called_with(EventType.Synchro)
            set_type.reset_mock()
            overlay_controller.apply_rankings(replace(ranking, event=replace(ranking.event, slot="b", event_type=EventType.Team)))
            set_type.assert_not_called()

    def test_status_header_switches_slots_and_blanks_unknown_values(self):
        dive = adapt_dive(make_message())
        start = datetime(2026, 11, 28, 17, 15, tzinfo=timezone.utc)
        event = replace(dive.event, start_time=start, end_time=start + timedelta(hours=1))
        with patch.object(state_controls, "set_source_string") as text:
            state_controls.dvov_state_store_dive(replace(dive, event=event))
            state_controls.dvov_state_store_event(replace(dive.event, slot="b", name="Other event"))
            fields = EventInfoGrp.EventTitle, EventInfoGrp.NoOfJudges, EventInfoGrp.StartTime, EventInfoGrp.EndTime
            for is_a, expected in (
                (False, ("Other event", "", "", "")),
                (True, ("Test event", "5", start.astimezone().strftime("%H:%M"),
                        (start + timedelta(hours=1)).astimezone().strftime("%H:%M"))),
            ):
                text.reset_mock()
                state_controls.set_event_a(is_a)
                shown = dict(call.args for call in text.call_args_list)
                self.assertEqual(tuple(shown[field] for field in fields), expected)

    def test_overlay_visibility_defaults_to_enabled(self):
        settings = object()
        with patch.object(state_controls.obs, "obs_data_set_default_int"), \
             patch.object(state_controls.obs, "obs_data_set_default_bool") as set_default:
            state_controls.dvov_state_script_defaults(settings)
            set_default.assert_called_once_with(settings, "overlays_enabled", True)

    def test_overlay_visibility_setting_is_shared_with_renderer(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), \
                 patch.object(state_controls.obs, "obs_data_get_bool", side_effect=lambda settings, key: enabled if key == "overlays_enabled" else False), \
                 patch.object(state_controls.obs, "obs_data_get_int", return_value=5000), \
                 patch.object(state_controls, "overlays_enabled", True), \
                 patch.object(overlay_data, "overlays_enabled", True):
                state_controls.dvov_state_script_update(object())
                self.assertEqual(state_controls.overlays_enabled, enabled)
                self.assertEqual(overlay_data.overlays_enabled, enabled)

    def test_awards_visibility_follows_shared_setting(self):
        update = adapt_dive(make_message(j1="5"))
        for enabled in (False, True):
            with self.subTest(enabled=enabled), \
                 patch.object(state_controls, "overlays_enabled", enabled), \
                 patch.object(overlay_data, "overlays_enabled", enabled), \
                 patch.object(state_controls, "set_source_visibility") as state_visibility, \
                 patch.object(overlay_data, "set_source_visibility") as render_visibility, \
                 patch.object(state_controls, "set_source_string"), \
                 patch.object(state_controls, "set_color_source_alpha"), \
                 patch.object(overlay_data, "set_source_string"), \
                 patch.object(overlay_data, "set_source_file"):
                overlay_controller.apply_dive(update)
                self.assertEqual(
                    any(call.args == (TVBannerGrp.GroupName, True) for call in state_visibility.call_args_list),
                    enabled,
                )
                self.assertEqual(
                    any(call.args == (AwardsCommonGrp.GroupName, True) for call in render_visibility.call_args_list),
                    enabled,
                )

    def test_awards_cancel_pending_upcoming_dive_hide(self):
        timers = {}

        def add_timer(callback, delay):
            timers[callback] = delay

        def remove_timer(callback):
            timers.pop(callback, None)

        with patch.object(state_controls, "overlays_enabled", True), \
             patch.object(overlay_data, "overlays_enabled", True), \
             patch.object(state_controls.obs, "timer_add", side_effect=add_timer), \
             patch.object(state_controls.obs, "timer_remove", side_effect=remove_timer), \
             patch.object(state_controls, "set_source_visibility"), \
             patch.object(state_controls, "set_source_string"), \
             patch.object(state_controls, "set_color_source_alpha"), \
             patch.object(overlay_data, "set_source_string"), \
             patch.object(overlay_data, "set_source_file"), \
             patch.object(overlay_data, "set_source_visibility") as visibility:
            overlay_controller.apply_dive(adapt_dive(make_message()))
            self.assertIn(state_controls.tv_banner_remove_callback, timers)
            overlay_controller.apply_dive(adapt_dive(make_message(j1="5")))
            visibility.assert_any_call(AwardsCommonGrp.GroupName, True)
            self.assertNotIn(state_controls.tv_banner_remove_callback, timers)
            overlay_controller.apply_dive(adapt_dive(make_message()))
            self.assertIn(state_controls.tv_banner_remove_callback, timers)
            overlay_controller.apply_dive(adapt_dive(make_message(event_ab="b", j1="5")))
            self.assertIn(state_controls.tv_banner_remove_callback, timers)
            overlay_controller.apply_dive(adapt_dive(make_message(j1="0")))
            self.assertNotIn(state_controls.tv_banner_remove_callback, timers)

    def switch_event(self, is_a):
        with patch.object(state_controls, "dvov_act_set_event_ab") as set_ab, \
             patch.object(state_controls, "dvov_rank_set_event_ab"), \
             patch.object(state_controls, "remove_overlays"), \
             patch.object(state_controls, "set_color_source_alpha"), \
             patch.object(state_controls, "dvov_act_set_event_complete") as complete_text:
            state_controls.set_event_a(is_a)
        return set_ab, complete_text

    def test_selected_dive_is_applied_in_order(self):
        update = adapt_dive(make_message())
        with patch.multiple(overlay_controller, dvov_state_on_dive=MagicMock(),
                            dvov_act_render_dive=MagicMock(), dvov_state_set_event_complete=MagicMock()):
            overlay_controller.apply_dive(update)
            overlay_controller.dvov_state_on_dive.assert_called_once_with(update)
            overlay_controller.dvov_act_render_dive.assert_called_once_with(update)
            overlay_controller.dvov_state_set_event_complete.assert_not_called()

    def test_finished_dive_and_rankings_preserve_completion(self):
        dive = adapt_dive(make_message())
        finished_dive = replace(dive, event=replace(dive.event, finished=True))
        ranking = adapt_rankings([], make_message())
        ranking = replace(ranking, event=replace(ranking.event, finished=True))
        with patch.object(overlay_controller, "dvov_state_on_dive"), \
             patch.object(overlay_controller, "dvov_act_render_dive"), \
             patch.object(overlay_controller, "dvov_act_set_event_complete") as text, \
             patch.object(overlay_controller, "dvov_state_set_event_complete") as status, \
             patch.object(overlay_controller, "dvov_rank_set_divers"):
            overlay_controller.apply_rankings(ranking)
            overlay_controller.apply_dive(finished_dive)
            self.assertIn("a", state_controls.completed_slots)
            status.assert_called_once_with(True)
            self.assertEqual(text.call_count, 2)

    def test_other_event_cannot_change_display_or_completion(self):
        with patch.object(overlay_controller, "dvov_act_render_dive") as render, \
             patch.object(overlay_controller, "dvov_state_set_event_complete") as complete, \
             patch.object(overlay_controller, "dvov_rank_set_divers") as rank_update:
            overlay_controller.apply_dive(adapt_dive(make_message(event_ab="b")))
            overlay_controller.complete_event("b")
            overlay_controller.apply_rankings(adapt_rankings([], make_message(event_ab="b")))
            render.assert_not_called()
            complete.assert_not_called()
            rank_update.assert_not_called()

    def test_explicit_phase_controls_rendering(self):
        update = adapt_dive(make_message(j1="5", rank="1"))
        for phase in (DivePhase.Upcoming, DivePhase.Awards):
            with self.subTest(phase=phase), \
                 patch.object(overlay_data, "set_source_string") as text, \
                 patch.object(overlay_data, "set_source_file"), \
                 patch.object(overlay_data, "set_source_visibility") as visibility:
                overlay_data.dvov_act_render_dive(replace(update, phase=phase))
                visibility.assert_any_call(DiveInfoGrp.GroupName, phase == DivePhase.Upcoming)
                visibility.assert_any_call(AwardsCommonGrp.GroupName, phase == DivePhase.Awards)
                text.assert_any_call(TVBannerGrp.Rank, "  1")

    def test_blank_description_displays_only_position(self):
        update = adapt_dive(make_message(pos_code="B", dive_description=""))
        with patch.object(overlay_data, "set_source_string") as text, \
             patch.object(overlay_data, "set_source_file"), \
             patch.object(overlay_data, "set_source_visibility"):
            overlay_data.dvov_act_render_dive(update)
            text.assert_any_call(DiveInfoGrp.Description, "Pike")

    def test_award_render_compacts_decimal_halves_without_changing_existing_fractions(self):
        update = replace(
            adapt_dive(make_message(j1="8.5", j2="8½", j3="8.0", number_of_judges="3")),
            phase=DivePhase.Awards,
            awards=("8.5", "8½", "8.0") + ("",) * 8,
            judge_count=3,
        )
        with patch.object(overlay_data, "set_source_string") as text, \
             patch.object(overlay_data, "set_source_file"), \
             patch.object(overlay_data, "set_source_visibility"):
            overlay_data.dvov_act_render_dive(update)
        text.assert_any_call(f"{overlay_data.IndividualAwards.JudgePrefix}1", " 8½")
        text.assert_any_call(f"{overlay_data.IndividualAwards.JudgePrefix}2", " 8½")
        text.assert_any_call(f"{overlay_data.IndividualAwards.JudgePrefix}3", "  8")
        text.assert_any_call(f"{overlay_data.JudgeAwardsBoardGrp.JExecPrefix}1", " 8½")
        text.assert_any_call(f"{overlay_data.JudgeAwardsBoardGrp.JExecPrefix}2", " 8½")
        text.assert_any_call(f"{overlay_data.JudgeAwardsBoardGrp.JExecPrefix}3", " 8 ")

    def test_adjusted_divecalc_marks_reach_overlay_and_board(self):
        from divecalc_adapter import adapt_payload

        payload = {
            "action": "awards",
            "event": {"type": "NORMAL", "name": "Final", "finished": False},
            "diver": {"name": "Diver", "dive": {
                "dive": "101A", "position": 1,
                "actualAwards": ["8.5", "7.0", "6.0"],
                "effectiveAwards": ["6.5", "5.0", "4.0"],
                "penalty": "2", "result": "21.70", "total": "40.00",
            }},
        }
        update = adapt_payload(payload, adjusted_awards=True)[0]
        with patch.object(overlay_data, "set_source_string") as text, \
             patch.object(overlay_data, "set_source_file"), \
             patch.object(overlay_data, "set_source_visibility"):
            overlay_data.dvov_act_render_dive(update)
        text.assert_any_call(f"{overlay_data.IndividualAwards.JudgePrefix}1", " 6½")
        text.assert_any_call(f"{overlay_data.JudgeAwardsBoardGrp.JExecPrefix}1", " 6½")
        text.assert_any_call(AwardsCommonGrp.Points, "21.70")

    def test_other_event_does_not_replace_redisplay_cache(self):
        selected = adapt_dive(make_message())
        state_controls.current_dive = selected
        state_controls.dvov_state_on_dive(adapt_dive(make_message(event_ab="b")))
        self.assertIs(state_controls.current_dive, selected)

    def test_event_switch_clears_redisplay_cache(self):
        state_controls.current_dive = adapt_dive(make_message())
        self.switch_event(False)
        self.assertIsNone(state_controls.current_dive)
        self.assertFalse(state_controls.event_ab_is_a)

    def test_event_switch_restores_each_slot_cache(self):
        dive_a = adapt_dive(make_message(start_no="1"))
        dive_b = adapt_dive(make_message(event_ab="b", start_no="2"))
        with patch.object(overlay_controller, "dvov_state_on_dive"), \
             patch.object(overlay_controller, "dvov_act_render_dive") as render:
            overlay_controller.apply_dive(dive_a)
            overlay_controller.apply_dive(dive_b)
            render.assert_called_once_with(dive_a)
        self.switch_event(False)
        self.assertIs(state_controls.current_dive, dive_b)
        self.switch_event(True)
        self.assertIs(state_controls.current_dive, dive_a)

    def test_completion_is_kept_per_slot(self):
        with patch.object(overlay_controller, "dvov_state_on_dive"), \
             patch.object(overlay_controller, "dvov_act_render_dive"), \
             patch.object(overlay_controller, "dvov_act_set_event_complete") as selected_text:
            overlay_controller.apply_dive(adapt_dive(make_message(event_ab="b", long_event_name="Event B")))
            overlay_controller.complete_event("b")
            selected_text.assert_not_called()
        self.assertFalse(state_controls.event_complete)

        set_ab, complete_text = self.switch_event(False)
        set_ab.assert_called_once_with(False, "Event B")
        complete_text.assert_called_once_with(True)
        self.assertTrue(state_controls.event_complete)

        _, complete_text = self.switch_event(True)
        complete_text.assert_not_called()
        self.assertFalse(state_controls.event_complete)

        # DiveRecorder reopens an event on REFEREE, even while it is inactive.
        with patch.object(overlay_controller, "dvov_act_render_dive"):
            overlay_controller.apply_dive(adapt_dive(make_message(event_ab="b")))
        self.switch_event(False)
        self.assertFalse(state_controls.event_complete)

    def test_completion_and_next_dive(self):
        with patch.object(overlay_controller, "dvov_act_set_event_complete") as complete_text, \
             patch.object(overlay_controller, "dvov_state_on_dive"), \
             patch.object(overlay_controller, "dvov_act_render_dive"):
            overlay_controller.complete_event("a")
            complete_text.assert_called_once_with(True)
            self.assertTrue(state_controls.event_complete)
            overlay_controller.apply_dive(adapt_dive(make_message()))
            self.assertFalse(state_controls.event_complete)

    def test_completion_from_rankings_also_updates_list(self):
        update = adapt_rankings([], make_message(long_event_name="Final"))
        update = replace(update, event=replace(update.event, finished=True))
        with patch.object(overlay_controller, "dvov_act_set_event_complete") as text, \
             patch.object(overlay_controller, "dvov_state_set_event_complete") as status, \
             patch.object(overlay_controller, "dvov_rank_set_divers") as rank_update:
            overlay_controller.apply_rankings(update)
            text.assert_called_once_with(True, "Final")
            status.assert_called_once_with(True)
            rank_update.assert_called_once_with(update)

    def test_inactive_rankings_completion_restores_event_name(self):
        update = adapt_rankings([], make_message(event_ab="b", long_event_name="Final B"))
        update = replace(update, event=replace(update.event, finished=True))
        overlay_controller.apply_rankings(update)
        set_ab, text = self.switch_event(False)
        set_ab.assert_called_once_with(False, "Final B")
        text.assert_called_once_with(True)

    def test_redisplay_uses_normalized_cache(self):
        update = adapt_dive(make_message(j1="5"))
        state_controls.current_dive = update
        with patch.object(state_controls, "display_overlays"), \
             patch.object(state_controls, "display_tv_banner"), \
             patch.object(state_controls, "dvov_act_render_dive") as render:
            state_controls.redisplay_overlays(True)
            render.assert_called_once_with(update)

    def test_redisplay_restores_completion_text(self):
        state_controls.current_dive = adapt_dive(make_message())
        state_controls.event_complete = True
        with patch.object(state_controls, "display_overlays"), \
             patch.object(state_controls, "display_tv_banner"), \
             patch.object(state_controls, "dvov_act_render_dive"), \
             patch.object(state_controls, "dvov_act_set_event_complete") as text:
            state_controls.redisplay_overlays(True)
            text.assert_called_once_with(True)


class TransportTests(unittest.TestCase):
    def setUp(self):
        diving_overlays.mailbox = diving_overlays.UpdateMailbox()
        diving_overlays.transport_generation = 0
        diving_overlays.startup_reset_pending = False
        diving_overlays.startup_reset_attempts = 0
        diving_overlays.startup_validation_pending = False
        diving_overlays.startup_validation_callback_registered = False

    def test_referee_packet_is_normalized_before_dispatch(self):
        message = make_message(j1="5", points="21.00")
        packet = "|".join(vars(message).values())
        with patch.object(diving_overlays, "apply_dive") as apply_update:
            diving_overlays.process_udp_message(packet)
            update = apply_update.call_args.args[0]
            self.assertEqual(update.phase, DivePhase.Awards)
            self.assertEqual(update.points, "21.00")

    def test_completion_carries_event_slot(self):
        with patch.object(diving_overlays, "complete_event") as complete:
            diving_overlays.process_udp_message("AVIDEO|b|computer|1|ENDOFEVENT|^")
            complete.assert_called_once_with("b")

    def test_empty_update_has_consistent_result(self):
        records, event = diving_overlays.parse_update_message("UPDATE|a")
        self.assertEqual(records, [])
        self.assertEqual(event.event_ab, "a")

    def test_update_packet_requests_list_data(self):
        with patch.object(diving_overlays, "fetch_update_file_async") as fetch:
            diving_overlays.process_udp_message("UPDATE|a|computer|1|127.0.0.1|Update.txt|^")
            fetch.assert_called_once_with("127.0.0.1", "Update.txt")

    def test_present_event_updates_titles_without_updating_list_rows(self):
        from divecalc_adapter import adapt_payload

        rankings.dvov_rank_set_event_ab(True)
        self.addCleanup(rankings.dvov_rank_set_event_ab, True)
        existing = adapt_rankings([
            DiveListRecord(1, "42", "", "First", 1, "SSC"),
            DiveListRecord(2, "40", "", "Second", 2, "LTU"),
        ], make_message(meet_title="Old meet", long_event_name="Old event"))
        with patch.object(rankings, "rankings_no_lines_per_page", 1):
            rankings.dvov_rank_set_divers(existing)
            rankings.start_list.advance()
            rankings.results_list.advance()
        start_rows, result_rows = rankings.start_list.rows, rankings.results_list.rows
        updates = adapt_payload({"action": "event", "competition": "Meet", "event": {"name": "Final"}})
        diving_overlays.mailbox.publish_many(updates, 0)
        with patch.object(diving_overlays, "scoring_source", "divecalc"), \
             patch.object(state_controls, "event_ab_is_a", True), \
             patch.object(state_controls, "event_names", {}), \
             patch.object(state_controls, "event_headers", {}), \
             patch.object(state_controls, "is_source_available", return_value=True), \
             patch.object(state_controls, "set_source_string") as text, \
             patch.object(rankings, "set_source_string") as list_text, \
             patch.object(diving_overlays, "apply_rankings") as rankings_update:
            diving_overlays.udp_timer_callback()
            text.assert_any_call(EventInfoGrp.MeetTitle, "Meet")
            text.assert_any_call(EventInfoGrp.EventTitle, "Final")
            text.assert_any_call(CountdownSrc.MeetTitle, "Meet")
            text.assert_any_call(CountdownSrc.EventTitle, "Final")
            for source, value in ((StartListSrc.HeaderMeet, "Meet"), (StartListSrc.HeaderEvent, "Final"),
                                  (RankingsSrc.HeaderMeet, "Meet"), (RankingsSrc.HeaderEvent, "Final")):
                list_text.assert_any_call(source, value)
            rankings_update.assert_not_called()
            self.assertEqual((rankings.start_list.rows, rankings.results_list.rows), (start_rows, result_rows))
            self.assertEqual((rankings.start_list.page, rankings.results_list.page), (1, 1))

    def test_present_event_titles_survive_settings_refresh_and_partial_updates(self):
        from divecalc_adapter import adapt_payload

        rankings.dvov_rank_set_event_ab(True)
        self.addCleanup(rankings.dvov_rank_set_event_ab, True)
        rankings.dvov_rank_set_divers(adapt_rankings([], make_message()))
        with patch.object(diving_overlays, "scoring_source", "divecalc"), \
             patch.object(state_controls, "event_ab_is_a", True), \
             patch.object(state_controls, "event_names", {}), \
             patch.object(state_controls, "event_headers", {}), \
             patch.object(state_controls, "is_source_available", return_value=True), \
             patch.object(rankings, "set_source_string") as text:
            for payload in (
                {"action": "event", "competition": "New meet", "event": {"name": "Final"}},
                {"action": "event", "event": {"name": "Final"}},
            ):
                diving_overlays.mailbox.publish_many(adapt_payload(payload), 0)
                diving_overlays.udp_timer_callback()
            for display in (rankings.start_list, rankings.results_list):
                self.assertEqual(display.titles, ("New meet", "Final"))
                assert display.snapshot is not None
                display.update(display.snapshot, refresh=True)
                self.assertEqual(display.titles, ("New meet", "Final"))
            text.assert_any_call(StartListSrc.HeaderMeet, "New meet")
            text.assert_any_call(RankingsSrc.HeaderEvent, "Final")

    def test_inactive_present_event_does_not_change_list_titles(self):
        from divecalc_adapter import adapt_payload

        with patch.object(diving_overlays, "scoring_source", "divecalc"), \
             patch.object(state_controls, "event_ab_is_a", False), \
             patch.object(state_controls, "event_names", {}), \
             patch.object(state_controls, "event_headers", {}), \
             patch.object(rankings, "set_source_string") as text:
            updates = adapt_payload({"action": "event", "competition": "Meet", "event": {"name": "Final"}})
            diving_overlays.mailbox.publish_many(updates, 0)
            diving_overlays.udp_timer_callback()
            text.assert_not_called()

    def fetch_rankings(self, generation=0):
        fields = list(vars(make_message()).values())[:73]
        text = "|".join(fields + ["1", "42.00", "", "First Diver", "2", "SSC"])
        payload = text.encode("utf-16le")
        connection = MagicMock()
        connection.recv.side_effect = [len(payload).to_bytes(4, "big"), payload, b""]
        with patch.object(diving_overlays.socket, "create_connection") as connect:
            connect.return_value.__enter__.return_value = connection
            return diving_overlays._fetch_update_file("127.0.0.1", "Update.txt", generation)

    def test_tcp_fetch_defers_obs_update_until_timer(self):
        with patch.object(diving_overlays, "apply_rankings") as apply_update:
            self.assertTrue(self.fetch_rankings())
            apply_update.assert_not_called()
            udp_socket = MagicMock()
            udp_socket.recvfrom.side_effect = BlockingIOError
            with patch.object(diving_overlays, "udp_sock", udp_socket):
                diving_overlays.udp_timer_callback()
            apply_update.assert_called_once()
            self.assertEqual(diving_overlays.mailbox.drain(), ([], 0))

    def test_unloaded_worker_cannot_publish(self):
        diving_overlays.transport_generation = diving_overlays.mailbox.new_token()
        self.assertFalse(self.fetch_rankings(generation=0))
        self.assertEqual(diving_overlays.mailbox.drain(), ([], 0))
        self.assertTrue(self.fetch_rankings(generation=1))
        self.assertEqual(diving_overlays.mailbox.drain()[0][0].event.slot, "a")

    def test_unload_stops_transport_and_common_timers(self):
        udp_socket = MagicMock()
        diving_overlays.startup_reset_pending = True
        diving_overlays.startup_validation_pending = True
        diving_overlays.startup_validation_callback_registered = True
        with patch.object(diving_overlays, "udp_sock", udp_socket), \
             patch.object(diving_overlays, "dvov_script_unload") as common_unload, \
             patch.object(diving_overlays.obs, "obs_frontend_remove_event_callback") as remove_event:
            diving_overlays.script_unload()
            udp_socket.close.assert_called_once()
            common_unload.assert_called_once()
            remove_event.assert_called_once_with(diving_overlays._validation_frontend_event)
            self.assertEqual(diving_overlays.transport_generation, 1)
            self.assertFalse(diving_overlays.startup_reset_pending)
            self.assertFalse(diving_overlays.startup_validation_pending)
            self.assertFalse(diving_overlays.startup_validation_callback_registered)

    def test_validate_on_start_waits_for_frontend_and_runs_only_once(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled), \
                 patch.object(diving_overlays, "script_loaded", False), \
                 patch.object(diving_overlays, "startup_validation_pending", False), \
                 patch.object(diving_overlays, "startup_validation_callback_registered", False), \
                 patch.object(diving_overlays, "startup_reset_pending", False), \
                 patch.object(diving_overlays, "scoring_source", "divecalc"), \
                 patch.object(diving_overlays, "id_", 0), \
                 patch.object(diving_overlays, "activeId", 0), \
                 patch.object(diving_overlays, "replay_trigger_signal", "registered"), \
                 patch.object(diving_overlays, "dvov_script_load"), \
                 patch.object(diving_overlays, "_register_replay_condition"), \
                 patch.object(diving_overlays, "script_update"), \
                 patch.object(diving_overlays, "init"), \
                 patch.object(diving_overlays, "validate_setup") as validate, \
                 patch.object(diving_overlays, "is_source_available", return_value=False), \
                 patch.object(state_controls, "set_event_a"), \
                 patch.object(diving_overlays.obs, "obs_frontend_get_current_scene", return_value=None), \
                 patch.object(diving_overlays.obs, "obs_frontend_add_event_callback") as add_event, \
                 patch.object(diving_overlays.obs, "obs_data_get_bool", return_value=enabled):
                diving_overlays.script_load(object())
                validate.assert_not_called()
                for _ in range(diving_overlays.STARTUP_RESET_MAX_ATTEMPTS + 1):
                    diving_overlays.udp_timer_callback()
                validate.assert_not_called()
                if enabled:
                    add_event.assert_called_once_with(diving_overlays._validation_frontend_event)
                    diving_overlays._validation_frontend_event(diving_overlays.obs.OBS_FRONTEND_EVENT_FINISHED_LOADING)
                    diving_overlays._validation_frontend_event(diving_overlays.obs.OBS_FRONTEND_EVENT_FINISHED_LOADING)
                else:
                    add_event.assert_not_called()
                self.assertEqual(validate.call_count, int(enabled))

    def test_validate_on_script_reload_with_current_scene(self):
        scene = object()
        with patch.object(diving_overlays, "script_loaded", False), \
             patch.object(diving_overlays, "startup_validation_pending", False), \
             patch.object(diving_overlays, "startup_validation_callback_registered", False), \
             patch.object(diving_overlays, "replay_trigger_signal", "registered"), \
             patch.object(diving_overlays, "dvov_script_load"), \
             patch.object(diving_overlays, "_register_replay_condition"), \
             patch.object(diving_overlays, "script_update"), \
             patch.object(diving_overlays, "init"), \
             patch.object(diving_overlays.obs, "obs_data_get_bool", return_value=True), \
             patch.object(diving_overlays.obs, "obs_frontend_get_current_scene", return_value=scene), \
             patch.object(diving_overlays.obs, "obs_source_release") as release, \
             patch.object(diving_overlays, "validate_setup") as validate:
            diving_overlays.script_load(object())
            release.assert_called_once_with(scene)
            validate.assert_called_once_with()
            diving_overlays._validation_frontend_event(diving_overlays.obs.OBS_FRONTEND_EVENT_FINISHED_LOADING)
            validate.assert_called_once_with()

    def test_validate_on_start_waits_for_scene_collection_change(self):
        with patch.object(diving_overlays, "startup_validation_pending", True), \
             patch.object(diving_overlays, "validate_setup") as validate:
            diving_overlays._validation_frontend_event(diving_overlays.obs.OBS_FRONTEND_EVENT_SCENE_CHANGED)
            validate.assert_not_called()
            diving_overlays._validation_frontend_event(diving_overlays.obs.OBS_FRONTEND_EVENT_SCENE_COLLECTION_CHANGED)
            validate.assert_called_once_with()

    def test_switch_sources_clears_state_and_stops_receiver(self):
        state_controls.latest_dives["a"] = adapt_dive(make_message())
        state_controls.completed_slots.add("a")
        state_controls.event_names["a"] = "Old event"
        fake_receiver = MagicMock()
        fake_socket = MagicMock()
        with patch.object(diving_overlays, "scoring_source", "diverecorder"), \
               patch.object(diving_overlays, "transport_config", ("diverecorder", 0, "", "")), \
             patch.object(diving_overlays, "udp_sock", fake_socket), \
             patch.object(diving_overlays, "receiver", None), \
             patch.object(diving_overlays, "DiveCalcReceiver", return_value=fake_receiver), \
             patch.object(state_controls, "set_event_a") as clear_display:
            diving_overlays._restart_transport(("divecalc", 8765, "/divecalc", ""))
            fake_socket.close.assert_called_once()
            clear_display.assert_called_once()
            self.assertEqual(state_controls.latest_dives, {})
            self.assertEqual(state_controls.completed_slots, set())
            self.assertEqual(state_controls.event_names, {})
            with patch.object(diving_overlays.socket, "socket", return_value=MagicMock()):
                diving_overlays._restart_transport(("diverecorder", 0, "", ""))
            fake_receiver.stop.assert_called_once()

    def test_startup_reset_waits_for_sources_before_processing_updates(self):
        update = adapt_dive(make_message())
        fake_receiver = MagicMock()
        operations = []
        with patch.object(diving_overlays, "scoring_source", "diverecorder"), \
             patch.object(diving_overlays, "transport_config", None), \
             patch.object(diving_overlays, "receiver", None), \
             patch.object(diving_overlays, "udp_sock", None), \
             patch.object(diving_overlays, "DiveCalcReceiver", return_value=fake_receiver), \
             patch.object(diving_overlays, "is_source_available", return_value=False) as available, \
             patch.object(state_controls, "set_event_a") as clear_display, \
             patch.object(diving_overlays, "apply_dive") as apply_update:
            clear_display.side_effect = lambda selected: operations.append("reset")
            apply_update.side_effect = lambda item: operations.append("update")
            diving_overlays._restart_transport(("divecalc", 8765, "/divecalc", ""))
            self.assertTrue(diving_overlays.mailbox.publish(update, diving_overlays.transport_generation))
            clear_display.assert_not_called()
            diving_overlays.udp_timer_callback()
            clear_display.assert_not_called()
            apply_update.assert_not_called()
            available.side_effect = lambda name: name != "Rnk_Score 10"
            diving_overlays.udp_timer_callback()
            clear_display.assert_not_called()
            apply_update.assert_not_called()
            available.side_effect = None
            available.return_value = True
            diving_overlays.udp_timer_callback()
            clear_display.assert_called_once()
            apply_update.assert_called_once_with(update)
            self.assertEqual(operations, ["reset", "update"])
            self.assertFalse(diving_overlays.startup_reset_pending)

    def test_startup_reset_eventually_reports_missing_sources(self):
        diving_overlays.startup_reset_pending = True
        diving_overlays.startup_reset_attempts = diving_overlays.STARTUP_RESET_MAX_ATTEMPTS - 1
        with patch.object(diving_overlays, "scoring_source", "divecalc"), \
             patch.object(diving_overlays, "is_source_available", return_value=False), \
             patch.object(state_controls, "set_event_a") as clear_display:
            diving_overlays.udp_timer_callback()
            clear_display.assert_called_once()
            self.assertFalse(diving_overlays.startup_reset_pending)

    def test_load_starts_only_selected_divecalc_transport(self):
        settings = object()
        values = {"scoring_source": "divecalc", "divecalc_path": "/divecalc",
                  "divecalc_allowed_ip": "", "rootDir": ".",
                  "divecalc_replay_path": "/divecalc-replay"}
        fake_receiver = MagicMock()
        settings_ints = {"divecalc_port": 8765, "divecalc_replay_cooldown": 5}
        enabled = {"divecalc_replay_enabled": True, "validate_on_start": False}
        with patch.object(diving_overlays, "script_loaded", False), \
             patch.object(diving_overlays, "transport_config", None), \
             patch.object(diving_overlays, "scoring_source", "diverecorder"), \
             patch.object(diving_overlays, "replay_enabled", False), \
             patch.object(diving_overlays, "replay_trigger_signal", ""), \
             patch.object(diving_overlays, "receiver", None), \
             patch.object(diving_overlays, "udp_sock", None), \
             patch.object(diving_overlays, "dvov_script_load"), \
             patch.object(diving_overlays, "dvov_script_update"), \
             patch.object(state_controls, "set_event_a"), \
             patch.object(diving_overlays, "DiveCalcReceiver", return_value=fake_receiver) as create_receiver, \
             patch.object(diving_overlays.socket, "socket") as create_udp, \
             patch.object(diving_overlays.obs, "obs_data_get_string", side_effect=lambda data, key: values[key]), \
             patch.object(diving_overlays.obs, "obs_data_get_bool", side_effect=lambda data, key: enabled.get(key, True)), \
             patch.object(diving_overlays.obs, "obs_data_get_int", side_effect=lambda data, key: settings_ints[key]), \
             patch.object(diving_overlays.obs, "calldata_string", return_value="replay-trigger"), \
             patch.object(diving_overlays.obs, "proc_handler_call", return_value=True) as proc, \
             patch.object(diving_overlays.obs, "signal_handler_connect") as connect, \
             patch.object(diving_overlays.obs, "signal_handler_disconnect") as disconnect:
            diving_overlays.script_load(settings)
            create_udp.assert_not_called()
            self.assertTrue(create_receiver.call_args.kwargs["adjusted_awards"])
            fake_receiver.configure_adjusted_awards.assert_called_with(True)
            fake_receiver.configure_replay.assert_called_once_with("/divecalc-replay", 5)
            self.assertEqual(proc.call_args.args[1], "advss_register_script_condition")
            enabled["divecalc_replay_enabled"] = False
            enabled["divecalc_adjusted_awards"] = False
            diving_overlays.script_update(settings)
            fake_receiver.configure_adjusted_awards.assert_called_with(False)
            fake_receiver.configure_replay.assert_called_with(None)
            create_receiver.assert_called_once()
            proc.assert_called_once()
            disconnect.assert_not_called()
            diving_overlays.script_unload()
            disconnect.assert_called_once_with(*connect.call_args.args)
            self.assertEqual(proc.call_args.args[1], "advss_deregister_script_condition")
            fake_receiver.stop.assert_called_once()

    def test_replay_condition_replies_with_matching_completion_id(self):
        fake_receiver = MagicMock()
        fake_receiver.take_replay_request.side_effect = [True, False]
        obs = diving_overlays.obs
        with patch.object(diving_overlays, "receiver", fake_receiver), \
             patch.object(obs, "calldata_create", side_effect=lambda: {}), \
             patch.object(obs, "calldata_int", side_effect=lambda data, key: data[key]), \
             patch.object(obs, "calldata_string", side_effect=lambda data, key: data[key]), \
             patch.object(obs, "calldata_set_int", side_effect=lambda data, key, value: data.update({key: value})), \
             patch.object(obs, "calldata_set_bool", side_effect=lambda data, key, value: data.update({key: value})), \
             patch.object(obs, "signal_handler_signal") as signal:
            for completion_id, expected in ((1, True), (2, False)):
                diving_overlays._check_replay_condition({
                    "completion_id": completion_id, "completion_signal_name": "done",
                })
                self.assertEqual(signal.call_args.args[1:], ("done", {"completion_id": completion_id, "result": expected}))


class RankingsTests(unittest.TestCase):
    def setUp(self):
        rankings.dvov_rank_set_event_ab(True)
        self.addCleanup(rankings.dvov_rank_set_event_ab, True)

    def test_lists_render_in_their_own_order_and_sources(self):
        entries = (
            RankingEntry(0, "DQ", "Disqualified", 1, "", False, RankingStatus.DQ),
            RankingEntry(0, "DNF", "Aborted", 6, "", False, RankingStatus.DNF),
            RankingEntry(0, "37.80", "Guest", 3, "", True, RankingStatus.Unranked),
            RankingEntry(2, "24.00", "Second", 2, "", False),
            RankingEntry(0, "", "Unranked", 5, "", False, RankingStatus.Unranked),
            RankingEntry(1, "78.60", "Winner", 4, "", False),
        )
        update = replace(adapt_rankings([], make_message()), entries=entries)
        with patch.object(rankings, "show_guests", True), \
             patch.object(rankings, "set_source_string") as text, \
             patch.object(rankings, "set_source_visibility") as visible, \
             patch.object(rankings, "set_color_source_color") as color:
            rankings.dvov_rank_set_divers(update)
        self.assertEqual([r.values[0] for r in rankings.start_list.rows], list("123456"))
        self.assertEqual([r.values[1] for r in rankings.results_list.rows],
                         ["Winner", "Second", "Guest", "Unranked", "Disqualified", "Aborted"])
        text.assert_any_call(StartListSrc.HeaderMeet, "Test meet")
        text.assert_any_call(RankingsSrc.HeaderEvent, "Test event")
        text.assert_any_call(f"{StartListSrc.NamePrefix}1", "Disqualified")
        text.assert_any_call(f"{RankingsSrc.ScorePrefix}1", "78.60")
        text.assert_any_call(f"{RankingsSrc.RankPrefix}3", "G")
        text.assert_any_call(f"{RankingsSrc.RankPrefix}5", "")
        color.assert_any_call(f"{RankingsSrc.RankPrefix}3", 0x9a9a9a)
        visible.assert_any_call(f"{StartListSrc.BoardLinePrefix}1", True)
        visible.assert_any_call(f"{RankingsSrc.BoardLinePrefix}1", True)

    def test_diverecorder_unattempted_dives_follow_ranked_zero_point_dives(self):
        # Reproduce the first-round feed after a score was corrected to a failed dive.
        update = adapt_rankings([
            DiveListRecord(1, "40.80", "1", "Leader", 2, "SSC"),
            DiveListRecord(1, "40.80", "1", "Tied leader", 3, "SSC"),
            DiveListRecord(3, "18.90", "1", "Third", 1, "SSC"),
            DiveListRecord(4, "0.00", "1", "Failed dive", 4, "SSC"),
            DiveListRecord(4, "0.00", "1", "Corrected to failed", 5, "SSC"),
            DiveListRecord(1, "0.00", "0", "Not yet dived", 6, "SSC"),
        ], make_message())
        with patch.object(rankings, "show_guests", False):
            rankings.dvov_rank_set_divers(update)

        self.assertEqual([(row.values[0], row.values[1], row.values[3])
                          for row in rankings.results_list.rows], [
            ("1", "Leader", "40.80"),
            ("1", "Tied leader", "40.80"),
            ("3", "Third", "18.90"),
            ("4", "Failed dive", "0.00"),
            ("4", "Corrected to failed", "0.00"),
            ("", "Not yet dived", "0.00"),
        ])
        self.assertEqual([row.values[0] for row in rankings.start_list.rows], list("123456"))

    def test_score_only_change_does_not_restart_start_list(self):
        update = adapt_rankings([
            DiveListRecord(1, "42", "", "First", 1, "SSC"),
            DiveListRecord(2, "40", "", "Second", 2, "LTU"),
        ], make_message())
        changed = replace(update, entries=(replace(update.entries[0], points="50"), update.entries[1]))
        with patch.object(rankings, "rankings_no_lines_per_page", 1), \
             patch.object(rankings, "set_source_string") as text:
            rankings.dvov_rank_set_divers(update)
            rankings.start_list.advance()
            rankings.results_list.advance()
            rankings.dvov_rank_set_divers(update)
            self.assertEqual(rankings.results_list.page, 1)
            text.reset_mock()
            rankings.dvov_rank_set_divers(changed)
            self.assertEqual(rankings.start_list.page, 1)
            self.assertEqual(rankings.results_list.page, 0)
            self.assertTrue(all(call.args[0].startswith("Rnk_") for call in text.call_args_list))

    def test_targeted_updates_and_event_replacement(self):
        update = adapt_rankings([DiveListRecord(1, "42", "", "First", 1, "SSC")], make_message())
        event = replace(update.event, event_id="11")
        update = replace(update, event=event)
        with patch.object(state_controls, "event_ab_is_a", True), \
             patch.object(rankings, "set_source_string") as text:
            overlay_controller.apply_rankings(replace(update, target=ListTarget.StartList))
            self.assertFalse(rankings.results_list.rows)
            overlay_controller.apply_rankings(replace(update, target=ListTarget.Results))
            self.assertTrue(rankings.start_list.rows)
            self.assertTrue(rankings.results_list.rows)
            next_dive = adapt_dive(make_message(short_event_name="12"))
            with patch.object(overlay_controller, "dvov_state_on_dive"), \
                 patch.object(overlay_controller, "dvov_act_render_dive"):
                overlay_controller.apply_dive(next_dive)
            self.assertFalse(rankings.start_list.rows)
            self.assertFalse(rankings.results_list.rows)
            text.assert_any_call(StartListSrc.HeaderEvent, " ")
            text.assert_any_call(RankingsSrc.HeaderEvent, " ")

    def test_guest_filter_keeps_non_guest_unranked_results(self):
        update = adapt_rankings([], make_message())
        update = replace(update, entries=(
            RankingEntry(0, "37.80", "Guest", 1, "", True, RankingStatus.Unranked),
            RankingEntry(0, "DNF", "Aborted", 2, "", False, RankingStatus.DNF),
            RankingEntry(0, "DQ", "Disqualified", 3, "", False, RankingStatus.DQ),
        ))
        with patch.object(rankings, "show_guests", False):
            rankings.dvov_rank_set_divers(update)
        self.assertEqual([r.values[1] for r in rankings.start_list.rows], ["Aborted", "Disqualified"])
        self.assertEqual([r.values[-1] for r in rankings.results_list.rows], ["DNF", "DQ"])


if __name__ == "__main__":
    unittest.main()