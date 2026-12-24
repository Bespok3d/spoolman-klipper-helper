# ruff: noqa: PLR2004  Tests assert against literal spool ids and channel indexes.
"""Resolving holders to Spoolman ids, the tool->spool queries, and the UID-bind entry."""
import json
import types
from pathlib import Path

import gcode
import pytest
from klipper_fakes import (
    FakePrinter,
    RecordingLogs,
    RecordingWebhooks,
    drain_timers,
    helper_options,
)
from spoolman import card_uids
from spoolman.print_task_writer import slicer_filament_description
from spoolman.spool_holders import SpoolHolders
from spoolman.spool_resolution import (
    SPOOLMAN_CONNECTED_ENDPOINT,
    SpoolResolution,
    spool_id_of_resolution,
)
from spoolman.spoolman import Spoolman
from spoolman.unmatched_tag import REGISTER_REFUSED

TAGGED = {
    "VENDOR": "ELEGOO", "MAIN_TYPE": "PLA", "SUB_TYPE": "Matte",
    "ARGB_COLOR": "1D6C6AFF", "SPOOL_ID": 104, "SKU": "abc",
}
REGISTERS_A_NEW_SPOOL = (777, None)
REFUSES_TO_REGISTER = (None, REGISTER_REFUSED)
SPOOLMAN_SPOOL = {
    "id": 104,
    "filament": {"name": "PLA Matte", "material": "PLA", "color_hex": "1D6C6A",
                 "vendor": {"name": "ELEGOO"}},
}


class RecordingMacros:
    def __init__(self):
        self.tool_spool_sets = []
        self.spool_id_by_tool = {}

    def set_spool_id_for_tool(self, tool, spool_id):
        self.tool_spool_sets.append((tool, spool_id))

    def get_spool_id_for_tool(self, tool_id):
        return self.spool_id_by_tool.get(tool_id)

    def clear_print_task_config(self, channel):
        pass


class RecordingSpoolman:
    def __init__(self, *, resolve_result=104, spoolman_unanswered=False, candidates=(),
                 registration=REGISTERS_A_NEW_SPOOL, uid_bind_holds=True):
        self.resolve_result = resolve_result
        self.spoolman_unanswered = spoolman_unanswered
        self.candidates = candidates
        self.registers_as, self.registration_problem = registration
        self.uid_bind_holds = uid_bind_holds
        self.resolved_infos = []
        self.searched_infos = []
        self.bound_uids = []
        self.registered_infos = []
        self.asked_by_hand = []
        self.applied_to_spools = []
        self.fetched_spool_ids = []
        self.created_spool = None

    def resolve_spool(self, info, callback):
        self.resolved_infos.append(info)
        callback(self.resolve_result, self.spoolman_unanswered)

    def search_candidates(self, info, on_candidates):
        self.searched_infos.append(info)
        on_candidates(None if self.candidates is None else list(self.candidates))

    def fetch_spool(self, spool_id, on_spool):
        self.fetched_spool_ids.append(spool_id)
        on_spool(SPOOLMAN_SPOOL)

    def bind_uids(self, spool_id, uids, on_done=None):
        self.bound_uids.append((spool_id, uids))
        if on_done:
            on_done(self.uid_bind_holds)

    def register_tag_as_spool(self, info, on_registered, asked_by_hand=False):
        self.registered_infos.append(info)
        self.asked_by_hand.append(asked_by_hand)
        on_registered(self.registers_as, self.registration_problem, self.created_spool)

    def apply_tag_to_spool(self, info, spool_id, on_applied):
        self.applied_to_spools.append((info, spool_id))
        on_applied(self.registration_problem)


class RecordingWriter:
    def __init__(self):
        self.applied_spools = []
        self.labelled_lanes = []
        self.blanked_lanes = []
        self.tags_on_applied_lanes = []

    def apply_spool(self, extruder, spool, tag_on_lane=None):
        self.applied_spools.append((extruder, spool))
        self.tags_on_applied_lanes.append(tag_on_lane)
        return self.label_lane(extruder, spool)

    def label_lane(self, extruder, spool):
        self.labelled_lanes.append((extruder, spool))
        return slicer_filament_description(spool)

    def clear_lane_label(self, extruder):
        self.blanked_lanes.append(extruder)


class RecordingTracking:
    def __init__(self):
        self.tracked_spools = []

    def track_tool_spool(self, spool_id):
        self.tracked_spools.append(spool_id)


class FakeU1Device:
    def __init__(self, extruder_by_tool):
        self.extruder_by_tool = extruder_by_tool

    def extruder_for_tool(self, tool_id):
        return self.extruder_by_tool.get(tool_id)


def build_resolution(mode="auto", extruder_by_tool=None, **spoolman_traits):
    logs = RecordingLogs()
    macros = RecordingMacros()
    afc_pushes = []
    remembered = []
    helper = types.SimpleNamespace(
        logs=logs,
        macros=macros,
        spoolman=RecordingSpoolman(**spoolman_traits),
        u1_device=FakeU1Device(extruder_by_tool or {0: 0, 1: 1, 2: 2, 3: 3}),
        writer=RecordingWriter(),
        tracking=RecordingTracking(),
        mode=mode,
        logging="info",
        printer=types.SimpleNamespace(lookup_object=lambda name, default=None: default),
        push_spool_to_afc=lambda channel, spool_id: afc_pushes.append((channel, spool_id)),
        remember_manual_spool=lambda tool_index, spool_id: remembered.append(
            (tool_index, spool_id)
        ),
    )
    helper.holders = SpoolHolders(
        logs, macros, helper.push_spool_to_afc, lambda channel: True
    )
    helper.remembered = remembered
    resolution = SpoolResolution(helper)
    return resolution, helper, afc_pushes


def test_apply_binds_and_mirrors_a_resolved_spool_everywhere():
    resolution, helper, afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = dict(TAGGED)
    resolution.apply_spool_for_extruder(2)
    assert helper.holders.spools_by_id[104] == dict(TAGGED)
    assert helper.macros.tool_spool_sets == [("T2", 104)]
    assert afc_pushes == [(2, 104)]
    assert helper.writer.applied_spools == [(2, SPOOLMAN_SPOOL)]
    assert helper.writer.labelled_lanes == [(2, SPOOLMAN_SPOOL)]


def test_a_resolved_tag_writes_the_spoolman_record_the_slicer_reads():
    # Live on E3 / spool 16: Fluidd already showed "Polymaker PLA Silk" from the lane name,
    # but Snapmaker Orca still read filament_sub_type Basic because a tagged lane only named
    # the AFC card and never called apply_spool.
    silk = {
        "id": 16,
        "filament": {
            "name": "Gold",
            "material": "PLA",
            "color_hex": "B56600",
            "vendor": {"name": "Polymaker"},
            "extra": {"variant": '"Silk"'},
        },
    }
    resolution, helper, _afc_pushes = build_resolution()
    helper.spoolman.fetch_spool = lambda spool_id, on_spool: on_spool(silk)
    helper.holders.spool_holders[3] = {
        "VENDOR": "Polymaker", "MAIN_TYPE": "PLA", "SUB_TYPE": "Silk",
        "ARGB_COLOR": "B56600FF", "SPOOL_ID": 16, "SKU": "0",
    }
    resolution.apply_spool_for_extruder(3)
    assert helper.writer.applied_spools == [(3, silk)]
    assert slicer_filament_description(silk) == "Polymaker PLA Silk"


def test_a_resolved_tag_is_handed_to_the_writer_so_its_colours_can_be_weighed():
    # The writer keeps whichever of the tag and the Spoolman record names more colours; it can
    # only do that when it is shown the tag the lane carries.
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = dict(TAGGED)
    resolution.apply_spool_for_extruder(2)
    assert helper.writer.tags_on_applied_lanes == [TAGGED]


def test_apply_with_no_holder_warns_and_never_resolves():
    resolution, helper, _afc_pushes = build_resolution()
    resolution.apply_spool_for_extruder(1)
    assert helper.spoolman.resolved_infos == []
    assert any("No filament info" in line for line in helper.logs.lines)


def test_a_dict_resolution_fills_the_holders_missing_spool_id():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=SPOOLMAN_SPOOL)
    holder = {**TAGGED, "SPOOL_ID": None}
    helper.holders.spool_holders[0] = holder
    resolution.apply_spool_for_extruder(0)
    assert holder["SPOOL_ID"] == 104
    assert helper.macros.tool_spool_sets == [("T0", 104)]


# An OpenSpool card written without a spool_id field gets the RFID reader's default, the STRING
# "0". The chain already skips it and matches the card by UID, but the lane then kept the "0"
# (a non-empty string is truthy), set T0 to spool '0' and asked Spoolman for /spool/0, a 404 on
# every read. The placeholder must count as "no id" so the UID match is what the lane binds.
OPENSPOOL_PLACEHOLDER_SPOOL_ID = "0"


def test_a_placeholder_spool_id_on_the_tag_gives_way_to_the_uid_match():
    resolution, helper, afc_pushes = build_resolution(resolve_result=SPOOLMAN_SPOOL)
    holder = {**TAGGED, "SPOOL_ID": OPENSPOOL_PLACEHOLDER_SPOOL_ID}
    helper.holders.spool_holders[0] = holder
    resolution.apply_spool_for_extruder(0)
    assert holder["SPOOL_ID"] == 104
    assert helper.macros.tool_spool_sets == [("T0", 104)]
    assert afc_pushes == [(0, 104)]
    assert helper.spoolman.fetched_spool_ids == [104]


def test_a_placeholder_spool_id_with_no_match_retracts_the_lane_instead_of_binding_it():
    resolution, helper, afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": OPENSPOOL_PLACEHOLDER_SPOOL_ID}
    resolution.apply_spool_for_extruder(0)
    assert helper.macros.tool_spool_sets == [("T0", None)]
    assert afc_pushes == [(0, None)]
    assert helper.spoolman.fetched_spool_ids == []


def test_unresolvable_holder_warns_and_retracts_the_spool_that_was_there_before():
    resolution, helper, afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.macros.tool_spool_sets == [("T0", None)]
    assert afc_pushes == [(0, None)]
    assert helper.holders.spool_holders[0]["SKU"] == "abc"
    assert any("Nothing in Spoolman matches the tag" in line for line in helper.logs.lines)


def test_a_tag_that_matches_nothing_names_what_was_read_and_how_to_bind_it():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None)
    helper.holders.spool_holders[0] = {
        **TAGGED, "SPOOL_ID": None, "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.apply_spool_for_extruder(0)
    unmatched = [line for line in helper.logs.lines if "Nothing in Spoolman matches" in line]
    assert len(unmatched) == 1
    said = unmatched[0]
    assert "ELEGOO" in said
    assert "PLA Matte" in said
    assert "#1D6C6A" in said
    assert "04a1b2c3" in said
    assert "SH_BIND_CARD_UID CHANNEL=0 SPOOL=" in said
    assert helper.holders.spool_holders[0]["VENDOR"] == "ELEGOO"


def test_a_spoolman_that_never_answers_is_never_reported_as_no_match():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, spoolman_unanswered=True)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert any("Spoolman did not answer" in line for line in helper.logs.lines)
    assert not any("Nothing in Spoolman matches" in line for line in helper.logs.lines)


def test_a_tag_that_matches_nothing_lists_your_own_spools_with_their_bind_commands():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[3] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(3)
    assert helper.spoolman.searched_infos == [helper.holders.spool_holders[3]]
    assert any("Spools of yours that look like this tag on channel 3" in line
               for line in helper.logs.lines)
    assert any("SH_BIND_CARD_UID CHANNEL=3 SPOOL=104" in line for line in helper.logs.lines)


def test_a_search_that_finds_nothing_close_says_so_instead_of_listing_nothing():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None, candidates=[])
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert any("None of your Spoolman spools look like this tag" in line
               for line in helper.logs.lines)
    assert not any("SH_BIND_CARD_UID CHANNEL=0 SPOOL=104" in line for line in helper.logs.lines)


def test_a_search_spoolman_never_answered_is_never_reported_as_nothing_close():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None, candidates=None)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert any("nothing to offer for the tag on channel 0" in line for line in helper.logs.lines)
    assert not any("None of your Spoolman spools" in line for line in helper.logs.lines)


def test_a_spoolman_that_never_answers_is_never_asked_for_candidates():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, spoolman_unanswered=True)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.spoolman.searched_infos == []


def test_a_tag_no_spool_of_theirs_came_close_to_becomes_a_spool_the_lane_reports():
    resolution, helper, afc_pushes = build_resolution(
        resolve_result=None, candidates=[], registration=REGISTERS_A_NEW_SPOOL)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.spoolman.registered_infos == [helper.holders.spool_holders[0]]
    assert helper.holders.spool_holders[0]["SPOOL_ID"] == 777
    assert helper.macros.tool_spool_sets == [("T0", None), ("T0", 777)]
    assert afc_pushes == [(0, None), (0, 777)]
    assert any("is now Spoolman spool 777" in line for line in helper.logs.lines)


def test_a_tag_one_of_their_spools_came_close_to_is_theirs_to_pick_and_creates_nothing():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.spoolman.registered_infos == []


def test_nothing_is_created_for_a_tag_when_the_search_never_read_the_inventory():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None, candidates=None)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.spoolman.registered_infos == []


def test_a_tag_spoolman_would_not_take_says_so_and_leaves_the_lane_unbound():
    resolution, helper, afc_pushes = build_resolution(
        resolve_result=None, candidates=[], registration=REFUSES_TO_REGISTER)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.holders.spool_holders[0]["SPOOL_ID"] is None
    assert afc_pushes == [(0, None)]
    assert any("would not take a new spool for the tag on channel 0" in line
               for line in helper.logs.lines)


def test_a_tag_can_be_written_onto_a_spool_they_picked_and_the_lane_reports_it_at_once():
    resolution, helper, afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_tag_to_spool(2, 512)
    assert helper.spoolman.applied_to_spools == [(helper.holders.spool_holders[2], 512)]
    assert helper.holders.spool_holders[2]["SPOOL_ID"] == 512
    assert afc_pushes == [(2, 512)]
    assert any("written onto Spoolman spool 512" in line for line in helper.logs.lines)


def test_a_channel_with_no_tag_on_it_is_never_written_onto_a_spool():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution.apply_tag_to_spool(2, 512)
    assert helper.spoolman.applied_to_spools == []
    assert any("no tag on channel 2 to write onto a spool" in line for line in helper.logs.lines)


def test_a_lane_with_no_tag_says_nothing_and_searches_for_nothing():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[0] = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.spoolman.resolved_infos == []
    assert helper.spoolman.searched_infos == []
    assert helper.macros.tool_spool_sets == []
    assert helper.writer.blanked_lanes == []
    assert not any("look like this tag" in line for line in helper.logs.lines)


def test_untagged_lane_with_a_manual_pick_reapplies_that_spool():
    resolution, helper, afc_pushes = build_resolution()
    helper.macros.spool_id_by_tool[1] = 55
    helper.holders.spool_holders[1] = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(1)
    assert helper.spoolman.resolved_infos == []
    assert helper.macros.tool_spool_sets == []
    assert afc_pushes == [(1, 55)]
    assert helper.remembered == [(1, 55)]
    assert helper.writer.blanked_lanes == []
    assert helper.writer.applied_spools == [(1, SPOOLMAN_SPOOL)]
    assert helper.spoolman.fetched_spool_ids == [55]


def test_empty_holder_with_a_manual_pick_reapplies_that_spool():
    resolution, helper, afc_pushes = build_resolution()
    helper.macros.spool_id_by_tool[2] = 55
    resolution.apply_spool_for_extruder(2)
    assert helper.spoolman.resolved_infos == []
    assert helper.macros.tool_spool_sets == []
    assert afc_pushes == [(2, 55)]
    assert helper.remembered == [(2, 55)]
    assert helper.writer.applied_spools == [(2, SPOOLMAN_SPOOL)]
    assert helper.writer.blanked_lanes == []


def test_untagged_lane_without_a_pick_does_not_wipe_firmware_config():
    resolution, helper, afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(1)
    assert helper.spoolman.resolved_infos == []
    assert helper.macros.tool_spool_sets == []
    assert afc_pushes == []
    assert helper.remembered == []
    assert helper.writer.blanked_lanes == []
    assert helper.writer.applied_spools == []


def test_afc_lane_pick_without_a_macro_is_reapplied():
    resolution, helper, afc_pushes = build_resolution()
    lane = types.SimpleNamespace(spool_id=94)
    helper.printer.lookup_object = (
        lambda name, default=None, lane=lane: lane if name == "AFC_lane E3" else default
    )
    resolution.apply_spool_for_extruder(3)
    assert helper.spoolman.resolved_infos == []
    assert helper.macros.tool_spool_sets == [("T3", 94)]
    assert afc_pushes == [(3, 94)]
    assert helper.remembered == [(3, 94)]
    assert helper.writer.applied_spools == [(3, SPOOLMAN_SPOOL)]


def test_a_lane_that_matches_no_spool_gives_its_panel_name_back():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, candidates=[SPOOLMAN_SPOOL])
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert helper.writer.blanked_lanes == [0]
    assert helper.writer.applied_spools == []
    assert helper.writer.labelled_lanes == []


def test_auto_mode_prefers_the_mapped_spool_with_an_id():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = dict(TAGGED)
    helper.macros.spool_id_by_tool[1] = 55
    assert resolution.find_spool_for_tool(1)["SPOOL_ID"] == 104


def test_manual_mode_prefers_the_macro_pick():
    resolution, helper, _afc_pushes = build_resolution(mode="manual")
    helper.holders.spool_holders[1] = dict(TAGGED)
    helper.macros.spool_id_by_tool[1] = 55
    assert resolution.find_spool_for_tool(1) == {"SPOOL_ID": 55}


def test_mapped_query_falls_back_to_the_manual_pick_on_an_untagged_lane():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = {"VENDOR": "NONE"}
    helper.macros.spool_id_by_tool[2] = 55
    assert resolution.get_mapped_spool_for_tool(2) == {"SPOOL_ID": 55}


def test_set_active_tool_routes_the_resolved_spool_into_tracking():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[2] = dict(TAGGED)
    resolution.set_active_tool(2)
    assert helper.tracking.tracked_spools == [104]


def test_set_active_tool_without_a_resolvable_spool_warns():
    resolution, helper, _afc_pushes = build_resolution()
    resolution.set_active_tool(2)
    assert helper.tracking.tracked_spools == []
    assert any("Cannot set active spool" in line for line in helper.logs.lines)


def test_bind_channel_card_uid_binds_the_lanes_stable_uid():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {**TAGGED, "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.bind_channel_card_uid(1, 42)
    assert helper.spoolman.bound_uids == [(42, ["04a1b2c3"])]


def test_bind_channel_card_uid_also_binds_the_spool_identity_both_sides_share():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {**TAGGED, "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3],
                                       "SPOOL_UID": TRAY_UID_BYTES}
    resolution.bind_channel_card_uid(1, 42)
    assert helper.spoolman.bound_uids == [(42, ["04a1b2c3", TRAY_UID_HEX])]


def test_bind_channel_card_uid_refuses_without_a_stable_uid():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = dict(TAGGED)  # no CARD_UID at all
    resolution.bind_channel_card_uid(1, 42)
    assert helper.spoolman.bound_uids == []
    assert any("No stable tag UID" in line for line in helper.logs.lines)


def test_link_spool_puts_the_lane_on_the_spool_it_was_just_linked_to():
    resolution, helper, afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None,
                                       "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.bind_channel_card_uid(1, 42)
    assert helper.holders.spool_holders[1]["SPOOL_ID"] == 42
    assert helper.macros.tool_spool_sets == [("T1", 42)]
    assert afc_pushes == [(1, 42)]
    assert helper.writer.applied_spools == [(1, SPOOLMAN_SPOOL)]
    assert helper.writer.labelled_lanes == [(1, SPOOLMAN_SPOOL)]


def test_link_spool_leaves_the_lane_alone_when_the_reel_belongs_to_another_spool():
    resolution, helper, afc_pushes = build_resolution(uid_bind_holds=False)
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None,
                                       "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.bind_channel_card_uid(1, 42)
    assert helper.holders.spool_holders[1]["SPOOL_ID"] is None
    assert helper.macros.tool_spool_sets == []
    assert afc_pushes == []
    assert helper.writer.applied_spools == []
    assert helper.writer.labelled_lanes == []


def test_add_spool_from_tag_creates_the_spool_and_puts_the_lane_on_it():
    resolution, helper, afc_pushes = build_resolution(registration=REGISTERS_A_NEW_SPOOL)
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None,
                                       "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.add_spool_from_tag(1)
    assert helper.spoolman.registered_infos == [helper.holders.spool_holders[1]]
    assert helper.holders.spool_holders[1]["SPOOL_ID"] == 777
    assert afc_pushes == [(1, 777)]


def test_the_add_names_the_lane_from_the_spool_it_just_made_and_asks_spoolman_nothing_more():
    """A lane sat showing "Matte", the one word Spoolman files a new filament under, until a
    second question to Spoolman came back with the whole name. The spool the add just made
    carries that name already, so the lane is named as the spool is added."""
    resolution, helper, _afc_pushes = build_resolution(registration=REGISTERS_A_NEW_SPOOL)
    helper.spoolman.created_spool = SPOOLMAN_SPOOL
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None,
                                       "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.add_spool_from_tag(1)
    assert helper.writer.applied_spools == [(1, SPOOLMAN_SPOOL)]
    assert helper.writer.labelled_lanes == [(1, SPOOLMAN_SPOOL)]
    assert helper.spoolman.fetched_spool_ids == []


def test_add_spool_from_tag_asks_by_hand_so_the_auto_register_setting_does_not_hold_it_back():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None}
    resolution.add_spool_from_tag(1)
    assert helper.spoolman.asked_by_hand == [True]


def test_add_spool_from_tag_leaves_the_lane_alone_when_spoolman_refuses():
    resolution, helper, afc_pushes = build_resolution(
        registration=REFUSES_TO_REGISTER)
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None,
                                       "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3]}
    resolution.add_spool_from_tag(1)
    assert helper.holders.spool_holders[1]["SPOOL_ID"] is None
    assert afc_pushes == []
    assert any("would not take a new spool for the tag on channel 1" in line
               for line in helper.logs.lines)


def test_a_channel_with_no_tag_on_it_never_becomes_a_new_spool():
    resolution, helper, _afc_pushes = build_resolution()
    helper.holders.spool_holders[1] = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution.add_spool_from_tag(1)
    assert helper.spoolman.registered_infos == []


def test_bind_channel_card_uid_rejects_an_out_of_range_channel():
    resolution, helper, _afc_pushes = build_resolution()
    resolution.bind_channel_card_uid(9, 42)
    assert helper.spoolman.bound_uids == []
    assert any("Channel must be" in line for line in helper.logs.lines)


# The strategy chain itself, driven end to end through the REAL Spoolman against a fake
# Spoolman server. Everything above stubs `resolve_spool`, so the order of the chain
# (`spool_id`, then `uid`, then `sku`) had never actually run. A stock Snapmaker tag is the case
# that depends on it: the firmware's filament struct has no SPOOL_ID field, so the tag arrives
# carrying only a card UID and a SKU, and the UID has to win.

SNAPMAKER_UID_BYTES = [0x04, 0x5B, 0x2C, 0x71, 0x9A, 0x30, 0x80]
SNAPMAKER_UID_HEX = "045b2c719a3080"
SNAPMAKER_SKU = "sm-pla-basic-black"

STOCK_SNAPMAKER_TAG = {
    "VENDOR": "Snapmaker", "MAIN_TYPE": "PLA", "SUB_TYPE": "Basic",
    "ARGB_COLOR": "1D1D1DFF", "SKU": SNAPMAKER_SKU,
    "CARD_UID": SNAPMAKER_UID_BYTES,
}
UID_BOUND_SPOOL = {
    "id": 77,
    "extra": {card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps([SNAPMAKER_UID_HEX]))},
}
SKU_MATCHED_SPOOL = {"id": 31}
UNBOUND_UID_BYTES = [0x04, 0x11, 0x22, 0x33]
# The spool identity both tags of one spool carry (the Bambu tray UID), beside each tag's own UID.
TRAY_UID_BYTES = list(range(0x60, 0x70))
TRAY_UID_HEX = "606162636465666768696a6b6c6d6e6f"
SPOOLMAN_SERVER = {
    ("/api/v1/spool", ""): [SKU_MATCHED_SPOOL, UID_BOUND_SPOOL],
    ("/api/v1/filament", f"article_number={SNAPMAKER_SKU}"):
        [{"id": 9, "article_number": SNAPMAKER_SKU}],
    ("/api/v1/spool", "filament.id=9"): [SKU_MATCHED_SPOOL],
}

# Spoolman filters `article_number` by SUBSTRING: a tag whose SKU is "2" gets back every filament
# whose article number merely contains a 2, and none of them is this spool's filament.
PARTIAL_SKU = "2"
SUBSTRING_MATCHED_FILAMENTS = [
    {"id": 44, "article_number": "34062"},
    {"id": 57, "article_number": "900002"},
]
SUBSTRING_SPOOLMAN_SERVER = {
    ("/api/v1/spool", ""): [SKU_MATCHED_SPOOL, UID_BOUND_SPOOL],
    ("/api/v1/filament", f"article_number={PARTIAL_SKU}"): SUBSTRING_MATCHED_FILAMENTS,
    ("/api/v1/spool", "filament.id=44"): [{"id": 44}],
    ("/api/v1/spool", "filament.id=57"): [{"id": 57}],
}


class FakeWebRequest:
    """What Moonraker hands back to the plugin's callback endpoint."""

    def __init__(self, endpoint, payload):
        self.method = endpoint
        self.params = {"payload": payload, "error": None}
        self.sent = []

    def send(self, response):
        self.sent.append(response)


SPOOL_READ_PATH = "/api/v1/spool/"


class SpoolmanServerWebhooks(RecordingWebhooks):
    """A webhooks that answers a spoolman_proxy call the way the Moonraker proxy would."""

    def __init__(self, printer, spools_by_request):
        super().__init__(printer)
        self.spools_by_request = spools_by_request
        self.requested = []

    def call_remote_method(self, method, **params):
        super().call_remote_method(method, **params)
        if method != "spoolman_proxy":
            return
        request = (params["path"], params["query"])
        self.requested.append(request)
        payload = (self.spools_by_request[request] if request in self.spools_by_request
                   else self._spool_read_by_id(params["path"]))
        self.endpoints[params["cb_endpoint"]](FakeWebRequest(params["cb_endpoint"], payload))

    # Spoolman hands back any spool read by its id, archived or left out of a fixture's list.
    def _spool_read_by_id(self, path):
        spool_id = path.removeprefix(SPOOL_READ_PATH)
        if spool_id == path:
            return []
        return next((spool for spool in self.known_spools() if str(spool.get("id")) == spool_id),
                    [])

    def known_spools(self):
        return [record for answer in self.spools_by_request.values() if isinstance(answer, list)
                for record in answer]


class SpoolmanCreatesWebhooks(SpoolmanServerWebhooks):
    """A Spoolman that answers reads from a fixture and hands every write a new record id."""

    def __init__(self, printer, spools_by_request, refuses=()):
        super().__init__(printer, spools_by_request)
        self.written = []
        self.refuses = refuses
        self.created_spools = []

    def call_remote_method(self, method, **params):
        if params.get("request_method", "GET") == "GET":
            super().call_remote_method(method, **params)
            return
        RecordingWebhooks.call_remote_method(self, method, **params)
        self.requested.append((params["path"], params["query"]))
        self.written.append((params["request_method"], params["path"], params["body"]))
        self.endpoints[params["cb_endpoint"]](
            FakeWebRequest(params["cb_endpoint"], self._created(params["path"]))
        )

    def _created(self, path):
        if path in self.refuses:
            return {}
        record = {"id": 900 + len(self.written)}
        if path == "/api/v1/spool":
            self.created_spools.append(record)
        return record

    def known_spools(self):
        return super().known_spools() + self.created_spools


class SpoolmanHoldsAnswersWebhooks(SpoolmanCreatesWebhooks):
    """A Spoolman still busy with the listed requests: they go out and no answer comes back."""

    def __init__(self, printer, spools_by_request, held_requests, refuses=()):
        super().__init__(printer, spools_by_request, refuses)
        self.held_requests = held_requests
        self.held = []

    def call_remote_method(self, method, **params):
        request = (params.get("request_method"), params.get("path"), params.get("query"))
        if request not in self.held_requests:
            super().call_remote_method(method, **params)
            return
        RecordingWebhooks.call_remote_method(self, method, **params)
        self.held.append(request)


def spoolman_on(webhooks, logs=None, **written_options):
    webhooks.printer.objects["webhooks"] = webhooks
    return Spoolman(webhooks.printer, logs or RecordingLogs(), helper_options(**written_options))


def resolve_each(spoolman, tags):
    resolved = []

    def collect(spool, spoolman_unanswered):
        resolved.append(spool)

    for tag in tags:
        spoolman.resolve_spool(tag, collect)
    return resolved


def resolve_writing_through_real_chain(info, spools_by_request=None, logs=None, **written_options):
    printer = FakePrinter()
    webhooks = SpoolmanCreatesWebhooks(printer, spools_by_request or SPOOLMAN_SERVER)
    printer.objects["webhooks"] = webhooks
    spoolman = Spoolman(printer, logs or RecordingLogs(), helper_options(**written_options))
    resolved = []

    def collect(spool, spoolman_unanswered):
        resolved.append(spool)

    spoolman.resolve_spool(info, collect)
    return resolved, webhooks


def resolve_through_real_chain(info, spools_by_request=None, logs=None, **written_options):
    resolved, webhooks = resolve_writing_through_real_chain(
        info, spools_by_request, logs, **written_options)
    return resolved, webhooks.requested


def test_a_spoolman_that_never_answers_still_reaches_a_verdict_and_says_so():
    printer = FakePrinter()
    printer.objects["webhooks"] = RecordingWebhooks(printer)
    logs = RecordingLogs()
    spoolman = Spoolman(printer, logs)
    verdicts = []

    def collect(spool, spoolman_unanswered):
        verdicts.append((spool, spoolman_unanswered))

    spoolman.resolve_spool({"VENDOR": "ELEGOO", "CARD_UID": UNBOUND_UID_BYTES}, collect)
    assert verdicts == []
    drain_timers(printer.reactor)
    assert verdicts == [(None, True)]
    assert any("Spoolman did not answer" in line for line in logs.lines)


def test_a_candidate_search_no_one_answered_hands_back_no_list_at_all():
    printer = FakePrinter()
    printer.objects["webhooks"] = RecordingWebhooks(printer)
    spoolman = Spoolman(printer, RecordingLogs())
    searches = []
    spoolman.search_candidates(dict(TAGGED), searches.append)
    drain_timers(printer.reactor)
    assert searches == [None]


def test_a_candidate_search_reads_the_whole_inventory_once():
    printer = FakePrinter()
    webhooks = SpoolmanServerWebhooks(printer, {("/api/v1/spool", ""): [SPOOLMAN_SPOOL]})
    printer.objects["webhooks"] = webhooks
    spoolman = Spoolman(printer, RecordingLogs())
    searches = []
    spoolman.search_candidates(dict(TAGGED), searches.append)
    assert webhooks.requested == [("/api/v1/spool", "")]
    assert [spool["id"] for spool in searches[0]] == [104]


def test_a_stock_snapmaker_tag_resolves_by_its_card_uid_before_its_sku():
    resolved, requested = resolve_through_real_chain(STOCK_SNAPMAKER_TAG)
    assert resolved == [UID_BOUND_SPOOL]
    assert ("/api/v1/filament", f"article_number={SNAPMAKER_SKU}") not in requested


def test_a_native_tag_resolves_through_spoolmans_tag_endpoint():
    native_spool = {"id": 88, "tags": [{"uid": SNAPMAKER_UID_HEX}]}
    resolved, requested = resolve_through_real_chain(
        STOCK_SNAPMAKER_TAG,
        {
            ("/api/v1/spool", f"tag={SNAPMAKER_UID_HEX}"): [native_spool],
        },
        tag_storage="native",
    )
    assert resolved == [native_spool]
    assert requested == [("/api/v1/spool", f"tag={SNAPMAKER_UID_HEX}")]


def test_native_binding_posts_to_spoolmans_tag_endpoint():
    printer = FakePrinter()
    webhooks = SpoolmanCreatesWebhooks(printer, {})
    spoolman = spoolman_on(webhooks, tag_storage="native")
    outcomes = []
    spoolman.bind_uids(32, [SNAPMAKER_UID_HEX], outcomes.append)
    assert outcomes == [True]
    assert webhooks.written == [
        ("POST", "/api/v1/spool/32/tag", {"uid": SNAPMAKER_UID_HEX})
    ]


def test_a_tag_whose_uid_is_bound_to_nothing_falls_through_to_its_sku():
    resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0x04, 0x11, 0x22, 0x33]})
    assert resolved == [SKU_MATCHED_SPOOL]
    assert ("/api/v1/filament", f"article_number={SNAPMAKER_SKU}") in requested


def test_a_card_that_failed_the_firmware_signature_check_still_resolves_by_sku():
    # A card the firmware refuses to parse arrives on the blank template, UID all zeroes.
    resolved, _requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0, 0, 0, 0]})
    assert resolved == [SKU_MATCHED_SPOOL]


def test_a_re_randomized_uid_is_never_used_as_the_key():
    # NXP AN10927: a UID starting 0x08 is re-randomized per tap, so it identifies nothing.
    resolved, _requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0x08, 0x5B, 0x2C, 0x71]})
    assert resolved == [SKU_MATCHED_SPOOL]


def test_a_sku_that_only_partially_matches_an_article_number_binds_nothing():
    logs = RecordingLogs()
    resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "SKU": PARTIAL_SKU, "CARD_UID": UNBOUND_UID_BYTES},
        SUBSTRING_SPOOLMAN_SERVER, logs=logs, card_uids_auto_register=True)
    assert resolved == [None]
    assert ("/api/v1/spool", "filament.id=44") not in requested
    assert ("/api/v1/spool", "filament.id=57") not in requested
    assert not [request for request in requested if request[0].startswith("/api/v1/spool/")]
    assert any(f"SKU {PARTIAL_SKU} matches 0 filaments exactly (2 returned)" in line
               for line in logs.lines)


def test_two_filaments_sharing_one_article_number_bind_nothing():
    twins = [{"id": 44, "article_number": PARTIAL_SKU}, {"id": 57, "article_number": PARTIAL_SKU}]
    resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "SKU": PARTIAL_SKU, "CARD_UID": UNBOUND_UID_BYTES},
        {**SUBSTRING_SPOOLMAN_SERVER,
         ("/api/v1/filament", f"article_number={PARTIAL_SKU}"): twins},
        card_uids_auto_register=True)
    assert resolved == [None]
    assert not [request for request in requested if request[1].startswith("filament.id=")]


def test_one_exact_article_number_still_resolves_and_registers_the_card():
    resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": UNBOUND_UID_BYTES}, card_uids_auto_register=True)
    assert resolved == [SKU_MATCHED_SPOOL]
    assert ("/api/v1/spool", "filament.id=9") in requested
    assert ("/api/v1/spool/31", "") in requested


def test_an_article_number_written_in_another_letter_case_still_resolves():
    upper_case_filament = [{"id": 9, "article_number": SNAPMAKER_SKU.upper()}]
    resolved, _requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": UNBOUND_UID_BYTES},
        {**SPOOLMAN_SERVER,
         ("/api/v1/filament", f"article_number={SNAPMAKER_SKU}"): upper_case_filament})
    assert resolved == [SKU_MATCHED_SPOOL]


FIRST_ROLL_SPOOL = {**UID_BOUND_SPOOL, "filament": {"id": 9}}
UNTAGGED_SPOOL = {"id": 32, "filament": {"id": 9}}
SECOND_ROLL_TAG = {**STOCK_SNAPMAKER_TAG, "CARD_UID": UNBOUND_UID_BYTES}
EVERY_SPOOL_TAGGED_SERVER = {
    ("/api/v1/spool", ""): [FIRST_ROLL_SPOOL],
    ("/api/v1/filament", f"article_number={SNAPMAKER_SKU}"):
        [{"id": 9, "article_number": SNAPMAKER_SKU}],
    ("/api/v1/spool", "filament.id=9"): [FIRST_ROLL_SPOOL],
}


SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG = {**SECOND_ROLL_TAG, "SPOOL_UID": TRAY_UID_BYTES}
FIRST_REEL_TRAY_UID_HEX = "505152535455565758595a5b5c5d5e5f"
FIRST_ROLL_SPOOL_WITH_IDENTITY = {
    **FIRST_ROLL_SPOOL,
    "extra": {card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps(
        [SNAPMAKER_UID_HEX, FIRST_REEL_TRAY_UID_HEX]))},
}
EVERY_SPOOL_IDENTIFIED_SERVER = {
    **EVERY_SPOOL_TAGGED_SERVER,
    ("/api/v1/spool", ""): [FIRST_ROLL_SPOOL_WITH_IDENTITY],
    ("/api/v1/spool", "filament.id=9"): [FIRST_ROLL_SPOOL_WITH_IDENTITY],
}


def uids_written_to(written_request):
    _method, _path, body = written_request
    return card_uids.spool_card_uids({"extra": body["extra"]})


@pytest.mark.parametrize("auto_register", [True, False])
def test_a_second_roll_with_a_spool_identity_bound_to_nothing_becomes_a_spool_of_its_own(
        auto_register):
    logs = RecordingLogs()
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, EVERY_SPOOL_IDENTIFIED_SERVER, logs=logs,
        card_uids_auto_register=auto_register)
    assert resolved == [{"id": 901}]
    assert webhooks.written[0] == ("POST", "/api/v1/spool", {"filament_id": 9})
    assert webhooks.written[1][:2] == ("PATCH", "/api/v1/spool/901"), "the new roll's tag is bound"
    assert uids_written_to(webhooks.written[1]) == ["04112233", TRAY_UID_HEX]
    assert not [path for _, path, _ in webhooks.written if path == "/api/v1/spool/77"]
    assert any("is now Spoolman spool 901" in line for line in logs.lines)


@pytest.mark.parametrize("auto_register", [True, False])
def test_a_tag_with_no_spool_identity_never_gets_a_spool_beside_the_tagged_ones(auto_register):
    logs = RecordingLogs()
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_TAG, EVERY_SPOOL_TAGGED_SERVER, logs=logs,
        card_uids_auto_register=auto_register)
    assert resolved == [None]
    assert webhooks.written == []
    assert any("may be the other side" in line for line in logs.lines)


@pytest.mark.parametrize("auto_register", [True, False])
def test_the_other_side_of_a_spool_bound_before_its_identity_was_read_never_becomes_a_new_spool(
        auto_register):
    logs = RecordingLogs()
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, EVERY_SPOOL_TAGGED_SERVER, logs=logs,
        card_uids_auto_register=auto_register)
    assert resolved == [None]
    assert webhooks.written == []
    assert any("may be the other side" in line for line in logs.lines)


BOTH_SIDES_SIDE_A_HEX = "04a1b2c3"
SPOOL_BOUND_BY_ITS_FIRST_SIDE = {
    "id": 78, "filament": {"id": 9},
    "extra": {card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps(
        [BOTH_SIDES_SIDE_A_HEX, TRAY_UID_HEX]))},
}
FIRST_SIDE_BOUND_SERVER = {
    **EVERY_SPOOL_TAGGED_SERVER,
    ("/api/v1/spool", ""): [SPOOL_BOUND_BY_ITS_FIRST_SIDE],
    ("/api/v1/spool", "filament.id=9"): [SPOOL_BOUND_BY_ITS_FIRST_SIDE],
}
OTHER_SIDE_TAG = {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0x04, 0x99, 0x88, 0x77],
                  "SPOOL_UID": TRAY_UID_BYTES}


@pytest.mark.parametrize("auto_register, written_paths", [
    (False, []),
    (True, ["/api/v1/spool/78"]),
])
def test_the_other_side_of_a_spool_finds_the_spool_its_first_side_was_bound_to(
        auto_register, written_paths):
    resolved, webhooks = resolve_writing_through_real_chain(
        OTHER_SIDE_TAG, FIRST_SIDE_BOUND_SERVER, card_uids_auto_register=auto_register)
    assert resolved == [SPOOL_BOUND_BY_ITS_FIRST_SIDE]
    assert [path for _, path, _ in webhooks.written] == written_paths
    assert [uids_written_to(request) for request in webhooks.written] == [
        [BOTH_SIDES_SIDE_A_HEX, TRAY_UID_HEX, "04998877"] for _path in written_paths]


def test_a_spool_bound_before_its_identity_was_read_is_given_it_with_auto_bind_on():
    resolved, webhooks = resolve_writing_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "SPOOL_UID": TRAY_UID_BYTES}, card_uids_auto_register=True)
    assert resolved == [UID_BOUND_SPOOL]
    assert [path for _, path, _ in webhooks.written] == ["/api/v1/spool/77"]
    assert uids_written_to(webhooks.written[0]) == [SNAPMAKER_UID_HEX, TRAY_UID_HEX]


@pytest.mark.parametrize("tag, written_options", [
    ({**STOCK_SNAPMAKER_TAG, "CARD_UID": [0, 0, 0, 0]}, {}),
    (SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, {"register_from_tag": False}),
])
def test_a_roll_no_spool_can_be_made_for_is_never_tracked_as_another_rolls_spool(
        tag, written_options):
    resolved, webhooks = resolve_writing_through_real_chain(
        tag, EVERY_SPOOL_IDENTIFIED_SERVER, **written_options)
    assert resolved == [None]
    assert webhooks.written == []


@pytest.mark.parametrize("filament_spools", [
    [FIRST_ROLL_SPOOL, UNTAGGED_SPOOL],
    [UNTAGGED_SPOOL, FIRST_ROLL_SPOOL],
])
def test_a_tag_bound_to_nothing_takes_the_filaments_untagged_spool(filament_spools):
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_TAG,
        {**EVERY_SPOOL_TAGGED_SERVER, ("/api/v1/spool", "filament.id=9"): filament_spools},
        card_uids_auto_register=True)
    assert resolved == [UNTAGGED_SPOOL]
    assert [path for _, path, _ in webhooks.written] == ["/api/v1/spool/32"]


def test_a_spool_taken_by_sku_alone_says_another_roll_would_share_it_with_auto_bind_off():
    logs = RecordingLogs()
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_TAG,
        {**EVERY_SPOOL_TAGGED_SERVER, ("/api/v1/spool", "filament.id=9"): [UNTAGGED_SPOOL]},
        logs=logs, card_uids_auto_register=False)
    assert resolved == [UNTAGGED_SPOOL]
    assert webhooks.written == []
    assert any("another roll of SKU" in line and "SH_BIND_CARD_UID" in line
               for line in logs.lines)


UNTAGGED_SPOOL_SERVER = {
    **EVERY_SPOOL_TAGGED_SERVER,
    ("/api/v1/spool", "filament.id=9"): [FIRST_ROLL_SPOOL, UNTAGGED_SPOOL],
}
BIND_ONTO_THE_UNTAGGED_SPOOL = ("PATCH", "/api/v1/spool/32", "")
OTHER_NEW_ROLL_TAG = {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0x04, 0x44, 0x55, 0x66],
                      "SPOOL_UID": list(range(0x70, 0x80))}


def test_two_new_rolls_resolving_at_once_never_share_the_untagged_spool():
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(),
        {**EVERY_SPOOL_IDENTIFIED_SERVER,
         ("/api/v1/spool", "filament.id=9"): [FIRST_ROLL_SPOOL_WITH_IDENTITY, UNTAGGED_SPOOL]},
        {BIND_ONTO_THE_UNTAGGED_SPOOL})
    spoolman = spoolman_on(webhooks, card_uids_auto_register=True)
    resolved = resolve_each(spoolman, [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, OTHER_NEW_ROLL_TAG])
    assert resolved == [UNTAGGED_SPOOL, {"id": 901}]


def test_the_same_roll_resolving_again_before_its_bind_lands_keeps_its_one_spool():
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(), UNTAGGED_SPOOL_SERVER, {BIND_ONTO_THE_UNTAGGED_SPOOL})
    spoolman = spoolman_on(webhooks, card_uids_auto_register=True)
    resolved = resolve_each(spoolman, [SECOND_ROLL_TAG, SECOND_ROLL_TAG])
    assert resolved == [UNTAGGED_SPOOL, UNTAGGED_SPOOL]
    assert webhooks.held == [BIND_ONTO_THE_UNTAGGED_SPOOL]
    assert webhooks.written == []


def test_a_new_roll_spoolman_would_not_make_a_spool_for_is_said_on_the_console():
    logs = RecordingLogs()
    webhooks = SpoolmanCreatesWebhooks(
        FakePrinter(), EVERY_SPOOL_IDENTIFIED_SERVER, refuses=("/api/v1/spool",))
    resolved = resolve_each(spoolman_on(webhooks, logs), [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG])
    assert resolved == [None]
    assert any("did not make a spool for this new roll" in line for line in logs.lines)


CREATE_SPOOL = ("POST", "/api/v1/spool", "")


class SpoolmanAnswersLaterWebhooks(SpoolmanHoldsAnswersWebhooks):
    """A Spoolman that answers the held requests only when the test lets it."""

    def __init__(self, printer, spools_by_request, held_requests, refuses=()):
        super().__init__(printer, spools_by_request, held_requests, refuses)
        self.held_calls = []

    def call_remote_method(self, method, **params):
        super().call_remote_method(method, **params)
        request = (params.get("request_method"), params.get("path"), params.get("query"))
        if request in self.held_requests:
            self.held_calls.append((method, params))

    def answer_held(self):
        calls_to_answer, self.held_calls = self.held_calls, []
        for method, params in calls_to_answer:
            SpoolmanCreatesWebhooks.call_remote_method(self, method, **params)


def test_the_same_new_roll_resolving_twice_before_its_spool_lands_gets_one_spool():
    webhooks = SpoolmanAnswersLaterWebhooks(
        FakePrinter(), EVERY_SPOOL_IDENTIFIED_SERVER, {CREATE_SPOOL})
    spoolman = spoolman_on(webhooks)
    resolved = resolve_each(
        spoolman, [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG])
    assert webhooks.held == [CREATE_SPOOL], "one spool is asked for, not two"
    webhooks.answer_held()
    assert resolved == [{"id": 901}, {"id": 901}]
    assert [request[:2] for request in webhooks.written] == [
        ("POST", "/api/v1/spool"), ("PATCH", "/api/v1/spool/901")]


def test_a_new_roll_spoolman_refuses_a_spool_for_leaves_every_waiting_read_unresolved():
    webhooks = SpoolmanAnswersLaterWebhooks(
        FakePrinter(), EVERY_SPOOL_IDENTIFIED_SERVER, {CREATE_SPOOL}, refuses=("/api/v1/spool",))
    spoolman = spoolman_on(webhooks)
    resolved = resolve_each(
        spoolman, [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG])
    webhooks.answer_held()
    assert resolved == [None, None]
    assert [request[:2] for request in webhooks.written] == [("POST", "/api/v1/spool")]


LIST_EVERY_SPOOL = ("GET", "/api/v1/spool", "")


class SpoolmanDropsWebhooks(SpoolmanCreatesWebhooks):
    """A Spoolman whose connection drops when one request goes out once more than it is answered."""

    def __init__(self, printer, spools_by_request, dropped_request, times_answered):
        super().__init__(printer, spools_by_request)
        self.dropped_request = dropped_request
        self.times_answered = times_answered

    def call_remote_method(self, method, **params):
        request = (params.get("request_method", "GET"), params.get("path"), params.get("query"))
        if request == self.dropped_request:
            self.times_answered -= 1
        if self.times_answered < 0:
            raise gcode.CommandError("No active connections")
        super().call_remote_method(method, **params)


# A bind lists every spool before it writes, so a drop at that listing is a bind that cannot be
# sent. The tag's UID lookup lists them first, and the SKU path's search for its owner again.
@pytest.mark.parametrize("tag, spoolman_server, dropped_request, times_answered, found_spool", [
    (SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, EVERY_SPOOL_IDENTIFIED_SERVER, LIST_EVERY_SPOOL, 2,
     {"id": 901}),
    (SECOND_ROLL_TAG, {**EVERY_SPOOL_TAGGED_SERVER,
                       ("/api/v1/spool", "filament.id=9"): [UNTAGGED_SPOOL]},
     LIST_EVERY_SPOOL, 2, UNTAGGED_SPOOL),
    ({**STOCK_SNAPMAKER_TAG, "SPOOL_UID": TRAY_UID_BYTES}, SPOOLMAN_SERVER,
     LIST_EVERY_SPOOL, 1, UID_BOUND_SPOOL),
], ids=["new roll", "untagged spool", "other side"])
def test_a_found_spool_answers_its_read_even_when_tying_its_tags_cannot_be_sent(
        tag, spoolman_server, dropped_request, times_answered, found_spool):
    webhooks = SpoolmanDropsWebhooks(
        FakePrinter(), spoolman_server, dropped_request, times_answered)
    resolved = resolve_each(spoolman_on(webhooks, card_uids_auto_register=True), [tag])
    assert resolved == [found_spool]
    assert webhooks.times_answered < 0, "the drop happened"


def test_a_new_rolls_spool_made_after_the_spools_were_listed_answers_its_next_read():
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(), EVERY_SPOOL_IDENTIFIED_SERVER, {("PATCH", "/api/v1/spool/901", "")})
    spoolman = spoolman_on(webhooks)
    resolved = resolve_each(
        spoolman, [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG, SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG])
    assert [spool_id_of_resolution(spool) for spool in resolved] == [901, 901]
    assert [request[:2] for request in webhooks.written] == [("POST", "/api/v1/spool")]


def test_a_spool_tracked_by_sku_only_is_said_once_not_on_every_read():
    logs = RecordingLogs()
    webhooks = SpoolmanCreatesWebhooks(
        FakePrinter(),
        {**EVERY_SPOOL_TAGGED_SERVER, ("/api/v1/spool", "filament.id=9"): [UNTAGGED_SPOOL]})
    resolved = resolve_each(
        spoolman_on(webhooks, logs, card_uids_auto_register=False),
        [SECOND_ROLL_TAG, SECOND_ROLL_TAG])
    assert resolved == [UNTAGGED_SPOOL, UNTAGGED_SPOOL]
    assert len([line for line in logs.lines if "another roll of SKU" in line]) == 1


def test_a_spool_learning_its_identity_counts_as_identified_before_that_bind_lands():
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(), EVERY_SPOOL_TAGGED_SERVER, {("PATCH", "/api/v1/spool/77", "")})
    spoolman = spoolman_on(webhooks, card_uids_auto_register=True)
    resolved = resolve_each(
        spoolman, [{**STOCK_SNAPMAKER_TAG, "SPOOL_UID": TRAY_UID_BYTES}, OTHER_NEW_ROLL_TAG])
    assert resolved == [FIRST_ROLL_SPOOL, {"id": 901}]


def test_each_roll_tracked_on_a_spool_by_sku_only_is_said_on_the_console():
    logs = RecordingLogs()
    webhooks = SpoolmanCreatesWebhooks(
        FakePrinter(),
        {**EVERY_SPOOL_TAGGED_SERVER, ("/api/v1/spool", "filament.id=9"): [UNTAGGED_SPOOL]})
    resolved = resolve_each(
        spoolman_on(webhooks, logs, card_uids_auto_register=False),
        [SECOND_ROLL_TAG, OTHER_NEW_ROLL_TAG])
    assert resolved == [UNTAGGED_SPOOL, UNTAGGED_SPOOL]
    assert len([line for line in logs.lines if "another roll of SKU" in line]) == 2


def test_a_tag_with_no_stable_uid_is_not_blamed_on_the_other_side_of_a_spool():
    logs = RecordingLogs()
    resolved, _webhooks = resolve_writing_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0, 0, 0, 0]}, EVERY_SPOOL_TAGGED_SERVER, logs=logs)
    assert resolved == [None]
    assert not [line for line in logs.lines if "other side" in line]
    assert any("no stable UID" in line for line in logs.lines)


def test_a_refused_bind_names_only_the_uid_another_spool_holds():
    logs = RecordingLogs()
    tray_owner = {"id": 79, "extra": {card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps(
        [TRAY_UID_HEX]))}}
    webhooks = SpoolmanCreatesWebhooks(
        FakePrinter(), {("/api/v1/spool", ""): [UNTAGGED_SPOOL, tray_owner]})
    outcomes = []
    spoolman_on(webhooks, logs).bind_uids(32, ["04112233", TRAY_UID_HEX], outcomes.append)
    assert outcomes == [False]
    assert webhooks.written == []
    assert any(f"UID {TRAY_UID_HEX} already assigned to spool 79" in line
               for line in logs.lines)
    assert not [line for line in logs.lines if "04112233" in line and "assigned" in line]


def test_binding_an_archived_spool_keeps_its_other_extra_fields():
    archived_spool = {"id": 32, "archived": True, "extra": {"variant": '"Silk"'}}
    webhooks = SpoolmanCreatesWebhooks(FakePrinter(), {
        ("/api/v1/spool", ""): [FIRST_ROLL_SPOOL],
        ("/api/v1/spool/32", ""): archived_spool,
    })
    outcomes = []
    spoolman_on(webhooks).bind_uids(32, ["04112233"], outcomes.append)
    assert outcomes == [True]
    method, path, body = webhooks.written[0]
    assert (method, path) == ("PATCH", "/api/v1/spool/32")
    assert body["extra"]["variant"] == '"Silk"', "the bind must not wipe the archived extra"
    assert "04112233" in body["extra"][card_uids.CARD_UIDS_FIELD]


def test_a_spool_spoolman_cannot_hand_back_is_left_unbound():
    webhooks = SpoolmanCreatesWebhooks(FakePrinter(), {("/api/v1/spool", ""): []})
    outcomes = []
    spoolman_on(webhooks).bind_uids(32, ["04112233"], outcomes.append)
    assert outcomes == [False]
    assert webhooks.written == []


NEW_ROLL_SPOOL = {"id": 901, "filament": {"id": 9}}


def test_a_new_rolls_spool_is_never_taken_by_another_roll_before_its_bind_lands():
    spoolman_server = dict(EVERY_SPOOL_IDENTIFIED_SERVER)
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(), spoolman_server, {("PATCH", "/api/v1/spool/901", "")})
    spoolman = spoolman_on(webhooks)
    resolved = resolve_each(spoolman, [SECOND_ROLL_WITH_SPOOL_IDENTITY_TAG])
    every_spool_listed = [FIRST_ROLL_SPOOL_WITH_IDENTITY, NEW_ROLL_SPOOL]
    spoolman_server[("/api/v1/spool", "")] = every_spool_listed
    spoolman_server[("/api/v1/spool", "filament.id=9")] = every_spool_listed
    resolved += resolve_each(spoolman, [OTHER_NEW_ROLL_TAG])
    assert resolved == [{"id": 901}, {"id": 902}]


ONE_REEL_SIDE_TAG = {**STOCK_SNAPMAKER_TAG, "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3],
                     "SPOOL_UID": TRAY_UID_BYTES}
SPOOL_OF_THE_TAG = {"id": 78, "filament": {"id": 9}, "extra": {
    card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps([BOTH_SIDES_SIDE_A_HEX]))}}
SPOOL_OF_THE_REEL = {"id": 79, "filament": {"id": 9}, "extra": {
    card_uids.CARD_UIDS_FIELD: json.dumps(json.dumps([TRAY_UID_HEX]))}}


def test_one_reel_found_on_two_spools_is_said_once_and_never_bound_to_both():
    logs = RecordingLogs()
    webhooks = SpoolmanCreatesWebhooks(
        FakePrinter(), {("/api/v1/spool", ""): [SPOOL_OF_THE_TAG, SPOOL_OF_THE_REEL]})
    spoolman = spoolman_on(webhooks, logs, card_uids_auto_register=True)
    resolved = resolve_each(spoolman, [ONE_REEL_SIDE_TAG, ONE_REEL_SIDE_TAG])
    assert resolved == [SPOOL_OF_THE_TAG, SPOOL_OF_THE_TAG]
    assert webhooks.written == []
    assert webhooks.requested.count(("/api/v1/spool", "")) == 2, "one inventory read per read"
    assert len([line for line in logs.lines if "Spools 78 and 79" in line]) == 1


def test_a_roll_with_no_spool_identity_is_said_once_not_on_every_read():
    logs = RecordingLogs()
    webhooks = SpoolmanCreatesWebhooks(FakePrinter(), EVERY_SPOOL_TAGGED_SERVER)
    resolved = resolve_each(spoolman_on(webhooks, logs), [SECOND_ROLL_TAG, SECOND_ROLL_TAG])
    assert resolved == [None, None]
    assert len([line for line in logs.lines if "may be the other side" in line]) == 1


def test_with_spool_making_off_no_tag_is_blamed_for_the_spool_not_made():
    logs = RecordingLogs()
    resolved, webhooks = resolve_writing_through_real_chain(
        SECOND_ROLL_TAG, EVERY_SPOOL_TAGGED_SERVER, logs=logs, register_from_tag=False)
    assert resolved == [None]
    assert webhooks.written == []
    assert not [line for line in logs.lines if "may be the other side" in line]
    assert any("none is this one" in line for line in logs.lines)


def test_a_bind_spoolman_never_listed_the_spools_for_leaves_the_spool_untouched():
    webhooks = SpoolmanHoldsAnswersWebhooks(
        FakePrinter(), UNTAGGED_SPOOL_SERVER, {("GET", "/api/v1/spool", "")})
    spoolman = spoolman_on(webhooks)
    outcomes = []
    spoolman.bind_uids(32, ["04112233"], outcomes.append)
    drain_timers(webhooks.printer.reactor)
    assert outcomes == [False]
    assert webhooks.written == []


def test_a_tag_already_bound_elsewhere_resolves_to_its_spool_whatever_the_chain_order():
    resolved, webhooks = resolve_writing_through_real_chain(
        STOCK_SNAPMAKER_TAG, card_uids_strategy="sku", card_uids_auto_register=True)
    assert resolved == [UID_BOUND_SPOOL]
    assert webhooks.written == []


def test_a_sku_is_sent_to_spoolman_url_encoded():
    _resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "SKU": "PLA+ BASIC&X", "CARD_UID": UNBOUND_UID_BYTES})
    assert ("/api/v1/filament", "article_number=PLA%2B%20BASIC%26X") in requested


def test_a_spool_id_on_the_tag_still_wins_over_both():
    resolved, requested = resolve_through_real_chain({**STOCK_SNAPMAKER_TAG, "SPOOL_ID": 104})
    assert resolved == [104]
    assert requested == []


def test_a_lane_parked_on_a_dead_spoolman_re_resolves_when_the_connection_comes_up():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, spoolman_unanswered=True)
    helper.holders.spool_holders[2] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(2)
    assert resolution.channels_awaiting_spoolman == {2}
    helper.spoolman.resolve_result = SPOOLMAN_SPOOL
    helper.spoolman.spoolman_unanswered = False
    resolution.retry_lanes_awaiting_spoolman()
    assert helper.macros.tool_spool_sets[-1] == ("T2", 104)
    assert resolution.channels_awaiting_spoolman == set()


def test_a_tag_that_matched_nothing_with_spoolman_answering_is_not_parked():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, registration=REFUSES_TO_REGISTER)
    helper.holders.spool_holders[1] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(1)
    assert resolution.channels_awaiting_spoolman == set()


def test_the_connected_endpoint_is_the_one_the_moonraker_proxy_pushes():
    proxy_source = (
        Path(__file__).resolve().parents[1] / "files" / "moonraker" / "spoolman_proxy.py"
    ).read_text()
    assert SPOOLMAN_CONNECTED_ENDPOINT in proxy_source


# Debug output is what a user pastes into a bug report. The inventory a tag was matched against is
# every spool they own, and burying the one lane being debugged under it is what these guard.
INVENTORY_ONLY_SPOOL = {"id": 63, "comment": "a spool only the inventory knows about"}


def test_debug_output_never_dumps_the_inventory_a_tag_was_matched_against():
    logs = RecordingLogs()
    inventory_server = {
        **SPOOLMAN_SERVER,
        ("/api/v1/spool", ""): [SKU_MATCHED_SPOOL, UID_BOUND_SPOOL, INVENTORY_ONLY_SPOOL],
    }
    resolved, requested = resolve_through_real_chain(
        {**STOCK_SNAPMAKER_TAG, "CARD_UID": UNBOUND_UID_BYTES}, inventory_server, logs=logs)
    assert resolved == [SKU_MATCHED_SPOOL]
    assert ("/api/v1/spool", "") in requested
    assert not any(INVENTORY_ONLY_SPOOL["comment"] in line for line in logs.lines)
    assert any("3 records" in line for line in logs.lines)


def test_an_unresolved_lane_logs_its_own_payload_and_what_was_read_from_it():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None)
    helper.holders.spool_holders[0] = {
        **TAGGED, "SPOOL_ID": None, "CARD_UID": [0x04, 0xA1, 0xB2, 0xC3], "VENDOR_TAG": "x1"}
    resolution.apply_spool_for_extruder(0)
    evidence = [line for line in helper.logs.debug_lines if "Unresolved tag on channel 0" in line]
    assert len(evidence) == 1
    said = evidence[0]
    assert '"ARGB_COLOR": "1D6C6AFF"' in said
    assert '"CARD_UID": [4, 161, 178, 195]' in said
    assert "#1D6C6A" in said
    assert "VENDOR_TAG->x1" in said
    assert "card uid: 04a1b2c3" in said


def test_an_unanswered_lane_still_logs_its_own_payload():
    resolution, helper, _afc_pushes = build_resolution(
        resolve_result=None, spoolman_unanswered=True)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert any("Unresolved tag on channel 0" in line for line in helper.logs.debug_lines)


def test_a_lane_with_no_tag_logs_no_tag_evidence():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=None)
    untagged = {"VENDOR": "NONE", "MAIN_TYPE": "", "SPOOL_ID": None}
    resolution._report_unresolved_tag(0, untagged, spoolman_unanswered=False)
    assert not any("Unresolved tag" in line for line in helper.logs.lines)


def test_a_resolved_lane_logs_no_tag_evidence():
    resolution, helper, _afc_pushes = build_resolution(resolve_result=SPOOLMAN_SPOOL)
    helper.holders.spool_holders[0] = {**TAGGED, "SPOOL_ID": None}
    resolution.apply_spool_for_extruder(0)
    assert not any("Unresolved tag" in line for line in helper.logs.lines)


class LateSpoolman(RecordingSpoolman):
    """A Spoolman whose answers wait until the test lets them through, like the real HTTP one."""

    def __init__(self, **spoolman_traits):
        super().__init__(**spoolman_traits)
        self.waiting_answers = []

    def resolve_spool(self, info, callback):
        self.resolved_infos.append(info)
        self.waiting_answers.append(lambda: callback(self.resolve_result, False))

    def fetch_spool(self, spool_id, on_spool):
        self.fetched_spool_ids.append(spool_id)
        self.waiting_answers.append(lambda: on_spool(SPOOLMAN_SPOOL))

    def answer_all(self):
        answers, self.waiting_answers = self.waiting_answers, []
        for answer in answers:
            answer()


def build_late_resolution():
    resolution, helper, afc_pushes = build_resolution()
    helper.spoolman = resolution.spoolman = LateSpoolman()
    return resolution, helper, afc_pushes


def test_a_spool_answer_that_lands_after_the_lane_was_cleared_writes_nothing():
    # Live on lane 4: the unload re-sent the old tag, the bind asked Spoolman for the spool, the
    # clear came first, and the answer then wrote the old spool back onto the empty lane.
    resolution, helper, _afc_pushes = build_late_resolution()
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.spoolman.answer_all()
    helper.holders.clear_channel(3)
    helper.spoolman.answer_all()
    assert helper.writer.applied_spools == []


def test_a_tag_answer_that_lands_after_the_lane_was_cleared_binds_nothing():
    resolution, helper, afc_pushes = build_late_resolution()
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.holders.clear_channel(3)
    helper.spoolman.answer_all()
    assert helper.macros.tool_spool_sets == [("T3", None)]
    assert afc_pushes == [(3, None)]
    assert helper.spoolman.fetched_spool_ids == []


def test_a_tag_answer_for_a_tag_that_was_replaced_binds_nothing():
    resolution, helper, _afc_pushes = build_late_resolution()
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.holders.spool_holders[3] = {**TAGGED, "SPOOL_ID": 205}
    helper.spoolman.answer_all()
    assert helper.macros.tool_spool_sets == []


def test_a_hand_pick_answer_that_lands_after_the_lane_was_cleared_writes_nothing():
    resolution, helper, _afc_pushes = build_late_resolution()
    resolution.reapply_preserved_pick(1, 55)
    helper.holders.clear_channel(1)
    helper.spoolman.answer_all()
    assert helper.writer.applied_spools == []


def test_a_late_spool_answer_on_a_lane_nobody_cleared_is_still_written():
    resolution, helper, _afc_pushes = build_late_resolution()
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.spoolman.answer_all()
    helper.spoolman.answer_all()
    assert helper.writer.applied_spools == [(3, SPOOLMAN_SPOOL)]


def test_a_spool_answer_that_lands_after_the_lane_reported_empty_writes_nothing():
    resolution, helper, _afc_pushes = build_late_resolution()
    helper.holders.lane_has_filament = lambda channel: False
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.spoolman.answer_all()
    helper.holders.store_channel_report(3, None)
    helper.spoolman.answer_all()
    assert helper.writer.applied_spools == []


def test_a_spool_answer_for_a_tag_that_was_replaced_writes_nothing():
    resolution, helper, _afc_pushes = build_late_resolution()
    helper.holders.spool_holders[3] = dict(TAGGED)
    resolution.apply_spool_for_extruder(3)
    helper.spoolman.answer_all()
    helper.holders.store_channel_report(3, {**TAGGED, "SPOOL_ID": 205})
    helper.spoolman.answer_all()
    assert helper.writer.applied_spools == []
