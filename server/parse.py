import re
from parse_packets import full_map

with open('grep_results.txt', 'r') as f:
    lines = f.readlines()

for line in lines:
    m = re.search(r'new Packet\(([^)]+)\)', line)
    if m:
        pkt = m.group(1).split('.')[-1]
        val = full_map.get(pkt, pkt)
        print(f"{line.split(':')[0]} -> {pkt} ({val})")
