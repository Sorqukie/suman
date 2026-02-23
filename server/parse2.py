import re, os
from parse_packets import full_map

results = set()
for root, dirs, files in os.walk('../extra-modules/ActionScripts'):
    for file in files:
        if file.endswith('.txt') and file != 'LinkUpdater.txt':
            filepath = os.path.join(root, file)
            with open(filepath, 'r', errors='ignore') as f:
                for line in f:
                    if "new Packet(" in line:
                        m = re.search(r'new Packet\(([^)]+)\)', line)
                        if m:
                            pkt = m.group(1).replace('LinkUpdater.', '')
                            val = full_map.get(pkt, pkt)
                            results.add(f"{file} -> {pkt} ({val})")

for r in sorted(list(results)):
    print(r)
