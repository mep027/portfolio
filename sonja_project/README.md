# Sonja: content analysis

Collects Instagram and TikTok videos, turns the speech into text, and charts what people are talking about: topics, brands, sentiment, likely ads, and how they change over time.

It runs on your own computer and opens in your web browser.

## What you need to download

| What | Why | Needed? | Cost |
|---|---|---|---|
| Python 3.12 | Runs the app | Yes | Free |
| ffmpeg | Pulls the sound out of videos | Yes | Free |
| Apify account and key | Collects the videos | Yes | $5 of free use each month, no card needed |
| Ollama and Gemma | Reads the transcripts on your computer | For the free choice | Free, 7 to 19 GB |
| OpenAI account and key | Faster reading and transcribing | Only for the Paid choices | Pay for what you use |

**Free or paid?** Gemma's larger model is best with 32 GB of memory or more. The smaller one suits other computers, but is less accurate. On an older or small laptop, Paid is easier.
To see your memory on a Mac: Apple menu > About This Mac.

## Set up on a Mac (once, about 30 to 60 minutes)

Open **Terminal** (press Cmd + Space, type Terminal, press Return). Paste one line at a time and wait for each to finish.

### 1. Install Python and ffmpeg

Homebrew installs other tools. If `brew --version` shows a number, skip the first line.

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

It asks for your Mac password. Nothing shows while you type. If it ends with "Next steps", paste those lines too. Then:

```
brew install python@3.12 ffmpeg
```

### 2. Open the Sonja folder in Terminal

Put the folder somewhere permanent, such as Documents. Type `cd` and a space, drag the folder from Finder into the Terminal window, and press Return.

### 3. Install the app's packages

```
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

`(.venv)` at the start of the line means Sonja's environment is on.

### 4. Make your Apify key

1. Sign up at https://apify.com
2. Open https://console.apify.com/settings/integrations
3. Copy your API token.

### 5. Add the key and check everything

```
python Sonja_setup.py
```

Paste the Apify key when asked. Press Return to skip the OpenAI key if you don't have one yet. Then it checks the computer:

- **OK**: done.
- **FIX**: needed. The line below it says what to do.
- **LATER**: optional.

Run it again whenever something stops working.

### 6. Get the free model (skip if you'll only use Paid)

1. Install Ollama from https://ollama.com/download and open it.
2. The check in step 5 shows the exact line to paste, such as `ollama pull gemma4:26b`.

## Start the app each time

Open Terminal, go to the folder as in step 2, then:

```
source .venv/bin/activate
python -m streamlit run Sonja_app.py
```

To stop it, press Ctrl + C in Terminal. For the free model, Ollama has to be open.

## Use it

1. Click **Load links from sheet**, or choose **Paste manually**.
2. Keep **Max posts** low (2 or 3) the first time. More posts use more Apify credit.
3. Choose free or paid for **Speech to text** and **Reading the transcripts**.
4. Click **Run pipeline**.

Every video is saved in `sonja_archive.db`, so a saved video isn't transcribed or paid for twice. Back that file up: it holds your history.

To see how well the ad labels work, click **Check the ad labels** and label some videos yourself.

## Add or change keys later

```
python Sonja_setup.py keys
```

Paste the new key, or press Return to leave one as it is. Then stop and restart the app.

The keys are saved in `.streamlit/secrets.toml`, which is hidden in Finder (press Cmd + Shift + . to show it). `secrets_example.toml` shows what it looks like.

- Never email, screenshot or upload `secrets.toml`. `.gitignore` keeps it off GitHub.
- If a key gets out, delete it on the Apify or OpenAI site and make a new one.
- Each person should use their own keys, because use is billed to the key's owner.

**OpenAI:** make a key at https://platform.openai.com/api-keys and add credit under Billing. A ChatGPT subscription doesn't include this. Set a monthly limit there too.

## The two Google Sheets

Both need **Share > General access > Anyone with the link > Viewer**. Anyone with the link can then read them, so keep private notes elsewhere.

| Sheet | Column names in the first row |
|---|---|
| Links | `link_url or hashtag` |
| Brands | `brands`, `services`, `exclude_words`, and optionally `watch_words` |

To use different sheets, change `sheet_url` and `links_url` in `Sonja_app.py`. Keep `/export?format=csv` at the end.

## What leaves your computer

- **Free:** links go to Apify, which collects the posts. Transcribing and reading happen on your computer.
- **Paid:** video audio, or captions and transcripts, also go to OpenAI. The app says which.

## If something goes wrong

| What you see | What to do |
|---|---|
| `command not found: python` or `streamlit` | Run `source .venv/bin/activate` in the Sonja folder |
| `There's no Apify key yet` | `python Sonja_setup.py keys` |
| Every link failed, with 401 or "token" | The Apify key is wrong or was deleted. Add it again |
| Every link failed, with "usage" or "limit" | The month's Apify credit is used up |
| `Can't reach Ollama` | Open the Ollama app |
| `Gemma isn't installed` | Paste the `ollama pull` line it shows |
| Gemma is very slow | Use Paid, or set `gemma_model = "gemma4:e4b"` in `secrets.toml` and run `ollama pull gemma4:e4b` |
| `out of credit` | Add credit on the OpenAI site, or switch to free |

## Windows

Use PowerShell. These lines replace the Mac ones:

```
winget install Python.Python.3.12
winget install Gyan.FFmpeg
```

Close PowerShell, open it again, go to the folder, then:

```
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process RemoteSigned
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m spacy download en_core_web_sm
python Sonja_setup.py
```

To start it each time, run the `Set-ExecutionPolicy` and `Activate` lines, then `python -m streamlit run Sonja_app.py`.

## Optional: the original models

The "Original models (free)" choice needs several more gigabytes:

```
python -m pip install -r requirements_original_models.txt
```

## What each file does

| File | Job |
|---|---|
| `Sonja_app.py` | The page you see |
| `Sonja_setup.py` | Keys and computer check |
| `Sonja_run.py` | One run from start to finish |
| `Sonja_Pipeline.py` | Collects posts, downloads video, pulls out the sound |
| `Sonja_llm.py` | The free and paid models |
| `Sonja_text_analysis.py`, `Sonja_insights.py` | Words, topics, ads, changes over time |
| `Sonja_dashboard.py` | The charts and search |
| `Sonja_check.py` | The ad label checker |
| `Sonja_archive.py` | Remembers every video |
