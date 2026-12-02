import numpy as np
import pandas as pd

TRADING_DAYS = 252
SLOPE_WINDOWS = (60, 120, 250)
MOMENTUM_MONTHS = (3, 6, 12)
MONTH_DAYS = 21


def log_linear_trend(close: pd.Series, window: int) -> dict:
    """Régression log-linéaire sur les `window` derniers jours.

    Retourne la pente annualisée (%), le R² et la t-stat de la pente
    (comparable d'un actif à l'autre car normalisée par le bruit).
    """
    y = np.log(close.dropna().iloc[-window:].to_numpy(dtype=float))
    n = len(y)
    if n < max(20, window // 2):
        return {"slope": np.nan, "r2": np.nan, "tstat": np.nan}
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (slope * x + intercept)
    ss_res = float(np.sum(resid ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
    se = np.sqrt(ss_res / (n - 2) / np.sum((x - x.mean()) ** 2)) if n > 2 else np.nan
    return {
        "slope": (np.exp(slope * TRADING_DAYS) - 1) * 100,
        "r2": r2,
        "tstat": slope / se if se and se > 0 else np.nan,
    }


def momentum(close: pd.Series, months: int, skip_recent: bool = False) -> float:
    """Rendement sur `months` mois (%). skip_recent exclut le dernier mois."""
    days = months * MONTH_DAYS
    end = -MONTH_DAYS - 1 if skip_recent else -1
    if len(close) < days + abs(end):
        return np.nan
    return (close.iloc[end] / close.iloc[end - days] - 1) * 100


def vol_adjusted_momentum(close: pd.Series, months: int) -> float:
    """Momentum divisé par la volatilité sur la même période (type Sharpe)."""
    days = months * MONTH_DAYS
    if len(close) < days + 1:
        return np.nan
    rets = close.pct_change().dropna().iloc[-days:]
    vol = rets.std() * np.sqrt(TRADING_DAYS)
    if not vol or np.isnan(vol):
        return np.nan
    annual_ret = rets.mean() * TRADING_DAYS
    return annual_ret / vol


def adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> float:
    """ADX de Wilder (force de la tendance, 0-100, sans direction)."""
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    prev_close = close.shift()
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    alpha = 1 / period
    atr = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=close.index).ewm(alpha=alpha, adjust=False).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=close.index).ewm(alpha=alpha, adjust=False).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return float(dx.ewm(alpha=alpha, adjust=False).mean().iloc[-1])


def classify_regime(close: pd.Series) -> str:
    """Régime simple : cours vs MM200 et pente de la MM200 sur 1 mois."""
    if len(close) < 200 + MONTH_DAYS:
        return "n/a"
    ma200 = close.rolling(200).mean()
    above = close.iloc[-1] > ma200.iloc[-1]
    rising = ma200.iloc[-1] > ma200.iloc[-1 - MONTH_DAYS]
    if above and rising:
        return "Haussier"
    if not above and not rising:
        return "Baissier"
    return "Transition"


def trend_metrics(close: pd.Series, high: pd.Series = None, low: pd.Series = None) -> dict:
    """Métriques de tendance pour un actif (close indexé par date)."""
    close = close.dropna().astype(float)
    close = close[close > 0]
    row = {}
    for w in SLOPE_WINDOWS:
        t = log_linear_trend(close, w)
        row[f"pente_{w}j_%an"] = t["slope"]
        row[f"r2_{w}j"] = t["r2"]
        row[f"tstat_{w}j"] = t["tstat"]
    for m in MOMENTUM_MONTHS:
        row[f"mom_{m}m_%"] = momentum(close, m)
    row["mom_12m-1m_%"] = momentum(close, 12, skip_recent=True)
    row["sharpe_6m"] = vol_adjusted_momentum(close, 6)
    ma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else np.nan
    row["dist_mm200_%"] = (close.iloc[-1] / ma200 - 1) * 100 if not np.isnan(ma200) else np.nan
    if high is not None and low is not None:
        h, l = high.reindex(close.index).ffill(), low.reindex(close.index).ffill()
        row["adx_14"] = adx(h, l, close) if len(close) > 30 else np.nan
    row["regime"] = classify_regime(close)
    return row


def trend_score(df: pd.DataFrame) -> pd.Series:
    """Score composite = moyenne des rangs percentiles de t-stat 120j, Sharpe 6m
    et momentum 12m-1m. Relatif à l'univers fourni (0 = pire, 100 = meilleur)."""
    cols = ["tstat_120j", "sharpe_6m", "mom_12m-1m_%"]
    return (df[cols].rank(pct=True).mean(axis=1) * 100).round(0)


def compare_trends(series: dict) -> pd.DataFrame:
    """series : {symbole: DataFrame/Series de clôtures ou DataFrame avec colonnes
    'close' (+ optionnel 'high', 'low')}. Retourne un tableau trié par score."""
    rows = {}
    for symbol, data in series.items():
        try:
            if isinstance(data, pd.Series):
                rows[symbol] = trend_metrics(data)
            else:
                rows[symbol] = trend_metrics(data["close"], data.get("high"), data.get("low"))
        except Exception as err:
            print(f"trend {symbol}: {err}")
    df = pd.DataFrame.from_dict(rows, orient="index")
    if df.empty:
        return df
    df.insert(0, "score", trend_score(df))
    return df.sort_values("score", ascending=False)

TREND_COLUMNS = ["score", "regime", "tstat_120j", "r2_120j", "pente_120j_%an", "mom_3m_%", "mom_6m_%",
                 "mom_12m-1m_%", "sharpe_6m", "dist_mm200_%"]

# Mémo affiché sous les tableaux : (titre, liste ordonnée ?, éléments)
HELP_SECTIONS = [
    ("Tableau de tendances", False, [
        "tstat_120j : le plus fiable. > +2 tendance haussière nette, < −2 baissière, entre les deux = bruit. "
        "Comparable d'un actif à l'autre.",
        "r2_120j : proche de 1 = tendance propre ; proche de 0 = cours chaotique malgré une pente forte.",
        "mom_*m / sharpe_6m : le Sharpe 6m mesure un momentum « de qualité » (peu de volatilité). "
        "mom_12m-1m = momentum classique sans l'effet de rebond du dernier mois.",
        "dist_mm200_% : très positif = actif étiré (risque de repli) ; très négatif = sous pression.",
        "regime : « Transition » = cours et MM200 se contredisent.",
        "score : relatif aux symboles comparés (100 = meilleur de la liste, pas « bonne tendance »). "
        "À lire avec la t-stat : si tout est baissier, le meilleur score reste 100.",
    ]),
    ("Ruptures (regime_depuis)", False, [
        "Date où le rendement moyen a changé de façon significative.",
        "Un seul segment = aucun changement net détecté, pas absence de tendance.",
        "Détectée avec retard (≥ 40 jours de données) : pas un signal d'entrée.",
    ]),
    ("Backtest", False, [
        "Drawdown : l'intérêt principal du signal MM200 est de réduire le pire repli.",
        "CAGR : souvent égal ou inférieur au buy & hold (sorties sur des replis vite repris).",
        "hit_rate ≈ base_rate : le signal ne prédit pas la direction à 21 jours ; "
        "c'est un filtre de risque, pas un outil de timing.",
        "Sharpe : un gain n'est significatif qu'avec assez de trades.",
    ]),
    ("Limites", False, [
        "Peu de cycles sur ~6 ans, un seul actif ne se généralise pas.",
        "Paramètres (MM200, 120 j) volontairement non optimisés pour éviter le surapprentissage.",
        "Dividendes, fiscalité et change ignorés. Ce n'est pas un conseil d'investissement.",
    ]),
    ("Usage", True, [
        "Classer par t-stat 120j et vérifier la cohérence avec régime et momentum 12m-1m.",
        "Quand les trois concordent, la tendance est solide.",
        "Utiliser le signal MM200 pour limiter le risque, pas pour accroître le rendement.",
    ]),
]


def score_color(score) -> str:
    """Dégradé rouge (0) -> jaune (50) -> vert (100), semi-transparent."""
    if score is None or pd.isna(score):
        return "transparent"
    hue = max(0, min(100, score)) * 1.2
    return f"hsla({hue:.0f}, 65%, 38%, 0.55)"


def build_trend_tables(closes: dict):
    """Retourne (tableau de tendances, tableau de backtest) pour {symbole: Series}."""
    df = compare_trends(closes)[TREND_COLUMNS].round(2)
    df["regime_depuis"] = [
        (lambda b: b["debut"].iloc[-1].strftime("%Y-%m-%d") if len(b) else "n/a")(detect_breaks(closes[s]))
        for s in df.index
    ]
    bt = backtest_table({s: closes[s] for s in df.index})
    return df, bt


# --- Détection de ruptures de tendance (segmentation binaire, numpy pur) ---

def _best_split(cs: np.ndarray, start: int, end: int, min_size: int):
    """Meilleur point de coupure d'un segment [start, end) pour un changement de moyenne.
    Gain = réduction de la somme des carrés des écarts."""
    n = end - start
    if n < 2 * min_size:
        return None, 0.0
    k = np.arange(start + min_size, end - min_size + 1)
    total = cs[end] - cs[start]
    left_sum = cs[k] - cs[start]
    right_sum = total - left_sum
    left_n = k - start
    right_n = end - k
    # SSR(segment) - SSR(gauche) - SSR(droite) = somme des moyennes pondérées
    gain = left_sum ** 2 / left_n + right_sum ** 2 / right_n - total ** 2 / n
    i = int(np.argmax(gain))
    return int(k[i]), float(gain[i])


def detect_breaks(close: pd.Series, min_size: int = 40, penalty_factor: float = 1.5) -> pd.DataFrame:
    """Segmente l'historique en régimes de rendement moyen distincts.

    Coupe récursivement tant que le gain dépasse penalty_factor * var * log(n)
    (facteur 1.5 calibré sur du bruit à queues épaisses : ~1 segment en moyenne).
    Retourne un DataFrame par segment : début, fin, jours, rendement annualisé (%),
    volatilité annualisée (%) et label (Haussier / Baissier / Range).
    """
    close = close.dropna().astype(float)
    close = close[close > 0]
    rets = np.log(close).diff().dropna()
    n = len(rets)
    cols = ["debut", "fin", "jours", "rendement_%an", "vol_%an", "regime"]
    if n < 2 * min_size:
        return pd.DataFrame(columns=cols)

    values = rets.to_numpy()
    cs = np.concatenate([[0.0], np.cumsum(values)])
    penalty = penalty_factor * values.var() * np.log(n)

    bounds = [0, n]
    stack = [(0, n)]
    while stack:
        s, e = stack.pop()
        k, gain = _best_split(cs, s, e, min_size)
        if k is not None and gain > penalty:
            bounds.append(k)
            stack += [(s, k), (k, e)]
    bounds = sorted(set(bounds))

    rows = []
    for s, e in zip(bounds[:-1], bounds[1:]):
        seg = values[s:e]
        ann_ret = (np.exp(seg.mean() * TRADING_DAYS) - 1) * 100
        ann_vol = seg.std() * np.sqrt(TRADING_DAYS) * 100
        t = seg.mean() / (seg.std() / np.sqrt(len(seg))) if seg.std() > 0 else 0
        label = "Haussier" if t > 1.5 else "Baissier" if t < -1.5 else "Range"
        rows.append({
            "debut": rets.index[s], "fin": rets.index[e - 1], "jours": e - s,
            "rendement_%an": round(ann_ret, 1), "vol_%an": round(ann_vol, 1), "regime": label,
        })
    return pd.DataFrame(rows, columns=cols)


# --- Backtest walk-forward du signal de tendance ---

def _perf_stats(rets: pd.Series) -> dict:
    rets = rets.dropna()
    if len(rets) < 2:
        return {"cagr_%": np.nan, "vol_%": np.nan, "sharpe": np.nan, "maxdd_%": np.nan}
    equity = (1 + rets).cumprod()
    years = len(rets) / TRADING_DAYS
    vol = rets.std() * np.sqrt(TRADING_DAYS)
    return {
        "cagr_%": (equity.iloc[-1] ** (1 / years) - 1) * 100,
        "vol_%": vol * 100,
        "sharpe": rets.mean() * TRADING_DAYS / vol if vol > 0 else np.nan,
        "maxdd_%": (equity / equity.cummax() - 1).min() * 100,
    }


def trend_signal(close: pd.Series, method: str = "ma200", window: int = 120) -> pd.Series:
    """Signal 0/1 calculé uniquement à partir des données passées.
    method : 'ma200' (cours > MM200) ou 'slope' (pente log-linéaire `window` jours > 0
    avec t-stat > 2)."""
    if method == "ma200":
        return (close > close.rolling(200).mean()).astype(float).where(close.rolling(200).count() == 200)
    if method == "slope":
        logp = np.log(close)
        x = np.arange(window, dtype=float)
        xc = x - x.mean()
        sxx = float(np.sum(xc ** 2))

        def tstat(y):
            slope = np.dot(xc, y - y.mean()) / sxx
            resid = y - y.mean() - slope * xc
            se = np.sqrt(np.sum(resid ** 2) / (window - 2) / sxx)
            return slope / se if se > 0 else 0.0

        t = logp.rolling(window).apply(tstat, raw=True)
        return (t > 2).astype(float).where(t.notna())
    raise ValueError(f"méthode inconnue : {method}")


def backtest_trend(close: pd.Series, method: str = "ma200", window: int = 120,
                   cost_bps: float = 10.0, horizon: int = MONTH_DAYS) -> dict:
    """Backtest du signal de tendance vs buy & hold.

    - Le signal de la veille est appliqué au rendement du jour (pas de look-ahead).
    - cost_bps : coût par changement de position (aller simple).
    - hit_rate : % de fois où signal=1 a été suivi d'un rendement positif sur `horizon` jours,
      à comparer à base_rate (même stat sans filtre, toutes dates confondues).
    """
    close = close.dropna().astype(float)
    close = close[close > 0]
    rets = close.pct_change()
    sig = trend_signal(close, method, window)
    pos = sig.shift(1)
    valid = pos.notna()
    trades = pos[valid].diff().abs().fillna(0)
    strat = (pos * rets - trades * cost_bps / 10000)[valid]
    bh = rets[valid]

    fwd = close.shift(-horizon) / close - 1
    mask = sig.notna() & fwd.notna()
    on = mask & (sig == 1)
    return {
        "strategie": _perf_stats(strat),
        "buy_hold": _perf_stats(bh),
        "expo_%": float(pos[valid].mean() * 100),
        "nb_trades": int(trades.sum()),
        "hit_rate_%": float((fwd[on] > 0).mean() * 100) if on.any() else np.nan,
        "base_rate_%": float((fwd[mask] > 0).mean() * 100) if mask.any() else np.nan,
    }


def backtest_table(series: dict, method: str = "ma200", **kwargs) -> pd.DataFrame:
    """Résumé du backtest pour plusieurs symboles ({symbole: Series de clôtures})."""
    rows = {}
    for symbol, close in series.items():
        try:
            r = backtest_trend(close, method=method, **kwargs)
            rows[symbol] = {
                "cagr_strat_%": r["strategie"]["cagr_%"], "cagr_bh_%": r["buy_hold"]["cagr_%"],
                "sharpe_strat": r["strategie"]["sharpe"], "sharpe_bh": r["buy_hold"]["sharpe"],
                "maxdd_strat_%": r["strategie"]["maxdd_%"], "maxdd_bh_%": r["buy_hold"]["maxdd_%"],
                "expo_%": r["expo_%"], "nb_trades": r["nb_trades"],
                "hit_rate_%": r["hit_rate_%"], "base_rate_%": r["base_rate_%"],
            }
        except Exception as err:
            print(f"backtest {symbol}: {err}")
    return pd.DataFrame.from_dict(rows, orient="index").round(2)
