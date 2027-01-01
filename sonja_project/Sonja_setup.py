# =============================================================================
# Sonja_setup.py
#
#   python Sonja_setup.py         checks everything and says how to fix what's missing
#   python Sonja_setup.py keys    adds or changes the keys
#
# Keys are saved in .streamlit/secrets.toml on this computer. They are never
# printed. The only places they go are Apify and OpenAI, to check they work.
# =============================================================================
import getpass
import importlib.util
import json
import os
import re
import shutil
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("This is Python %d.%d, which is too old. Turn on the Sonja environment first (see 'Start the app each time' in README.md), then run this again." % sys.version_info[:2])
import tomllib

HERE = Path(__file__).resolve().parent
SECRETS = HERE / ".streamlit" / "secrets.toml"
IGNORE = [".streamlit/secrets.toml", "sonja_archive.db", "*_scraped_data.csv", "*_topic_info.csv", "*_results.csv", "sonja_ad_labels.csv", ".venv/", "__pycache__/", ".DS_Store"]
PACKAGES = {"streamlit": "streamlit", "pandas": "pandas", "numpy": "numpy", "requests": "requests", "tqdm": "tqdm", "sklearn": "scikit-learn",
            "apify_client": "apify-client", "faster_whisper": "faster-whisper", "ollama": "ollama", "openai": "openai", "spacy": "spacy"}
ORIGINAL = ["torch", "transformers", "sentence_transformers", "bertopic", "umap", "hdbscan"]
KEYS = {"apify_token": ("Apify", "needed, collects the videos", "https://console.apify.com/settings/integrations"),
        "openai_api_key": ("OpenAI", "optional, only for the Paid choices", "https://platform.openai.com/api-keys")}
WINDOWS = sys.platform == "win32"
todo = []


def ok(text):
    print("  OK    ", text)


def fix(text, how, needed=True):
    print("  FIX   " if needed else "  LATER ", text, "\n          ->", how)
    if needed:
        todo.append(text)


def memory_gb():
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (AttributeError, ValueError, OSError):
        return 0


def read_secrets():
    try:
        return tomllib.loads(SECRETS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"{SECRETS} has a typing mistake: {e}\nEach line should look like: apify_token = \"the key\"")


def set_secret(name, value):
    """Change one line and leave the rest of the file alone."""
    text = SECRETS.read_text(encoding="utf-8")
    line = f"{name} = {json.dumps(value)}"
    text, changed = re.subn(rf"(?m)^[ \t]*{name}[ \t]*=.*$", lambda m: line, text, count=1)
    SECRETS.write_text(text if changed else line + "\n" + text, encoding="utf-8")


def make_files():
    SECRETS.parent.mkdir(exist_ok=True)
    if not SECRETS.exists():
        model = "gemma4:26b" if memory_gb() >= 31 else "gemma4:e4b"
        SECRETS.write_text("# Sonja's private keys. Never share, email or upload this file.\n"
                           "# To change them: python Sonja_setup.py keys\n\n"
                           f'apify_token = ""\nopenai_api_key = ""\ngemma_model = "{model}"\n', encoding="utf-8")
        if not WINDOWS:
            SECRETS.chmod(0o600)                       # only this user can read it
        print("Made .streamlit/secrets.toml, the file that holds the keys.")
    look = SECRETS.parent / "config.toml"
    if not look.exists():
        look.write_text('[theme]\nbase = "light"\nprimaryColor = "#262626"\n', encoding="utf-8")
    ignore = HERE / ".gitignore"
    have = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    missing = [x for x in IGNORE if x not in have.splitlines()]
    if missing:
        ignore.write_text(have + ("\n" if have and not have.endswith("\n") else "") + "\n".join(missing) + "\n", encoding="utf-8")


def ask_keys():
    print("\nPaste each key and press Return. Nothing appears while you paste, which is normal.")
    print("Press Return on its own to skip a key and add it another day.\n")
    for name, (who, why, where) in KEYS.items():
        now = "already saved" if read_secrets().get(name) else "not added yet"
        print(f"{who} ({why}), {now}\n  Get it at {where}")
        value = getpass.getpass("  Key: ").strip().strip("\"'")
        if not value:
            print("  Skipped.\n")
        elif " " in value or len(value) < 20:
            print("  That doesn't look like a whole key, so nothing was changed. Run this again to retry.\n")
        else:
            set_secret(name, value)
            print("  Saved.\n")


def check_apify(key):
    if not key:
        return fix("Apify key not added yet", "python Sonja_setup.py keys")
    try:
        import requests
        code = requests.get("https://api.apify.com/v2/users/me", headers={"Authorization": f"Bearer {key}"}, timeout=20).status_code
    except Exception:
        return fix("Couldn't reach Apify to check the key", "check the internet connection and run this again")
    ok("Apify key works") if code == 200 else fix("Apify didn't accept the key", "copy it again, then: python Sonja_setup.py keys")


def check_openai(key):
    if not key:
        return fix("OpenAI key not added. The free choices work without it", "when you want Paid: python Sonja_setup.py keys", needed=False)
    try:
        import requests
        code = requests.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=20).status_code
    except Exception:
        return fix("Couldn't reach OpenAI to check the key", "check the internet connection and run this again", needed=False)
    if code == 200:
        ok("OpenAI key works (Paid also needs credit on the account)")
    elif code == 403:
        ok("OpenAI key saved. It's a restricted key, so the first Paid run is the real test")
    else:
        fix("OpenAI didn't accept the key", "copy it again, then: python Sonja_setup.py keys", needed=False)


def check_gemma(model):
    try:
        import ollama
        have = [m.model for m in ollama.list().models]
    except Exception:
        return fix("Ollama isn't running", "install it from https://ollama.com/download, open it, and run this again. Not needed if you only use Paid", needed=False)
    if model in have:
        ok(f"Gemma is installed ({model})")
    else:
        fix(f"Gemma isn't downloaded yet ({model})", f"ollama pull {model}   Not needed if you only use Paid", needed=False)


def check_sheets():
    import csv
    import io

    import requests
    app = (HERE / "Sonja_app.py").read_text(encoding="utf-8")
    for name, label, columns in (("links_url", "Links sheet", ["link_url or hashtag"]), ("sheet_url", "Brands sheet", ["brands", "services", "exclude_words"])):
        url = re.search(rf'(?m)^{name}\s*=\s*"([^"]+)"', app)
        try:
            page = requests.get(url[1], timeout=20)
            head = next(csv.reader(io.StringIO(page.content.decode("utf-8-sig"))), [])
            good = page.ok and "html" not in page.headers.get("content-type", "")
        except Exception:
            good, head = False, []
        if not good:
            fix(f"{label} can't be opened", "in Google Sheets: Share > General access > Anyone with the link > Viewer")
        elif any(c not in head for c in columns):
            fix(f"{label} is missing a column", f"the first row needs: {', '.join(columns)}")
        else:
            ok(f"{label} opens")


def check():
    print("\nChecking this computer\n")
    v = sys.version_info
    ok(f"Python {v.major}.{v.minor}") if (3, 11) <= v[:2] <= (3, 13) else fix(f"Python {v.major}.{v.minor}", "Python 3.12 is the safest choice (see README.md)")
    missing = [pip for module, pip in PACKAGES.items() if importlib.util.find_spec(module) is None]
    ok("Python packages") if not missing else fix("Missing packages: " + ", ".join(missing), "python -m pip install -r requirements.txt")
    if importlib.util.find_spec("en_core_web_sm"):
        ok("Word list (spaCy)")
    else:
        fix("Word list (spaCy) is missing, so 'cream' and 'creams' count separately", "python -m spacy download en_core_web_sm", needed=False)
    if shutil.which("ffmpeg"):
        ok("ffmpeg")
    else:
        fix("ffmpeg is missing (it pulls the sound out of videos)", "winget install Gyan.FFmpeg   then open a new window" if WINDOWS else "brew install ffmpeg")
    s = read_secrets()
    if importlib.util.find_spec("requests"):
        check_apify(s.get("apify_token"))
        check_openai(s.get("openai_api_key"))
        check_sheets()
    check_gemma(s.get("gemma_model") or "gemma4:26b")
    if any(importlib.util.find_spec(m) is None for m in ORIGINAL):
        fix("The original models aren't installed. Most people won't need them", "python -m pip install -r requirements_original_models.txt", needed=False)
    else:
        ok("Original models")
    if todo:
        print(f"\n{len(todo)} thing{'s' if len(todo) > 1 else ''} to fix. Do the FIX lines above, then run this again: python Sonja_setup.py\n")
    else:
        print("\nREADY. Start the app with: python -m streamlit run Sonja_app.py\n")


if __name__ == "__main__":
    first = not SECRETS.exists()
    make_files()
    if first or "keys" in sys.argv[1:]:
        ask_keys()
    check()
