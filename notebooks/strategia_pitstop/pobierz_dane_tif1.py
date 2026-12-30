# Pobiera przez tif1 dane potrzebne do strategii pit stopów: wyścig + kwalifikacje (okrążenia i wyniki), sezony 2025 i 2024.
# Treningów nie używamy (nie pomagają w przewidywaniu strategii wyścigu).
# Użycie: python pobierz_dane_tif1.py F1-Research/cache/tif1 [lata, np. 2018-2025]
import sys, time, pandas as pd, tif1
from pathlib import Path

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
YEARS = range(int(sys.argv[2].split('-')[0]), int(sys.argv[2].split('-')[-1]) + 1) if len(sys.argv) > 2 else (2025, 2024)


def slug(ev): return ev.lower().replace(' grand prix', '').replace(' ', '_').replace('ã', 'a')


def save_laps(year, ev, ses, f):
    laps = pd.DataFrame(tif1.get_session(year, ev, ses).laps).copy()
    for c in laps.columns:
        if pd.api.types.is_timedelta64_dtype(laps[c]): laps[c] = laps[c].dt.total_seconds()
    for c in ('Driver', 'Team', 'Compound', 'TrackStatus', 'DriverNumber', 'DeletedReason'):
        if c in laps: laps[c] = laps[c].astype('string')
    laps = laps.drop(columns=[c for c in ('index', 'drv', 'team', 'LapStartDate') if c in laps])
    laps.insert(0, 'Session', ses); laps.insert(0, 'Event', ev); laps.insert(0, 'Year', year)
    laps.to_parquet(f, index=False)
    return len(laps)


def save_quali_results(year, ev, f):
    res = pd.DataFrame(tif1.get_session(year, ev, 'Qualifying').results)
    res = res[['Abbreviation', 'TeamName', 'Position']].rename(columns={'Abbreviation': 'Driver', 'Position': 'QualiPos'})
    res.insert(0, 'Event', ev); res.insert(0, 'Year', year)
    res.to_parquet(f, index=False)
    return len(res)


log = []
for year in YEARS:
    events = pd.DataFrame(tif1.get_events(year))
    for _, r in events[events.RoundNumber > 0].iterrows():
        s = slug(r.EventName)
        jobs = [('Race', OUT / f'{year}_{s}_race.parquet', lambda f, ev=r.EventName: save_laps(year, ev, 'Race', f)),
                ('Qualifying', OUT / f'{year}_{s}_qualifying.parquet', lambda f, ev=r.EventName: save_laps(year, ev, 'Qualifying', f)),
                ('Qualifying results', OUT / f'{year}_{s}_qualifying_results.parquet', lambda f, ev=r.EventName: save_quali_results(year, ev, f))]
        for name, f, job in jobs:
            t = time.time()
            if f.exists(): n = 'cache'
            else:
                try: n = job(f)
                except Exception as e: n = f'BŁĄD {type(e).__name__}: {e}'[:120]
            log.append((year, r.RoundNumber, r.EventName, 'Race' if name == 'Race' else name, n, round(time.time() - t, 1)))
            print(*log[-1], sep=' | ', flush=True)
new = pd.DataFrame(log, columns=['year', 'round', 'event', 'session', 'rows', 'sec'])
old = pd.read_csv(OUT / '_fetch_log.csv') if (OUT / '_fetch_log.csv').exists() else None
if old is not None: new = pd.concat([old[~old.year.isin(new.year.unique())], new])
new.sort_values(['year', 'round'], ascending=[False, True]).to_csv(OUT / '_fetch_log.csv', index=False)
