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
 'G1': 'Грција · Суперлига', 'SC2': 'Шкотска · Лига 1', 'SC3': 'Шкотска · Лига 2'}
OF = {'en.1': 'E0', 'en.2': 'E1', 'en.3': 'E2', 'en.4': 'E3', 'sco.1': 'SC0', 'de.1': 'D1', 'de.2': 'D2', 'it.1': 'I1', 'it.2': 'I2',
      'es.1': 'SP1', 'es.2': 'SP2', 'fr.1': 'F1', 'fr.2': 'F2', 'nl.1': 'N1', 'be.1': 'B1', 'pt.1': 'P1', 'tr.1': 'T1', 'gr.1': 'G1'}
# дополнителни лиги (football-data new/*.csv): цели сезони во еден фајл, без полувреме → само типови c и d
NL = {'AUT': ('Austria', 'Австрија · Бундеслига'), 'SWZ': ('Switzerland', 'Швајцарија · Супер лига'),
      'DNK': ('Denmark', 'Данска · Суперлига'), 'POL': ('Poland', 'Полска · Екстракласа'),
      'ROU': ('Romania', 'Романија · Суперлига'), 'SWE': ('Sweden', 'Шведска · Алсвенскан'),
      'NOR': ('Norway', 'Норвешка · Елитсерија'), 'FIN': ('Finland', 'Финска · Вејкауслига'),
      'IRL': ('Ireland', 'Ирска · Премиер дивизија'), 'JPN': ('Japan', 'Јапонија · J1 лига'),
      'CHN': ('China', 'Кина · Супер лига'), 'USA': ('USA', 'САД · МЛС'), 'MEX': ('Mexico', 'Мексико · Лига МХ'),
      'ARG': ('Argentina', 'Аргентина · Лига Професионал'), 'BRA': ('Brazil', 'Бразил · Серија А')}
NLT = ('c', 'd', 'e')
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fudbal-log.json')
OF_URL = 'https://raw.githubusercontent.com/openfootball/football.json/master/%s/%s.json'
TST = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fudbal-test.json')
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


def rows2(txt):  # дополнителни лиги: колони Home/Away
    return [r for r in csv.DictReader(io.StringIO(txt.lstrip('\ufeff'))) if r.get('Home')]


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


def pk(l, k):
    return math.exp(-l) * l ** k / math.factorial(k)


def le(l, n):
    return sum(pk(l, k) for k in range(n + 1))


# типови: a = 1–2 гола I пол. И 1–2 II пол.; b = 0–2 I пол. И 0–2 II пол.; c = 2+ гола на утакмица (над 1,5)
# хит (hg, ag, hh, ha) – конечен и полувреме резултат
TY = {
    'a': lambda hg, ag, hh, ha: ok12(hh + ha) and ok12(hg + ag - hh - ha),
    'b': lambda hg, ag, hh, ha: hh + ha <= 2 and hg + ag - hh - ha <= 2,
    'c': lambda hg, ag, hh, ha: hg + ag >= 2,
    'd': lambda hg, ag, hh, ha: hg + ag >= 3,
    'e': lambda hg, ag, hh, ha: 2 <= hg + ag <= 5,
    'f': lambda hg, ag, hh, ha: hg + ag - hh - ha >= 1,  # 1+ гол во второто полувреме
    'g': lambda hg, ag, hh, ha: hh + ha >= 1 and hg + ag - hh - ha >= 1,  # 1+ гол во двете полувремиња
    '1': lambda hg, ag, hh, ha: hg > ag,  # чист 1 (победа дома)
    '2': lambda hg, ag, hh, ha: ag > hg,  # чиста 2 (победа гости)
    'y': lambda hg, ag, hh, ha: hg >= 1 and ag >= 1,  # ГГ – двата тима даваат гол
    'w': lambda hg, ag, hh, ha: hg >= 1 and ag >= 1 and hg + ag >= 3,  # ГГ и 3+
    'u': lambda hg, ag, hh, ha: hg >= ag,  # 1X
    'v': lambda hg, ag, hh, ha: ag >= hg,  # X2
}
NH = NLT + ('1', '2', 'y', 'w', 'u', 'v')  # типови што не бараат полувреме
# модел (Поасон) од очекувани голови по полувреме
TM = {
    'a': lambda l1, l2: p12(l1) * p12(l2),
    'b': lambda l1, l2: le(l1, 2) * le(l2, 2),
    'c': lambda l1, l2: 1 - le(l1 + l2, 1),
    'd': lambda l1, l2: 1 - le(l1 + l2, 2),
    'e': lambda l1, l2: le(l1 + l2, 5) - le(l1 + l2, 1),
    'f': lambda l1, l2: 1 - math.exp(-l2),
    'g': lambda l1, l2: (1 - math.exp(-l1)) * (1 - math.exp(-l2)),
}
BR = {'a': 0.353, 'b': 0.711, 'c': 0.758, 'd': 0.522, 'e': 0.699, 'f': 0.789, 'g': 0.566, '1': 0.439, '2': 0.302, 'y': 0.540, 'w': 0.419, 'u': 0.698, 'v': 0.561}
# проверка наназад, 14.158 утакмици, 3 сезони: p = c0 + c1·модел (+ c2·пазар) + c3·процент на лигата
CO = {
    'a': ((0.009, 0.21, 0.785), (-0.254, 0.107, 0.912, 0.761)),
    'b': ((0.059, 0.427, 0.493), (0.168, -0.015, 1.119, -0.324)),
    'c': ((0.016, 0.396, 0.594), (-0.01, -0.036, 1.181, -0.127)),
    'd': ((0.101, 0.434, 0.391), (0.165, -0.025, 1.173, -0.455)),
    'e': ((0.0, 0.273, 0.737), (-0.227, -0.077, 1.173, 0.243)),
    'f': ((0.174, 0.268, 0.52), (0.083, 0.015, 1.03, -0.134)),
    'g': ((0.058, 0.417, 0.508), (0.017, -0.038, 1.177, -0.141)),
}
# ГГ: проверка 14.158 – без пазар (c0, модел, лига), со пазар (c0, модел, пазар, лига)
CY = ((0.194, 0.345, 0.313), (0.104, 0.023, 0.979, -0.163))
CW = ((0.182, 0.337, 0.244), (0.123, -0.011, 1.108, -0.372))  # ГГ и 3+ (проверка 14.158)
BT = NLT + ('f', 'g')


def pwin(lh, la):  # Поасон: (дома победа, гости победа)
    ph = pa = 0.0
    for i in range(11):
        for j in range(11):
            q = math.exp(-lh) * lh ** i / math.factorial(i) * math.exp(-la) * la ** j / math.factorial(j)
            if i > j:
                ph += q
            elif j > i:
                pa += q
    return ph, pa


def ltot(o):  # очекувани голови од коеф. над/под 2,5
    if not (o.get('o') and o.get('u') and o['o'] > 1 and o['u'] > 1):
        return None
    po = (1 / o['o']) / (1 / o['o'] + 1 / o['u'])
    lo_, hi_ = 0.2, 6.0
    for _ in range(50):
        m_ = (lo_ + hi_) / 2
        if 1 - le(m_, 2) < po:
            lo_ = m_
        else:
            hi_ = m_
    return (lo_ + hi_) / 2


def pjt(t, lh, la):  # Поасон: ГГ (y) или ГГ и 3+ (w)
    if t == 'y':
        return (1 - math.exp(-lh)) * (1 - math.exp(-la))
    v = 0.0
    for i in range(1, 11):
        for j in range(1, 11):
            if i + j >= 3:
                v += math.exp(-lh) * lh ** i / math.factorial(i) * math.exp(-la) * la ** j / math.factorial(j)
    return v


def pgg(lh, la, lr, o, t='y'):  # ГГ / ГГ и 3+: модел дом/гост + пазар (над/под + 1-X-2) + процент на лигата
    C = CY if t == 'y' else CW
    pm = pjt(t, lh, la)
    lt = ltot(o)
    if lt and o.get('h') and o.get('d') and o.get('a') and min(o['h'], o['d'], o['a']) > 1:
        z = 1 / o['h'] + 1 / o['d'] + 1 / o['a']
        dd = 1 / o['h'] / z - 1 / o['a'] / z
        lo_, hi_ = 0.05, 0.95
        for _ in range(30):
            sp = (lo_ + hi_) / 2
            ph, pa = pwin(lt * sp, lt * (1 - sp))
            if ph - pa < dd:
                lo_ = sp
            else:
                hi_ = sp
        sp = (lo_ + hi_) / 2
        c = C[1]
        v = c[0] + c[1] * pm + c[2] * pjt(t, lt * sp, lt * (1 - sp)) + c[3] * lr
    else:
        c = C[0]
        v = c[0] + c[1] * pm + c[2] * lr
    return round(min(0.97, max(0.03, v)), 3)


def clp(o):
    # фер шанси од затворачките коефициенти (Pinnacle, инаку просек), без маржа – за „Дали ја бив кладилницата“
    out = {}
    if o.get('h') and o.get('d') and o.get('a') and min(o['h'], o['d'], o['a']) > 1:
        z = 1 / o['h'] + 1 / o['d'] + 1 / o['a']
        ph, pa = 1 / o['h'] / z, 1 / o['a'] / z
        out.update({'1': ph, '2': pa, 'u': 1 - pa, 'v': 1 - ph})
    lt = ltot(o)
    if lt:
        out['d'] = (1 / o['o']) / (1 / o['o'] + 1 / o['u'])
        sp = 0.5
        if '1' in out:
            lo_, hi_ = 0.05, 0.95
            for _ in range(30):
                sp = (lo_ + hi_) / 2
                a_, b_ = pwin(lt * sp, lt * (1 - sp))
                if a_ - b_ < out['1'] - out['2']:
                    lo_ = sp
                else:
                    hi_ = sp
        lh, la = lt * sp, lt * (1 - sp)
        for t in ('a', 'b', 'c', 'e', 'f', 'g'):
            out[t] = TM[t](lt * 0.45, lt * 0.55)
        out['y'], out['w'] = pjt('y', lh, la), pjt('w', lh, la)
    return {k: round(v, 3) for k, v in out.items()}


def uv(pt, o):  # двојна шанса: 1X = не победува гостинот, X2 = не победува домаќинот (со коеф. – пазарот)
    if o.get('h') and o.get('d') and o.get('a') and min(o['h'], o['d'], o['a']) > 1:
        z = 1 / o['h'] + 1 / o['d'] + 1 / o['a']
        u, v = 1 - 1 / o['a'] / z, 1 - 1 / o['h'] / z
    else:
        u, v = 1 - pt['2'], 1 - pt['1']
    pt['u'] = round(min(0.95, max(0.05, u)), 3)
    pt['v'] = round(min(0.95, max(0.05, v)), 3)
LT = BT  # типови што учат од дневникот  # типови за паметните ливчиња (f само во главните лиги – треба полувреме)


def hit(t, g):
    if g[5] is None:  # без полувреме
        return 1 if t in NH and TY[t](g[3], g[4], 0, 0) else 0
    return 1 if TY[t](g[3], g[4], g[5], g[6]) else 0


def main():
    today = dt.date.today()
    cur, prev = season(today)
    CL = {}  # (лига, датум, дом, гост) -> затворачки коеф.
    games = {}  # лига -> листа (датум, дом, гост, hg, ag, hh, ha, тежина)
    prev2 = '%02d%02d' % ((int(prev[:2]) - 1) % 100, (int(prev[2:]) - 1) % 100)
    old = {}  # лига -> (погодоци, утакмици) во сезоната пред минатата, само за процент по лига
    for code in LG:
        k0 = {t: 0 for t in TY}
        n0 = 0
        try:
            for r in rows(get('mmz4281/%s/%s.csv' % (prev2, code))):
                v = [num(r.get(k)) for k in ('FTHG', 'FTAG', 'HTHG', 'HTAG')]
                if None in v:
                    continue
                n0 += 1
                for t in TY:
                    k0[t] += 1 if TY[t](*v) else 0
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
                if w == 1.0:
                    cz = {k: num(r.get(c1)) or num(r.get(c2)) for k, c1, c2 in (('h', 'PSCH', 'AvgCH'), ('d', 'PSCD', 'AvgCD'), ('a', 'PSCA', 'AvgCA'), ('o', 'PC>2.5', 'AvgC>2.5'), ('u', 'PC<2.5', 'AvgC<2.5'))}
                    CL[(code, d, r['HomeTeam'], r['AwayTeam'])] = cz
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
        # процент по лига низ 3 сезони (проверка наназад: најкорисниот знак за типот a)
        m3 = old[code][1] + len(G)
        x = {}
        for t in TY:
            k3 = old[code][0][t] + sum(hit(t, g) for g in G)
            x[t] = {'k': sum(hit(t, g) for g in curg), 'k3': k3, 'r': round((k3 + 400 * BR[t]) / (m3 + 400), 3)}
        lgo[code] = {'n': LG[code], 'm': len(curg), 'm3': m3, 'x': x,
                     'h1': round(avg[0] + avg[1], 2), 'h2': round(avg[2] + avg[3], 2)}

    # дополнителни лиги: модел на вкупни голови (дом/гост), процент по лига низ 3 сезони
    MN = {}
    for code, (country, name) in NL.items():
        R_ = []
        for r in rows2(get('new/%s.csv' % code)):
            hg_, ag_ = num(r.get('HG')), num(r.get('AG'))
            if hg_ is None or ag_ is None:
                continue
            try:
                d = date(r['Date'])
            except Exception:
                continue
            R_.append((d, r.get('Season', ''), r['Home'], r['Away'], int(hg_), int(ag_)))
            if (today - d).days <= 30:
                CL[(code, d, r['Home'], r['Away'])] = {k: num(r.get(c1)) or num(r.get(c2)) for k, c1, c2 in (('h', 'PSCH', 'AvgCH'), ('d', 'PSCD', 'AvgCD'), ('a', 'PSCA', 'AvgCA'))}
        time.sleep(1)
        R_.sort()
        seas = []
        for x in R_:
            if x[1] not in seas:
                seas.append(x[1])
        if len(seas) < 2 or (today - R_[-1][0]).days > 200:  # лигата повеќе не се ажурира
            continue
        sc, sp = seas[-1], seas[-2]
        old_ = [x for x in R_ if len(seas) > 2 and x[1] == seas[-3]]
        G = [(x[0], x[2], x[3], x[4], x[5], None, None, 1.0 if x[1] == sc else 0.4) for x in R_ if x[1] in (sc, sp)]
        games[code] = G
        S = {}
        L = [0.0, 0.0, 0.0]
        for d, h, a, hg, ag, hh, ha, w in G:
            L[0] += w; L[1] += w * hg; L[2] += w * ag
            for t, side_, f_, a_ in ((h, 'h', hg, ag), (a, 'a', ag, hg)):
                q = S.setdefault((t, side_), [0.0] * 3)
                q[0] += w; q[1] += w * f_; q[2] += w * a_
        MN[code] = (S, [L[1] / L[0], L[2] / L[0]])
        curg = [g for g in G if g[7] == 1.0]
        m3 = len(old_) + len(G)
        x = {}
        for t in NH:
            k3 = sum(1 for o_ in old_ if TY[t](o_[4], o_[5], 0, 0)) + sum(hit(t, g) for g in G)
            x[t] = {'k': sum(hit(t, g) for g in curg), 'k3': k3, 'r': round((k3 + 400 * BR[t]) / (m3 + 400), 3)}
        lgo[code] = {'n': name, 'm': len(curg), 'm3': m3, 'x': x, 'h1': None, 'h2': None, 'nh': 1}
        print(code, len(G), 'утакмици (дополнителна)')

    # табела оваа сезона: [тим, утак., П, Н, И, дадени, примени, бодови, форма 5, дома П-Н-И, гости П-Н-И]
    TB = {}
    for code, G in games.items():
        T_ = {}
        for d, h, a, hg, ag, hh, ha, w in G:
            if w != 1.0:
                continue
            for t, gf, ga, sd in ((h, hg, ag, 0), (a, ag, hg, 1)):
                r = T_.setdefault(t, [t, 0, 0, 0, 0, 0, 0, 0, '', 0, 0, 0, 0, 0, 0])
                res_ = 0 if gf > ga else 1 if gf == ga else 2
                r[1] += 1; r[2 + res_] += 1; r[5] += gf; r[6] += ga; r[7] += (3, 1, 0)[res_]
                r[8] = (r[8] + 'WDL'[res_])[-5:]
                r[9 + 3 * sd + res_] += 1
        TB[code] = sorted(T_.values(), key=lambda r: (-r[7], -(r[5] - r[6]), -r[5], r[0]))

    def ppg(code, t):
        r = next((r for r in TB.get(code, []) if r[0] == t), None)
        return r[7] / r[1] if r and r[1] else 1.35

    def p1x2(code, h, a, lh, la, o):  # чист 1 / чиста 2: со европски коеф. само пазарот, инаку модел + табела (проверка 14.158)
        if o.get('h') and o.get('d') and o.get('a') and min(o['h'], o['d'], o['a']) > 1:
            z = 1 / o['h'] + 1 / o['d'] + 1 / o['a']
            v1, v2 = -0.044 + 1.117 / o['h'] / z, -0.039 + 1.1 / o['a'] / z
        else:
            ph, pa = pwin(lh, la)
            dp = ppg(code, h) - ppg(code, a)
            v1, v2 = 0.184 + 0.587 * ph + 0.108 * dp, 0.118 + 0.581 * pa - 0.095 * dp
        return {'1': round(min(0.97, max(0.03, v1)), 3), '2': round(min(0.97, max(0.03, v2)), 3)}

    def rate(code, t, side, i, avg_i):
        s = M[code][0].get((t, side))
        if not s or s[0] == 0:
            return 1.0
        r = (s[i] / s[0]) / avg_i if avg_i else 1.0
        k = s[0] / (s[0] + 6)  # смалување кон просекот кога има малку утакмици
        return k * r + (1 - k)

    def form(code, t, n=20):
        L = [g for g in reversed(games.get(code, [])) if t in (g[1], g[2])][:n]
        return {ty: ''.join(str(hit(ty, g)) for g in L) for ty in (NH if code in NL else TY)}

    def side(code, t, sd, n=6):
        # сезона: дома (sd='h') или на гости (sd='a') – просеци и последни n утакмици
        G = [g for g in games.get(code, []) if g[7] == 1.0 and g[1 if sd == 'h' else 2] == t]
        if not G:
            return None
        m = len(G)
        f = a_ = f1 = a1 = 0
        last = []
        nh = G[0][5] is None
        for d, h, a, hg, ag, hh, ha, w in G:
            if sd == 'h':
                gf, ga, hf, hag, op = hg, ag, hh, ha, a
            else:
                gf, ga, hf, hag, op = ag, hg, ha, hh, h
            f += gf; a_ += ga
            if not nh:
                f1 += hf; a1 += hag
            last.append([d.strftime('%d.%m'), op, gf, ga, hf, hag])
        return {'n': m, 'f': round(f / m, 2), 'a': round(a_ / m, 2),
                'g1': None if nh else round((f1 + a1) / m, 2), 'g2': None if nh else round((f + a_ - f1 - a1) / m, 2),
                'k': {ty: sum(1 for g in G if hit(ty, g)) for ty in (NH if nh else TY)},
                'l': last[-n:][::-1]}

    def wdl(code, t, n=5):
        # последни n резултати на тимот (од најстара кон најнова): W победа, D нерешено, L пораз
        out = ''
        for d, x, y, hg, ag, hh, ha, w in reversed(games.get(code, [])):
            if t in (x, y):
                gf, ga = (hg, ag) if x == t else (ag, hg)
                out = ('W' if gf > ga else 'D' if gf == ga else 'L') + out
                if len(out) >= n:
                    break
        return out

    def h2h(code, h, a, n=6):
        out = []
        for d, x, y, hg, ag, hh, ha, w in reversed(games.get(code, [])):
            if {x, y} == {h, a}:
                out.append([d.strftime('%d.%m.%y'), x, y, hg, ag, hh, ha])
                if len(out) >= n:
                    break
        return out

    # учење од дневникот: колку стварно паѓа наспроти шансата на моделот (2+, 3+, 2–5), по тип и по лига
    try:
        LJ0 = json.load(open(LOG, encoding='utf-8'))
    except Exception:
        LJ0 = {'e': []}
    AD = {}
    for t in LT:
        A = []
        for e in LJ0.get('e', []):
            if e[6] is None:
                continue
            if t in NLT:
                i = NLT.index(t)
                raw = e[9][i] if len(e) > 9 and e[9] else (e[(4, 5, 8)[i]] if len(e) > (4, 5, 8)[i] else None)
                ht = (0, 0)
            else:
                ex = e[10] if len(e) > 10 and e[10] else {}
                raw, ht = ex.get('r', {}).get(t), ex.get('ht')
                if not ht:
                    continue
            if raw is None:
                continue
            A.append((e[1], raw, 1 if TY[t](e[6], e[7], ht[0], ht[1]) else 0))
        gd = (sum(h for _, _, h in A) - sum(p for _, p, _ in A)) / (len(A) + 150)
        lgd = {}
        for lg_, p, h in A:
            q = lgd.setdefault(lg_, [0, 0.0])
            q[0] += 1
            q[1] += h - p - gd
        AD[t] = {'n': len(A), 'g': round(gd, 4), 'l': {k: round(v[1] / (v[0] + 250), 4) for k, v in lgd.items() if v[0] >= 5}}
    print('учење', {t: (a['n'], a['g']) for t, a in AD.items()})

    def adj(t, code, v):
        a = AD.get(t)
        if not a:
            return v
        return v + max(-0.08, min(0.08, a['g'] + a['l'].get(code, 0)))

    fx = []
    seen = set()

    def add(code, d, tm, h, a, o):
        S, av = M[code]
        if (h, 'h') not in S or (a, 'a') not in S or (code, h, a) in seen:
            return
        seen.add((code, h, a))
        lam, LH, LA = [], 0.0, 0.0
        for half in (0, 1):
            ia, ib = 1 + 2 * half, 2 + 2 * half  # индекси за дадени/примени
            lh = av[2 * half] * rate(code, h, 'h', ia, av[2 * half]) * rate(code, a, 'a', ib, av[2 * half])
            la = av[2 * half + 1] * rate(code, a, 'a', ia, av[2 * half + 1]) * rate(code, h, 'h', ib, av[2 * half + 1])
            lam.append(lh + la)
            LH += lh
            LA += la
        P1, P2 = p12(lam[0]), p12(lam[1])
        lt = None  # очекувани голови од европските коефициенти над/под 2,5
        if o.get('o') and o.get('u') and o['o'] > 1 and o['u'] > 1:
            po = (1 / o['o']) / (1 / o['o'] + 1 / o['u'])
            lo_, hi_ = 0.2, 6.0
            for _ in range(50):
                m_ = (lo_ + hi_) / 2
                if 1 - le(m_, 2) < po:
                    lo_ = m_
                else:
                    hi_ = m_
            lt = (lo_ + hi_) / 2
        pt, rw = p1x2(code, h, a, LH, LA, o), {}
        for ty in TM:
            pm = TM[ty](lam[0], lam[1])
            lr = lgo[code]['x'][ty]['r']
            if lt:
                c = CO[ty][1]
                v = c[0] + c[1] * pm + c[2] * TM[ty](lt * 0.45, lt * 0.55) + c[3] * lr
            else:
                c = CO[ty][0]
                v = c[0] + c[1] * pm + c[2] * lr
            if ty in LT:
                rw[ty] = round(min(0.97, max(0.03, v)), 3)
                v = adj(ty, code, v)
            pt[ty] = round(min(0.97, max(0.03, v)), 3)
        low = (lt if lt else lam[0] + lam[1]) < 2.2  # за типот a: малку гола, паѓа ~31–33 %
        if low:
            pt['a'] = round(min(pt['a'], lgo[code]['x']['a']['r'] - 0.028), 3)
        pt['y'] = pgg(LH, LA, lgo[code]['x']['y']['r'], o)
        pt['w'] = pgg(LH, LA, lgo[code]['x']['w']['r'], o, 'w')
        uv(pt, o)
        # по полувреме, за прикажување
        hp = {'a': [round(0.59 + 0.25 * (P1 - 0.58), 3), round(0.595 + 0.25 * (P2 - 0.58), 3)],
              'b': [round(le(lam[0], 2), 3), round(le(lam[1], 2), 3)],
              'f': [round(1 - math.exp(-lam[0]), 3), round(1 - math.exp(-lam[1]), 3)]}
        fh, fa = form(code, h), form(code, a)
        fx.append({'lg': code, 'd': d.isoformat(), 't': tm, 'h': h, 'a': a,
                   'l1': round(lam[0], 2), 'l2': round(lam[1], 2), 'eg': round(lt if lt else lam[0] + lam[1], 2),
                   'p': pt, 'rw': rw, 'mk': round(lt, 2) if lt else None, 'hp': hp, 'lo': 1 if low else 0, 'fh': fh, 'fa': fa,
                   'sh': side(code, h, 'h'), 'sa': side(code, a, 'a'), 'mm': h2h(code, h, a), 'wh': wdl(code, h), 'wa': wdl(code, a),
                   'o': {k: v for k, v in o.items() if v}})

    def addn(code, d, tm, h, a, o):
        S, av = MN[code]
        if (h, 'h') not in S or (a, 'a') not in S or (code, h, a) in seen:
            return
        seen.add((code, h, a))

        def rt(t, side_, i, avg):
            q = S.get((t, side_))
            if not q or q[0] == 0 or not avg:
                return 1.0
            k = q[0] / (q[0] + 6)
            return k * (q[i] / q[0] / avg) + 1 - k
        LH, LA = av[0] * rt(h, 'h', 1, av[0]) * rt(a, 'a', 2, av[0]), av[1] * rt(a, 'a', 1, av[1]) * rt(h, 'h', 2, av[1])
        L = LH + LA
        pt, rw = p1x2(code, h, a, LH, LA, o), {}
        for ty in NLT:
            c = CO[ty][0]
            v = c[0] + c[1] * TM[ty](L * 0.45, L * 0.55) + c[2] * lgo[code]['x'][ty]['r']
            rw[ty] = round(min(0.97, max(0.03, v)), 3)
            pt[ty] = round(min(0.97, max(0.03, adj(ty, code, v))), 3)
        pt['y'] = pgg(LH, LA, lgo[code]['x']['y']['r'], o)
        pt['w'] = pgg(LH, LA, lgo[code]['x']['w']['r'], o, 'w')
        uv(pt, o)
        fx.append({'lg': code, 'd': d.isoformat(), 't': tm, 'h': h, 'a': a, 'l1': None, 'l2': None, 'eg': round(L, 2),
                   'p': pt, 'rw': rw, 'mk': None, 'hp': {}, 'lo': 0, 'fh': form(code, h), 'fa': form(code, a),
                   'sh': side(code, h, 'h'), 'sa': side(code, a, 'a'), 'mm': h2h(code, h, a), 'wh': wdl(code, h), 'wa': wdl(code, a),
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

    # 1б) дополнителни лиги: распоред за неколку дена напред
    cmap = {v[0]: k for k, v in NL.items()}
    for r in rows2(get('new_league_fixtures.csv')):
        code = cmap.get(r.get('Country'))
        if code not in MN:
            continue
        try:
            d = date(r['Date'])
        except Exception:
            continue
        d, tm = shift(d, (r.get('Time') or '').strip(), 1)
        o = {k: num(r.get(c)) for k, c in (('h', 'AvgH'), ('d', 'AvgD'), ('a', 'AvgA'))}
        addn(code, d, tm, r['Home'], r['Away'], o)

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
    fx.sort(key=lambda x: (x['d'], x['t'], -x['p'].get('a', x['p']['c'])))

    # тимови: колку често паѓа типот во нивните последни 20 утакмици (дома и гости)
    tms = []
    for code, G in games.items():
        if code not in M and code not in MN:
            continue
        nh = code in MN
        teams = {g[1] for g in G if g[7] == 1.0} | {g[2] for g in G if g[7] == 1.0}
        for t in teams:
            L = [g for g in reversed(G) if t in (g[1], g[2])][:20]
            if len(L) < 8:
                continue
            hm = [g for g in L if g[1] == t][:10]
            aw = [g for g in L if g[2] == t][:10]
            sz = [g for g in G if g[7] == 1.0 and t in (g[1], g[2])]
            x = {}
            for ty in (NH if nh else TY):
                hs = [hit(ty, g) for g in L]
                x[ty] = [sum(hs), ''.join(map(str, hs)), sum(hit(ty, g) for g in hm), sum(hit(ty, g) for g in aw), sum(hit(ty, g) for g in sz)]
            tms.append({'lg': code, 't': t, 'n': len(L), 'hn': len(hm), 'an': len(aw), 'sn': len(sz), 'x': x,
                        'g1': None if nh else round(sum(g[5] + g[6] for g in L) / len(L), 2),
                        'g2': None if nh else round(sum(g[3] + g[4] - g[5] - g[6] for g in L) / len(L), 2),
                        'gt': round(sum(g[3] + g[4] for g in L) / len(L), 2)})
    tms.sort(key=lambda x: (-x['x']['c'][0] / x['n'], x['t']))

    # серии: колку утакмици по ред (од последната наназад) важи нешто за тимот
    SRK = {'W': (4, lambda f, a: f > a), 'N': (7, lambda f, a: f >= a), 'L': (4, lambda f, a: f < a), 'B': (6, lambda f, a: f <= a),
           'c': (7, lambda f, a: f + a >= 2), 'd': (5, lambda f, a: f + a >= 3), 'y': (5, lambda f, a: f >= 1 and a >= 1),
           'U': (5, lambda f, a: f + a <= 2), 'k': (3, lambda f, a: a == 0), 's': (9, lambda f, a: f >= 1), 'z': (3, lambda f, a: f == 0)}
    srs = []
    for code, G in games.items():
        if code not in M and code not in MN:
            continue
        for t in {g[1] for g in G if g[7] == 1.0} | {g[2] for g in G if g[7] == 1.0}:
            L = [(g[3], g[4]) if g[1] == t else (g[4], g[3]) for g in reversed(G) if t in (g[1], g[2])][:30]
            for k, (mn, f) in SRK.items():
                n = 0
                while n < len(L) and f(*L[n]):
                    n += 1
                if n >= mn:
                    srs.append([code, t, k, n])
    srs.sort(key=lambda x: -x[3])

    since = today - dt.timedelta(days=21)
    res = []
    for code, G in games.items():
        for d, h, a, hg, ag, hh, ha, w in G:
            if d >= since:
                rr = {'lg': code, 'd': d.isoformat(), 'h': h, 'a': a, 'g': [hg, ag], 'ht': [hh, ha]}
                cp = clp(CL.get((code, d, h, a)) or {})
                if cp:
                    rr['cl'] = cp
                res.append(rr)
    res.sort(key=lambda x: x['d'], reverse=True)

    if not fx and not res:
        print('Нема податоци – не го менувам фајлот')
        return
    # дневник: шансите за 2+ и 3+ пред утакмицата, па резултатот (за проверка дали апликацијата погодува)
    try:
        LJ = json.load(open(LOG, encoding='utf-8'))
    except Exception:
        LJ = {'e': []}
    E = {(e[0], e[1], e[2], e[3]): e for e in LJ.get('e', [])}
    for x in fx:
        dd = dt.date.fromisoformat(x['d'])
        if dd <= today + dt.timedelta(days=1):
            k = (x['d'], x['lg'], x['h'], x['a'])
            e = E.get(k)
            ex = {'p': {t: x['p'][t] for t in ('a', 'b', 'f', 'g', '1', '2', 'y', 'w', 'u', 'v') if t in x['p']}, 'r': {t: x['rw'][t] for t in ('f', 'g') if t in x['rw']}, 'ht': None}
            if e is None:
                E[k] = [x['d'], x['lg'], x['h'], x['a'], x['p']['c'], x['p']['d'], None, None, x['p']['e'], [x['rw'][t] for t in NLT], ex]
            elif e[6] is None:
                e[4], e[5] = x['p']['c'], x['p']['d']  # последна проценка пред почеток
                e[8:] = [x['p']['e'], [x['rw'][t] for t in NLT], ex]  # rw = шанса без учењето (за учење); ex = a, b, f, g + полувреме
    for k, e in list(E.items()):
        dd = dt.date.fromisoformat(e[0])
        if e[6] is None:
            for g in games.get(e[1], []):
                if g[1] == e[2] and g[2] == e[3] and abs((g[0] - dd).days) <= 3:
                    e[6], e[7] = g[3], g[4]
                    if len(e) > 10 and e[10] and g[5] is not None:
                        e[10]['ht'] = [g[5], g[6]]
                    break
        if (today - dd).days > 150 or (e[6] is None and (today - dd).days > 7):
            del E[k]
    LJ = {'at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'e': sorted(E.values(), key=lambda e: (e[0], e[1], e[2]))}
    with open(LOG, 'w', encoding='utf-8') as f:
        json.dump(LJ, f, ensure_ascii=False, separators=(',', ':'))
    print('дневник', len(LJ['e']), 'решени', sum(1 for e in LJ['e'] if e[6] is not None))

    test(fx, games, lgo, today)
    J = {'at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'sz': cur, 'lg': lgo, 'fx': fx, 'tm': tms, 'res': res, 'tb': TB, 'sr': srs,
         'ad': {t: {'n': a['n'], 'g': a['g']} for t, a in AD.items()}}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(J, f, ensure_ascii=False, separators=(',', ':'))
    print('утакмици', len(fx), 'резултати', len(res))


MINP = {'c': 0.75, 'd': 0.55, 'e': 0.68, 'f': 0.8, 'g': 0.65}


def build(pool, kind, tg, mx):
    """Ливче до целниот коефициент tg. Сигурен: најголема шанса; другите: најдобра вредност (шанса × коеф.). Исто како во fudbal.html."""
    C = []
    for x in pool:
        op = [(x['p'][k], x['q'][k], k) for k in BT if x['p'].get(k) is not None and x['p'][k] >= MINP[k] and x['q'].get(k)]
        if op:
            p, o, k = max(op, key=(lambda y: y[0]) if kind == 's' else (lambda y: y[0] * y[1]))
            C.append((p if kind == 's' else p * o, p, x, k, o))
    C.sort(key=lambda y: -y[0])
    out, o = [], 1.0
    for _, p, x, k, q in C:
        if o >= tg or len(out) >= mx:
            break
        out.append((x, k))
        o *= q
    return out if len(out) >= 2 and o >= 0.75 * tg else []


def test(fx, games, lgo, today):
    """Тест-каса: роботот секој ден сам ги „уплаќа“ трите паметни ливчиња со виртуелни пари и ги проверува."""
    try:
        TJ = json.load(open(TST, encoding='utf-8'))
    except Exception:
        TJ = {'b0': 10000, 't': []}
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo('Europe/Skopje'))
    except Exception:
        now = dt.datetime.utcnow() + dt.timedelta(hours=1)
    if os.environ.get('FD_NOW'):  # само за тест
        now = dt.datetime.fromisoformat(os.environ['FD_NOW'])
    td, hm = now.date().isoformat(), (now + dt.timedelta(minutes=15)).strftime('%H:%M')
    # 1) проверка на отворените ливчиња
    for T in TJ['t']:
        if T['r'] is not None:
            continue
        dd = dt.date.fromisoformat(T['d'])
        for m in T['m']:
            if m[6] is not None:
                continue
            for g in games.get(m[0], []):
                if g[1] == m[1] and g[2] == m[2] and abs((g[0] - dd).days) <= 3:
                    m[6], m[7] = hit(m[3], g), [g[3], g[4]]
                    break
            else:
                if (today - dd).days > 7:
                    m[6] = -1  # не се одиграла: се брои коеф. 1
        rs = [m[6] for m in T['m']]
        if 0 in rs:
            T['r'], T['w'] = 0, 0
        elif None not in rs:
            o = 1.0
            for m in T['m']:
                if m[6] == 1:
                    o *= m[5]
            T['r'], T['w'] = 1, round(T['s'] * o)
    # проценет коефициент на обложувалница по утакмица и тип (и за апликацијата: fx.q)
    def odds(x, t):  # за 3+ вистинскиот европски просек, инаку проценка со маржа
        if t == 'd' and x['o'].get('o'):
            return round(x['o']['o'], 2)
        q = TM[t](x['mk'] * 0.45, x['mk'] * 0.55) if x.get('mk') else (x['p'][t] + lgo[x['lg']]['x'][t]['r']) / 2
        return round(max(1.03, 0.94 / q), 2)
    for x in fx:
        x['q'] = {k: odds(x, k) for k in BT if x['p'].get(k) is not None}
    # 2) нови ливчиња (еднаш на ден): утакмици денес (што не почнале) + следните 2 дена, додаваат додека не стигнат до целниот коефициент
    if not any(T['d'] == td for T in TJ['t']):
        bank = TJ['b0'] + sum(T['w'] - T['s'] for T in TJ['t'] if T['r'] is not None) - sum(T['s'] for T in TJ['t'] if T['r'] is None)
        ds = {(now.date() + dt.timedelta(days=i)).isoformat() for i in (1, 2)}
        usd = {(m[0], m[1], m[2]) for T in TJ['t'] for m in T['m']}  # да не се повторува иста утакмица
        pool = [x for x in fx if (x['d'] in ds or (x['d'] == td and (not x['t'] or x['t'] >= hm))) and (x['lg'], x['h'], x['a']) not in usd]
        for kind, f, tg, mx in (('s', 0.03, 2.0, 8), ('p', 0.02, 4.0, 12), ('g', 0.01, 10.0, 16)):
            L = build(pool, kind, tg, mx)
            st = max(10, round(bank * f))
            if not L or st > bank:
                continue
            m = [[x['lg'], x['h'], x['a'], k, x['p'][k], x['q'][k], None, None, x['t']] for x, k in L]
            o, p = 1.0, 1.0
            for q in m:
                o, p = o * q[5], p * q[4]
            TJ['t'].append({'d': td, 'k': kind, 'm': m, 's': st, 'o': round(o, 2), 'p': round(p, 3), 'r': None, 'w': None})
            bank -= st
    TJ['t'] = [T for T in TJ['t'] if (today - dt.date.fromisoformat(T['d'])).days <= 180]
    TJ['at'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    with open(TST, 'w', encoding='utf-8') as f:
        json.dump(TJ, f, ensure_ascii=False, separators=(',', ':'))
    print('тест-каса', len(TJ['t']), 'ливчиња')


if __name__ == '__main__':
    main()
