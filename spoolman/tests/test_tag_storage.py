from spoolman.card_uids import binding_uids
from spoolman.tag_storage import (
    CARD_UID_STORAGE,
    DEFAULT_TAG_STORAGE,
    NATIVE_TAG_STORAGE,
    first_untagged_spool,
    match_spool_by_storage_uids,
    native_tag_uids,
    parse_tag_storage,
    spool_has_native_tag,
    storage_uids,
    uid_bound_elsewhere,
    uids_missing_from_spool,
)

TAG_UID = "04a1b2c3"


def _spool(spool_id, tags=None, extra=None):
    return {"id": spool_id, "tags": tags or [], "extra": extra or {}}


def test_tag_storage_defaults_to_legacy_card_uids():
    assert parse_tag_storage("") == DEFAULT_TAG_STORAGE
    assert parse_tag_storage("native") == NATIVE_TAG_STORAGE
    assert parse_tag_storage("unknown") == CARD_UID_STORAGE


def test_native_storage_uses_only_the_physical_card_uid():
    filament_info = {"CARD_UID": [0x04, 0xA1, 0xB2, 0xC3], "SPOOL_UID": list(range(0x60, 0x70))}
    assert storage_uids(filament_info, NATIVE_TAG_STORAGE) == [TAG_UID]
    assert storage_uids(filament_info, CARD_UID_STORAGE) == binding_uids(filament_info)


def test_native_tags_are_normalized_and_matched():
    spool = _spool(7, [{"uid": "04:A1:B2:C3"}, {"uid": "DEAD-BEEF"}])
    assert native_tag_uids(spool) == [TAG_UID, "deadbeef"]
    assert spool_has_native_tag(spool, TAG_UID)
    assert match_spool_by_storage_uids([spool], [TAG_UID], NATIVE_TAG_STORAGE) == spool


def test_storage_helpers_keep_native_tags_separate_from_card_uids():
    native_spool = _spool(7, [{"uid": TAG_UID}])
    legacy_spool = _spool(8, extra={"card_uids": '"[\\"deadbeef\\"]"'})
    assert match_spool_by_storage_uids(
        [native_spool, legacy_spool], ["deadbeef"], NATIVE_TAG_STORAGE
    ) is None
    assert first_untagged_spool([native_spool, legacy_spool], NATIVE_TAG_STORAGE) == legacy_spool
    assert uids_missing_from_spool(native_spool, [TAG_UID, "deadbeef"], NATIVE_TAG_STORAGE) == [
        "deadbeef"
    ]
    assert uid_bound_elsewhere([native_spool], [TAG_UID], 8, NATIVE_TAG_STORAGE) == (
        TAG_UID,
        native_spool,
    )
