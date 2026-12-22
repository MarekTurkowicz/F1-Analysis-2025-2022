# Wykresy walidacji rekomendacji pit stopu (wyścig 2024 + kwalifikacje 2025 → wyścig 2025).
# Użycie: python wykresy.py F1-Research/cache/tif1/walidacja_state.pkl Raport/strategia_pitstop
import sys, pickle
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import seaborn as sns

S = pickle.load(open(sys.argv[1], 'rb')); OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
R, DRV, PAR, ST, ST24 = S['R'], S['DRV'], S['PAR'], S['ST'], S['ST2024']
ok = R[R.status.eq('ok')].copy()
sns.set_theme(style='whitegrid', context='notebook', rc={'axes.edgecolor': '#bbbbbb', 'grid.color': '#e6e6e6'})
BLUE, ORANGE, AQUA, GRAY, DARK = '#2a78d6', '#eb6834', '#1baf7a', '#b9b8b3', '#3b3b38'
COMP = {'SOFT': '#e34948', 'MEDIUM': '#eda100', 'HARD': '#2a78d6'}
PL = {'Chinese': 'Chiny', 'Japanese': 'Japonia', 'Bahrain': 'Bahrajn', 'Saudi Arabian': 'Arabia Saudyjska', 'Emilia Romagna': 'Imola',
      'Monaco': 'Monako', 'Spanish': 'Hiszpania', 'Canadian': 'Kanada', 'Austrian': 'Austria', 'Hungarian': 'Węgry', 'Dutch': 'Holandia',
      'Italian': 'Włochy (Monza)', 'Azerbaijan': 'Azerbejdżan', 'Singapore': 'Singapur', 'United States': 'USA (Austin)',
      'Mexico City': 'Meksyk', 'São Paulo': 'Brazylia', 'Las Vegas': 'Las Vegas', 'Qatar': 'Katar', 'Abu Dhabi': 'Abu Zabi'}
def pl(ev): return PL.get(ev.replace(' Grand Prix', ''), ev)

# 1) okna zjazdu vs faktyczne pierwsze zjazdy (najliczniejsza grupa strategii w każdym wyścigu)
rows = []
for ev, g in DRV.groupby('event', sort=False):
    grp = g.groupby(['k', 'first']).size().idxmax(); rows.append((ev, grp, g[(g.k == grp[0]) & (g['first'] == grp[1])]))
fig, ax = plt.subplots(figsize=(11, 0.52 * len(rows) + 1.6))
for i, (ev, (k, first), gg) in enumerate(rows):
    y = len(rows) - 1 - i; N = gg.N.iloc[0]
    lo, hi = gg.wyrocznia_lo.iloc[0], gg.wyrocznia_hi.iloc[0]
    ax.barh(y, hi - lo + 1, left=lo - .5, height=.62, color=GRAY, alpha=.55, lw=0, label='okno optymalne po fakcie (parametry z tego wyścigu)' if i == 0 else None)
    if 'wyscig2024_lo' in gg and pd.notna(gg.wyscig2024_lo.iloc[0]):
        lo2, hi2 = gg.wyscig2024_lo.iloc[0], gg.wyscig2024_hi.iloc[0]
        ax.barh(y, hi2 - lo2 + 1, left=lo2 - .5, height=.22, color=BLUE, lw=0, label='okno przewidziane przed wyścigiem (z wyścigu 2024)' if i == 0 else None)
    else:
        ax.text(N + 4.5, y, 'brak prognozy: wyścig 2024 mokry', va='center', fontsize=7.5, color='#6b6b66')
    jit = np.random.default_rng(i).uniform(-.18, .18, len(gg))
    ax.scatter(gg.actual, y + jit, s=22, color=DARK, edgecolor='white', linewidth=.8, zorder=3, label='faktyczny 1. zjazd kierowcy (zielona flaga)' if i == 0 else None)
    ax.text(-1, y, f'{pl(ev)}  ·  {k} zjazd{"y" if k in (2, 3, 4) else ""}, start {first}', ha='right', va='center', fontsize=9)
    ax.text(N + .8, y, f'/{N}', ha='left', va='center', fontsize=8, color='#6b6b66')
ax.set_yticks([]); ax.set_xlim(0, 100); ax.set_ylim(-.8, len(rows) - .2)
ax.set_xlabel('okrążenie pierwszego zjazdu  (liczba po prawej = długość wyścigu)')
ax.set_title('Okno pierwszego zjazdu: przewidziane vs optymalne po fakcie vs decyzje zespołów\n(sezon 2025, wyścigi suche; dla każdego wyścigu najliczniejsza grupa: ta sama liczba zjazdów i mieszanka startowa)', fontsize=11, loc='left')
ax.legend(loc='upper center', bbox_to_anchor=(.45, -.07), ncol=2, frameon=False, fontsize=9)
plt.tight_layout(); plt.savefig(OUT / 'okna_zjazdu_2025.png', dpi=150, bbox_inches='tight'); plt.close()

# 2) błąd prognozy okrążenia 1. zjazdu (fakt − prognoza) – od najwięcej do najmniej wiedzy
SRC = [('mediana_grupy', 'granica szumu: mediana innych kierowców z tą samą strategią', 'po fakcie', AQUA),
       ('wyrocznia', 'model z parametrami z tego wyścigu, znana strategia', 'po fakcie', AQUA),
       ('wyscig2024_kor', 'model z 2024 + korekta, znana strategia zespołu', 'model', BLUE),
       ('start_znany_kor', 'model z 2024 + korekta, znana mieszanka startowa (dzień wyścigu)', 'model', BLUE),
       ('model_kwal', 'model z 2024 + mieszanka startowa z kwalifikacji', 'model', BLUE),
       ('model_bez_kwal', 'model z 2024, bez kwalifikacji', 'model', BLUE),
       ('polowa_pre', 'równe stinty, liczba zjazdów jak w 2024', 'heurystyka', ORANGE)]
fig, ax = plt.subplots(figsize=(11, 5.8))
for i, (n, lab, cat, col) in enumerate(SRC):
    z = DRV.dropna(subset=[f'{n}_pred']); err = z.actual - z[f'{n}_pred']; e = err.clip(-30, 30); y = len(SRC) - 1 - i
    ax.boxplot(e, positions=[y], orientation='horizontal', widths=.5, showfliers=False, patch_artist=True,
               boxprops=dict(facecolor=col, alpha=.35, edgecolor=col), medianprops=dict(color=col, lw=2), whiskerprops=dict(color=col), capprops=dict(color=col))
    ax.scatter(e, y + np.random.default_rng(i).uniform(-.2, .2, len(e)), s=6, color=col, alpha=.35, lw=0)
    ax.text(31.5, y, f'MAE {err.abs().mean():.1f} okr.', va='center', fontsize=9)
ax.set_yticks(range(len(SRC)), [s[1] for s in SRC][::-1], fontsize=9); ax.axvline(0, color='#666', lw=.8)
ax.set_xlim(-31, 39); ax.set_xlabel('błąd: faktyczne okrążenie zjazdu − przewidziane  (ujemny = zespół zjechał wcześniej)')
ax.set_title(f'Jak dokładnie da się przewidzieć okrążenie pierwszego zjazdu ({len(DRV)} kierowców, {DRV.event.nunique()} wyścigów 2025)\n'
             'od góry: im więcej wiadomo o strategii, tym mniejszy błąd', fontsize=11, loc='left')
ax.legend(handles=[Patch(color=BLUE, alpha=.5, label='model (dane sprzed wyścigu)'), Patch(color=ORANGE, alpha=.5, label='prosta heurystyka'),
                   Patch(color=AQUA, alpha=.5, label='po fakcie (punkt odniesienia)')], loc='upper center', bbox_to_anchor=(.35, -.12), ncol=3, frameon=False, fontsize=9)
plt.tight_layout(); plt.savefig(OUT / 'blad_timingu.png', dpi=150, bbox_inches='tight'); plt.close()

# 3) strata czasu względem optimum (regret) per wyścig
o = ok.copy(); o['lab'] = o.event.map(pl)
fig, ax = plt.subplots(figsize=(9.5, 0.42 * len(o) + 1.6))
y = np.arange(len(o))[::-1]
for col, lab, c, m in [('wyscig2024_regret', 'model przed wyścigiem (parametry z 2024)', BLUE, 'o'),
                       ('polowa_regret', 'równe stinty, liczba zjazdów z 2024', ORANGE, 's'),
                       ('team_regret_med', 'zespoły – mediana strategii na zielonej fladze', AQUA, 'D')]:
    ax.scatter(o[col].clip(upper=45), y, s=46, marker=m, color=c, edgecolor='white', linewidth=1.2, zorder=3, label=lab)
ax.set_yticks(y, [f'{l}  ({"✓" if a == b else "✗"} {int(a) if pd.notna(a) else "–"} vs {int(b)})' for l, a, b in zip(o.lab, o.wyscig2024_k, o.oracle_k)], fontsize=9)
ax.set_xlabel('strata czasu względem optymalnej strategii po fakcie [s]  (wartości > 45 s przycięte)')
ax.set_title('Ile kosztuje rekomendacja przed wyścigiem?\n(✓/✗: czy model trafił liczbę zjazdów – przewidziana vs optymalna po fakcie; „–” = wyścig 2024 mokry)', fontsize=11, loc='left')
ax.legend(loc='upper center', bbox_to_anchor=(.4, -.08), ncol=1, frameon=False, fontsize=9); ax.set_xlim(-1, 47)
plt.tight_layout(); plt.savefig(OUT / 'strata_czasu.png', dpi=150, bbox_inches='tight'); plt.close()

# 4) parametry z wyścigu 2024 vs po fakcie (2025)
fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
ax = axes[0]
for c in ['SOFT', 'MEDIUM', 'HARD']:
    z = PAR[PAR.compound.eq(c)]
    ax.scatter(z.deg_oracle, z.deg_pred, s=40, color=COMP[c], edgecolor='white', linewidth=1, label=c)
e = PAR.deg_pred - PAR.deg_oracle
ax.plot([0, .2], [0, .2], color='#9a9a95', lw=1)
ax.set(xlim=(0, .2), ylim=(0, .2), xlabel='degradacja po fakcie (wyścig 2025) [s/okr.]', ylabel='degradacja z wyścigu 2024 [s/okr.]',
       title=f'Degradacja opon: MAE {e.abs().mean():.3f} s/okr., r = {np.corrcoef(PAR.deg_pred, PAR.deg_oracle)[0, 1]:.2f}')
ax.legend(title='mieszanka', frameon=False, fontsize=9)
ax = axes[1]; z = PAR.drop_duplicates('event')
ax.scatter(z.loss_oracle, z.loss_pred, s=44, color=BLUE, edgecolor='white', linewidth=1)
for _, r in z.iterrows():
    if abs(r.loss_pred - r.loss_oracle) > 1.5: ax.annotate(pl(r.event), (r.loss_oracle, r.loss_pred), fontsize=8, xytext=(4, 2), textcoords='offset points', color='#55554f')
lim = (14, 32); ax.plot(lim, lim, color='#9a9a95', lw=1)
ax.set(xlim=lim, ylim=lim, xlabel='strata na pit stopie po fakcie (2025) [s]', ylabel='strata z wyścigu 2024 [s]',
       title=f'Strata na pit stopie: MAE {(z.loss_pred - z.loss_oracle).abs().mean():.1f} s (podpisane: błąd > 1.5 s)')
plt.suptitle('Czy parametry strategii da się znać przed wyścigiem? (wyścig 2024 na tym samym torze → 2025)', fontsize=13, x=.02, ha='left')
plt.tight_layout(); plt.savefig(OUT / 'parametry_przed_wyscigiem.png', dpi=150, bbox_inches='tight'); plt.close()

# 5) mieszanka startowa vs pozycja w kwalifikacjach (2024 + 2025, wyścigi suche)
both = pd.concat([ST24.rename(columns={'first': 'actual_first'})[['QualiPos', 'actual_first']], ST[['QualiPos', 'actual_first']]]).dropna()
both['bucket'] = pd.cut(both.QualiPos, [0, 5, 10, 15, 20], labels=['1–5', '6–10', '11–15', '16–20'])
tab = pd.crosstab(both.bucket, both.actual_first, normalize='index').reindex(columns=['SOFT', 'MEDIUM', 'HARD']).fillna(0)
cnt = both.bucket.value_counts().reindex(tab.index)
fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.2), gridspec_kw={'width_ratios': [1.5, 1]})
ax = axes[0]; left = np.zeros(len(tab)); yy = np.arange(len(tab))[::-1]
for c in tab.columns:
    ax.barh(yy, tab[c], left=left, color=COMP[c], edgecolor='white', linewidth=2, height=.62, label=c)
    for y_, l_, v in zip(yy, left, tab[c]):
        if v >= .06: ax.text(l_ + v / 2, y_, f'{100 * v:.0f}%', ha='center', va='center', fontsize=9, color='white' if c != 'MEDIUM' else '#1b1b1a')
    left += tab[c].to_numpy()
ax.set_yticks(yy, [f'miejsca {b}  (n={n})' for b, n in zip(tab.index, cnt)]); ax.set_xlim(0, 1); ax.set_xticks([])
ax.set_title('Mieszanka startowa wg pozycji w kwalifikacjach\n(2024 + 2025, wyścigi suche)', fontsize=11, loc='left')
ax.legend(ncol=3, loc='upper center', bbox_to_anchor=(.5, -.04), frameon=False, fontsize=9)
ax = axes[1]
acc = []
for lab, col in [('strategia modelu\n(wszyscy tak samo)', 'pred_model'), ('najczęstsza na torze\nw 2024', 'pred_2024_modal'), ('z pozycji\nw kwalifikacjach', 'pred_kwal')]:
    z = ST.dropna(subset=[col]); acc.append((lab, 100 * (z[col] == z.actual_first).mean()))
ax.barh(range(len(acc))[::-1], [a for _, a in acc], color=[GRAY, GRAY, BLUE], height=.55)
for i, (lab, a) in enumerate(acc): ax.text(a + 1, len(acc) - 1 - i, f'{a:.0f}%', va='center', fontsize=10)
ax.set_yticks(range(len(acc))[::-1], [l for l, _ in acc], fontsize=9); ax.set_xlim(0, 100); ax.set_xlabel('trafność prognozy mieszanki startowej (2025) [%]')
ax.set_title('Czy kwalifikacje pomagają ją przewidzieć?', fontsize=11, loc='left')
plt.tight_layout(); plt.savefig(OUT / 'mieszanka_startowa_kwalifikacje.png', dpi=150, bbox_inches='tight'); plt.close()
print('OK')
