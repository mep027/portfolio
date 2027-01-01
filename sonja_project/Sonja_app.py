# =============================================================================
# Sonja_app.py
#
# Run from the sonja_project folder with: streamlit run Sonja_app.py
# Needs in the same folder:
#   Sonja_Pipeline.py, Sonja_text_analysis.py, Sonja_dashboard.py,
#   Sonja_llm.py, Sonja_run.py, Sonja_insights.py, Sonja_archive.py,
#   Sonja_check.py
#   .streamlit/secrets.toml containing: apify_token = "your_token_here"
#                 and, for paid models: openai_api_key = "your_key_here"
#                 and, for a smaller computer: gemma_model = "gemma4:e4b"
#   (python Sonja_setup.py makes that file and checks everything else)
#   .streamlit/config.toml (black-and-white theme for buttons and sliders)
#
# Layout follows the Cargo "Basic Grid" template: a text column on the left
# (title, inputs, downloads) and a two-column grid of frames on the right,
# one chart per frame. Before a run, the frames are empty placeholders.
# =============================================================================
import html
from datetime import date

import pandas as pd
import streamlit as st

import Sonja_archive as archive
import Sonja_llm as llm
import Sonja_run
from Sonja_check import show_check
from Sonja_insights import build_insights, score_ads, tidy_brand_names
from Sonja_Pipeline import (
    load_watch_words,
    connect_scraper, load_models, init_globals, load_links_and_terms,
    run_topic_modeling, normalize_input_to_urls
)
from Sonja_text_analysis import _as_list, build_chart_data
from Sonja_dashboard import show_dashboard, CHART_TITLES, FONT_URL, PAGE_BG

st.set_page_config(page_title="Sonja — Content Analysis", layout="wide",
                   initial_sidebar_state="collapsed")

# --- Cargo look: one typeface, black ink, no boxes ---
st.markdown("""
<style>
  @import url('__FONT_URL__');
  :root { --ink: rgba(0,0,0,0.85); --bg: __BG__;
          --font: "ABC Arizona Flare", "Arizona Flare", "Fraunces", Georgia, serif; }
  .stApp, .stApp :not([data-testid="stIconMaterial"]):not(.material-symbols-rounded) {
    font-family: var(--font) !important;
    font-variation-settings: "SOFT" 100, "WONK" 0;
  }
  .stApp { background: var(--bg); color: var(--ink); }
  header[data-testid="stHeader"], #MainMenu, footer, [data-testid="stToolbar"],
  [data-testid="stDecoration"] { display: none !important; }
  .block-container { padding: 0.9rem 1rem 2rem !important; max-width: 100% !important; }

  /* left text column stays put while the grid scrolls */
  [data-testid="stHorizontalBlock"] { align-items: flex-start; }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
    position: sticky; top: 0.9rem;
  }

  /* text: Cargo bodycopy */
  .stApp p, .stApp label, .stApp li, .stApp span, .stApp input, .stApp textarea {
    font-size: 1.05rem; font-weight: 300; line-height: 1.25; color: var(--ink);
  }
  .stMarkdown p.c-title { font-size: 1.35rem !important; font-weight: 400 !important; margin: 0 0 0.15em !important; }
  .stMarkdown p.c-p { margin: 0 !important; line-height: 1.2 !important; }
  [data-testid="stMarkdownContainer"]:has(> p.c-p), [data-testid="stMarkdownContainer"]:has(> .c-gap),
  [data-testid="stMarkdownContainer"]:has(> .c-grid) { margin-bottom: 0 !important; }
  .c-gap { height: 1.2em; }
  .c-small, .c-small * { font-size: 0.8rem !important; font-weight: 300 !important; }
  [data-testid="stWidgetLabel"] p { font-size: 0.8rem !important; font-weight: 300 !important; color: rgba(0,0,0,0.6) !important; }
  [data-testid="stVerticalBlock"] { gap: 0.55rem; }

  /* buttons: small outlined pills */
  .stButton > button, .stDownloadButton > button, .stLinkButton > a {
    background: transparent; color: var(--ink); border: 1px solid rgba(0,0,0,0.35); border-radius: 10em;
    padding: 0.1em 0.75em; min-height: 0; line-height: 1.4; box-shadow: none;
  }
  .stButton > button p, .stDownloadButton > button p, .stLinkButton > a p { font-size: 0.85rem !important; font-weight: 300 !important; color: inherit; }
  .stButton > button[kind="primary"], [data-testid="stBaseButton-primary"] {
    background: rgba(0,0,0,0.85) !important; border-color: rgba(0,0,0,0.85) !important; }
  .stButton > button[kind="primary"] p, [data-testid="stBaseButton-primary"] p { color: #fff !important; }
  .stButton > button:hover, .stDownloadButton > button:hover, .stLinkButton > a:hover { background: rgba(255,255,255,0.6); color: var(--ink); border-color: rgba(0,0,0,0.6); }
  .stButton > button:focus:not(:active) { color: inherit; box-shadow: none; }
  [data-testid="stFileUploaderDropzone"] button { padding: 0.1em 0.75em; min-height: 0; border-radius: 10em;
    border: 1px solid rgba(0,0,0,0.35); background: transparent; }
  [data-testid="stFileUploaderDropzone"] button, [data-testid="stFileUploaderDropzone"] button * {
    font-size: 0.85rem !important; font-weight: 300 !important; }

  /* inputs: hairline instead of grey boxes */
  .stTextArea textarea { background: rgba(255,255,255,0.7); border: 1px solid rgba(0,0,0,0.2); border-radius: 0.5rem; }
  [data-testid="stFileUploaderDropzone"] { background: transparent; border: 0; padding: 0; }
  [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
  [data-testid="stExpander"] details { border: 0; border-top: 1px solid rgba(0,0,0,0.15); border-radius: 0; }
  [data-testid="stExpander"] summary { padding-left: 0; }

  /* placeholder frames before a run */
  .c-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1.3rem 1rem; }
  .c-frame { aspect-ratio: 3 / 2; background: rgba(255,255,255,0.55); border-radius: 4px; display: flex; align-items: center; justify-content: center; }
  .c-frame span { font-size: 0.8rem; font-weight: 300; color: rgba(0,0,0,0.4); }
  .c-cap { font-size: 0.8rem; font-weight: 300; margin-top: 0.75em; }
  @media (max-width: 900px) { .c-grid { grid-template-columns: 1fr; } }
</style>
""".replace("__FONT_URL__", FONT_URL).replace("__BG__", PAGE_BG), unsafe_allow_html=True)


def text(s, cls="c-p"):
    st.markdown(f'<p class="{cls}">{html.escape(s)}</p>', unsafe_allow_html=True)


def gap():
    st.markdown('<div class="c-gap"></div>', unsafe_allow_html=True)


SPEECH = {"Free (this computer)": "free", "Paid (OpenAI)": "paid"}
READING = {"Free (Gemma, this computer)": "gemma", "Paid (OpenAI)": "paid", "Original models (free)": "classic"}
READERS = {"gemma": "Read by Gemma, on this computer.", "paid": f"Read by OpenAI {llm.PAID_TEXT}.", "classic": None}


def secret(name):
    try:
        return st.secrets[name]
    except (KeyError, FileNotFoundError):
        return ""


llm.GEMMA = secret("gemma_model") or llm.GEMMA


# --- The original models load only when chosen ---
def get_models():
    with st.spinner("Loading models (first time only)..."):
        models = load_models(secret("apify_token"))
        init_globals(models)  # makes client, sentiment_pipe, ner_pipe, etc. available to pipeline functions
    return models


@st.cache_resource
def get_word_model():
    """spaCy, so 'creams' and 'cream' count as one word. The charts still work without it."""
    try:
        import spacy
        return spacy.load("en_core_web_sm", disable=["parser", "ner"])
    except (ImportError, OSError):
        return None


def make_charts(df, engine, topic_info=None, note=lambda text: None):
    """Score ads, compare videos, and store everything the page shows."""
    if "transcript" in df.columns:
        df = tidy_brand_names(df)
        spoken = df["transcript"].apply(lambda t: isinstance(t, str) and bool(t.strip()))
        judged, check = score_ads(df[spoken])
        for column in ("ad_score", "ad_status"):
            if column in judged:
                df[column] = judged[column]
        nlp, stop = get_word_model(), st.session_state.get("custom_stopwords") or []
        data = build_chart_data(df, {"nlp": nlp}, topic_info, stopwords=stop)
        data["meta"]["reader"] = READERS[engine]
        if spoken.sum():
            from sklearn.feature_extraction.text import CountVectorizer
            words = set(CountVectorizer(stop_words="english").get_stop_words()) | set(stop)
            data["insights"] = build_insights(df[spoken], words, nlp, None if engine == "classic" else engine, check, note,
                                              st.session_state.get("watch_words") or [])
        st.session_state.update(results_df=df, topic_info=topic_info, chart_data=data, run_date=date.today().isoformat())


# --- Config: your Google Sheets URLs ---
sheet_url = "https://docs.google.com/spreadsheets/d/16_5AcCST1SX7YoqlN-XuPIuK_-SdycukYXWhvQXZ4c8/export?format=csv"
links_url = "https://docs.google.com/spreadsheets/d/14iFHVQ1EvN2zp5yU7WbEUnurqGQ-7VCkSuM_PSjVvrw/export?format=csv"


def edit_url(csv_url):
    """Turn a sheet's CSV export link into its normal editing link."""
    return csv_url.split("/export")[0] + "/edit"


def remember_terms(known_brands, known_services, custom_stopwords):
    st.session_state["known_brands"] = known_brands
    st.session_state["known_services"] = known_services
    st.session_state["custom_stopwords"] = custom_stopwords
    st.session_state["watch_words"] = [*load_watch_words(sheet_url), *sorted(known_services), *sorted(known_brands)]


left, right = st.columns([1, 3], gap="medium")

# =============================================================================
# LEFT: text column (title, inputs, downloads)
# =============================================================================
with left:
    head = ["Sonja — Content Analysis", "Instagram + TikTok video transcripts"]
    if "chart_data" in st.session_state:
        meta = st.session_state["chart_data"]["meta"]
        head.append(f"{meta['videos']} videos analyzed · {st.session_state.get('run_date', date.today().isoformat())}")
    st.markdown(f'<p class="c-p c-title">{html.escape(head[0])}</p>'
                '<p class="c-p">' + "<br>".join(html.escape(h) for h in head[1:]) + "</p>",
                unsafe_allow_html=True)
    gap()

    st.link_button("Edit links sheet ↗", edit_url(links_url))
    st.link_button("Edit brands, services & exclude words ↗", edit_url(sheet_url))
    gap()

    input_mode = st.radio("Links", ["Google Sheet", "Paste manually"], horizontal=True)
    if input_mode == "Google Sheet":
        if st.button("Load links from sheet"):
            all_links, known_brands, known_services, custom_stopwords = load_links_and_terms(sheet_url, links_url)
            st.session_state["all_links"] = all_links
            remember_terms(known_brands, known_services, custom_stopwords)
    else:
        raw_input = st.text_area(
            "One link, username, or hashtag per line",
            height=120,
            placeholder="https://www.instagram.com/reel/...\n@someusername\nfashion"
        )
        if st.button("Prepare links"):
            lines = [l.strip() for l in raw_input.split("\n") if l.strip()]
            all_links = [url for line in lines for url in normalize_input_to_urls(line)]
            # still need known_brands/known_services even in manual mode, so pull from the sheet
            _, known_brands, known_services, custom_stopwords = load_links_and_terms(sheet_url, links_url)
            st.session_state["all_links"] = all_links
            remember_terms(known_brands, known_services, custom_stopwords)

    results_limit = st.slider("Max posts per profile/hashtag", 1, 50, 5)

    speech = SPEECH[st.radio("Speech to text", list(SPEECH), key="speech")]
    reading = READING[st.radio("Reading the transcripts", list(READING), key="reading")]
    if "paid" in (speech, reading):
        sent = " and ".join(w for w, on in (("video audio", speech == "paid"), ("captions and transcripts", reading == "paid")) if on)
        text(f"Paid is faster. It sends {sent} to OpenAI and bills your OpenAI account.", "c-p c-small")
    llm.set_openai_key(secret("openai_api_key"))
    if "paid" in (speech, reading) and not secret("openai_api_key"):
        st.warning('Add openai_api_key = "your key" to .streamlit/secrets.toml, then restart the app.')

    scope = st.radio("Charts show", ["Every video so far", "Only this run"], horizontal=True,
                     help="Every video is remembered in sonja_archive.db. More videos make the over-time charts steadier.")

    if "all_links" in st.session_state:
        n_links = len(st.session_state["all_links"])
        text(f"{n_links} link{'' if n_links == 1 else 's'} ready", "c-p c-small")
        if st.button("Run pipeline", type="primary"):
            bar = st.progress(0.0, "Starting")
            try:
                if not secret("apify_token"):
                    raise llm.EngineError("There's no Apify key yet. In Terminal, run: python Sonja_setup.py keys")
                models = get_models() if reading == "classic" else connect_scraper(secret("apify_token"))
                results_df, facts = Sonja_run.run(
                    st.session_state["all_links"], st.session_state["known_brands"], st.session_state["known_services"],
                    results_limit, speech, reading, models, lambda share, words: bar.progress(min(1.0, share), words))
                worked = "transcript" in results_df.columns and results_df["transcript"].notna().any()
                if not worked:
                    # every link failed: show why instead of crashing
                    st.session_state["failed_df"] = results_df
                    st.session_state.pop("chart_data", None)
                    st.rerun()
                bad = results_df[results_df["error"].notna()] if "error" in results_df.columns else results_df.iloc[:0]
                st.session_state["failed_df"] = bad if len(bad) else None
                topic_info = None
                if reading == "classic":
                    bar.progress(1.0, "Finding topics")
                    results_df, topic_info = run_topic_modeling(results_df)
                elif scope == "Every video so far":
                    results_df = archive.table()
                make_charts(results_df, reading, topic_info, lambda words: bar.progress(1.0, words))
                words = f"{facts['reused']} already transcribed, so reused." if facts["reused"] else ""
                if facts["paid_minutes"]:
                    words += f" Paid speech to text: {facts['paid_minutes']:.1f} minutes, about ${facts['paid_minutes'] * llm.SPEECH_PRICE:.2f}."
                st.session_state["run_facts"] = words.strip()
            except llm.EngineError as problem:
                bar.empty()
                st.error(f"{problem} Anything finished so far is saved.")
            else:
                st.rerun()
    if st.session_state.get("run_facts"):
        text(st.session_state["run_facts"], "c-p c-small")

    gap()
    saved = len(archive.load())
    if saved and st.button(f"Chart all {saved} saved videos"):
        with st.spinner("Comparing videos..."):
            try:
                make_charts(archive.table(), reading)
            except llm.EngineError as problem:
                st.error(str(problem))
            else:
                st.session_state["failed_df"] = None
                st.rerun()

    if saved and not st.session_state.get("checking") and st.button("Check the ad labels"):
        st.session_state["checking"] = True
        st.rerun()
    if st.session_state.get("checking") and st.button("Back to the charts"):
        st.session_state["checking"] = False
        st.rerun()

    old_csv = st.file_uploader("Or chart a results CSV from an earlier run", type="csv")
    if old_csv is not None and st.button("Chart this CSV"):
        results_df = pd.read_csv(old_csv)
        bar = st.progress(0.0, "Reading transcripts")
        try:
            rows = [{k: (None if isinstance(v, float) and pd.isna(v) else _as_list(v) if isinstance(v, str) and v.startswith("[") else v) for k, v in r.items()}
                    for r in results_df.to_dict("records")]
            known = archive.load()           # a video already read keeps its answers, so nothing is read twice
            rows = [{**r, **{k: v for k, v in known.get(r.get("post_url"), {}).items() if v is not None}} for r in rows]
            todo = [r for r in rows if isinstance(r.get("transcript"), str) and r.get("text_engine") != reading]
            models = get_models() if reading == "classic" and todo else None
            Sonja_run.analyze_rows(todo, st.session_state.get("known_brands", []), st.session_state.get("known_services", []), reading, models,
                                   lambda n, total: bar.progress(n / total, f"Reading transcripts: {n} of {total}"))
            archive.save(rows)
            make_charts(pd.DataFrame(rows), reading, None, lambda words: bar.progress(1.0, words))
        except llm.EngineError as problem:
            bar.empty()
            st.error(f"{problem} Anything finished so far is saved.")
        else:
            st.session_state["failed_df"] = None
            st.rerun()

    if "results_df" in st.session_state:
        gap()
        csv = st.session_state["results_df"].to_csv(index=False).encode("utf-8")
        st.download_button("Download CSV", csv, f"{date.today()}_results.csv", "text/csv")

    gap()
    text(f"Sonja Content Pipeline © {date.today().year}", "c-p c-small")

# =============================================================================
# RIGHT: grid of frames, one chart each
# =============================================================================
with right:
    if st.session_state.get("checking"):
        show_check()
        st.stop()                    # no charts here: they would give the answers away
    fdf = st.session_state.get("failed_df")
    if fdf is not None:
        cols = [c for c in ["post_url", "error"] if c in fdf.columns]
        if "chart_data" in st.session_state:
            with st.expander(f"{len(fdf)} link{'' if len(fdf) == 1 else 's'} or videos didn't work"):
                st.dataframe(fdf[cols] if cols else fdf)
        else:
            text("No videos were transcribed. Every link failed, for these reasons:")
            st.dataframe(fdf[cols] if cols else fdf)
            gap()
    if "chart_data" in st.session_state:
        show_dashboard(st.session_state["chart_data"], side=False, height=1100,
                       run_date=st.session_state.get("run_date"))
        table = st.session_state["results_df"]
        if "ad_status" in table.columns and table["ad_status"].notna().any():
            with st.expander("Why each video was judged an ad or not"):
                text("Sorted from most to least ad-like. This judges the wording. It can't prove that someone was paid.", "c-p c-small")
                cols = [c for c in ["owner", "ad_status", "ad_score", "ad_reason", "disclosure_language_found", "summary", "post_url"] if c in table.columns]
                st.dataframe(table[table["ad_status"].notna()].sort_values("ad_score", ascending=False)[cols], hide_index=True,
                             column_config={"post_url": st.column_config.LinkColumn("post", display_text="open")})
        with st.expander("Data table"):
            st.dataframe(st.session_state["results_df"])
            if st.session_state.get("topic_info") is not None:
                text("Topic model summary")
                st.dataframe(st.session_state["topic_info"])
    else:
        frames = "".join(
            f'<figure style="margin:0"><div class="c-frame"><span>Run the pipeline to fill this frame</span></div>'
            f'<div class="c-cap">{html.escape(t)}</div></figure>'
            for t in CHART_TITLES
        )
        st.markdown(f'<div class="c-grid">{frames}</div>', unsafe_allow_html=True)

# cd /Users/matthew/Documents/GitHub/portfolio/sonja_project
# streamlit run Sonja_app.py
