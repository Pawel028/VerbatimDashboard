"""KPI formulas (workbook 'KPIs' sheet, F032)."""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from voc.dimensions.taxonomy import Taxonomy


def nss(sent: pd.Series) -> float | None:
    """Net Sentiment Score = (positive - negative) / total x 100, neutral in denominator."""
    n = len(sent)
    if not n:
        return None
    return round(((sent == "positive").sum() - (sent == "negative").sum()) / n * 100, 1)


def pct_negative(sent: pd.Series) -> float | None:
    return round((sent == "negative").mean() * 100, 1) if len(sent) else None


def avg_rating(v: pd.DataFrame) -> tuple[float | None, int]:
    r = v.loc[v["platform"] == "google", "rating"].dropna()
    return (round(float(r.mean()), 2) if len(r) else None), int(len(r))


def previous_period(v_all: pd.DataFrame, start, end) -> tuple:
    if start is None or end is None:
        return None, None
    span = (end - start).days + 1
    return start - timedelta(days=span), start - timedelta(days=1)


def kpis(v: pd.DataFrame, v_prev: pd.DataFrame | None = None, taxonomy: Taxonomy | None = None,
         dims: pd.DataFrame | None = None) -> dict:
    rating, n_reviews = avg_rating(v)
    out = {"volume": int(len(v)), "nss": nss(v["sentiment"]), "pct_negative": pct_negative(v["sentiment"]),
           "avg_rating": rating, "n_reviews": n_reviews,
           "voc_index": voc_index(v, taxonomy) if taxonomy is not None else None}
    if v_prev is not None:
        prev_rating, _ = avg_rating(v_prev)
        prev = {"volume": int(len(v_prev)), "nss": nss(v_prev["sentiment"]),
                "pct_negative": pct_negative(v_prev["sentiment"]), "avg_rating": prev_rating,
                "voc_index": voc_index(v_prev, taxonomy) if taxonomy is not None else None}
        out["delta"] = {k: (None if out[k] is None or prev[k] is None else round(out[k] - prev[k], 2))
                        for k in prev}
    return out


def explode_dims(v: pd.DataFrame) -> pd.DataFrame:
    e = v[["platform", "comment_id", "date", "sentiment", "dimensions"]].explode("dimensions")
    e["dimension"] = e["dimensions"].fillna("Unclassified")
    return e.drop(columns="dimensions")


def dimension_scorecard(v: pd.DataFrame, taxonomy: Taxonomy, v_prev: pd.DataFrame | None = None) -> pd.DataFrame:
    """Dimension score = NSS of comments mapped to the dimension; hidden below min volume."""
    e = explode_dims(v)
    ep = explode_dims(v_prev) if v_prev is not None and len(v_prev) else None
    rows = []
    for name in taxonomy.top_level + ["Unclassified"]:
        s = e.loc[e["dimension"] == name, "sentiment"]
        prev = nss(ep.loc[ep["dimension"] == name, "sentiment"]) if ep is not None else None
        score = nss(s)
        enough = len(s) >= taxonomy.min_volume_for_score
        neg_share = (s == "negative").mean() if len(s) else 0
        threshold = taxonomy.alert_threshold(name) if name != "Unclassified" else None
        rows.append({
            "dimension": name, "volume": int(len(s)), "positive": int((s == "positive").sum()),
            "neutral": int((s == "neutral").sum()), "negative": int((s == "negative").sum()),
            "score": score if enough else None, "score_low_volume": score if not enough else None,
            "change": (round(score - prev, 1) if enough and score is not None and prev is not None else None),
            "negative_share": round(neg_share * 100, 1),
            "alert_threshold": round(threshold * 100, 1) if threshold is not None else None,
            "alert": bool(threshold is not None and enough and neg_share > threshold),
            "weight": taxonomy.weight_of(name) if name != "Unclassified" else 0.0,
        })
    return pd.DataFrame(rows)


def voc_index(v: pd.DataFrame, taxonomy: Taxonomy) -> float | None:
    """Overall VoC index = sum(dimension score x weight), re-normalised over dimensions with data."""
    sc = dimension_scorecard(v, taxonomy)
    sc = sc[(sc["dimension"] != "Unclassified") & sc["score"].notna() & (sc["weight"] > 0)]
    if sc.empty:
        return None
    return round(float((sc["score"] * sc["weight"]).sum() / sc["weight"].sum()), 1)


def sentiment_trend(v: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    if v.empty:
        return pd.DataFrame(columns=["period", "sentiment", "count", "share"])
    t = v.assign(period=v["created_at"].dt.tz_convert(None).dt.to_period(freq).dt.start_time)
    g = t.groupby(["period", "sentiment"]).size().rename("count").reset_index()
    g["share"] = g["count"] / g.groupby("period")["count"].transform("sum") * 100
    return g


def platform_split(v: pd.DataFrame) -> pd.DataFrame:
    if v.empty:
        return pd.DataFrame(columns=["platform", "volume", "nss"])
    return (v.groupby("platform")
            .agg(volume=("comment_id", "size"), nss=("sentiment", nss))
            .reset_index().sort_values("volume", ascending=False))


def topic_table(v: pd.DataFrame, topics: pd.DataFrame, v_prev: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per topic: size, share of voice, NSS, negative volume, growth and pain-point severity."""
    if v.empty:
        return pd.DataFrame()
    g = v.groupby(["topic_id", "topic_label"]).agg(volume=("comment_id", "size"), nss=("sentiment", nss),
                                                    negative=("sentiment", lambda s: int((s == "negative").sum())),
                                                    positive=("sentiment", lambda s: int((s == "positive").sum())))
    g = g.reset_index()
    g["share_of_voice"] = (g["volume"] / g["volume"].sum() * 100).round(1)
    prev_neg = (v_prev[v_prev["sentiment"] == "negative"].groupby("topic_id").size()
                if v_prev is not None and len(v_prev) else pd.Series(dtype=float))
    g["negative_prev"] = g["topic_id"].map(prev_neg).fillna(0).astype(int)
    growth = np.where(g["negative_prev"] > 0, (g["negative"] - g["negative_prev"]) / g["negative_prev"].clip(lower=1), 0.0)
    g["negative_growth"] = np.round(growth * 100, 0)
    # Pain-point severity = negative volume x (1 + growth vs previous period), growth floored at -100%.
    g["severity"] = (g["negative"] * (1 + np.clip(growth, -1, None))).round(1)
    if not topics.empty:
        g = g.merge(topics[["topic_id", "keywords", "description", "labeled_by"]], on="topic_id", how="left")
    return g.sort_values("volume", ascending=False)


def pain_points(v: pd.DataFrame, topics: pd.DataFrame, v_prev: pd.DataFrame | None = None, n: int = 10) -> pd.DataFrame:
    t = topic_table(v, topics, v_prev)
    if t.empty:
        return t
    t = t[(t["negative"] > 0) & (t["topic_id"] != -1)]
    return t.sort_values(["severity", "negative"], ascending=False).head(n)


def likes_dislikes(v: pd.DataFrame, by: str = "dimension") -> pd.DataFrame:
    """Positive vs negative counts per dimension (or topic) for the diverging bar."""
    if v.empty:
        return pd.DataFrame(columns=[by, "positive", "negative"])
    if by == "dimension":
        e = explode_dims(v)
        e = e[e["dimension"] != "Unclassified"]
        key = "dimension"
    else:
        e, key = v[v["topic_id"] != -1], "topic_label"
    g = e.groupby(key)["sentiment"].agg(positive=lambda s: int((s == "positive").sum()),
                                        negative=lambda s: int((s == "negative").sum())).reset_index()
    g = g.rename(columns={key: by})
    return g[(g["positive"] + g["negative"]) > 0].sort_values("positive", ascending=True)


def dimension_month_heatmap(v: pd.DataFrame, taxonomy: Taxonomy, freq: str = "M") -> pd.DataFrame:
    e = explode_dims(v)
    e = e[e["dimension"] != "Unclassified"]
    if e.empty:
        return pd.DataFrame()
    e["period"] = pd.to_datetime(e["date"]).dt.to_period(freq).dt.start_time
    g = e.groupby(["dimension", "period"]).agg(nss=("sentiment", nss), volume=("sentiment", "size")).reset_index()
    return g


def negative_spikes(v: pd.DataFrame, taxonomy: Taxonomy, window_days: int = 7) -> list[dict]:
    """Dimensions whose negative share in the last window is above the client's alert threshold
    and above their own trailing baseline (F033/F058 MVP rule)."""
    if v.empty:
        return []
    end = v["date"].max()
    recent = v[v["date"] > end - timedelta(days=window_days)]
    base = v[(v["date"] <= end - timedelta(days=window_days)) & (v["date"] > end - timedelta(days=window_days * 5))]
    er, eb = explode_dims(recent), explode_dims(base)
    alerts = []
    for name in taxonomy.top_level:
        r = er.loc[er["dimension"] == name, "sentiment"]
        b = eb.loc[eb["dimension"] == name, "sentiment"]
        if len(r) < 5:
            continue
        share, base_share = (r == "negative").mean(), (b == "negative").mean() if len(b) else 0.0
        thr = taxonomy.alert_threshold(name)
        if share > thr and share > base_share * 1.25:
            alerts.append({"dimension": name, "negative_share": round(share * 100, 1),
                           "baseline_share": round(base_share * 100, 1), "threshold": round(thr * 100, 1),
                           "volume": int(len(r)), "window_end": str(end)})
    return alerts
