# =============================================================================
# Sonja_text_analysis.py
#
# Extra text analysis that runs AFTER run_pipeline() / run_topic_modeling().
# Nothing in Sonja_Pipeline.py has to change.
#
#   1. Whole-transcript sentiment. The pipeline's get_sentiment() only scores
#      the first 512 characters (about the first 30 seconds of speech), and its
#      sentiment_score is the model's confidence in the label, so a confident
#      negative and a confident positive both come out near 0.95. This rescores
#      the full transcript in chunks and adds sentiment_polarity, from -1 (all
#      negative) to +1 (all positive).
#   2. Phrase n-grams (1-3 words) built from the real word order, so a bigram
#      is two words that were actually said next to each other.
#   3. TF-IDF, to rank terms by how distinctive they are rather than raw count.
#   4. Class-based TF-IDF, to find the terms that set one group of videos apart
#      (positive vs. negative, or one product category vs. the rest).
#
# Main entry points:
#   enrich_results(results_df, models)      -> results_df with new sentiment columns
#   build_chart_data(results_df, models,...) -> dict the D3 dashboard draws from
# =============================================================================
import ast
import re
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfTransformer

# Pure filler: removed from the transcript BEFORE phrases are built, so
# "skin, um, barrier" still counts as "skin barrier". These words never change
# a phrase's meaning when dropped.
DISFLUENCIES = {
    "um", "uh", "uhm", "umm", "uhh", "hmm", "mm", "mhm", "er", "erm", "ah",
    "literally", "basically", "honestly", "actually", "totally", "kinda", "sorta",
}

# Vague but real words: kept in the text (so phrases stay intact) but a phrase
# can't START or END with one, and none counts as a term on its own.
FILLER_WORDS = {
    "oh", "ok", "okay", "yeah", "yes", "yep", "ya", "hey", "guy", "guys",
    "really", "gonna", "wanna", "gotta", "lot", "lots", "thing", "things",
    "stuff", "way", "today", "go", "get", "got", "say", "said", "see", "look",
    "make", "use", "love", "little", "bit", "pretty", "super", "right", "mean",
    "think", "come", "know",
} | DISFLUENCIES

# The cardiffnlp models label either positive/neutral/negative or LABEL_0/1/2
LABEL_MAP = {"label_0": "negative", "label_1": "neutral", "label_2": "positive"}


# -----------------------------------------------------------------------------
# 1. WHOLE-TRANSCRIPT SENTIMENT
# -----------------------------------------------------------------------------
def _chunks(text, words_per_chunk=200):
    """Split text into ~200-word pieces (comfortably under RoBERTa's 512 tokens)."""
    words = text.split()
    return [" ".join(words[i:i + words_per_chunk])
            for i in range(0, len(words), words_per_chunk)]


def score_sentiment_full(text, sentiment_pipe):
    """Score every chunk of a transcript and average the three probabilities,
    weighted by chunk length. Returns (label, confidence, polarity)."""
    if not isinstance(text, str) or not text.strip():
        return None, None, None
    pieces = _chunks(text)
    outputs = sentiment_pipe(pieces, top_k=None, truncation=True)
    if pieces and isinstance(outputs, list) and outputs and isinstance(outputs[0], dict):
        outputs = [outputs]  # a single chunk can come back unwrapped
    weights = np.array([len(p.split()) for p in pieces], dtype=float)
    probs = {"negative": 0.0, "neutral": 0.0, "positive": 0.0}
    for w, scores in zip(weights, outputs):
        for s in scores:
            label = LABEL_MAP.get(s["label"].lower(), s["label"].lower())
            probs[label] = probs.get(label, 0.0) + w * s["score"]
    total = weights.sum()
    probs = {k: v / total for k, v in probs.items()}
    label = max(probs, key=probs.get)
    polarity = probs["positive"] - probs["negative"]
    return label, round(probs[label], 4), round(polarity, 4)


def get_people(text, ner_pipe, min_score=0.85):
    """People named in a transcript (NER "PER" entities). The pipeline's
    get_brands() keeps only organizations, so this runs the same NER model
    once more and keeps the people."""
    if not isinstance(text, str) or not text.strip() or ner_pipe is None:
        return []
    text = re.sub(r"\s*-\s*", "", text)          # "Buga - boo" -> "Bugaboo"
    text = re.sub(r"\s+'\s*", "'", text)
    people = []
    for piece in _chunks(text, 200):
        for e in ner_pipe(piece):
            name = e.get("word", "").strip()
            if e.get("entity_group") == "PER" and e.get("score", 0) >= min_score and len(name) > 2:
                people.append(name.title())
    return sorted(set(people))


def enrich_results(results_df, models):
    """Replace sentiment_label / sentiment_score with whole-transcript values,
    add sentiment_polarity, and add people_mentioned. Rows without a
    transcript are left alone."""
    df = results_df.copy()
    if "transcript" not in df.columns:
        return df
    pipe = models["sentiment_pipe"]
    mask = df["transcript"].notna()
    scored = df.loc[mask, "transcript"].apply(lambda t: score_sentiment_full(t, pipe))
    df.loc[mask, "sentiment_label"] = [s[0] for s in scored]
    df.loc[mask, "sentiment_score"] = [s[1] for s in scored]
    df.loc[mask, "sentiment_polarity"] = [s[2] for s in scored]
    if "people_mentioned" not in df.columns and models.get("ner_pipe") is not None:
        df["people_mentioned"] = None
        people = df.loc[mask, "transcript"].apply(lambda t: get_people(t, models["ner_pipe"]))
        df.loc[mask, "people_mentioned"] = pd.Series(list(people), index=people.index, dtype=object)
    return df


# -----------------------------------------------------------------------------
# 2. TOKENIZING + PHRASE N-GRAMS
# -----------------------------------------------------------------------------
def tokenize_docs(texts, nlp=None):
    """Lemmatized, lowercased word tokens in their original order.
    Uses the pipeline's spaCy model when given; otherwise a simple regex."""
    texts = [t if isinstance(t, str) else "" for t in texts]
    if nlp is not None:
        return [[tok.lemma_.lower() for tok in doc if tok.is_alpha]
                for doc in nlp.pipe(texts, batch_size=32)]
    return [re.findall(r"[a-z]+(?:'[a-z]+)?", t.lower()) for t in texts]


def make_ngram_analyzer(stopwords, ngram_range=(1, 3)):
    """Drop pure filler (DISFLUENCIES), build n-grams from the remaining word
    sequence, THEN filter by stop words. A phrase is kept
    when its first and last words are not stop words, so "worth the price"
    survives but "and the" does not. (Filtering words first, as the BERTopic
    vectorizer does, glues together words that were never next to each other.)"""
    stop = set(w.lower() for w in stopwords) | FILLER_WORDS
    lo, hi = ngram_range

    def ok_word(w):
        return len(w) > 2 and w not in stop

    def analyzer(tokens):
        tokens = [t for t in tokens if t not in DISFLUENCIES]  # drop "um", "literally", ...
        grams = []
        for n in range(lo, hi + 1):
            for i in range(len(tokens) - n + 1):
                g = tokens[i:i + n]
                if not ok_word(g[0]) or not ok_word(g[-1]):
                    continue
                if n > 1 and len(set(g)) == 1:  # "so so", "no no no"
                    continue
                grams.append(" ".join(g))
        return grams
    return analyzer


# -----------------------------------------------------------------------------
# 3. TERM TABLE (frequency, TF-IDF, sentiment per term)
# -----------------------------------------------------------------------------
def build_term_table(valid_df, tokens, stopwords, ngram_range=(1, 3), min_df=2):
    """One row per term:
       videos       number of videos that say it
       count        total times it was said
       tfidf        summed TF-IDF across videos (distinctive AND common = high)
       polarity     average sentiment_polarity of the videos that say it
       n            words in the term (1, 2 or 3)"""
    analyzer = make_ngram_analyzer(stopwords, ngram_range)
    n_docs = len(tokens)
    min_df = min(min_df, max(1, n_docs))
    vec = CountVectorizer(analyzer=analyzer, min_df=min_df)
    try:
        counts = vec.fit_transform(tokens)
    except ValueError:  # no term survives min_df
        return pd.DataFrame(columns=["term", "n", "videos", "count", "tfidf", "polarity"]), None, None

    tfidf = TfidfTransformer(sublinear_tf=True).fit_transform(counts)
    terms = vec.get_feature_names_out()
    present = (counts > 0).astype(float)
    videos = np.asarray(present.sum(axis=0)).ravel()

    pol = valid_df["sentiment_polarity"].to_numpy(dtype=float) if "sentiment_polarity" in valid_df else None
    if pol is not None:
        pol = np.nan_to_num(pol, nan=0.0)
        mean_pol = np.asarray(present.T @ pol).ravel() / np.maximum(videos, 1)
    else:
        mean_pol = np.full(len(terms), np.nan)

    keep = _dedupe_overlapping(counts, terms)
    counts, terms = counts[:, keep], terms[keep]
    tfidf, videos, mean_pol = tfidf[:, keep], videos[keep], mean_pol[keep]

    table = pd.DataFrame({
        "term": terms,
        "n": [t.count(" ") + 1 for t in terms],
        "videos": videos.astype(int),
        "count": np.asarray(counts.sum(axis=0)).ravel().astype(int),
        "tfidf": np.asarray(tfidf.sum(axis=0)).ravel(),
        "polarity": mean_pol,
    })
    return table.sort_values("tfidf", ascending=False).reset_index(drop=True), counts, terms


def _dedupe_overlapping(counts, terms):
    """Pieces of one longer phrase ("skin barrier" inside "skin barrier cream",
    or "lip oil" and "viral lip" inside "viral lip oil") show up in exactly the
    same videos the same number of times. Among terms with identical counts in
    every video that share a word, keep only the longest. Returns column indices."""
    csc = counts.tocsc()
    groups = {}
    for j in range(csc.shape[1]):
        col = csc.getcol(j)
        key = (tuple(col.indices), tuple(col.data))
        groups.setdefault(key, []).append(j)
    keep = []
    for idxs in groups.values():
        idxs = sorted(idxs, key=lambda j: (-len(terms[j].split()), terms[j]))
        kept_words = []
        for j in idxs:
            words = set(terms[j].split())
            if any(words & kw for kw in kept_words):
                continue
            kept_words.append(words)
            keep.append(j)
    return np.array(sorted(keep))


# -----------------------------------------------------------------------------
# 4. CLASS-BASED TF-IDF (what sets one group apart)
# -----------------------------------------------------------------------------
def distinctive_terms(counts, terms, groups, top_n=10, min_videos=2):
    """c-TF-IDF, the same idea BERTopic uses for topic words: pool each group's
    videos into one document, then weight terms that are frequent in that group
    and rare in the others. Returns {group: [(term, score), ...]}."""
    if counts is None:
        return {}
    groups = pd.Series(list(groups))
    labels = [g for g in groups.dropna().unique()]
    if len(labels) < 2:
        return {}
    present = (counts > 0)
    rows = []
    for g in labels:
        idx = np.where(groups.to_numpy() == g)[0]
        rows.append(np.asarray(counts[idx].sum(axis=0)).ravel())
    class_tf = np.vstack(rows).astype(float)
    tf = class_tf / np.maximum(class_tf.sum(axis=1, keepdims=True), 1)
    avg_words = class_tf.sum() / len(labels)
    idf = np.log(1 + avg_words / np.maximum(class_tf.sum(axis=0), 1))
    ctfidf = tf * idf

    out = {}
    for i, g in enumerate(labels):
        idx = np.where(groups.to_numpy() == g)[0]
        in_group = np.asarray(present[idx].sum(axis=0)).ravel()
        ok = in_group >= min(min_videos, len(idx))
        order = np.argsort(-ctfidf[i])
        picked = [(terms[j], float(ctfidf[i, j])) for j in order if ok[j] and ctfidf[i, j] > 0][:top_n]
        out[str(g)] = picked
    return out


# -----------------------------------------------------------------------------
# CHART DATA FOR THE DASHBOARD
# -----------------------------------------------------------------------------
def _as_list(v):
    if isinstance(v, list):
        return v
    if isinstance(v, str) and v.startswith("["):
        try:
            return ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return []
    return []


def _truthy(v):
    """True for True / "True" / 1 (CSV round-trips turn booleans into text)."""
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes")
    try:
        return bool(v) and not (isinstance(v, float) and np.isnan(v))
    except (TypeError, ValueError):
        return False


def _clean_names(v):
    return sorted(set(str(x).strip() for x in _as_list(v) if isinstance(x, str) and str(x).strip()))


def build_mentions(valid):
    """Hierarchy for the zoomable sunburst:
       Mentions > Brands / Services / People / Product types > name > video.
    A video counts once per name, however many times it says it."""
    groups = [("Brands", "brands_mentioned", True), ("Services", "services_mentioned", True),
              ("People", "people_mentioned", True), ("Product types", "product_category", False)]
    tree = {"name": "Mentions", "children": []}
    for label, col, is_list in groups:
        if col not in valid.columns:
            continue
        items = {}
        for r in valid.itertuples():
            raw = getattr(r, col, None)
            names = _clean_names(raw) if is_list else ([str(raw)] if isinstance(raw, str) and raw else [])
            for n in names:
                items.setdefault(n, []).append({
                    "name": "@" + str(getattr(r, "owner", "") or "video").lstrip("@"),
                    "value": 1,
                    "polarity": _num(getattr(r, "sentiment_polarity", None)),
                    "url": str(getattr(r, "post_url", "") or ""),
                })
        if not items:
            continue
        kids = sorted(({"name": k, "children": v} for k, v in items.items()),
                      key=lambda d: -len(d["children"]))
        if len(kids) > 12:  # fold the long tail so the ring stays readable
            rest = [leaf for k in kids[12:] for leaf in k["children"]]
            kids = kids[:12] + [{"name": f"{len(kids) - 12} others", "children": rest}]
        tree["children"].append({"name": label, "children": kids})
    return tree


def build_sponsorship(valid):
    """How many videos each sponsorship signal flagged."""
    n = len(valid)
    if not n:
        return {"videos": 0, "signals": [], "phrases": []}
    col = lambda c: valid[c] if c in valid.columns else pd.Series([None] * n, index=valid.index)
    paid = col("is_paid_partnership").apply(_truthy)
    affiliate = col("is_affiliate").apply(_truthy)
    tags = col("sponsors").apply(lambda v: bool(_as_list(v)))
    phrases_per_row = col("disclosure_language_found").apply(_as_list)
    words = phrases_per_row.apply(bool)
    any_signal = paid | affiliate | tags | words
    if "sponsored_flag" in valid.columns:
        any_signal = any_signal | col("sponsored_flag").apply(_truthy)
    signals = [
        ("Likely sponsored (any signal)", any_signal),
        ("Paid-partnership label", paid),
        ("Affiliate link / TikTok Shop", affiliate),
        ("Disclosure words said or written", words),
        ("Sponsor tagged (Instagram)", tags),
    ]
    phrase_counts = Counter(p for row in phrases_per_row for p in set(row))
    return {
        "videos": n,
        "signals": [{"signal": k, "count": int(v.sum())} for k, v in signals],
        "phrases": [{"phrase": k, "count": c} for k, c in phrase_counts.most_common(8)],
    }


def _num(v):
    try:
        f = float(v)
        return None if np.isnan(f) else f
    except (TypeError, ValueError):
        return None


def build_chart_data(results_df, models=None, topic_info=None, stopwords=None,
                     max_terms=40):
    """Everything the D3 dashboard draws, as plain JSON-able Python."""
    df = results_df.copy()
    if "transcript" not in df.columns:
        df["transcript"] = None
    valid = df[df["transcript"].notna() & (df["transcript"].astype(str).str.strip() != "")].copy()
    valid = valid.reset_index(drop=True)
    if "sentiment_polarity" not in valid.columns:
        valid["sentiment_polarity"] = np.nan

    # sklearn's English list plus the pipeline's / sheet's custom words
    stopwords = set(CountVectorizer(stop_words="english").get_stop_words()) | \
        set(stopwords or (models or {}).get("custom_stopwords") or [])
    nlp = (models or {}).get("nlp")
    tokens = tokenize_docs(valid["transcript"].tolist(), nlp)

    terms_df, counts, terms = build_term_table(valid, tokens, stopwords)

    # Sentiment label counts
    order = ["negative", "neutral", "positive"]
    sent_counts = valid["sentiment_label"].value_counts() if "sentiment_label" in valid else pd.Series(dtype=int)
    sentiment = [{"label": k, "count": int(sent_counts.get(k, 0))} for k in order]

    # Category: count + mean polarity
    categories = []
    if "product_category" in valid:
        for cat, g in valid.groupby("product_category"):
            categories.append({
                "category": str(cat),
                "count": int(len(g)),
                "polarity": _num(g["sentiment_polarity"].mean()),
                "negative": int((g.get("sentiment_label") == "negative").sum()),
                "neutral": int((g.get("sentiment_label") == "neutral").sum()),
                "positive": int((g.get("sentiment_label") == "positive").sum()),
            })
        categories.sort(key=lambda d: -d["count"])

    # Brands
    brand_counter = Counter()
    for b in valid.get("brands_mentioned", pd.Series(dtype=object)):
        brand_counter.update(set(x.strip() for x in _as_list(b) if isinstance(x, str) and x.strip()))
    brands = [{"brand": k, "videos": v} for k, v in brand_counter.most_common(15)]

    # Terms (for the term map and the top-terms bars)
    term_rows = []
    if len(terms_df):
        top = terms_df.head(max_terms * 3)
        for r in top.itertuples():
            term_rows.append({"term": r.term, "n": int(r.n), "videos": int(r.videos),
                              "count": int(r.count), "tfidf": round(float(r.tfidf), 4),
                              "polarity": _num(r.polarity)})

    # Distinctive terms: positive vs. negative, and per category
    by_sentiment = distinctive_terms(counts, terms, valid.get("sentiment_label", pd.Series([None] * len(valid))))
    by_category = distinctive_terms(counts, terms, valid.get("product_category", pd.Series([None] * len(valid))), top_n=6)

    # Engagement
    engagement = []
    for r in valid.itertuples():
        likes = _num(getattr(r, "likes", None))
        pol = _num(getattr(r, "sentiment_polarity", None))
        if likes is None or pol is None:
            continue
        engagement.append({
            "likes": likes, "polarity": pol,
            "label": getattr(r, "sentiment_label", None),
            "owner": str(getattr(r, "owner", "") or ""),
            "url": str(getattr(r, "post_url", "") or ""),
            "sponsored": _truthy(getattr(r, "sponsored_flag", False)),
        })

    # Sponsored vs. not
    sponsored = []
    if "sponsored_flag" in valid:
        flags = valid["sponsored_flag"].apply(_truthy)
        for flag, name in [(True, "Sponsored"), (False, "Not sponsored")]:
            g = valid[flags == flag]
            if len(g):
                sponsored.append({"group": name, "count": int(len(g)),
                                  "polarity": _num(g["sentiment_polarity"].mean()),
                                  "values": [v for v in (_num(x) for x in g["sentiment_polarity"]) if v is not None]})

    # Topics (BERTopic)
    topics = []
    if topic_info is not None and len(topic_info) and "topic" in df.columns:
        for r in topic_info.itertuples():
            t = int(getattr(r, "Topic"))
            if t == -1:
                continue
            members = df[df["topic"] == t]
            name = str(getattr(r, "Name", t))
            name = re.sub(r"^-?\d+_", "", name).replace("_", ", ")
            topics.append({"topic": t, "name": name, "count": int(getattr(r, "Count")),
                           "polarity": _num(members.get("sentiment_polarity", pd.Series(dtype=float)).mean())})

    has_polarity = valid["sentiment_polarity"].notna().any()
    return {
        "meta": {
            "videos": int(len(valid)),
            "rows": int(len(df)),
            "errors": int(df["error"].notna().sum()) if "error" in df else 0,
            "has_polarity": bool(has_polarity),
        },
        "sentiment": sentiment,
        "categories": categories,
        "brands": brands,
        "terms": term_rows,
        "by_sentiment": {k: [{"term": t, "score": round(s, 5)} for t, s in v] for k, v in by_sentiment.items()},
        "by_category": {k: [{"term": t, "score": round(s, 5)} for t, s in v] for k, v in by_category.items()},
        "engagement": engagement,
        "sponsored": sponsored,
        "sponsorship": build_sponsorship(valid),
        "mentions": build_mentions(valid),
        "topics": topics,
    }