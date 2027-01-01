# =============================================================================
# Sonja_check.py
#
# The "check the ad labels" page. A person judges videos without seeing the
# app's answer, and the two are compared.
#
# Videos that openly say they're ads are left out: that answer isn't a judgment.
# The rest are picked evenly from the app's three groups (likely, unclear,
# likely not), then weighted back, so the results describe ALL the undisclosed
# videos and not just the evenly mixed sample.
# =============================================================================
import math
import random

import pandas as pd
import streamlit as st

import Sonja_archive as archive
from Sonja_insights import score_ads

GROUPS = ["Likely ad", "Unclear", "Likely not an ad"]
CHOICES = {"Ad": "ad", "Not an ad": "not", "Can't tell": "unsure"}
SHOW_AFTER = 20          # judged videos needed before the score can be opened, so it can't sway the first answers


# -----------------------------------------------------------------------------
# PICKING AND SCORING
# -----------------------------------------------------------------------------
def undisclosed():
    """{post_url: row} for every saved video the app had to judge by its wording."""
    df = archive.table()
    if df.empty or "ad_llm" not in df.columns:
        return {}
    df = df[df["transcript"].apply(lambda t: isinstance(t, str) and bool(t.strip()))]
    df, _ = score_ads(df)
    return {r["post_url"]: r for r in df.to_dict("records") if r.get("ad_status") in GROUPS}


def pick(videos, size, have=()):
    """Keep the videos already in the sample and add more, as evenly across the three groups as possible."""
    sample = [u for u in have if u in videos]
    left = {g: sorted(u for u, r in videos.items() if r["ad_status"] == g and u not in sample) for g in GROUPS}
    shuffle = random.Random(7)
    for urls in left.values():
        shuffle.shuffle(urls)
    count = {g: sum(videos[u]["ad_status"] == g for u in sample) for g in GROUPS}
    new = []
    while len(sample) + len(new) < size and any(left.values()):
        g = min((g for g in GROUPS if left[g]), key=lambda g: count[g])
        new.append(left[g].pop())
        count[g] += 1
    shuffle.shuffle(new)                                       # the order gives nothing away
    return sample + new


def likely_range(share, n):
    """95% range for a share measured on n videos (Wilson)."""
    if n <= 0:
        return 0.0, 1.0
    z = 1.96
    middle = (share + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(share * (1 - share) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, middle - half), min(1.0, middle + half)


def compare(videos, labels):
    """How the app's groups line up with one person's labels ({post_url: 'ad' | 'not' | 'unsure'})."""
    judged = [(videos[u]["ad_status"], v) for u, v in labels.items() if u in videos]
    sure = [(g, v) for g, v in judged if v != "unsure"]
    cell = {(g, v): sum(1 for x in sure if x == (g, v)) for g in GROUPS for v in ("ad", "not")}
    size = {g: sum(r["ad_status"] == g for r in videos.values()) for g in GROUPS}
    done = {g: cell[g, "ad"] + cell[g, "not"] for g in GROUPS}
    weight = {g: size[g] / done[g] if done[g] else 0.0 for g in GROUPS}      # how many real videos each judged one stands for

    def share(top, bottom):
        """Weighted share with its range. top and bottom are lists of (group, label) cells."""
        total = sum(weight[c[0]] * cell[c] for c in bottom)
        if not total:
            return None
        value = sum(weight[c[0]] * cell[c] for c in top) / total
        worth = total ** 2 / sum(weight[c[0]] ** 2 * cell[c] for c in bottom)      # uneven weights make a sample worth fewer videos
        return {"value": value, "range": likely_range(value, worth), "n": sum(cell[c] for c in bottom)}

    yes, no, maybe = GROUPS[0], GROUPS[2], GROUPS[1]
    decided = [(yes, "ad"), (yes, "not"), (no, "ad"), (no, "not")]
    not_ads = share([(yes, "not"), (no, "not")], decided)
    return {"cell": cell, "size": size, "judged": len(judged), "unsure": len(judged) - len(sure), "sure": len(sure),
            "match": share([(yes, "ad"), (no, "not")], decided),
            "guess": max(not_ads["value"], 1 - not_ads["value"]) if not_ads else None,
            "precision": share([(yes, "ad")], [(yes, "ad"), (yes, "not")]),
            "recall": share([(yes, "ad")], [(yes, "ad"), (maybe, "ad"), (no, "ad")]),
            "unchecked": [g for g in GROUPS if size[g] and not done[g]],
            "unclear_share": size[maybe] / max(1, sum(size.values()))}


def two_people(a, b):
    """How often two people agree on the videos both were sure about, and the same corrected for luck (Cohen's kappa)."""
    both = [(a[u], b[u]) for u in a if u in b and "unsure" not in (a[u], b[u])]
    if len(both) < 10:
        return None
    n = len(both)
    same = sum(x == y for x, y in both) / n
    p, q = sum(x == "ad" for x, _ in both) / n, sum(y == "ad" for _, y in both) / n
    luck = p * q + (1 - p) * (1 - q)
    return {"n": n, "same": same, "kappa": (same - luck) / (1 - luck) if luck < 1 else None}


# -----------------------------------------------------------------------------
# PAGE
# -----------------------------------------------------------------------------
def _percent(v):
    return f"{100 * v:.0f}%"


def _result(column, title, r, meaning):
    column.metric(title, _percent(r["value"]) if r else "-")
    if r:
        low, high = r["range"]
        column.caption(f"{meaning} Could be {_percent(low)} to {_percent(high)}, from {r['n']} videos.")
    else:
        column.caption(meaning + " Not enough labels yet.")


def show_score(videos, everyone, person):
    labels = everyone[person]
    c = compare(videos, labels)
    st.markdown("#### How Sonja compares with " + person)
    a, b, d = st.columns(3)
    _result(a, "Matches overall", c["match"], "When Sonja picks a side, how often you agree.")
    _result(b, "Right when it says ad", c["precision"], "Precision: 'likely ad' videos you also called ads.")
    _result(d, "Ads it catches", c["recall"], "Recall: of the ads you spotted, the share Sonja called likely.")
    if c["guess"] is not None:
        st.write(f"Always giving the more common answer would match {_percent(c['guess'])} of the time, so that's the number to beat.")
    st.table(pd.DataFrame([{"Sonja said": g, "You: ad": c["cell"][g, "ad"], "You: not an ad": c["cell"][g, "not"]} for g in GROUPS]).set_index("Sonja said"))
    st.caption(f"The table counts the videos you labeled. The percentages are adjusted to describe all {sum(c['size'].values())} undisclosed videos. "
               f"Sonja called {_percent(c['unclear_share'])} of those unclear, which count as missed if they were ads. You couldn't tell on {c['unsure']}.")
    if c["unchecked"]:
        st.warning("You haven't labeled any of these yet, so the percentages leave them out: " + ", ".join(c["unchecked"]) + ".")

    for other in everyone:
        if other != person and (t := two_people(labels, everyone[other])):
            st.write(f"**{person} and {other} agree on {_percent(t['same'])}** of the {t['n']} videos you both labeled"
                     + (f" (kappa {t['kappa']:.2f}, where 0 is luck and 1 is perfect)." if t["kappa"] is not None else ".")
                     + " Sonja can't be expected to do much better than two people do.")

    if c["match"]:
        low, high = c["match"]["range"]
        words = (f"On {c['sure']} undisclosed videos judged by a person who couldn't see the app's answer, Sonja matched that judgment an estimated "
                 f"{_percent(c['match']['value'])} of the time when it picked a side (95% range {_percent(low)} to {_percent(high)}).")
        st.write("**A sentence you can use**")
        st.code(words, language=None, wrap_lines=True)

    rows = [{"video": videos[u].get("owner"), "you": {"ad": "Ad", "not": "Not an ad", "unsure": "Can't tell"}[v], "Sonja": videos[u]["ad_status"],
             "Sonja's reason": videos[u].get("ad_reason"), "post": u} for u, v in labels.items() if u in videos]
    link = {"post": st.column_config.LinkColumn("post", display_text="open")}
    wrong = [r for r in rows if (r["you"], r["Sonja"]) in (("Ad", "Likely not an ad"), ("Not an ad", "Likely ad"))]
    if wrong:
        st.write("**Where you disagree.** Look for a pattern, such as one kind of video it keeps getting wrong.")
        st.dataframe(pd.DataFrame(wrong), hide_index=True, column_config=link)
    st.download_button("Download labels", pd.DataFrame(rows).to_csv(index=False).encode("utf-8"), "sonja_ad_labels.csv", "text/csv")


def show_check():
    st.markdown("#### Check the ad labels")
    videos = undisclosed()
    if len(videos) < 10:
        st.write("This needs at least 10 saved videos that have been read by Gemma or the paid model and don't say they're ads. "
                 f"There are {len(videos)} so far. Run the pipeline or upload an older results CSV first.")
        return
    st.write("Judge each video before you know what Sonja thinks. Use one rule every time: **would you bet this person was paid, or given the product to post about it?** "
             "Videos that openly say they're ads are left out.")
    a, b = st.columns(2)
    person = a.text_input("Your name", key="check_person", placeholder="So two people can label separately").strip()
    size = b.select_slider("Videos to label", [30, 50, 75, 100], value=50, key="check_size")
    if not person:
        st.write("Type your name to start.")
        return
    old = archive.sample()
    sample = pick(videos, max(size, len([u for u in old if u in videos])), old)
    if sample != old:
        archive.save_sample(sample)
    sample = sample[:size]
    everyone = archive.labels()
    mine = everyone.get(person, {})
    waiting = [u for u in sample if u not in mine]
    done = len(sample) - len(waiting)
    st.progress(done / len(sample), f"{done} of {len(sample)} labeled" + ("" if len(sample) == size else ". That's every undisclosed video saved so far."))

    if waiting:
        url = waiting[0]
        video = videos[url]
        with st.container(border=True):
            st.markdown("**Caption**")
            st.text(str(video.get("caption") or "No caption"))
            st.markdown("**What they say**")
            st.text(video["transcript"])
            if str(url).startswith("http"):
                st.link_button("Watch the post", url)
        for column, (name, value) in zip(st.columns(4), CHOICES.items()):
            if column.button(name, key=f"{value}_{url}", width="stretch"):
                archive.save_label(url, person, value)
                st.rerun()
    else:
        st.success("All done.")
    last = archive.last_label(person)
    if last and st.button("Undo my last label"):
        archive.remove_label(last, person)
        st.rerun()

    counted = sum(1 for u in mine if u in videos)
    if not waiting or counted >= SHOW_AFTER:
        if not waiting or st.toggle("Show the score so far", help="Better to finish first, so it doesn't sway your answers."):
            show_score(videos, everyone, person)
    else:
        st.caption(f"The score opens after {SHOW_AFTER} labels, so it can't sway your first answers.")
