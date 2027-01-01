# =============================================================================
# Sonja_run.py
#
# One run, whichever models are chosen:
#   scrape -> skip what the archive already has -> transcribe -> analyze -> save
# Paid models work on several videos at once. Free ones share one computer, so
# they take turns.
# =============================================================================
import wave
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

import Sonja_archive as archive
import Sonja_llm as llm
import Sonja_Pipeline as pipe

PAID_AT_ONCE = 6


def _seconds(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / w.getframerate()


def _in_parallel(jobs, work, at_once, note):
    """Run work(job) for every job. Account and setup problems stop the run; anything else only fails that video."""
    failed = []
    with ThreadPoolExecutor(at_once) as pool:
        waiting = {pool.submit(work, job): job for job in jobs}
        for n, done in enumerate(as_completed(waiting), 1):
            row = waiting[done]
            try:
                done.result()
            except Exception as e:
                e = llm.explain(e)
                if isinstance(e, llm.EngineError):
                    pool.shutdown(cancel_futures=True)
                    raise e
                row["error"] = str(e)[:300]
                failed.append(row)
            note(n, len(jobs))
    return failed


def _find_known(text, terms):
    """Terms from the Google Sheet that are said as whole words."""
    import re
    text = str(text or "").lower()
    return [t for t in terms if t and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text)]


def analyze(row, brands, services, topics, text_engine):
    """Everything the language model works out about one video, added to its row."""
    row.update(llm.read_video(row.get("caption"), row["transcript"], topics, text_engine))
    row.update(llm.judge_ad(row.get("caption"), row["transcript"], text_engine))
    for column, terms in (("brands_mentioned", brands), ("services_mentioned", services)):
        have = {x.lower() for x in row[column]}
        row[column] += [t.title() for t in _find_known(row["transcript"], terms) if t.lower() not in have]
    add_disclosures(row)
    row["text_engine"] = text_engine


def add_disclosures(row):
    row["disclosure_language_found"] = llm.find_disclosures(row.get("caption"), row.get("transcript"))
    sponsors = row.get("sponsors")
    row["sponsored_flag"] = bool(row.get("is_paid_partnership") is True or row.get("is_affiliate") is True
                                 or (isinstance(sponsors, list) and sponsors) or row["disclosure_language_found"])


def analyze_classic(rows, brands, services, models):
    """The original models: RoBERTa sentiment, RoBERTa names, BART categories."""
    from Sonja_text_analysis import enrich_results
    for row in rows:
        clean = pipe.clean_transcript_for_ner(row["transcript"])
        row["brands_mentioned"] = sorted(set((pipe.get_brands(clean) or []) + _find_known(row["transcript"], brands)))
        row["services_mentioned"] = _find_known(row["transcript"], services)
        row["product_category"] = pipe.classify_product_category(row["transcript"])
        add_disclosures(row)
        row["text_engine"] = "classic"
    if rows:
        done = enrich_results(pd.DataFrame([{k: v for k, v in r.items() if k != "people_mentioned"} for r in rows]), models)
        for row, (_, new) in zip(rows, done.iterrows()):
            for k in ("sentiment_label", "sentiment_score", "sentiment_polarity", "people_mentioned"):
                row[k] = archive._plain(new.get(k))


def run(links, brands, services, limit, speech_engine, text_engine, models=None, progress=lambda share, text: None):
    """Returns (DataFrame, facts about the run)."""
    known, failed, rows, facts = archive.load(), [], {}, {"paid_minutes": 0.0, "reused": 0}

    for n, url in enumerate(links, 1):
        progress(0.3 * (n - 1) / len(links), f"Collecting posts: link {n} of {len(links)}")
        try:
            items = pipe.classify_and_scrape(url, results_limit=limit)
            if not items:
                raise ValueError("No data returned from scraper")
        except Exception as e:
            failed.append({"post_url": url, "error": str(e)[:300]})
            continue
        for item in items:
            try:
                row = pipe.extract_reel_data(item) if "instagram.com" in url else pipe.extract_tiktok_data(item)
            except ValueError as e:
                failed.append({"post_url": url, "error": str(e)[:300]})
                continue
            if row.get("video_url") and row.get("post_url"):
                old = known.get(row["post_url"], {})
                rows[row["post_url"]] = {**old, **{k: v for k, v in row.items() if v is not None}}      # keeps the old analysis, updates the likes
    rows = list(rows.values())

    # speech to text, only for videos not heard before
    todo = [r for r in rows if not isinstance(r.get("transcript"), str)]
    facts["reused"] = len(rows) - len(todo)

    def listen(row):
        path = pipe.download_and_extract_audio(row["video_url"], row["shortcode"])
        row["transcript"] = llm.transcribe(path, speech_engine)
        row["seconds"], row["speech_engine"] = round(_seconds(path), 1), speech_engine
        archive.save([row])                                    # saved straight away, so a crash never loses a transcript
    try:
        bad = _in_parallel(todo, listen, PAID_AT_ONCE if speech_engine == "paid" else 2,
                           lambda n, total: progress(0.3 + 0.35 * n / total, f"Transcribing: {n} of {total}"))
    finally:
        facts["paid_minutes"] = sum(r.get("seconds", 0) for r in todo if r.get("speech_engine") == "paid") / 60
    failed += [{"post_url": r["post_url"], "error": r["error"]} for r in bad]
    rows = [r for r in rows if not r.get("error")]

    # reading, only for videos these models haven't read before
    analyze_rows([r for r in rows if r.get("text_engine") != text_engine], brands, services, text_engine, models,
                 lambda n, total: progress(0.65 + 0.35 * n / total, f"Reading transcripts: {n} of {total}"))
    failed += [{"post_url": r["post_url"], "error": "Couldn't analyze: " + r["error"]} for r in rows if r.get("error")]
    rows = [r for r in rows if not r.get("error")]
    archive.save(rows)
    return pd.DataFrame(rows + failed), facts


def analyze_rows(rows, brands, services, text_engine, models=None, note=lambda n, total: None):
    spoken = [r for r in rows if str(r.get("transcript") or "").strip()]
    if text_engine == "classic":
        analyze_classic(spoken, brands, services, models)
        return
    common = Counter(t["topic"] for r in archive.load().values() for t in r.get("topics_mentioned") or [])
    topics = [t for t, _ in common.most_common(60)]

    def read(row):
        analyze(row, brands, services, topics, text_engine)
        archive.save([row])
    _in_parallel(spoken, read, PAID_AT_ONCE if text_engine == "paid" else 1, note)
