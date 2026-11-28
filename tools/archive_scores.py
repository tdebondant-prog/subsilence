"""Archive les scores publiés sur ntfy.sh dans data/scores.json et data/scores.csv (lancé par GitHub Actions)."""
import csv, datetime, json, os, re, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = open(os.path.join(ROOT, 'config.js'), encoding='utf-8').read()
TOPIC = re.search(r'ntfyTopic:\s*"([\w-]+)"', CFG).group(1)
PAT = re.compile(r'^(\d+) pts · ([\d.]+) s · code ([A-Z0-9]{4,8}) · (.+)$')
JSON_PATH = os.path.join(ROOT, 'data', 'scores.json')
CSV_PATH = os.path.join(ROOT, 'data', 'scores.csv')


def plausible(e):
    return 0 < e['dur'] < 3600 and e['score'] <= e['dur'] * 260 + 300


def fetch_live():
    req = urllib.request.Request(f'https://ntfy.sh/{TOPIC}/json?poll=1&since=all', headers={'User-Agent': 'subsilence-archive'})
    out = []
    for ln in urllib.request.urlopen(req, timeout=30).read().decode('utf-8').splitlines():
        try:
            m = json.loads(ln)
        except ValueError:
            continue
        if m.get('event') != 'message' or not isinstance(m.get('message'), str):
            continue
        k = PAT.match(m['message'].strip())
        if not k:
            continue
        out.append({'id': str(m.get('id', '')), 'time': int(m.get('time', 0)), 'name': k.group(4)[:16],
                    'score': int(k.group(1)), 'dur': float(k.group(2)), 'code': k.group(3)})
    return out


def cell(v):
    v = str(v)
    return "'" + v if v[:1] in '=+-@' else v


def main():
    os.makedirs(os.path.dirname(JSON_PATH), exist_ok=True)
    old = json.load(open(JSON_PATH, encoding='utf-8')) if os.path.exists(JSON_PATH) else []
    seen = {e['id'] for e in old}
    new = [e for e in fetch_live() if e['id'] and e['id'] not in seen]
    rows = sorted(old + new, key=lambda e: e['time'])
    print(f'{len(new)} nouveau(x) score(s), {len(rows)} au total')
    if not new and os.path.exists(CSV_PATH):
        return
    with open(JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=0)
    rank = 0
    with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['Rang', 'Pseudo', 'Score', 'Code gagnant', 'Durée (s)', 'Date et heure (Paris)', 'Suspect'])
        paris = datetime.timezone(datetime.timedelta(hours=1))
        for e in sorted(rows, key=lambda e: -e['score']):
            ok = plausible(e)
            rank += ok
            when = datetime.datetime.fromtimestamp(e['time'], paris).strftime('%d/%m/%Y %H:%M') if e['time'] else ''
            w.writerow([rank if ok else '', cell(e['name']), e['score'], e['code'], round(e['dur']), when, '' if ok else 'oui'])


if __name__ == '__main__':
    main()
