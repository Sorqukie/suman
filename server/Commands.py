import json
import os
import struct
import random
import time

from bitreader import BitReader
from constants import GearType, class_3, PowerType, Game, class_119, PET_TYPES, get_egg_id
from BitBuffer import BitBuffer
from globals import build_start_skit_packet
from missions import get_mission_extra, get_mission_by_dungeon, get_mission_def
from accounts import save_characters
from globals import send_gold_reward, send_gear_reward, send_hp_update, send_material_reward, GS, send_npc_dialog, send_consumable_reward, send_charm_reward, send_mount_reward, send_dye_reward, send_new_pet_packet, get_npc_props
from game_data import get_random_gear_id
from data.npc_chats import NPC_CHATS
from data.custom_npc_dialogues import CUSTOM_DIALOGUES

# Special statue talks: keep these 4 statues isolated from mission/skit flow.
SPECIAL_STATUE_LEVELS = {"SwampRoadNorth", "SwampRoadNorthHard"}

# Direct IDs from static level files and patched client packets.
SPECIAL_STATUE_BY_ID = {
    # SwampRoadNorth
    1782341: "LuBu",       # Special_Halloween_Statue_Third
    2110021: "Clintt",     # Special_Halloween_Statue_First
    2044485: "PurpleRed",  # Special_Halloween_Statue_Second
    2175557: "JeromeLin",  # Special_Halloween_Statue_Fourth
    # SwampRoadNorthHard
    1788422: "LuBu",       # Special_Halloween_Statue_ThirdHard
    2116102: "Clintt",     # Special_Halloween_Statue_FirstHard
    2050566: "PurpleRed",  # Special_Halloween_Statue_SecondHard
    2181638: "JeromeLin",  # Special_Halloween_Statue_FourthHard
    # Patched packet IDs observed from client
    1808346: "LuBu",
    2136026: "Clintt",
    2070490: "PurpleRed",
    2201562: "JeromeLin",
    # Client-spawn IDs observed in remapped sessions (2026-02-22)
    59060875: "LuBu",
    59388555: "Clintt",
    59323019: "PurpleRed",
    59454091: "JeromeLin",
    # Additional remapped IDs observed on 2026-02-22 (PalokHard crossover cases)
    42628949: "LuBu",
    43022165: "JeromeLin",
    # Remapped IDs observed on 2026-02-23 (SwampRoadNorthHard zone-change sessions)
    34684859: "LuBu",
    34947003: "PurpleRed",
    35012539: "Clintt",
    35078075: "JeromeLin",
}

SPECIAL_STATUE_BY_PREFIX = {
    0x001B: "LuBu",       # Third
    0x0020: "Clintt",     # First
    0x001F: "PurpleRed",  # Second
    0x0021: "JeromeLin",  # Fourth
}

# Client-spawn mode can remap NPC entity IDs relative to player entity ID.
# We resolve statues by relative index to avoid regular-NPC crossover.
# rel_idx = (npc_id >> 16) - (client_ent_id >> 16)
SPECIAL_STATUE_BY_REL_IDX = {
    "SwampRoadNorth": {
        # Canonical statue slots only — shifted slots removed to avoid
        # overlap with regular NPC rel indices (30,34,35,36).
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
    "SwampRoadNorthHard": {
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
}

# Canonical per-level relative slots used with a session-calibrated base index.
# rel_idx = abs_idx - rel_base_abs
SPECIAL_STATUE_BY_REL_BASE_IDX = {
    "SwampRoadNorth": {
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
    "SwampRoadNorthHard": {
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
}

SPECIAL_STATUE_BY_CHARACTER_NAME = {
    "specialhalloweenstatuethird": "LuBu",
    "specialhalloweenstatuethirdhard": "LuBu",
    "specialhalloweenstatuefirst": "Clintt",
    "specialhalloweenstatuefirsthard": "Clintt",
    "specialhalloweenstatuesecond": "PurpleRed",
    "specialhalloweenstatuesecondhard": "PurpleRed",
    "specialhalloweenstatuefourth": "JeromeLin",
    "specialhalloweenstatuefourthhard": "JeromeLin",
}

SPECIAL_STATUE_DIALOG = {
    "LuBu": "Third Place, LuBu\nWith divine might in his arms...\nAnd holy vengeance in his swing...\nLuBu cut down the Green Knight.\nFor glory and his King.",
    "Clintt": "First Place, Clintt\nHer mastery of magic...\nAnd prowess with a staff.\nShamed the Green Knight...\nAnd gave her the last laugh.",
    "PurpleRed": "First Place, PurpleRed\nWith arcane power and skill...\nThe Green Knight did she slay.\nNow Purple and Red...\nAre the colors of the day.",
    "JeromeLin": "Fourth Place, JeromeLin\nFrom the shadows he struck...\nHis blade quick and true.\nJeromeLin beat the Green Knight...\nMany more time than did you.",
}

# SwampRoadNorth / SwampRoadNorthHard regular NPC IDs used by custom bubble flow.
# Keep both static template IDs and observed client-remapped IDs to prevent
# normal NPC <-> statue dialogue crossover in client-spawn mode.
SWAMP_REGULAR_NPC_BY_ID = {
    # SwampRoadNorth
    1847877: "SRN_Mayor01",
    1913413: "SRN_Merchant01",
    1978949: "Ield",
    2241093: "SRN_Trainer01",
    # SwampRoadNorthHard (template IDs)
    1853958: "SRN_Mayor01Hard",
    1919494: "SRN_Merchant01Hard",
    1985030: "IeldHard",
    2247174: "SRN_Trainer01Hard",
    # SwampRoadNorthHard (observed remapped packet IDs from client-spawn mode)
    1860828: "SRN_Mayor01Hard",
    1926364: "SRN_Merchant01Hard",
    1991900: "IeldHard",
    2254044: "SRN_Trainer01Hard",
}

SWAMP_REGULAR_NPC_BY_ABS_IDX = {
    # abs_idx = npc_id >> 16
    "SwampRoadNorth": {
        28: "SRN_Mayor01",
        29: "SRN_Merchant01",
        30: "Ield",
        34: "SRN_Trainer01",
    },
    "SwampRoadNorthHard": {
        28: "SRN_Mayor01Hard",
        29: "SRN_Merchant01Hard",
        30: "IeldHard",
        34: "SRN_Trainer01Hard",
    },
}

# Canonical regular NPC relative slots used with rel-base and client-rel paths.
SWAMP_REGULAR_NPC_BY_REL_IDX = {
    "SwampRoadNorth": {
        28: "SRN_Mayor01",
        29: "SRN_Merchant01",
        30: "Ield",
        34: "SRN_Trainer01",
        35: "Yolaf",
        36: "Dane",
    },
    "SwampRoadNorthHard": {
        28: "SRN_Mayor01Hard",
        29: "SRN_Merchant01Hard",
        30: "IeldHard",
        34: "SRN_Trainer01Hard",
        35: "YolafHard",
        36: "DaneHard",
    },
}

SWAMP_STATUE_BY_ABS_IDX = {
    # abs_idx = npc_id >> 16
    "SwampRoadNorth": {
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
    "SwampRoadNorthHard": {
        27: "LuBu",
        31: "PurpleRed",
        32: "Clintt",
        33: "JeromeLin",
    },
}

# Canonical relative slot for dialogue keys in SwampRoadNorth(+Hard).
SWAMP_DIALOGUE_CANONICAL_REL_IDX = {
    "lubu": 27,
    "purplered": 31,
    "clintt": 32,
    "jeromelin": 33,
    "srnmayor01": 28,
    "srnmayor01hard": 28,
    "srnmerchant01": 29,
    "srnmerchant01hard": 29,
    "ield": 30,
    "ieldhard": 30,
    "srntrainer01": 34,
    "srntrainer01hard": 34,
    "yolaf": 35,
    "yolafhard": 35,
    "dane": 36,
    "danehard": 36,
}

# Canonical dialogue aliases by level.
# These map raw ent names observed in client-spawn/startup sessions to the
# existing custom dialogue keys for that level.
LEVEL_DIALOGUE_KEY_ALIASES = {
    "SwampRoadNorthHard": {
        "npcalderman": "SRN_Mayor01Hard",
        "npcield": "IeldHard",
        "npcswampvillager02": "SRN_Merchant01Hard",
        "npcswampvillager03": "SRN_Trainer01Hard",
        "npcyolaf": "YolafHard",
        "npcdane": "DaneHard",
        "npcbede": "BedeHard",
    },
}

_LEVEL_NPC_TEMPLATE_CACHE = {}

# Sequential-index NPC template map: template_idx → NPC dict
# Unlike _LEVEL_NPC_TEMPLATE_CACHE (which uses raw_id >> 16 from JSON),
# this uses the array index from the JSON file, matching client entity order.
_LEVEL_NPC_SEQ_CACHE = {}

def _get_level_npc_seq_map(level_name):
    """Return {abs_idx: npc_dict} for all entities in a level template."""
    if not level_name:
        return {}
    cached = _LEVEL_NPC_SEQ_CACHE.get(level_name)
    if cached is not None:
        return cached

    world_npcs_dir = os.path.join(os.path.dirname(__file__), "world_npcs")
    json_path = os.path.join(world_npcs_dir, f"{level_name}.json")
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            rows = json.load(f)
    except Exception:
        _LEVEL_NPC_SEQ_CACHE[level_name] = {}
        return {}

    seq_map = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_id = row.get("id")
        if not isinstance(raw_id, int) or raw_id <= 0:
            continue
        
        abs_idx = raw_id >> 16
        seq_map[abs_idx] = row

    _LEVEL_NPC_SEQ_CACHE[level_name] = seq_map
    return seq_map


def _resolve_npc_by_seq_index(session, level_name, npc_id):
    """
    Resolve an NPC by looking up its abs_idx directly in the template map.
    Returns (npc_dict_or_none, abs_idx_or_none).
    """
    seq_map = _get_level_npc_seq_map(level_name)
    if not seq_map:
        return None, None

    abs_idx = npc_id >> 16
    npc = seq_map.get(abs_idx)
    
    if npc:
        return npc, abs_idx
        
    return None, None


def _calibrate_npc_zone_offset(session, level_name, abs_idx, template_idx):
    """(Deprecated) Zone offset is no longer needed as abs_idx matches directly."""
    pass

def _norm_dialog_key(value):
    return (value or "").replace(" ", "").replace("_", "").lower()


def _alias_dialogue_key_for_level(level_name, dialogue_key):
    if not dialogue_key:
        return dialogue_key
    alias_map = LEVEL_DIALOGUE_KEY_ALIASES.get(level_name, {})
    return alias_map.get(_norm_dialog_key(dialogue_key), dialogue_key)


def _npc_character_name(npc):
    if not isinstance(npc, dict):
        return ""
    direct = npc.get("character_name")
    if direct:
        return direct
    cue_data = npc.get("cue_data")
    if isinstance(cue_data, dict):
        cue_name = cue_data.get("character_name")
        if cue_name:
            return cue_name
    props = npc.get("props")
    if isinstance(props, dict):
        return props.get("character_name", "")
    return ""


def _npc_display_name(npc):
    if not isinstance(npc, dict):
        return ""
    return npc.get("name") or npc.get("entType") or ""


SPECIAL_STATUE_DIALOGUE_KEYS = {"lubu", "clintt", "purplered", "jeromelin"}
SPECIAL_STATUE_PROXIMITY_MAX_DIST_SQ = 500 * 500
SWAMP_REGULAR_PROXIMITY_MAX_DIST_SQ = 500 * 500


def _is_special_statue_dialogue_key(dialogue_key):
    return _norm_dialog_key(dialogue_key) in SPECIAL_STATUE_DIALOGUE_KEYS


def _npc_looks_like_special_statue(npc):
    if not isinstance(npc, dict):
        return False
    char_name_norm = _norm_dialog_key(_npc_character_name(npc))
    if char_name_norm in SPECIAL_STATUE_BY_CHARACTER_NAME:
        return True
    return _norm_dialog_key(_npc_display_name(npc)) == "halloweenstatues"


def _npc_abs_idx(npc_id):
    try:
        return int(npc_id) >> 16
    except Exception:
        return None


def _session_player_pos(session):
    if session is None:
        return None

    # Prefer live runtime player coordinates.
    player_id = getattr(session, "clientEntID", None)
    entities = getattr(session, "entities", None)
    if player_id and isinstance(entities, dict):
        player = entities.get(player_id)
        if isinstance(player, dict):
            px = player.get("pos_x", player.get("x"))
            py = player.get("pos_y", player.get("y"))
            if isinstance(px, (int, float)) and isinstance(py, (int, float)):
                return float(px), float(py)

    # Startup fallback: before self 0x08 arrives, use saved CurrentLevel coords
    # so proximity-based NPC classification works on first entry.
    char = getattr(session, "current_char_dict", None)
    if isinstance(char, dict):
        current = char.get("CurrentLevel")
        if isinstance(current, dict):
            current_level_name = current.get("name")
            session_level_name = getattr(session, "current_level", None)
            if (
                not session_level_name
                or not current_level_name
                or current_level_name == session_level_name
            ):
                px = current.get("x")
                py = current.get("y")
                if isinstance(px, (int, float)) and isinstance(py, (int, float)):
                    return float(px), float(py)
    return None


def _resolve_special_statue_by_player_proximity(session, level_name):
    if level_name not in SPECIAL_STATUE_LEVELS:
        return None, None

    player_pos = _session_player_pos(session)
    if player_pos is None:
        return None, None

    idx_map = _get_level_npc_template_map(level_name)
    if not idx_map:
        return None, None

    best_name = None
    best_dist_sq = None
    for template_idx, statue_name in SWAMP_STATUE_BY_ABS_IDX.get(level_name, {}).items():
        npc = idx_map.get(int(template_idx))
        if not isinstance(npc, dict):
            continue
        nx = npc.get("x", npc.get("pos_x"))
        ny = npc.get("y", npc.get("pos_y"))
        if not isinstance(nx, (int, float)) or not isinstance(ny, (int, float)):
            continue
        dx = float(nx) - player_pos[0]
        dy = float(ny) - player_pos[1]
        dist_sq = (dx * dx) + (dy * dy)
        if best_dist_sq is None or dist_sq < best_dist_sq:
            best_name = statue_name
            best_dist_sq = dist_sq

    if best_name is not None and best_dist_sq is not None and best_dist_sq <= SPECIAL_STATUE_PROXIMITY_MAX_DIST_SQ:
        return best_name, best_dist_sq
    return None, None


def _resolve_swamp_regular_by_player_proximity(session, level_name):
    level_regular_map = SWAMP_REGULAR_NPC_BY_ABS_IDX.get(level_name, {})
    if not level_regular_map:
        return None, None

    player_pos = _session_player_pos(session)
    if player_pos is None:
        return None, None

    idx_map = _get_level_npc_template_map(level_name)
    if not idx_map:
        return None, None

    best_name = None
    best_dist_sq = None
    for template_idx, regular_name in level_regular_map.items():
        npc = idx_map.get(int(template_idx))
        if not isinstance(npc, dict):
            continue
        nx = npc.get("x", npc.get("pos_x"))
        ny = npc.get("y", npc.get("pos_y"))
        if not isinstance(nx, (int, float)) or not isinstance(ny, (int, float)):
            continue
        dx = float(nx) - player_pos[0]
        dy = float(ny) - player_pos[1]
        dist_sq = (dx * dx) + (dy * dy)
        if best_dist_sq is None or dist_sq < best_dist_sq:
            best_name = regular_name
            best_dist_sq = dist_sq

    if best_name is not None and best_dist_sq is not None and best_dist_sq <= SWAMP_REGULAR_PROXIMITY_MAX_DIST_SQ:
        return best_name, best_dist_sq
    return None, None


def _get_level_cache_dict(session, attr_name):
    state = getattr(session, attr_name, None)
    if not isinstance(state, dict):
        state = {}
        setattr(session, attr_name, state)
    return state


def _get_level_cached_rel_base(session, level_name):
    state = _get_level_cache_dict(session, "_npc_rel_base_by_level")
    return state.get(level_name or "")


def _set_level_cached_rel_base(session, level_name, rel_base_abs):
    if rel_base_abs is None:
        return
    state = _get_level_cache_dict(session, "_npc_rel_base_by_level")
    state[level_name or ""] = int(rel_base_abs)


def _get_level_cached_statue_rel_base(session, level_name):
    state = _get_level_cache_dict(session, "_statue_rel_base_by_level")
    return state.get(level_name or "")


def _set_level_cached_statue_rel_base(session, level_name, rel_base_abs):
    if rel_base_abs is None:
        return
    state = _get_level_cache_dict(session, "_statue_rel_base_by_level")
    state[level_name or ""] = int(rel_base_abs)


def _get_pinned_dialogue_key(session, level_name, npc_id):
    state = _get_level_cache_dict(session, "_dialogue_key_pin_by_level")
    level_state = state.get(level_name or "")
    if not isinstance(level_state, dict):
        return None
    return level_state.get(int(npc_id))


def _pin_dialogue_key(session, level_name, npc_id, dialogue_key):
    if not dialogue_key:
        return
    state = _get_level_cache_dict(session, "_dialogue_key_pin_by_level")
    level_key = level_name or ""
    level_state = state.get(level_key)
    if not isinstance(level_state, dict):
        level_state = {}
        state[level_key] = level_state
    level_state[int(npc_id)] = dialogue_key


def _unpin_dialogue_key(session, level_name, npc_id):
    state = _get_level_cache_dict(session, "_dialogue_key_pin_by_level")
    level_state = state.get(level_name or "")
    if isinstance(level_state, dict):
        level_state.pop(int(npc_id), None)


def _canonical_rel_idx_for_dialogue_key(dialogue_key):
    return SWAMP_DIALOGUE_CANONICAL_REL_IDX.get(_norm_dialog_key(dialogue_key))


def _maybe_seed_level_rel_base(session, level_name, npc_id, dialogue_key):
    canonical_rel = _canonical_rel_idx_for_dialogue_key(dialogue_key)
    abs_idx = _npc_abs_idx(npc_id)
    if canonical_rel is None or abs_idx is None:
        return None
    estimated_base = abs_idx - canonical_rel
    existing = _get_level_cached_rel_base(session, level_name)
    if existing is None:
        _set_level_cached_rel_base(session, level_name, estimated_base)
        return estimated_base
    return existing


def _maybe_seed_statue_rel_base(session, level_name, npc_id, dialogue_key):
    if not _is_special_statue_dialogue_key(dialogue_key):
        return None
    canonical_rel = _canonical_rel_idx_for_dialogue_key(dialogue_key)
    abs_idx = _npc_abs_idx(npc_id)
    if canonical_rel is None or abs_idx is None:
        return None
    estimated_base = abs_idx - canonical_rel
    existing = _get_level_cached_statue_rel_base(session, level_name)
    if existing is None:
        _set_level_cached_statue_rel_base(session, level_name, estimated_base)
        return estimated_base
    return existing


def _classify_dialogue_entity_kind(
    level_name,
    npc_id,
    npc,
    client_ent_id=None,
    rel_base_abs=None,
    statue_name=None,
):
    npc_looks_like_statue = _npc_looks_like_special_statue(npc)
    if statue_name or npc_looks_like_statue:
        return "statue", npc_looks_like_statue, None

    regular_name_hint = resolve_swamp_regular_npc_name(
        level_name,
        npc_id,
        client_ent_id=client_ent_id,
        rel_base_abs=rel_base_abs,
    )
    if regular_name_hint:
        return "regular", npc_looks_like_statue, regular_name_hint
    return "unknown", npc_looks_like_statue, None


def resolve_swamp_regular_npc_name(level_name, npc_id, client_ent_id=None, rel_base_abs=None):
    direct_name = SWAMP_REGULAR_NPC_BY_ID.get(npc_id)
    if direct_name:
        return direct_name

    abs_idx = _npc_abs_idx(npc_id)
    if abs_idx is None:
        return None

    # 1) Session-calibrated relative base resolution (most stable during a zone session).
    if rel_base_abs is not None:
        level_rel_map = SWAMP_REGULAR_NPC_BY_REL_IDX.get(level_name, {})
        mapped = level_rel_map.get(abs_idx - int(rel_base_abs))
        if mapped:
            return mapped

    # 2) Client entity-relative fallback.
    if client_ent_id is not None:
        try:
            client_abs = int(client_ent_id) >> 16
        except Exception:
            client_abs = None
        if client_abs is not None:
            level_rel_map = SWAMP_REGULAR_NPC_BY_REL_IDX.get(level_name, {})
            mapped = level_rel_map.get(abs_idx - client_abs)
            if mapped:
                return mapped

    # 3) Absolute slot fallback.
    level_map = SWAMP_REGULAR_NPC_BY_ABS_IDX.get(level_name, {})
    if not level_map:
        return None
    return level_map.get(abs_idx)


def _get_level_npc_template_map(level_name):
    if not level_name:
        return {}

    level_key = str(level_name).strip()
    cached = _LEVEL_NPC_TEMPLATE_CACHE.get(level_key)
    if isinstance(cached, dict):
        return cached

    world_npcs_dir = os.path.join(os.path.dirname(__file__), "world_npcs")
    json_path = os.path.join(world_npcs_dir, f"{level_key}.json")
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            rows = json.load(f)
    except Exception:
        _LEVEL_NPC_TEMPLATE_CACHE[level_key] = {}
        return {}

    idx_map = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_id = row.get("id")
        if not isinstance(raw_id, int) or raw_id <= 0:
            continue
        abs_idx = raw_id >> 16
        if abs_idx < 0:
            continue
        if abs_idx not in idx_map:
            idx_map[abs_idx] = row

    _LEVEL_NPC_TEMPLATE_CACHE[level_key] = idx_map
    return idx_map


def _resolve_npc_template_from_client_id(level_name, npc_id, client_ent_id=None, session=None):
    """
    Best-effort mapping for client-spawned NPC IDs that don't exist in session.entities.
    Returns (npc_template_dict_or_none, matched_abs_index_or_none).

    Uses clientEntID-relative resolution: template_idx = (npc_id >> 16) - (clientEntID >> 16) - entity_offset.
    entity_offset is a small constant (typically 3) representing entities the client spawns
    before template entities. It is calibrated on the first interaction and cached per level.
    """
    idx_map = _get_level_npc_template_map(level_name)
    if not idx_map:
        return None, None

    try:
        abs_idx = int(npc_id) >> 16
    except Exception:
        return None, None

    def is_dialog_candidate(npc):
        if not isinstance(npc, dict):
            return False
        if int(npc.get("team", 0) or 0) != 3:
            return False
        if _npc_character_name(npc):
            return True
        return bool(_npc_display_name(npc))

    def _resolve_player_pos():
        return _session_player_pos(session)

    def _template_distance_sq_to_player(npc, player_pos):
        if player_pos is None or not isinstance(npc, dict):
            return None
        nx = npc.get("x", npc.get("pos_x"))
        ny = npc.get("y", npc.get("pos_y"))
        if not isinstance(nx, (int, float)) or not isinstance(ny, (int, float)):
            return None
        dx = float(nx) - player_pos[0]
        dy = float(ny) - player_pos[1]
        return (dx * dx) + (dy * dy)

    def _pick_candidate(raw_rel, preferred_offsets, player_pos):
        candidates = []
        for order_idx, entity_offset in enumerate(preferred_offsets):
            candidate_idx = raw_rel - entity_offset
            if candidate_idx < 0:
                continue
            npc = idx_map.get(candidate_idx)
            if not npc or not is_dialog_candidate(npc):
                continue
            dist_sq = _template_distance_sq_to_player(npc, player_pos)
            candidates.append((order_idx, entity_offset, candidate_idx, npc, dist_sq))

        if not candidates:
            return None

        # In SwampRoadNorth(+Hard), relative slots can shift around statues after
        # region changes. When possible, choose the template nearest to the
        # player's live position instead of trusting raw offset order.
        if player_pos is not None:
            with_dist = [row for row in candidates if row[4] is not None]
            if with_dist:
                best = min(with_dist, key=lambda row: (row[4], row[0], abs(row[1])))
                return best[1], best[2], best[3]

        best = min(candidates, key=lambda row: row[0])
        return best[1], best[2], best[3]

    # PRIMARY: Direct client-relative resolution (works when client_abs_idx > 0).
    if client_ent_id is not None:
        try:
            client_abs_idx = int(client_ent_id) >> 16
        except Exception:
            client_abs_idx = 0

        if client_abs_idx and client_abs_idx > 0:
            raw_rel = abs_idx - client_abs_idx

            # Check cached entity offset for this level.
            cached_offset = None
            if session is not None:
                offset_cache = getattr(session, "_client_entity_offset_by_level", None)
                if isinstance(offset_cache, dict):
                    cached_offset = offset_cache.get(level_name)
            preferred_order = [3, 0, 1, 2, 4, 5, 6, 7, 8]
            if level_name in SPECIAL_STATUE_LEVELS:
                # Allow small negative offsets for SwampRoadNorth(+Hard), where
                # statue slots can move behind regular slots after remaps.
                preferred_order.extend([-1, -2, -3, -4, -5, -6, -7, -8])

            search_offsets = []
            if cached_offset is not None:
                try:
                    search_offsets.append(int(cached_offset))
                except Exception:
                    pass
            search_offsets.extend(off for off in preferred_order if off not in search_offsets)

            picked = _pick_candidate(raw_rel, search_offsets, _resolve_player_pos())
            if picked is not None:
                entity_offset, candidate_idx, npc = picked
                if cached_offset != entity_offset:
                    _cache_entity_offset(session, level_name, entity_offset)
                return dict(npc), candidate_idx

    # SECONDARY: Zone-offset-based resolution using multi-interaction voting.
    # Records all seen NPC abs_idx values for the level. For each candidate
    # zone_offset, checks if ALL seen values map to valid dialog NPCs. The
    # correct offset is the one consistent with all observations.
    if session is not None:
        # Record this abs_idx.
        seen_set = getattr(session, "_seen_npc_abs_by_level", None)
        if not isinstance(seen_set, dict):
            seen_set = {}
            setattr(session, "_seen_npc_abs_by_level", seen_set)
        level_seen = seen_set.setdefault(level_name, set())
        level_seen.add(abs_idx)

        # Check cached zone offset first.
        zo_cache = getattr(session, "_zone_offset_by_level", None)
        if isinstance(zo_cache, dict):
            cached_zo = zo_cache.get(level_name)
            if cached_zo is not None:
                candidate_idx = abs_idx - cached_zo
                if candidate_idx >= 0:
                    npc = idx_map.get(candidate_idx)
                    if npc and is_dialog_candidate(npc):
                        return dict(npc), candidate_idx
                # Cached offset failed — recalibrate.

        # Build set of dialog-capable template indices.
        dialog_indices = set()
        for tidx, tnpc in idx_map.items():
            if is_dialog_candidate(tnpc):
                dialog_indices.add(tidx)

        player_pos = _resolve_player_pos()
        consistent_candidates = []
        # Try each dialog-capable template as the base for computing the offset.
        for tidx in sorted(dialog_indices):
            candidate_offset = abs_idx - tidx
            if candidate_offset <= 0:
                continue
            # Validate: does this offset explain ALL previously seen abs_idx values?
            all_consistent = True
            for seen_abs in level_seen:
                seen_template_idx = seen_abs - candidate_offset
                if seen_template_idx not in dialog_indices:
                    all_consistent = False
                    break
            if all_consistent:
                npc = idx_map.get(tidx)
                if npc and is_dialog_candidate(npc):
                    dist_sq = _template_distance_sq_to_player(npc, player_pos)
                    consistent_candidates.append((dist_sq, abs(candidate_offset), tidx, npc, candidate_offset))

        if consistent_candidates:
            # Prefer the closest template to the live player position when available.
            # This avoids locking to the first dialog index (often Rose) on first talk.
            with_dist = [row for row in consistent_candidates if row[0] is not None]
            if with_dist:
                _, _, tidx, npc, candidate_offset = min(with_dist, key=lambda row: (row[0], row[1], row[2]))
            else:
                _, _, tidx, npc, candidate_offset = min(consistent_candidates, key=lambda row: (row[1], row[2]))
            _cache_zone_offset(session, level_name, candidate_offset)
            return dict(npc), tidx

        # No fully consistent offset found yet (need more observations).
        # Return a distance-ranked valid match without caching.
        provisional = []
        for tidx in sorted(dialog_indices):
            candidate_offset = abs_idx - tidx
            if candidate_offset <= 0:
                continue
            npc = idx_map.get(tidx)
            if npc and is_dialog_candidate(npc):
                dist_sq = _template_distance_sq_to_player(npc, player_pos)
                provisional.append((dist_sq, abs(candidate_offset), tidx, npc))
        if provisional:
            with_dist = [row for row in provisional if row[0] is not None]
            if with_dist:
                _, _, tidx, npc = min(with_dist, key=lambda row: (row[0], row[1], row[2]))
            else:
                _, _, tidx, npc = min(provisional, key=lambda row: (row[1], row[2]))
            return dict(npc), tidx

    # LAST RESORT: exact abs_idx match (works for first-visit static IDs).
    npc = idx_map.get(abs_idx)
    if npc and is_dialog_candidate(npc):
        return dict(npc), abs_idx

    return None, None


def _cache_entity_offset(session, level_name, entity_offset):
    """Cache the calibrated entity offset for a level on the session."""
    if session is None:
        return
    cache = getattr(session, "_client_entity_offset_by_level", None)
    if not isinstance(cache, dict):
        cache = {}
        setattr(session, "_client_entity_offset_by_level", cache)
    cache[level_name] = entity_offset


def _cache_zone_offset(session, level_name, zone_offset):
    """Cache the zone entity offset (abs_idx - template_idx) per level."""
    if session is None:
        return
    cache = getattr(session, "_zone_offset_by_level", None)
    if not isinstance(cache, dict):
        cache = {}
        setattr(session, "_zone_offset_by_level", cache)
    cache[level_name] = zone_offset


def _resolve_special_statue_name_with_source(
    npc_id,
    client_ent_id=None,
    npc=None,
    level_name=None,
    rel_base_abs=None,
):
    # 1) Strongest: explicit entity-id mapping.
    mapped_name = SPECIAL_STATUE_BY_ID.get(npc_id)
    if mapped_name:
        return mapped_name, "by_id"

    # 2) Character-name mapping (template/cue based).
    char_name_norm = _norm_dialog_key(_npc_character_name(npc))
    mapped_name = SPECIAL_STATUE_BY_CHARACTER_NAME.get(char_name_norm)
    if mapped_name:
        return mapped_name, "by_character_name"

    abs_idx = _npc_abs_idx(npc_id)

    # 3) Session-calibrated relative base resolution.
    if abs_idx is not None and rel_base_abs is not None:
        level_rel_base_map = SPECIAL_STATUE_BY_REL_BASE_IDX.get(level_name, {})
        mapped_name = level_rel_base_map.get(abs_idx - int(rel_base_abs))
        if mapped_name:
            return mapped_name, "by_rel_base"

    # 4) Client-relative canonical statue slots.
    if abs_idx is not None and level_name in SPECIAL_STATUE_LEVELS and client_ent_id is not None:
        try:
            client_abs = int(client_ent_id) >> 16
        except Exception:
            client_abs = None
        if client_abs is not None:
            level_rel_map = SPECIAL_STATUE_BY_REL_IDX.get(level_name, {})
            mapped_name = level_rel_map.get(abs_idx - client_abs)
            if mapped_name:
                return mapped_name, "by_rel_client"

    # 5) Absolute slot fallback.
    level_abs_map = SWAMP_STATUE_BY_ABS_IDX.get(level_name, {})
    if abs_idx is not None and level_abs_map:
        mapped_name = level_abs_map.get(abs_idx)
        if mapped_name:
            return mapped_name, "by_abs_slot"

    return None, None


def resolve_special_statue_name(
    npc_id,
    client_ent_id=None,
    npc=None,
    level_name=None,
    rel_base_abs=None,
):
    mapped_name, _ = _resolve_special_statue_name_with_source(
        npc_id,
        client_ent_id=client_ent_id,
        npc=npc,
        level_name=level_name,
        rel_base_abs=rel_base_abs,
    )
    return mapped_name


def reset_dialogue_runtime_state(session, old_level=None, new_level=None):
    """
    Reset per-session and per-character NPC dialogue runtime caches.
    Called on zone transfers so dialogue order does not bleed between zones.
    """
    # Per-session caches used by current/legacy dialogue flows.
    # NOTE: _custom_dialog_rotation_state is intentionally preserved
    # so dialogue cycling position survives zone changes.
    for attr in (
        "_npc_chat_history",
        "_story_player_idx_by_level",
        "_story_statue_id_cache",
        "_npc_dialog_state",
        "_regular_npc_dialog_state",
        "_story_npc_dialog_state",
        "_npc_rel_base_by_level",
        "_statue_rel_base_by_level",
        "_dialogue_key_pin_by_level",
        "_client_entity_offset_by_level",
        "_zone_offset_by_level",
        "_seen_npc_abs_by_level",
    ):
        cache = getattr(session, attr, None)
        if isinstance(cache, dict):
            cache.clear()
        elif isinstance(cache, set):
            cache.clear()
        elif hasattr(session, attr):
            try:
                delattr(session, attr)
            except Exception:
                pass

    # Character-scoped global caches used by older dialogue implementations.
    char_id = getattr(session, "current_character", None)
    if char_id:
        for name in (
            "GLOBAL_STORY_NPC_HISTORY",
            "GLOBAL_STORY_NPC_PROGRESS",
            "STORY_NPC_ID_REGISTRY",
            "GLOBAL_REGULAR_NPC_STATE",
        ):
            store = globals().get(name)
            if isinstance(store, dict):
                store.pop(char_id, None)

    print(
        f"[{session.addr}] [DialogReset] old_level={old_level} -> new_level={new_level} "
        f"(character={char_id})"
    )

    # Regular NPC bubble rotation should restart after every zone transition.
    rotation_state = getattr(session, "_custom_dialog_rotation_state", None)
    if isinstance(rotation_state, dict):
        for lvl in (old_level, new_level):
            if not lvl:
                continue
            level_state = rotation_state.get(lvl)
            if not isinstance(level_state, dict):
                continue
            for key in list(level_state.keys()):
                if not _is_special_statue_dialogue_key(key):
                    level_state.pop(key, None)
            if not level_state:
                rotation_state.pop(lvl, None)


def _pick_custom_bubble_text(session, level_name, dialogue_key, custom_entry):
    texts = custom_entry.get("texts")
    if isinstance(texts, list):
        lines = [line for line in texts if isinstance(line, str) and line.strip()]
        if not lines:
            return ""

        state = getattr(session, "_custom_dialog_rotation_state", None)
        if not isinstance(state, dict):
            state = {}
            setattr(session, "_custom_dialog_rotation_state", state)

        level_state = state.setdefault(level_name or "", {})
        dkey = _norm_dialog_key(dialogue_key)
        idx = int(level_state.get(dkey, 0)) % len(lines)
        level_state[dkey] = idx + 1
        return lines[idx]

    text = custom_entry.get("text")
    return text if isinstance(text, str) else ""


def handle_dungeon_run_report(session, data):
    br = BitReader(data[4:])

    master_class_id           = br.read_method_20(Game.const_209)
    player_level              = br.read_method_9()
    session_play_time         = br.read_method_9()
    time_in_combat            = br.read_method_9()
    total_damage_dealt_player = br.read_method_24()
    total_damage_dealt_pets   = br.read_method_24()
    expected_damage_scale     = br.read_method_24()
    kills                     = br.read_method_24()
    healing_dealt             = br.read_method_24()
    damage_received           = br.read_method_24()
    damage_resisted           = br.read_method_24()
    deaths                    = br.read_method_24()
    healing_received          = br.read_method_24()
    primary_damage_stat       = br.read_method_24()
    magic_damage              = br.read_method_24()
    armor_class               = br.read_method_24()
    attack_speed_scaled       = br.read_method_24()
    movement_speed_scaled     = br.read_method_24()
    max_hp                    = br.read_method_24()
    average_group_size_scaled = br.read_method_24()
    session_flags_bitfield    = br.read_method_20(class_119.const_228)
    time_rank                 = br.read_method_9()
    kills_score               = br.read_method_9()
    accuracy_score            = br.read_method_9()
    deaths_score              = br.read_method_9()
    treasure_score            = br.read_method_9()
    time_score                = br.read_method_9()
    entries = []
    while br.read_method_15():
        entry = read_class_166(br)
        entries.append(entry)

    log_block = {
    "master_class_id"           : master_class_id,
    "player_level"              : player_level,
    "session_play_time"         : session_play_time,
    "time_in_combat"            : time_in_combat,
    "total_damage_dealt_player" : total_damage_dealt_player,
    "total_damage_dealt_pets"   : total_damage_dealt_pets,
    "expected_damage_scale"     : expected_damage_scale,
    "kills"                     : kills,
    "healing_dealt"             : healing_dealt,
    "damage_received"           : damage_received,
    "damage_resisted"           : damage_resisted,
    "deaths"                    : deaths,
    "healing_received"          : healing_received,
    "primary_damage_stat"       : primary_damage_stat,
    "magic_damage"              : magic_damage,
    "armor_class"               : armor_class,
    "attack_speed_scaled"       : attack_speed_scaled,
    "movement_speed_scaled"     : movement_speed_scaled,
    "max_hp"                    : max_hp,
    "average_group_size_scaled" : average_group_size_scaled,
    "session_flags_bitfield"    : session_flags_bitfield,
    "time_rank"                 : time_rank,
    "kills_score"               : kills_score,
    "accuracy_score"            : accuracy_score,
    "deaths_score"              : deaths_score,
    "treasure_score"            : treasure_score,
    "time_score"                : time_score,
    }
    #pprint(log_block)
    #print(f"power_stats_count = {len(entries)}")

def read_class_166(br):
    entry = {}

    entry["stat_id"] = br.read_method_9()
    entry["delta"]   = br.read_method_24()
    entry["time"]    = br.read_method_24()

    return entry

#TODO...
#these names may be wrong
def handle_set_level_complete(session, data):
    br = BitReader(data[4:])

    pkt_completion_percent = br.read_method_9()
    pkt_bonus_score_total  = br.read_method_9()
    pkt_gold_reward        = br.read_method_9()
    pkt_material_reward    = br.read_method_9()
    pkt_gear_count         = br.read_method_9()
    pkt_remaining_kills    = br.read_method_9()
    pkt_required_kills     = br.read_method_9()
    pkt_level_width_score  = br.read_method_9()

    current_level = session.current_level
    char = session.current_char_dict
    
    # --- Mission Progress Logic ---
    if char and current_level:
        mission_id = get_mission_by_dungeon(current_level)
        if mission_id:
            mission_id_str = str(mission_id)
            missions = char.get("missions", {})
            
            # Check if player has this mission active
            if mission_id_str in missions:
                m_data = missions[mission_id_str]
                # state 1 = active, 0 = available (not accepted), 2 = complete
                if m_data.get("state") == 1:
                    m_def = get_mission_def(mission_id)
                    req_count = int(m_def.get("highscore", 1)) # 'highscore' maps to CompleteCount in our loader
                    
                    # Increment progress
                    # For dungeons, typically 1 run = 1 kill/count
                    current_prog = int(m_data.get("progress", 0))
                    new_prog = current_prog + 1
                    m_data["progress"] = new_prog
                    
                    # Send Progress Update Packet (0x83)
                    # PKTTYPE_MISSION_PROGRESS: [MissionID:4][Progress:4]
                    bb_prog = BitBuffer()
                    bb_prog.write_method_4(mission_id)
                    bb_prog.write_method_4(new_prog)
                    body_prog = bb_prog.to_bytes()
                    pkt_prog = struct.pack(">HH", 0x83, len(body_prog)) + body_prog
                    session.conn.sendall(pkt_prog)
                    print(f"[Mission] Updated Mission {mission_id} progress to {new_prog}/{req_count}")

                    # Check completion
                    if new_prog >= req_count:
                        m_data["state"] = 2 # Mark complete
                        m_data["complete"] = 1 # Legacy flag
                        
                        # Send Complete Packet (0x84)
                        # Send Complete Packet (0x84)
                        bb_comp = BitBuffer()
                        bb_comp.write_method_4(mission_id)
                        bb_comp.write_method_11(0, 1) # IsDungeon bool flag
                        body_comp = bb_comp.to_bytes()
                        pkt_comp = struct.pack(">HH", 0x84, len(body_comp)) + body_comp
                        session.conn.sendall(pkt_comp)
                        print(f"[Mission] Mission {mission_id} COMPLETED!")
                        
            save_characters(session.user_id, session.char_list)

    # Calculate actual kills using authoritative server dungeon tracker when available
    run = GS.dungeon_runs.get(session.current_level)
    if run:
        actual_kills = run.get("killed", 0)
    else:
        # Fallback to client-reported values
        actual_kills = pkt_required_kills - pkt_remaining_kills

    # Send dungeon completion with actual values from client
    send_dummy_level_complete(
        session,
        kills=actual_kills,
        treasure=pkt_gold_reward,
    )

def send_dummy_level_complete(
    session,
    stars=3,
    result_bar=1,
    rank=1,
    kills=50,
    accuracy=50,
    deaths=5,
    treasure=5000,
    time=6000,
):
    bb = BitBuffer()

    bb.write_method_6(stars, 4)
    bb.write_method_4(result_bar)
    bb.write_method_4(rank)
    bb.write_method_4(kills)
    bb.write_method_4(accuracy)
    bb.write_method_4(deaths)
    bb.write_method_4(treasure)
    bb.write_method_4(time)

    payload = bb.to_bytes()
    pkt = struct.pack(">HH", 0x87, len(payload)) + payload
    session.conn.sendall(pkt)


def handle_send_combat_stats(session, data):
    br = BitReader(data[4:])

    melee_damage = br.read_method_9()
    magic_damage = br.read_method_9()
    max_hp       = br.read_method_9()

    stat_scale   = br.read_method_20(Game.const_794)
    stat_rev     = br.read_method_9()
    print(
        f"[COMBAT_STATS] melee={melee_damage} "
        f"magic={magic_damage} "
        f"maxHP={max_hp} "
        f"scale={stat_scale} "
        f"rev={stat_rev}"
    )

    # Sync with player entity
    ent = session.entities.get(session.clientEntID)
    session.authoritative_max_hp = max_hp # Store on session for persistence across level loads
    
    if ent:
        prev_max_hp = ent.get("max_hp", 0)
        ent["max_hp"] = max_hp
        
        # If this is the first time we get stats or max_hp increased, 
        # initialize hp if not already set or at old max
        if "hp" not in ent or ent["hp"] == prev_max_hp:
            ent["hp"] = max_hp
        else:
            # Ensure current HP doesn't exceed new max
            ent["hp"] = min(ent["hp"], max_hp)


#TODO...
def handle_pickup_lootdrop(session, data):
    br = BitReader(data[4:])
    loot_id = br.read_method_9()

    # Check if we have record of this loot
    loot = getattr(session, "pending_loot", {}).pop(loot_id, None)
    
    if loot:
        char = session.current_char_dict
        if not char: return

        save_needed = False

        if "gold" in loot:
            amount = int(loot.get("gold", 0))
            current_gold = int(char.get("gold", 0))
            char["gold"] = current_gold + amount
            # Use visible pickup mode to ensure the client applies the increment immediately.
            send_gold_reward(session, amount, suppress=False)
            save_needed = True
            print(f"[Loot] {char['name']} picked up {amount} Gold. Total now {char['gold']}.")

        if "health" in loot:
            hp_gain = loot["health"]
            # Update entity HP
            ent = session.entities.get(session.clientEntID)
            
            # Determine max HP: prefer session-based authoritative, fallback to entity data or 100
            max_hp = getattr(session, "authoritative_max_hp", None)
            
            if ent:
                current_hp = ent.get("hp", 100)
                
                # If authoritative_max_hp not yet synced, use entity's stored max_hp
                if max_hp is None:
                    max_hp = ent.get("max_hp", 100)
                    print(f"[Loot] {char['name']} picked up health globe (using entity max_hp={max_hp}).")
                
                ent["max_hp"] = max_hp  # Keep entity in sync
                
                # Check if already at max HP
                if current_hp >= max_hp:
                    print(f"[Loot] {char['name']} picked up health globe but HP is full (HP: {current_hp}/{max_hp}).")
                    return # Don't consume or heal if full

                # Always clamp to max HP
                new_hp = min(max_hp, current_hp + hp_gain)
                actual_gain = new_hp - current_hp
                ent["hp"] = new_hp
                
                # Send HP update to client
                send_hp_update(session, session.clientEntID, actual_gain)
                print(f"[Loot] {char['name']} healed +{actual_gain} HP (Final: {new_hp}/{max_hp}).")
            else:
                 # Fallback for just updating session text if entity is missing temporarily
                 print(f"[Loot] {char['name']} picked up health globe but entity is missing. HP Sync required.")
            print(f"[Loot] {char['name']} picked up health globe (+{hp_gain} HP).")
             
        if "gear" in loot:
            gear_id = loot["gear"]
            tier = loot.get("tier", 1)
            
            # Create gear object
            new_gear = {
                "gearID": gear_id,
                "tier": tier,
                "runes": [0, 0, 0],
                "colors": [0, 0]
            }
            
            # Add to inventory
            if "inventoryGears" not in char:
                char["inventoryGears"] = []
            
            char["inventoryGears"].append(new_gear)
            
            # Trigger client notification "Received New Item"
            send_gear_reward(session, gear_id, tier=tier)
            
            save_needed = True
            print(f"[Loot] {char['name']} picked up Gear {gear_id} (Tier {tier}).")
             
        if "material" in loot:
            mat_id = loot["material"]
            
            # Add to inventory
            mats = char.setdefault("materials", [])
            found = False
            for entry in mats:
                if entry["materialID"] == mat_id:
                    entry["count"] = int(entry.get("count", 0)) + 1
                    found = True
                    break
            if not found:
                mats.append({"materialID": mat_id, "count": 1})
            
            send_material_reward(session, mat_id)
            save_needed = True
            print(f"[Loot] {char['name']} picked up Material {mat_id}.")

        if save_needed:
            active_name = char.get("name")
            if active_name:
                for c in session.char_list:
                    if c.get("name") == active_name:
                        c.update(char)
                        break
            # Keep session copy in sync for any downstream logic using current_char_dict.
            session.current_char_dict = char
            save_characters(session.user_id, session.char_list)
    else:
        # print(f"Unknown loot pick up {loot_id}")
        pass

#TODO...
def handle_queue_potion(session, data):
    br = BitReader(data[4:])
    queued_potion_id = br.read_method_20(class_3.const_69)
    #print(f"queued potion ID : {queued_potion_id}")

# i have no clue what purpose does this payload serves
def handle_badge_request(session, data):
    br = BitReader(data[4:])
    badge_key = br.read_method_26()
    print(f"[0x8D] Badge request: {badge_key}")

    # Resolve badge key to mission ID
    from missions import get_mission_id_by_name, get_mission_def
    mission_id = get_mission_id_by_name(badge_key)
    if mission_id is None:
        print(f"[Badge] Unknown badge key: {badge_key}")
        return

    char = session.current_char_dict
    if not char:
        return

    missions = char.setdefault("missions", {})
    mid_str = str(mission_id)
    m_data = missions.get(mid_str, {})

    # Already completed or turned in → skip
    state = m_data.get("state", 0)
    if state >= 2:
        print(f"[Badge] {badge_key} (ID {mission_id}) already completed for {char.get('name', '?')}")
        return

    # Ensure mission entry exists and mark active → completed
    m_data["state"] = 2
    m_data["progress"] = 1
    m_data["complete"] = 1
    missions[mid_str] = m_data

    # Send progress packet (0x83)
    bb_prog = BitBuffer()
    bb_prog.write_method_4(mission_id)
    bb_prog.write_method_4(1)  # progress = 1
    body_prog = bb_prog.to_bytes()
    pkt_prog = struct.pack(">HH", 0x83, len(body_prog)) + body_prog
    session.conn.sendall(pkt_prog)

    # Send completion packet (0x84)
    bb_comp = BitBuffer()
    bb_comp.write_method_4(mission_id)
    bb_comp.write_method_11(0, 1)  # IsDungeon = false
    body_comp = bb_comp.to_bytes()
    pkt_comp = struct.pack(">HH", 0x84, len(body_comp)) + body_comp
    session.conn.sendall(pkt_comp)

    save_characters(session.user_id, session.char_list)
    print(f"[Badge] {char.get('name', '?')} achieved badge: {badge_key} (Mission {mission_id}) COMPLETED!")

#TODO...
def handle_power_use(session, data):
    br = BitReader(data[4:])
    power = br.read_method_20(PowerType.const_423)
    #print(f"power : {power}")


#TODO...
def handle_talk_to_npc(session, data):

    br = BitReader(data[4:])
    npc_id = br.read_method_9()
    level_name = session.current_level
    level_dialogues = CUSTOM_DIALOGUES.get(level_name, {})
    rel_base_abs = _get_level_cached_rel_base(session, level_name)
    statue_rel_base_abs = _get_level_cached_statue_rel_base(session, level_name)

    # 1. Get NPC Object
    npc = session.entities.get(npc_id)
    if not npc:
        from globals import get_npc_props
        npc = get_npc_props(level_name, npc_id)
    abs_idx = _npc_abs_idx(npc_id)
    regular_abs_slots = set(SWAMP_REGULAR_NPC_BY_ABS_IDX.get(level_name, {}).keys())
    statue_abs_slots = set(SWAMP_STATUE_BY_ABS_IDX.get(level_name, {}).keys())

    # Strict statue-only resolution candidate (ordered by source).
    statue_name, statue_source = _resolve_special_statue_name_with_source(
        npc_id,
        session.clientEntID,
        npc=npc,
        level_name=level_name,
        rel_base_abs=statue_rel_base_abs,
    )
    proximity_statue_name, proximity_dist_sq = _resolve_special_statue_by_player_proximity(
        session, level_name
    )
    proximity_regular_name, proximity_regular_dist_sq = _resolve_swamp_regular_by_player_proximity(
        session, level_name
    )
    prefer_regular_proximity = (
        proximity_regular_name
        and (
            not proximity_statue_name
            or (
                proximity_regular_dist_sq is not None
                and proximity_dist_sq is not None
                and float(proximity_regular_dist_sq) < float(proximity_dist_sq)
            )
        )
    )
    if (
        not statue_name
        and proximity_statue_name
        and not prefer_regular_proximity
        and (
            not npc
            or _npc_looks_like_special_statue(npc)
            or (abs_idx is not None and abs_idx not in regular_abs_slots)
        )
    ):
        statue_name = proximity_statue_name
        statue_source = "by_player_proximity"
        print(
            f"[{session.addr}] [PKT0x7A] Statue proximity lock: "
            f"npc_id={npc_id}, abs_idx={abs_idx}, statue={statue_name}, "
            f"dist_sq={int(proximity_dist_sq or 0)}, level={level_name}"
        )

    entity_kind, npc_looks_like_statue, regular_name_hint = _classify_dialogue_entity_kind(
        level_name,
        npc_id,
        npc,
        client_ent_id=session.clientEntID,
        rel_base_abs=rel_base_abs,
        statue_name=statue_name,
    )
    if (
        not statue_name
        and proximity_regular_name
        and (not proximity_statue_name or prefer_regular_proximity)
        and entity_kind != "regular"
        and (
            not npc
            or not _npc_looks_like_special_statue(npc)
            or (abs_idx is not None and abs_idx not in statue_abs_slots)
        )
    ):
        entity_kind = "regular"
        regular_name_hint = proximity_regular_name
        print(
            f"[{session.addr}] [PKT0x7A] Regular proximity lock: "
            f"npc_id={npc_id}, abs_idx={abs_idx}, npc={regular_name_hint}, "
            f"dist_sq={int(proximity_regular_dist_sq or 0)}, level={level_name}"
        )

    pinned_key = _get_pinned_dialogue_key(session, level_name, npc_id)
    if pinned_key:
        pinned_norm = _norm_dialog_key(pinned_key)
        if not any(_norm_dialog_key(k) == pinned_norm for k in level_dialogues):
            _unpin_dialogue_key(session, level_name, npc_id)
            pinned_key = None
        else:
            pinned_is_statue = _is_special_statue_dialogue_key(pinned_key)
            if pinned_is_statue != (entity_kind == "statue"):
                _unpin_dialogue_key(session, level_name, npc_id)
                pinned_key = None

    used_template_fallback = False
    if not npc:
        if level_name in SPECIAL_STATUE_LEVELS and not session.clientEntID and not statue_name:
            print(
                f"[{session.addr}] [PKT0x7A] Deferred unresolved NPC talk in statue level: "
                f"npc_id={npc_id}, level={level_name} (clientEntID missing)"
            )
            return

        # --- Direct json-id lookup (reliable for non-swamp levels) ---
        if not statue_name and not pinned_key and level_name not in SPECIAL_STATUE_LEVELS:
            seq_npc, seq_idx = _resolve_npc_by_seq_index(session, level_name, npc_id)
            if seq_npc:
                npc = seq_npc
                used_template_fallback = True
                char_name = _npc_character_name(seq_npc) or seq_npc.get("name", "?")
                print(
                    f"[{session.addr}] [PKT0x7A] NPC direct-id resolve: "
                    f"npc_id={npc_id}, abs_idx={npc_id >> 16}, template_idx={seq_idx}, "
                    f"npc={char_name}, level={level_name}"
                )
            else:
                # Fallback to old heuristic if not found by direct ID (should be rare)
                fallback_npc_cal, matched_idx_cal = _resolve_npc_template_from_client_id(
                    level_name,
                    npc_id,
                    client_ent_id=session.clientEntID,
                    session=session,
                )
                if fallback_npc_cal:
                    npc = fallback_npc_cal
                    used_template_fallback = True
                    print(
                        f"[{session.addr}] [PKT0x7A] NPC template fallback (legacy): "
                        f"npc_id={npc_id}, abs_idx={npc_id >> 16}, matched_idx={matched_idx_cal}, "
                        f"level={level_name}"
                    )

        elif not statue_name and not pinned_key:
            fallback_npc, matched_idx = _resolve_npc_template_from_client_id(
                level_name,
                npc_id,
                client_ent_id=session.clientEntID,
                session=session,
            )
            if fallback_npc:
                used_template_fallback = True
                npc = fallback_npc
                print(
                    f"[{session.addr}] [PKT0x7A] NPC template fallback: "
                    f"npc_id={npc_id}, abs_idx={npc_id >> 16}, matched_idx={matched_idx}, "
                    f"level={level_name}"
                )

                # Check if the recovered template is actually a statue
                # by examining its character_name field (e.g. "Special_Halloween_Statue_ThirdHard").
                # This is the most reliable identification since character_name is baked into
                # the JSON template and is not affected by ID remapping after zone changes.
                fallback_char_norm = _norm_dialog_key(_npc_character_name(fallback_npc))
                statue_from_template = SPECIAL_STATUE_BY_CHARACTER_NAME.get(fallback_char_norm)

                if statue_from_template:
                    # Definitively identified as a statue — skip index-based heuristics.
                    # Do NOT seed rel_base_abs from matched_idx because the template
                    # slot doesn't match the actual remapped NPC slot.
                    statue_name = statue_from_template
                    statue_source = "by_template_character_name"
                    if matched_idx is not None and _get_level_cached_statue_rel_base(session, level_name) is None:
                        statue_rel_base_abs = (npc_id >> 16) - matched_idx
                        _set_level_cached_statue_rel_base(session, level_name, statue_rel_base_abs)
                    print(
                        f"[{session.addr}] [PKT0x7A] Statue identified via template character_name: "
                        f"npc_id={npc_id}, statue={statue_name}, "
                        f"char_name={_npc_character_name(fallback_npc)}, level={level_name}"
                    )
                else:
                    # Regular NPC template — seed rel_base_abs so
                    # by_rel_base works for ALL subsequent interactions.
                    fallback_is_known_regular = matched_idx in regular_abs_slots
                    if fallback_is_known_regular:
                        if _get_level_cached_rel_base(session, level_name) is None:
                            if level_name in SPECIAL_STATUE_LEVELS and _session_player_pos(session) is None:
                                print(
                                    f"[{session.addr}] [PKT0x7A] Deferred rel-base seed (no player pos): "
                                    f"npc_id={npc_id}, abs_idx={npc_id >> 16}, matched_idx={matched_idx}, "
                                    f"level={level_name}"
                                )
                            else:
                                estimated_base = (npc_id >> 16) - matched_idx
                                _set_level_cached_rel_base(session, level_name, estimated_base)
                                rel_base_abs = estimated_base
                                print(
                                    f"[{session.addr}] [PKT0x7A] Seeded rel_base_abs={estimated_base} "
                                    f"from fallback (abs={npc_id >> 16}, idx={matched_idx})"
                                )
                        # Retry statue resolution with recovered template data and newly seeded base.
                        statue_name, statue_source = _resolve_special_statue_name_with_source(
                            npc_id,
                            session.clientEntID,
                            npc=npc,
                            level_name=level_name,
                            rel_base_abs=statue_rel_base_abs,
                        )
                    elif proximity_statue_name:
                        statue_name = proximity_statue_name
                        statue_source = "by_player_proximity"
                        npc = None
                        print(
                            f"[{session.addr}] [PKT0x7A] Statue lock override after ambiguous fallback: "
                            f"npc_id={npc_id}, matched_idx={matched_idx}, statue={statue_name}, "
                            f"dist_sq={int(proximity_dist_sq or 0)}, level={level_name}"
                        )
                    else:
                        if level_name in SPECIAL_STATUE_LEVELS and not proximity_regular_name:
                            npc = None
                            used_template_fallback = False
                        print(
                            f"[{session.addr}] [PKT0x7A] Ambiguous fallback ignored for rel-base seed: "
                            f"npc_id={npc_id}, matched_idx={matched_idx}, level={level_name}"
                        )

    # Re-classify once after template fallback; this helper is the single source of truth.
    entity_kind, npc_looks_like_statue, regular_name_hint = _classify_dialogue_entity_kind(
        level_name,
        npc_id,
        npc,
        client_ent_id=session.clientEntID,
        rel_base_abs=rel_base_abs,
        statue_name=statue_name,
    )
    if (
        not statue_name
        and proximity_regular_name
        and (not proximity_statue_name or prefer_regular_proximity)
        and entity_kind != "regular"
        and (
            not npc
            or not _npc_looks_like_special_statue(npc)
            or (abs_idx is not None and abs_idx not in statue_abs_slots)
        )
    ):
        entity_kind = "regular"
        regular_name_hint = proximity_regular_name

    # Pin safety: pin key type must match classified entity kind.
    if pinned_key:
        pinned_is_statue = _is_special_statue_dialogue_key(pinned_key)
        if pinned_is_statue != (entity_kind == "statue"):
            _unpin_dialogue_key(session, level_name, npc_id)
            pinned_key = None

    # 3. Determine Dialogue Key (strict statue-only vs normal flow)
    if statue_name and used_template_fallback and statue_source not in ("by_id", "by_rel_base", "by_rel_client", "by_template_character_name", "by_player_proximity"):
        statue_source = "by_fallback"

    dialogue_key = None
    dialogue_source = None

    if entity_kind == "statue":
        if pinned_key and _is_special_statue_dialogue_key(pinned_key):
            dialogue_key = pinned_key
            dialogue_source = "by_pin"
        else:
            dialogue_key = statue_name
            dialogue_source = statue_source

        # Fail-closed: never fall back statue interactions to regular NPC dialogue.
        if not dialogue_key:
            print(
                f"[{session.addr}] [StatueLock] unresolved "
                f"npc_id={npc_id}, abs_idx={abs_idx}, level={level_name}"
            )
            return
    else:
        if pinned_key:
            dialogue_key = pinned_key
            dialogue_source = "by_pin"
        elif regular_name_hint:
            dialogue_key = regular_name_hint
            dialogue_source = "regular_map"
        elif npc:
            # Prio: character_name > name > entType
            dialogue_key = _npc_character_name(npc) or _npc_display_name(npc)
            if dialogue_key:
                dialogue_source = "npc_template"

    # 4. Check Custom Dialogues
    if dialogue_key:
        aliased_dialogue_key = _alias_dialogue_key_for_level(level_name, dialogue_key)
        if aliased_dialogue_key != dialogue_key:
            original_key = dialogue_key
            dialogue_key = aliased_dialogue_key
            dialogue_source = f"{dialogue_source}+alias" if dialogue_source else "alias"
            print(
                f"[{session.addr}] [PKT0x7A] Dialogue key alias: "
                f"npc_id={npc_id}, {original_key} -> {dialogue_key}, level={level_name}"
            )

        # Keep statue and regular NPC rel-base calibration isolated.
        if _is_special_statue_dialogue_key(dialogue_key):
            statue_rel_base_abs = _maybe_seed_statue_rel_base(
                session, level_name, npc_id, dialogue_key
            ) or statue_rel_base_abs
        else:
            rel_base_abs = _maybe_seed_level_rel_base(session, level_name, npc_id, dialogue_key) or rel_base_abs

        custom_entry = level_dialogues.get(dialogue_key)
        resolved_dialogue_key = dialogue_key
        if not custom_entry:
            target_norm = _norm_dialog_key(dialogue_key)
            for key, entry in level_dialogues.items():
                if _norm_dialog_key(key) == target_norm:
                    custom_entry = entry
                    resolved_dialogue_key = key
                    break

        if custom_entry:
            _pin_dialogue_key(session, level_name, npc_id, resolved_dialogue_key)
            if statue_name:
                source = dialogue_source or "unknown"
                print(
                    f"[{session.addr}] [PKT0x7A] Special statue resolve: "
                    f"npc_id={npc_id}, key={resolved_dialogue_key}, source={source}, level={level_name}"
                )

            dtype = custom_entry.get("type", "bubble")
            text = _pick_custom_bubble_text(
                session,
                level_name,
                resolved_dialogue_key,
                custom_entry,
            )
            did = custom_entry.get("dialogue_id", 0)
            mid = custom_entry.get("mission_id", 0)
            
            if dtype == "skit":
                pkt = build_start_skit_packet(npc_id, did, mid)
                session.conn.sendall(pkt)
                print(
                    f"[{session.addr}] [CustomDialog] npc_id={npc_id}, "
                    f"{resolved_dialogue_key} -> Skit (0x7B)"
                )
                return
            elif dtype == "bubble":
                if text:
                    send_npc_dialog(session, npc_id, text)
                    print(
                        f"[{session.addr}] [CustomDialog] npc_id={npc_id}, "
                        f"{resolved_dialogue_key} -> Bubble: {text}"
                    )
                    return

    if not npc:
        print(f"[{session.addr}] [PKT0x7A] Unknown NPC ID {npc_id}. Available: {list(session.entities.keys())}")
        return

    # NPC internal type name:
    # This is the ONLY correct name to compare missions with.
    ent_type = _npc_character_name(npc) or npc.get("entType") or npc.get("name")

    # Normalize
    def norm(x):
        return (x or "").replace(" ", "").replace("_", "").lower()

    npc_type_norm = norm(ent_type)

    # Default values
    dialogue_id = 0
    mission_id = 0

    # Player mission data
    char_data = session.current_char_dict or {}
    player_missions = char_data.get("missions", {})

    # Check mission matches
    # Two-pass approach: collect best candidate first, then execute.
    # Priority (lower number = higher priority):
    #   1 = Offer (state=0, ContactName match)
    #   2 = Return/Complete (state=1 or 2, ReturnName match)
    #   3 = Active (state=1 or 2, ContactName match)
    #   4 = Praise (state=3, ReturnName match)
    #   5 = Praise (state=2, ContactName match — already completed, not yet returned)
    best_priority = 99
    best_mid = None
    best_mdata = None
    best_dialogue_id = 0
    best_match_type = None  # "contact" or "return"

    for mid_str, mdata in player_missions.items():
        try:
            mid = int(mid_str)
        except:
            continue

        mextra = get_mission_extra(mid)
        if not mextra:
            continue

        # Mission-side names
        contact = norm(mextra.get("ContactName"))
        ret     = norm(mextra.get("ReturnName"))

        # Normalize them BEFORE matching (auto-map via character_name)
        npc_character_name = _npc_character_name(npc)
        if contact and contact != npc_type_norm:
            # Allow character_name to solve mismatches
            if norm(mextra.get("ContactName")) == norm(npc_character_name):
                contact = npc_type_norm
        if ret and ret != npc_type_norm:
            if norm(mextra.get("ReturnName")) == norm(npc_character_name):
                ret = npc_type_norm

        # Mission state
        state = mdata.get("state", 0)  # 0=not accepted, 1=active, 2=completed, 3=turned in

        # Match: Offering the mission (highest priority)
        if npc_type_norm == contact:
            if state == 0:
                prio = 1
                did = 2  # OfferText
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "contact_offer"
            elif state == 1:
                prio = 3
                did = 3  # ActiveText
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "contact_active"
            elif state == 2:
                prio = 5
                did = 5  # PraiseText
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "contact_praise"

        # Returning the mission
        if npc_type_norm == ret:
            if state == 1:
                prio = 2
                did = None  # Will be resolved below based on CompleteCount
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "return_active"
            elif state == 2:
                prio = 2
                did = 4  # ReturnText
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "return_complete"
            elif state == 3:
                prio = 4
                did = 5  # PraiseText
                if prio < best_priority:
                    best_priority = prio
                    best_mid = mid
                    best_mdata = mdata
                    best_dialogue_id = did
                    best_match_type = "return_praise"

    # Execute the best match
    if best_mid is not None and best_match_type:
        mid = best_mid
        mdata = best_mdata
        mission_id = mid

        if best_match_type == "contact_offer":
            dialogue_id = 2  # OfferText

            # Auto-accept the mission
            mdata["state"] = 1
            save_characters(session.user_id, session.char_list)
            
            # Send 0x85 MISSION_ADDED
            m_def = get_mission_def(mid)
            is_dungeon = 1 if m_def and m_def.get("Dungeon") else 0
            
            bb_add = BitBuffer()
            bb_add.write_method_4(mid)
            bb_add.write_method_11(is_dungeon, 1) # IsDungeon flag
            body_add = bb_add.to_bytes()
            pkt_add = struct.pack(">HH", 0x85, len(body_add)) + body_add
            session.conn.sendall(pkt_add)
            
            print(f"[Mission] Player auto-accepted mission {mid}")

        elif best_match_type == "contact_active":
            dialogue_id = 3  # ActiveText

        elif best_match_type == "contact_praise":
            dialogue_id = 5  # PraiseText

        elif best_match_type == "return_active":
            # If CompleteCount is 0, they don't need to kill things, just talk to complete
            m_def = get_mission_def(mid)
            req_count = int(m_def.get("highscore", 1)) # highscore maps to CompleteCount
            if req_count <= 0:
                # Automatically complete and return it
                mdata["state"] = 3 # Turned in
                
                dialogue_id = 4 # ReturnText
                
                # Grant Rewards
                exp_reward_type = m_def.get("expreward")
                if exp_reward_type == "M":
                    from globals import send_xp_reward
                    send_xp_reward(session, session.current_char_dict.get("level", 1) * 10)
                elif exp_reward_type == "L":
                    from globals import send_xp_reward
                    send_xp_reward(session, session.current_char_dict.get("level", 1) * 20)
                    
                gold_reward_type = m_def.get("goldreward")
                if gold_reward_type == "M":
                    from globals import send_gold_reward
                    send_gold_reward(session, session.current_char_dict.get("level", 1) * 5)
                elif gold_reward_type == "L":
                    from globals import send_gold_reward
                    send_gold_reward(session, session.current_char_dict.get("level", 1) * 10)
                
                save_characters(session.user_id, session.char_list)
                
                # Send Mission Complete Packet!
                bb_comp = BitBuffer()
                bb_comp.write_method_4(mid)
                bb_comp.write_method_11(0, 1) # IsDungeon completion flag
                body_comp = bb_comp.to_bytes()
                pkt_comp = struct.pack(">HH", 0x84, len(body_comp)) + body_comp
                session.conn.sendall(pkt_comp)
                
                print(f"[Mission] Player completed Talk-to-NPC mission {mid}")
            else:
                dialogue_id = 3  # ActiveText (Still needs objectives)

        elif best_match_type == "return_complete":
            dialogue_id = 4  # ReturnText - They finished the objective, are returning it!
            
            # They turn it in.
            mdata["state"] = 3 # Turned in
            
            # Grant Rewards
            m_def = get_mission_def(mid)
            exp_reward_type = m_def.get("expreward")
            if exp_reward_type == "M":
                from globals import send_xp_reward
                send_xp_reward(session, session.current_char_dict.get("level", 1) * 10)
            elif exp_reward_type == "L":
                from globals import send_xp_reward
                send_xp_reward(session, session.current_char_dict.get("level", 1) * 20)
                
            gold_reward_type = m_def.get("goldreward")
            if gold_reward_type == "M":
                from globals import send_gold_reward
                send_gold_reward(session, session.current_char_dict.get("level", 1) * 5)
            elif gold_reward_type == "L":
                from globals import send_gold_reward
                send_gold_reward(session, session.current_char_dict.get("level", 1) * 10)
            
            save_characters(session.user_id, session.char_list)
            
            # Send Complete Packet
            bb_comp = BitBuffer()
            bb_comp.write_method_4(mid)
            bb_comp.write_method_11(0, 1) # IsDungeon completion flag
            body_comp = bb_comp.to_bytes()
            pkt_comp = struct.pack(">HH", 0x84, len(body_comp)) + body_comp
            session.conn.sendall(pkt_comp)
            
            print(f"[Mission] Player returned and completed objective mission {mid}")

        elif best_match_type == "return_praise":
            dialogue_id = 5 # PraiseText once it's fully done

    # Fallback: Bubble Chat if no mission dialogue is triggered
    if dialogue_id == 0:
        if npc_type_norm in NPC_CHATS:
            text = random.choice(NPC_CHATS[npc_type_norm])
            send_npc_dialog(session, npc_id, text)
            print(f"[{session.addr}] [PKT0x7A] Bubble Chat {ent_type}: \"{text}\"")
            return

    pkt = build_start_skit_packet(npc_id, dialogue_id, mission_id)
    session.conn.sendall(pkt)

    print(
        f"[{session.addr}] [PKT0x7A] TalkToNPC id={npc_id} entType={ent_type} → "
        f"dialogue_id={dialogue_id}, mission_id={mission_id}"
    )


def handle_lockbox_reward(session, data):
    _=data[4:]
    CAT_BITS = 3
    ID_BITS = 6
    PACK_ID = 1
    
    # All legendary dyes (rarity "L") from Game.swz.txt - using DyeName format (CamelCase)
    # Client looks up dyes by DyeName, not DisplayName
    LEGENDARY_DYES = [
        "BroodMotherBlack",      # Brood Mother Black
        "ClearcastPearl",        # Clearcast Pearl
        "WizardWoolWhite",       # Wizard Wool White
        "AstralObsidian",        # Astral Obsidian
        "GleamingGold",          # Gleaming Gold
        "ShiningSilver",         # Shining Silver
        "MightyMammothIvory",    # Mighty Mammoth Ivory
        "FieryPhoenixFeather",   # Fiery Phoenix Feather
        "VelvetValkyries",       # Velvet Valkyries
        "YearOfTheMammoth",      # Year Of The Mammoth
        "CheerocracyPackPink",   # Cheerocracy Pack Pink
        "ElegantEmerald",        # Elegant Emerald
        "LeviathanLapisLazuli",  # Leviathan Lapis Lazuli
        "AlluringAmethyst",      # Alluring Amethyst
        "SparklingTourmaline",   # Sparkling Tourmaline
        "DragonCoatRed",         # Dragon Coat Red
        "IridescentOpal",        # Iridescent Opal
        "HailToTheForest",       # Hail To The Forest
        "BrokenHeartBlack",      # Broken Heart Black
        "FrostlordSatin",        # Frostlord Satin
    ]
    
    reward_map = {
        0: ("MountLockbox01L01", True, "mount"),  # Mount (Ivorstorm Guardian)
        1: ("Lockbox01L01", True, "pet"),  # Pet (Darkheart Apparition)
        2: ("GenericBrown", True, "egg"),  # Egg -> client shows "Pet (Level 10)"
        3: ("CommonBrown", True, "egg"),  # Egg
        4: ("OrdinaryBrown", True, "egg"),  # Egg
        5: ("PlainBrown", True, "egg"),  # Egg
        6: ("RarePetFood", True, "consumable"),  # Consumable
        7: ("PetFood", True, "consumable"),  # Consumable
        8: (None, True, "gear"),  # Class Gear - gear ID selected based on player class
        9: ("TripleFind", True, "charm"),  # Charm
        10: ("DoubleFind1", True, "charm"),  # Charm
        11: ("DoubleFind2", True, "charm"),  # Charm
        12: ("DoubleFind3", True, "charm"),  # Charm
        13: ("MajorLegendaryCatalyst", True, "consumable"),  # Consumable
        14: ("MajorRareCatalyst", True, "consumable"),  # Consumable
        15: ("MinorRareCatalyst", True, "consumable"),  # Consumable
        16: ("3,000,000 Gold", True, "gold", 3000000),  # Gold (3 000 000)
        17: ("1,500,000 Gold", True, "gold", 1500000),  # Gold (1 500 000)
        18: ("750,000 Gold", True, "gold", 750000),  # Gold (750 000)
        19: (None, True, "dye"),  # Legendary Dye - actual dye name selected below
    }
    
    # Class gear mapping by player class
    # Each class has 6 gear pieces: Sword, Shield, Hat, Armor, Gloves, Boots
    CLASS_GEAR_IDS = {
        "mage": [1165, 1166, 1167, 1168, 1169, 1170],
        "rogue": [1171, 1172, 1173, 1174, 1175, 1176],
        "paladin": [1177, 1178, 1179, 1180, 1181, 1182],
    }
    
    # Class gear names for client display
    CLASS_GEAR_NAMES = {
        1165: "UniqueMageLockbox01GearSword30",
        1166: "UniqueMageLockbox01GearShield30",
        1167: "UniqueMageLockbox01GearHat30",
        1168: "UniqueMageLockbox01GearArmor30",
        1169: "UniqueMageLockbox01GearGloves30",
        1170: "UniqueMageLockbox01GearBoots30",
        1171: "UniqueRogueLockbox01GearSword30",
        1172: "UniqueRogueLockbox01GearShield30",
        1173: "UniqueRogueLockbox01GearHat30",
        1174: "UniqueRogueLockbox01GearArmor30",
        1175: "UniqueRogueLockbox01GearGloves30",
        1176: "UniqueRogueLockbox01GearBoots30",
        1177: "UniquePaladinLockbox01GearSword30",
        1178: "UniquePaladinLockbox01GearShield30",
        1179: "UniquePaladinLockbox01GearHat30",
        1180: "UniquePaladinLockbox01GearArmor30",
        1181: "UniquePaladinLockbox01GearGloves30",
        1182: "UniquePaladinLockbox01GearBoots30",
    }

    # Get player class for gear selection
    char = session.current_char_dict
    if not char:
        return
    
    player_class = char.get("class", "").lower()
    
    # ===== DUPLICATE PREVENTION FOR LEGENDARY ITEMS =====
    # Get what the player already owns
    owned_mounts = set(char.get("mounts", []))
    owned_dyes = set(char.get("OwnedDyes", []))
    owned_gear_ids = set(g.get("gearID", 0) for g in char.get("inventoryGears", []))
    owned_gear_ids.update(g.get("gearID", 0) for g in char.get("equippedGears", []))
    owned_pet_types = set(p.get("typeID", 0) for p in char.get("pets", []))
    
    # Import mount/pet/dye IDs for checking ownership
    from constants import get_mount_id, get_dye_id
    
    # Check which legendary rewards are still available
    available_rewards = {}
    
    for idx, reward_data in reward_map.items():
        reward_type = reward_data[2]
        
        if reward_type == "mount":
            mount_id = get_mount_id(reward_data[0])
            if mount_id == 0 or mount_id not in owned_mounts:
                available_rewards[idx] = reward_data
                
        elif reward_type == "pet":
            # Check if player already owns this pet type
            pet_def = next((p for p in PET_TYPES if p.get("PetName") == reward_data[0] or p.get("PetID") == reward_data[0]), None)
            if pet_def:
                pet_type_id = pet_def.get("PetID", 0)
                if pet_type_id not in owned_pet_types:
                    available_rewards[idx] = reward_data
            else:
                available_rewards[idx] = reward_data  # Unknown pet, allow it
                
        elif reward_type == "dye":
            # Dye is selected later, so we check if ANY legendary dye is available
            available_dyes = []
            for dye_name in LEGENDARY_DYES:
                dye_id = get_dye_id(dye_name)
                if dye_id == 0 or dye_id not in owned_dyes:
                    available_dyes.append(dye_name)
            if available_dyes:
                available_rewards[idx] = reward_data
                
        elif reward_type == "gear":
            # Check if any class gear is still available
            class_gears = CLASS_GEAR_IDS.get(player_class, CLASS_GEAR_IDS["paladin"])
            available_gears = [g for g in class_gears if g not in owned_gear_ids]
            if available_gears:
                available_rewards[idx] = reward_data

        elif reward_type == "egg":
            # Egg reward - adds Level 10 pet directly to inventory
            # No capacity limit for pet inventory (pets are unlimited)
            available_rewards[idx] = reward_data
                
        else:
            # Gold, consumables, charms - always available (not unique)
            available_rewards[idx] = reward_data
    
    # If no legendary rewards available, fall back to non-legendary rewards only
    if not available_rewards:
        print("[Lockbox] All legendary items owned! Falling back to non-legendary rewards.")
        available_rewards = {k: v for k, v in reward_map.items() if v[2] in ("gold", "consumable", "charm", "egg")}
    
    if not available_rewards:
        print("[Lockbox] ERROR: No rewards available at all!")
        return
    
    idx, reward_data = random.choice(list(available_rewards.items()))
    
    # For dye rewards, select a random legendary dye THE PLAYER DOESN'T OWN
    if reward_data[2] == "dye":
        available_dyes = []
        for dye_name in LEGENDARY_DYES:
            dye_id = get_dye_id(dye_name)
            if dye_id == 0 or dye_id not in owned_dyes:
                available_dyes.append(dye_name)
        if available_dyes:
            selected_dye = random.choice(available_dyes)
            reward_data = (selected_dye, True, "dye")
        else:
            # Fallback: give gold instead
            reward_data = ("750,000 Gold", True, "gold", 750000)
            idx = 18
    
    # For gear rewards, select a random class gear THE PLAYER DOESN'T OWN
    gear_id = 0
    if reward_data[2] == "gear":
        class_gears = CLASS_GEAR_IDS.get(player_class, CLASS_GEAR_IDS["paladin"])
        available_gears = [g for g in class_gears if g not in owned_gear_ids]
        if available_gears:
            gear_id = random.choice(available_gears)
            gear_name = CLASS_GEAR_NAMES.get(gear_id, f"ClassGear{gear_id}")
            reward_data = (gear_name, True, "gear", gear_id)
        else:
            # Fallback: give gold instead
            reward_data = ("750,000 Gold", True, "gold", 750000)
            idx = 18
        
    name = reward_data[0]
    needs_str = reward_data[1]
    reward_type = reward_data[2]
    gold_amount = reward_data[3] if len(reward_data) > 3 and reward_type == "gold" else 0
    reward_gear_id = reward_data[3] if len(reward_data) > 3 and reward_type == "gear" else 0
    
    # For dye rewards, do NOT convert to display name here
    # Client needs CamelCase name (e.g. "BroodMotherBlack") for icon lookup in class_18.method_996
    # Converting to "Brood Mother Black" causes Error #1009 (Null Object Reference)
    # The client handles display name conversion internally using the Dye Object
    # if reward_type == "dye":
    #    from constants import get_dye_display_name
    #    name = get_dye_display_name(name)
    
    # For egg rewards: client looks up class_14.var_233[param4] which is keyed by PetName, not EggName.
    # Sending "PlainBrown" etc. causes null lookup and Error #1009. Send the hatched pet's PetName
    # (EggID matches PetID in data) so the client can show the correct icon. Keep 'name' as egg name for grant.
    name_for_packet = name
    if reward_type == "egg":
        egg_id = get_egg_id(name)
        pet_for_display = next((p for p in PET_TYPES if p.get("PetID") == egg_id), None)
        if pet_for_display:
            name_for_packet = pet_for_display.get("PetName", name)

    # Send visual packet to client
    bb = BitBuffer()
    
    # For dye rewards, send the specific dye from the Dye Pack (Pack ID 4)
    # This allows the client to show the specific dye icon and name.
    # Lockbox legendary dye text colour: client uses Rewardpack Rarity from Game.swz.
    # DyePack01Legendary (pack 4) must have <Rarity>L</Rarity> for yellow text; see
    # extra-modules/swz-scripts/Game.swz.txt (repack into Game.swz if serving custom client).
    if reward_type == "dye":
        # Pack 4 (Dye Pack) contains a single generic dye item at index 0.
        # We must use index 0. The specific dye is determined by the name string we send.
        bb.write_method_6(4, CAT_BITS)        # Pack ID 4 = Dye Pack
        bb.write_method_6(0, ID_BITS)         # Index 0 (The only item in this pack)
    else:
        bb.write_method_6(PACK_ID, CAT_BITS)
        bb.write_method_6(idx, ID_BITS)

    
    bb.write_method_6(1 if needs_str else 0, 1)
    if needs_str:
        bb.write_method_13(name_for_packet)

    payload = bb.to_bytes()
    packet = struct.pack(">HH", 0x108, len(payload)) + payload
    session.conn.sendall(packet)

    print(f"Lockbox reward: idx={idx}, name={name}, type={reward_type}")

    
    save_needed = False
    
    
    # ALWAYS grant Royal Sigils when opening a lockbox (50-150 sigils)
    sigil_reward = random.randint(50, 150)
    current_sigils = int(char.get("SilverSigils", 0))  # Cast to int to avoid string comparison
    char["SilverSigils"] = current_sigils + sigil_reward
    
    # Send Royal Sigil reward packet (0x112)
    bb_sigil = BitBuffer()
    bb_sigil.write_method_4(sigil_reward)
    sigil_payload = bb_sigil.to_bytes()
    sigil_packet = struct.pack(">HH", 0x112, len(sigil_payload)) + sigil_payload
    session.conn.sendall(sigil_packet)
    
    save_needed = True
    print(f"[Lockbox] {char.get('name', 'Unknown')} received {sigil_reward} Royal Sigils (total: {char['SilverSigils']})")
    
    if reward_type == "gold":
        char["gold"] += gold_amount
        send_gold_reward(session, gold_amount, suppress=False)  # Show NEW notification
        save_needed = True
        print(f"[Lockbox] {char['name']} received {gold_amount} Gold")
        
    elif reward_type == "consumable":
        # Add consumable to inventory using consumableID for consistency
        from globals import send_consumable_reward
        from constants import get_consumable_id
        consumable_id = get_consumable_id(name)
        if consumable_id == 0:
            print(f"[Lockbox] Warning: Unknown consumable '{name}'")
        else:
            consumables = char.setdefault("consumables", [])
            found = False
            for entry in consumables:
                if entry.get("consumableID") == consumable_id:
                    entry["count"] = int(entry.get("count", 0)) + 1
                    found = True
                    break
            if not found:
                consumables.append({"consumableID": consumable_id, "count": 1})
            send_consumable_reward(session, name, 1)
            save_needed = True
            print(f"[Lockbox] {char['name']} received {name} (ID:{consumable_id})")
        
    elif reward_type == "charm":
        # Add charm to inventory
        from globals import send_charm_reward
        charms = char.setdefault("charms", [])
        found = False
        for entry in charms:
            if entry.get("charmName") == name:
                entry["count"] = int(entry.get("count", 0)) + 1
                found = True
                break
        if not found:
            charms.append({"charmName": name, "count": 1})
        send_charm_reward(session, name)
        save_needed = True
        print(f"[Lockbox] {char['name']} received charm {name}")
        
    elif reward_type == "mount":
        # Add mount to owned mounts
        from globals import send_mount_reward
        from constants import get_mount_id
        
        mount_id = get_mount_id(name)
        print(f"[Lockbox DEBUG] Mount lookup: name='{name}' -> mount_id={mount_id}")
        
        if mount_id != 0:
            mounts = char.setdefault("mounts", [])
            print(f"[Lockbox DEBUG] Current mounts: {mounts}")
            
            if mount_id not in mounts:
                mounts.append(mount_id)
                save_needed = True
                print(f"[Lockbox] {char['name']} received NEW mount {name} (ID: {mount_id})")
            else:
                print(f"[Lockbox] {char['name']} already owns mount {name} (ID: {mount_id})")
            
            # Always send notification for lockbox rewards (suppress=False)
            send_mount_reward(session, mount_id, suppress=False)
        else:
            print(f"[Lockbox] Warning: Unknown mount ID for {name}, skipping grant")
            
    elif reward_type == "pet":
        # Add pet to owned pets (level 1)
        pet_def = next((p for p in PET_TYPES if p.get("PetName") == name or p.get("PetID") == name), None)
        if pet_def:
            pet_type_id = pet_def["PetID"]
            starting_rank = 1
            
            pets = char.get("pets", [])
            special_id = max((p.get("special_id", 0) for p in pets), default=0) + 1
            
            new_pet = {
                "typeID": pet_type_id,
                "special_id": special_id,
                "level": starting_rank,
                "xp": 0,
            }
            
            pets.append(new_pet)
            char["pets"] = pets
            
            # Send pet notification with suppress=False to show NEW in bottom-left panel
            send_new_pet_packet(session, pet_type_id, special_id, starting_rank, suppress=False)
            save_needed = True
            print(f"[Lockbox] {char['name']} received pet {name}")
        else:
            print(f"[Lockbox] Warning: Pet definition not found for '{name}'")

    elif reward_type == "egg":
        # Egg reward - Add as Level 10 pet directly to inventory
        # (EggID matches PetID in data, so egg_id is the pet type ID)
        egg_id = get_egg_id(name)
        if egg_id and egg_id > 0:
            pet_def = next((p for p in PET_TYPES if p.get("PetID") == egg_id), None)
            if pet_def:
                pet_type_id = pet_def["PetID"]
                starting_level = 10  # Level 10 from egg reward
                
                pets = char.get("pets", [])
                special_id = max((p.get("special_id", 0) for p in pets), default=0) + 1
                
                new_pet = {
                    "typeID": pet_type_id,
                    "special_id": special_id,
                    "level": starting_level,
                    "xp": 0,
                }
                
                pets.append(new_pet)
                char["pets"] = pets
                
                # Send pet notification
                send_new_pet_packet(session, pet_type_id, special_id, starting_level, suppress=False)
                save_needed = True
                print(f"[Lockbox] {char['name']} received level {starting_level} pet {pet_def.get('DisplayName', name)}")
            else:
                print(f"[Lockbox] Warning: Pet definition not found for egg ID {egg_id}")
        else:
            print(f"[Lockbox] Warning: Unknown egg '{name}'")

    elif reward_type == "dye":
        # Add dye to OwnedDyes using integer ID (not string name)
        from globals import send_dye_reward
        from constants import get_dye_id
        
        dye_id = get_dye_id(name)
        if dye_id == 0:
            print(f"[Lockbox] Warning: Unknown dye ID for '{name}'")
        else:
            owned_dyes = char.setdefault("OwnedDyes", [])
            if dye_id not in owned_dyes:
                owned_dyes.append(dye_id)
                send_dye_reward(session, name, suppress=False)  # Show NEW notification - client uses dye's rarity
                save_needed = True
                print(f"[Lockbox] {char['name']} received dye {name} (ID: {dye_id})")
            else:
                print(f"[Lockbox] {char['name']} already owns dye {name} (ID: {dye_id})")
    
    elif reward_type == "gear":
        # Add class gear to inventory (Tier 2 = Legendary)
        if reward_gear_id > 0:
            new_gear = {
                "gearID": reward_gear_id,
                "tier": 2,  # Tier 2 = Legendary (gold/yellow notification)
                "runes": [0, 0, 0],
                "colors": [0, 0]
            }
            
            inventory = char.setdefault("inventoryGears", [])
            inventory.append(new_gear)
            
            # Send gear reward notification with tier 2 for legendary color
            send_gear_reward(session, reward_gear_id, tier=2)
            save_needed = True
            print(f"[Lockbox] {char['name']} received legendary class gear {name} (ID: {reward_gear_id}, Tier: 2)")
    
    if save_needed:
        save_characters(session.user_id, session.char_list)


def handle_buy_treasure_trove(session, data):
    """
    Handle the 0x114 packet for buying treasure troves.
    Payload contains a single byte indicating the purchase option.
    Options: x1 = 50,000 gold, x10 = 375,000 gold, x25 = 625,000 gold
    """
    raw_payload = data[4:]
    print(f"[BuyTrove DEBUG] Raw payload length: {len(raw_payload)} bytes")
    if raw_payload:
        # Print all bits for analysis
        all_bits = ''.join(format(b, '08b') for b in raw_payload)
        print(f"[BuyTrove DEBUG] Raw bits: {all_bits}")
        print(f"[BuyTrove DEBUG] Raw hex: {raw_payload.hex()}")
    
    br = BitReader(raw_payload)
    
    # Try different reading strategies to understand the packet format
    # Strategy 1: Read first 8 bits as raw value
    if len(raw_payload) >= 1:
        first_byte = raw_payload[0]
        print(f"[BuyTrove DEBUG] First byte value: {first_byte}")
    
    # Read lockbox_id (2 bits)
    lockbox_id = br.read_method_6(2)
    print(f"[BuyTrove DEBUG] lockbox_id={lockbox_id} (2 bits), remaining: {br.remaining_bits()}")
    
    # Try reading option with method_4 (variable length) instead of fixed 2 bits
    option_index = br.read_method_4()
    print(f"[BuyTrove DEBUG] option_index={option_index} (method_4)")
    
    print(f"[BuyTrove] Received: lockbox_id={lockbox_id}, option_index={option_index}")
    
    # Define costs and quantities
    TROVE_OPTIONS = {
        0: {"quantity": 1, "cost": 50000},
        1: {"quantity": 10, "cost": 375000},
        2: {"quantity": 25, "cost": 625000},
    }
    
    if option_index not in TROVE_OPTIONS:
        print(f"[BuyTrove] Invalid option index: {option_index}")
        return
    
    option = TROVE_OPTIONS[option_index]
    quantity = option["quantity"]
    cost = option["cost"]
    
    char = session.current_char_dict
    if not char:
        print("[BuyTrove] No character data found")
        return
    
    current_gold = int(char.get("gold", 0))
    
    if current_gold < cost:
        print(f"[BuyTrove] Not enough gold: {current_gold} < {cost}")
        return
    
    # Deduct gold
    char["gold"] = current_gold - cost
    
    # Add treasure troves (lockboxID = 1 for standard treasure trove)
    TROVE_LOCKBOX_ID = 1
    lockboxes = char.setdefault("lockboxes", [])
    
    # Find existing lockbox entry or create new one
    found = False
    for box in lockboxes:
        if box.get("lockboxID") == TROVE_LOCKBOX_ID:
            box["count"] = int(box.get("count", 0)) + quantity
            found = True
            break
    
    if not found:
        lockboxes.append({"lockboxID": TROVE_LOCKBOX_ID, "count": quantity})
    
    # Save character data
    save_characters(session.user_id, session.char_list)
    
    # Send gold loss notification to client (packet 0xB4)
    bb = BitBuffer()
    bb.write_method_4(cost)
    payload = bb.to_bytes()
    packet = struct.pack(">HH", 0xB4, len(payload)) + payload
    session.conn.sendall(packet)
    
    # Send lockbox inventory update to client (packet 0x104)
    # Client reads: method_6(class_15.const_300) = 2 bits for lockbox ID
    #              method_4() for count (this is the DELTA to add, not total!)
    #              method_11() for boolean flag (show notification)
    bb_lockbox = BitBuffer()
    bb_lockbox.write_method_6(TROVE_LOCKBOX_ID, 2)  # 2 bits for lockbox ID
    # Send the quantity purchased (delta), NOT the total count
    # Client adds this value to its local count
    bb_lockbox.write_method_4(quantity)
    bb_lockbox.write_method_11(1, 1)  # Show notification = true
    lockbox_payload = bb_lockbox.to_bytes()
    lockbox_packet = struct.pack(">HH", 0x104, len(lockbox_payload)) + lockbox_payload
    session.conn.sendall(lockbox_packet)
    
    # Calculate new total for logging
    new_count = 0
    for box in lockboxes:
        if box.get("lockboxID") == TROVE_LOCKBOX_ID:
            new_count = int(box.get("count", 0))
            break
    
    print(f"[BuyTrove] {char.get('name', 'Unknown')} purchased {quantity} treasure trove(s) for {cost} gold (new total: {new_count})")


def handle_buy_lockbox_keys(session, data):
    """
    Handle the 0x105 packet for buying lockbox keys with Mammoth Idols.
    Client sends: method_9(option_index) ONLY - no lockbox_id!
    Client adds keys locally and expects NO response packet.
    Options from const_356 = [1, 10, 25], costs from const_1059 = [22, 210, 470]
    """
    raw_payload = data[4:]
    print(f"[BuyKeys DEBUG] Raw payload length: {len(raw_payload)} bytes")
    if raw_payload:
        all_bits = ''.join(format(b, '08b') for b in raw_payload)
        print(f"[BuyKeys DEBUG] Raw bits: {all_bits}")
    
    br = BitReader(raw_payload)
    
    # Client sends ONLY option_index via method_9 (4-bit prefix + variable value)
    # NOT lockbox_id + option_index as previously assumed
    option_index = br.read_method_9()
    print(f"[BuyKeys DEBUG] option_index={option_index}")
    
    # Define costs and quantities for keys
    # From class_131.txt: const_356 = [1, 10, 25], const_1059 = [22, 210, 470]
    KEY_OPTIONS = {
        0: {"quantity": 1, "cost": 22},
        1: {"quantity": 10, "cost": 210},
        2: {"quantity": 25, "cost": 470},
    }
    
    if option_index not in KEY_OPTIONS:
        print(f"[BuyKeys] Invalid option index: {option_index}")
        return
    
    option = KEY_OPTIONS[option_index]
    quantity = option["quantity"]
    cost = option["cost"]
    
    char = session.current_char_dict
    if not char:
        print("[BuyKeys] No character data found")
        return
    
    current_idols = int(char.get("mammothIdols", 0))
    
    if current_idols < cost:
        print(f"[BuyKeys] Not enough Mammoth Idols: {current_idols} < {cost}")
        return
    
    # Deduct Mammoth Idols
    char["mammothIdols"] = current_idols - cost
    
    # Add Dragon Keys
    current_keys = int(char.get("DragonKeys", 0))
    char["DragonKeys"] = current_keys + quantity
    
    # Save character data
    save_characters(session.user_id, session.char_list)
    
    # Send Mammoth Idols deduction to client (packet 0xB5)
    # Client's method_1000 reads:
    #   1. method_13() - purchase name string
    #   2. method_4() - cost to deduct
    # Then: this.var_1.mMammothIdols -= cost
    bb_idols = BitBuffer()
    bb_idols.write_method_13(f"DragonKeys_x{quantity}")  # Purchase name string
    bb_idols.write_method_4(cost)  # Cost to deduct from idols
    idols_payload = bb_idols.to_bytes()
    idols_packet = struct.pack(">HH", 0xB5, len(idols_payload)) + idols_payload
    session.conn.sendall(idols_packet)
    
    print(f"[BuyKeys] {char.get('name', 'Unknown')} purchased {quantity} key(s) for {cost} Mammoth Idols")
    print(f"[BuyKeys] New totals - Keys: {char['DragonKeys']}, Idols: {char['mammothIdols']}")


def handle_hp_increase_notice(session, data):
       pass


def handle_client_hp_report(session, data):
    br = BitReader(data[4:])

    try:
        client_curr_hp = int(br.read_method_24())
    except Exception as ex:
        print(f"[{session.addr}] [HP] Failed to parse client HP report: {ex}")
        return

    # Client packet may include extra sync fields (reason + flag).
    # Read them only if they exist to stay tolerant to minor format drift.
    try:
        if br.remaining_bits() >= Game.const_390:
            _ = br.read_method_20(Game.const_390)
        if br.remaining_bits() >= 1:
            _ = br.read_method_15()
    except Exception:
        pass

    ent = session.entities.get(session.clientEntID) if session.clientEntID is not None else None

    max_hp = getattr(session, "authoritative_max_hp", None)
    if max_hp is None:
        max_hp = ent.get("max_hp") if ent else None
    try:
        max_hp = int(max_hp)
    except Exception:
        max_hp = 100
    if max_hp <= 0:
        max_hp = 100

    synced_hp = max(0, min(client_curr_hp, max_hp))
    session.authoritative_max_hp = max_hp
    session.authoritative_current_hp = int(synced_hp)
    session.last_client_hp_report_ts = time.time()

    if ent is not None:
        ent["max_hp"] = max_hp
        ent["hp"] = int(synced_hp)


#TODO...
def handle_linkupdater(session, data):
    return  # return here no point doing anything here for now at least

    br = BitReader(data[4:])

    client_elapsed = br.read_method_24()
    client_desync  = br.read_method_15()
    server_echo    = br.read_method_24()

    now_ms = int(time.time() * 1000)

    # First update → establish baseline
    if not hasattr(session, "clock_base"):
        session.clock_base = now_ms
        session.clock_offset_ms = 0
        session.last_desync_time = None

    session.client_elapsed = client_elapsed
    session.server_elapsed = server_echo

    # Compute offset (server_time - expected_client_time)
    session.clock_offset_ms = now_ms - (session.clock_base + client_elapsed)
    offset = abs(session.clock_offset_ms)

    DESYNC_THRESHOLD = 2500     # ms allowed before warning
    DESYNC_KICK_TIME = 2.0      # seconds of continuous desync before kick

    if offset > DESYNC_THRESHOLD or client_desync:
        # First time detecting desync
        if session.last_desync_time is None:
            session.last_desync_time = time.time()
            print(f"[{session.addr}] Desync detected offset={offset}ms (timer started)")
        else:
            elapsed = time.time() - session.last_desync_time
            if elapsed >= DESYNC_KICK_TIME:
                print(f"[{session.addr}] Kicking player for severe desync (offset={offset}ms)")
                session.conn.close()
                session.stop()
                return

    props = {
        "client_elapsed": client_elapsed,
        "client_desync": client_desync,
        "server_echo": server_echo,
        "clock_base": getattr(session, "clock_base", None),
        "server_now_ms": now_ms,
        "client_offset_ms": session.clock_offset_ms,
    }

    #print(f"Player [{get_active_character_name(session)}]")
    #pprint.pprint(props, indent=4)

#TODO... this is just for testing
_last_loot_id = 900000
def generate_loot_id():
    global _last_loot_id
    _last_loot_id += 1
    return _last_loot_id

def handle_grant_reward(session, data):
    br = BitReader(data[4:])

    receiver_id = br.read_method_9()
    source_id   = br.read_method_9()

    drop_item   = br.read_method_15()
    item_mult   = br.read_method_309()

    drop_gear   = br.read_method_15()
    gear_mult   = br.read_method_309()

    drop_material = br.read_method_15()
    drop_trove    = br.read_method_15()

    exp     = br.read_method_9()
    pet_exp = br.read_method_9()
    hp_gain = br.read_method_9()
    gold    = br.read_method_9()

    world_x = br.read_method_24()
    world_y = br.read_method_24()

    killing_blow = br.read_method_15()
    combo = br.read_method_9() if killing_blow else 0

    # Deduplication: Check if this source has already been processed in this level
    if not hasattr(session, "processed_reward_sources"):
        session.processed_reward_sources = set()
    
    # Check if the NPC exists and has already granted rewards (Authoritative Check)
    npc = get_npc_props(session.current_level, source_id)
    if npc:
        # Only allow reward if server marked the kill
        if not npc.get("rewards_granted", False):
            hp_val = npc.get("hp")
            if hp_val is None or hp_val > 0:
                print(f"[EXPLOIT PREVENTED] {session.addr} attempted GRANT_REWARD for alive NPC {source_id}.")
                return
            # Mark now to allow a single grant if hp <= 0
            npc["rewards_granted"] = True
        else:
            print(f"[EXPLOIT PREVENTED] {session.addr} tried to claim rewards from {source_id} again.")
            return

    reward_key = (session.current_level, source_id)
    if reward_key in session.processed_reward_sources:
        return
    session.processed_reward_sources.add(reward_key)

    # Physical Drops Only: We no longer add gold/xp directly to the character here.
    # Everything must be collected via physical loot drops (globes/gold piles).

    # --- Hybrid Loot Drop Logic ---
    # 1. Look up the source entity (Mob) to check if it's Flying.
    # 2. Flying Mobs: Spawn at Player Y (Ground) with offset.
    # 3. Ground Mobs: Spawn at Mob X/Y (Preserve Ramp Height) from packet.
    
    from game_data import get_ent_type # ensure import available if not top-level
    
    is_flying = False
    source_ent = None
    ent_name = None
    
    # Try to find source entity
    # Check session entities first
    if source_id in session.entities:
        source_ent = session.entities[source_id]
    # Check global level NPCs
    elif session.current_level in GS.level_npcs and source_id in GS.level_npcs[session.current_level]:
        source_ent = GS.level_npcs[session.current_level][source_id]
        
    ent_name = None
    if source_ent:
        ent_name = source_ent.get("name")
        ent_type_data = get_ent_type(ent_name) or {}
        if ent_type_data.get("Flying") == "True":
            is_flying = True
    else:
        ent_type_data = {}

    # Track calculated material/gear for drops
    material_id = 0
    specific_gear_id = None
    gear_tier = 0

    # OVERRIDE: If client reports zero gold, calculate proper rewards server-side.
    # The client often sends real XP but Gold=0 and Item=False for dungeon enemies.
    if gold == 0:
        char = session.current_char_dict
        p_level = char.get("level", 1) if char else 1
        
        from game_data import calculate_npc_gold, calculate_npc_exp, calculate_drop_data, get_ent_type
        from game_data import get_random_material_for_realm, get_gear_id_for_entity
        import random
        
        # Determine dungeon level from LEVEL_CONFIG for gold scaling
        from level_config import LEVEL_CONFIG
        dungeon_cfg = LEVEL_CONFIG.get(session.current_level)
        dungeon_level = dungeon_cfg[1] if dungeon_cfg else p_level  # [1] = map_id = enemy level
        
        # Dungeon-to-Realm mapping for material drops when entity name is unknown
        DUNGEON_REALM_MAP = {
            "GoblinRiverDungeon": "Goblin", "GoblinRiverDungeonHard": "Goblin",
            "DreamDragonDungeon": "Ghost", "DreamDragonDungeonHard": "Ghost",
            "GoblinMineDungeon": "Goblin", "GoblinMineDungeonHard": "Goblin",
            "SwampCaveDungeon": "Devourer", "SwampCaveDungeonHard": "Devourer",
            "SpiderNestDungeon": "Spider", "SpiderNestDungeonHard": "Spider",
            "WyrmCaveDungeon": "Wyrm", "WyrmCaveDungeonHard": "Wyrm",
            "WolfDenDungeon": "Wolf", "WolfDenDungeonHard": "Wolf",
            "SkeletonCryptDungeon": "Skeleton", "SkeletonCryptDungeonHard": "Skeleton",
            "LizardTempleDungeon": "Lizard", "LizardTempleDungeonHard": "Lizard",
            "MummyTombDungeon": "Mummy", "MummyTombDungeonHard": "Mummy",
        }
        
        # 1. Attempt Precise Calculation using entity data
        precise_gold = 0
        precise_xp = 0
        ent_data_found = False
        
        ent_name_lookup = ent_name # from earlier scope
        if not ent_name_lookup and source_id in session.entities:
             ent_name_lookup = session.entities[source_id].get("name")
             
        if ent_name_lookup:
             # Use entity's own level from EntType if available, otherwise dungeon level
             ety = get_ent_type(ent_name_lookup) or {}
             ent_level = int(ety.get("Level", dungeon_level))
             
             precise_gold = calculate_npc_gold(ent_name_lookup, ent_level)
             precise_xp = calculate_npc_exp(ent_name_lookup, ent_level)
             if precise_gold > 0 or precise_xp > 0:
                 ent_data_found = True
                 exp = precise_xp  # Always use server-calculated XP
                 gold = precise_gold
                 
                 # Recalculate Item Drops based on real data
                 drop_gear, gear_tier_val = calculate_drop_data(ent_name_lookup, ent_level)
                 if drop_gear:
                     drop_gear = True
                     gear_tier = gear_tier_val
                     specific_gear_id = get_gear_id_for_entity(ent_name_lookup)
                 
                 # Material drop (30% chance, based on entity Realm)
                 realm = ety.get("Realm")
                 if realm and realm != "PlayerPet" and random.random() < 0.30:
                     mat = get_random_material_for_realm(realm)
                     if mat:
                         material_id = mat
        
        # 2. Fallback if no entity data found (most dungeon kills)
        if not ent_data_found:
            # Use dungeon_level for gold table lookup, NOT player level
            from game_data import MONSTER_GOLD_TABLE
            idx = max(0, min(dungeon_level, len(MONSTER_GOLD_TABLE) - 1))
            base_gold = MONSTER_GOLD_TABLE[idx]
            
            # Gold: base_gold * 0.4 (minion scalar) * 0.5 + randomization
            loc10 = 0.4 * base_gold * 0.5
            calc_gold = int(loc10 + (loc10 * 2 + 1) * random.random())
            gold = max(1, calc_gold)
            
            # XP: keep client XP if it's reasonable, otherwise scale from dungeon level
            if exp <= 1:
                from level_config import is_dungeon_level
                if is_dungeon_level(session.current_level):
                    calc_xp = 50 + (dungeon_level * 15)
                    exp = int(calc_xp * random.uniform(0.8, 1.2))
                else:
                    # Overworld: use the EXP table directly with zone level
                    from game_data import MONSTER_EXP_TABLE
                    idx = max(0, min(dungeon_level, len(MONSTER_EXP_TABLE) - 1))
                    exp = max(1, MONSTER_EXP_TABLE[idx])
            
            # 10% chance for gear
            if random.random() < 0.10:
                 drop_gear = True
                 gear_tier = 1
            
            # 30% chance for materials based on dungeon realm
            dungeon_realm = DUNGEON_REALM_MAP.get(session.current_level)
            if dungeon_realm and random.random() < 0.30:
                mat = get_random_material_for_realm(dungeon_realm)
                if mat:
                    material_id = mat
        
        # Logic for HP orb (20% chance)
        if random.random() < 0.20:
             hp_gain = int(getattr(session, "authoritative_max_hp", 100) * 0.15)
             
        print(f"[Loot Override] {receiver_id} killed {ent_name_lookup or 'Unknown'} (dungeon_lvl={dungeon_level}). Loot: XP={exp}, Gold={gold}, Item={drop_gear}, Material={material_id}")
        
    
    if is_flying:
        # Use player's X and Y coordinate (Gravity Fallback)
        player_ent = session.entities.get(session.clientEntID)
        if player_ent:
            if "pos_y" in player_ent:
                world_y = int(player_ent["pos_y"])
            if "pos_x" in player_ent:
                # Add a small random offset (30-60 pixels) so loot doesn't spawn *inside* the player
                offset = random.choice([-1, 1]) * random.randint(30, 60)
                world_x = int(player_ent["pos_x"]) + offset
    else:
        # Ground Mob: Trust the coordinates reported by client (matched to mob death)
        if source_ent and "x" in source_ent and "y" in source_ent:
             world_x = int(source_ent.get("pos_x", source_ent["x"]))
             world_y = int(source_ent.get("pos_y", source_ent["y"]))

    # ---------------------------------------------------------
    # APPLY XP REWARD (Critical for client-side mobs)
    # ---------------------------------------------------------
    if exp > 0:
        # Server-side XP recalculation: always use authoritative server XP
        from game_data import calculate_npc_exp
        if ent_name:
            npc_level = int(ent_type_data.get("Level", "1"))
            server_xp = calculate_npc_exp(ent_name, npc_level)
            if server_xp > 0:
                exp = server_xp  # Always use authoritative server XP
        
        # 1. Send XP Packet to Client
        from globals import send_xp_reward
        send_xp_reward(session, exp)
        
        # 2. Update Character Data
        if session.current_char_dict:
             char = session.current_char_dict
             current_keys = char.get("xp", 0) + exp
             char["xp"] = current_keys
             
             # Check Level Up
             from game_data import get_player_level_from_xp
             old_level = char.get("level", 1)
             new_level = get_player_level_from_xp(current_keys)
             if new_level > old_level:
                 char["level"] = new_level
                 print(f"[LevelUp] {char.get('name')} {old_level}->{new_level}")

             # 3. Apply same XP to active pet (matches mob XP granted to player)
             from globals import send_pet_xp_update

             active_pet_info = char.get("activePet") or {}
             pet_type_id = int(active_pet_info.get("typeID", 0) or 0)
             pet_special_id = int(active_pet_info.get("special_id", 0) or 0)

             if pet_type_id > 0:
                 pets_list = char.get("pets", [])
                 target_pet = next(
                     (p for p in pets_list
                      if int(p.get("typeID", 0) or 0) == pet_type_id
                      and int(p.get("special_id", 0) or 0) == pet_special_id),
                     None,
                 )
                 if target_pet is None and pet_special_id == 0:
                     target_pet = next(
                         (p for p in pets_list if int(p.get("typeID", 0) or 0) == pet_type_id),
                         None,
                     )

                 if target_pet:
                     pet_xp_gain = int(exp)
                     pet_xp_total = int(target_pet.get("xp", 0) or 0) + pet_xp_gain
                     target_pet["xp"] = pet_xp_total
                     current_pet_level = int(target_pet.get("level", 1) or 1)
                     active_pet_info["xp"] = pet_xp_total
                     active_pet_info["level"] = current_pet_level

                     send_pet_xp_update(
                         session,
                         pet_type_id,
                         pet_special_id,
                         pet_xp_gain,
                         current_pet_level,
                         False,
                     )
             
             save_characters(session.user_id, session.char_list)

    # NOTE: Do NOT pass target_id here. handle_grant_reward already added source_id
    # to processed_reward_sources (line ~1133). If we pass target_id, process_drop_reward
    # will find the same key in the set and return without spawning any loot.
    process_drop_reward(session, world_x, world_y, gold, hp_gain, drop_gear, material_id=material_id, gear_tier=gear_tier, specific_gear_id=specific_gear_id)
    
    print(f"Granted Reward Request for {source_id}: XP={exp}, Gold={gold}, Item={drop_gear}")

def process_drop_reward(
    session,
    x,
    y,
    gold=0,
    hp_gain=0,
    drop_gear=False,
    material_id=0,
    target_id=0,
    gear_tier=0,
    specific_gear_id=None,
    reward_nonce=None,
):
    # Normalize coordinates to ints for BitBuffer writers
    x = int(round(x))
    y = int(round(y))
    # Initialize session tracking if needed
    if not hasattr(session, "pending_loot"):
        session.pending_loot = {}
    if not hasattr(session, "processed_reward_sources"):
        session.processed_reward_sources = set()

    # Deduplication check
    if target_id != 0:
        if reward_nonce is None:
            reward_key = (session.current_level, target_id)
        else:
            reward_key = (session.current_level, target_id, int(reward_nonce))
        if reward_key in session.processed_reward_sources:
            return
        session.processed_reward_sources.add(reward_key)

    # Drop Gold
    if gold > 0:
        lid = generate_loot_id()
        # Store for pickup verification
        session.pending_loot[lid] = {"gold": gold}
        
        pkt = build_lootdrop(
            loot_id=lid,
            x=x,
            y=y,
            gold=gold
        )
        session.conn.sendall(pkt)

    # Drop Health
    if hp_gain > 0:
        lid = generate_loot_id()
        session.pending_loot[lid] = {"health": hp_gain}
        
        pkt = build_lootdrop(
            loot_id=lid,
            x=x + random.randint(-15, 15),
            y=y + random.randint(-15, 15),
            health=hp_gain
        )
        session.conn.sendall(pkt)

    # Drop Gear
    if drop_gear:
        # Only drop gear if we have a valid specific_gear_id
        # The fallback get_random_gear_id() can return IDs without valid client graphics
        if specific_gear_id and specific_gear_id > 0:
            lid = generate_loot_id()
            gear_id = specific_gear_id
            session.pending_loot[lid] = {"gear": gear_id, "tier": gear_tier}
            
            pkt = build_lootdrop(
                loot_id=lid,
                x=x + random.randint(-20, 20),
                y=y + random.randint(-10, 10),
                gear_id=gear_id, 
                gear_tier=gear_tier
            )
            session.conn.sendall(pkt)

    # Drop Material
    if material_id and material_id > 0:
        lid = generate_loot_id()
        session.pending_loot[lid] = {"material": material_id}
        
        pkt = build_lootdrop(
            loot_id=lid,
            x=x + random.randint(-20, 20),
            y=y + random.randint(-10, 10),
            material_id=material_id
        )
        session.conn.sendall(pkt)

def build_lootdrop(
        loot_id: int,
        x: int,
        y: int,
        gear_id: int = 0,
        gear_tier: int = 0,
        material_id: int = 0,
        gold: int = 0,
        health: int = 0,
        trove: int = 0,
        dye_id: int = 0
):
    bb = BitBuffer()

    bb.write_method_4(loot_id)
    bb.write_method_45(x)
    bb.write_method_45(y)

    # Gear branch
    if gear_id > 0:
        bb.write_method_15(True)
        bb.write_method_6(gear_id, GearType.GEARTYPE_BITSTOSEND)
        bb.write_method_6(gear_tier, GearType.const_176)
        body = bb.to_bytes()
        return struct.pack(">HH", 0x32, len(body)) + body
    else:
        bb.write_method_15(False)

    # Material Branch
    if material_id > 0:
        bb.write_method_15(True)
        bb.write_method_4(material_id)
        body = bb.to_bytes()
        return struct.pack(">HH", 0x32, len(body)) + body
    else:
        bb.write_method_15(False)

    # Gold Branch
    if gold > 0:
        bb.write_method_15(True)
        bb.write_method_4(gold)
        body = bb.to_bytes()
        return struct.pack(">HH", 0x32, len(body)) + body
    else:
        bb.write_method_15(False)

    # Health Branch
    if health > 0:
        bb.write_method_15(True)
        bb.write_method_4(health)
        body = bb.to_bytes()
        return struct.pack(">HH", 0x32, len(body)) + body
    else:
        bb.write_method_15(False)

    # Chest Trove Branch
    if trove > 0:
        bb.write_method_15(True)
        bb.write_method_4(trove)
        body = bb.to_bytes()
        return struct.pack(">HH", 0x32, len(body)) + body
    else:
        bb.write_method_15(False)

    # Fallback branch: dye ID
    val = dye_id if dye_id > 0 else 1
    bb.write_method_4(val)

    body = bb.to_bytes()
    return struct.pack(">HH", 0x32, len(body)) + body
