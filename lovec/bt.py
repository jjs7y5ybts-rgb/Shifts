#!/usr/bin/env python3
"""Проверка наназад (backtest) на правилата од Трејдинг модел (Курс 4 и Курс 5).

Податоци: 5-минутни свеќи од официјалниот јавен Binance API (BTCUSDT, ETHUSDT).
MNQ/MES немаат бесплатен извор; ако во lovec/bt-data/ има CSV (time,open,high,low,close),
се користи и тоа. Сите времиња се гледаат во Њујорк (ET), како NQ сесијата.
Резултат: lovec/bt.json (за апликацијата) и lovec/bt.md (кратко резиме).
"""
import json, os, sys, time, math, random, csv, glob, gzip, urllib.request
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
DAYS = int(os.environ.get('BT_DAYS', '365'))
COST = 0.0002          # трошок по трејд (провизија + лизгање) како дел од цената
COSTPTS = {'MNQ': 1.25, 'MES': 0.5}   # фјучерси: ~$2,5 по договор (провизија + 1 тик лизгање) во поени
HOSTS = ['https://data-api.binance.vision', 'https://api.binance.us']
OUT = os.path.dirname(os.path.abspath(__file__))


# ---------------- податоци ----------------
def fetch(sym, days):
    end = int(time.time() // 300 * 300 * 1000)
    start = end - days * 86400_000
    bars, t = [], start
    host = None
    while t < end:
        data = None
        for h in ([host] if host else HOSTS):
            url = f'{h}/api/v3/klines?symbol={sym}&interval=5m&limit=1000&startTime={t}'
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'shifts-bt'}), timeout=30) as r:
                    data = json.load(r)
                host = h
                break
            except Exception as e:
                print('  ', h, e, file=sys.stderr)
        if not data:
            break
        for k in data:
            bars.append((int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4])))
        t = int(data[-1][0]) + 300_000
        if len(data) < 1000:
            break
        time.sleep(0.15)
    return bars


def load_csv(path):
    bars = []
    op = gzip.open if path.endswith('.gz') else open
    with op(path, 'rt', newline='') as f:
        rd = csv.reader(f)
        head = next(rd)
        hl = [x.strip().lower() for x in head]
        ix = {k: next(i for i, x in enumerate(hl) if x.startswith(k)) for k in ('time', 'open', 'high', 'low', 'close')}
        for row in rd:
            ts = row[ix['time']].strip()
            if ts.isdigit():
                v = int(ts); v = v * 1000 if v < 10**12 else v
            else:
                d = datetime.fromisoformat(ts.replace('Z', '+00:00'))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
                v = int(d.timestamp() * 1000)
            bars.append((v, float(row[ix['open']]), float(row[ix['high']]), float(row[ix['low']]), float(row[ix['close']])))
    bars.sort()
    # во 5-минутни, ако се 1-минутни
    if len(bars) > 2 and bars[1][0] - bars[0][0] < 300_000:
        out, cur = [], None
        for b in bars:
            k = b[0] // 300_000 * 300_000
            if cur and cur[0] == k:
                cur = (k, cur[1], max(cur[2], b[2]), min(cur[3], b[3]), b[4])
            else:
                if cur: out.append(cur)
                cur = (k, b[1], b[2], b[3], b[4])
        if cur: out.append(cur)
        bars = out
    return bars


def fake(days, seed=1):
    random.seed(seed)
    t = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    p, bars = 100.0, []
    for i in range(days * 288):
        o = p
        mv = random.gauss(0, 0.0015) * p
        c = o + mv
        h = max(o, c) + abs(random.gauss(0, 0.0008)) * p
        l = min(o, c) - abs(random.gauss(0, 0.0008)) * p
        bars.append((t + i * 300_000, o, h, l, c)); p = c
    return bars


# ---------------- подготовка ----------------
class M:
    """Еден пазар со сите пресметки."""
    def __init__(self, name, bars):
        self.name = name
        self.t = [b[0] for b in bars]; self.o = [b[1] for b in bars]; self.h = [b[2] for b in bars]
        self.l = [b[3] for b in bars]; self.c = [b[4] for b in bars]
        n = self.n = len(bars)
        dts = [datetime.fromtimestamp(x / 1000, ET) for x in self.t]
        self.day = [d.date() for d in dts]
        self.mod = [d.hour * 60 + d.minute for d in dts]          # минута во денот (ET)
        self.hr = [d.hour for d in dts]
        self.e6 = ema(self.c, 6); self.e18 = ema(self.c, 18)
        # 1h EMA од завршени часови
        hk = [x // 3600_000 for x in self.t]
        hc, hidx = [], []
        for i in range(n):
            if i == n - 1 or hk[i + 1] != hk[i]:
                hc.append(self.c[i]); hidx.append(i)
        h6, h18 = ema(hc, 6), ema(hc, 18)
        self.h6 = [None] * n; self.h18 = [None] * n
        j = -1
        for i in range(n):
            while j + 1 < len(hidx) and hidx[j + 1] < i:
                j += 1
            if j >= 18:
                self.h6[i], self.h18[i] = h6[j], h18[j]
        # дневна EMA18 од завршени денови (ET)
        dc, didx = [], []
        for i in range(n):
            if i == n - 1 or self.day[i + 1] != self.day[i]:
                dc.append(self.c[i]); didx.append(i)
        d18 = ema(dc, 18)
        self.d18 = [None] * n; self.dprev = [None] * n
        j = -1
        for i in range(n):
            while j + 1 < len(didx) and didx[j + 1] < i:
                j += 1
            if j >= 18:
                self.d18[i] = d18[j]; self.dprev[i] = dc[j]
        # фрактали (2 лево, 2 десно) – потврдени 2 свеќи подоцна
        self.fh = [False] * n; self.fl = [False] * n
        for i in range(2, n - 2):
            if self.h[i] > max(self.h[i - 1], self.h[i - 2]) and self.h[i] >= max(self.h[i + 1], self.h[i + 2]):
                self.fh[i] = True
            if self.l[i] < min(self.l[i - 1], self.l[i - 2]) and self.l[i] <= min(self.l[i + 1], self.l[i + 2]):
                self.fl[i] = True
        self.levels()

    def levels(self):
        """Клучни нивоа за секој ден: претходен ден, Азија (20–24 ET), Лондон (02–05 ET)."""
        n = self.n
        by = {}
        for i in range(n):
            by.setdefault(self.day[i], []).append(i)
        days = sorted(by)
        self.kl = {}
        prev = None
        for d in days:
            idx = by[d]
            lv = {}
            if prev:
                pi = by[prev]
                lv['PD'] = (max(self.h[i] for i in pi), min(self.l[i] for i in pi))
                asia = [i for i in pi if self.mod[i] >= 20 * 60]
                if asia:
                    lv['AS'] = (max(self.h[i] for i in asia), min(self.l[i] for i in asia))
            lon = [i for i in idx if 2 * 60 <= self.mod[i] < 5 * 60]
            if lon:
                lv['LO'] = (max(self.h[i] for i in lon), min(self.l[i] for i in lon))
            self.kl[d] = lv
            prev = d


def ema(a, n):
    k, out, e = 2 / (n + 1), [], None
    for x in a:
        e = x if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


# ---------------- трејд ----------------
def run_trade(m, i, side, entry, stop, tgt, last):
    """Оди напред од свеќа i+1. Ако во иста свеќа се допрени и стоп и цел – стоп (претпазливо)."""
    risk = abs(entry - stop)
    for j in range(i + 1, min(last + 1, m.n)):
        hi, lo = m.h[j], m.l[j]
        if side > 0:
            if lo <= stop: return -1.0, j
            if hi >= tgt: return (tgt - entry) / risk, j
        else:
            if hi >= stop: return -1.0, j
            if lo <= tgt: return (entry - tgt) / risk, j
    j = min(last, m.n - 1)
    return side * (m.c[j] - entry) / risk, j


def day_end(m, i):
    j = i
    while j + 1 < m.n and m.day[j + 1] == m.day[i] and m.mod[j + 1] < 16 * 60:
        j += 1
    return j


def ok_risk(entry, stop):
    r = abs(entry - stop) / entry
    return 0.0005 <= r <= 0.015


def window(m, i, cfg):
    a = cfg.get('from', 9 * 60 + 30); b = cfg.get('to', 15 * 60 + 30)
    return a <= m.mod[i] < b


def bias(m, i, cfg):
    """+1 само купување, -1 само продажба, 0 и двете."""
    t = cfg.get('trend')
    if not t: return 0
    if m.h6[i] is None: return None
    b = 1 if m.h6[i] > m.h18[i] else -1
    if t == 'h1d':
        if m.d18[i] is None: return None
        d = 1 if m.dprev[i] > m.d18[i] else -1
        if d != b: return None
    return b


def stats(trades):
    if not trades: return {'n': 0}
    rs = [t['r'] for t in trades]
    w = [r for r in rs if r > 0]; ls = [r for r in rs if r <= 0]
    eq = dd = pk = 0.0
    for r in rs:
        eq += r; pk = max(pk, eq); dd = min(dd, eq - pk)
    half = len(rs) // 2
    mu = sum(rs) / len(rs); se = (sum((r - mu) ** 2 for r in rs) / max(1, len(rs) - 1)) ** .5 / len(rs) ** .5
    return {'n': len(rs), 'se': round(se, 3), 'win': round(len(w) / len(rs) * 100, 1), 'avg': round(sum(rs) / len(rs), 3),
            'tot': round(sum(rs), 1), 'pf': round(sum(w) / -sum(ls), 2) if ls and sum(ls) < 0 else None,
            'dd': round(dd, 1), 'h1': round(sum(rs[:half]) / max(1, half), 3),
            'h2': round(sum(rs[half:]) / max(1, len(rs) - half), 3)}


def finish(m, trades_raw):
    out = []
    for t in trades_raw:
        cp = COSTPTS.get(m.name)
        r = t['r'] - (cp if cp else COST * t['e']) / t['risk']
        out.append(dict(t, r=round(r, 3)))
    return out


# ---------------- стратегии ----------------
def s5(m, cfg):
    """Курс 5: тренд (EMA) → зона (FVG или 5m EMA18) → BOS (затворање над последниот врв по допирот)."""
    R = cfg.get('R', 2); zone = cfg.get('zone', 'fvg'); trades = []
    fvgs = []           # [страна, дно, врв, формирана_i]
    arm = None          # {side, i0, ext, bot, top}
    busy = -1; perday = {}
    for i in range(3, m.n - 1):
        # нови FVG
        if m.l[i] > m.h[i - 2]: fvgs.append([1, m.h[i - 2], m.l[i], i])
        if m.h[i] < m.l[i - 2]: fvgs.append([-1, m.h[i], m.l[i - 2], i])
        fvgs = [f for f in fvgs if i - f[3] <= 48 and not (f[0] > 0 and m.c[i] < f[1]) and not (f[0] < 0 and m.c[i] > f[2])]
        if i <= busy: continue
        b = bias(m, i, cfg)
        if b is None: arm = None; continue
        if arm:
            s = arm['side']
            if (s > 0 and m.c[i] < arm['bot']) or (s < 0 and m.c[i] > arm['top']) or i - arm['i0'] > 24:
                arm = None
            else:
                arm['ext'] = min(arm['ext'], m.l[i]) if s > 0 else max(arm['ext'], m.h[i])
                # последен потврден врв по допирот
                lvl = None
                for k in range(i - 2, arm['i0'] - 1, -1):
                    if s > 0 and m.fh[k]: lvl = m.h[k]; break
                    if s < 0 and m.fl[k]: lvl = m.l[k]; break
                if lvl is not None and window(m, i, cfg) and ((s > 0 and m.c[i] > lvl) or (s < 0 and m.c[i] < lvl)):
                    e, st = m.c[i], arm['ext']
                    if ok_risk(e, st) and perday.get(m.day[i], 0) < 3:
                        last = day_end(m, i)
                        r, j = run_trade(m, i, s, e, st, e + s * R * abs(e - st), last)
                        trades.append({'i': i, 's': s, 'e': e, 'risk': abs(e - st), 'r': r, 'h': m.hr[i]})
                        perday[m.day[i]] = perday.get(m.day[i], 0) + 1; busy = j
                    arm = None
                continue
        if not window(m, i, cfg): continue
        for s in (1, -1):
            if b and s != b: continue
            if zone == 'fvg':
                z = [f for f in fvgs if f[0] == s and f[3] < i - 1 and ((s > 0 and m.l[i] <= f[2]) or (s < 0 and m.h[i] >= f[1]))]
                if z:
                    f = z[-1]; arm = {'side': s, 'i0': i, 'ext': m.l[i] if s > 0 else m.h[i], 'bot': f[1], 'top': f[2]}; break
            elif zone == 'ema':
                if (s > 0 and m.l[i] <= m.e18[i] and m.c[i - 1] > m.e18[i - 1]) or (s < 0 and m.h[i] >= m.e18[i] and m.c[i - 1] < m.e18[i - 1]):
                    pad = m.e18[i] * 0.004
                    arm = {'side': s, 'i0': i, 'ext': m.l[i] if s > 0 else m.h[i], 'bot': m.e18[i] - pad, 'top': m.e18[i] + pad}; break
            else:  # без зона: секое ново дно
                if (s > 0 and m.fl[i - 2]) or (s < 0 and m.fh[i - 2]):
                    arm = {'side': s, 'i0': i - 2, 'ext': m.l[i - 2] if s > 0 else m.h[i - 2], 'bot': -1e18, 'top': 1e18}; break
    return finish(m, trades)


def s4(m, cfg, other=None):
    """Курс 4: sweep на клучно ниво (тело назад) → CISD → влез, стоп зад sweep, цел R или спротивна ликвидност."""
    R = cfg.get('R', 2); keys = cfg.get('keys', ('PD', 'AS', 'LO')); conf = cfg.get('conf', 'cisd')
    smt = cfg.get('smt'); trades = []; busy = -1; perday = {}
    oi = {t: k for k, t in enumerate(other.t)} if (other and smt) else None
    used = set()
    for i in range(30, m.n - 1):
        if i <= busy or not window(m, i, cfg): continue
        if perday.get(m.day[i], 0) >= 3: continue
        b = bias(m, i, cfg)
        if b is None: continue
        lv = m.kl.get(m.day[i], {})
        for s in (1, -1):
            if b and s != b: continue
            for key in keys:
                if key not in lv or (m.day[i], key, s) in used: continue
                level = lv[key][1] if s > 0 else lv[key][0]
                # sweep: во последните 6 свеќи фитил преку нивото, а сегашната затвора назад
                seg = range(max(0, i - 6), i + 1)
                if s > 0:
                    lows = [k for k in seg if m.l[k] < level]
                    if not lows or m.c[i] <= level: continue
                    k0 = min(lows, key=lambda k: m.l[k]); ext = m.l[k0]
                else:
                    highs = [k for k in seg if m.h[k] > level]
                    if not highs or m.c[i] >= level: continue
                    k0 = max(highs, key=lambda k: m.h[k]); ext = m.h[k0]
                if m.mod[k0] < 9 * 60 + 30: continue
                if smt and oi is not None:
                    # другиот пазар НЕ смее да го земе своето исто ниво
                    olv = other.kl.get(m.day[i], {}).get(key)
                    if not olv: continue
                    ks = [oi.get(m.t[k]) for k in seg if oi.get(m.t[k]) is not None]
                    if not ks: continue
                    took = any(other.l[k] < olv[1] for k in ks) if s > 0 else any(other.h[k] > olv[0] for k in ks)
                    if took: continue
                if conf == 'cisd':
                    # серија спротивни свеќи што го направи sweep-от: CISD = отворањето на првата
                    opp = (lambda k: m.c[k] < m.o[k]) if s > 0 else (lambda k: m.c[k] > m.o[k])
                    a = k0 if opp(k0) else k0 - 1
                    if a < 0 or not opp(a): continue
                    while a - 1 >= 0 and opp(a - 1):
                        a -= 1
                    lvl = m.o[a]
                    if not ((s > 0 and m.c[i] > lvl) or (s < 0 and m.c[i] < lvl)): continue
                e, st = m.c[i], ext
                if not ok_risk(e, st): continue
                tgt = e + s * R * abs(e - st)
                if cfg.get('tgt') == 'liq':
                    opp = [v[0] for v in lv.values()] if s > 0 else [v[1] for v in lv.values()]
                    opp = [x for x in opp if (s > 0 and x > e) or (s < 0 and x < e)]
                    if not opp: continue
                    tgt = min(opp) if s > 0 else max(opp)
                    if abs(tgt - e) < abs(e - st): continue
                last = day_end(m, i)
                r, j = run_trade(m, i, s, e, st, tgt, last)
                trades.append({'i': i, 's': s, 'e': e, 'risk': abs(e - st), 'r': r, 'h': m.hr[i]})
                used.add((m.day[i], key, s)); perday[m.day[i]] = perday.get(m.day[i], 0) + 1; busy = j
                break
            if i <= busy: break
    return finish(m, trades)


def ema_cross(m, cfg):
    R = cfg.get('R', 2); trades = []; busy = -1; perday = {}
    for i in range(20, m.n - 1):
        if i <= busy or not window(m, i, cfg) or perday.get(m.day[i], 0) >= 3: continue
        up = m.e6[i] > m.e18[i] and m.e6[i - 1] <= m.e18[i - 1]
        dn = m.e6[i] < m.e18[i] and m.e6[i - 1] >= m.e18[i - 1]
        if not (up or dn): continue
        s = 1 if up else -1
        b = bias(m, i, cfg)
        if b is None or (b and b != s): continue
        st = min(m.l[i - 10:i + 1]) if s > 0 else max(m.h[i - 10:i + 1])
        e = m.c[i]
        if not ok_risk(e, st): continue
        r, j = run_trade(m, i, s, e, st, e + s * R * abs(e - st), day_end(m, i))
        trades.append({'i': i, 's': s, 'e': e, 'risk': abs(e - st), 'r': r, 'h': m.hr[i]})
        perday[m.day[i]] = perday.get(m.day[i], 0) + 1; busy = j
    return finish(m, trades)


def rnd(m, cfg, seed=7):
    random.seed(seed); R = cfg.get('R', 2); trades = []; busy = -1; perday = {}
    for i in range(20, m.n - 1):
        if i <= busy or not window(m, i, cfg) or perday.get(m.day[i], 0) >= 3: continue
        if random.random() > 0.02: continue
        s = random.choice((1, -1))
        st = min(m.l[i - 10:i + 1]) if s > 0 else max(m.h[i - 10:i + 1])
        e = m.c[i]
        if not ok_risk(e, st): continue
        r, j = run_trade(m, i, s, e, st, e + s * R * abs(e - st), day_end(m, i))
        trades.append({'i': i, 's': s, 'e': e, 'risk': abs(e - st), 'r': r, 'h': m.hr[i]})
        perday[m.day[i]] = perday.get(m.day[i], 0) + 1; busy = j
    return finish(m, trades)


# ---------------- тестови ----------------
def tests(m, other):
    T = []
    def add(g, name, fn, **cfg):
        tr = fn(m, cfg) if fn is not s4 else s4(m, cfg, other)
        st = stats(tr)
        byh = {}
        for t in tr: byh.setdefault(t['h'], []).append(t['r'])
        st['hrs'] = {str(h): [len(v), round(sum(v) / len(v), 3)] for h, v in sorted(byh.items())}
        T.append({'g': g, 'name': name, **st})
    add('Контрола', 'Случаен влез (2R)', rnd)
    add('Контрола', 'Само BOS, без зона и тренд', s5, zone='none')
    add('Индикатор', 'EMA 6/18 кросовер (5м)', ema_cross)
    add('Индикатор', 'EMA кросовер + 1ч тренд', ema_cross, trend='h1')
    add('Курс 5', 'BOS + 1ч тренд (без зона)', s5, zone='none', trend='h1')
    add('Курс 5', 'FVG + BOS (без тренд)', s5, zone='fvg')
    add('Курс 5', 'FVG + BOS + 1ч тренд', s5, zone='fvg', trend='h1')
    add('Курс 5', 'FVG + BOS + 1ч + дневна EMA', s5, zone='fvg', trend='h1d')
    add('Курс 5', '5м EMA18 + BOS + 1ч тренд', s5, zone='ema', trend='h1')
    add('Курс 5', 'FVG + BOS + 1ч, без 9:30–9:45', s5, zone='fvg', trend='h1', **{'from': 9 * 60 + 45})
    add('Курс 5', 'FVG + BOS + 1ч, цел 1R', s5, zone='fvg', trend='h1', R=1)
    add('Курс 5', 'FVG + BOS + 1ч, цел 3R', s5, zone='fvg', trend='h1', R=3)
    add('Курс 4', 'Sweep + тело назад (без CISD)', s4, conf='none')
    add('Курс 4', 'Sweep + CISD', s4)
    add('Курс 4', 'Sweep + CISD + 1ч тренд', s4, trend='h1')
    add('Курс 4', 'Sweep + CISD + SMT', s4, smt=True)
    add('Курс 4', 'Sweep + CISD, цел = ликвидност', s4, tgt='liq')
    add('Курс 4', 'Sweep + CISD, само 9:30–12:00', s4, to=12 * 60)
    add('Курс 4', 'Sweep претходен ден (PDH/PDL)', s4, keys=('PD',))
    add('Курс 4', 'Sweep Азија', s4, keys=('AS',))
    add('Курс 4', 'Sweep Лондон', s4, keys=('LO',))
    return T


def main():
    mk = {}
    if os.environ.get('BT_FAKE'):
        mk = {'FAKE1': fake(DAYS, 1), 'FAKE2': fake(DAYS, 2)}
    else:
        for sym in (() if os.environ.get('BT_LOCAL') else ('BTCUSDT', 'ETHUSDT')):
            print('симнувам', sym); b = fetch(sym, DAYS); print('  свеќи', len(b))
            if len(b) > 5000: mk[sym] = b
        for p in sorted(glob.glob(os.path.join(os.environ.get('BT_DIR', os.path.join(OUT, 'bt-data')), '*.csv*'))):
            try:
                b = load_csv(p); print('csv', p, len(b))
                if len(b) > 2000: mk[os.path.basename(p).split('_')[0].split('.')[0].upper()] = b
            except Exception as e:
                print('csv грешка', p, e, file=sys.stderr)
    if not mk:
        print('нема податоци'); sys.exit(1)
    ms = {k: M(k, v) for k, v in mk.items()}
    pair = {'BTCUSDT': 'ETHUSDT', 'ETHUSDT': 'BTCUSDT', 'FAKE1': 'FAKE2', 'FAKE2': 'FAKE1', 'MNQ': 'MES', 'MES': 'MNQ'}
    res = {'when': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'), 'days': DAYS, 'cost': COST, 'mk': {}}
    md = ['# Проверка наназад', '', f'Денови: {DAYS}. Трошок: крипто {COST*100:.2f}% од цената, MNQ 1,25 и MES 0,5 поени по трејд. R = ризик (до стопот).', '']
    for k, m in ms.items():
        o = ms.get(pair.get(k, ''))
        T = tests(m, o)
        res['mk'][k] = {'from': datetime.fromtimestamp(m.t[0] / 1000, ET).strftime('%Y-%m-%d'),
                        'to': datetime.fromtimestamp(m.t[-1] / 1000, ET).strftime('%Y-%m-%d'), 'bars': m.n, 't': T}
        md += [f'## {k} ({res["mk"][k]["from"]} – {res["mk"][k]["to"]})', '',
               '| група | правило | трејдови | добиени % | просек R (± шум) | вкупно R | PF | макс пад R | 1-ва пол. | 2-ра пол. |',
               '|---|---|---|---|---|---|---|---|---|---|']
        for t in T:
            if not t['n']:
                md.append(f"| {t['g']} | {t['name']} | 0 |  |  |  |  |  |  |  |"); continue
            md.append(f"| {t['g']} | {t['name']} | {t['n']} | {t['win']} | {t['avg']} ± {t['se']} | {t['tot']} | {t['pf']} | {t['dd']} | {t['h1']} | {t['h2']} |")
        md.append('')
    tag = os.environ.get('BT_TAG', '')
    with open(os.path.join(OUT, f'bt{tag}.json'), 'w') as f: json.dump(res, f, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(OUT, f'bt{tag}.md'), 'w') as f: f.write('\n'.join(md))
    print('\n'.join(md))


if __name__ == '__main__':
    main()
