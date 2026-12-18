# YouTube Manager

A small tool that lets Claude manage the YouTube channel through the official YouTube Data API v3
and YouTube Analytics API v2.

What it does:
- Uploads videos with title, description, tags, thumbnail, playlist and a scheduled publish time.
- Changes visibility (private / unlisted / public) and edits titles, descriptions and thumbnails.
- Updates the channel bio, keywords and banner.
- Manages playlists and homepage sections.
- Reads analytics per video and reads or replies to comments.

Every command that changes the channel only shows a preview unless it is run with `--yes`.

Not possible through the API (YouTube Studio only): channel name, handle, profile picture, channel trailer.

## Setup

1. One-time Google Cloud setup: see [SETUP.md](SETUP.md).
2. Python environment (Python 3.12):
   ```
   py -3.12 -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   ```
3. Sign in: `.\.venv\Scripts\python youtube.py auth`

## Usage

```
.\.venv\Scripts\python youtube.py channel
.\.venv\Scripts\python youtube.py list
.\.venv\Scripts\python youtube.py stats --days 28
.\.venv\Scripts\python youtube.py upload "D:\path\video.mp4" --title "..." --desc-file desc.txt --thumb thumb.jpg
.\.venv\Scripts\python youtube.py visibility <video_id> public --yes
```

Full command list: the docstring at the top of `youtube.py`.
