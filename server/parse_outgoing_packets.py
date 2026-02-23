import re, glob
from parse_packets import full_map

results = []
for filepath in glob.glob('../extra-modules/ActionScripts/*.txt'):
    with open(filepath, 'r') as f:
        for i, line in enumerate(f):
            if "new Packet(" in line:
                m = re.search(r'new Packet\(([^)]+)\)', line)
                if m:
                    pkt_ref = m.group(1).split('.')[-1]
                    # it might be a constant name
                    val = full_map.get(pkt_ref, pkt_ref)
                    results.append(f"{filepath.split('/')[-1]}:{i+1} -> {pkt_ref} ({val})")

# Print unique values
ordered = sorted(list(set(results)))
for r in ordered:
    if "LinkUpdater" not in r:
        print(r)
