from datetime import datetime, timezone
from html import escape

from trend import HELP_SECTIONS, score_color


def _html_table(df, scores):
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    rows = "".join(
        f'<tr style="--row:{score_color(scores.get(r[0]))};background:var(--row)">'
        + "".join(f"<td>{escape(str(v))}</td>" for v in r) + "</tr>"
        for r in df.itertuples(index=False)
    )
    return (f'<div class="table-wrap"><table class="trend"><thead><tr>{head}</tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')


def render_trend_section(trend_df, backtest_df) -> str:
    """Section statique : tableaux de tendances/backtest (lignes colorées par score) + mémo."""
    scores = trend_df["score"].to_dict()
    help_html = "".join(
        f"<h4>{escape(title)}</h4><{'ol' if ordered else 'ul'}>"
        + "".join(f"<li>{escape(i)}</li>" for i in items)
        + f"</{'ol' if ordered else 'ul'}>"
        for title, ordered, items in HELP_SECTIONS
    )
    return (
        '<section class="trend-section">'
        "<h3>Comparaison des tendances (score relatif à l'univers, 100 = meilleure tendance)</h3>"
        f"{_html_table(trend_df.reset_index(names='symbole'), scores)}"
        "<h3>Backtest du signal cours &gt; MM200 (coûts 10 bps) vs buy &amp; hold</h3>"
        '<p class="note">Couleur de ligne = score de tendance du symbole.</p>'
        f"{_html_table(backtest_df.reset_index(names='symbole'), scores)}"
        f"<details><summary>Comment lire ces tableaux (mémo)</summary>{help_html}</details>"
        "</section>"
    )


def render_html_index(symbols: list = None, trend_html: str = ""):
    # Générer les divs placeholder pour chaque symbole
    divs = "\n".join(
        f'    <div class="chart-cell" id="chart-{symbol.replace(".", "-").replace("=", "-").replace("^", "_")}" '
        f'data-src="offline/{symbol}.html"></div>'
        for symbol in symbols
    )

    timestamp = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S %Z")

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
  <title>Dashboard</title>
  <script src="https://cdn.plot.ly/plotly-4.0.0.min.js"></script>
  <link rel="icon" href="https://avatars.githubusercontent.com/u/5997976?v=4">
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: #0e1117;
      color: #c9d1d9;
      font-family: Arial, Helvetica, sans-serif;
      padding: 1rem;
    }}
    header {{
      text-align: center;
      padding: 0.8rem 0 1.2rem;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 0.75rem;
    }}
    .chart-cell {{
      background: #161b22;
      border: 1px solid rgba(255,255,255,0.06);
      border-radius: 10px;
      overflow: hidden;
      min-height: 500px;
      position: relative;
    }}
    @media (max-width: 900px) {{
      body {{ padding: 0.5rem; padding-left: max(0.5rem, env(safe-area-inset-left));
              padding-right: max(0.5rem, env(safe-area-inset-right)); }}
      header h2 {{ font-size: 0.95rem; }}
      .grid {{ grid-template-columns: 1fr; gap: 0.5rem; }}
      .chart-cell {{ min-height: 420px; border-radius: 8px; }}
      .trend-section h3 {{ font-size: 1rem; }}
      table.trend {{ font-size: 0.75rem; }}
      table.trend th, table.trend td {{ padding: 0.3rem 0.45rem; }}
      .trend-section summary {{ padding: 0.5rem 0; }}
      .chart-cell .gtitle {{ font-size: 13px !important; }}
      .chart-cell .legendtext {{ font-size: 9px !important; }}
      .chart-cell .rangeslider-container {{ display: none; }}
      .chart-cell .rangeselector text {{ font-size: 10px !important; }}
      .chart-cell .modebar {{ display: none; }}
    }}
    .table-wrap {{ overflow-x: auto; -webkit-overflow-scrolling: touch; border-radius: 8px; }}
    table.trend {{ white-space: nowrap; }}
    /* Colonne symbole figée pendant le défilement horizontal */
    table.trend th:first-child, table.trend td:first-child {{
      position: sticky; left: 0; font-weight: bold; z-index: 1;
    }}
    table.trend th:first-child {{ background: #0e1117; }}
    table.trend td:first-child {{ background: linear-gradient(var(--row), var(--row)), #0e1117; }}
    .trend-section {{ margin-top: 1.5rem; }}
    .trend-section h3 {{ margin: 1rem 0 0.5rem; }}
    .trend-section .note {{ font-size: 0.8rem; color: #8b949e; margin-bottom: 0.4rem; }}
    table.trend {{ border-collapse: collapse; width: 100%; font-size: 0.85rem; color: #fff; }}
    table.trend th {{ text-align: left; padding: 0.35rem 0.6rem; border-bottom: 1px solid rgba(255,255,255,0.2); color: #c9d1d9; }}
    table.trend td {{ padding: 0.3rem 0.6rem; }}
    .trend-section details {{ margin-top: 1rem; font-size: 0.85rem; color: #8b949e; }}
    .trend-section summary {{ cursor: pointer; font-size: 1rem; color: #c9d1d9; }}
    .trend-section h4 {{ margin: 0.8rem 0 0.2rem; color: #c9d1d9; }}
    .trend-section ul, .trend-section ol {{ padding-left: 1.4rem; }}
    /* Spinner de chargement */
    .chart-cell:empty::after {{
      content: '';
      position: absolute;
      top: 50%; left: 50%;
      width: 28px; height: 28px;
      margin: -14px 0 0 -14px;
      border: 3px solid rgba(255,255,255,0.08);
      border-top-color: #58a6ff;
      border-radius: 50%;
      animation: spin .7s linear infinite;
    }}
    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
    /* Plotly chart remplit sa cellule */
    .chart-cell .plotly-graph-div {{
      width: 100% !important;
      height: 100% !important;
    }}
  </style>
</head>
<body>
  <header>
    <h2>Dernière mise à jour : {timestamp}</h2>
  </header>
  <div class="grid">
{divs}
  </div>
{trend_html}

  <script>
    /**
     * Charge chaque fichier HTML Plotly via fetch() et l'injecte dans le DOM.
     * Plotly.js est déjà chargé globalement dans le <head>, donc on ignore les
     * scripts src et on ne réinjecte que les scripts inline (Plotly.newPlot, etc.).
     */
    document.querySelectorAll('.chart-cell[data-src]').forEach(cell => {{
      fetch(cell.dataset.src)
        .then(r => r.text())
        .then(html => {{
          const doc = new DOMParser().parseFromString(html, 'text/html');
          const content = doc.body || doc.documentElement;

          // Injecter les éléments non-script
          cell.innerHTML = content.innerHTML;

          // Réinjecter uniquement les scripts inline (pas les src externes)
          content.querySelectorAll('script').forEach(oldScript => {{
            if (oldScript.src) return; // Plotly.js déjà chargé, on skip
            const s = document.createElement('script');
            s.textContent = oldScript.textContent;
            cell.appendChild(s);
          }});
        }})
        .catch(() => {{
          cell.innerHTML = '<p style="color:#f85149;padding:1rem;">Erreur de chargement</p>';
        }});
    }});
  </script>
</body>
</html>"""
