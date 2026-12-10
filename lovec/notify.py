"""📲 Известувања на телефон преку ntfy (https://ntfy.sh).

Каналот (topic) е таен — стои само во GitHub Secrets како NTFY_TOPIC, никогаш во кодот.
Правила: тивки часови (ноќе не ѕвони — се праќа наутро), најмногу MAX на ден, а вишокот
оди во едно збирно известување. Кои видови се вклучени пишува во lovec/notify.json.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
APP = 'https://jjs7y5ybts-rgb.github.io/Shifts/'
TZ = ZoneInfo('Europe/Skopje')
DEF = {'kinds': {'fuel': True, 'money': True, 'watch': True, 'lovec': True, 'popusti': False},
       'quiet': [23, 8], 'max': 5}
ICON = {'fuel': 'fuelpump', 'money': 'euro', 'watch': 'bell', 'lovec': 'palm_tree', 'popusti': 'label', 'vozduh': 'fog', 'vesti': 'newspaper'}


def _load(name, d):
    try:
        return json.load(open(os.path.join(HERE, name), encoding='utf-8'))
    except Exception:
        return d


def _save(name, data):
    with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))


def _cfg():
    c = dict(DEF)
    c.update(_load('notify.json', {}))
    c['kinds'] = dict(DEF['kinds'], **(c.get('kinds') or {}))
    return c


def setting(name, default=None):
    """Поставка од lovec/notify.json (пр. popustiPct — од колку % попуст да стигне известување)."""
    return _cfg().get(name, default)


def _send(topic, title, msg, page='', tag='', prio=3):
    body = {'topic': topic, 'title': title[:120], 'message': msg[:3500], 'priority': prio, 'click': APP + page}
    if tag:
        body['tags'] = [tag]
    req = urllib.request.Request('https://ntfy.sh/', data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'Lovec/1.0'})
    urllib.request.urlopen(req, timeout=20).read()


def push(kind, title, msg, page=''):
    """Прати (или зачувај за наутро). Враќа True ако е пратено или чека во ред — за да не се праќа повторно."""
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    if not topic:
        return False
    c = _cfg()
    if not c['kinds'].get(kind, True):
        print('известување исклучено:', kind, file=sys.stderr)
        return True
    now = datetime.now(TZ)
    st = _load('ntfy-state.json', {})
    if st.get('day') != now.date().isoformat():
        st = {'day': now.date().isoformat(), 'sent': 0, 'queue': st.get('queue') or []}
    q0, q1 = c['quiet']
    quiet = now.hour >= q0 or now.hour < q1
    if quiet or st['sent'] >= c['max']:
        st['queue'] = (st.get('queue') or [])[-30:] + [{'kind': kind, 'title': title, 'msg': msg, 'page': page}]
        _save('ntfy-state.json', st)
        print('известување во ред (тивки часови или лимит):', title, file=sys.stderr)
        return True
    try:
        _send(topic, title, msg, page, ICON.get(kind, ''))
        st['sent'] += 1
        _save('ntfy-state.json', st)
        print('известување пратено:', title, file=sys.stderr)
        return True
    except Exception as e:
        print('известување грешка:', e, file=sys.stderr)
        return False


def flush():
    """Наутро (или кога ќе се ослободи лимитот) ги праќа чеканите во ЕДНО збирно известување."""
    topic = os.environ.get('NTFY_TOPIC', '').strip()
    st = _load('ntfy-state.json', {})
    Q = st.get('queue') or []
    if not topic or not Q:
        return
    c = _cfg()
    now = datetime.now(TZ)
    if st.get('day') != now.date().isoformat():
        st.update(day=now.date().isoformat(), sent=0)
    q0, q1 = c['quiet']
    if now.hour >= q0 or now.hour < q1 or st['sent'] >= c['max'] + 1:
        return
    lines = [f"• {x['title']}" for x in Q[:12]] + ([f'… и уште {len(Q) - 12}'] if len(Q) > 12 else [])
    try:
        _send(topic, f'📬 {len(Q)} известувања од ноќеска' if len(Q) > 1 else Q[0]['title'],
              '\n'.join(lines) if len(Q) > 1 else Q[0]['msg'], Q[0].get('page', '') if len(Q) == 1 else '', 'mailbox')
        st.update(sent=st['sent'] + 1, queue=[])
        _save('ntfy-state.json', st)
        print('збирно известување пратено:', len(Q), file=sys.stderr)
    except Exception as e:
        print('известување грешка:', e, file=sys.stderr)


if __name__ == '__main__':          # проба: python3 lovec/notify.py
    os.environ.get('NTFY_TOPIC') or sys.exit('нема NTFY_TOPIC')
    _send(os.environ['NTFY_TOPIC'], '✅ Мои алатки', 'Известувањата работат! Вака ќе ти стигнуваат.', '', 'tada')
    print('пратено')
