#!/usr/bin/env python3
"""Merge newly found leads into the portal data — no duplicates.

Usage:  python3 tools/add_leads.py new_leads.json [--dry-run]

new_leads.json is a list of objects. Required: state, city, company_name,
project_name, source. Optional: locality, address, phone, email, website.
  state must be one of the portal's states (see STATES below), spelled the same.
  source is a short tag, e.g. "MahaRERA", "GujRERA", "GoaRERA", "UPRERA",
  "MPRERA", "CGRERA", "News", "Company website".

What it does
  * company_key = company name in lower case without "M/S", "Pvt", "Ltd",
    "Private", "Limited", "LLP", "Co", "Company", "The", "Inc" and punctuation
    (the rule the existing data uses), so the same builder isn't added twice.
  * A project is a duplicate if the same company already has a project with the
    same name (case/spacing/punctuation ignored) in that state — skipped.
  * New projects are appended to data/states/<State>.json.
  * data/companies_index.json is created/updated for each company (project count,
    cities, states, sources; phone/email/website only filled if empty).
  * data/meta.json: "updated" = now, and "added"[company_key] = today for every
    company that got a new project. Entries older than 120 days are dropped.
Prints a summary. Nothing is written with --dry-run.
"""
import json, os, re, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
STATES = ["Andhra Pradesh","Assam","Bihar","Chhattisgarh","Delhi","Goa","Gujarat","Haryana","Himachal Pradesh",
          "Jammu and Kashmir","Jharkhand","Karnataka","Kerala","Madhya Pradesh","Maharashtra","Odisha","Punjab",
          "Rajasthan","Tamil Nadu","Telangana","Unknown","Uttar Pradesh","Uttarakhand","West Bengal"]
# index columns
NAME, PHONE, EMAIL, WEB, MAJOR, ENRICH, CRAWLED, CUST, PCOUNT, CITIES, CMORE, ISTATES, SOURCES = range(13)

_DROP = {'private', 'pvt', 'limited', 'ltd', 'llp', 'company', 'co', 'the', 'inc'}
def key(name):
    # same rule as the existing data (matches 99.99% of current keys):
    # drop "M/S", legal suffix words and "the", keep only a-z/0-9
    s = re.sub(r'm\s*/\s*s\b\.?', ' ', (name or '').lower())
    return ''.join(w for w in re.findall(r'[a-z0-9]+', s) if w not in _DROP)
def pkey(name): return re.sub(r'[^a-z0-9]', '', (name or '').lower())
def clean(v): return re.sub(r'\s+', ' ', str(v or '')).strip()

def load(path, default):
    try:
        with open(path, encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError:
        return default

def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=True, separators=(',', ':'))  # same format as the existing files
    os.replace(tmp, path)

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    dry = '--dry-run' in sys.argv
    leads = load(sys.argv[1], None)
    if not isinstance(leads, list): sys.exit('new leads file must be a JSON list')
    today = datetime.date.today().isoformat()
    index = load(os.path.join(DATA, 'companies_index.json'), {})
    meta = load(os.path.join(DATA, 'meta.json'), {'updated': '', 'added': {}})
    meta.setdefault('added', {})
    state_rows, added, skipped, bad = {}, [], 0, []
    for i, L in enumerate(leads):
        st, comp, proj, city = clean(L.get('state')), clean(L.get('company_name')), clean(L.get('project_name')), clean(L.get('city'))
        src = clean(L.get('source')) or 'Web'
        if st not in STATES or not comp or not proj or not city:
            bad.append(f'#{i+1} {comp or "?"} / {proj or "?"} ({st or "no state"})'); continue
        ck = key(comp)
        if not ck: bad.append(f'#{i+1} empty company key'); continue
        if st not in state_rows:
            state_rows[st] = load(os.path.join(DATA, 'states', st.replace(' ', '_') + '.json'), [])
            state_rows[st + '#seen'] = {(r[6], pkey(r[2])) for r in state_rows[st]}
        seen = state_rows[st + '#seen']
        if (ck, pkey(proj)) in seen: skipped += 1; continue
        seen.add((ck, pkey(proj)))
        state_rows[st].append([city, clean(L.get('locality')), proj, comp, clean(L.get('address')), src, ck])
        e = index.get(ck)
        if not e:
            e = [comp, None, None, None, 0, 0, today, False, 0, [], 0, [], []]
            index[ck] = e
        e[PCOUNT] = (e[PCOUNT] or 0) + 1
        e[CRAWLED] = today
        if city not in e[CITIES]:
            if len(e[CITIES]) < 8: e[CITIES].append(city)
            else: e[CMORE] = (e[CMORE] or 0) + 1
        if st not in e[ISTATES]: e[ISTATES].append(st)
        if src not in e[SOURCES]: e[SOURCES].append(src)
        for col, fld in ((PHONE, 'phone'), (EMAIL, 'email'), (WEB, 'website')):
            v = clean(L.get(fld))
            if v and not e[col]: e[col] = v
        meta['added'][ck] = today
        added.append(f'{st} · {city} · {comp} — {proj}')
    cutoff = (datetime.date.today() - datetime.timedelta(days=120)).isoformat()
    meta['added'] = {k: d for k, d in meta['added'].items() if d >= cutoff}
    print(f'New projects added: {len(added)}  ·  duplicates skipped: {skipped}  ·  rejected: {len(bad)}')
    for a in added: print('  +', a)
    for b in bad: print('  ! rejected', b)
    if dry or not added:
        print('(nothing written)' if not added else '(dry run — nothing written)'); return
    for st, rows in state_rows.items():
        if st.endswith('#seen'): continue
        save(os.path.join(DATA, 'states', st.replace(' ', '_') + '.json'), rows)
    save(os.path.join(DATA, 'companies_index.json'), index)
    meta['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    meta['companies'] = len(index)
    save(os.path.join(DATA, 'meta.json'), meta)
    print('Written: data/states/*, data/companies_index.json, data/meta.json')

if __name__ == '__main__':
    main()
