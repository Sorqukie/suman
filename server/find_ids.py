import json

with open("data/gear_data.json", "r") as f:
    data = json.load(f)
    print("Mage Items:")
    
    # Iterate all top level keys
    for k, v in data.items():
        if isinstance(v, list):
            for g in v:
                if isinstance(g, dict):
                    name = str(g.get("DisplayName", "")).lower()
                    if "sparkwood" in name or "cooltouch" in name:
                        print(f"ID {g.get('gearID')}: {g.get('DisplayName')} [{g.get('Type')}]")
