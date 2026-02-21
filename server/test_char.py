import json

def test():
    with open("data/mage_template.json", "r") as f:
        new_char = json.load(f)

    equip = new_char.get("equippedGears", [])
    
    print(f"Loaded equip length: {len(equip)}")
    for slot_id in range(1, 7):
        gear = equip[slot_id - 1] if slot_id - 1 < len(equip) else {}
        gear_id = gear.get("gearID", 0)
        print(f"Slot {slot_id}: gear_id = {gear_id}")

test()
