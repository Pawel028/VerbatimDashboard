"""Plotly Dash dashboard. Run:  voc dashboard   (http://127.0.0.1:8050)

Pages follow the Dashboard Spec sheet: Overview, Pain Points, Likes & Dislikes, Dimensions,
Topics, Verbatims. Global filters on top; clicking a bar, cell or tile drills into the
matching verbatims. Reads through the same analytics layer as the API.
"""
from __future__ import annotations

import time
from datetime import date, timedelta

import dash
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dash_table, dcc, html

from voc.analytics import metrics as M
from voc.analytics.data import Filters, apply_filters, load_frames
from voc.analytics.export import to_csv
from voc.genai import agents, llm
from voc.nlp.clean import text_only
from voc.nlp.keywords import top_phrases
from voc.nlp.pipeline import tenant_taxonomy
from voc.security.dashboard_login import llm_allowed, protect, tenant_visible
from voc.settings import get_settings
from voc.storage import repository as repo
from voc.storage.db import init_db

# Colour roles (dataviz reference palette): sentiment is diverging blue <-> gray <-> red.
POS, NEU, NEG = "#2370cd", "#9c9c9c", "#dc3c3d"
VOLUME = "#6a4ce2"
SENT_COLORS = {"positive": POS, "neutral": NEU, "negative": NEG}
DIVERGING = [[0, NEG], [0.5, "#efefef"], [1, POS]]
FONT = dict(family='system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans Devanagari", sans-serif',
            size=12, color="#191919")

_cache: dict[str, tuple[float, tuple]] = {}


def frames(tenant_id: str):
    if not tenant_visible(tenant_id):
        raise dash.exceptions.PreventUpdate  # never serve a tenant this dashboard may not show
    hit = _cache.get(tenant_id)
    if hit and time.time() - hit[0] < 30:
        return hit[1]
    eng = init_db()
    data = (*load_frames(eng, tenant_id), tenant_taxonomy(eng, tenant_id))
    _cache[tenant_id] = (time.time(), data)
    return data


def _use_llm() -> bool:
    return llm.enabled() and llm_allowed()


def base_layout(fig: go.Figure, height: int = 320, **kw) -> go.Figure:
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=8, r=8, t=8, b=8), font=FONT,
                      hoverlabel=dict(font=FONT, bgcolor="white"), bargap=0.35, **kw)
    fig.update_xaxes(showgrid=False, linecolor="#d0d0d0")
    fig.update_yaxes(gridcolor="#eeeeee", zeroline=False)
    return fig


def empty_fig(msg: str = "No data for these filters", height: int = 260) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color="#666", size=13))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return base_layout(fig, height)


def card(title: str, sub: str, *children) -> html.Div:
    return html.Div([html.H3(title), html.Div(sub, className="sub"), *children], className="card")


def fmt(v, suffix=""):
    return "–" if v is None else f"{v:,.1f}{suffix}" if isinstance(v, float) else f"{v:,}{suffix}"


def fmt_delta(d, suffix="", invert=False):
    if d is None:
        return "no previous period"
    arrow = "▲" if d > 0 else "▼" if d < 0 else "■"
    good = (d < 0) if invert else (d > 0)
    word = "better" if good else "worse" if d != 0 else "flat"
    return f"{arrow} {abs(d):,.1f}{suffix} vs previous period ({word})"


def create_app() -> dash.Dash:
    settings = get_settings()
    eng = init_db()
    tenants = [t for t in repo.list_tenants(eng) if tenant_visible(t["tenant_id"])]
    options = [{"label": t["name"], "value": t["tenant_id"]} for t in tenants]
    default_tenant = settings.default_tenant if any(t["tenant_id"] == settings.default_tenant for t in tenants) \
        else (tenants[0]["tenant_id"] if tenants else None)

    app = dash.Dash(__name__, title="Voice of Customer", suppress_callback_exceptions=True)
    protect(app.server)
    dd = lambda id_, ph, multi=True: dcc.Dropdown(id=id_, multi=multi, placeholder=ph)  # noqa: E731

    app.layout = html.Div([
        dcc.Store(id="drill"),
        dcc.Download(id="download"),
        html.Div([
            html.H1("Voice of Customer"),
            html.Div(dcc.Dropdown(id="tenant", options=options, value=default_tenant, clearable=False),
                     style={"minWidth": "280px"}),
            html.Span("LLM: on" if _use_llm() else "LLM: off (rule-based summaries)", className="muted"),
        ], className="header"),
        html.Div(id="banner"),
        html.Div([
            html.Div([html.Label("Date range"), dcc.DatePickerRange(id="dates", display_format="D MMM YYYY")]),
            html.Div([html.Label("Platform"), dd("f-platform", "All platforms")]),
            html.Div([html.Label("Language"), dd("f-language", "All languages")]),
            html.Div([html.Label("Dimension"), dd("f-dimension", "All dimensions")]),
            html.Div([html.Label("Trend by"), dcc.RadioItems(id="freq", value="W", inline=True,
                                                              options=[{"label": " Day ", "value": "D"},
                                                                       {"label": " Week ", "value": "W"},
                                                                       {"label": " Month", "value": "M"}])]),
            html.Button("Clear drill-down", id="v-clear", className="btn", n_clicks=0),
        ], className="filters"),
        dcc.Tabs(id="tabs", value="overview", children=[
            dcc.Tab(label="Overview", value="overview"),
            dcc.Tab(label="Pain points", value="pain"),
            dcc.Tab(label="Likes & dislikes", value="likes"),
            dcc.Tab(label="Dimensions", value="dims"),
            dcc.Tab(label="Topics", value="topics"),
            dcc.Tab(label="Verbatims", value="verbatims"),
        ]),
        html.Div(id="page", className="page"),
    ])

    # ---- tenant -> filter options -------------------------------------------------------------
    @app.callback(Output("f-platform", "options"), Output("f-language", "options"),
                  Output("f-dimension", "options"), Output("dates", "start_date"), Output("dates", "end_date"),
                  Output("dates", "min_date_allowed"), Output("dates", "max_date_allowed"), Output("banner", "children"),
                  Output("f-platform", "value"), Output("f-language", "value"), Output("f-dimension", "value"),
                  Input("tenant", "value"))
    def on_tenant(tenant_id):
        if not tenant_id:
            return [], [], [], None, None, None, None, html.Div("No tenants yet: run `voc seed-demo`.", className="banner"), [], [], []
        v, _, _, tax = frames(tenant_id)
        lo, hi = (v["date"].min(), v["date"].max()) if len(v) else (date.today(), date.today())
        start = max(lo, hi - timedelta(days=59))
        t = next((x for x in repo.list_tenants(init_db()) if x["tenant_id"] == tenant_id), {})
        banner = None
        if t.get("is_synthetic"):
            banner = html.Div("SYNTHETIC DEMO DATA: this tenant is a fictional restaurant chain generated for "
                              "testing. None of these comments are real.", className="banner")
        elif len(v) < 50:
            banner = html.Div(f"Only {len(v)} comments for this tenant, so trends, topics and scores are not "
                              "reliable yet.", className="banner")
        opts = lambda s: [{"label": x, "value": x} for x in sorted(s.dropna().unique())]  # noqa: E731
        return (opts(v["platform"]), opts(v["language"]),
                [{"label": x, "value": x} for x in tax.top_level + ["Unclassified"]],
                start, hi, lo, hi, banner, [], [], [])

    def current(tenant_id, start, end, platforms, languages, dimensions):
        v, d, t, tax = frames(tenant_id)
        s = date.fromisoformat(start[:10]) if start else None
        e = date.fromisoformat(end[:10]) if end else None
        f = Filters(s, e, platforms or [], languages or [], dimensions or [])
        cur = apply_filters(v, f)
        ps, pe = M.previous_period(v, s, e)
        prev = apply_filters(v, Filters(ps, pe, f.platforms, f.languages, f.dimensions)) if ps else None
        return v, cur, prev, t, tax

    # ---- page router ----------------------------------------------------------------------------
    @app.callback(Output("page", "children"),
                  Input("tabs", "value"), Input("tenant", "value"), Input("dates", "start_date"),
                  Input("dates", "end_date"), Input("f-platform", "value"), Input("f-language", "value"),
                  Input("f-dimension", "value"), Input("freq", "value"), State("drill", "data"))
    def render(tab, tenant_id, start, end, platforms, languages, dims, freq, drill):
        if not tenant_id:
            return html.Div("No data yet.", className="muted")
        v, cur, prev, t, tax = current(tenant_id, start, end, platforms, languages, dims)
        if tab == "overview":
            return overview(cur, prev, tax, freq)
        if tab == "pain":
            return pain_page(cur, prev, t)
        if tab == "likes":
            return likes_page(cur)
        if tab == "dims":
            return dims_page(cur, prev, tax)
        if tab == "topics":
            return topics_page(cur, prev, t)
        return verbatim_page(cur, drill)

    # ---- drill-down: any chart click -> verbatims ------------------------------------------------
    @app.callback(Output("drill", "data"), Output("tabs", "value"),
                  Input({"type": "drill-graph", "id": dash.ALL}, "clickData"),
                  Input({"type": "drill-tile", "id": dash.ALL}, "n_clicks"),
                  Input("tabs", "value"), Input("v-clear", "n_clicks"),
                  prevent_initial_call=True)
    def drill(clicks, tiles, tab, clear):
        trig = ctx.triggered_id
        if trig == "tabs":  # leaving the explorer resets the drill-down
            return (None if tab != "verbatims" else dash.no_update), dash.no_update
        if trig == "v-clear":
            return None, dash.no_update
        if not trig or not ctx.triggered[0]["value"]:
            return dash.no_update, dash.no_update
        if trig["type"] == "drill-tile":
            return {"sentiment": "negative"} if trig["id"] == "neg" else {}, "verbatims"
        pt = ctx.triggered[0]["value"]["points"][0]
        custom = pt.get("customdata")
        if isinstance(custom, list):
            custom = custom[0]
        data = {}
        if trig["id"] in ("pain", "topics-neg"):
            data = {"topic_id": custom, "sentiment": "negative"}
        elif trig["id"] == "topics":
            data = {"topic_id": custom}
        elif trig["id"] == "likes":
            data = {"dimension": pt.get("y"), "sentiment": "positive" if pt.get("x", 0) > 0 else "negative"}
        elif trig["id"] == "heat":
            data = {"dimension": pt.get("y")}
        elif trig["id"] == "platform":
            data = {"platform": pt.get("x")}
        elif trig["id"] == "trend":
            data = {"sentiment": pt.get("customdata") if isinstance(pt.get("customdata"), str) else None}
        return data, "verbatims"

    # ---- verbatim table filtering + export -------------------------------------------------------
    @app.callback(Output("vt", "data"), Output("vt-count", "children"),
                  Input("v-search", "value"), Input("v-sentiment", "value"), Input("v-intent", "value"),
                  Input("v-clear", "n_clicks"),
                  State("tenant", "value"), State("dates", "start_date"), State("dates", "end_date"),
                  State("f-platform", "value"), State("f-language", "value"), State("f-dimension", "value"),
                  State("drill", "data"))
    def filter_table(search, sentiments, intents, clear, tenant_id, start, end, platforms, languages, dims, drill):
        _, cur, _, _, _ = current(tenant_id, start, end, platforms, languages, dims)
        if ctx.triggered_id == "v-clear":
            drill = None
        rows = drilled(cur, drill)
        rows = apply_filters(rows, Filters(sentiments=sentiments or [], intents=intents or [], search=search or ""))
        return table_rows(rows), f"{len(rows):,} comments"

    @app.callback(Output("download", "data"), Input("v-export", "n_clicks"),
                  State("tenant", "value"), State("dates", "start_date"), State("dates", "end_date"),
                  State("f-platform", "value"), State("f-language", "value"), State("f-dimension", "value"),
                  State("v-search", "value"), State("v-sentiment", "value"), State("v-intent", "value"),
                  State("drill", "data"), prevent_initial_call=True)
    def export(_, tenant_id, start, end, platforms, languages, dims, search, sentiments, intents, drill):
        _, cur, _, _, _ = current(tenant_id, start, end, platforms, languages, dims)
        rows = apply_filters(drilled(cur, drill), Filters(sentiments=sentiments or [], intents=intents or [],
                                                          search=search or ""))
        repo.audit(init_db(), tenant_id, "dashboard", "export_csv", f"rows={len(rows)}")
        return dict(content=to_csv(rows, mask=True), filename=f"verbatims_{tenant_id}_{date.today()}.csv")

    # ---- LLM summaries ---------------------------------------------------------------------------
    @app.callback(Output("summary", "children"), Input("summarise", "n_clicks"), State("summary-kind", "data"),
                  State("tenant", "value"), State("dates", "start_date"), State("dates", "end_date"),
                  State("f-platform", "value"), State("f-language", "value"), State("f-dimension", "value"),
                  prevent_initial_call=True)
    def summarise(_, kind, tenant_id, start, end, platforms, languages, dims):
        _, cur, prev, t, _ = current(tenant_id, start, end, platforms, languages, dims)
        return summary_block(tenant_id, kind, cur, prev, t)

    return app


# ---- pages -----------------------------------------------------------------------------------------

def overview(cur, prev, tax, freq):
    k = M.kpis(cur, prev, tax)
    d = k.get("delta", {})
    tiles = html.Div([
        tile("all", "Verbatims", fmt(k["volume"]), fmt_delta(d.get("volume"))),
        tile("nss", "Net Sentiment Score", fmt(k["nss"]), fmt_delta(d.get("nss"), " pts")),
        tile("neg", "% negative", fmt(k["pct_negative"], "%"), fmt_delta(d.get("pct_negative"), " pts", invert=True)),
        tile("rating", "Avg Google rating", fmt(k["avg_rating"]) + (f"  ({k['n_reviews']} reviews)" if k["n_reviews"] else ""),
             fmt_delta(d.get("avg_rating"))),
        tile("voc", "VoC index", fmt(k["voc_index"]), fmt_delta(d.get("voc_index"), " pts")),
    ], className="tiles")
    return html.Div([
        tiles,
        card("Sentiment over time", "Share of comments per period. Click a point to read those comments.",
             graph("trend", trend_fig(cur, freq))),
        html.Div([
            card("Where people are talking", "Comments by platform (bars) with Net Sentiment Score.",
                 graph("platform", platform_fig(cur))),
            card("Language mix", "Detected language of each comment.", dcc.Graph(figure=language_fig(cur),
                                                                              config={"displayModeBar": False})),
        ], className="grid2"),
    ])


def tile(id_, label, value, delta):
    return html.Div([html.Div(label, className="label"), html.Div(value, className="value"),
                     html.Div(delta, className="delta")], id={"type": "drill-tile", "id": id_}, className="tile",
                    n_clicks=0, title="Click to open the matching comments")


def graph(id_, fig):
    return dcc.Graph(id={"type": "drill-graph", "id": id_}, figure=fig, config={"displayModeBar": False})


def trend_fig(cur, freq):
    g = M.sentiment_trend(cur, freq)
    if g.empty:
        return empty_fig()
    fig = go.Figure()
    for s in ("positive", "neutral", "negative"):
        sub = g[g["sentiment"] == s]
        fig.add_trace(go.Scatter(x=sub["period"], y=sub["share"], name=s.title(), mode="lines+markers",
                                 line=dict(color=SENT_COLORS[s], width=2), marker=dict(size=8),
                                 customdata=[s] * len(sub),
                                 hovertemplate="%{x|%d %b %Y}<br>" + s + ": %{y:.0f}% (%{text} comments)<extra></extra>",
                                 text=sub["count"]))
    base_layout(fig, 300, hovermode="x unified", legend=dict(orientation="h", y=1.1, x=0))
    fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    return fig


def platform_fig(cur):
    g = M.platform_split(cur)
    if g.empty:
        return empty_fig()
    fig = go.Figure(go.Bar(x=g["platform"], y=g["volume"], marker=dict(color=VOLUME, cornerradius=4),
                           text=[f"NSS {n:+.0f}" if n is not None else "" for n in g["nss"]], textposition="outside",
                           hovertemplate="%{x}: %{y} comments<br>%{text}<extra></extra>"))
    base_layout(fig, 280)
    fig.update_yaxes(title_text="Comments")
    return fig


def language_fig(cur):
    if cur.empty:
        return empty_fig()
    names = {"en": "English", "hi": "Hindi (Devanagari)", "hi-Latn": "Hinglish", "emoji": "Emoji only",
             "hi-en": "Mixed script", "other": "Other", "und": "Unknown"}
    g = cur["language"].map(lambda x: names.get(x, x)).value_counts().sort_values()
    fig = go.Figure(go.Bar(x=g.values, y=g.index, orientation="h", marker=dict(color=VOLUME, cornerradius=4),
                           hovertemplate="%{y}: %{x} comments<extra></extra>"))
    return base_layout(fig, 280)


def pain_page(cur, prev, topics):
    p = M.pain_points(cur, topics, prev)
    if p.empty:
        fig = empty_fig("No negative comments for these filters")
    else:
        p = p.iloc[::-1]
        fig = go.Figure(go.Bar(
            x=p["severity"], y=p["topic_label"], orientation="h", marker=dict(color=NEG, cornerradius=4),
            customdata=p["topic_id"],
            text=[f"{n} negative · {g:+.0f}% vs prev" if pd.notna(g) else f"{n} negative"
                  for n, g in zip(p["negative"], p["negative_growth"])],
            textposition="outside", cliponaxis=False,
            hovertemplate="%{y}<br>Severity %{x}<br>%{text}<extra></extra>"))
        base_layout(fig, max(280, 36 * len(p) + 40))
        fig.update_layout(margin=dict(r=190))
        fig.update_xaxes(title_text="Severity = negative volume × (1 + growth)")
    return html.Div([
        card("Top pain points", "Topics ranked by negative volume and acceleration. Click a bar to read the comments.",
             graph("pain", fig)),
        insight_card("pain points", "pain_points"),
    ])


def likes_page(cur):
    g = M.likes_dislikes(cur, "dimension")
    if g.empty:
        fig = empty_fig("No comments mapped to dimensions")
    else:
        fig = go.Figure()
        fig.add_trace(go.Bar(y=g["dimension"], x=-g["negative"], name="Dislikes", orientation="h",
                             marker=dict(color=NEG, cornerradius=4), customdata=g["negative"],
                             hovertemplate="%{y}: %{customdata} negative<extra></extra>"))
        fig.add_trace(go.Bar(y=g["dimension"], x=g["positive"], name="Likes", orientation="h",
                             marker=dict(color=POS, cornerradius=4),
                             hovertemplate="%{y}: %{x} positive<extra></extra>"))
        base_layout(fig, max(260, 44 * len(g) + 60), barmode="relative", legend=dict(orientation="h", y=1.12, x=0))
        fig.update_xaxes(title_text="← dislikes · likes →", zeroline=True, zerolinecolor="#999")
    ph = top_phrases(cur["text"].fillna("").map(text_only), cur["sentiment"])
    return html.Div([
        card("What they love / dislike", "Positive vs negative comments per business dimension. Click to read them.",
             graph("likes", fig)),
        card("Words and phrases", "Phrases most typical of positive and negative comments (seen at least twice).",
             phrase_tables(ph)),
        insight_card("likes", "likes"),
    ])


def phrase_tables(ph: pd.DataFrame):
    if ph.empty:
        return html.Div("Not enough text yet.", className="muted")
    out = []
    for lab in ("positive", "negative"):
        sub = ph[ph["label"] == lab].head(12)
        out.append(html.Table([html.Tr([html.Th(f"{lab.title()} phrases"), html.Th("Count")])] +
                              [html.Tr([html.Td(r.phrase), html.Td(r.count)]) for r in sub.itertuples()]))
    return html.Div(out, className="phrases")


def dims_page(cur, prev, tax):
    sc = M.dimension_scorecard(cur, tax, prev)
    sc_disp = sc.assign(
        score=sc["score"].map(lambda x: "–" if pd.isna(x) else f"{x:+.0f}"),
        score_low_volume=sc["score_low_volume"].map(lambda x: "" if pd.isna(x) else f"{x:+.0f} (low volume)"),
        change=sc["change"].map(lambda x: "" if pd.isna(x) else f"{x:+.0f}"),
        alert=sc["alert"].map(lambda a: "⚠ above threshold" if a else ""),
        weight=sc["weight"].map(lambda w: f"{w:.0%}"))
    table = dash_table.DataTable(
        data=sc_disp.to_dict("records"),
        columns=[{"name": n, "id": i} for i, n in [
            ("dimension", "Dimension"), ("volume", "Comments"), ("score", "Score (NSS)"),
            ("score_low_volume", "Indicative"), ("change", "Change"), ("negative_share", "% negative"),
            ("alert_threshold", "Alert at %"), ("alert", "Alert"), ("weight", "Weight")]],
        style_cell={"fontFamily": FONT["family"], "fontSize": 13, "padding": "6px", "textAlign": "left"},
        style_header={"fontWeight": 600, "backgroundColor": "#f6f7f9"},
        style_data_conditional=[{"if": {"filter_query": '{alert} contains "above"', "column_id": "alert"},
                                 "color": NEG, "fontWeight": 600}])
    h = M.dimension_month_heatmap(cur, tax)
    if h.empty:
        hfig = empty_fig()
    else:
        pv = h.pivot(index="dimension", columns="period", values="nss")
        vol = h.pivot(index="dimension", columns="period", values="volume")
        hfig = go.Figure(go.Heatmap(z=pv.values, x=[p.strftime("%b %Y") for p in pv.columns], y=pv.index,
                                    zmin=-100, zmax=100, zmid=0, colorscale=DIVERGING, xgap=2, ygap=2,
                                    customdata=vol.values, colorbar=dict(title="NSS", thickness=10),
                                    hovertemplate="%{y} · %{x}<br>NSS %{z:.0f} (%{customdata} comments)<extra></extra>"))
        base_layout(hfig, max(240, 44 * len(pv) + 60))
    return html.Div([
        card("Dimension scorecard", f"Score = Net Sentiment Score of comments mapped to each dimension; shown "
             f"when at least {tax.min_volume_for_score} comments. Taxonomy version {tax.version}.", table),
        card("Dimension × month", "Net Sentiment Score per month (red = negative, blue = positive). Click a cell.",
             graph("heat", hfig)),
    ])


def topics_page(cur, prev, topics):
    tt = M.topic_table(cur, topics, prev)
    if tt.empty:
        return card("Topics", "", html.Div("No data.", className="muted"))
    tt = tt.copy()
    tt["nss_c"] = tt["nss"].fillna(0)
    fig = go.Figure(go.Treemap(
        labels=tt["topic_label"], parents=[""] * len(tt), values=tt["volume"], customdata=tt["topic_id"],
        marker=dict(colors=tt["nss_c"], colorscale=DIVERGING, cmin=-100, cmax=100, cmid=0,
                    colorbar=dict(title="NSS", thickness=10), line=dict(width=2, color="white")),
        text=[f"{v} comments · NSS {n:+.0f}" for v, n in zip(tt["volume"], tt["nss_c"])],
        texttemplate="<b>%{label}</b><br>%{text}", hovertemplate="%{label}<br>%{text}<extra></extra>",
        root_color="white"))
    base_layout(fig, 420)
    disp = tt.assign(keywords=tt["keywords"].map(lambda k: ", ".join(k[:6]) if isinstance(k, list) else ""),
                     nss=tt["nss"].map(lambda x: "–" if pd.isna(x) else f"{x:+.0f}"))
    table = dash_table.DataTable(
        data=disp[["topic_label", "volume", "share_of_voice", "nss", "negative", "keywords", "labeled_by"]].to_dict("records"),
        columns=[{"name": n, "id": i} for i, n in [("topic_label", "Topic"), ("volume", "Comments"),
                                                    ("share_of_voice", "Share of voice %"), ("nss", "NSS"),
                                                    ("negative", "Negative"), ("keywords", "Keywords"),
                                                    ("labeled_by", "Named by")]],
        sort_action="native", style_cell={"fontFamily": FONT["family"], "fontSize": 13, "padding": "6px",
                                          "textAlign": "left", "whiteSpace": "normal", "height": "auto"},
        style_header={"fontWeight": 600, "backgroundColor": "#f6f7f9"})
    return html.Div([card("Topic explorer", "Box size = comments; colour = Net Sentiment Score. Click a topic.",
                          graph("topics", fig)), card("All topics", "", table)])


def drilled(cur, drill):
    if not drill:
        return cur
    f = Filters(platforms=[drill["platform"]] if drill.get("platform") else [],
                dimensions=[drill["dimension"]] if drill.get("dimension") else [],
                sentiments=[drill["sentiment"]] if drill.get("sentiment") else [],
                topic_ids=[int(drill["topic_id"])] if drill.get("topic_id") is not None else [])
    return apply_filters(cur, f)


def table_rows(rows):
    r = rows.sort_values("created_at", ascending=False).head(2000)
    return [{"date": d.strftime("%Y-%m-%d %H:%M") if pd.notna(d) else "", "platform": p, "text": t,
             "rating": "" if pd.isna(ra) else int(ra), "sentiment": s, "intent": i, "language": lg,
             "dimensions": ", ".join(dm), "topic": tp, "reply": "↳ reply" if isinstance(par, str) and par else ""}
            for d, p, t, ra, s, i, lg, dm, tp, par in zip(r["created_at"], r["platform"], r["text"], r["rating"],
                                                            r["sentiment"], r["intent"], r["language"],
                                                            r["dimensions"], r["topic_label"], r["parent_id"])]


def verbatim_page(cur, drill):
    rows = drilled(cur, drill)
    drill_txt = ", ".join(f"{k}: {v}" for k, v in (drill or {}).items() if v is not None and k != "topic_id")
    if drill and drill.get("topic_id") is not None:
        label = cur.loc[cur["topic_id"] == int(drill["topic_id"]), "topic_label"]
        drill_txt = (drill_txt + ", " if drill_txt else "") + f"topic: {label.iloc[0] if len(label) else drill['topic_id']}"
    opts = lambda xs: [{"label": x.replace("_", " "), "value": x} for x in xs]  # noqa: E731
    return card("Verbatim explorer", "Every comment behind the charts. Exports mask emails, phone numbers and @handles.",
                html.Div([
                    dcc.Input(id="v-search", type="search", placeholder="Search text…", debounce=True,
                              style={"width": "260px", "padding": "6px"}),
                    html.Div(dcc.Dropdown(id="v-sentiment", multi=True, placeholder="Sentiment",
                                          options=opts(["positive", "neutral", "negative"])), style={"width": "220px"}),
                    html.Div(dcc.Dropdown(id="v-intent", multi=True, placeholder="Intent",
                                          options=opts(["pain_point", "dislike", "like", "praise", "suggestion",
                                                        "question", "other"])), style={"width": "260px"}),
                    html.Button("Export CSV", id="v-export", className="btn"),
                    html.Span(f"Drill-down: {drill_txt}" if drill_txt else "", className="muted"),
                    html.Span(id="vt-count", className="muted"),
                ], style={"display": "flex", "gap": "10px", "alignItems": "center", "flexWrap": "wrap",
                          "marginBottom": "10px"}),
                dash_table.DataTable(
                    id="vt", data=table_rows(rows), page_size=25, sort_action="native",
                    columns=[{"name": n, "id": i} for i, n in [
                        ("date", "Date (UTC)"), ("platform", "Platform"), ("text", "Comment"), ("rating", "★"),
                        ("sentiment", "Sentiment"), ("intent", "Intent"), ("language", "Lang"),
                        ("dimensions", "Dimensions"), ("topic", "Topic"), ("reply", "")]],
                    style_cell={"fontFamily": FONT["family"], "fontSize": 13, "padding": "6px", "textAlign": "left",
                                "whiteSpace": "normal", "height": "auto", "maxWidth": "420px"},
                    style_header={"fontWeight": 600, "backgroundColor": "#f6f7f9"},
                    style_data_conditional=[
                        {"if": {"filter_query": '{sentiment} = "negative"', "column_id": "sentiment"}, "color": NEG},
                        {"if": {"filter_query": '{sentiment} = "positive"', "column_id": "sentiment"}, "color": POS}]))


def insight_card(kind_label, kind):
    return card(f"Summary of {kind_label}",
                "Written by the LLM from the comments shown, each point cites real comments. "
                "Numbers come from the metric engine, not the LLM.",
                dcc.Store(id="summary-kind", data=kind),
                html.Button("Summarise", id="summarise", className="btn"),
                html.Div(id="summary", style={"marginTop": "10px"}))


def summary_block(tenant_id, kind, cur, prev, topics):
    want = "negative" if kind == "pain_points" else "positive"
    sub = cur[cur["sentiment"] == want]
    tt = M.topic_table(cur, topics, prev)
    top = tt.sort_values(want, ascending=False).head(8) if not tt.empty else tt
    facts = "\n".join(f"- topic '{r.topic_label}': {getattr(r, want)} {want} comments" for r in top.itertuples())
    text_of = dict(zip(sub["comment_id"], sub["text"]))
    points = (agents.summarise(tenant_id, kind.replace("_", " "), facts or "no data", list(text_of.items())[:60])
              if _use_llm() else [])
    if points:
        return html.Ul([html.Li([p["text"], html.Div(" · ".join(f"“{text_of.get(c, c)[:90]}”" for c in p["comment_ids"]),
                                                     className="cite")]) for p in points], className="insight")
    # Fallback without an LLM: top topics with two example comments each.
    items = []
    for r in top.head(5).itertuples():
        ex = sub[sub["topic_id"] == r.topic_id]["text"].head(2).tolist()
        if getattr(r, want):
            items.append(html.Li([f"{r.topic_label}: {getattr(r, want)} {want} comments",
                                  html.Div(" · ".join(f"“{e[:90]}”" for e in ex), className="cite")]))
    note = ("" if _use_llm() else "LLM summaries off on this dashboard: showing top topics with examples."
            if llm.enabled() else "LLM not configured (set ANTHROPIC_API_KEY): showing top topics with examples.")
    return html.Div([html.Div(note, className="muted"), html.Ul(items, className="insight")])


if __name__ == "__main__":
    create_app().run(debug=True)
