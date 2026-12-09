#!/usr/bin/env python3
"""Гориво (РКЕ), курс и злато, акции во маркети и „Следи производ“.

Чита само јавни страници што дозволуваат читање (robots.txt), со искрен User-Agent и пауза.
- Гориво: актуелните цени од почетната страница на Регулаторната комисија за енергетика (erc.org.mk).
- Курс: Frankfurter (ECB). Денарот е врзан за еврото (~61,5), па другите валути се преку еврото.
- Злато и сребро: gold-api.com (јавни цени во долари за унца).
- Маркети: законските ценовници што маркетите мора да ги објават (Веро, Рамстор) — само производи на акција.
- Следи производ: lovec/watch/*.txt (1. ред: што бараш, 2. ред: највисока цена во денари).
"""
import glob
import html as H
import json
import subprocess
import tempfile
import os
import re
import smtplib
import ssl
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scan import UA, DELAY, robots  # noqa: E402

EUR_MKD = 61.5          # фиксен курс (НБРМ го држи околу 61,5)
OZ = 31.1034768         # грамови во тројанска унца
MONEY_PCT = float(os.environ.get('MONEY_ALERT_PCT') or 2)   # необично движење на злато за еден ден
FX_PCT = 1.0                                                  # необично движење на долар/франк/фунта за еден ден
MARKET_EVERY_H = 12


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'mk,en;q=0.5'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'ignore')


def load(name):
    try:
        return json.load(open(os.path.join(HERE, name), encoding='utf-8'))
    except Exception:
        return {}


def dump(name, data):
    with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))


def text(html):
    html = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', html, flags=re.S | re.I)
    return H.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' | ', html)))


def num(s):
    s = re.sub(r'[^\d.,]', '', s or '')
    if not s:
        return None
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.') if s.rfind(',') > s.rfind('.') else s.replace(',', '')
    elif ',' in s:
        s = s.replace(',', '.') if len(s.split(',')[-1]) != 3 else s.replace(',', '')
    elif s.count('.') > 1 or (len(s.split('.')[-1]) == 3 and len(s) > 4):
        s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return None


def mail(subject, body):
    user, pw, to = (os.environ.get(k) for k in ('LOVEC_SMTP_USER', 'LOVEC_SMTP_PASS', 'LOVEC_MAIL_TO'))
    if not (user and pw and to):
        print('нема поставено мејл — прескокнувам:', subject, file=sys.stderr)
        return False
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'], msg['From'], msg['To'] = subject, user, to
    try:
        with smtplib.SMTP_SSL(os.environ.get('LOVEC_SMTP_HOST') or 'smtp.gmail.com', 465, context=ssl.create_default_context()) as s:
            s.login(user, pw)
            s.sendmail(user, [x.strip() for x in to.split(',')], msg.as_string())
        return True
    except Exception as e:
        print('мејл грешка:', e, file=sys.stderr)
        return False


# ---------------- ⛽ Гориво ----------------
FUELS = [('bs95', 'Еуросупер БС-95', r'ЕУРОСУПЕР БС\s*-\s*95'), ('dizel', 'Еуродизел', r'ЕУРОДИЗЕЛ БС'),
         ('bs98', 'Еуросупер БС-98', r'ЕУРОСУПЕР БС\s*-\s*98'), ('el1', 'Екстра лесно (ЕЛ-1)', r'ЕКСТРА ЛЕСНО'),
         ('mazut', 'Мазут М-1', r'МАЗУТ')]


def fuel(now):
    old = load('gorivo.json')
    hist = old.get('hist') or []          # [{d: датум, p: {id: цена}}] — нов запис само кога ќе се смени цената
    data = dict(old, updated=now.isoformat()[:16] + 'Z')
    try:
        if not robots('https://www.erc.org.mk/').can_fetch(UA, 'https://www.erc.org.mk/'):
            raise RuntimeError('robots.txt не дозволува')
        t = text(get('https://www.erc.org.mk/'))
        i = t.find('АКТУЕЛНИ ЦЕНИ')
        seg = t[i:i + 3000] if i >= 0 else t
        p, units = {}, {}
        for k, _, rx in FUELS:
            m = re.search(rx + r'[^|]*\|[^0-9]*?([\d.,]+)\s*ден/(л|кг)', seg)
            if m:
                p[k], units[k] = float(m.group(1).replace(',', '.')), m.group(2)
        el = re.search(r'ВТ1[^0-9]{0,120}?([\d.,]+)\s*ден/kWh', seg)
        if el:
            p['struja'], units['struja'] = float(el.group(1).replace(',', '.')), 'kWh'
        if 'bs95' not in p:
            raise RuntimeError('не ги најдов цените')
        last = hist[-1]['p'] if hist else None
        if p != last:
            hist.append({'d': now.date().isoformat(), 'p': p})
            if last:
                lines = []
                for k, n, _ in FUELS:
                    if k in p and k in last and p[k] != last[k]:
                        lines.append(f"{n}: {last[k]:g} → {p[k]:g} ден ({p[k] - last[k]:+g})")
                if lines:
                    mail('⛽ Нови цени на гориво', 'Регулаторната комисија ги смени цените:\n\n' + '\n'.join(lines)
                         + '\n\nИзвор: https://www.erc.org.mk/')
        data.update(st='✅ ок', names={k: n for k, n, _ in FUELS}, units=units, now=p, hist=hist[-60:])
    except Exception as e:
        data['st'] = '❌ ' + str(e)[:80]
    print('гориво:', data.get('st'), data.get('now'), file=sys.stderr)
    dump('gorivo.json', data)


# ---------------- 💶 Курс и злато ----------------
FX = {'USD': 'Американски долар', 'CHF': 'Швајцарски франк', 'GBP': 'Британска фунта', 'TRY': 'Турска лира',
      'BGN': 'Бугарски лев', 'HUF': 'Унгарска форинта', 'CZK': 'Чешка круна', 'SEK': 'Шведска круна'}


def money(now):
    old = load('pari.json')
    days = old.get('days') or {}           # датум → {USD:.., CHF:.., XAU:.., XAG:..} (вредност во денари)
    alerts = old.get('alerts') or []
    data = dict(old, updated=now.isoformat()[:16] + 'Z', eurMkd=EUR_MKD, names=FX)
    st = []
    try:
        syms = ','.join(FX)
        if len(days) < 20:   # прв пат: историја за 60 дена
            start = (now - timedelta(days=90)).date().isoformat()
            r = json.loads(get(f'https://api.frankfurter.dev/v1/{start}..?symbols={syms}'))
            for d, rates in r.get('rates', {}).items():
                days.setdefault(d, {}).update({k: round(EUR_MKD / v, 4) for k, v in rates.items()})
        r = json.loads(get(f'https://api.frankfurter.dev/v1/latest?symbols={syms}'))
        days.setdefault(r['date'], {}).update({k: round(EUR_MKD / v, 4) for k, v in r['rates'].items()})
        st.append('курс ✅ ' + r['date'])
    except Exception as e:
        st.append('курс ❌ ' + str(e)[:50])
    try:
        today = now.date().isoformat()
        last_usd = next((days[d]['USD'] for d in sorted(days, reverse=True) if 'USD' in days[d]), None)
        for sym in ('XAU', 'XAG'):
            r = json.loads(get(f'https://api.gold-api.com/price/{sym}'))
            usd_oz = float(r['price'])
            days.setdefault(today, {})[sym] = round(usd_oz * last_usd / OZ, 2)   # денари за грам
            days[today][sym + 'usd'] = round(usd_oz, 2)                         # долари за унца
            time.sleep(1)
        st.append('злато ✅')
    except Exception as e:
        st.append('злато ❌ ' + str(e)[:50])
    keys = sorted(days)[-400:]
    days = {k: days[k] for k in keys}
    # необично движење: промена во однос на претходниот ден
    sent = {a['k'] for a in alerts}
    new = []
    for sym, lim, nm in (('XAU', MONEY_PCT, 'Злато'), ('XAG', MONEY_PCT * 1.5, 'Сребро'),
                         ('USD', FX_PCT, 'Долар'), ('CHF', FX_PCT, 'Франк'), ('GBP', FX_PCT, 'Фунта')):
        ser = [(d, days[d][sym]) for d in keys if sym in days[d]]
        if len(ser) < 2:
            continue
        (d0, v0), (d1, v1) = ser[-2], ser[-1]
        ch = (v1 - v0) / v0 * 100
        hi30 = max(v for d, v in ser[-31:-1]) if len(ser) > 5 else None
        lo30 = min(v for d, v in ser[-31:-1]) if len(ser) > 5 else None
        why = None
        if abs(ch) >= lim:
            why = f'{"скок" if ch > 0 else "пад"} {ch:+.1f}% за еден ден'
        elif hi30 and v1 > hi30 and len(ser) > 25:
            why = 'највисоко во последните 30 дена'
        elif lo30 and v1 < lo30 and len(ser) > 25:
            why = 'најниско во последните 30 дена'
        k = f'{sym}|{d1}'
        if why and k not in sent:
            new.append({'k': k, 'sym': sym, 'name': nm, 'd': d1, 'v': v1, 'ch': round(ch, 2), 'why': why})
    if new:
        unit = lambda a: 'ден/грам' if a['sym'] in ('XAU', 'XAG') else 'ден'
        mail('💶 Необично движење: ' + ', '.join(a['name'] for a in new),
             '\n'.join(f"{a['name']}: {a['v']:.2f} {unit(a)} — {a['why']}" for a in new)
             + '\n\nОва е само информација, не совет за купување или продавање.')
        alerts = (alerts + new)[-40:]
    data.update(days=days, alerts=alerts, st=' · '.join(st))
    print('пари:', data['st'], file=sys.stderr)
    dump('pari.json', data)


# ---------------- 🛒 Маркети (законски ценовници, само акции) ----------------
def rows(html):
    for r in re.finditer(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        c = [H.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', r.group(1), re.S)]
        if len(c) >= 10:
            yield c


def sale(store, name, reg, new, cat, kind, period, url):
    reg, new = num(reg), num(new)
    if not (reg and new and new < reg):
        return None
    reg, new = round(reg, 2), round(new, 2)
    return {'shop': store[0], 'store': store[1], 'name': re.sub(r'\s+', ' ', name)[:100], 'cat': cat.title()[:60],
            'old': reg, 'price': new, 'disc': round((reg - new) / reg * 100, 1), 'kind': kind[:40],
            'until': (re.findall(r'\d{1,2}[./]\d{1,2}[./]\d{4}', period) or [''])[-1], 'url': url}


def vero():
    base, out = 'https://pricelist.vero.com.mk/', []
    if not robots(base).can_fetch(UA, base + '106_1.html'):
        return [], '⛔ robots.txt не дозволува'
    for i in range(1, 25):      # ВЕРО 8 (Џон Кенеди, Чаир) — најблиску до Бутел; акциите се на првите страници
        h = get(f'{base}106_{i}.html')
        got = [sale(('vero', 'Веро'), c[0], c[5], c[6], c[4], c[8], c[9], 'https://vero.com.mk/nedelni-promocii/') for c in rows(h)]
        got = [x for x in got if x]
        out += got
        if not got or f'106_{i + 1}.html' not in h:
            break
        time.sleep(DELAY)
    return out, f'✅ {len(out)} производи на акција (Веро 8, Чаир)'


def ramstore():
    url = 'https://ramstore.com.mk/marketi/ramstore-sever/'   # Рамстор Север (Чаир)
    if not robots('https://ramstore.com.mk/').can_fetch(UA, url):
        return [], '⛔ robots.txt не дозволува'
    h = get(url, timeout=120)
    out = [x for x in (sale(('ramstore', 'Рамстор'), c[0], c[5], c[6], c[3], c[8], c[9], 'https://ramstore.com.mk/akcii/') for c in rows(h)) if x]
    return out, f'✅ {len(out)} производи на акција (Рамстор Север)'


def kam():
    base = 'https://kam.com.mk/'
    if not robots(base).can_fetch(UA, base + 'ceni-vo-marketi.nspx'):
        return [], '⛔ robots.txt не дозволува'
    req = urllib.request.Request(base + 'ShopsWeb/LoadShopList', data=b'{}', method='POST', headers={
        'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/json', 'Referer': base + 'ceni-vo-marketi.nspx'})
    shops = json.loads(urllib.request.urlopen(req, timeout=60).read().decode('utf-8'))
    shop = next((x for x in shops if x['Id'] == 13 and x.get('ShopFiles')), None) or next(x for x in shops if x.get('ShopFiles') and x.get('City') == 'Скопје')
    time.sleep(DELAY)
    pdf = urllib.request.urlopen(urllib.request.Request(base + shop['ShopFiles'][0]['RelativePath'], headers={'User-Agent': UA}), timeout=120).read()
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(pdf); f.flush()
        txt = subprocess.run(['pdftotext', '-layout', f.name, '-'], capture_output=True, text=True, timeout=120).stdout
    lines, out = txt.splitlines(), []
    for i, ln in enumerate(lines):
        m = re.search(r'(\d+)ден\.\s+(\d+)ден\.\s+(\S.*?)\s{2,}(\d\d\.\d\d\.\d{4})', ln)
        n = re.match(r'\s*(\S.*?)\s{2,}\d+ден\.', ln)
        if not (m and n):
            continue
        name = n.group(1)
        for nx in lines[i + 1:i + 3]:      # името често продолжува во следниот ред
            c = re.match(r'\s{0,14}(\S.*?)(?:\s{2,}|$)', nx)
            if c and nx.strip() and not re.search(r'\d+ден\.', c.group(1)) and len(nx) - len(nx.lstrip()) < 14:
                name += ' ' + c.group(1)
                break
        until = re.search(r'до\b.*?(\d\d\.\d\d\.\d{4})', ' '.join(lines[i:i + 3]))
        o = sale(('kam', 'КАМ'), name, m.group(1), m.group(2), '', m.group(3), until.group(1) if until else '', base + 'akcii.nspx')
        if o:
            out.append(o)
    return out, f"✅ {len(out)} производи на акција ({shop['Name']})"


TINEX_PAGES = 18     # нивниот сервер прекинува по ~20 барања, па читам во делови


def tinex(state):
    """Чита до TINEX_PAGES страници од каде што застанало минатиот пат. Враќа (готови производи или None, статус)."""
    base, org = 'https://ceni.tinex.mk/', 511       # Тинекс Карпош 3 (единствениот со објавен ценовник)
    if not robots(base).can_fetch(UA, base + 'index.php'):
        return None, '⛔ robots.txt не дозволува'
    start = state.get('page') or 1
    part = state.get('items') or [] if start > 1 else []
    last = state.get('last') or 1
    pg = start
    for pg in range(start, start + TINEX_PAGES):
        u = f'{base}index.php?org={org}&perPage=100&page={pg}'
        try:
            try:
                h = get(u)
            except Exception:   # некои TLS поставки не се согласуваат со Python — пробај со curl
                h = subprocess.run(['curl', '-sfL', '-m', '60', '-A', UA, u], capture_output=True, text=True, timeout=90, check=True).stdout
        except Exception:
            state.update(page=pg, items=part, last=last)
            return None, f'⏳ се чита во делови: {pg - 1} од {last} страници'
        if pg == 1 or not state.get('last'):
            last = max([int(x) for x in re.findall(r'page=(\d+)', h)] or [1])
        for c in re.finditer(r'<tr[^>]*>(.*?)</tr>', h, re.S):
            r = [H.unescape(re.sub(r'<[^>]+>', ' ', x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', c.group(1), re.S)]
            if len(r) >= 9 and r[6]:
                o = sale(('tinex', 'Тинекс'), r[0], r[5], r[6].split('Попуст')[0], '', r[7], r[8], 'https://www.tinex.com.mk/akcii')
                if o:
                    part.append(o)
        if pg >= last:
            state.clear()
            return part, f'✅ {len(part)} производи на акција (Карпош 3)'
        time.sleep(DELAY * 2)
    state.update(page=pg + 1, items=part, last=last)
    return None, f'⏳ се чита во делови: {pg} од {last} страници'


LEAFLETS = [
    {'name': 'Веро — неделни промоции', 'url': 'https://vero.com.mk/nedelni-promocii/'},
    {'name': 'Рамстор — акции', 'url': 'https://ramstore.com.mk/akcii/'},
    {'name': 'Тинекс — акции', 'url': 'https://www.tinex.com.mk/akcii'},
    {'name': 'Тинекс — седум дена добра цена', 'url': 'https://www.tinex.com.mk/sedumdenadobracena'},
    {'name': 'КАМ — актуелен леток', 'url': 'https://kam.com.mk/letok.nspx'},
    {'name': 'КАМ — акции', 'url': 'https://kam.com.mk/akcii.nspx'},
    {'name': 'SPAR (поранешен Кит-Го) — каталог', 'url': 'https://spar.mk/catalog'},
    {'name': 'SPAR (поранешен Кит-Го) — ценовник по маркет', 'url': 'https://spar.mk/pricelist'},
]


def markets(now):
    old = load('marketi.json')
    status = old.get('shops') or {}
    items = old.get('items') or []
    fresh = old.get('updated') and (now - datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))).total_seconds() < MARKET_EVERY_H * 3600
    if not fresh:
        for sid, name, fn in (('vero', 'Веро', vero), ('ramstore', 'Рамстор', ramstore), ('kam', 'КАМ', kam)):
            prev = [o for o in items if o['shop'] == sid]
            try:
                lst, st = fn()
            except Exception as e:
                lst, st = [], '❌ грешка: ' + str(e)[:60]
            if not lst and prev:      # празно или грешка — ги чувам претходните
                lst, st = prev, st.replace('✅ 0 производи на акција', '⚠️ страницата беше празна') + ' — прикажани се претходните'
            status[sid] = {'name': name, 'n': len(lst), 'st': st}
            items = [o for o in items if o['shop'] != sid] + lst
            print('маркети', sid, st, file=sys.stderr)
        status['spar'] = {'name': 'SPAR / Кит-Го', 'n': 0, 'st': 'ℹ️ ценовникот се вчитува со скрипта — само линк до каталогот'}
    # Тинекс: секое пуштање чита дел, додека не го прочита целиот ценовник
    tstate = old.get('tinexState') or {}
    tdone = old.get('tinexDone')
    if tstate or not tdone or (now - datetime.fromisoformat(tdone.replace('Z', '+00:00'))).total_seconds() > MARKET_EVERY_H * 3600:
        try:
            lst, st = tinex(tstate)
        except Exception as e:
            lst, st = None, '❌ грешка: ' + str(e)[:60]
        if lst is not None:
            items = [o for o in items if o['shop'] != 'tinex'] + lst
            tdone = now.isoformat()[:16] + 'Z'
        else:
            n = len([o for o in items if o['shop'] == 'tinex'])
            if n:
                st += f' (прикажани се {n} од претходно)'
        status['tinex'] = {'name': 'Тинекс', 'n': len([o for o in items if o['shop'] == 'tinex']), 'st': st}
        print('маркети tinex', st, file=sys.stderr)
    items.sort(key=lambda o: -o['disc'])
    dump('marketi.json', {'updated': now.isoformat()[:16] + 'Z' if not fresh else old['updated'], 'shops': status, 'items': items,
                          'leaflets': LEAFLETS, 'tinexState': tstate, 'tinexDone': tdone})


# ---------------- 🔔 Следи производ ----------------
CYR = dict(zip('абвгдѓежзѕијклљмнњопрстќуфхцчџш', ['a', 'b', 'v', 'g', 'd', 'gj', 'e', 'zh', 'z', 'dz', 'i', 'j', 'k', 'l', 'lj', 'm',
                                                   'n', 'nj', 'o', 'p', 'r', 's', 't', 'kj', 'u', 'f', 'h', 'c', 'ch', 'dj', 'sh']))


def norm(s):
    s = ''.join(CYR.get(ch, ch) for ch in (s or '').lower())
    return re.sub(r'[^a-z0-9]+', ' ', s.replace('w', 'v').replace('x', 'ks').replace('q', 'k').replace('y', 'i')).strip()


SYN = {'televizor': 'tv', 'telefon': 'galaxy', 'laptop': 'notebook', 'frizider': 'ladilnik', 'ladilnik': 'frizider',
       'perialna': 'masina za perenje', 'pegla': 'iron', 'kafe': 'kafe', 'mleko': 'mleko'}


def has(w, n):
    return (' ' + w) in n or (w in SYN and (' ' + SYN[w]) in n)


def watch(now):
    old = load('watch.json')
    mailed = old.get('mailed') or {}
    pool = []
    for f, src in (('shops.json', 'Попусти'), ('marketi.json', 'Маркети')):
        for o in load(f).get('items') or []:
            pool.append(dict(o, src=src, _n=' ' + norm(o['name'] + ' ' + o.get('store', '')) + ' '))
    ws, hits = [], []
    for path in sorted(glob.glob(os.path.join(HERE, 'watch', '*.txt'))):
        ln = [x.strip() for x in open(path, encoding='utf-8').read().splitlines() if x.strip()]
        if not ln:
            continue
        q = ln[0][:80]
        mx = num(ln[1]) if len(ln) > 1 else None
        words = norm(q).split()
        m = [o for o in pool if words and all(has(w, o['_n']) for w in words) and (not mx or o['price'] <= mx)]
        m.sort(key=lambda o: o['price'])
        anyp = [o for o in pool if words and all(has(w, o['_n']) for w in words)]
        rel = 'lovec/watch/' + os.path.basename(path)
        ws.append({'file': rel, 'q': q, 'max': mx, 'n': len(m), 'any': len(anyp),
                   'cheapest': min((o['price'] for o in anyp), default=None),
                   'matches': [{k: o.get(k) for k in ('name', 'store', 'price', 'old', 'url', 'src')} for o in m[:12]]})
        for o in m[:12]:
            k = f"{rel}|{o['store']}|{o['name']}|{o['price']:g}"
            if k not in mailed:
                hits.append((q, mx, o, k))
    if hits:
        body = '\n'.join(f"„{q}“" + (f" (до {mx:g} ден)" if mx else '') + f": {o['name']} — {o['price']:g} ден · {o['store']}\n   {o['url']}" for q, mx, o, k in hits[:30])
        if mail(f'🔔 Следи производ: {len(hits)} по твојата цена', 'Најдов производи по цената што ја сакаш:\n\n' + body):
            for *_, k in hits[:30]:
                mailed[k] = now.isoformat()[:16]
    keep = {w['file'] for w in ws}
    mailed = {k: v for k, v in mailed.items() if k.split('|')[0] in keep}
    dump('watch.json', {'updated': now.isoformat()[:16] + 'Z', 'watches': ws, 'mailed': mailed})
    print('следи:', len(ws), 'производи,', len(hits), 'нови погодоци', file=sys.stderr)


def main():
    now = datetime.now(timezone.utc)
    which = sys.argv[1:] or ['fuel', 'money', 'markets', 'watch']
    for name, fn in (('fuel', fuel), ('money', money), ('markets', markets), ('watch', watch)):
        if name in which:
            try:
                fn(now)
            except Exception as e:
                print(name, 'грешка:', e, file=sys.stderr)


if __name__ == '__main__':
    main()
