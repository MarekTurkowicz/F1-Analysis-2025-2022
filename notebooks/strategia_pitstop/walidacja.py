# Walidacja rekomendacji okna pit stopu na sezonie 2025 (wyścigi suche).
# Rekomendacja korzysta tylko z danych dostępnych przed wyścigiem: wyścig na tym torze w 2024 + kwalifikacje 2025.
# Parametry modelu są ograniczone fizycznie (miększa mieszanka szybsza i szybciej się zużywa, degradacja ≥ 0).
# Użycie: python walidacja.py F1-Research/cache/tif1 Raport/strategia_pitstop
import sys, pickle
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitstrat as ps

C, OUT = Path(sys.argv[1]), Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 200)

CONSTR = {'Qatar Grand Prix': {'max_stint': 25}, 'Monaco Grand Prix': {'min_stops': 2}}   # zasady ogłoszone przed weekendem 2025
EVENTS = list(dict.fromkeys(pd.read_csv(C / '_fetch_log.csv').query('year == 2025 and session == "Race"').event))   # kolejność kalendarza


def slug(ev): return ev.lower().replace(' grand prix', '').replace(' ', '_').replace('ã', 'a')
def load(year, ev, ses='race'):
    f = C / f'{year}_{slug(ev)}_{ses}.parquet'
    return pd.read_parquet(f) if f.exists() else None
def quali(year, ev):
    q = load(year, ev, 'qualifying_results')
    return {} if q is None else dict(zip(q.Driver.astype(str), q.QualiPos))
def status(d):
    if ps.wet_share(d) > .02: return 'mokry'
    if d.Compound.eq('UNKNOWN').mean() > .05: return 'braki mieszanek'
    return 'ok'
def dry(a): return a[a.seq.map(lambda s: len(s) > 0 and all(c in ps.DRY for c in s))]
def green_first(a): return a[a.sc_flags.map(lambda f: len(f) > 0 and not f[0])]
def cond_first_stop(par, N, k, first, kw, cache, key):
    """Optymalne okrążenie 1. zjazdu przy zadanej liczbie zjazdów i mieszance startowej (+ okno ±1 s)."""
    if key not in cache:
        kk = dict(kw); kk['min_stops'] = max(min(k, 3), kk.get('min_stops', 1)); kk['max_stops'] = kk['min_stops']
        try: cache[key] = ps.optimize(par, N, first=first, **kk)
        except ValueError: cache[key] = None
    return cache[key]


# ---------------- 2024: parametry toru, zachowanie zespołów ----------------
prior = {}
for ev in EVENTS:
    d = load(2024, ev)
    if d is None: continue
    d = ps.prep(d); N = int(d.LapNumber.max()); st = status(d)
    a = dry(ps.actual_strategies(d, N)); q = quali(2024, ev); a['QualiPos'] = a.Driver.map(q)
    prior[ev] = {'N': N, 'status': st, 'pace': ps.fit_pace(d) if st == 'ok' else None, 'loss': ps.pit_loss(d)[0], 'actual': a}
FUEL_DEF = float(np.median([v['pace']['fuel'] for v in prior.values() if v['pace']]))
LOSS_DEF = float(np.nanmedian([v['loss'] for v in prior.values()]))

# korekta: jak zespoły w 2024 odchylały 1. zjazd od optimum czasowego (parametry z tego samego wyścigu 2024), wg mieszanki startowej
brows = []
for ev, pr in prior.items():
    if pr['pace'] is None or np.isnan(pr['loss']): continue
    par = ps.constrain(dict(pr['pace'], loss=pr['loss'])); cache = {}
    for r in green_first(pr['actual']).itertuples():
        b = cond_first_stop(par, pr['N'], r.n_stops, r.seq[0], {}, cache, (r.n_stops, r.seq[0]))
        if b: brows.append({'event': ev, 'first': r.seq[0], 'QualiPos': r.QualiPos, 'resid': r.stops[0] - b['stops'][0]})
B = pd.DataFrame(brows)
BIAS = {c: float(g.resid.median()) for c, g in B.groupby('first') if len(g) >= 10}
print('korekta z 2024 (mediana: fakt − optimum, okr.) wg mieszanki startowej:', {k: round(v, 1) for k, v in BIAS.items()},
      '| n =', B.groupby('first').size().to_dict())

def start_rule(pr):
    """Mieszanka startowa wg pozycji w kwalifikacjach: najczęstsza w 2024 na tym torze osobno dla miejsc 1–10 i 11–20."""
    a = pr['actual'].dropna(subset=['QualiPos'])
    out = {}
    for half, g in [('top10', a[a.QualiPos <= 10]), ('back10', a[a.QualiPos > 10])]:
        if len(g) >= 3: out[half] = g.seq.map(lambda s: s[0]).mode().iloc[0]
    return out


# ---------------- 2025: walidacja ----------------
rows_race, rows_drv, rows_par, rows_start = [], [], [], []
for ev in EVENTS:
    d = ps.prep(load(2025, ev)); N = int(d.LapNumber.max()); st = status(d)
    if st != 'ok':
        rows_race.append({'event': ev, 'status': st}); continue
    kw = CONSTR.get(ev, {}); pr = prior.get(ev)
    lo, _ = ps.pit_loss(d)
    if np.isnan(lo): lo = pr['loss'] if pr and not np.isnan(pr['loss']) else LOSS_DEF
    oracle = ps.constrain(dict(ps.fit_pace(d), loss=lo))
    ob = ps.optimize(oracle, N, **kw)
    P = ps.constrain(dict(pr['pace'], loss=pr['loss'] if not np.isnan(pr['loss']) else LOSS_DEF)) if pr and pr['pace'] else None
    b24 = ps.optimize(P, N, **kw) if P else None
    act = dry(ps.actual_strategies(d, N)); q25 = quali(2025, ev); act['QualiPos'] = act.Driver.map(q25)
    green_all = act[act.sc_flags.map(lambda f: len(f) > 0 and not any(f))]
    team_regret = [ps.strategy_cost(oracle, s, q, N) - ob['cost'] for s, q in zip(green_all.stops, green_all.seq)]
    rr = {'event': ev, 'status': 'ok', 'N': N, 'oracle_k': ob['k'], 'oracle_seq': '→'.join(ob['seq']), 'oracle_stops': ob['stops'],
          'oracle_window': ob['window'], 'oracle_loss': lo, 'actual_k_mode': int(act.n_stops.mode().iloc[0]),
          'actual_seq_mode': '→'.join(pd.Series(act.seq.map(tuple)).mode().iloc[0]),
          'team_regret_med': float(np.median(team_regret)) if team_regret else np.nan, 'n_team_green': len(team_regret)}
    if b24:
        rr.update({'wyscig2024_k': b24['k'], 'wyscig2024_seq': '→'.join(b24['seq']), 'wyscig2024_stops': b24['stops'], 'wyscig2024_window': b24['window'],
                   'wyscig2024_regret': ps.strategy_cost(oracle, b24['stops'], b24['seq'], N) - ob['cost']})
        for c in oracle['deg']:
            if c in P['deg']:
                rows_par.append({'event': ev, 'compound': c, 'deg_pred': P['deg'][c], 'deg_oracle': oracle['deg'][c], 'loss_pred': P['loss'], 'loss_oracle': lo})
    # heurystyki z 2024 (z poszanowaniem zasad 2025)
    k_pre = None
    if pr:
        pa = pr['actual'][pr['actual'].n_stops.between(1, 3)]
        if len(pa):
            k_pre = int(pa.n_stops.mode().iloc[0]); g = pa[pa.n_stops.eq(k_pre)]
            stops = tuple(int(round(np.median([s[i] for s in g.stops]) * N / pr['N'])) for i in range(k_pre))
            seq = list(pd.Series(g.seq.map(tuple)).mode().iloc[0]); spans = np.diff([0, *stops, N])
            if len(stops) >= kw.get('min_stops', 1) and (not kw.get('max_stint') or spans.max() <= kw['max_stint']):
                rr['kopia2024_regret'] = ps.strategy_cost(oracle, stops, seq, N) - ob['cost']
            while k_pre < kw.get('min_stops', 1) or (kw.get('max_stint') and N / (k_pre + 1) > kw['max_stint']):
                k_pre += 1; seq.append(seq[-1])
            rr['polowa_regret'] = ps.strategy_cost(oracle, tuple(int(round(N * (i + 1) / (k_pre + 1))) for i in range(k_pre)), seq, N) - ob['cost']
    rows_race.append(rr)

    # mieszanka startowa: przewidywanie z kwalifikacji vs bez
    rule = start_rule(pr) if pr else {}
    modal24 = pr['actual'].seq.map(lambda s: s[0]).mode().iloc[0] if pr and len(pr['actual']) else None
    def first_pred(qp):
        if qp == qp and rule:
            r = rule.get('top10' if qp <= 10 else 'back10')
            if r: return r
        return b24['seq'][0] if b24 else modal24
    for r in act.itertuples():
        rows_start.append({'event': ev, 'Driver': r.Driver, 'QualiPos': r.QualiPos, 'actual_first': r.seq[0],
                           'pred_model': b24['seq'][0] if b24 else None, 'pred_2024_modal': modal24, 'pred_kwal': first_pred(r.QualiPos)})

    # timing 1. zjazdu (kierowcy z 1. zjazdem przy zielonej fladze)
    A = green_first(act).copy(); A['first'] = A.seq.map(lambda s: s[0]); A['s1'] = A.stops.map(lambda s: s[0])
    cache = {}
    for r in A.itertuples():
        grp = A[(A.n_stops == r.n_stops) & (A['first'] == r.first) & (A.Driver != r.Driver)]
        row = {'event': ev, 'Driver': r.Driver, 'QualiPos': r.QualiPos, 'k': r.n_stops, 'first': r.first, 'actual': r.s1, 'N': N,
               # (I) znając strategię zespołu (liczbę zjazdów i mieszankę startową)
               'mediana_grupy_pred': float(grp.s1.median()) if len(grp) >= 2 else np.nan,
               'polowa_znana_pred': int(round(N / (min(r.n_stops, 3) + 1)))}
        b = cond_first_stop(oracle, N, r.n_stops, r.first, kw, cache, ('or', r.n_stops, r.first))
        if b: row['wyrocznia_pred'] = b['stops'][0]; row['wyrocznia_lo'], row['wyrocznia_hi'] = b['window']
        if P:
            b = cond_first_stop(P, N, r.n_stops, r.first, kw, cache, ('24', r.n_stops, r.first))
            if b:
                row['wyscig2024_pred'] = b['stops'][0]; row['wyscig2024_lo'], row['wyscig2024_hi'] = b['window']
                row['wyscig2024_kor_pred'] = b['stops'][0] + BIAS.get(r.first, 0.0)
        # (III) w dniu wyścigu: mieszanka startowa znana (widać ją na polach startowych), liczba zjazdów z modelu
        if b24:
            b = cond_first_stop(P, N, b24['k'], r.first, kw, cache, ('24s', b24['k'], r.first))
            if b:
                row['start_znany_pred'] = b['stops'][0]
                row['start_znany_kor_pred'] = b['stops'][0] + BIAS.get(r.first, 0.0)
        # (II) pełna prognoza przed wyścigiem: liczba zjazdów i mieszanka startowa też przewidziane
        if k_pre: row['polowa_pre_pred'] = int(round(N / (k_pre + 1)))
        if b24:
            row['model_bez_kwal_pred'] = b24['stops'][0]
            fp = first_pred(r.QualiPos); row['first_pred'] = fp
            b = cond_first_stop(P, N, b24['k'], fp, kw, cache, ('24q', b24['k'], fp))
            if b:
                row['model_kwal_pred'] = b['stops'][0]
                row['model_kwal_kor_pred'] = b['stops'][0] + BIAS.get(ps.nearest(fp, P['deg']), 0.0)
        rows_drv.append(row)
    print(f'{ev:28s} k: optimum {ob["k"]} | z 2024 {rr.get("wyscig2024_k")} | zespoły {rr["actual_k_mode"]} | strata {rr.get("wyscig2024_regret", np.nan):5.1f} s', flush=True)

R, DRV, PAR, ST = map(pd.DataFrame, (rows_race, rows_drv, rows_par, rows_start))
for name, df in [('wyscigi', R), ('kierowcy', DRV), ('parametry', PAR), ('mieszanka_startowa', ST)]:
    df.to_csv(OUT / f'walidacja_{name}.csv', index=False)
ST24 = pd.concat([pr['actual'].assign(event=ev, first=pr['actual'].seq.map(lambda s: s[0]))[['event', 'Driver', 'QualiPos', 'first']]
                  for ev, pr in prior.items() if pr['status'] == 'ok' and len(pr['actual'])], ignore_index=True)
pickle.dump({'R': R, 'DRV': DRV, 'PAR': PAR, 'ST': ST, 'ST2024': ST24, 'BIAS': BIAS, 'B2024': B}, open(C / 'walidacja_state.pkl', 'wb'))

# ---------------- podsumowanie ----------------
ok = R[R.status.eq('ok')]
print(f'\nwyścigi ocenione: {len(ok)} | wykluczone: {R[R.status.ne("ok")][["event", "status"]].values.tolist()}')
print('\n== Mieszanka startowa kierowcy (wszyscy klasyfikowani, wyścigi suche 2025): trafność')
for c, lab in [('pred_model', 'strategia modelu (wszyscy tak samo)'), ('pred_2024_modal', 'najczęstsza na tym torze w 2024'), ('pred_kwal', 'z pozycji w kwalifikacjach')]:
    z = ST.dropna(subset=[c]); print(f'  {lab:40s}: {100 * (z[c] == z.actual_first).mean():5.1f}%  (n={len(z)})')
z = ST.dropna(subset=['pred_kwal', 'QualiPos'])
for half, g in [('miejsca 1–10', z[z.QualiPos <= 10]), ('miejsca 11–20', z[z.QualiPos > 10])]:
    print(f'    {half}: z kwalifikacji {100 * (g.pred_kwal == g.actual_first).mean():.1f}% | najczęstsza 2024 {100 * (g.pred_2024_modal == g.actual_first).mean():.1f}%')
print('\n== Okrążenie 1. zjazdu: MAE [okr.] (kierowcy z 1. zjazdem przy zielonej fladze)')
SETS = [('(I) znając strategię zespołu', ['mediana_grupy', 'wyrocznia', 'wyscig2024', 'wyscig2024_kor', 'polowa_znana']),
        ('(III) w dniu wyścigu: znana mieszanka startowa', ['start_znany', 'start_znany_kor']),
        ('(II) pełna prognoza przed wyścigiem', ['polowa_pre', 'model_bez_kwal', 'model_kwal', 'model_kwal_kor'])]
summ = []
for title, names in SETS:
    print(' ', title)
    for n in names:
        z = DRV.dropna(subset=[f'{n}_pred']); e = z.actual - z[f'{n}_pred']
        s = {'grupa': title, 'źródło': n, 'kierowcy': len(z), 'MAE': e.abs().mean(), 'mediana |błędu|': e.abs().median(), 'błąd śr.': e.mean(),
             '≤3 okr. %': 100 * (e.abs() <= 3).mean(), '≤5 okr. %': 100 * (e.abs() <= 5).mean()}
        if f'{n}_lo' in z: s['w oknie %'] = 100 * z.actual.between(z[f'{n}_lo'], z[f'{n}_hi']).mean()
        summ.append(s)
        print(f'    {n:16s} MAE {s["MAE"]:5.2f} | mediana {s["mediana |błędu|"]:4.1f} | błąd śr. {s["błąd śr."]:+5.2f} | ≤5 okr. {s["≤5 okr. %"]:4.1f}% (n={len(z)})')
pd.DataFrame(summ).to_csv(OUT / 'walidacja_timing_podsumowanie.csv', index=False)
cols = [f'{n}_pred' for n in ['polowa_pre', 'model_bez_kwal', 'model_kwal', 'model_kwal_kor', 'wyscig2024', 'wyscig2024_kor', 'polowa_znana']]
zc = DRV.dropna(subset=cols)
print(f'  wspólny zbiór ({len(zc)} kierowców, {zc.event.nunique()} wyścigów):', {c[:-5]: round((zc.actual - zc[c]).abs().mean(), 2) for c in cols})
print('\n== Liczba zjazdów (wyścig 2024 → 2025): = optimum po fakcie', f'{int((ok.wyscig2024_k == ok.oracle_k).sum())}/{int(ok.wyscig2024_k.notna().sum())}',
      '| = większość zespołów', f'{int((ok.wyscig2024_k == ok.actual_k_mode).sum())}/{int(ok.wyscig2024_k.notna().sum())}')
print('== Strata czasu względem optimum po fakcie [s] mediana / średnia / maks')
for n, lab in [('wyscig2024_regret', 'model (parametry z 2024)'), ('polowa_regret', 'równe stinty'), ('kopia2024_regret', 'kopia 2024'), ('team_regret_med', 'zespoły (mediana)')]:
    z = ok[n].dropna(); print(f'  {lab:26s}: {z.median():5.1f} / {z.mean():5.1f} / {z.max():5.1f}  (n={len(z)})')
e = PAR.deg_pred - PAR.deg_oracle; gl = PAR.drop_duplicates('event')
print(f'== Parametry z 2024: degradacja MAE {e.abs().mean():.3f} s/okr. (r={np.corrcoef(PAR.deg_pred, PAR.deg_oracle)[0,1]:.2f}),'
      f' strata pit MAE {(gl.loss_pred - gl.loss_oracle).abs().mean():.1f} s (r={np.corrcoef(gl.loss_pred, gl.loss_oracle)[0,1]:.2f})')
