"""Vérifie que ntfy.sh accepte un score au format du jeu (envoi JSON + CORS) et le restitue, sur un sujet de test séparé."""
import json, re, sys, time, urllib.request

CFG = open('config.js', encoding='utf-8').read()
TOPIC = re.search(r'ntfyTopic:\s*"([\w-]+)"', CFG).group(1) + '-selftest'
ORIGIN = 'https://tdebondant-prog.github.io'
code = 'T' + str(int(time.time()))[-4:]
pub = {'topic': TOPIC, 'title': 'Test : 1234 pts', 'message': f'1234 pts · 42.5 s · code {code} · Test', 'tags': ['trophy']}
req = urllib.request.Request('https://ntfy.sh/', data=json.dumps(pub).encode(), method='POST',
                             headers={'Content-Type': 'text/plain;charset=UTF-8', 'Origin': ORIGIN, 'User-Agent': 'subsilence-selftest'})
res = urllib.request.urlopen(req, timeout=30)
acao = res.headers.get('Access-Control-Allow-Origin')
print('publication HTTP', res.status, '| CORS', acao)
time.sleep(2)
poll = urllib.request.Request(f'https://ntfy.sh/{TOPIC}/json?poll=1&since=all', headers={'Origin': ORIGIN, 'User-Agent': 'subsilence-selftest'})
pr = urllib.request.urlopen(poll, timeout=30)
lines = pr.read().decode().splitlines()
found = [json.loads(l) for l in lines if code in l]
print('lecture HTTP', pr.status, '| CORS', pr.headers.get('Access-Control-Allow-Origin'), '| messages', len(lines), '| retrouvé', bool(found))
if found:
    print('format reçu :', {k: found[-1].get(k) for k in ('event', 'title', 'message', 'time')})
ok = res.status == 200 and acao in ('*', ORIGIN) and bool(found) and found[-1].get('message') == pub['message']
print('RÉSULTAT :', 'OK' if ok else 'ÉCHEC')
sys.exit(0 if ok else 1)
