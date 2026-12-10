#!/usr/bin/env python3
"""Ловец на попусти: техника во македонски продавници (Нептун, Техномаркет, еКупи…).

Се стартува од GitHub Actions заедно со scan.py. Чита само јавни страници дозволени
во robots.txt, со пауза помеѓу барањата. Резултатот оди во lovec/shops.json.
Мејл кога попустот е >= SHOP_MAIL_PCT (стандардно 40%), еднаш за ист производ.
Свои продавници: lovec/shops/*.txt (1. ред адреса, 2. ред име).
"""
import html as H, json, os, re, sys, time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from email.mime.text import MIMEText
import smtplib, ssl, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan import get, robots, UA, DELAY, clean  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'shops.json')
MINE = os.path.join(HERE, 'shops')
MAIL_PCT = float(os.environ.get('SHOP_MAIL_PCT') or 40)
MAX_PAGES = 40
mkd = lambda v: int(re.sub(r'[.,\s]', '', v)) if v else None


def item(shop, name, old, new, url, cat='', img=''):
    if not new or new <= 0:
        return None
    o = {'shop': shop['id'], 'store': shop['name'], 'name': clean(name)[:120], 'cat': cat,
         'price': new, 'old': old if old and old > new else None, 'url': url}
    if img and img.startswith('https://'):
        o['img'] = img[:300]
    return o


# ---------------- Нептун: производите се JSON во страницата ----------------
def parse_neptun(html, shop, url):
    s = H.unescape(html)
    res = []
    starts = [m for m in re.finditer(r'"Id":(\d+),"Title":"((?:[^"\\]|\\.)*)"', s)]
    for i, m in enumerate(starts):
        seg = s[m.end():starts[i + 1].start() if i + 1 < len(starts) else m.end() + 9000][:9000]
        rp = re.search(r'"RegularPrice":([\d.]+)', seg)
        ap = re.search(r'"ActualPrice":([\d.]+)', seg) or re.search(r'"DiscountPrice":([\d.]+)', seg)
        if not rp or not ap:
            continue
        cat = re.search(r'"Category":\{[^{}]*?"Name":"([^"]*)"[^{}]*?"Url":"([^"]*)"', seg) or re.search(r'"Category":\{[^{}]*?"Url":"([^"]*)"', seg)
        purl = url
        urls = re.findall(r'"Url":"([^"]+)"', seg)
        if cat and urls:
            cu = cat.group(cat.lastindex)
            mine = [u for u in urls if u != cu]
            if mine:
                purl = 'https://www.neptun.mk/categories/' + cu + '/' + mine[0]
        im = re.search(r'"(?:Thumbnail|Image|Picture|Photo)[A-Za-z]*":"([^"]+?\.(?:jpe?g|png|webp))"', seg, re.I)
        img = urljoin('https://www.neptun.mk/', im.group(1).replace('\\/', '/')) if im else ''
        it = item(shop, json.loads('"' + m.group(2) + '"'), round(float(rp.group(1))), round(float(ap.group(1))), purl,
                  cat.group(1) if cat and cat.lastindex == 2 else '', img)
        if it:
            res.append(it)
    return res


def crawl_neptun(shop, ok):
    home = get('https://www.neptun.mk/')
    found = parse_neptun(home, shop, 'https://www.neptun.mk/')
    ids = list(dict.fromkeys(re.findall(r'promotion=(-?\d+)', H.unescape(home))))
    pages = 0
    for pid in ids[:MAX_PAGES]:
        u = f'https://www.neptun.mk/promotion-details.nspx?promotion={pid}&sort=8'
        if not ok(u):
            continue
        time.sleep(DELAY)
        try:
            found += parse_neptun(get(u), shop, u); pages += 1
        except Exception as e:
            print('neptun', pid, e, file=sys.stderr)
    return found, pages


# ---------------- Техномаркет: обичен HTML (редовна + smart цена) ----------------
def parse_tehnomarket(html, shop, url):
    res = []
    parts = html.split('class="product-name"')
    for n, b in enumerate(parts[1:]):
        im = re.findall(r"url\('(https://[^']+\.(?:jpe?g|png|webp))'\)", parts[n][-2500:])
        b = b[:2500]
        nm = re.search(r'title="([^"]+)"', b)
        lk = re.search(r'href="([^"]+/product/[^"]+)"', b)
        ps = [mkd(x) for x in re.findall(r'<span class="nm">\s*([\d.,]+)', b)]
        if not nm or not ps:
            continue
        old, new = (ps[0], ps[1]) if len(ps) > 1 and ps[1] < ps[0] else (None, ps[0])
        it = item(shop, H.unescape(nm.group(1)), old, new, lk.group(1) if lk else url, '', im[-1] if im else '')
        if it:
            res.append(it)
    return res


def crawl_tehnomarket(shop, ok):
    base = 'https://www.tehnomarket.com.mk/'
    home = get(base)
    found = parse_tehnomarket(home, shop, base)
    cats = list(dict.fromkeys(urljoin(base, u) for u in re.findall(r'href="((?:https://www\.tehnomarket\.com\.mk)?/category/\d+/[^"#?]+)"', home)))
    pages = 0
    for u in cats[:MAX_PAGES]:
        if not ok(u):
            continue
        time.sleep(DELAY)
        try:
            found += parse_tehnomarket(get(u), shop, u); pages += 1
        except Exception as e:
            print('tehnomarket', u, e, file=sys.stderr)
    return found, pages


# ---------------- еКупи: листа products = [[код, име, стара, нова, …], …] ----------------
def parse_ekupi(html, shop, url):
    res = []
    for m in re.finditer(r"\[\s*'(EK\d+)'\s*,\s*'((?:[^'\\]|\\.)*)'\s*,\s*'([\d.,]*)'\s*,\s*'([\d.,]+)'", html):
        it = item(shop, m.group(2).replace("\\'", "'"), mkd(m.group(3)), mkd(m.group(4)), 'https://www.ekupi.mk/mk/p/' + m.group(1), '',
                  'https://yekupi.blob.core.windows.net/ekupimk/300Wx300H/' + m.group(1) + '_1.image')
        if it:
            res.append(it)
    return res


def crawl_ekupi(shop, ok):
    found, pages = [], 0
    for u in ['https://www.ekupi.mk/mk/', 'https://www.ekupi.mk/mk/promotions', 'https://www.ekupi.mk/mk/kupkov-outlet']:
        if not ok(u):
            continue
        try:
            found += parse_ekupi(get(u), shop, u); pages += 1
        except Exception as e:
            print('ekupi', u, e, file=sys.stderr)
        time.sleep(DELAY)
    return found, pages


# ---------------- општо, за продавници што ги додаваш ти ----------------
PRICE_RX = r'(\d{1,3}(?:[.,\s]\d{3})+|\d{3,7})(?:[.,]\d{2})?\s*(?:ден\.?|МКД|MKD|den\.?)'
OLD_RX = re.compile(r'<(?:del|s|strike)[\s>]|class="[^"]*(?:old|regular|stara|before|was|line-through|strik|crossed|prev)[^"]*"', re.I)


def parse_generic(html, shop, url):
    body = re.sub(r'<script.*?</script>|<style.*?</style>|<!--.*?-->', ' ', html, flags=re.S)
    res, last = [], -1
    for m in OLD_RX.finditer(body):
        if m.start() < last:
            continue
        seg = clean(body[m.start():m.start() + 800])
        ps = [mkd(x.group(1)) for x in re.finditer(PRICE_RX, seg)][:2]
        if len(ps) < 2 or ps[1] >= ps[0]:
            continue
        before = body[max(0, m.start() - 3000):m.start()]
        c = [(x.end(), clean(x.group(2))) for x in re.finditer(r'<(h[1-6]|a)[^>]*>(.*?)</\1>', before, re.S)]
        c += [(x.end(), H.unescape(x.group(1))) for x in re.finditer(r'(?:title|alt)="([^"]{6,120})"', before)]
        c = [x for x in c if 6 <= len(x[1]) <= 120 and not re.search(r'logo|кошничка|додади', x[1], re.I)]
        if not c:
            continue
        lk = re.findall(r'href="([^"#]+)"', before[-2000:])
        it = item(shop, max(c)[1], ps[0], ps[1], urljoin(url, lk[-1]) if lk else url)
        if it:
            res.append(it)
        last = m.start() + 800
    return res


def crawl_generic(shop, ok):
    u = shop['home']
    if not ok(u):
        return [], 0, '❌ сајтот не дозволува роботи (robots.txt)'
    try:
        html = get(u)
    except urllib.error.HTTPError as e:
        return [], 0, '❌ сајтот го одби роботот (грешка ' + str(e.code) + ')'
    except Exception as e:
        return [], 0, '❌ не се отвора: ' + str(e)[:60]
    if re.search(r'Just a moment|cf-chl|Attention Required|captcha', html[:20000], re.I):
        return [], 0, '❌ сајтот има заштита од роботи'
    host = urlparse(u).netloc
    for k, f in (('neptun', parse_neptun), ('tehnomarket', parse_tehnomarket), ('ekupi', parse_ekupi)):
        if k in host:
            lst = f(html, shop, u)
            return lst, 1, ('✅ ' + str(len(lst)) + ' производи') if lst else '⚠️ нема производи на страницата'
    lst = parse_generic(html, shop, u)
    if lst:
        return lst, 1, '✅ ' + str(len(lst)) + ' производи со стара и нова цена'
    if not re.search(PRICE_RX, clean(html)):
        return [], 1, '❌ нема цени во страницата (се вчитуваат подоцна)'
    return [], 1, '⚠️ има цени, но не можам да ги поврзам со производи'


SHOPS = [
    {'id': 'neptun', 'name': 'Нептун', 'home': 'https://www.neptun.mk/', 'crawl': crawl_neptun},
    {'id': 'tehnomarket', 'name': 'Техномаркет', 'home': 'https://www.tehnomarket.com.mk/', 'crawl': crawl_tehnomarket},
    {'id': 'ekupi', 'name': 'еКупи', 'home': 'https://www.ekupi.mk/', 'crawl': crawl_ekupi},
]
NOT_POSSIBLE = {
    'anhoch': {'name': 'Анхоч', 'st': '❌ сајтот има заштита од роботи'},
}


def load_mine():
    out = []
    if os.path.isdir(MINE):
        for fn in sorted(os.listdir(MINE)):
            if not fn.endswith('.txt'):
                continue
            ls = [x.strip() for x in open(os.path.join(MINE, fn), encoding='utf-8').read().splitlines() if x.strip()]
            if ls and ls[0].startswith('http'):
                out.append({'id': 'u-' + fn[:-4], 'name': ls[1] if len(ls) > 1 else urlparse(ls[0]).netloc.replace('www.', ''),
                            'home': ls[0], 'custom': True, 'file': 'lovec/shops/' + fn})
    return out


def key(o):
    return o['shop'] + '|' + re.sub(r'\W+', ' ', o['name'].lower()).strip()


def send_mail(hits):
    user, pw, to = (os.environ.get(k) for k in ('LOVEC_SMTP_USER', 'LOVEC_SMTP_PASS', 'LOVEC_MAIL_TO'))
    if not (user and pw and to):
        print('нема поставено мејл — прескокнувам', file=sys.stderr)
        return False
    body = 'Големи попусти во продавниците:\n\n' + '\n'.join(
        f"−{o['disc']:.0f}%  {o['name']}\n   {o['price']:,} ден. (пред: {o['ref']:,} ден.) · {o['store']}\n   {o['url']}\n".replace(',', '.')
        for o in hits) + '\nСите: отвори „Бела техника“ во апликацијата.'
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'] = f"🏷 Бела техника: {len(hits)} производи со над {MAIL_PCT:.0f}% попуст"
    msg['From'], msg['To'] = user, to
    with smtplib.SMTP_SSL(os.environ.get('LOVEC_SMTP_HOST') or 'smtp.gmail.com', 465, context=ssl.create_default_context()) as s:
        s.login(user, pw)
        s.sendmail(user, [x.strip() for x in to.split(',')], msg.as_string())
    return True


def main():
    now = datetime.now(timezone.utc)
    try:
        old = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        old = {}
    hist, mailed = old.get('hist') or {}, old.get('mailed') or {}
    items, status = [], {}
    for sh in SHOPS + load_mine():
        rp = robots(sh['home'])
        ok = lambda u, rp=rp: rp.can_fetch(UA, u)
        try:
            if sh.get('custom'):
                lst, pages, st = crawl_generic(sh, ok)
            else:
                lst, pages = sh['crawl'](sh, ok)
                st = '✅ ' + str(len(lst)) + ' производи'
        except urllib.error.HTTPError as e:
            lst, pages, st = [], 0, ('❌ сајтот го одби роботот од GitHub (грешка ' + str(e.code) + ')') if e.code in (401, 403, 429, 503) else '❌ грешка ' + str(e.code)
            print(sh['id'], 'HTTP', e.code, file=sys.stderr)
        except Exception as e:
            lst, pages, st = [], 0, '❌ грешка: ' + str(e)[:60]
            print(sh['id'], 'грешка', e, file=sys.stderr)
        failed = not lst and st.startswith('❌')
        uniq = {}
        for o in lst:
            k = key(o)
            if k not in uniq or o['price'] < uniq[k]['price']:
                uniq[k] = o
        lst = list(uniq.values())
        if not sh.get('custom') and not failed:
            st = '✅ ' + str(len(lst)) + ' производи' if lst else '⚠️ нема производи'
        if failed:   # привремено не успеа: ги задржувам последните познати (до 24 часа)
            prev = [o for o in old.get('items') or [] if o.get('shop') == sh['id']]
            if prev and (now - datetime.fromisoformat(old['updated'].replace('Z', '+00:00'))).total_seconds() < 86400:
                lst = prev
                st += ' — прикажани се цените од претходната проверка'
        status[sh['id']] = {'name': sh['name'], 'n': len(lst), 'st': st, 'pages': pages}
        if sh.get('custom'):
            status[sh['id']].update(url=sh['home'], file=sh['file'], custom=True)
        print(sh['id'], pages, 'страници,', len(lst), 'производи', file=sys.stderr)
        items += lst
    # Сетек: го чита setec.mjs со вистински прелистувач (пред овој чекор во GitHub Actions)
    try:
        sj = json.load(open(os.path.join(HERE, 'setec.json'), encoding='utf-8'))
        fresh = (now - datetime.fromisoformat(sj['updated'].replace('Z', '+00:00'))).total_seconds() < 6 * 3600
        sh = {'id': 'setec', 'name': 'Сетек'}
        lst = [x for x in (item(sh, o['name'], o.get('old'), o['price'], o['url'], '', o.get('img', '')) for o in sj.get('items', [])) if x] if fresh else []
        status['setec'] = {'name': 'Сетек', 'n': len(lst), 'st': sj.get('st', '') if fresh else '⚠️ нема свежо читање', 'pages': sj.get('pages', 0)}
        items += lst
        print('setec', len(lst), 'производи', file=sys.stderr)
    except FileNotFoundError:
        status['setec'] = {'name': 'Сетек', 'n': 0, 'st': '⏳ уште не е прочитан'}
    except Exception as e:
        status['setec'] = {'name': 'Сетек', 'n': 0, 'st': '❌ грешка: ' + str(e)[:60]}
    for k, v in NOT_POSSIBLE.items():
        status[k] = dict(v, n=0)
    today = now.date().isoformat()
    for o in items:
        k = key(o)
        h = hist.get(k) or [o['price'], o['old'] or o['price'], today, today]   # најниска, највисока, прв пат, последно
        h[0] = min(h[0], o['price']); h[1] = max(h[1], o['old'] or 0, o['price']); h[3] = today
        hist[k] = h
        ref = max(o['old'] or 0, h[1])
        o['ref'] = ref
        o['disc'] = round((ref - o['price']) / ref * 100, 1) if ref > o['price'] else 0
        o['low'] = o['price'] <= h[0]          # најниска цена досега
        o['k'] = k
    items.sort(key=lambda o: -o['disc'])
    # историјата се чува 120 дена од последното гледање
    cut = (now.date().toordinal() - 120)
    hist = {k: v for k, v in hist.items() if datetime.fromisoformat(v[-1]).date().toordinal() >= cut}
    mailed = {k: v for k, v in mailed.items() if k in hist}
    hits = [o for o in items if o['disc'] >= MAIL_PCT and o['k'] not in mailed]
    if hits:
        try:
            from notify import push, setting
            top = [o for o in hits if o['disc'] >= setting('popustiPct', 60)]      # на телефон само големите
            ok = push('popusti', f'🏷 {len(top)} производи над {setting("popustiPct", 60):g}% попуст' if len(top) > 1 else f"🏷 −{top[0]['disc']:.0f}% {top[0]['name'][:50]}",
                      '\n'.join(f"−{o['disc']:.0f}% {o['name'][:50]} · {o['price']:,} ден · {o['store']}".replace(',', '.') for o in top[:6]), 'popusti.html') if top else False
            sent = send_mail(hits[:30])
            for o in (hits[:30] if sent else top[:30] if ok else []):
                mailed[o['k']] = now.isoformat()[:16]
        except Exception as e:
            print('мејл грешка:', e, file=sys.stderr)
    json.dump({'updated': now.isoformat()[:16] + 'Z', 'mailPct': MAIL_PCT, 'shops': status, 'items': items,
               'hist': hist, 'mailed': mailed}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('вкупно', len(items), 'производи,', len(hits), 'нови над', MAIL_PCT, '%', file=sys.stderr)


if __name__ == '__main__':
    main()
