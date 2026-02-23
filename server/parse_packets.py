import re

iterator = 1

def parse_file(filepath):
    global iterator
    with open(filepath, 'r') as f:
        lines = f.readlines()
        
    packet_map = {}
    for line in lines:
        if "TYPE_ITERATOR =" in line and "Connection" not in line:
            m = re.search(r'TYPE_ITERATOR\s*=\s*(\d+)', line)
            if m:
                iterator = int(m.group(1))
        
        m_hard = re.search(r'public static const (\w+):uint\s*=\s*(\d+);', line)
        if m_hard:
            name = m_hard.group(1)
            val = int(m_hard.group(2))
            packet_map[name] = val
            
        m_inc = re.search(r'public static const (\w+):uint\s*=\s*TYPE_ITERATOR\+\+;', line)
        if m_inc:
            name = m_inc.group(1)
            packet_map[name] = iterator
            iterator += 1
            
        m_eq = re.search(r'public static const (\w+):uint\s*=\s*TYPE_ITERATOR;', line)
        if m_eq:
            name = m_eq.group(1)
            packet_map[name] = iterator
            
    return packet_map

c_map = parse_file('../extra-modules/ActionScripts/Connection.txt')
# LinkUpdater initializes TYPE_ITERATOR = Connection.const_868
if 'const_868' in c_map:
    iterator = c_map['const_868']

l_map = parse_file('../extra-modules/ActionScripts/LinkUpdater.txt')
full_map = {**c_map, **l_map}

targets = ['const_1235', 'const_1321', 'const_1329', 'const_1337', 'const_451', 'const_1183', 'const_791']
for k, v in full_map.items():
    if k in targets or v in [123, 132, 133, 183]:
        print(f"{k} = {v}")
