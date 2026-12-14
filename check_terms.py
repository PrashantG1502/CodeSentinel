import os
import re

base = r'd:\Projects\CodeSentinel2.0'

terms_to_check = {
    'Option A': 'Option A',
    'local isolated runner': 'local isolated runner',
    'free-tier-first': 'free-tier-first',
    'two-day': 'two-day',
    '2-day': '2-day',
    'MVP': 'MVP',
    'Proposed': 'Proposed',
    'Provisional': 'Provisional',
    'Accepted': 'Accepted',
    'TBD': 'TBD',
    'Stitch': 'Stitch',
    'Antigravity': 'Antigravity',
    'CodeSentinel': 'CodeSentinel',
    'Member 1': 'Member 1',
    'Member 2': 'Member 2',
    'Member 3': 'Member 3',
    'Member 4': 'Member 4',
}

for root, dirs, files in os.walk(base):
    for f in files:
        if f.endswith('.md'):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, base)
            with open(full, 'r', encoding='utf-8') as fp:
                content = fp.read()
            
            for term, expected in terms_to_check.items():
                pattern = re.compile(re.escape(term), re.IGNORECASE)
                for match in pattern.finditer(content):
                    matched = match.group()
                    if matched != expected:
                        if matched.lower() == expected.lower():
                            print(f'{rel}: "{matched}" vs "{expected}" at pos {match.start()}')
