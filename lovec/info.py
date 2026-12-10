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
import math
import subprocess
import tempfile
import os
import re
import smtplib
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scan import UA, DELAY, robots  # noqa: E402
from notify import push, flush, setting  # noqa: E402

EUR_MKD = 61.5          # фиксен курс (НБРМ го држи околу 61,5)
OZ = 31.1034768         # грамови во тројанска унца
MONEY_PCT = float(os.environ.get('MONEY_ALERT_PCT') or 2)   # необично движење на злато за еден ден
CRYPTO = {'bitcoin': ('BTC', 'Bitcoin'), 'ethereum': ('ETH', 'Ethereum'), 'solana': ('SOL', 'Solana'), 'ripple': ('XRP', 'XRP')}
CRYPTO_PCT = 8.0    # известување кога крипто ќе скокне/падне толку % за 24 часа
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
                    push('fuel', '⛽ Нови цени на гориво', '\n'.join(lines), 'gorivo.html')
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
    crypto = old.get('crypto') or {}
    try:   # 🪙 крипто: јавниот API на CoinGecko (без клуч)
        ids = ','.join(CRYPTO)
        r = json.loads(get(f'https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=eur,usd&include_24hr_change=true'))
        for cid, (sym, nm) in CRYPTO.items():
            if cid in r:
                crypto[sym] = {'n': nm, 'eur': r[cid]['eur'], 'usd': r[cid]['usd'], 'ch': round(r[cid].get('eur_24h_change') or 0, 2)}
        st.append('крипто ✅')
    except Exception as e:
        st.append('крипто ❌ ' + str(e)[:50])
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
    for sym, c in crypto.items():   # крипто: известување при голем скок/пад за 24 часа
        k = f'{sym}|{now.date().isoformat()}'
        if abs(c['ch']) >= CRYPTO_PCT and k not in sent:
            new.append({'k': k, 'sym': sym, 'name': c['n'], 'd': now.date().isoformat(), 'v': c['eur'], 'ch': c['ch'],
                        'why': f'{"скок" if c["ch"] > 0 else "пад"} {c["ch"]:+.1f}% за 24 часа', 'eur': True})
    if new:
        unit = lambda a: 'ден/грам' if a['sym'] in ('XAU', 'XAG') else 'ден'
        push('money', '💶 ' + ', '.join(a['name'] for a in new),
             '\n'.join(f"{a['name']}: {a['v']:,.0f} €" + f" — {a['why']}" if a.get('eur') else f"{a['name']}: {a['v']:.2f} {'ден/г' if a['sym'] in ('XAU', 'XAG') else 'ден'} — {a['why']}" for a in new), 'pari.html')
        mail('💶 Необично движење: ' + ', '.join(a['name'] for a in new),
             '\n'.join(f"{a['name']}: {a['v']:,.0f} € — {a['why']}" if a.get('eur') else f"{a['name']}: {a['v']:.2f} {unit(a)} — {a['why']}" for a in new)
             + '\n\nОва е само информација, не совет за купување или продавање.')
        alerts = (alerts + new)[-40:]
    data.update(days=days, alerts=alerts, crypto=crypto, st=' · '.join(st))
    print('пари:', data['st'], file=sys.stderr)
    dump('pari.json', data)


# ---------------- 🛒 Маркети (законски ценовници, само акции) ----------------
def rows(html, n=10):
    for r in re.finditer(r'<tr[^>]*>(.*?)</tr>', html, re.S):
        c = [H.unescape(re.sub(r'<[^>]+>', ' ', x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', r.group(1), re.S)]
        if len(c) >= n:
            yield c


def sale(store, name, reg, new, cat, kind, period, url):
    reg, new = num(reg), num(new)
    if not (reg and new and new < reg):
        return None
    reg, new = round(reg, 2), round(new, 2)
    return {'shop': store[0], 'store': store[1], 'name': re.sub(r'\s+', ' ', name)[:100], 'cat': cat.title()[:60],
            'old': reg, 'price': new, 'disc': round((reg - new) / reg * 100, 1), 'kind': kind[:40],
            'until': (re.findall(r'\d{1,2}[./]\d{1,2}[./]\d{4}', period) or [''])[-1], 'url': url}


def one(name, price, sl=None):
    """Еден ред за целосниот ценовник: [име, цена, редовна цена ако е на акција]."""
    p = num(price)
    if not p:
        return None
    return [re.sub(r'\s+', ' ', name).strip()[:90], round(p, 2), sl['old'] if sl else 0]


# Секој читач враќа (акции, сите цени, статус)
def vero():
    base, out, allp = 'https://pricelist.vero.com.mk/', [], []
    if not robots(base).can_fetch(UA, base + '106_1.html'):
        return [], [], '⛔ robots.txt не дозволува'
    for i in range(1, 60):      # ВЕРО 8 (Џон Кенеди, Чаир) — најблиску до Бутел
        h = get(f'{base}106_{i}.html')
        for c in rows(h):
            o = sale(('vero', 'Веро'), c[0], c[5], c[6], c[4], c[8], c[9], 'https://vero.com.mk/nedelni-promocii/')
            if o:
                out.append(o)
            x = one(c[0], c[1], o)
            if x:
                allp.append(x)
        if f'106_{i + 1}.html' not in h:
            break
        time.sleep(DELAY)
    return out, allp, f'✅ {len(out)} на акција од {len(allp)} производи (Веро 8, Чаир)'


def ramstore():
    url = 'https://ramstore.com.mk/marketi/ramstore-sever/'   # Рамстор Север (Чаир)
    if not robots('https://ramstore.com.mk/').can_fetch(UA, url):
        return [], [], '⛔ robots.txt не дозволува'
    out, allp = [], []
    for c in rows(get(url, timeout=120)):
        o = sale(('ramstore', 'Рамстор'), c[0], c[5], c[6], c[3], c[8], c[9], 'https://ramstore.com.mk/akcii/')
        if o:
            out.append(o)
        x = one(c[0], c[1], o)
        if x:
            allp.append(x)
    return out, allp, f'✅ {len(out)} на акција од {len(allp)} производи (Рамстор Север)'


def kam():
    base = 'https://kam.com.mk/'
    if not robots(base).can_fetch(UA, base + 'ceni-vo-marketi.nspx'):
        return [], [], '⛔ robots.txt не дозволува'
    req = urllib.request.Request(base + 'ShopsWeb/LoadShopList', data=b'{}', method='POST', headers={
        'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/json', 'Referer': base + 'ceni-vo-marketi.nspx'})
    shops = json.loads(urllib.request.urlopen(req, timeout=60).read().decode('utf-8'))
    shop = next((x for x in shops if x['Id'] == 13 and x.get('ShopFiles')), None) or next(x for x in shops if x.get('ShopFiles') and x.get('City') == 'Скопје')
    time.sleep(DELAY)
    pdf = urllib.request.urlopen(urllib.request.Request(base + shop['ShopFiles'][0]['RelativePath'], headers={'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'}), timeout=120).read()
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(pdf); f.flush()
        txt = subprocess.run(['pdftotext', '-layout', f.name, '-'], capture_output=True, text=True, timeout=120).stdout
    lines, out, allp = txt.splitlines(), [], []
    for i, ln in enumerate(lines):
        n = re.match(r'\s*(\S.*?)\s{2,}(\d+)ден\.', ln)
        if not n:
            continue
        name = n.group(1)
        for nx in lines[i + 1:i + 3]:      # името често продолжува во следниот ред
            c = re.match(r'\s{0,14}(\S.*?)(?:\s{2,}|$)', nx)
            if c and nx.strip() and not re.search(r'\d+ден\.', c.group(1)) and len(nx) - len(nx.lstrip()) < 14:
                name += ' ' + c.group(1)
                break
        o = None
        m = re.search(r'(\d+)ден\.\s+(\d+)ден\.\s+(\S.*?)\s{2,}(\d\d\.\d\d\.\d{4})', ln)
        if m:
            until = re.search(r'до\b.*?(\d\d\.\d\d\.\d{4})', ' '.join(lines[i:i + 3]))
            o = sale(('kam', 'КАМ'), name, m.group(1), m.group(2), '', m.group(3), until.group(1) if until else '', base + 'akcii.nspx')
            if o:
                out.append(o)
        x = one(name, n.group(2), o)
        if x:
            allp.append(x)
    return out, allp, f"✅ {len(out)} на акција од {len(allp)} производи ({shop['Name']})"


TINEX_PAGES = 18     # нивниот сервер прекинува по ~20 барања, па читам во делови
TSTATE = 'tinex-state.json'


PAGED = {   # ценовници на „proverkanaceni“ — ист систем, се читаат во делови
    'tinex': {'base': 'https://ceni.tinex.mk/', 'org': 511, 'where': 'Карпош 3', 'url': 'https://www.tinex.com.mk/akcii'},
    'zito': {'base': 'https://zito.proverkanaceni.mk/', 'org': 8, 'where': 'Бутел 1', 'url': 'https://zito.com.mk/'},
}


def paged(sid):
    """Чита до TINEX_PAGES страници од каде што застанало минатиот пат. Кога ќе стигне до крај, враќа (акции, сите, статус)."""
    c = PAGED[sid]
    base, org, sf = c['base'], c['org'], TSTATE if sid == 'tinex' else sid + '-state.json'
    if not robots(base).can_fetch(UA, base + 'index.php'):
        return None, None, '⛔ robots.txt не дозволува'
    st = load(sf)
    start, part, allp, last = st.get('page') or 1, st.get('items') or [], st.get('all') or [], st.get('last') or 1
    if start == 1:
        part, allp = [], []
    pg = start
    for pg in range(start, start + TINEX_PAGES):
        u = f'{base}index.php?org={org}&perPage=100&page={pg}'
        try:
            try:
                h = get(u)
            except Exception:   # некои TLS поставки не се согласуваат со Python — пробај со curl
                h = subprocess.run(['curl', '-sfL', '-m', '60', '-A', UA, u], capture_output=True, text=True, timeout=90, check=True).stdout
        except Exception:
            dump(sf, {'page': pg, 'items': part, 'all': allp, 'last': last})
            return None, None, f'⏳ се чита во делови: {pg - 1} од {last} страници'
        if pg == 1:
            last = max([int(x) for x in re.findall(r'page=(\d+)', h)] or [1])
        for r in rows(h, 6):
            o = None
            if len(r) >= 9 and r[6]:
                o = sale((sid, NAMES[sid]), r[0], r[5], r[6].split('Попуст')[0], '', r[7], r[8], c['url'])
                if o:
                    part.append(o)
            x = one(r[0], r[1], o)
            if x:
                allp.append(x)
        if pg >= last:
            dump(sf, {})
            return part, allp, f'✅ {len(part)} на акција од {len(allp)} производи ({c["where"]})'
        time.sleep(DELAY * 2)
    dump(sf, {'page': pg + 1, 'items': part, 'all': allp, 'last': last})
    return None, None, f'⏳ се чита во делови: {pg} од {last} страници'


LEAFLETS = [
    {'name': 'Веро — неделни промоции', 'url': 'https://vero.com.mk/nedelni-promocii/'},
    {'name': 'Рамстор — акции', 'url': 'https://ramstore.com.mk/akcii/'},
    {'name': 'Тинекс — акции', 'url': 'https://www.tinex.com.mk/akcii'},
    {'name': 'Тинекс — седум дена добра цена', 'url': 'https://www.tinex.com.mk/sedumdenadobracena'},
    {'name': 'КАМ — актуелен леток', 'url': 'https://kam.com.mk/letok.nspx'},
    {'name': 'КАМ — акции', 'url': 'https://kam.com.mk/akcii.nspx'},
    {'name': 'Жито — акции и флаери', 'url': 'https://zito.com.mk/'},
    {'name': 'SPAR (поранешен Кит-Го) — каталог', 'url': 'https://spar.mk/catalog'},
    {'name': 'SPAR (поранешен Кит-Го) — ценовник по маркет', 'url': 'https://spar.mk/pricelist'},
]
NAMES = {'vero': 'Веро', 'ramstore': 'Рамстор', 'kam': 'КАМ', 'tinex': 'Тинекс', 'zito': 'Жито'}


def markets(now):
    old = load('marketi.json')
    ceni = load('ceni.json')
    status, items = old.get('shops') or {}, old.get('items') or []
    allp, cst = ceni.get('p') or {}, ceni.get('shops') or {}
    stamp = now.isoformat()[:16] + 'Z'
    fresh = old.get('updated') and (now - datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))).total_seconds() < MARKET_EVERY_H * 3600
    todo = [] if fresh else [('vero', vero), ('ramstore', ramstore), ('kam', kam)]
    pdone = old.get('pagedDone') or {'tinex': old.get('tinexDone')}
    for sid in PAGED:   # секое пуштање чита дел, додека не го прочита целиот ценовник
        sf = TSTATE if sid == 'tinex' else sid + '-state.json'
        d = pdone.get(sid)
        if load(sf) or not d or (now - datetime.fromisoformat(d.replace('Z', '+00:00'))).total_seconds() > MARKET_EVERY_H * 3600:
            todo.append((sid, lambda sid=sid: paged(sid)))
    for sid, fn in todo:
        try:
            sl, al, st = fn()
        except Exception as e:
            sl, al, st = [], [], '❌ грешка: ' + str(e)[:60]
        if sl is None:                       # уште чита во делови
            n = len([o for o in items if o['shop'] == sid])
            st += f' (прикажани се {n} од претходно)' if n else ''
        elif not al and allp.get(sid):       # празно или грешка — ги чувам претходните
            st = st.replace('✅ 0 на акција од 0 производи', '⚠️ страницата беше празна') + ' — прикажани се претходните'
        else:
            items = [o for o in items if o['shop'] != sid] + sl
            allp[sid] = al
            cst[sid] = {'name': NAMES[sid], 'n': len(al), 'd': stamp}
            if sid in PAGED:
                pdone[sid] = stamp
        status[sid] = {'name': NAMES[sid], 'n': len([o for o in items if o['shop'] == sid]), 'st': st}
        print('маркети', sid, st, file=sys.stderr)
    status['spar'] = {'name': 'SPAR / Кит-Го', 'n': 0, 'st': 'ℹ️ ценовникот се вчитува со скрипта — само линк до каталогот'}
    items.sort(key=lambda o: -o['disc'])
    dump('marketi.json', {'updated': old['updated'] if fresh else stamp, 'shops': status, 'items': items,
                          'leaflets': LEAFLETS, 'pagedDone': pdone, 'tinexDone': pdone.get('tinex')})
    if todo:
        dump('ceni.json', {'updated': stamp, 'shops': cst, 'p': allp})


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
    for o in load('shops.json').get('items') or []:
        pool.append(dict(o, src='Бела техника', _n=' ' + norm(o['name'] + ' ' + o.get('store', '')) + ' '))
    URL = {'vero': 'https://vero.com.mk/', 'ramstore': 'https://ramstore.com.mk/', 'kam': 'https://kam.com.mk/', 'tinex': 'https://www.tinex.com.mk/', 'zito': 'https://zito.com.mk/'}
    for sid, lst in (load('ceni.json').get('p') or {}).items():   # сите цени во маркетите
        for nm, pr, od in lst:
            pool.append({'name': nm, 'store': NAMES.get(sid, sid), 'price': pr, 'old': od or None, 'url': URL.get(sid, ''),
                         'src': 'Маркети', '_n': ' ' + norm(nm + ' ' + NAMES.get(sid, sid)) + ' '})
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
        short = '\n'.join(f"{o['name'][:50]} — {o['price']:g} ден · {o['store']}" for q, mx, o, k in hits[:6]) + (f'\n… и уште {len(hits) - 6}' if len(hits) > 6 else '')
        ok = push('watch', f'🔔 {len(hits)} по твојата цена' if len(hits) > 1 else f"🔔 {hits[0][2]['name'][:60]}", short, 'popusti.html#watch')
        if mail(f'🔔 Следи производ: {len(hits)} по твојата цена', 'Најдов производи по цената што ја сакаш:\n\n' + body) or ok:
            for *_, k in hits[:30]:
                mailed[k] = now.isoformat()[:16]
    keep = {w['file'] for w in ws}
    mailed = {k: v for k, v in mailed.items() if k.split('|')[0] in keep}
    dump('watch.json', {'updated': now.isoformat()[:16] + 'Z', 'watches': ws, 'mailed': mailed})
    print('следи:', len(ws), 'производи,', len(hits), 'нови погодоци', file=sys.stderr)


def food(now):
    import hrana
    c = load('ceni.json')
    if not c.get('p'):
        return
    r = hrana.prices(c['p'], NAMES)
    dump('hrana.json', {'updated': c.get('updated'), 'p': r})
    print('храна:', len(r), 'намирници со маркет цена', file=sys.stderr)


# ---------------- 🛣 Патарини (АМСМ) ----------------
def tolls(now):
    old = load('patarini.json')
    if old.get('updated') and (now - datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))).total_seconds() < 20 * 3600:
        return
    url = 'https://amsm.mk/sostojba-na-patishta/patarini-vo-republika-severna-makedonija/'
    if not robots('https://amsm.mk/').can_fetch(UA, url):
        return
    st = {}
    for c in rows(get(url), 4):
        m = re.match(r'(.+?)\((.+?)\)$', c[0])
        if m and num(c[2]):
            st[m.group(2).strip()] = {'seg': m.group(1).strip(), 'moto': num(c[1]), 'car': num(c[2]), 'van': num(c[3])}
    if len(st) >= 8:
        dump('patarini.json', {'updated': now.isoformat()[:16] + 'Z', 'src': url, 'st': st})
    print('патарини:', len(st), 'наплатни станици', file=sys.stderr)


# ---------------- 🎬 Кино (Cineplexx Скопје — јавната програма од нивниот сајт) ----------------
def kino(now):
    base = 'https://app.cineplexx.mk/api/'
    movies = json.loads(get(base + 'v2/movies?location=all'))
    out = []
    for m in movies:
        if str(m.get('isScheduledAtCinema')) != 'True':
            continue
        time.sleep(DELAY)
        try:
            ss = json.loads(get(f"{base}v3/moviesweb/{m['id']}/sessions?location=all"))
        except Exception:
            ss = []
        sessions = []
        for day in ss:
            for x in day.get('sessions') or []:
                tech = ' '.join(re.findall(r"'([^']+)'", str(x.get('technologies') or '')))
                sessions.append({'t': x['showtime'][:16], 'hall': x.get('screenName', ''), 'tech': tech, 'st': x.get('status', '')})
        sessions.sort(key=lambda x: x['t'])
        genres = re.findall(r"'([^']+)'", str(m.get('genres') or ''))
        out.append({'id': m['id'], 'title': m.get('titleCalculated') or m.get('title', '').lstrip('+'),
                    'orig': m.get('titleOriginalCalculated') or '', 'poster': m.get('posterImage') or '',
                    'genres': genres, 'len': int(m.get('runTime') or 0), 'age': m.get('rating') or '',
                    'start': m.get('startDate') or '', 'rate': round(float(m.get('avgRating') or 0), 1),
                    'url': 'https://www.cineplexx.mk/film/' + (m.get('shortURL') or ''), 'sessions': sessions[:80]})
    out.sort(key=lambda x: (not x['sessions'], x['sessions'][0]['t'] if x['sessions'] else 'z'))
    dump('kino.json', {'updated': now.isoformat()[:16] + 'Z', 'cinema': 'Cineplexx Скопје (Skopje City Mall)', 'movies': out})
    print('кино:', len(out), 'филмови,', sum(len(x['sessions']) for x in out), 'термини', file=sys.stderr)


# ---------------- 🎉 Настани (karti.com.mk — јавната листа на нивната почетна) + кафани (OpenStreetMap) ----------------
MES = {'јануари': 1, 'февруари': 2, 'март': 3, 'април': 4, 'мај': 5, 'јуни': 6, 'јули': 7, 'август': 8, 'септември': 9,
       'октомври': 10, 'ноември': 11, 'декември': 12}
KCAT = {'concerts': 'Концерт', 'festivals': 'Фестивал', 'theater': 'Театар', 'deca_mladinci': 'Театар', 'turski': 'Театар',
        'philharmonic': 'Филхармонија', 'opera': 'Опера и балет', 'sport': 'Спорт', 'other': 'Друго'}


def events(now):
    base = 'https://www.karti.com.mk/'
    if not robots(base).can_fetch(UA, base):
        print('настани: robots.txt не дозволува', file=sys.stderr)
        return
    h = get(base)
    out, seen = [], set()
    for m in re.finditer(r'<a class="k_event_link([^"]*)"\s+href=([^\s>]+)[^>]*>(.*?)</a>', h, re.S):
        cls, href, b = m.group(1).split(), m.group(2).strip('"\''), m.group(3)
        title = text(re.search(r'event-title[^>]*>(.*?)</h2>', b, re.S).group(1)) if 'event-title' in b else ''
        dt = re.search(r'k-events-event-date">\s*([\d\-–]+)(?:&nbsp;|\s)*<span class="mm">([^<]+)</span>(?:&nbsp;|\s)*<span class="yy">(\d{4})', b)
        venue = re.search(r'venue-details">(.*?)</div>', b, re.S)
        cost = re.search(r'class="cost">(.*?)</span>', b, re.S)
        img = re.search(r'<img[^>]+src=([^\s>]+)', b)
        if not title or href in seen:
            continue
        seen.add(href)
        d = None
        if dt and dt.group(2).strip().lower() in MES:
            day = int(re.split(r'[-–]', dt.group(1))[0])
            try:
                d = datetime(int(dt.group(3)), MES[dt.group(2).strip().lower()], day).date().isoformat()
            except ValueError:
                d = None
        if d and d < now.date().isoformat():
            continue
        cats = [KCAT[c] for c in cls if c in KCAT]
        out.append({'t': title, 'd': d, 'days': dt.group(1) if dt else '', 'venue': text(venue.group(1)) if venue else '',
                    'price': text(cost.group(1)) if cost else '', 'cat': cats[0] if cats else 'Друго',
                    'url': base + href, 'img': base + img.group(1).strip('"\'') if img else ''})
    out.sort(key=lambda e: e['d'] or '9999')
    old = load('nastani.json')
    if not out and old.get('ev'):
        print('настани: празно — ги чувам претходните', file=sys.stderr)
        return
    dump('nastani.json', {'updated': now.isoformat()[:16] + 'Z', 'src': base, 'ev': out, 'kafani': old.get('kafani') or [],
                          'kupd': old.get('kupd'), 'kafici': old.get('kafici') or [], 'cupd': old.get('cupd'),
                          'kajak': old.get('kajak') or [], 'jupd': old.get('jupd'), 'kextra': old.get('kextra') or []})
    print('настани:', len(out), file=sys.stderr)


def kafani(now):
    """Кафани во Скопје од OpenStreetMap — еднаш неделно (Overpass, а ако не одговара — Nominatim)."""
    old = load('nastani.json')
    if old.get('kupd') and (now - datetime.fromisoformat(old['kupd'].replace('Z', '+00:00'))).total_seconds() < 6 * 86400 and old.get('kafani'):
        return
    rx = '[Кк]афана|[Kk]afana|[Kk]afeana|[Кк]афеана|[Мм]еана|[Mm]eana|[Тт]аверна|[Tt]averna|[Kk]afanica|[Кк]афаница'
    found = {}

    def add(name, lat, lon, tg, area=''):
        if not name or not lat or not (re.search(rx, name) or tg.get('live_music') == 'yes'):
            return
        k = norm(name)
        if k in found:
            return
        found[k] = {'n': name.strip(), 'lat': round(float(lat), 5), 'lon': round(float(lon), 5), 'area': area,
                    'oh': tg.get('opening_hours', ''), 'ph': tg.get('phone') or tg.get('contact:phone', ''),
                    'web': tg.get('website') or tg.get('contact:website') or tg.get('contact:instagram') or tg.get('contact:facebook', ''),
                    'live': tg.get('live_music', '') == 'yes', 'cui': tg.get('cuisine', '')}
    q = ('[out:json][timeout:60];area["name:en"="Skopje"]["boundary"="administrative"]->.a;'
         '(nwr["amenity"~"restaurant|bar|pub|nightclub"]["name"~"' + rx + '"](area.a);'
         'nwr["amenity"~"restaurant|bar|pub|nightclub"]["live_music"="yes"](area.a););out center tags;')
    try:
        req = urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(),
                                     headers={'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'})
        for e in json.load(urllib.request.urlopen(req, timeout=90)).get('elements', []):
            c = e.get('center') or e
            add(e.get('tags', {}).get('name'), c.get('lat'), c.get('lon'), e.get('tags', {}))
    except Exception as e:
        print('кафани: overpass', str(e)[:80], file=sys.stderr)
    for term in ('кафана Скопје', 'kafana Skopje', 'kafeana Skopje', 'меана Скопје', 'taverna Skopje'):
        try:
            u = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(
                {'q': term, 'format': 'json', 'limit': 50, 'extratags': 1, 'addressdetails': 1})
            for e in json.loads(get(u)):
                a = e.get('address') or {}
                add(e.get('name'), e.get('lat'), e.get('lon'), e.get('extratags') or {}, a.get('suburb') or a.get('city_district') or a.get('quarter', ''))
        except Exception as e:
            print('кафани: nominatim', str(e)[:80], file=sys.stderr)
        time.sleep(1.5)
    if not found:
        return
    for k in old.get('kafani') or []:              # ако мапата не одговорила — не ги губам претходните
        found.setdefault(norm(k['n']), k)
    old['kafani'] = sorted(found.values(), key=lambda x: x['n'])
    old['kupd'] = now.isoformat()[:16] + 'Z'
    dump('nastani.json', old)
    print('кафани:', len(found), file=sys.stderr)


def kafici(now):
    """Кафичи, барови и дискотеки во Скопје од OpenStreetMap — еднаш неделно."""
    old = load('nastani.json')
    if old.get('cupd') and (now - datetime.fromisoformat(old['cupd'].replace('Z', '+00:00'))).total_seconds() < 6 * 86400 and old.get('kafici'):
        return
    S, W, N, E = 41.94, 21.32, 42.06, 21.56          # Скопје
    T = {'cafe': 'cafe', 'bar': 'bar', 'pub': 'bar', 'nightclub': 'club', 'biergarten': 'bar'}
    found = {}

    def add(e, tg, typ, area=''):
        name = (tg.get('name') or e.get('name') or '').strip()
        lat, lon = float(e.get('lat') or (e.get('center') or {}).get('lat') or 0), float(e.get('lon') or (e.get('center') or {}).get('lon') or 0)
        t = T.get(typ)
        if not name or not t or not (S < lat < N and W < lon < E) or re.search(rx_k, name):
            return
        k = norm(name) + str(round(lat, 3))
        if k in found:
            return
        found[k] = {'n': name, 'lat': round(lat, 5), 'lon': round(lon, 5), 'area': area, 't': t,
                    'oh': tg.get('opening_hours', ''), 'ph': tg.get('phone') or tg.get('contact:phone', ''),
                    'web': tg.get('website') or tg.get('contact:website') or tg.get('contact:instagram') or tg.get('contact:facebook', ''),
                    'live': tg.get('live_music', '') == 'yes'}
    rx_k = '[Кк]афана|[Kk]afana|[Мм]еана'          # кафаните се во другото јазиче
    q = f'[out:json][timeout:90];nwr["amenity"~"^(cafe|bar|pub|nightclub|biergarten)$"]["name"]({S},{W},{N},{E});out center tags;'
    try:
        req = urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(),
                                     headers={'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'})
        for e in json.load(urllib.request.urlopen(req, timeout=120)).get('elements', []):
            add(e, e.get('tags', {}), e.get('tags', {}).get('amenity'))
    except Exception as e:
        print('кафичи: overpass', str(e)[:80], file=sys.stderr)
    if len(found) < 100:                              # резерва: Nominatim, по делови од градот
        qs = [('cafe in Skopje', None), ('bar in Skopje', None), ('pub in Skopje', None), ('club Skopje', None),
              ('night club Skopje', None), ('disco Skopje', None), ('lounge bar Skopje', None), ('caffe bar Skopje', None)]
        dy, dx = (N - S) / 3, (E - W) / 3
        for i in range(3):
            for j in range(3):
                vb = f'{W + j * dx},{S + (i + 1) * dy},{W + (j + 1) * dx},{S + i * dy}'
                qs += [('cafe', vb), ('bar', vb), ('pub', vb)]
        for term, vb in qs:
            prm = {'q': term, 'format': 'json', 'limit': 50, 'extratags': 1, 'addressdetails': 1, 'countrycodes': 'mk'}
            if vb:
                prm.update({'viewbox': vb, 'bounded': 1})
            try:
                for e in json.loads(get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(prm))):
                    a = e.get('address') or {}
                    add(e, dict(e.get('extratags') or {}, name=e.get('name')), e.get('type'),
                        a.get('suburb') or a.get('city_district') or a.get('quarter', ''))
            except Exception as e:
                print('кафичи: nominatim', str(e)[:80], file=sys.stderr)
            time.sleep(1.5)
    if not found:
        return
    for k in old.get('kafici') or []:
        found.setdefault(norm(k['n']) + str(round(k['lat'], 3)), k)
    old['kafici'] = sorted(found.values(), key=lambda x: x['n'].lower())
    old['cupd'] = now.isoformat()[:16] + 'Z'
    dump('nastani.json', old)
    print('кафичи:', len(found), {t: sum(1 for x in found.values() if x['t'] == t) for t in ('cafe', 'bar', 'club')}, file=sys.stderr)


def kajak(now):
    """Телефони (и места што ги нема на мапата) од kajak.mk — јавен водич; еднаш неделно, бавно."""
    old = load('nastani.json')
    if old.get('jupd') and (now - datetime.fromisoformat(old['jupd'].replace('Z', '+00:00'))).total_seconds() < 6 * 86400 and old.get('kajak'):
        return phones(old)
    base = 'https://kajak.mk/'
    rb = robots(base)
    urls = [u for u in re.findall(r'<loc>(https://kajak\.mk/gastronomija/[^<]+)</loc>', get(base + 'sitemap.xml', 120)) if 'skopje' in u]
    urls = sorted(set(urls), key=lambda u: u.endswith('-en'))            # македонските прво
    out, tels = [], set()
    for u in urls:
        if not rb.can_fetch(UA, u):
            continue
        try:
            h = get(u)
        except Exception:
            continue
        time.sleep(DELAY)
        for b in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', h, re.S):
            try:
                j = json.loads(b)
            except Exception:
                continue
            for x in (j if isinstance(j, list) else j.get('@graph', [j])):
                if not isinstance(x, dict) or x.get('@type') in ('BreadcrumbList', 'TravelAgency', 'WebSite', 'Organization') or not x.get('telephone'):
                    continue
                tel = re.sub(r'[^\d+]', '', x['telephone'])
                if tel.startswith('0'):
                    tel = '+389' + tel[1:]
                if tel in tels:
                    continue
                tels.add(tel)
                loc = (x.get('address') or {}).get('addressLocality', '') if isinstance(x.get('address'), dict) else ''
                g = re.match(r'\s*(4[12]\.\d+)\s*,\s*(2[0-2]\.\d+)', loc or '')
                name = re.split(r'\s+[–—-]\s+|:\s|,\s*(?:Скопје|Skopje)', x.get('name', ''))[0].strip()
                out.append({'n': name, 'ph': tel, 'url': u, 'typ': x.get('@type', ''),
                            'lat': float(g.group(1)) if g else None, 'lon': float(g.group(2)) if g else None})
    if not out:
        return phones(old)
    old['kajak'], old['jupd'] = out, now.isoformat()[:16] + 'Z'
    print('kajak:', len(out), 'места со телефон', file=sys.stderr)
    phones(old)


def phones(d):
    """Им дава телефон на кафаните и кафичите што немаат, по име (и близина); додава места што фалат."""
    K = d.get('kajak') or []
    if not K:
        return
    key = lambda n: re.sub(r'\b(kafana|kafeana|restoran|restaurant|caffe|cafe|kafe|bar|pub|gostilnica|bistro|lounge|i|and)\b', ' ', norm(n)).split()
    def match(item):
        a = set(key(item['n']))
        best = None
        for k in K:
            b = set(key(k['n']))
            if not a or not b or not (a == b or (len(a) > 1 and a <= b) or (len(b) > 1 and b <= a)):   # „Rakija Bar“ ≠ „Ракија Бар Калдрма“
                continue
            if item.get('lat') and k.get('lat') and abs(item['lat'] - k['lat']) + abs(item['lon'] - k['lon']) > 0.02:
                continue
            best = k
            break
        return best
    used, n = set(), 0
    for lst in ('kafani', 'kafici'):
        for it in d.get(lst) or []:
            m = match(it)
            if m:
                used.add(m['ph'])
                if not it.get('ph'):
                    it['ph'] = m['ph']
                    n += 1
                it.setdefault('kj', m['url'])
    extra = []
    for k in K:
        if k['ph'] in used:
            continue
        nn = norm(k['n'])
        t = 'kafana' if re.search(r'kafan|kafean|mean|mehan|gostilnic|tavern|skara|skar', nn) else \
            'club' if re.search(r'club|klub|disko|disco', nn) else 'bar' if re.search(r'\bbar\b|pub|lounge|wine|vin', nn) else \
            'cafe' if re.search(r'kafe|cafe|caffe|coffee|kafi|slatk|pastry|bakery', nn) else 'rest'
        extra.append({'n': k['n'], 'ph': k['ph'], 'lat': k['lat'], 'lon': k['lon'], 't': t, 'kj': k['url'], 'area': ''})
    d['kextra'] = extra
    dump('nastani.json', d)
    print('телефони: додадени', n, '· нови места', len(extra), file=sys.stderr)



def eaqi(pm25, pm10):
    """Европски индекс за квалитет на воздух од PM2.5 и PM10."""
    B = {'pm25': [0, 10, 20, 25, 50, 75], 'pm10': [0, 20, 40, 50, 100, 150]}
    out = 0
    for k, v in (('pm25', pm25), ('pm10', pm10)):
        if v is None:
            continue
        b = B[k]
        s = 100 + (v - b[5]) / b[5] * 50
        for i in range(1, 6):
            if v < b[i]:
                s = (i - 1) * 20 + 20 * (v - b[i - 1]) / (b[i] - b[i - 1])
                break
        out = max(out, s)
    return round(out)


PULSE = ['skopje', 'bitola', 'tetovo', 'kumanovo', 'ohrid', 'strumica', 'stip', 'veles', 'gostivar', 'kicevo', 'kocani', 'kavadarci', 'prilep', 'struga', 'radovis', 'delcevo']


def vozduh(now):
    """Мерења од сензорите на pulse.eco (отворени податоци) за страницата Воздух."""
    old = load('vozduh.json')
    out = []
    for c in PULSE:
        try:
            names = {x['sensorId']: x.get('description') or '' for x in json.loads(get('https://%s.pulse.eco/rest/sensor' % c, 20))}
            cur = json.loads(get('https://%s.pulse.eco/rest/current' % c, 20))
        except Exception as e:
            print('pulse', c, e, file=sys.stderr)
            out += [x for x in old.get('s', []) if x.get('c') == c]
            continue
        by = {}
        for x in cur:
            try:
                t = datetime.fromisoformat(x['stamp'].replace('Z', '+00:00'))
                if (now - t).total_seconds() > 6 * 3600:
                    continue
                la, lo = map(float, x['position'].split(','))
                v = float(x['value'])
            except Exception:
                continue
            k = by.setdefault(x['sensorId'], {'c': c, 'n': names.get(x['sensorId'], '')[:60], 'la': round(la, 4), 'lo': round(lo, 4), 't': x['stamp'][:16]})
            k[x['type']] = v
            k['t'] = max(k['t'], x['stamp'][:16])
        out += list(by.values())
        time.sleep(1)
    if not out:
        return
    al = old.get('al', '')
    la, lo, place = setting('vozduhHome', [42.061, 21.409, 'Горно Оризари'])
    near = [x for x in out if (x.get('pm10') is not None or x.get('pm25') is not None)
            and math.hypot((x['la'] - la) * 111, (x['lo'] - lo) * 83) < 3
            and (now - datetime.fromisoformat(x['t'] + '+00:00')).total_seconds() < 4 * 3600]
    if near:
        def avg(k):
            v = [x[k] for x in near if x.get(k) is not None]
            return sum(v) / len(v) if v else None
        idx = eaqi(avg('pm25'), avg('pm10'))
        day = now.astimezone(timezone(timedelta(hours=1))).date().isoformat()
        print('воздух дома:', place, idx)
        if idx >= setting('vozduhMin', 80) and al != day:
            lab = 'многу лош' if idx < 100 else 'екстремно лош'
            msg = 'Индекс %d (%s). PM10 %s, PM2.5 %s µg/m³ (норма 50 / 25). Затвори прозорци, не тренирај надвор.' % (
                idx, lab, round(avg('pm10')) if avg('pm10') else '–', round(avg('pm25')) if avg('pm25') else '–')
            if push('vozduh', '🌫 Загаден воздух: ' + place, msg, 'vozduh.html'):
                al = day
    dump('vozduh.json', {'upd': now.isoformat(timespec='minutes'), 'al': al, 's': out})
    print('воздух:', len(out), 'сензори')


# ---------------- 📰 Вести (RSS од Time.mk, кој ги собира сите македонски медиуми) ----------------
NEWS = [('makedonija', 'Македонија'), ('skopje', 'Скопје'), ('ekonomija', 'Економија'), ('svet', 'Свет'),
        ('sport', 'Спорт'), ('zdravje', 'Здравје'), ('avto', 'Авто'), ('magazin', 'Магазин')]


def vesti(now):
    old = load('vesti.json')
    seen = {x['u']: x for x in old.get('it') or []}
    rp = robots('https://time.mk/')
    st = []
    for cid, cname in NEWS:
        url = 'https://time.mk/rss/' + cid
        if not rp.can_fetch(UA, url):
            st.append(cname + ': robots.txt не дозволува')
            continue
        try:
            x = get(url, 30)
        except Exception as e:
            st.append(f'{cname}: {str(e)[:40]}')
            continue
        for it in re.findall(r'<item>(.*?)</item>', x, re.S):
            def tag(t):
                m = re.search(r'<%s>(.*?)</%s>' % (t, t), it, re.S)
                return H.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m.group(1))).strip() if m else ''
            u, t = tag('link'), tag('title')
            if not u or not t:
                continue
            src = ''
            if ' | ' in t:
                t, src = t.rsplit(' | ', 1)
            try:
                d = datetime.strptime(tag('pubDate'), '%a, %d %b %Y %H:%M:%S %z').astimezone(timezone.utc).isoformat()[:16] + 'Z'
            except Exception:
                d = now.isoformat()[:16] + 'Z'
            o = seen.get(u) or {'u': u, 't': t[:200], 's': src[:40], 'd': d, 'c': []}
            if cname not in o['c']:
                o['c'].append(cname)
            seen[u] = o
        time.sleep(1)
    lim = (now - timedelta(days=3)).isoformat()[:16] + 'Z'
    items = sorted((o for o in seen.values() if o['d'] >= lim), key=lambda o: o['d'], reverse=True)[:700]
    # 🔔 клучни зборови (lovec/vesti/*.txt, секој ред е една тема; сите зборови од редот мора да ги има во насловот)
    kws = []
    for path in sorted(glob.glob(os.path.join(HERE, 'vesti', '*.txt'))):
        kws += [ln.strip() for ln in open(path, encoding='utf-8').read().splitlines() if ln.strip() and not ln.startswith('#')]
    sent = set(old.get('sent') or [])
    hits = []
    if old.get('it'):          # прв пат не праќам ништо (сите би биле „нови“)
        for o in items:
            if o['u'] in sent:
                continue
            n = ' ' + norm(o['t']) + ' '
            for k in kws:
                w = norm(k).split()
                if w and all(has(a, n) for a in w):
                    hits.append((k, o))
                    break
    if hits:
        short = '\n'.join(f"• {o['t'][:90]}" + (f" ({o['s']})" if o['s'] else '') for k, o in hits[:5]) + (f'\n… и уште {len(hits) - 5}' if len(hits) > 5 else '')
        title = '📰 ' + (hits[0][1]['t'][:80] if len(hits) == 1 else f'{len(hits)} вести за: ' + ', '.join(sorted({k for k, o in hits}))[:60])
        if push('vesti', title, short, 'vesti.html'):
            sent |= {o['u'] for k, o in hits}
    keep = {o['u'] for o in items}
    dump('vesti.json', {'upd': now.isoformat()[:16] + 'Z', 'cats': [c for _, c in NEWS], 'kw': kws, 'st': st,
                        'it': items, 'sent': sorted(sent & keep)})
    print('вести:', len(items), 'наслови,', len(hits), 'по клучен збор', st, file=sys.stderr)


# ---------------- 🚦 Состојба на патишта (АМСМ, дневни информации) ----------------
def patista(now):
    url = 'https://amsm.mk/sostojba-na-patishta/dnevni-informacii/'
    old = load('patista.json')
    if not robots('https://amsm.mk/').can_fetch(UA, url):
        print('патишта: robots.txt не дозволува', file=sys.stderr)
        return
    try:
        h = get(url, 40)
    except Exception as e:
        print('патишта грешка:', e, file=sys.stderr)
        return
    pub = re.search(r'roadConditionsPublished\s*=\s*"(\d{4}-\d\d-\d\d)T[^|]*\|\s*(\d\d:\d\d)', h)
    i = h.find('СОСТОЈБА')
    if i < 0:
        print('патишта: не го најдов текстот', file=sys.stderr)
        return
    j = min([k for k in (h.find('<div', i), h.find('<footer', i), h.find('</section', i)) if k > 0] or [len(h)])
    body = h[h.rfind('<p', 0, i):j]
    body = re.sub(r'</p>|<br\s*/?>|</li>', '\n', body, flags=re.I)
    lines = [re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '', x)).replace('\ufeff', '')).strip() for x in body.split('\n')]
    secs = []
    for ln in lines:
        if not ln:
            continue
        m = re.match(r'^([А-ЯЃЌЅЉЊЏЈ ]{4,40}):\s*(.*)$', ln)
        if m:
            secs.append({'h': m.group(1).strip().capitalize(), 't': m.group(2).strip()})
        elif secs:
            secs[-1]['t'] = (secs[-1]['t'] + '\n' + ln).strip()
    if not secs:
        print('патишта: празно', file=sys.stderr)
        return
    d = {'upd': now.isoformat()[:16] + 'Z', 'pub': (pub.group(1) + ' ' + pub.group(2)) if pub else '', 'src': url, 'secs': secs}
    dump('patista.json', d)
    print('патишта:', len(secs), 'делови,', d['pub'], file=sys.stderr)


# ---------------- 💊 Аптеки во Скопје (OpenStreetMap) — еднаш неделно ----------------
def apteki(now):
    old = load('apteki.json')
    if old.get('upd') and (now - datetime.fromisoformat(old['upd'].replace('Z', '+00:00'))).total_seconds() < 6 * 86400 and len(old.get('a') or []) > 30:
        return
    S, W, N, E = 41.94, 21.32, 42.06, 21.56
    found = {}

    def add(e, tg, area=''):
        name = (tg.get('name') or e.get('name') or '').strip()
        lat, lon = float(e.get('lat') or (e.get('center') or {}).get('lat') or 0), float(e.get('lon') or (e.get('center') or {}).get('lon') or 0)
        if not name or not (S < lat < N and W < lon < E):
            return
        k = norm(name) + str(round(lat, 3)) + str(round(lon, 3))
        if k in found:
            return
        found[k] = {'n': name, 'lat': round(lat, 5), 'lon': round(lon, 5), 'area': area,
                    'oh': tg.get('opening_hours', ''), 'ph': tg.get('phone') or tg.get('contact:phone', '')}
    q = f'[out:json][timeout:90];nwr["amenity"="pharmacy"]({S},{W},{N},{E});out center tags;'
    try:
        req = urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(),
                                     headers={'User-Agent': UA, 'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'})
        for e in json.load(urllib.request.urlopen(req, timeout=120)).get('elements', []):
            add(e, e.get('tags', {}))
    except Exception as e:
        print('аптеки: overpass', str(e)[:80], file=sys.stderr)
    if len(found) < 60:
        qs = [(t, None) for t in ('аптека Скопје', 'pharmacy Skopje', 'Зегин', 'Еурофарм аптека', 'Виола аптека', 'Ремедиум', 'Аптека Бутел', 'аптека Гази Баба')]
        dy, dx = (N - S) / 3, (E - W) / 3
        for i in range(3):
            for j in range(3):
                vb = f'{W + j * dx},{S + (i + 1) * dy},{W + (j + 1) * dx},{S + i * dy}'
                qs += [('аптека', vb), ('pharmacy', vb)]
        for term, vb in qs:
            prm = {'q': term, 'format': 'json', 'limit': 50, 'extratags': 1, 'addressdetails': 1, 'countrycodes': 'mk'}
            if vb:
                prm.update({'viewbox': vb, 'bounded': 1})
            try:
                for e in json.loads(get('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(prm))):
                    if e.get('type') != 'pharmacy':
                        continue
                    a = e.get('address') or {}
                    add(e, dict(e.get('extratags') or {}, name=e.get('name')), a.get('suburb') or a.get('city_district') or a.get('quarter', ''))
            except Exception as e:
                print('аптеки: nominatim', str(e)[:80], file=sys.stderr)
            time.sleep(1.5)
    if not found:
        return
    for k in old.get('a') or []:
        found.setdefault(norm(k['n']) + str(round(k['lat'], 3)) + str(round(k['lon'], 3)), k)
    lst = sorted(found.values(), key=lambda x: x['n'].lower())
    dump('apteki.json', {'upd': now.isoformat()[:16] + 'Z', 'a': lst})
    print('аптеки:', len(lst), '24/7:', sum(1 for x in lst if '24/7' in x['oh']), file=sys.stderr)


def main():
    now = datetime.now(timezone.utc)
    which = sys.argv[1:] or ['fuel', 'tolls', 'money', 'kino', 'events', 'kafani', 'kafici', 'kajak', 'markets', 'food', 'watch', 'vozduh', 'vesti', 'patista', 'apteki']
    for name, fn in (('fuel', fuel), ('tolls', tolls), ('money', money), ('kino', kino), ('events', events), ('kafani', kafani), ('kafici', kafici), ('kajak', kajak), ('markets', markets), ('food', food), ('watch', watch), ('vozduh', vozduh), ('vesti', vesti), ('patista', patista), ('apteki', apteki)):
        if name in which:
            try:
                fn(now)
            except Exception as e:
                print(name, 'грешка:', e, file=sys.stderr)
    flush()


if __name__ == '__main__':
    main()
