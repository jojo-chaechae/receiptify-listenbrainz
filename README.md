# Receiptify for ListenBrainz

Generates a receipt of a [ListenBrainz](https://listenbrainz.org) user's top tracks for a
chosen period (this week, last month, last year, all time, and so on). Enter a ListenBrainz
username, pick a period, and download the receipt as an image.

Live at https://jojo-chaechae.github.io/receiptify-listenbrainz/.

This is a fork of [michellexliu/receiptify](https://github.com/michellexliu/receiptify),
which was inspired by https://www.instagram.com/albumreceipts/. The original supports
Spotify and Last.fm; this fork only uses ListenBrainz, whose API is public and needs no key.

## How it works

The site is static and runs entirely in the browser. It calls the
[ListenBrainz API](https://listenbrainz.readthedocs.io/en/latest/users/api/) directly:

- `/1/user/<name>/listen-count` to check the username exists
- `/1/stats/user/<name>/recordings` for the top 10 tracks in the chosen range
- `/1/metadata/recording/` for track lengths

ListenBrainz computes stats over calendar periods and updates them about once a day, so a
recent period may have no stats yet.

The page is `public/index.html` and the logic is in `public/listenbrainz.js`.

## Running locally

Serve the `public/` folder with any static file server, for example:

    python3 -m http.server -d public 8000

Then open http://localhost:8000.

## Command line

`receipt.py` renders the same receipt straight to a PNG, without the site. It needs
Python 3.9+ and Pillow (`pip install pillow`), and uses the fonts and images in `public/`.

    python3 receipt.py <username> [--range RANGE] [-o FILE] [-n COUNT]

`--range` is one of `this_week`, `week`, `this_month`, `month` (default), `quarter`,
`half_yearly`, `this_year`, `year`, `all_time`. The output defaults to
`receiptify-<username>-<range>.png`; `-n` sets the number of tracks (default 10).

## Deployment

Every push to `main` deploys `public/` to GitHub Pages through
`.github/workflows/pages.yml`.
