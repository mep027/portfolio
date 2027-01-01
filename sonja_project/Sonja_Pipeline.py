# =============================================================================
# Sonja_Pipeline.py  (REBUILT FROM CHAT HISTORY, 2026-10-07)
#
# Assembled from the latest version of each function in the Claude chat
# "Technologies for extracting water from humidity" (Sonja project).
# The Apify token is NOT in this file. It lives in .streamlit/secrets.toml
# and is passed into load_models(token) by Sonja_app.py.
# =============================================================================

# IMPORTS

# The heavy model libraries are imported inside load_models(), so the app opens
# quickly and Gemma or paid runs don't have to load them at all.
import os
import re
import subprocess
import time
from datetime import date

import pandas as pd
import requests
import streamlit as st
from apify_client import ApifyClient  # apify scraper connection
from sklearn.feature_extraction.text import CountVectorizer
from tqdm import tqdm


# =============================================================================
# MODEL AND CONFIGURATION
# =============================================================================

@st.cache_resource
def load_models(token):
    import spacy
    from bertopic import BERTopic
    from bertopic.representation import MaximalMarginalRelevance
    from bertopic.vectorizers import ClassTfidfTransformer
    from faster_whisper import WhisperModel
    from hdbscan import HDBSCAN
    from sentence_transformers import SentenceTransformer
    from transformers import pipeline
    from umap import UMAP

    client = ApifyClient(token)

    # WHISPER transcribing (faster-whisper; can go lower than "base" for less cpu)
    model = WhisperModel("base", device="cpu", compute_type="int8")

    nlp = spacy.load("en_core_web_sm", disable=["parser", "ner"])

    representation_model = MaximalMarginalRelevance(diversity=0.3)  # reduces redundant near-duplicate words in each topic
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")  # fast, solid general-purpose option

    # RoBERTa sentiment model
    sentiment_pipe = pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment-latest")

    # BERTopic stop words
    custom_stopwords = list(CountVectorizer(stop_words="english").get_stop_words()) + [
        "like", "just", "gonna", "know", "yeah", "okay", "im", "dont", "didnt",
        "thats", "youre", "its", "hes", "shes",
        # lifestyle-noise: generic across the whole corpus, not topic-distinguishing
        "worth", "expensive", "money", "thing", "number", "stuff", "want",
        "purchase", "girl", "single"
    ]

    # words to see if it seems like an AD
    disclosure_phrases = {
        "gifted", "sponsored", "#ad", "#sponsored", "paid partnership",
        "thanks to", "partnered with", "in partnership with", "brand partner",
        "this post is sponsored", "affiliate link", "commission"
    }

    # POS tokenizer for BERTopic (needs nlp, so it is nested here)
    def pos_tokenizer(text):
        doc = nlp(text)
        return [token.lemma_.lower() for token in doc if token.pos_ in ("NOUN", "ADJ", "PROPN") and not token.is_stop]

    vectorizer_model = CountVectorizer(
        tokenizer=pos_tokenizer,
        stop_words=custom_stopwords,
        ngram_range=(1, 2),
        lowercase=False,
        min_df=2  # word must appear in at least 2 documents
    )

    # BERTopic parameters tuned for small datasets
    umap_model = UMAP(n_neighbors=5, n_components=5, min_dist=0.0, metric='cosine', random_state=42)
    hdbscan_model = HDBSCAN(min_cluster_size=3, min_samples=1, metric='euclidean', cluster_selection_method='eom')

    topic_model = BERTopic(
        umap_model=umap_model,
        hdbscan_model=hdbscan_model,
        vectorizer_model=vectorizer_model,
        representation_model=representation_model,
        min_topic_size=3,
        ctfidf_model=ClassTfidfTransformer(reduce_frequent_words=True)
    )

    # NER and zero-shot models
    #ner_pipe = pipeline("ner", model="dslim/bert-base-NER", aggregation_strategy="simple")
    ner_pipe = pipeline("ner", model="Jean-Baptiste/roberta-large-ner-english", aggregation_strategy="simple")  # better on spoken/slang text, slower
    classifier = pipeline("zero-shot-classification", model="facebook/bart-large-mnli")

    return {
        "client": client, "whisper_model": model, "nlp": nlp,
        "sentiment_pipe": sentiment_pipe, "ner_pipe": ner_pipe, "classifier": classifier,
        "embedding_model": embedding_model, "topic_model": topic_model,
        "pos_tokenizer": pos_tokenizer, "disclosure_phrases": disclosure_phrases,
        "custom_stopwords": custom_stopwords
    }


def connect_scraper(token):
    """All that Gemma and paid runs need from this file: the Apify connection."""
    global client
    client = ApifyClient(token)


def init_globals(models):
    """Takes the dict from load_models() and sets module-level globals so the
    functions below (which reference bare client, ner_pipe, etc.) work as-is."""
    global client, model, nlp, sentiment_pipe, ner_pipe, classifier
    global disclosure_phrases, custom_stopwords, topic_model
    client = models["client"]
    model = models["whisper_model"]
    nlp = models["nlp"]
    sentiment_pipe = models["sentiment_pipe"]
    ner_pipe = models["ner_pipe"]
    classifier = models["classifier"]
    disclosure_phrases = models["disclosure_phrases"]
    custom_stopwords = models["custom_stopwords"]
    topic_model = models["topic_model"]


# =============================================================================
# LINKS + KNOWN TERMS (google sheet with known brands, services, exclude words)
# =============================================================================

def strip_query_params(url):
    return url.split("?")[0]


def load_known_terms(url):
    df = pd.read_csv(url)
    brands = set(df["brands"].dropna().str.lower().str.strip())
    services = set(df["services"].dropna().str.lower().str.strip())
    exclude_words = set(df["exclude_words"].dropna().str.lower().str.strip())
    return brands, services, exclude_words


def load_watch_words(url):
    """Optional: a "watch_words" column in the brands sheet, for anything else she wants to follow."""
    df = pd.read_csv(url)
    return sorted(set(df["watch_words"].dropna().astype(str).str.lower().str.strip()) - {""}) if "watch_words" in df.columns else []


def normalize_input_to_urls(raw_input):
    raw_input = raw_input.strip()
    if raw_input.startswith("http"):
        return [raw_input]
    if raw_input.startswith("@"):                      # a username, not a hashtag
        name = raw_input.lstrip("@")
        return [f"https://www.instagram.com/{name}/", f"https://www.tiktok.com/@{name}"]
    tag = raw_input.lstrip("#")
    return [
        f"https://www.instagram.com/explore/tags/{tag}/",
        f"https://www.tiktok.com/tag/{tag}/"
    ]


def match_known_terms(text, term_set):
    if not text:
        return []
    text_lower = text.lower()
    return [t for t in term_set if t in text_lower]


def load_links_and_terms(sheet_url, links_url):
    links_df = pd.read_csv(links_url)
    links_df["normalized_links"] = links_df["link_url or hashtag"].dropna().apply(normalize_input_to_urls)
    all_links = [url for sublist in links_df["normalized_links"] for url in sublist]

    known_brands, known_services, sheet_exclude_words = load_known_terms(sheet_url)

    custom_stopwords = list(CountVectorizer(stop_words="english").get_stop_words()) + [
        "like", "just", "gonna", "know", "yeah", "okay", "im", "dont", "didnt",
        "thats", "youre", "its", "hes", "shes",
        "worth", "expensive", "money", "thing", "number", "stuff", "want",
        "purchase", "girl", "single"
    ] + list(sheet_exclude_words)

    return all_links, known_brands, known_services, custom_stopwords


# =============================================================================
# STEP 1: CLASSIFY + SCRAPE (Instagram and TikTok)
# =============================================================================

def classify_instagram_link(url):
    if re.search(r'instagram\.com/(p|reel)/[\w-]+', url):
        return "post"
    elif re.search(r'instagram\.com/explore/tags/([\w-]+)', url):
        return "hashtag"
    elif re.search(r'instagram\.com/([\w.]+)/?(\?.*)?$', url):
        return "profile"
    else:
        return "unknown"


def classify_tiktok_link(url):
    if re.search(r'tiktok\.com/@[\w.]+/video/\d+', url):
        return "video"
    elif re.search(r'tiktok\.com/tag/([\w-]+)', url):
        return "hashtag"
    elif re.search(r'tiktok\.com/@[\w.]+/?$', url):
        return "profile"
    else:
        return "unknown"


def scrape_instagram_hashtag(url, results_limit=20):
    hashtag = re.search(r'tags/([\w-]+)', url).group(1)
    run_input = {
        "hashtags": [hashtag],
        "resultsType": "posts",
        "resultsLimit": results_limit
    }
    run = client.actor("apify/instagram-hashtag-scraper").call(run_input=run_input)
    return list(client.dataset(run.default_dataset_id).iterate_items())


def scrape_instagram(url, results_limit=20):
    clean_url = strip_query_params(url)
    link_type = classify_instagram_link(clean_url)

    if link_type == "post":
        run_input = {"resultsType": "posts", "directUrls": [clean_url], "resultsLimit": 1}
        run = client.actor("apify/instagram-scraper").call(run_input=run_input)
        return list(client.dataset(run.default_dataset_id).iterate_items())

    elif link_type == "profile":
        run_input = {"resultsType": "posts", "directUrls": [clean_url], "resultsLimit": results_limit}
        run = client.actor("apify/instagram-scraper").call(run_input=run_input)
        return list(client.dataset(run.default_dataset_id).iterate_items())

    elif link_type == "hashtag":
        return scrape_instagram_hashtag(clean_url, results_limit=results_limit)  # dedicated hashtag actor

    else:
        print(f"Couldn't classify: {url}")
        return []


def fetch_tiktok_video_url(webVideoUrl):
    """Fetches just the downloadable video URL for one specific TikTok video."""
    run_input = {
        "postURLs": [webVideoUrl],
        "resultsPerPage": 1,
        "shouldDownloadVideos": True,
        "shouldDownloadCovers": False,
        "downloadSubtitlesOptions": "NEVER_DOWNLOAD_SUBTITLES",
        "proxyCountryCode": "None"
    }
    run = client.actor("clockworks/tiktok-scraper").call(run_input=run_input)
    items = list(client.dataset(run.default_dataset_id).iterate_items())
    if items and items[0].get("mediaUrls"):
        return items[0]["mediaUrls"][0]
    return None


def scrape_tiktok(url, results_limit=20):
    clean_url = strip_query_params(url)
    link_type = classify_tiktok_link(clean_url)

    if link_type == "video":
        # Single video: fetch directly, video URL included in one call
        run_input = {
            "postURLs": [clean_url],
            "resultsPerPage": 1,
            "shouldDownloadVideos": True,
            "shouldDownloadCovers": False,
            "downloadSubtitlesOptions": "NEVER_DOWNLOAD_SUBTITLES",
            "proxyCountryCode": "None"
        }
        run = client.actor("clockworks/tiktok-scraper").call(run_input=run_input)
        return list(client.dataset(run.default_dataset_id).iterate_items())

    elif link_type == "profile":
        # Step 1: fast metadata-only scrape (no video download yet)
        run_input = {
            "profiles": [clean_url],
            "profileScrapeSections": ["videos"],
            "profileSorting": "latest",
            "resultsPerPage": results_limit,
            "excludePinnedPosts": False,
            "shouldDownloadVideos": False,
            "proxyCountryCode": "None"
        }
        run = client.actor("clockworks/tiktok-scraper").call(run_input=run_input)
        items = list(client.dataset(run.default_dataset_id).iterate_items())

        # Step 2: fetch each video's URL individually
        for item in items:
            if item.get("error"):
                continue  # skip fetching for already-errored items
            web_url = item.get("webVideoUrl")
            if web_url:
                item["mediaUrls"] = [fetch_tiktok_video_url(web_url)]
        return items

    elif link_type == "hashtag":
        hashtag = re.search(r'tag/([\w-]+)', clean_url).group(1)
        # Step 1: fast metadata-only scrape
        run_input = {
            "hashtags": [hashtag],
            "resultsPerPage": results_limit,
            "shouldDownloadVideos": False,
            "proxyCountryCode": "None"
        }
        run = client.actor("clockworks/tiktok-scraper").call(run_input=run_input)
        items = list(client.dataset(run.default_dataset_id).iterate_items())

        # Step 2: fetch each video's URL individually
        for item in items:
            if item.get("error"):
                continue
            web_url = item.get("webVideoUrl")
            if web_url:
                item["mediaUrls"] = [fetch_tiktok_video_url(web_url)]
        return items

    else:
        print(f"Couldn't classify: {url}")
        return []


def classify_and_scrape(url, results_limit=20):
    """Top-level dispatcher: Instagram vs. TikTok."""
    if "instagram.com" in url:
        return scrape_instagram(url, results_limit=results_limit)
    elif "tiktok.com" in url:
        return scrape_tiktok(url, results_limit=results_limit)
    else:
        print(f"Unrecognized platform: {url}")
        return []


# =============================================================================
# STEP 2: EXTRACT (normalize each platform's fields into shared columns)
# =============================================================================

def extract_reel_data(item):
    if item.get("error"):
        raise ValueError(f"Scrape error: {item.get('errorDescription', item['error'])}")

    return {
        "video_url": item.get("videoUrl"),
        "caption": item.get("caption"),
        "likes": item.get("likesCount"),
        "comments_count": item.get("commentsCount"),
        "hashtags": item.get("hashtags"),
        "post_url": item.get("url"),
        "owner": item.get("ownerUsername"),
        "timestamp": item.get("timestamp"),
        "shortcode": item.get("shortCode"),  # needed for filenames in Step 3
        "is_paid_partnership": item.get("paidPartnership"),
        "is_affiliate": item.get("affiliate"),
        "sponsors": item.get("sponsors"),
    }


def extract_tiktok_data(item):
    if item.get("error"):
        raise ValueError(f"Scrape error: {item.get('errorCode', item['error'])}")

    return {
        "video_url": item.get("mediaUrls", [None])[0] if item.get("mediaUrls") else None,
        "caption": item.get("text"),
        "likes": item.get("diggCount"),
        "comments_count": item.get("commentCount"),
        "shares": item.get("shareCount"),
        "plays": item.get("playCount"),
        "hashtags": [h.get("name") for h in item.get("hashtags", [])] if item.get("hashtags") else [],
        "post_url": item.get("webVideoUrl"),
        "owner": item.get("authorMeta", {}).get("name"),
        "timestamp": item.get("createTimeISO"),
        "shortcode": item.get("id"),
        "is_paid_partnership": item.get("isSponsored", False),
        "is_affiliate": item.get("hasTikTokShopProduct", False),
    }


# =============================================================================
# STEP 3: DOWNLOAD VIDEO + EXTRACT AUDIO  (requires ffmpeg installed)
# =============================================================================

def parse_kvs_url(url):
    """Extract the key-value-store ID and record key from an Apify-hosted video URL."""
    match = re.search(r'key-value-stores/([^/]+)/records/([^/?]+)', url)
    if not match:
        return None, None
    return match.group(1), match.group(2)


def download_tiktok_video(video_url, video_path):
    store_id, record_key = parse_kvs_url(video_url)
    if not store_id:
        raise ValueError(f"Couldn't parse key-value-store URL: {video_url}")

    record = client.key_value_store(store_id).get_record(record_key)
    video_bytes = record["value"]  # binary content

    with open(video_path, "wb") as f:
        f.write(video_bytes)


def download_video(video_url, video_path, max_retries=2):
    for attempt in range(max_retries + 1):
        try:
            r = requests.get(video_url, stream=True, timeout=15)
            r.raise_for_status()
            with open(video_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
            return True
        except Exception as e:
            if attempt < max_retries:
                time.sleep(2)
                continue
            raise e


def download_and_extract_audio(video_url, shortcode, video_dir="videos", audio_dir="audio"):
    os.makedirs(video_dir, exist_ok=True)
    os.makedirs(audio_dir, exist_ok=True)

    video_path = f"{video_dir}/{shortcode}.mp4"
    audio_path = f"{audio_dir}/{shortcode}.wav"

    if "key-value-stores" in video_url:  # Apify-hosted (TikTok)
        download_tiktok_video(video_url, video_path)
    else:  # direct CDN link (Instagram)
        r = requests.get(video_url, stream=True)
        r.raise_for_status()  # clear error if the download itself failed (404, 403, etc.)
        with open(video_path, 'wb') as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)

    if os.path.getsize(video_path) < 1000:  # suspiciously small = likely a failed download
        raise ValueError(f"Downloaded video file is too small, likely a failed download: {video_path}")

    subprocess.run([
        "ffmpeg", "-i", video_path, "-vn",
        "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        audio_path, "-y"
    ], check=True)

    return audio_path


# =============================================================================
# STEP 4-7: TRANSCRIBE, SENTIMENT, BRANDS (NER), CATEGORY, SPONSORSHIP
# =============================================================================

#def transcribe_audio(audio_path):
#    segments, info = model.transcribe(audio_path)
#    return " ".join([seg.text for seg in segments])
def transcribe_audio(audio_path):
    # Read the 16 kHz mono WAV that ffmpeg made, so faster-whisper doesn't
    # have to open the file with PyAV (avoids the 'metadata_errors' bug).
    import wave
    import numpy as np
    with wave.open(audio_path, "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments, info = model.transcribe(audio)
    return " ".join([seg.text for seg in segments])


def get_sentiment(text):
    if not text:
        return None
    return sentiment_pipe(text[:512])[0]  # [0] grabs the single result dict, not the list wrapper


def clean_transcript_for_ner(text):  # cleans specifically for NER to put words back together
    if not text:
        return text
    # collapse stray spaces around hyphens/apostrophes that break tokenization
    text = re.sub(r'\s*-\s*', '', text)   # "Buga - boo" -> "Bugaboo"
    text = re.sub(r"\s+'\s*", "'", text)  # "Farmer ' s" -> "Farmer's"
    text = re.sub(r'\s+', ' ', text).strip()
    return text


# Named Entity Recognition; Hugging Face NER model
def get_brands(text, min_score=0.85):
    if not text:
        return None
    entities = ner_pipe(text)
    brands = [
        e["word"] for e in entities
        if e["entity_group"] == "ORG"
        and e["score"] >= min_score
        and len(e["word"]) > 2  # drops single/double-letter fragments
    ]
    return brands


# Zero-shot classification for product categories
def classify_product_category(text):
    if not text:
        return None
    candidate_products = ["skincare", "clothing", "makeup", "tech gadget", "food/beverage", "home goods"]
    result = classifier(text, candidate_products)
    return result["labels"][0]  # top predicted category


def check_disclosure_language(caption, transcript):
    combined_text = f"{caption or ''} {transcript or ''}".lower()
    found = [phrase for phrase in disclosure_phrases if phrase in combined_text]
    return found


# True if ANY sponsorship signal fired (defensive about missing columns)
def combine_all_sponsorship_signals(row):
    if pd.notna(row.get("error")):
        return None

    sponsors_list = row.get("sponsors")
    has_sponsors = bool(sponsors_list) if isinstance(sponsors_list, list) else False

    disclosure_list = row.get("disclosure_language_found")
    has_disclosure = bool(disclosure_list) if isinstance(disclosure_list, list) else False

    return bool(
        row.get("is_paid_partnership") is True or
        row.get("is_affiliate") is True or
        has_sponsors or
        has_disclosure
    )


# =============================================================================
# MAIN LOOP: Running Steps 1-7
# =============================================================================

def run_pipeline(links, known_brands, known_services, results_limit=2):
    today_str = date.today().isoformat()
    output_filename = f"{today_str}_scraped_data.csv"

    all_results = []

    for url in tqdm(links, desc="Processing pipeline"):
        try:
            items = classify_and_scrape(url, results_limit=results_limit)  # one call handles both platforms
            if not items:
                raise ValueError("No data returned from scraper")

            for item in items:
                try:
                    if "instagram.com" in url:
                        reel_data = extract_reel_data(item)
                    elif "tiktok.com" in url:
                        reel_data = extract_tiktok_data(item)
                    else:
                        continue

                    if not reel_data.get("video_url"):
                        print(f"Skipping non-video post: {reel_data.get('post_url')}")
                        continue

                    reel_data["audio_path"] = download_and_extract_audio(
                        reel_data["video_url"], reel_data["shortcode"]
                    )
                    reel_data["transcript"] = transcribe_audio(reel_data["audio_path"])

                    reel_data["disclosure_language_found"] = check_disclosure_language(
                        reel_data["caption"], reel_data["transcript"]
                    )

                    reel_data["likely_sponsored"] = bool(
                        reel_data.get("is_paid_partnership") or
                        reel_data.get("is_affiliate") or
                        reel_data["disclosure_language_found"]
                    )

                    sentiment = get_sentiment(reel_data["transcript"])
                    reel_data["sentiment_label"] = sentiment["label"] if sentiment else None
                    reel_data["sentiment_score"] = sentiment["score"] if sentiment else None

                    cleaned_transcript = clean_transcript_for_ner(reel_data["transcript"])
                    ner_brands = get_brands(cleaned_transcript)
                    exact_brands = match_known_terms(reel_data["transcript"], known_brands)
                    reel_data["brands_mentioned"] = list(set(ner_brands + exact_brands))

                    reel_data["services_mentioned"] = match_known_terms(reel_data["transcript"], known_services)
                    reel_data["product_category"] = classify_product_category(reel_data["transcript"])

                    all_results.append(reel_data)

                except Exception as inner_e:
                    print(f"Failed on item within {url}: {inner_e}")
                    all_results.append({"post_url": url, "error": str(inner_e)})

        except Exception as e:
            print(f"Failed on {url}: {e}")
            all_results.append({"post_url": url, "error": str(e)})

        if len(all_results) % 5 == 0:
            pd.DataFrame(all_results).to_csv(output_filename, index=False)

    results_df = pd.DataFrame(all_results)
    results_df["sponsored_flag"] = results_df.apply(combine_all_sponsorship_signals, axis=1)
    results_df.to_csv(output_filename, index=False)

    return results_df


# =============================================================================
# STEP 8: TOPIC MODELING (skips gracefully when there is too little data)
# =============================================================================

def run_topic_modeling(results_df, output_filename="topic_output.csv"):
    valid_mask = results_df["transcript"].notna()
    valid_transcripts = results_df.loc[valid_mask, "transcript"].tolist()

    min_docs_needed = 6  # matches umap n_neighbors=5, needs at least n_neighbors+1
    if len(valid_transcripts) < min_docs_needed:
        print(f"Only {len(valid_transcripts)} valid transcripts, skipping topic modeling (need at least {min_docs_needed}).")
        results_df.to_csv(output_filename, index=False)
        return results_df, None  # no topic_info available

    topics, probs = topic_model.fit_transform(valid_transcripts)

    results_df.loc[valid_mask, "topic"] = topics
    results_df.loc[valid_mask, "topic_probability"] = probs

    results_df.to_csv(output_filename, index=False)

    topic_info = topic_model.get_topic_info()
    today_str = date.today().isoformat()
    topic_info.to_csv(f"{today_str}_topic_info.csv", index=False)

    return results_df, topic_info