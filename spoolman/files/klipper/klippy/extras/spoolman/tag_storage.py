"""Helpers for selecting Spoolman's tag storage and reading native tag records."""

from . import card_uids

CARD_UID_STORAGE = "card_uids"
NATIVE_TAG_STORAGE = "native"
KNOWN_TAG_STORAGES = (CARD_UID_STORAGE, NATIVE_TAG_STORAGE)
DEFAULT_TAG_STORAGE = CARD_UID_STORAGE


def parse_tag_storage(value, default=DEFAULT_TAG_STORAGE):
    """Return a supported tag storage name, or the default for unknown input."""
    storage = str(value or "").strip().lower()
    return storage if storage in KNOWN_TAG_STORAGES else default


def storage_uids(filament_info, storage):
    """Return the UIDs that belong in the selected Spoolman tag store."""
    if storage == NATIVE_TAG_STORAGE:
        tag_uid = card_uids.tag_uid(filament_info)
        return [tag_uid] if tag_uid else []
    return card_uids.binding_uids(filament_info)


def native_tag_uids(spool):
    """Return the native tag UIDs attached to a Spoolman spool."""
    tags = spool.get("tags") if isinstance(spool, dict) else None
    if not isinstance(tags, list):
        return []
    native_uids = []
    for tag in tags:
        if not isinstance(tag, dict) or not tag.get("uid"):
            continue
        uid = card_uids.canonical_uid(tag["uid"])
        if uid:
            native_uids.append(uid)
    return native_uids


def spool_has_native_tag(spool, uid):
    """Whether a spool carries the given native tag UID."""
    return card_uids.canonical_uid(uid) in native_tag_uids(spool)


def match_spool_by_native_tag(spools, uid):
    """Return the first spool carrying a native tag UID."""
    if not uid or not isinstance(spools, list):
        return None
    return next((spool for spool in spools if spool_has_native_tag(spool, uid)), None)


def stored_uids(spool, storage):
    """Return the UIDs stored on a spool in the selected store."""
    if storage == NATIVE_TAG_STORAGE:
        return native_tag_uids(spool)
    return card_uids.spool_card_uids(spool)


def match_spool_by_storage_uids(spools, uids, storage):
    """Return the first spool carrying one of the selected storage UIDs."""
    for uid in uids:
        for spool in spools or []:
            if card_uids.canonical_uid(uid) in stored_uids(spool, storage):
                return spool
    return None


def first_untagged_spool(spools, storage):
    """Return the first spool with no tag in the selected store."""
    return next((spool for spool in spools if not stored_uids(spool, storage)), None)


def uid_bound_elsewhere(spools, uids, spool_id, storage):
    """Return a selected-store UID owned by a different spool, if any."""
    for uid in uids:
        owner = match_spool_by_storage_uids(spools, [uid], storage)
        if owner and owner.get("id") != spool_id:
            return uid, owner
    return None


def uids_missing_from_spool(spool, uids, storage):
    """Return selected-store UIDs absent from a spool."""
    stored = stored_uids(spool, storage)
    return [uid for uid in uids if card_uids.canonical_uid(uid) not in stored]
