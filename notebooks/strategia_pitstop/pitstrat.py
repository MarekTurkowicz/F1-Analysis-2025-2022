# Model strategii pit stopów: tempo (paliwo + degradacja mieszanki) + strata w alei serwisowej + optymalizacja okna zjazdu.
import itertools
import numpy as np, pandas as pd
import statsmodels.formula.api as smf

DRY = ['SOFT', 'MEDIUM', 'HARD']
HARD_ORDER = {'SOFT': 0, 'MEDIUM': 1, 'HARD': 2}


def prep(d):
    """Typy, stinty wyznaczone ze zmiany opon (odporne na błędy kolumny Stint), flagi okrążeń."""
    d = d.copy()
    d['Driver'] = d.Driver.astype(str)
    d['Compound'] = d.Compound.astype(object).where(d.Compound.notna(), 'UNKNOWN').astype(str)
    d['TrackStatus'] = d.TrackStatus.astype(object).where(d.TrackStatus.notna(), '').astype(str)
    d = d.sort_values(['Driver', 'LapNumber']).reset_index(drop=True)
    g = d.groupby('Driver')
    life = g.TyreLife.ffill()
    new = (d.Compound.ne(g.Compound.shift()) & g.Compound.shift().notna()) | (life < life.groupby(d.Driver).shift())
    d['StintX'] = new.astype(int).groupby(d.Driver).cumsum() + 1
    d['IsPitIn'] = d.PitInTime.notna()
    d['IsPitOut'] = d.PitOutTime.notna()
    d['SC'] = d.TrackStatus.str.contains('[4567]')
    d['Green'] = d.TrackStatus.eq('1')
    deleted = d.Deleted.astype('boolean').fillna(False).astype(bool) if 'Deleted' in d else False
    base = d.Green & ~d.IsPitIn & ~d.IsPitOut & (d.LapNumber > 1) & ~deleted & d.LapTime.notna() & d.Compound.isin(DRY)
    med = d.loc[base, 'LapTime'].median()
    d['Clean'] = base & (d.LapTime < 1.07 * med)
    return d


def wet_share(d):
    return float(d.Compound.isin(['INTERMEDIATE', 'WET']).mean())


def fit_pace(d, min_laps=30):
    """OLS na czystych okrążeniach: LapTime ~ LapNumber + C(Compound) + C(Compound):TyreLife + C(Driver), z jednym odcięciem reszt > 3σ."""
    c = d[d.Clean]
    comps = [k for k in DRY if (c.Compound == k).sum() >= min_laps and c.loc[c.Compound == k, 'Driver'].nunique() >= 3]
    if len(comps) < 2: return None
    c = c[c.Compound.isin(comps)]
    f = 'LapTime ~ LapNumber + C(Compound) + C(Compound):TyreLife + C(Driver)'
    m = smf.ols(f, data=c).fit()
    keep = m.resid.abs() <= 3 * m.resid.std()
    m = smf.ols(f, data=c[keep]).fit()
    ref = sorted(comps)[0]
    off = {k: (0.0 if k == ref else m.params[f'C(Compound)[T.{k}]']) for k in comps}
    deg = {k: m.params[f'C(Compound)[{k}]:TyreLife'] for k in comps}
    se = {k: m.bse[f'C(Compound)[{k}]:TyreLife'] for k in comps}
    return {'fuel': m.params['LapNumber'], 'off': off, 'deg': deg, 'deg_se': se,
            'n': {k: int((c.Compound == k).sum()) for k in comps}}


def pit_loss(d, min_n=3):
    """Strata na pit stopie przy zielonej fladze: in-lap + out-lap minus 2 × typowe okrążenie tego kierowcy (±5 okr.)."""
    out = []
    for drv, g in d.groupby('Driver'):
        g = g.set_index('LapNumber')
        ok = g.Green & ~g.IsPitIn & ~g.IsPitOut & g.LapTime.notna()
        for L in g.index[g.IsPitIn]:
            if L + 1 not in g.index or not g.loc[L + 1, 'IsPitOut']: continue
            if g.loc[L + 1, 'StintX'] == g.loc[L, 'StintX']: continue          # przejazd bez zmiany opon (kara)
            if not (g.loc[L, 'Green'] and g.loc[L + 1, 'Green']): continue
            ref = g.loc[ok & (g.index >= L - 5) & (g.index <= L + 6), 'LapTime']
            ref = ref[ref < 1.05 * ref.median()]
            if len(ref) < 3: continue
            out.append(g.loc[L, 'LapTime'] + g.loc[L + 1, 'LapTime'] - 2 * ref.median())
    return (float(np.median(out)) if len(out) >= min_n else np.nan), len(out)


def _stint_cost(off, deg, L):
    # składnik zależny od strategii; paliwo i tempo bazowe są wspólne dla wszystkich strategii
    return off * L + deg * L * (L + 1) / 2


def strategy_cost(params, stops, seq, N):
    """Koszt (s) konkretnej strategii: stops = okrążenia zjazdu (in-lap), seq = mieszanki kolejnych stintów."""
    b = [0, *stops, N]
    cost = 0.0
    for i, c in enumerate(seq):
        c = nearest(c, params['deg'])
        L = b[i + 1] - b[i]
        cost += _stint_cost(params['off'][c], max(params['deg'][c], 0.0), L)
    return cost + len(stops) * params['loss']


def nearest(c, avail):
    if c in avail: return c
    return min(avail, key=lambda k: abs(HARD_ORDER.get(k, 1) - HARD_ORDER.get(c, 1)))


def optimize(params, N, max_stint=None, min_stops=1, max_stops=3, tol=1.0, first=None):
    """Pełne przeszukanie strategii 1–3 zjazdów. Zwraca najlepszą strategię i okno pierwszego zjazdu (koszt ≤ najlepszy + tol).
    first = wymuszona mieszanka startowa (ocena timingu przy strategii wybranej przez zespół)."""
    comps = list(params['deg'])
    if first is not None: first = nearest(first, params['deg'])
    deg = {k: max(v, 0.0) for k, v in params['deg'].items()}     # ujemna degradacja = ewolucja toru; opona nie przyspiesza z wiekiem
    best = None; per_k = {}
    for k in range(max(1, min_stops), max_stops + 1):
        cuts = np.array(list(itertools.combinations(range(1, N), k)), dtype=np.int32)
        b = np.concatenate([np.zeros((len(cuts), 1), np.int32), cuts, np.full((len(cuts), 1), N, np.int32)], axis=1)
        Ls = np.diff(b, axis=1).astype(float)
        if max_stint:
            v = (Ls <= max_stint).all(1); cuts, Ls = cuts[v], Ls[v]
        if len(cuts) == 0: continue
        for seq in itertools.product(comps, repeat=k + 1):
            if len(set(seq)) < 2 or (first is not None and seq[0] != first): continue
            cost = sum(_stint_cost(params['off'][s], deg[s], Ls[:, i]) for i, s in enumerate(seq)) + k * params['loss']
            j = int(cost.argmin())
            if k not in per_k or cost[j] < per_k[k]['cost']:
                curve = np.full(N + 1, np.inf); np.minimum.at(curve, cuts[:, 0], cost)
                per_k[k] = {'cost': float(cost[j]), 'stops': tuple(int(x) for x in cuts[j]), 'seq': seq, 'curve': curve}
    best_k = min(per_k, key=lambda k: per_k[k]['cost'])
    best = dict(per_k[best_k], k=best_k)
    w = np.where(best['curve'] <= best['cost'] + tol)[0]
    best['window'] = (int(w.min()), int(w.max()))
    best['per_k'] = {k: {kk: vv for kk, vv in v.items() if kk != 'curve'} for k, v in per_k.items()}
    return best


def actual_strategies(d, N):
    """Strategie kierowców, którzy ukończyli (≥ N−2 okr.): okrążenia zmian opon, mieszanki, czy zmiana była pod SC/VSC/czerwoną flagą."""
    rows = []
    for drv, g in d.groupby('Driver'):
        if g.LapNumber.max() < N - 2: continue
        g = g.sort_values('LapNumber').set_index('LapNumber')
        st = g.groupby('StintX')
        firsts = st.apply(lambda x: x.index.min(), include_groups=False)
        seq = list(st.Compound.agg(lambda s: s.mode().iloc[0]))
        stops, sc = [], []
        for s0 in firsts.iloc[1:]:
            L = s0 - 1
            stops.append(int(L))
            sc.append(bool(g.SC.get(L, False) or g.SC.get(s0, False)))
        rows.append({'Driver': drv, 'stops': stops, 'seq': seq, 'sc_flags': sc, 'n_stops': len(stops)})
    return pd.DataFrame(rows)


def _pava(y, w, increasing=True):
    """Ważona regresja izotoniczna (pool adjacent violators) dla krótkich wektorów."""
    y = [float(v) for v in y]; w = [float(v) for v in w]
    if not increasing: y = [-v for v in y]
    blocks = [[y[i], w[i], 1] for i in range(len(y))]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0]:
            a, b = blocks[i], blocks[i + 1]
            wt = a[1] + b[1]; blocks[i] = [(a[0] * a[1] + b[0] * b[1]) / wt, wt, a[2] + b[2]]; del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    out = [v for v, _, n in blocks for _ in range(n)]
    return [-v for v in out] if not increasing else out


def constrain(p):
    """Ograniczenia fizyczne: degradacja SOFT ≥ MEDIUM ≥ HARD ≥ 0, tempo SOFT ≤ MEDIUM ≤ HARD (offset), wagi wg precyzji/liczby okrążeń."""
    p = dict(p); comps = sorted(p['deg'], key=lambda c: HARD_ORDER[c])
    se = p.get('deg_se', {}); n = p.get('n', {})
    wd = [1 / max(se.get(c, 0.01), 0.002) ** 2 for c in comps]
    wo = [max(n.get(c, 100), 1) for c in comps]
    dg = _pava([p['deg'][c] for c in comps], wd, increasing=False)
    of = _pava([p['off'][c] for c in comps], wo, increasing=True)
    p['deg'] = {c: max(v, 0.0) for c, v in zip(comps, dg)}
    p['off'] = {c: v for c, v in zip(comps, of)}
    return p
