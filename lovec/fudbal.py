# Фудбал: утакмици, коефициенти и резултати од football-data.co.uk (бесплатни CSV, robots.txt дозволува).
# Пресметува шанса за тип „1–2 гола прво полувреме И 1–2 гола второ полувреме“ (вкупно, двата тима)
# и запишува lovec/fudbal.json за fudbal.html.
import csv, io, json, math, os, sys, time, urllib.request, datetime as dt

BASE = 'https://www.football-data.co.uk/'
UA = {'User-Agent': 'Mozilla/5.0 (compatible; MoiAlatki/1.0; personal app, daily)'}
LG = {
 'E0': 'Англија · Премиер лига', 'E1': 'Англија · Чемпионшип', 'E2': 'Англија · Лига 1', 'E3': 'Англија · Лига 2',
 'EC': 'Англија · Конференција', 'SC0': 'Шкотска · Премиершип', 'SC1': 'Шкотска · Чемпионшип',
 'D1': 'Германија · Бундеслига', 'D2': 'Германија · 2. Бундеслига', 'I1': 'Италија · Серија А', 'I2': 'Италија · Серија Б',
 'SP1': 'Шпанија · Ла Лига', 'SP2': 'Шпанија · Сегунда', 'F1': 'Франција · Лига 1', 'F2': 'Франција · Лига 2',
 'N1': 'Холандија · Ередивизи', 'B1': 'Белгија · Про лига', 'P1': 'Португалија · Примеира', 'T1': 'Турција · Супер лига',
 'G1': 'Грција · Суперлига'}
OF = {'en.1': 'E0', 'en.2': 'E1', 'en.3': 'E2', 'en.4': 'E3', 'sco.1': 'SC0', 'de.1': 'D1', 'de.2': 'D2', 'it.1': 'I1', 'it.2': 'I2',
      'es.1': 'SP1', 'es.2': 'SP2', 'fr.1': 'F1', 'fr.2': 'F2', 'nl.1': 'N1', 'be.1': 'B1', 'pt.1': 'P1', 'tr.1': 'T1', 'gr.1': 'G1'}
OF_URL = 'https://raw.githubusercontent.com/openfootball/football.json/master/%s/%s.json'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fudbal.json')


def get(path):
    cd = os.environ.get('FD_CACHE')  # за тест: кеш на диск
    if cd:
        f = os.path.join(cd, path.replace('/', '_'))
        if os.path.exists(f):
            return open(f, encoding='utf-8').read()
        r = get.__wrapped__(path)
        open(f, 'w', encoding='utf-8').write(r)
        return r
    return _get(path)


def _get(path):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=UA), timeout=40) as r:
                return r.read().decode('utf-8-sig', 'replace')
        except Exception as e:
            err = e
            time.sleep(3 + 5 * i)
    print('  ! не успеа', path, err, file=sys.stderr)
    return ''


get.__wrapped__ = _get


def get_of(sdir, of):
    loc = os.environ.get('OF_DIR')  # за тест: локална копија
    if loc:
        f = os.path.join(loc, sdir, of + '.json')
        return open(f, encoding='utf-8').read() if os.path.exists(f) else ''
    try:
        with urllib.request.urlopen(urllib.request.Request(OF_URL % (sdir, of), headers=UA), timeout=40) as r:
            return r.read().decode('utf-8')
    except Exception:
        return ''


def rows(txt):
    return [r for r in csv.DictReader(io.StringIO(txt)) if r.get('HomeTeam')]


def num(x):
    try:
        return float(x)
    except Exception:
        return None


def date(s):
    d, m, y = s.split('/')
    y = int(y)
    if y < 100:
        y += 2000
    return dt.date(y, int(m), int(d))


def season(today):
    y = today.year if today.month >= 7 else today.year - 1
    return '%02d%02d' % (y % 100, (y + 1) % 100), '%02d%02d' % ((y - 1) % 100, y % 100)


def ftof(m):
    s = m.get('score')
    if isinstance(s, dict):
        return s.get('ft')
    return s if isinstance(s, list) and len(s) == 2 else None


def ok12(n):
    return 1 <= n <= 2


def p12(l):
    return math.exp(-l) * (l + l * l / 2)


def main():
    today = dt.date.today()
    cur, prev = season(today)
    games = {}  # лига -> листа (датум, дом, гост, hg, ag, hh, ha, тежина)
    prev2 = '%02d%02d' % ((int(prev[:2]) - 1) % 100, (int(prev[2:]) - 1) % 100)
    old = {}  # лига -> (погодоци, утакмици) во сезоната пред минатата, само за процент по лига
    for code in LG:
        k0 = n0 = 0
        try:
            for r in rows(get('mmz4281/%s/%s.csv' % (prev2, code))):
                v = [num(r.get(k)) for k in ('FTHG', 'FTAG', 'HTHG', 'HTAG')]
                if None in v:
                    continue
                n0 += 1
                k0 += 1 if ok12(v[2] + v[3]) and ok12(v[0] + v[1] - v[2] - v[3]) else 0
        except Exception:
            pass
        old[code] = (k0, n0)
        G = []
        for s, w in ((prev, .4), (cur, 1.0)):
            for r in rows(get('mmz4281/%s/%s.csv' % (s, code))):
                v = [num(r.get(k)) for k in ('FTHG', 'FTAG', 'HTHG', 'HTAG')]
                if None in v:
                    continue
                try:
                    d = date(r['Date'])
                except Exception:
                    continue
                G.append((d, r['HomeTeam'], r['AwayTeam'], int(v[0]), int(v[1]), int(v[2]), int(v[3]), w))
            time.sleep(1)
        G.sort()
        games[code] = G
        print(code, len(G), 'утакмици')

    # модел по лига и полувреме
    M = {}
    lgo = {}
    for code, G in games.items():
        if not G:
            continue
        S = {}  # (тим, 'h'/'a') -> [w, g1f, g1a, g2f, g2a]
        L = [0.0] * 5  # w, h1 дом, h1 гост, h2 дом, h2 гост
        for d, h, a, hg, ag, hh, ha, w in G:
            h2, a2 = hg - hh, ag - ha
            L[0] += w; L[1] += w * hh; L[2] += w * ha; L[3] += w * h2; L[4] += w * a2
            for t, side, f1, a1, f2, a2_ in ((h, 'h', hh, ha, h2, a2), (a, 'a', ha, hh, a2, h2)):
                s = S.setdefault((t, side), [0.0] * 5)
                s[0] += w; s[1] += w * f1; s[2] += w * a1; s[3] += w * f2; s[4] += w * a2_
        avg = [x / L[0] for x in L[1:]]
        M[code] = (S, avg)
        curg = [g for g in G if g[7] == 1.0]
        hit = sum(1 for g in curg if ok12(g[5] + g[6]) and ok12(g[3] + g[4] - g[5] - g[6]))
        # процент по лига низ 3 сезони (проверка наназад: најкорисниот знак, лигите со повеќе ~39 % се држат)
        k3 = old[code][0] + sum(1 for g in G if ok12(g[5] + g[6]) and ok12(g[3] + g[4] - g[5] - g[6]))
        m3 = old[code][1] + len(G)
        lgo[code] = {'n': LG[code], 'm': len(curg), 'k': hit, 'k3': k3, 'm3': m3,
                     'r': round((k3 + 400 * 0.353) / (m3 + 400), 3),
                     'h1': round(avg[0] + avg[1], 2), 'h2': round(avg[2] + avg[3], 2)}

    def rate(code, t, side, i, avg_i):
        s = M[code][0].get((t, side))
        if not s or s[0] == 0:
            return 1.0
        r = (s[i] / s[0]) / avg_i if avg_i else 1.0
        k = s[0] / (s[0] + 6)  # смалување кон просекот кога има малку утакмици
        return k * r + (1 - k)

    def form(code, t, n=20):
        out = []
        for d, h, a, hg, ag, hh, ha, w in reversed(games.get(code, [])):
            if t in (h, a):
                out.append(1 if ok12(hh + ha) and ok12(hg + ag - hh - ha) else 0)
                if len(out) >= n:
                    break
        return out

    def side(code, t, sd, n=6):
        # сезона: дома (sd='h') или на гости (sd='a') – просеци и последни n утакмици
        G = [g for g in games.get(code, []) if g[7] == 1.0 and g[1 if sd == 'h' else 2] == t]
        if not G:
            return None
        m = len(G)
        f = a_ = f1 = a1 = 0
        last = []
        for d, h, a, hg, ag, hh, ha, w in G:
            if sd == 'h':
                gf, ga, hf, hag, op = hg, ag, hh, ha, a
            else:
                gf, ga, hf, hag, op = ag, hg, ha, hh, h
            f += gf; a_ += ga; f1 += hf; a1 += hag
            last.append([d.strftime('%d.%m'), op, gf, ga, hf, hag])
        return {'n': m, 'f': round(f / m, 2), 'a': round(a_ / m, 2),
                'g1': round((f1 + a1) / m, 2), 'g2': round((f + a_ - f1 - a1) / m, 2),
                'k': sum(1 for x in last if ok12(x[4] + x[5]) and ok12(x[2] + x[3] - x[4] - x[5])),
                'l': last[-n:][::-1]}

    def h2h(code, h, a, n=4):
        out = []
        for d, x, y, hg, ag, hh, ha, w in reversed(games.get(code, [])):
            if {x, y} == {h, a}:
                out.append([d.strftime('%d.%m.%y'), x, y, hg, ag, hh, ha])
                if len(out) >= n:
                    break
        return out

    fx = []
    seen = set()

    def add(code, d, tm, h, a, o):
        S, av = M[code]
        if (h, 'h') not in S or (a, 'a') not in S or (code, h, a) in seen:
            return
        seen.add((code, h, a))
        lam = []
        for half in (0, 1):
            ia, ib = 1 + 2 * half, 2 + 2 * half  # индекси за дадени/примени
            lh = av[2 * half] * rate(code, h, 'h', ia, av[2 * half]) * rate(code, a, 'a', ib, av[2 * half])
            la = av[2 * half + 1] * rate(code, a, 'a', ia, av[2 * half + 1]) * rate(code, h, 'h', ib, av[2 * half + 1])
            lam.append(lh + la)
        P1, P2 = p12(lam[0]), p12(lam[1])
        # проверка наназад (14 000 утакмици, 3 сезони): типот паѓа ~35 %, моделот разликува многу малку,
        # па шансата се поместува кон реалноста; полувреме ~59 %
        lr = lgo[code]['r']
        pc = 0.274 + 0.246 * P1 * P2 + (lr - 0.353)
        P1c, P2c = 0.59 + 0.25 * (P1 - 0.58), 0.595 + 0.25 * (P2 - 0.58)
        lt = None  # очекувани голови од европските коефициенти над/под 2,5
        if o.get('o') and o.get('u') and o['o'] > 1 and o['u'] > 1:
            po = (1 / o['o']) / (1 / o['o'] + 1 / o['u'])
            lo_, hi_ = 0.2, 6.0
            for _ in range(50):
                m_ = (lo_ + hi_) / 2
                if 1 - math.exp(-m_) * (1 + m_ + m_ * m_ / 2) < po:
                    lo_ = m_
                else:
                    hi_ = m_
            lt = (lo_ + hi_) / 2
        low = (lt if lt else lam[0] + lam[1]) < 2.2  # малку гола: паѓа ~31–33 %
        if low:
            pc = min(pc, lr - 0.028)
        fh, fa = form(code, h), form(code, a)
        fx.append({'lg': code, 'd': d.isoformat(), 't': tm, 'h': h, 'a': a,
                   'l1': round(lam[0], 2), 'l2': round(lam[1], 2), 'p1': round(P1c, 3), 'p2': round(P2c, 3), 'p': round(pc, 3), 'lo': 1 if low else 0,
                   'fh': ''.join(map(str, fh)), 'fa': ''.join(map(str, fa)),
                   'sh': side(code, h, 'h'), 'sa': side(code, a, 'a'), 'mm': h2h(code, h, a),
                   'o': {k: v for k, v in o.items() if v}})

    def shift(d, tm, hours):
        if not tm:
            return d, ''
        try:
            hh_, mm_ = map(int, tm.split(':'))
        except Exception:
            return d, ''
        t0 = dt.datetime(d.year, d.month, d.day, hh_, mm_) + dt.timedelta(hours=hours)
        return t0.date(), t0.strftime('%H:%M')

    # 1) football-data: утакмици со коефициенти (само неколку дена напред)
    for r in rows(get('fixtures.csv')):
        code = r.get('Div')
        if code not in M:
            continue
        try:
            d = date(r['Date'])
        except Exception:
            continue
        d, tm = shift(d, (r.get('Time') or '').strip(), 1)  # време во Англија → кај нас +1 час
        o = {k: num(r.get(c)) for k, c in (('h', 'AvgH'), ('d', 'AvgD'), ('a', 'AvgA'), ('o', 'Avg>2.5'), ('u', 'Avg<2.5'))}
        add(code, d, tm, r['HomeTeam'], r['AwayTeam'], o)

    # 2) openfootball: цел распоред (CC0), имињата се спаруваат преку одиграни утакмици (датум + резултат)
    yy = int(cur[:2]) + 2000
    sdir = '%d-%02d' % (yy, (yy + 1) % 100)
    for of, code in OF.items():
        if code not in M:
            continue
        try:
            Jo = json.loads(get_of(sdir, of))
        except Exception:
            continue
        idx = {}
        for g in games[code]:
            if g[7] == 1.0:
                idx.setdefault((g[0].isoformat(), g[3], g[4]), []).append(g)
        votes = {}
        for m in Jo.get('matches', []):
            ft = ftof(m)
            if not ft:
                continue
            for dd in (0, -1, 1):
                k = ((dt.date.fromisoformat(m['date']) + dt.timedelta(days=dd)).isoformat(), ft[0], ft[1])
                if k in idx:
                    for g in idx[k]:
                        for o_, f_ in ((m['team1'], g[1]), (m['team2'], g[2])):
                            votes.setdefault(o_, {}).setdefault(f_, 0)
                            votes[o_][f_] += 1
                    break
        NM = {}
        for o_, c in votes.items():
            f_, n = max(c.items(), key=lambda x: x[1])
            if n >= 3 and n >= 0.6 * sum(c.values()):
                NM[o_] = f_
        hrs = 1 if of.split('.')[0] in ('en', 'pt', 'sco') else 0
        n0 = len(fx)
        for m in Jo.get('matches', []):
            if ftof(m):
                continue
            try:
                d = dt.date.fromisoformat(m['date'])
            except Exception:
                continue
            if not (today <= d <= today + dt.timedelta(days=10)):
                continue
            h, a = NM.get(m.get('team1')), NM.get(m.get('team2'))
            if not h or not a:
                continue
            d, tm = shift(d, m.get('time') or '', hrs)
            add(code, d, tm, h, a, {})
        print(' openfootball', of, '→', code, 'имиња', len(NM), '+', len(fx) - n0)
    fx.sort(key=lambda x: (x['d'], x['t'], -x['p']))

    # тимови: колку често паѓа типот во нивните последни 20 утакмици (дома и гости)
    tms = []
    for code, G in games.items():
        if code not in M:
            continue
        teams = {g[1] for g in G if g[7] == 1.0} | {g[2] for g in G if g[7] == 1.0}
        for t in teams:
            L = [g for g in reversed(G) if t in (g[1], g[2])][:20]
            if len(L) < 8:
                continue
            hit = [1 if ok12(g[5] + g[6]) and ok12(g[3] + g[4] - g[5] - g[6]) else 0 for g in L]
            hm = [x for x, g in zip(hit, L) if g[1] == t][:10]
            aw = [x for x, g in zip(hit, L) if g[2] == t][:10]
            sz = [1 if ok12(g[5] + g[6]) and ok12(g[3] + g[4] - g[5] - g[6]) else 0 for g in G if g[7] == 1.0 and t in (g[1], g[2])]
            tms.append({'lg': code, 't': t, 'n': len(L), 'k': sum(hit), 'f': ''.join(map(str, hit)),
                        'hk': sum(hm), 'hn': len(hm), 'ak': sum(aw), 'an': len(aw), 'sk': sum(sz), 'sn': len(sz),
                        'g1': round(sum(g[5] + g[6] for g in L) / len(L), 2),
                        'g2': round(sum(g[3] + g[4] - g[5] - g[6] for g in L) / len(L), 2)})
    tms.sort(key=lambda x: (-x['k'] / x['n'], x['t']))

    since = today - dt.timedelta(days=21)
    res = []
    for code, G in games.items():
        for d, h, a, hg, ag, hh, ha, w in G:
            if d >= since:
                res.append({'lg': code, 'd': d.isoformat(), 'h': h, 'a': a, 'g': [hg, ag], 'ht': [hh, ha]})
    res.sort(key=lambda x: x['d'], reverse=True)

    if not fx and not res:
        print('Нема податоци – не го менувам фајлот')
        return
    J = {'at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'sz': cur, 'lg': lgo, 'fx': fx, 'tm': tms, 'res': res}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(J, f, ensure_ascii=False, separators=(',', ':'))
    print('утакмици', len(fx), 'резултати', len(res))


if __name__ == '__main__':
    main()
