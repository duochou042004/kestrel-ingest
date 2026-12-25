# kestrel-ingest

Scrapes a Zendesk help center into clean Markdown, syncs only the changes to a Gemini File Search store once a day, and answers support questions from it with cited URLs.

| File | Role |
|---|---|
| `kestrel/scraper.py` | Zendesk API → `data/articles/<slug>.md` (399 articles) + `data/state.json` |
| `kestrel/uploader.py` | Chunks, uploads the delta through the API, logs file and chunk counts |
| `main.py` | Daily job: scrape, then sync, then exit (non-zero on any failure) |
| `kestrel/ask.py` | The assistant: answers any question from the docs (system prompt + File Search) |
| `web/` | KestrelBot: the same assistant as a web page (Astro on Cloudflare Workers), [live demo](https://kestrel-ingest.duongchausky.workers.dev), limited to 5 questions a minute per visitor |

## Setup
Needs Python 3.13 and a [Gemini API key](https://aistudio.google.com/apikey).
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env    # then fill in API_KEY
```

## Run locally
```bash
python main.py                                          # scrape + upload the delta (first run: ~11 min)
python -m kestrel.ask                                   # chat: ask anything about the docs, Ctrl+C to quit
python -m kestrel.ask "How do I add a YouTube video?"   # or ask one question and exit
pip install pytest && python -m pytest -q               # tests, no network or key needed
```
Or with Docker, which runs once and exits 0:
```bash
docker build -t main.py .
docker run -e API_KEY=... main.py
```

## Daily job
A GitLab CI schedule runs the Docker image once a day at about 08:10 UTC ([config](.gitlab-ci.yml), [public mirror](https://gitlab.com/duochou042004/kestrel-ingest)). GitHub Actions never fired its own schedule for this new repo, so [that workflow](.github/workflows/daily-ingest.yml) is kept for manual runs only.
**Logs:** [a scheduled run](https://gitlab.com/duochou042004/kestrel-ingest/-/jobs/19306454775) · [all runs](https://gitlab.com/duochou042004/kestrel-ingest/-/pipelines) · [latest log file](https://gitlab.com/duochou042004/kestrel-ingest/-/jobs/artifacts/main/raw/last-run.log?job=ingest) (downloads). No sign-in needed.

**Delta:** each article's Markdown is hashed and compared with the hash stored as metadata in the File Search store, so the job needs no disk between runs. It logs `added`, `updated`, `skipped`, plus `removed` and `failed`.

## Chunking
- **300 words with a 50-word overlap.** Gemini's white-space chunker counts words (512 max). 300 fits one how-to section; the overlap keeps consecutive steps connected.
- **`Article URL:` is repeated** at every section, about every 150 words, and at the end. The model only sees the retrieved chunks, so a URL found only at the top could not be cited. Result: 1545 of 1549 chunks carry their URL.

## Sample answer
One `ask.py` session, two questions. The screenshot is not from AI Studio because the Playground offers no File Search tool, so it cannot query this store.

![OptiBot answering "How do I add a YouTube video?" and a question about an offline screen, with cited article URLs](assets/terminal-output.png)
