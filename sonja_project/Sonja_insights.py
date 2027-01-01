# =============================================================================
# Sonja_insights.py
#
# Looks across videos, after each one has been transcribed and read:
#   score_ads()       how likely each video is an ad
#   build_insights()  what changed over time, and where people agree or split
# =============================================================================
import re
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

import Sonja_llm as llm
from Sonja_text_analysis import _as_list, _truthy, build_term_table, distinctive_terms, tokenize_docs

STATUSES = ["Disclosed ad", "Likely ad", "Unclear", "Likely not an ad"]
LEARN_FROM = 25          # known ads (and other videos) needed before learning from them
NEEDS_LLM = "Needs Gemma or paid text analysis"


# -----------------------------------------------------------------------------
# ADS
# -----------------------------------------------------------------------------
def score_ads(df):
    """Adds ad_score (0 to 1) and ad_status, and returns a check of how well the score works.

    Known ads are videos that say so: a paid-partnership label, a shop or affiliate flag, a tagged
    sponsor, or disclosure words. Disclosure words are hidden from the language model, so known ads
    are a fair test of whether the wording alone gives an ad away."""
    df = df.copy()
    check = {"known": 0, "auc": None, "learned": False}
    if "ad_llm" not in df.columns or df["ad_llm"].notna().sum() == 0:
        return df, check
    has = df["ad_llm"].notna()
    known = df["sponsored_flag"].apply(_truthy) if "sponsored_flag" in df else pd.Series(False, index=df.index)
    part, truth = df[has], known[has].to_numpy()
    base = part["ad_llm"].astype(float).to_numpy() / 100
    score = base.copy()
    check["known"] = int(truth.sum())

    owners = part["owner"].fillna("").astype(str).to_numpy() if "owner" in part else np.arange(len(part)).astype(str)
    ad_creators = len(set(owners[truth]))
    if truth.sum() >= LEARN_FROM and (~truth).sum() >= LEARN_FROM and ad_creators >= 5 and len(set(owners[~truth])) >= 5:
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        X = part[["ad_llm", *(f"ad_{k}" for k in llm.SIGNALS)]].astype(float).fillna(0).to_numpy()
        model = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, class_weight="balanced"))
        # each video is scored by a model that never saw it, or anything else by the same creator
        folds = StratifiedGroupKFold(5, shuffle=True, random_state=1)
        try:
            learned = cross_val_predict(model, X, truth, groups=owners, cv=folds, method="predict_proba")[:, 1]
            score = (base + learned) / 2                      # "not disclosed" isn't proof of "not an ad", so keep half the weight on the reading
            check["learned"] = True
        except ValueError:
            pass                                              # too few creators to split fairly
    if truth.sum() >= 10 and (~truth).sum() >= 10:
        from sklearn.metrics import roc_auc_score
        check["auc"] = round(float(roc_auc_score(truth, score)), 3)

    df["ad_score"] = np.nan
    df.loc[has, "ad_score"] = np.round(score, 3)
    df["ad_status"] = None
    df.loc[has, "ad_status"] = ["Disclosed ad" if t else "Likely ad" if s >= 0.65 else "Likely not an ad" if s <= 0.35 else "Unclear"
                                for t, s in zip(truth, score)]
    return df, check


# -----------------------------------------------------------------------------
# TIME
# -----------------------------------------------------------------------------
def add_periods(df):
    """Bins of a day, week, month or quarter, whichever gives at most 12. A few very old posts (pinned ones) are left out."""
    when = pd.to_datetime(df.get("timestamp"), utc=True, errors="coerce") if "timestamp" in df else pd.Series(pd.NaT, index=df.index)
    when = pd.Series(when, index=df.index)
    if when.notna().sum() < 2:
        return when, pd.Series(None, index=df.index, dtype=object), [], ""
    dated = when.dropna()
    start, end = dated.quantile(0.05), dated.max()
    when = when.where(when >= start)
    days = (end - start).days + 1
    code, word = next(((c, w) for c, w, size in (("D", "day", 1), ("W", "week", 7), ("M", "month", 30)) if days / size <= 12), ("Q", "quarter"))
    bins = when.dt.tz_localize(None).dt.to_period(code)
    every = pd.period_range(bins.min(), bins.max(), freq=bins.dt.freq)
    label = {p: p.start_time.strftime("%b %Y") if code in "MQ" else f"{p.start_time:%b} {p.start_time.day}" for p in every}
    return when, bins.map(label), [label[p] for p in every], word


def split_in_half(when):
    """Older and newer half of the dated videos, plus the dates for the caption."""
    dated = when.dropna().sort_values()
    if len(dated) < 16 or dated.iloc[0].date() == dated.iloc[-1].date():
        return None
    middle = dated.iloc[len(dated) // 2]
    older, newer = dated.index[dated < middle], dated.index[dated >= middle]
    if min(len(older), len(newer)) < 6:
        return None
    day = lambda t: f"{t:%b} {t.day}, {t.year}"
    return older, newer, f"{day(dated[older].min())} to {day(dated[older].max())}", f"{day(dated[newer].min())} to {day(dated[newer].max())}"


def movers(df, counts, terms, halves, top=8):
    """Terms whose share of videos changed the most, ranked by how clearly they changed rather than by size alone."""
    if halves is None or counts is None:
        return None
    older, newer, was, now = halves
    present = (counts > 0).toarray()
    a, b = present[older], present[newer]
    x1, x2, n1, n2 = a.sum(0), b.sum(0), len(older), len(newer)
    owners = df["owner"].fillna("").astype(str).to_numpy() if "owner" in df else np.arange(len(df)).astype(str)
    both = np.concatenate([older, newer])
    odds = lambda x, n: np.log((x + 0.5) / (n - x + 0.5))
    z = (odds(x2, n2) - odds(x1, n1)) / np.sqrt(1 / (x1 + .5) + 1 / (n1 - x1 + .5) + 1 / (x2 + .5) + 1 / (n2 - x2 + .5))
    rows = []
    for j in np.argsort(-np.abs(z)):
        if x1[j] + x2[j] < 3 or abs(z[j]) < 0.8:
            continue
        if len({owners[i] for i in both if present[i, j]}) < 2:             # one creator repeating themselves isn't a trend
            continue
        rows.append({"term": terms[j], "was": int(x1[j]), "now": int(x2[j]), "change": round(100 * (x2[j] / n2 - x1[j] / n1), 1), "clear": bool(abs(z[j]) >= 1.96)})
    pick = lambda up: [r for r in rows if (r["change"] > 0) == up][:top]
    return {"up": pick(True), "down": pick(False), "older": was, "newer": now, "n_older": n1, "n_newer": n2}


# -----------------------------------------------------------------------------
# TOPICS: agreement
# -----------------------------------------------------------------------------
SIDE = {"positive": "positive", "negative": "negative", "mixed": "middle", "neutral": "middle"}


def agreement(sides):
    """The chance that two different people, picked at random, take the same side."""
    n = len(sides)
    if n < 2:
        return None
    return sum(c * (c - 1) for c in Counter(sides).values()) / (n * (n - 1))


def one_per_creator(entries):
    """A creator with five videos still has one voice: keep their newest."""
    newest = {}
    for e in sorted(entries, key=lambda e: e["order"]):
        newest[e["owner"]] = e
    return list(newest.values())


def topic_entries(df, names):
    out = defaultdict(list)
    for i, r in enumerate(df.to_dict("records")):
        seen = set()
        for t in _as_list(r.get("topics_mentioned")):
            if not isinstance(t, dict) or not t.get("topic"):
                continue
            topic = names.get(t["topic"], t["topic"])
            if topic in seen:
                continue
            seen.add(topic)
            stamp = r.get("timestamp")
            out[topic].append({"row": i, "owner": str(r.get("owner") or f"video {i}"), "side": SIDE.get(t.get("view"), "middle"), "says": str(t.get("says") or ""),
                               "order": (str(stamp) if stamp else "", i), "url": str(r.get("post_url") or "")})
    return out


def build_topics(df, when, period, labels, halves, engine, note):
    if "topics_mentioned" not in df.columns or not df["topics_mentioned"].apply(_as_list).apply(len).any():
        return None
    common = Counter(t["topic"] for v in df["topics_mentioned"] for t in _as_list(v) if isinstance(t, dict) and t.get("topic"))
    note("Joining topics that mean the same thing")
    try:
        names = llm.merge_topics([t for t, _ in common.most_common(150)], engine)
    except llm.EngineError:
        raise
    except Exception:
        names = {}
    entries = topic_entries(df, names)
    ranked = sorted(entries, key=lambda t: (-len(entries[t]), t))

    opinions, shared, shift = [], [], []
    for topic in ranked:
        people = one_per_creator(entries[topic])
        if len(people) < 4:
            continue
        sides = Counter(p["side"] for p in people)
        opinions.append({"topic": topic, "people": len(people), "agree": round(agreement([p["side"] for p in people]), 3),
                         **{s: sides.get(s, 0) for s in ("negative", "middle", "positive")}})
        if halves is not None:
            old = one_per_creator([e for e in entries[topic] if df.index[e["row"]] in halves[0]])
            new = one_per_creator([e for e in entries[topic] if df.index[e["row"]] in halves[1]])
            if min(len(old), len(new)) >= 4:
                shift.append({"topic": topic, "was": round(agreement([p["side"] for p in old]), 3), "now": round(agreement([p["side"] for p in new]), 3),
                              "n_was": len(old), "n_now": len(new)})
    for k, o in enumerate(opinions[:8]):
        note(f"Comparing opinions: topic {k + 1} of {min(8, len(opinions))}")
        people = [p for p in one_per_creator(entries[o["topic"]]) if p["says"]][:40]
        if len(people) < 4:
            continue
        try:
            groups = llm.group_views(o["topic"], [p["says"] for p in people], engine)
        except llm.EngineError:
            raise
        except Exception:
            continue
        shared.append({"topic": o["topic"], "people": len(people), "groups": [
            {"point": name, "people": len(m), "who": ["@" + people[i]["owner"].lstrip("@") for i in m[:6]]} for name, m in groups]})

    heat = []
    if len(labels) >= 2:
        total = Counter(period.dropna())
        for topic in ranked[:10]:
            if len(entries[topic]) >= 3:
                hits = Counter(period.iloc[e["row"]] for e in entries[topic] if isinstance(period.iloc[e["row"]], str))
                heat.append({"topic": topic, "cells": [{"period": p, "videos": hits.get(p, 0), "of": total.get(p, 0)} for p in labels]})
    return {"opinions": opinions[:12], "shared": shared, "shift": sorted(shift, key=lambda s: -abs(s["now"] - s["was"]))[:10], "heat": heat}


# -----------------------------------------------------------------------------
# EVERYTHING FOR THE CHARTS
# -----------------------------------------------------------------------------
def tidy_brand_names(df):
    """'elf', 'ELF' and 'Elf' become whichever spelling is used most."""
    if "brands_mentioned" not in df.columns:
        return df
    df = df.copy()
    seen = Counter(str(b).strip() for v in df["brands_mentioned"] for b in _as_list(v))
    key = lambda b: re.sub(r"[^\w]", "", str(b).lower()) or str(b)
    best = {}
    for name, _ in seen.most_common():
        best.setdefault(key(name), name)
    df["brands_mentioned"] = [sorted({best.get(key(b), b) for b in _as_list(v)}) for v in df["brands_mentioned"]]
    if "brand_views" in df.columns:
        df["brand_views"] = [[{**b, "brand": best.get(key(b["brand"]), b["brand"])} for b in _as_list(v) if isinstance(b, dict) and b.get("brand")] for v in df["brand_views"]]
    return df


SCORE = {"positive": 1, "negative": -1, "mixed": 0, "neutral": 0}


def build_search(df, period, labels, watch):
    """What the search box needs: every video's words, date bin, feeling and brands, plus the names to offer as shortcuts."""
    videos = []
    for p, r in zip(period, df.to_dict("records")):
        pol = r.get("sentiment_polarity")
        videos.append({
            "text": str(r.get("transcript") or ""), "caption": str(r.get("caption") or "") if isinstance(r.get("caption"), str) else "",
            "period": labels.index(p) if isinstance(p, str) and p in labels else None,
            "pol": None if pol is None or pd.isna(pol) else round(float(pol), 3),
            "owner": str(r.get("owner") or ""), "url": str(r.get("post_url") or ""), "brands": [str(b) for b in _as_list(r.get("brands_mentioned"))],
            "views": {b["brand"]: SCORE[b["view"]] for b in _as_list(r.get("brand_views")) if isinstance(b, dict) and b.get("view") in SCORE and b.get("brand")}})
    common = [b for b, _ in Counter(b for v in videos for b in v["brands"]).most_common(12)]
    return {"videos": videos, "periods": labels, "watch": list(dict.fromkeys(str(w).strip() for w in watch if str(w).strip())), "common": common}


def build_insights(df, stopwords, nlp=None, engine=None, check=None, note=lambda text: None, watch=()):
    """df: one row per transcribed video. engine: 'gemma', 'paid', or None for charts that don't need a language model."""
    df = df.reset_index(drop=True)
    when, period, labels, word = add_periods(df)
    halves = split_in_half(when)
    tokens = tokenize_docs(df["transcript"].tolist(), nlp)
    table, counts, terms = build_term_table(df, tokens, stopwords, min_df=min(3, max(1, len(df))))
    out = {"needs": "" if engine else NEEDS_LLM, "period": word, "dated": int(when.notna().sum()), "check": check or {},
           "movers": movers(df, counts, terms, halves), "ads": None, "ad_words": {}, "brands": [], "topics": None,
           "search": build_search(df, period, labels, watch)}

    if "ad_status" in df.columns and df["ad_status"].notna().any():
        judged = df[df["ad_status"].notna()]
        overall = [{"status": s, "count": int((judged["ad_status"] == s).sum())} for s in STATUSES]
        by = [{"period": p, "of": int(((period == p) & df["ad_status"].notna()).sum()), **{s: int(((period == p) & (df["ad_status"] == s)).sum()) for s in STATUSES}} for p in labels]
        out["ads"] = {"overall": overall, "periods": by}
        group = df["ad_status"].map({"Disclosed ad": "ads", "Likely ad": "ads", "Likely not an ad": "others"})
        words = distinctive_terms(counts, terms, group) if counts is not None and min((group == "ads").sum(), (group == "others").sum()) >= 3 else {}
        out["ad_words"] = {k: [{"term": t, "score": round(s, 5)} for t, s in v] for k, v in words.items()}

        brands = defaultdict(lambda: {"ads": 0, "others": 0, "liked": 0, "disliked": 0, "views": 0})
        for r in df.to_dict("records"):
            views = {b["brand"]: b["view"] for b in _as_list(r.get("brand_views")) if isinstance(b, dict)}
            is_ad = r.get("ad_status") in ("Disclosed ad", "Likely ad")
            for b in set(_as_list(r.get("brands_mentioned"))):
                brands[b]["ads" if is_ad else "others"] += 1
                if not is_ad and b in views:                                # opinions only count when they don't look paid for
                    brands[b]["views"] += 1
                    brands[b]["liked"] += views[b] == "positive"
                    brands[b]["disliked"] += views[b] == "negative"
        out["brands"] = sorted(({"brand": k, **v} for k, v in brands.items() if v["ads"] + v["others"] >= 2), key=lambda b: -(b["ads"] + b["others"]))[:12]
    if engine:
        out["topics"] = build_topics(df, when, period, labels, halves, engine, note)
    return out
