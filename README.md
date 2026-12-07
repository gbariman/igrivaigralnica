# Igriva igralnica

Source of [igrivaigralnica.com](https://www.igrivaigralnica.com), moved from Squarespace to GitHub Pages in December 2026.
It is a static site built with [Eleventy](https://www.11ty.dev/). Every push to `main` rebuilds and publishes it automatically.

## Where things are

| What | Where |
| --- | --- |
| Stories and activities | `src/igralnica/`, `src/prvi-koraki/`, `src/telovadnica/`, `src/delavnica/` — one Markdown file per post |
| Other pages (O meni, O projektu, download pages …) | `src/*.md` |
| Downloadable files (PDFs etc.) | `src/s/` — served at `/s/<file name>`, same addresses as on Squarespace |
| Images | `src/images/<section>/<post>/` |
| Intro text above each list | `src/_data/intro_*.json` |
| Menu, Facebook link, redirects | `src/_data/site.json` |
| Look and feel | `src/css/style.css`, `src/_includes/` |

## Add a new post

1. Copy an existing file in the section, for example `src/igralnica/vitez.md`, and rename it. The file name becomes the web address (`/igralnica/<file name>/`).
2. Change the `title`, `date` and `description` at the top and write the text below in Markdown.
3. Put images in `src/images/igralnica/<file name>/` and PDFs in `src/s/`, then link them as `/images/...` and `/s/...`.
4. Commit and push. The site updates in about a minute.

## Run it locally

```bash
npm install
npm start
```

Then open http://localhost:8080.

## Migration tools

`tools/` holds the scripts used to move the site from Squarespace (`convert.py` turns the saved Squarespace pages into Markdown, `verify.py` checks every page, file and link, `dedupe_images.py` removes duplicate images, `add_excerpts.py` adds the list summaries; run it after `convert.py`). They are only needed if the migration is ever redone.

## Printable book

`tools/make_book.sh` builds an A4 PDF of the whole site (one chapter per section, contents with page numbers, QR codes for printable materials and videos) into `book/output/igriva-igralnica.pdf`. `tools/make_book.sh telovadnica` builds a single chapter. It needs the Python environment in `.venv` (`python3 -m venv .venv && .venv/bin/pip install weasyprint segno beautifulsoup4 pillow`) and Homebrew's `pango`. Print styles are in `book/book.css`; fonts in `book/fonts` (Poppins, SIL Open Font License).
