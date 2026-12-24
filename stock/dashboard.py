import os
from os import getenv

import dash
from dash import html
from dash import dcc
import dash_daq as daq

from finance import StockAPI, FearGreed
from forecast import Forecast
from offline import render_html_index, render_trend_section
from trend import build_trend_tables, score_color, HELP_SECTIONS

to_html = os.getenv('OFFLINE', 'false') == 'true'
DARKLY = "https://cdn.jsdelivr.net/npm/bootswatch@5.3.8/dist/darkly/bootstrap.min.css"
app = dash.Dash(
    external_stylesheets=[DARKLY],
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1, viewport-fit=cover"}],
)

START_DATE = "2020-01-01"

PERIODS = 90
SYMBOLS = {
    'my': [
        "NVDA",
        "ACA.PA",
        "CSPX.AS",
        "CNDX.AS",
        "CW8.PA",
        "ACWI.PA",
        "DBMFE.PA",
        "STAW.MI",
        "GOLD.MI",
        "^SPX",
        "^NDX",
        "GC=F",
        "CL=F",
        "EURUSD=X",
        "BTC-USD"
    ],
    'dad': [
        "XGSD.DE",
        "WINC.DE",
        "EMHD.PA",
        "TDIV.AS",
        "CSW.PA",
        "IQQ0.DE"
    ]
}

stocks = StockAPI().get_stock_figures(
    symbols=SYMBOLS.get('my'),
    start_date=START_DATE,
    periods=PERIODS,
    to_html=to_html
)
dad_stocks = StockAPI().get_stock_figures(
    symbols=SYMBOLS.get('dad'),
    start_date=START_DATE,
    periods=PERIODS,
    to_html=to_html
)


def load_closes(symbols):
    api = StockAPI()
    closes = {}
    for symbol in symbols:
        try:
            _, data = api.get_stock_data(symbol=symbol, start_date=START_DATE)
            if data.empty:
                print(f"trend {symbol}: aucune donnée, ignoré")
                continue
            closes[symbol] = data.set_index("ds")["y"]
        except Exception as err:
            print(f"trend {symbol}: {err}")
    return closes


def _table(df, scores):
    """Tableau dont chaque ligne est colorée selon le score du symbole (1ère colonne = symbole).
    Défilement horizontal sur mobile, colonne symbole figée."""

    def row(values):
        color = score_color(scores.get(values[0]))
        style = {"backgroundColor": color, "color": "#fff"}
        first = {"color": "#fff", "background": f"linear-gradient({color}, {color}), #0e1117"}
        return html.Tr([html.Td(v, style=first if i == 0 else style) for i, v in enumerate(values)])

    return html.Div(html.Table(
        [html.Thead(html.Tr([html.Th(c) for c in df.columns]))] +
        [html.Tbody([row(list(r)) for r in df.itertuples(index=False)])],
        className="table table-sm trend-table"
    ), className="table-responsive")


def build_trend_table(trend_df, backtest_df):
    scores = trend_df["score"].to_dict()
    help_children = []
    for title, ordered, items in HELP_SECTIONS:
        help_children += [html.H6(title), (html.Ol if ordered else html.Ul)([html.Li(i) for i in items])]
    return html.Div([
        html.H5("Comparaison des tendances (score relatif à l'univers, 100 = meilleure tendance)"),
        _table(trend_df.reset_index(names="symbole"), scores),
        html.H5("Backtest du signal cours > MM200 (coûts 10 bps) vs buy & hold", className="mt-4"),
        html.Div("Couleur de ligne = score de tendance du symbole.", className="text-muted small mb-1"),
        _table(backtest_df.reset_index(names="symbole"), scores),
        html.Details([
            html.Summary("Comment lire ces tableaux (mémo)", className="h6"),
            html.Div(help_children, className="small text-muted"),
        ], className="mt-3"),
    ], className="col-12 mb-4")


trend_df, backtest_df = build_trend_tables(load_closes(SYMBOLS.get('my') + SYMBOLS.get('dad')))
trend_table = build_trend_table(trend_df, backtest_df)

fear_greed = FearGreed(start_date=START_DATE)
vix_data = fear_greed.format_indice_data(indice_name="market_volatility_vix")
vix_forecast = Forecast().render_figure(symbol="VIX", data=vix_data, periods=PERIODS)

stocks.append(
    html.Div(children=[
        dcc.Graph(id=f'forecast-vix', figure=vix_forecast)
    ], className='col-md-6')
)

fear_greed_gauge = html.Div([
    daq.Gauge(
        value=fear_greed.fear_and_greed_score,
        label=fear_greed.fear_and_greed_rating.upper(),
        max=100,
        min=0,
        showCurrentValue=True,
        color={"gradient": True, "ranges": {"red": [0, 25], "yellow": [25, 75], "green": [75, 100]}},
    )
], className="col-md-4")

fear_and_greed_previous = html.Div([
    html.H4(
        ["Previous Close", html.Span(fear_greed.fear_and_greed_previous_close, className="ms-1 badge bg-secondary")]),
    html.H4(
        ["Previous 1 week", html.Span(fear_greed.fear_and_greed_previous_1_week, className="ms-1 badge bg-secondary")]),
    html.H4(["Previous 1 month",
             html.Span(fear_greed.fear_and_greed_previous_1_month, className="ms-1 badge bg-secondary")]),
    html.H4(
        ["Previous 1 year", html.Span(fear_greed.fear_and_greed_previous_1_year, className="ms-1 badge bg-secondary")]),
], className="col-md-4")

app.layout = html.Div([
    html.Div(
        [html.Div(className="col-md-4"), fear_greed_gauge, fear_and_greed_previous, html.Div(className="col-md-4")],
        className="row"
    ),
    html.Div(stocks, id="stocks", className="row"),
    html.Div(dad_stocks, id="dad-stocks", className="row"),
    html.Div(trend_table, className="row"),
], className="container-fluid")

if __name__ == '__main__':

    if to_html:
        print("OFFLINE")
        with open("dashboard.html", "w", encoding="utf-8") as f:
            f.write(render_html_index(symbols=SYMBOLS.get('my') + SYMBOLS.get('dad'),
                                      trend_html=render_trend_section(trend_df, backtest_df)))
    else:
        app.run(debug=True if getenv("DEBUG") else False)
