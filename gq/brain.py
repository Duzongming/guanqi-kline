"""电脑PK 的高手：看眼前这根和以前的K线，估计之后一天、五天大概涨多少，再决定拿不拿。
模型是两组小决策树（brain.json），用一千多只股票的历史日线训练。一份只学过 2014 年以前，用来打 2014 年以后的行情，另一份反过来，
所以它打的那段行情自己从没见过；用到的东西（K线、量、换手、涨跌停价、叠加的大盘）真人在图上也都看得到。"""
import json, math, os

CUT = 20140101
_m = [None]
NAN = float('nan')


def _model():
    if _m[0] is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brain.json'), encoding='utf-8') as f:
            _m[0] = json.load(f)
    return _m[0]


def feats(rows, a, z):
    """rows[a..z] 每根的特征，每根只用它自己和以前的。"""
    n = z + 1
    o, h, l, c = ([math.log(max(r['p'][k], 1e-6)) for r in rows[:n]] for k in range(4))
    C = [r['p'][3] for r in rows[:n]]
    v = [max(r['v'], 1) for r in rows[:n]]
    H, L = [r['p'][1] for r in rows[:n]], [r['p'][2] for r in rows[:n]]
    ix = [math.log(r['i']) if r.get('i') else NAN for r in rows[:n]]
    d = [0.0] + [c[k] - c[k - 1] for k in range(1, n)]
    di = [0.0] + [ix[k] - ix[k - 1] for k in range(1, n)]
    up = [bool(r['l']) and r['p'][3] >= r['l'][0] * (1 - 1e-4) for r in rows[:n]]
    dn = [bool(r['l']) and r['p'][3] <= r['l'][1] * (1 + 1e-4) for r in rows[:n]]

    def mean(s, x, k):
        return sum(s[x - k + 1:x + 1]) / k if x >= k - 1 else NAN

    def std(s, x, k):
        if x < k - 1:
            return NAN
        w = s[x - k + 1:x + 1]
        m = sum(w) / k
        return math.sqrt(max(0, sum((y - m) ** 2 for y in w) / k))

    def lag(s, x, k):
        return s[x] - s[x - k] if x >= k else NAN
    lg = lambda y: math.log(y) if y > 0 else NAN
    v20 = [mean(v, x, 20) for x in range(n)]
    pv = [d[x] * lg(v[x] / v20[x]) if x >= 19 else NAN for x in range(n)]
    out = []
    for x in range(a, n):
        F = [lag(c, x, k) for k in (1, 2, 3, 5, 10, 20, 60, 120)]
        p = c[x - 1] if x else o[0]
        F += [(C[x] - L[x]) / (H[x] - L[x]) if H[x] - L[x] > 1e-6 * C[x] else .5, o[x] - p, c[x] - o[x], h[x] - max(o[x], c[x]), min(o[x], c[x]) - l[x], h[x] - l[x]]
        m = {k: mean(C, x, k) for k in (5, 10, 20, 60, 120)}
        F += [lg(C[x] / m[k]) for k in m] + [lg(m[5] / m[20]), lg(m[20] / m[60])]
        for k in (10, 20, 60, 250):
            if x >= k - 1:
                t, b = max(H[x - k + 1:x + 1]), min(L[x - k + 1:x + 1])
                F.append((C[x] - b) / max(t - b, 1e-9))
                if k in (20, 250):
                    F.append(lg(C[x] / t))
            else:
                F += [NAN] * (2 if k in (20, 250) else 1)
        w = {5: mean(v, x, 5), 20: v20[x], 60: mean(v, x, 60)}
        F += [lg(v[x] / w[5]), lg(v[x] / w[20]), lg(w[5] / w[20]), lg(w[20] / w[60]), std(d, x, 5), std(d, x, 20), std(d, x, 60)]
        for k in (6, 14):
            q = d[x - k + 1:x + 1] if x >= k - 1 else []
            F.append(sum(y for y in q if y > 0) / max(sum(abs(y) for y in q), 1e-9) if q else NAN)
        F += [float(up[x]), float(dn[x]), float(sum(up[x - 19:x + 1])) if x >= 19 else NAN, float(sum(dn[x - 19:x + 1])) if x >= 19 else NAN,
              float(bool(rows[x]['l']) and H[x] >= rows[x]['l'][0] * (1 - 1e-4) and not up[x]), math.log(max(rows[x].get('t') or 0, .01)), mean(pv, x, 10)]
        g = [lag(ix, x, k) for k in (1, 3, 5, 10, 20, 60)]
        F += g + [ix[x] - mean(ix, x, 20), ix[x] - mean(ix, x, 60), std(di, x, 20) if x >= 20 else NAN]
        F += [F[0] - g[0], F[3] - g[2], F[5] - g[4]]
        out.append(F)
    return out


def guess(rows, a, z, date):
    """[(之后一天, 之后五天)] 估计的涨幅（对数）。"""
    M = _model()['new' if date >= CUT else 'old']
    r = []
    for f in feats(rows, a, z):
        q = []
        for base, T in M:
            s = base
            for t in T:                                  # 每个节点 [特征, 分界, 左, 右, 缺数据走左]，叶子是一个数
                e = t[0]
                while isinstance(e, list):
                    y = f[e[0]]
                    e = t[e[2] if y <= e[1] or y != y and e[4] else e[3]]
                s += e
            q.append(s)
        r.append(tuple(q))
    return r
