#!/usr/bin/env python3
"""Ловец: ги чита понудите на неколку туристички агенции и бара големи попусти.

Работи само со стандардната Python библиотека. Се стартува од GitHub Actions
(.github/workflows/lovec.yml) на секои неколку часа.

- Чита само јавни страници, дозволени во robots.txt на секој сајт.
- Помеѓу барањата чека неколку секунди за да не ги оптоварува сајтовите.
- Резултатот го пишува во lovec/data.json (го чита lovec.html во апликацијата).
- Ако попустот е >= MAIL_PCT, праќа мејл (само еднаш за иста понуда), ако се
  поставени LOVEC_SMTP_USER, LOVEC_SMTP_PASS и LOVEC_MAIL_TO.
"""
import json, os, re, sys, time, smtplib, ssl, urllib.error, urllib.request, urllib.robotparser
from datetime import datetime, timezone, timedelta
from email.mime.text import MIMEText
from urllib.parse import urljoin, urlparse

UA = 'Mozilla/5.0 (compatible; Lovec/1.0; personal holiday price watcher)'
DELAY = 3            # секунди помеѓу барања кон ист сајт
MAX_PAGES = 45       # најмногу страници по сајт по едно пуштање
MAIL_PCT = float(os.environ.get('LOVEC_MAIL_PCT') or 40)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data.json')

# Агенции со ист систем за резервации: понудите се во страницата како JSON
# (HotelListContainer.load({...})) со стара цена, нова цена и процент попуст.
SITES = [
    {'id': 'fibula', 'name': 'Fibula', 'land': 'mk', 'home': 'https://www.fibula.mk/', 'kind': 'fibula',
     'pages': ['https://www.fibula.mk/promo/last-minite']},
    {'id': 'bigblue', 'name': 'Big Blue', 'land': 'rs', 'home': 'https://bigblue.rs/'},
    {'id': 'kontiki', 'name': 'Kon Tiki', 'land': 'rs', 'home': 'https://kontiki.rs/'},
]
PRIO = re.compile(r'last|minut|specijal|akcij|popust|rotator|kompletna|hit|super|nova-godina', re.I)
SKIP = re.compile(r'\.(css|js|png|jpe?g|gif|svg|ico|pdf|webp|xml)(\?|$)|/(kontakt|o-nama|vize|prijava|login|blog|karijera|uslovi|politika)|mailto:|tel:|javascript:', re.I)


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'sr,mk;q=0.8,en;q=0.5'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode('utf-8', 'ignore')


def robots(home):
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(get(urljoin(home, '/robots.txt')).splitlines())
    except Exception:
        rp.parse([])
    return rp


def links(html, base):
    host = urlparse(base).netloc.replace('www.', '')
    out = []
    for h in re.findall(r'href="([^"#]+)"', html):
        u = urljoin(base, h.replace('&amp;', '&'))
        p = urlparse(u)
        if p.netloc.replace('www.', '') != host or SKIP.search(u) or p.query:
            continue
        u = u.rstrip('/') + '/'
        if u not in out:
            out.append(u)
    # прво страниците со „last minute“, „специјално“…, па останатите
    return sorted(out, key=lambda u: (not PRIO.search(u), len(u)))


def parse(html, site, url):
    i = html.find('HotelListContainer.load(')
    if i < 0:
        return []
    try:
        d, _ = json.JSONDecoder().raw_decode(html[i + len('HotelListContainer.load('):])
    except ValueError:
        return []
    res = []
    for h in (d.get('body') or {}).get('hotels') or []:
        for o in h.get('offers') or []:
            pr = o.get('price') or {}
            amt = pr.get('amount')
            if not amt or not o.get('isAvailable', True):
                continue
            room = (o.get('rooms') or [{}])[0]
            trav = len(o.get('travellers') or []) or 2
            old = pr.get('oldAmount') or None
            res.append({
                'site': site['id'], 'agency': site['name'],
                'hotel': (h.get('name') or '').strip(), 'stars': h.get('stars'),
                'place': ((h.get('city') or h.get('location') or {}).get('name') or '').title(),
                'country': ((h.get('country') or {}).get('name') or '').title(),
                'package': ((o.get('holidayPackage') or {}).get('name') or ''),
                'checkIn': (o.get('checkIn') or '')[:10], 'nights': o.get('night'),
                'board': room.get('boardName') or '', 'room': room.get('roomName') or '',
                'persons': trav, 'flight': bool(o.get('transportation')),
                'price': round(amt), 'old': round(old) if old and old > amt else None,
                'pct': round(pr.get('percent') or 0, 1), 'cur': pr.get('currency') or 'EUR',
                'url': url,
            })
    return res


def parse_fibula(html, site, url):
    """Fibula (Скопје): last minute страницата е обичен HTML; цената е по лице, без стара цена."""
    import html as H
    t = re.sub(r'<script.*?</script>|<style.*?</style>', '', html, flags=re.S)
    lines = [H.unescape(x).strip() for x in re.sub(r'<[^>]+>', '\n', t).split('\n')]
    lines = [x for x in lines if x]
    hrefs = [H.unescape(h) for h in re.findall(r'href="(/charter/[^"]+)"', html)]
    slug = lambda n: re.sub(r'[^a-z0-9]+', '-', n.lower().replace('&', 'and')).strip('-')
    res = []
    for i, x in enumerate(lines):
        if x != 'по лице' or i + 1 >= len(lines) or i < 9:
            continue
        m = re.match(r'^€\s*([\d.,]+)$', lines[i + 1])
        if not m:
            continue
        b = lines[i - 9:i]   # возрасни, ноќи, соба, датум, исхрана, аеродром, хотел, место, исхрана
        ad = re.match(r'(\d+)\s*Возрасни', b[0]); nt = re.match(r'(\d+)\s*Ноќи', b[1])
        dt = re.match(r'(\d\d)\.(\d\d)\.(\d{4})', b[3])
        if not (ad and nt and dt):
            continue
        pp = int(re.sub(r'[.,]', '', m.group(1)))
        n = int(ad.group(1))
        place, _, country = b[7].partition(',')
        res.append({
            'site': site['id'], 'agency': site['name'], 'hotel': b[6], 'stars': None,
            'place': place.strip(), 'country': country.strip(), 'package': 'Last minute',
            'checkIn': f'{dt.group(3)}-{dt.group(2)}-{dt.group(1)}', 'nights': int(nt.group(1)),
            'board': b[4], 'room': b[2], 'persons': n, 'flight': 'Airport' in b[5] or 'Аеродром' in b[5],
            'from': b[5], 'price': round(pp * n), 'old': None, 'pct': 0, 'cur': 'EUR',
            'url': next((urljoin(url, h) for h in hrefs if '/' + slug(b[6]) + '--' in h and dt.group(3) + '-' + dt.group(2) + '-' + dt.group(1) in h), url),
        })
    return res


CTRY = {'turska': 'Турција', 'turkey': 'Турција', 'grcka': 'Грција', 'grčka': 'Грција', 'greece': 'Грција',
        'egipat': 'Египет', 'egypt': 'Египет', 'tunis': 'Тунис', 'tunisia': 'Тунис', 'spanija': 'Шпанија', 'španija': 'Шпанија',
        'spain': 'Шпанија', 'italija': 'Италија', 'italy': 'Италија', 'kipar': 'Кипар', 'cyprus': 'Кипар',
        'crna gora': 'Црна Гора', 'montenegro': 'Црна Гора', 'ujedinjeni arapski emirati': 'ОАЕ (Дубаи)', 'uae': 'ОАЕ (Дубаи)',
        'united arab emirates': 'ОАЕ (Дубаи)', 'malta': 'Малта', 'republika malta': 'Малта', 'tunis republika': 'Тунис', 'albanija': 'Албанија', 'albania': 'Албанија',
        'tajland': 'Тајланд', 'thailand': 'Тајланд', 'maldivi': 'Малдиви', 'maldives': 'Малдиви', 'bugarska': 'Бугарија',
        'bulgaria': 'Бугарија', 'hrvatska': 'Хрватска', 'croatia': 'Хрватска', 'portugal': 'Португалија', 'maroko': 'Мароко',
        'zanzibar': 'Занзибар', 'tanzanija': 'Танзанија', 'srbija': 'Србија', 'austrija': 'Австрија', 'francuska': 'Франција'}


# ---------- сајтови што ги додал корисникот (lovec/sites/*.txt) ----------
SITES_DIR = os.path.join(HERE, 'sites')
EUR_RX = r'(?:€\s*(\d{1,3}(?:[.,\s]\d{3})*|\d+)(?:[.,]\d{1,2})?|(\d{1,3}(?:[.,\s]\d{3})*|\d+)(?:[.,]\d{1,2})?\s*(?:€|EUR|eur|евра|evra))'
OLD_RX = re.compile(r'<(?:del|s|strike)[\s>]|class="[^"]*(?:old|regular|stara|before|was|line-through|strik|crossed|prev)[^"]*"', re.I)


def num_eur(m):
    v = m.group(1) or m.group(2)
    return int(re.sub(r'[.,\s]', '', v)) if v else None


def clean(t):
    import html as H
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()


def parse_jsonld(html, site, url):
    res = []
    for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(blk.strip())
        except ValueError:
            continue
        stack = [d]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack += x; continue
            if not isinstance(x, dict):
                continue
            stack += [v for v in x.values() if isinstance(v, (dict, list))]
            of = x.get('offers')
            if x.get('name') and isinstance(of, (dict, list)):
                for o in (of if isinstance(of, list) else [of]):
                    if not isinstance(o, dict):
                        continue
                    try:
                        pr = float(o.get('price') or o.get('lowPrice') or 0)
                    except (TypeError, ValueError):
                        continue
                    if pr <= 0 or (o.get('priceCurrency') or 'EUR').upper() not in ('EUR', 'MKD'):
                        continue
                    if (o.get('priceCurrency') or '').upper() == 'MKD':
                        pr /= 61.5
                    res.append(generic_offer(site, url, clean(str(x['name'])), round(pr), None, o.get('url') or x.get('url')))
    return res


def generic_offer(site, url, title, price, old, link=None):
    return {'site': site['id'], 'agency': site['name'], 'hotel': title[:90], 'stars': None, 'place': '', 'country': '',
            'package': '', 'checkIn': None, 'nights': None, 'board': '', 'room': '', 'persons': None, 'flight': False,
            'price': price, 'old': old if old and old > price else None, 'pct': 0, 'cur': 'EUR',
            'url': urljoin(url, link) if link else url}


def parse_pairs(html, site, url):
    """Општо: стара (прецртана) цена веднаш до нова цена, наслов од најблискиот наслов погоре."""
    body = re.sub(r'<script.*?</script>|<style.*?</style>|<!--.*?-->', ' ', html, flags=re.S)
    res, last = [], -1
    for m in OLD_RX.finditer(body):
        if m.start() < last:
            continue
        seg = clean(body[m.start():m.start() + 900])
        ps = [num_eur(x) for x in re.finditer(EUR_RX, seg)]
        ps = [x for x in ps if x and 20 <= x <= 50000][:2]
        if len(ps) < 2 or ps[1] >= ps[0]:
            continue
        before = body[max(0, m.start() - 4000):m.start()]
        hs = re.findall(r'<h[1-6][^>]*>(.*?)</h[1-6]>', before, re.S) or re.findall(r'(?:title|alt)="([^"]{4,90})"', before)
        title = clean(hs[-1]) if hs else urlparse(url).path.strip('/').split('/')[-1] or site['name']
        lk = re.findall(r'href="([^"#]+)"', before[-1500:])
        res.append(generic_offer(site, url, title, ps[1], ps[0], lk[-1] if lk else None))
        last = m.start() + 900
    return res


def parse_cards(html, site, url):
    """Општо: секоја цена во евра + најблискиот наслов погоре (h2–h5, alt или title).
    Нема стара цена — ги следам цените со време и јавувам кога ќе поевтинат."""
    body = re.sub(r'<script.*?</script>|<style.*?</style>|<!--.*?-->|<nav.*?</nav>|<footer.*?</footer>', ' ', html, flags=re.S | re.I)
    res, seen, last = [], set(), 0
    for m in re.finditer(r'>([^<]{0,40}' + EUR_RX + r'[^<]{0,60})<', body):
        if m.start() < last:
            continue
        p = num_eur(re.search(EUR_RX, m.group(1)))
        if not p or not 20 <= p <= 50000:
            continue
        before = body[max(0, m.start() - 3000):m.start()]
        cands = [(x.end(), clean(x.group(2))) for x in re.finditer(r'<h([2-5])[^>]*>(.*?)</h\1>', before, re.S | re.I)]
        cands += [(x.end(), clean(x.group(1))) for x in re.finditer(r'(?:alt|title)="([^"]{4,90})"', before)]
        cands = [c for c in cands if 4 <= len(c[1]) <= 90 and not re.search(r'logo|icon|лого', c[1], re.I)]
        if not cands:
            continue
        title = max(cands)[1]
        if title.lower() in seen:
            continue
        seen.add(title.lower())
        lk = re.findall(r'href="(https?://[^"#]+|/[^"#]*)"', before[-2500:])
        res.append(generic_offer(site, url, title, p, None, lk[-1] if lk else None))
        last = m.end()
    return res[:80]


def load_custom():
    out = []
    if not os.path.isdir(SITES_DIR):
        return out
    for fn in sorted(os.listdir(SITES_DIR)):
        if not fn.endswith('.txt'):
            continue
        lines = [x.strip() for x in open(os.path.join(SITES_DIR, fn), encoding='utf-8').read().splitlines() if x.strip()]
        if not lines or not lines[0].startswith('http'):
            continue
        u = lines[0]
        host = urlparse(u).netloc.replace('www.', '')
        land = 'mk' if host.endswith('.mk') else 'rs' if host.endswith('.rs') else ''
        if len(lines) > 2 and lines[2] in ('mk', 'rs'):
            land = lines[2]
        out.append({'id': 'u-' + fn[:-4], 'name': lines[1] if len(lines) > 1 else host, 'home': u, 'land': land,
                    'custom': True, 'file': 'lovec/sites/' + fn})
    return out


def scan_custom(site):
    u = site['home']
    rp = robots(u)
    if not rp.can_fetch(UA, u):
        return [], '❌ сајтот не дозволува роботи (robots.txt)'
    try:
        html = get(u)
    except urllib.error.HTTPError as e:
        return [], '❌ сајтот го одби роботот (грешка ' + str(e.code) + ')' if e.code in (401, 403, 429, 503) else '❌ грешка ' + str(e.code)
    except Exception as e:
        return [], '❌ не се отвора: ' + str(e)[:60]
    if re.search(r'Just a moment|cf-chl|Attention Required|captcha', html[:20000], re.I):
        return [], '❌ сајтот има заштита од роботи'
    if 'HotelListContainer.load(' in html:   # ист систем како Big Blue / Kon Tiki — само оваа страница
        lst = parse(html, site, u)
        return lst, ('✅ ' + str(len(lst)) + ' понуди (систем како Big Blue)') if lst else '⚠️ го препознав системот, но нема понуди'
    if '/hotel/rotator/' in html:            # почетна на таков сајт — минува низ понудите
        lst, _ = scan_site(dict(site, home=u))
        return lst, ('✅ ' + str(len(lst)) + ' понуди (систем како Big Blue)') if lst else '⚠️ го препознав системот, но нема понуди'
    if 'fibula' in u:
        lst = parse_fibula(html, site, u)
        if lst:
            return lst, '✅ ' + str(len(lst)) + ' понуди'
    lst = parse_pairs(html, site, u)
    if lst:
        return lst, '✅ ' + str(len(lst)) + ' понуди со стара и нова цена'
    lst = parse_jsonld(html, site, u)
    if lst:
        return lst, '✅ ' + str(len(lst)) + ' понуди (ги следам цените)'
    lst = parse_cards(html, site, u)
    if lst:
        return lst, '✅ ' + str(len(lst)) + ' понуди (без стара цена — ќе јавам кога ќе поевтинат)'
    if not re.search(EUR_RX, clean(html)):
        return [], '❌ нема цени во страницата (веројатно се вчитуваат подоцна)'
    return [], '⚠️ има цени, но не можам да ги поврзам со понуди'


def key(o):
    return '|'.join(str(o.get(k)) for k in ('site', 'hotel', 'checkIn', 'nights', 'room', 'board', 'persons'))


def scan_site(site):
    rp = robots(site['home'])
    ok = lambda u: rp.can_fetch(UA, u)
    found, seen_pages = [], 0
    if site.get('kind') == 'fibula':
        for u in site['pages']:
            if not ok(u):
                continue
            try:
                found += parse_fibula(get(u), site, u); seen_pages += 1
            except Exception as e:
                print(site['id'], u, e, file=sys.stderr)
            time.sleep(DELAY)
        print(site['id'], seen_pages, 'страници,', len(found), 'понуди', file=sys.stderr)
        return found, 'ок' if found else 'нема понуди'
    try:
        home = get(site['home'])
    except Exception as e:
        print(site['id'], 'home error', e, file=sys.stderr)
        return [], 'грешка: ' + str(e)[:80]
    queue = [u for u in links(home, site['home']) if ok(u)]
    found += parse(home, site, site['home'])
    for u in queue[:MAX_PAGES]:
        time.sleep(DELAY)
        try:
            html = get(u)
        except Exception as e:
            print(site['id'], u, e, file=sys.stderr)
            continue
        seen_pages += 1
        found += parse(html, site, u)
    # иста понуда на повеќе страници → еднаш
    uniq = {}
    for o in found:
        k = key(o)
        if k not in uniq or o['price'] < uniq[k]['price']:
            uniq[k] = o
    print(site['id'], seen_pages, 'страници,', len(uniq), 'понуди', file=sys.stderr)
    return list(uniq.values()), 'ок'


def send_mail(hits):
    user, pw, to = (os.environ.get(k) for k in ('LOVEC_SMTP_USER', 'LOVEC_SMTP_PASS', 'LOVEC_MAIL_TO'))
    if not (user and pw and to):
        print('нема поставено мејл — прескокнувам', file=sys.stderr)
        return False
    lines = []
    for o in hits:
        where = ', '.join(x for x in (o['place'], o['country']) if x)
        lines.append(f"−{o['disc']:.0f}%  {o['hotel']} {'*' * int(o['stars'] or 0)}" + (f" — {where}" if where else '') + "\n"
                     + (f"   {o['checkIn']} · {o['nights']} ноќи · {o['board']} · {o['persons']} лица\n" if o['checkIn'] else '')
                     + f"   {o['price']} € (пред: {o['ref']} €) · {o['agency']}\n   {o['url']}\n")
    body = 'Ловецот најде понуди со голем попуст:\n\n' + '\n'.join(lines) + '\nСите понуди: отвори „Ловец“ во апликацијата.'
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'] = f"🎯 Ловец: {len(hits)} понуди со над {MAIL_PCT:.0f}% попуст"
    msg['From'], msg['To'] = user, to
    host = os.environ.get('LOVEC_SMTP_HOST') or 'smtp.gmail.com'
    with smtplib.SMTP_SSL(host, 465, context=ssl.create_default_context()) as s:
        s.login(user, pw)
        s.sendmail(user, [x.strip() for x in to.split(',')], msg.as_string())
    return True


def main():
    now = datetime.now(timezone.utc)
    try:
        old = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        old = {}
    hist = old.get('hist') or {}      # клуч → [најниска, највисока, прв пат виден]
    mailed = old.get('mailed') or {}  # клуч → кога е пратен мејл
    offers, status = [], {}
    for s in SITES + load_custom():
        if s.get('custom'):
            try:
                lst, st = scan_custom(s)
            except Exception as e:
                lst, st = [], '❌ грешка: ' + str(e)[:60]
        else:
            lst, st = scan_site(s)
        status[s['id']] = {'name': s['name'], 'land': s.get('land', ''), 'n': len(lst), 'st': st}
        if s.get('custom'):
            status[s['id']].update(url=s['home'], file=s['file'], custom=True)
        offers += lst
    for o in offers:
        o['country'] = CTRY.get(o['country'].lower(), o['country'])
        k = key(o)
        h = hist.get(k) or [o['price'], o['old'] or o['price'], now.isoformat()[:10]]
        h[0] = min(h[0], o['price'])
        h[1] = max(h[1], o['old'] or o['price'], o['price'])
        hist[k] = h
        ref = max(o['old'] or 0, h[1])
        o['ref'] = ref
        o['disc'] = round((ref - o['price']) / ref * 100, 1) if ref > o['price'] else 0
        o['seen'] = h[2]
        o['k'] = k
    offers.sort(key=lambda o: -o['disc'])
    # историјата се чува додека патувањето не е постаро од 30 дена
    cut = (now - timedelta(days=30)).date().isoformat()
    hist = {k: v for k, v in hist.items() if k.split('|')[2] in ('None', '') or k.split('|')[2] >= cut}
    mailed = {k: v for k, v in mailed.items() if k in hist}
    hits = [o for o in offers if o['disc'] >= MAIL_PCT and o['k'] not in mailed and (not o['checkIn'] or o['checkIn'] >= now.date().isoformat())]
    if hits:
        try:
            from notify import push
            ok = push('lovec', f'🎯 {len(hits)} понуди со голем попуст' if len(hits) > 1 else f"🎯 −{hits[0]['disc']:.0f}% {hits[0]['hotel']}",
                      '\n'.join(f"−{o['disc']:.0f}% {o['hotel']} · {o['price']} € · {o['agency']}" for o in hits[:6]), 'lovec.html')
            if send_mail(hits[:25]) or ok:
                for o in hits[:25]:
                    mailed[o['k']] = now.isoformat()[:16]
        except Exception as e:
            print('мејл грешка:', e, file=sys.stderr)
    data = {'updated': now.isoformat()[:16] + 'Z', 'mailPct': MAIL_PCT, 'sites': status,
            'offers': offers, 'hist': hist, 'mailed': mailed}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print('вкупно', len(offers), 'понуди,', len(hits), 'нови над', MAIL_PCT, '%', file=sys.stderr)


if __name__ == '__main__':
    main()
