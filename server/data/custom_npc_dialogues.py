# Custom NPC Dialogues Configuration
# This file allows defining custom dialogues for any NPC in any level.
#
# Structure:
# CUSTOM_DIALOGUES = {
#     "LevelName": {
#         "NPCName": {
#             "type": "skit" | "bubble",
#             "text": "Single bubble text",
#             "texts": ["Bubble A", "Bubble B"], # Optional rotation list
#             "dialogue_id": 0, # Optional, default 0
#             "mission_id": 0, # Optional, default 0
#         }
#     }
# }

CUSTOM_DIALOGUES = {
    "SwampRoadNorthHard": {
        # Special statues now use 5-line bubble dialogue.
        "LuBu": {
            "type": "bubble",
            "texts": [
                "Third Place, LuBu.",
                "With divine might in his arms...",
                "And holy vengeance in his swing...",
                "LuBu cut down the Green Knight.",
                "For glory and his King."
            ]
        },
        "Clintt": {
            "type": "bubble",
            "texts": [
                "First Place, Clintt.",
                "Her mastery of magic...",
                "And prowess with a staff.",
                "Shamed the Green Knight...",
                "And gave her the last laugh."
            ]
        },
        "PurpleRed": {
            "type": "bubble",
            "texts": [
                "First Place, PurpleRed.",
                "With arcane power and skill...",
                "The Green Knight did she slay.",
                "Now Purple and Red...",
                "Are the colors of the day."
            ]
        },
        "JeromeLin": {
            "type": "bubble",
            "texts": [
                "Fourth Place, JeromeLin.",
                "From the shadows he struck...",
                "His blade quick and true.",
                "JeromeLin beat the Green Knight...",
                "Many more times than did you."
            ]
        },
        # Regular NPCs with rotating bubble lines.
        # Each NPC has a unique line set to avoid cross-NPC dialog overlap.
        "DaneHard": {
            "type": "bubble",
            "texts": [
                "Fog carries voices. Ignore the ones that know your name.",
                "If your boots stop sinking, you are standing on something worse than mud.",
                "The mire hides old roads. None lead somewhere good.",
                "Keep your torch low. Light attracts things that do not blink.",
                "Stay on the stone causeways after midnight."
            ]
        },
        "SRN_Trainer01Hard": {
            "type": "bubble",
            "texts": [
                "Square your shoulders. Panic makes easy prey.",
                "Plant your rear foot before every swing.",
                "In this swamp, hesitation is a wound.",
                "Breathe, guard, strike. Repeat until sunrise.",
                "A ready guard turns fear into timing."
            ]
        },
        "YolafHard": {
            "type": "bubble",
            "texts": [
                "I marked a safe trail with blue cloth; do not follow the red.",
                "Spiders here test bridges before we do.",
                "If the reeds go silent, crouch and wait.",
                "I lost a cart at dusk; found only the wheels at dawn.",
                "When the frogs go silent, leave the waterline."
            ]
        },
        "IeldHard": {
            "type": "bubble",
            "texts": [
                "Roots remember every trespass.",
                "The willows bend toward liars first.",
                "Do not cut the pale vines; they bleed spores.",
                "The trees are restless tonight, and they know your scent.",
                "If the roots shift underfoot, step back slowly."
            ]
        },
        "SRN_Mayor01Hard": {
            "type": "bubble",
            "texts": [
                "We ration lantern oil after sunset.",
                "No one patrols alone beyond the north gate.",
                "Bring news before heroics; panic kills faster than claws.",
                "If you help this town, we remember it.",
                "At dawn we count heads before we count coin."
            ]
        },
        "SRN_Merchant01Hard": {
            "type": "bubble",
            "texts": [
                "Salt, bandages, and rope sell out first in this mire.",
                "Coins are welcome; monster fangs also trade.",
                "Buy dry tinder now, not when the rain starts.",
                "I keep antidotes under the counter. Ask quietly.",
                "If you bargain, bargain fast; dusk closes trade."
            ]
        },
        "BedeHard": {
            "type": "bubble",
            "texts": [
                "Hold formation at the bridge choke point.",
                "If one line breaks, everyone falls back to the bell tower.",
                "Mud steals speed, so fight where the ground is stone.",
                "Discipline is cheaper than funerals.",
                "You survive this mire by following orders."
            ]
        },
    },

    "SwampRoadNorth": {
        "LuBu": {
            "type": "bubble",
            "texts": [
                "Third Place, LuBu.",
                "With divine might in his arms...",
                "And holy vengeance in his swing...",
                "LuBu cut down the Green Knight.",
                "For glory and his King."
            ]
        },
        "Clintt": {
            "type": "bubble",
            "texts": [
                "First Place, Clintt.",
                "Her mastery of magic...",
                "And prowess with a staff.",
                "Shamed the Green Knight...",
                "And gave her the last laugh."
            ]
        },
        "PurpleRed": {
            "type": "bubble",
            "texts": [
                "First Place, PurpleRed.",
                "With arcane power and skill...",
                "The Green Knight did she slay.",
                "Now Purple and Red...",
                "Are the colors of the day."
            ]
        },
        "JeromeLin": {
            "type": "bubble",
            "texts": [
                "Fourth Place, JeromeLin.",
                "From the shadows he struck...",
                "His blade quick and true.",
                "JeromeLin beat the Green Knight...",
                "Many more times than did you."
            ]
        },
        "Dane": {
            "type": "bubble",
            "texts": [
                "Fog carries voices. Ignore the ones that know your name.",
                "If your boots stop sinking, you are standing on something worse than mud.",
                "The mire hides old roads. None lead somewhere good.",
                "Keep your torch low. Light attracts things that do not blink.",
                "Stay on the stone causeways after midnight."
            ]
        },
        "SRN_Trainer01": {
            "type": "bubble",
            "texts": [
                "Square your shoulders. Panic makes easy prey.",
                "Plant your rear foot before every swing.",
                "In this swamp, hesitation is a wound.",
                "Breathe, guard, strike. Repeat until sunrise.",
                "A ready guard turns fear into timing."
            ]
        },
        "Yolaf": {
            "type": "bubble",
            "texts": [
                "I marked a safe trail with blue cloth; do not follow the red.",
                "Spiders here test bridges before we do.",
                "If the reeds go silent, crouch and wait.",
                "I lost a cart at dusk; found only the wheels at dawn.",
                "When the frogs go silent, leave the waterline."
            ]
        },
        "Ield": {
            "type": "bubble",
            "texts": [
                "Roots remember every trespass.",
                "The willows bend toward liars first.",
                "Do not cut the pale vines; they bleed spores.",
                "The trees are restless tonight, and they know your scent.",
                "If the roots shift underfoot, step back slowly."
            ]
        },
        "SRN_Mayor01": {
            "type": "bubble",
            "texts": [
                "We ration lantern oil after sunset.",
                "No one patrols alone beyond the north gate.",
                "Bring news before heroics; panic kills faster than claws.",
                "If you help this town, we remember it.",
                "At dawn we count heads before we count coin."
            ]
        },
        "SRN_Merchant01": {
            "type": "bubble",
            "texts": [
                "Salt, bandages, and rope sell out first in this mire.",
                "Coins are welcome; monster fangs also trade.",
                "Buy dry tinder now, not when the rain starts.",
                "I keep antidotes under the counter. Ask quietly.",
                "If you bargain, bargain fast; dusk closes trade."
            ]
        },
        "Bede": {
            "type": "bubble",
            "texts": [
                "Hold formation at the bridge choke point.",
                "If one line breaks, everyone falls back to the bell tower.",
                "Mud steals speed, so fight where the ground is stone.",
                "Discipline is cheaper than funerals.",
                "You survive this mire by following orders."
            ]
        },
    }
}
