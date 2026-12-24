"""YouTube channel manager (YouTube Data API v3 + YouTube Analytics API v2).

One-time setup: see SETUP.md (client secret goes in secrets/client_secret.json).

Every command that CHANGES the channel only prints what it would do, unless --yes is given.
Claude shows that preview to the creator and runs it with --yes only after the creator's OK.

  python youtube.py auth                         # sign in once (opens the browser)
  python youtube.py channel                      # channel info, bio, stats
  python youtube.py list [--n 50]                # my latest videos: id, visibility, views
  python youtube.py show <video_id>              # full details of one video
  python youtube.py stats [--days 28] [--n 20]   # analytics per video (views, watch time, retention)

  python youtube.py upload <file> --title "..." --desc-file d.txt [--tags a,b]
         [--privacy private|unlisted|public] [--publish-at 2026-12-20T18:30:00+05:30]
         [--thumb t.png] [--playlist <id>] [--category 27] [--lang hi] --yes
  python youtube.py update <video_id> [--title] [--desc-file] [--tags] [--privacy]
         [--publish-at] [--thumb] --yes
  python youtube.py visibility <video_id> private|unlisted|public --yes
  python youtube.py delete <video_id> --yes      # PERMANENT: deletes the video from the channel
  python youtube.py bio --desc-file bio.txt [--keywords "a b c"] --yes   # channel description
  python youtube.py banner <image.png> --yes      # channel banner (2048x1152 min, 6 MB max)
  python youtube.py playlists                    # list playlists
  python youtube.py playlist-create "Title" [--desc "..."] [--privacy public] --yes
  python youtube.py playlist-add <playlist_id> <video_id> --yes
  python youtube.py sections                     # homepage sections (shelves)
  python youtube.py section-add <playlist_id> [--position 0] --yes   # playlist shelf on homepage
  python youtube.py section-add <pl1> <pl2> ... --title "Shelf" [--position 1] --yes  # multi-playlist shelf
  python youtube.py section-delete <section_id> --yes
  python youtube.py comments <video_id> [--n 20]
  python youtube.py reply <comment_id> "text" --yes

Not possible through the API (do these in YouTube Studio): channel name, handle, profile picture,
channel trailer, featured video, monetisation settings.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRETS = ROOT / "secrets"
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "youtube_token.json"
SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

sys.stdout.reconfigure(encoding="utf-8")


# ---------------------------------------------------------------- auth
def creds(interactive: bool = False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    c = None
    if TOKEN.exists():
        c = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if c and c.valid:
        return c
    if c and c.expired and c.refresh_token:
        try:
            c.refresh(Request())
            TOKEN.write_text(c.to_json(), encoding="utf-8")
            return c
        except Exception as e:  # refresh token revoked / expired (7 days in "Testing" mode)
            print(f"Token refresh failed ({e}); signing in again.")
    if not CLIENT.exists():
        sys.exit(f"Missing {CLIENT}. Follow SETUP.md first.")
    if not interactive:
        print("Not signed in yet: opening the browser for Google sign-in...")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    c = flow.run_local_server(port=0, prompt="consent", open_browser=True)
    SECRETS.mkdir(exist_ok=True)
    TOKEN.write_text(c.to_json(), encoding="utf-8")
    return c


def yt():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds(), cache_discovery=False)


def yta():
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=creds(), cache_discovery=False)


def my_channel(api, parts="snippet,statistics,brandingSettings,contentDetails,status"):
    r = api.channels().list(part=parts, mine=True).execute()
    if not r.get("items"):
        sys.exit("No channel found on this Google account.")
    return r["items"][0]


# ---------------------------------------------------------------- helpers
def confirm(args, summary: dict) -> bool:
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not args.yes:
        print("\nPREVIEW ONLY: nothing changed. Re-run with --yes to apply.")
        return False
    return True


def read_text(path: str | None) -> str | None:
    if not path:
        return None
    t = Path(path).read_text(encoding="utf-8").strip()
    return t


def check_meta(title, desc, tags):
    if title is not None:
        if len(title) > 100:
            sys.exit(f"Title is {len(title)} chars (max 100).")
        if "<" in title or ">" in title:
            sys.exit("Title can't contain < or >.")
    if desc is not None:
        if len(desc.encode("utf-8")) > 5000:
            sys.exit(f"Description is {len(desc.encode('utf-8'))} bytes (max 5000).")
        if "<" in desc or ">" in desc:
            sys.exit("Description can't contain < or >.")
    if tags is not None and len(",".join(tags)) > 500:
        sys.exit("Tags exceed 500 characters total.")


def parse_tags(s):
    return [t.strip() for t in s.split(",") if t.strip()] if s else None


def check_publish_at(publish_at, privacy):
    if not publish_at:
        return
    try:
        when = dt.datetime.fromisoformat(publish_at)
    except ValueError:
        sys.exit("--publish-at must be ISO time with offset, e.g. 2026-12-20T18:30:00+05:30")
    if when.tzinfo is None:
        sys.exit("--publish-at needs a timezone offset, e.g. +05:30")
    if when <= dt.datetime.now(dt.timezone.utc):
        sys.exit("--publish-at is in the past.")
    if privacy not in (None, "private"):
        sys.exit("A scheduled video must be uploaded as private (YouTube makes it public at --publish-at).")


def set_thumb(api, vid, path):
    from googleapiclient.http import MediaFileUpload
    p = Path(path)
    if p.stat().st_size > 2 * 1024 * 1024:
        sys.exit(f"Thumbnail {p.name} is over 2 MB; export it as JPG.")
    api.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(p))).execute()
    print(f"Thumbnail set: {p.name}")


def human(n):
    n = int(n)
    return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.1f}K" if n >= 1e3 else str(n)


# ---------------------------------------------------------------- read commands
def cmd_auth(a):
    creds(interactive=True)
    ch = my_channel(yt(), "snippet")
    print(f"Signed in. Channel: {ch['snippet']['title']} ({ch['id']})")


def cmd_channel(a):
    ch = my_channel(yt())
    s, st, b = ch["snippet"], ch["statistics"], ch.get("brandingSettings", {}).get("channel", {})
    print(f"Channel:      {s['title']}  ({ch['id']})  {s.get('customUrl', '')}")
    print(f"Subscribers:  {human(st.get('subscriberCount', 0))}   Views: {human(st.get('viewCount', 0))}"
          f"   Videos: {st.get('videoCount')}")
    print(f"Country/lang: {b.get('country', '-')} / {s.get('defaultLanguage', '-')}")
    print(f"Keywords:     {b.get('keywords', '-')}")
    print(f"\nBio (description):\n{s.get('description', '')}")


def uploads_ids(api, n):
    pl = my_channel(api, "contentDetails")["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while len(ids) < n:
        r = api.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50,
                                     pageToken=tok).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    return ids[:n]


def videos(api, ids):
    out = []
    for i in range(0, len(ids), 50):
        r = api.videos().list(part="snippet,status,statistics,contentDetails",
                              id=",".join(ids[i:i + 50])).execute()
        out += r["items"]
    return out


def cmd_list(a):
    api = yt()
    for v in videos(api, uploads_ids(api, a.n)):
        st = v["status"]
        vis = st["privacyStatus"] + (f" -> {st['publishAt']}" if st.get("publishAt") else "")
        print(f"{v['id']}  {v['snippet']['publishedAt'][:10]}  {vis:<10} "
              f"{human(v['statistics'].get('viewCount', 0)):>6} views  {v['snippet']['title']}")


def cmd_show(a):
    v = videos(yt(), [a.video_id])
    if not v:
        sys.exit("Video not found.")
    v = v[0]
    s, st = v["snippet"], v["status"]
    print(f"Title:      {s['title']}\nVisibility: {st['privacyStatus']}  publishAt={st.get('publishAt', '-')}")
    print(f"Published:  {s['publishedAt']}   Duration: {v['contentDetails']['duration']}")
    print(f"Stats:      {json.dumps(v['statistics'])}")
    print(f"Tags:       {', '.join(s.get('tags', []))}")
    print(f"Category:   {s.get('categoryId')}   Lang: {s.get('defaultAudioLanguage', '-')}")
    print(f"\nDescription:\n{s.get('description', '')}")


def cmd_stats(a):
    api = yt()
    ch = my_channel(api, "id")
    end = dt.date.today()
    start = end - dt.timedelta(days=a.days)
    r = yta().reports().query(
        ids=f"channel=={ch['id']}", startDate=str(start), endDate=str(end),
        metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
                "subscribersGained,likes,comments,shares",
        dimensions="video", sort="-views", maxResults=a.n).execute()
    rows = r.get("rows", [])
    titles = {v["id"]: v["snippet"]["title"] for v in videos(api, [x[0] for x in rows])} if rows else {}
    print(f"Last {a.days} days ({start} -> {end})")
    print(f"{'views':>7} {'watch min':>9} {'avg dur':>7} {'avg %':>6} {'+subs':>5}  title")
    for vid, views, mins, avd, avp, subs, likes, com, sh in rows:
        print(f"{views:>7} {mins:>9} {int(avd)//60}:{int(avd)%60:02d}   {avp:>5.1f} {subs:>5}  "
              f"{titles.get(vid, vid)[:70]}  [{vid}]")
    if a.json:
        Path(a.json).write_text(json.dumps(r, indent=2), encoding="utf-8")
        print(f"Raw report -> {a.json}")


def cmd_playlists(a):
    r = yt().playlists().list(part="snippet,status,contentDetails", mine=True, maxResults=50).execute()
    for p in r["items"]:
        print(f"{p['id']}  {p['status']['privacyStatus']:<8} {p['contentDetails']['itemCount']:>3} videos"
              f"  {p['snippet']['title']}")


def cmd_sections(a):
    api = yt()
    ch = my_channel(api, "id")
    r = api.channelSections().list(part="snippet,contentDetails", channelId=ch["id"]).execute()
    for s in r.get("items", []):
        sn = s["snippet"]
        print(f"{s['id']}  pos={sn.get('position')}  {sn['type']:<22} {sn.get('title', '')}  "
              f"{s.get('contentDetails', {})}")


def cmd_comments(a):
    r = yt().commentThreads().list(part="snippet", videoId=a.video_id, maxResults=a.n,
                                   order="time", textFormat="plainText").execute()
    for t in r.get("items", []):
        c = t["snippet"]["topLevelComment"]
        s = c["snippet"]
        print(f"[{c['id']}] {s['authorDisplayName']} ({s['publishedAt'][:10]}, "
              f"{t['snippet']['totalReplyCount']} replies): {s['textDisplay']}")


# ---------------------------------------------------------------- write commands
def cmd_upload(a):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    f = Path(a.file)
    if not f.exists():
        sys.exit(f"File not found: {f}")
    desc = read_text(a.desc_file) or ""
    tags = parse_tags(a.tags)
    check_meta(a.title, desc, tags)
    privacy = "private" if a.publish_at else a.privacy
    check_publish_at(a.publish_at, a.privacy if a.privacy != "private" else None)
    body = {
        "snippet": {"title": a.title, "description": desc, "categoryId": a.category,
                    "defaultLanguage": a.lang, "defaultAudioLanguage": a.lang},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "embeddable": True, "publicStatsViewable": True},
    }
    if tags:
        body["snippet"]["tags"] = tags
    if a.publish_at:
        body["status"]["publishAt"] = a.publish_at
    summary = {"action": "UPLOAD", "file": str(f), "size_MB": round(f.stat().st_size / 2**20),
               **body, "thumbnail": a.thumb, "playlist": a.playlist}
    if not confirm(a, summary):
        return
    api = yt()
    media = MediaFileUpload(str(f), chunksize=32 * 2**20, resumable=True)
    req = api.videos().insert(part="snippet,status", body=body, media_body=media,
                              notifySubscribers=True)
    resp, tries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                print(f"  uploaded {status.progress() * 100:5.1f}%", flush=True)
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 8:
                tries += 1
                time.sleep(2 ** tries)
                continue
            raise
        except (ConnectionError, TimeoutError, OSError):
            if tries >= 8:
                raise
            tries += 1
            time.sleep(2 ** tries)
    vid = resp["id"]
    print(f"Uploaded: https://youtu.be/{vid}  (visibility: {resp['status']['privacyStatus']})")
    if a.thumb:
        set_thumb(api, vid, a.thumb)
    if a.playlist:
        api.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": a.playlist, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
        print(f"Added to playlist {a.playlist}")
    log = ROOT / "uploads.log"
    with log.open("a", encoding="utf-8") as fh:
        fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{vid}\t{privacy}\t{f.name}\t{a.title}\n")


def cmd_update(a):
    api = yt()
    v = api.videos().list(part="snippet,status", id=a.video_id).execute()
    if not v["items"]:
        sys.exit("Video not found.")
    v = v["items"][0]
    sn, st = v["snippet"], v["status"]
    desc = read_text(a.desc_file)
    tags = parse_tags(a.tags)
    check_meta(a.title, desc, tags)
    check_publish_at(a.publish_at, a.privacy)
    new_sn = {k: sn[k] for k in ("title", "description", "categoryId", "tags",
                                  "defaultLanguage", "defaultAudioLanguage") if k in sn}
    change = {}
    if a.title is not None:
        new_sn["title"] = change["title"] = a.title
    if desc is not None:
        new_sn["description"] = change["description"] = desc
    if tags is not None:
        new_sn["tags"] = change["tags"] = tags
    new_st = {k: st[k] for k in ("privacyStatus", "embeddable", "publicStatsViewable",
                                  "selfDeclaredMadeForKids", "license", "publishAt") if k in st}
    if a.privacy:
        new_st["privacyStatus"] = change["privacy"] = a.privacy
        if a.privacy != "private":
            new_st.pop("publishAt", None)
    if a.publish_at:
        new_st["privacyStatus"], new_st["publishAt"] = "private", a.publish_at
        change["publishAt"] = a.publish_at
    if not change and not a.thumb:
        sys.exit("Nothing to change.")
    summary = {"action": "UPDATE", "video": a.video_id, "current_title": sn["title"],
               "current_visibility": st["privacyStatus"], "changes": change, "thumbnail": a.thumb}
    if not confirm(a, summary):
        return
    if change:
        api.videos().update(part="snippet,status",
                            body={"id": a.video_id, "snippet": new_sn, "status": new_st}).execute()
        print("Video updated.")
    if a.thumb:
        set_thumb(api, a.video_id, a.thumb)


def cmd_visibility(a):
    a.title = a.desc_file = a.tags = a.publish_at = a.thumb = None
    cmd_update(a)


def cmd_delete(a):
    api = yt()
    r = api.videos().list(part="snippet,status,statistics", id=a.video_id).execute()
    if not r.get("items"):
        sys.exit(f"Video {a.video_id} not found.")
    v = r["items"][0]
    if v["snippet"]["channelId"] != my_channel(api, "id")["id"]:
        sys.exit(f"Video {a.video_id} is not on this channel.")
    summary = {"action": "DELETE VIDEO PERMANENTLY (cannot be undone)", "video": a.video_id,
               "title": v["snippet"]["title"], "visibility": v["status"]["privacyStatus"],
               "views": v.get("statistics", {}).get("viewCount")}
    if not confirm(a, summary):
        return
    api.videos().delete(id=a.video_id).execute()
    print("Video deleted.")


def cmd_bio(a):
    api = yt()
    ch = my_channel(api, "snippet,brandingSettings")
    bs = ch.get("brandingSettings", {})
    chan = dict(bs.get("channel", {}))
    desc = read_text(a.desc_file)
    if desc is not None:
        if len(desc) > 1000:
            sys.exit(f"Channel description is {len(desc)} chars (max 1000).")
        chan["description"] = desc
    if a.keywords is not None:
        chan["keywords"] = a.keywords
    summary = {"action": "CHANNEL BIO", "old_description": ch["snippet"].get("description", ""),
               "new_description": chan.get("description"), "keywords": chan.get("keywords")}
    if not confirm(a, summary):
        return
    body = {"id": ch["id"], "brandingSettings": {"channel": chan}}
    if "image" in bs:
        body["brandingSettings"]["image"] = bs["image"]
    api.channels().update(part="brandingSettings", body=body).execute()
    print("Channel bio updated.")


def cmd_banner(a):
    from googleapiclient.http import MediaFileUpload
    p = Path(a.image)
    if p.stat().st_size > 6 * 2**20:
        sys.exit("Banner must be under 6 MB.")
    if not confirm(a, {"action": "CHANNEL BANNER", "image": str(p)}):
        return
    api = yt()
    url = api.channelBanners().insert(media_body=MediaFileUpload(str(p))).execute()["url"]
    ch = my_channel(api, "brandingSettings")
    bs = ch.get("brandingSettings", {})
    body = {"id": ch["id"], "brandingSettings": {"channel": bs.get("channel", {}),
                                                 "image": {"bannerExternalUrl": url}}}
    api.channels().update(part="brandingSettings", body=body).execute()
    print("Banner updated.")


def cmd_playlist_create(a):
    body = {"snippet": {"title": a.title, "description": a.desc or "", "defaultLanguage": "en"},
            "status": {"privacyStatus": a.privacy}}
    if not confirm(a, {"action": "CREATE PLAYLIST", **body}):
        return
    r = yt().playlists().insert(part="snippet,status", body=body).execute()
    print(f"Playlist created: {r['id']}")


def cmd_playlist_add(a):
    if not confirm(a, {"action": "ADD TO PLAYLIST", "playlist": a.playlist_id, "video": a.video_id}):
        return
    yt().playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": a.playlist_id,
        "resourceId": {"kind": "youtube#video", "videoId": a.video_id}}}).execute()
    print("Added.")


def cmd_section_add(a):
    if len(a.playlist_id) > 1 or a.title:  # several playlists under one titled shelf
        if not a.title:
            sys.exit("--title is required for a shelf with several playlists")
        snippet = {"type": "multiplePlaylists", "title": a.title, "position": a.position}
    else:
        snippet = {"type": "singlePlaylist", "position": a.position}
    body = {"snippet": snippet, "contentDetails": {"playlists": a.playlist_id}}
    if not confirm(a, {"action": "ADD HOMEPAGE SECTION", **body}):
        return
    r = yt().channelSections().insert(part="snippet,contentDetails", body=body).execute()
    print(f"Homepage section added: {r['id']}")


def cmd_section_delete(a):
    if not confirm(a, {"action": "DELETE HOMEPAGE SECTION", "section": a.section_id}):
        return
    yt().channelSections().delete(id=a.section_id).execute()
    print("Section removed.")


def cmd_reply(a):
    if not confirm(a, {"action": "REPLY TO COMMENT", "comment": a.comment_id, "text": a.text}):
        return
    yt().comments().insert(part="snippet", body={"snippet": {
        "parentId": a.comment_id, "textOriginal": a.text}}).execute()
    print("Reply posted.")


# ---------------------------------------------------------------- CLI
def main():
    p = argparse.ArgumentParser(description="YouTube channel manager")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, write=False):
        sp = sub.add_parser(name)
        sp.set_defaults(fn=fn)
        if write:
            sp.add_argument("--yes", action="store_true", help="apply (otherwise preview only)")
        return sp

    add("auth", cmd_auth)
    add("channel", cmd_channel)
    add("list", cmd_list).add_argument("--n", type=int, default=50)
    add("show", cmd_show).add_argument("video_id")
    sp = add("stats", cmd_stats)
    sp.add_argument("--days", type=int, default=28)
    sp.add_argument("--n", type=int, default=20)
    sp.add_argument("--json")
    add("playlists", cmd_playlists)
    add("sections", cmd_sections)
    sp = add("comments", cmd_comments)
    sp.add_argument("video_id")
    sp.add_argument("--n", type=int, default=20)

    sp = add("upload", cmd_upload, write=True)
    sp.add_argument("file")
    sp.add_argument("--title", required=True)
    sp.add_argument("--desc-file")
    sp.add_argument("--tags")
    sp.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    sp.add_argument("--publish-at")
    sp.add_argument("--thumb")
    sp.add_argument("--playlist")
    sp.add_argument("--category", default="27", help="27 = Education")
    sp.add_argument("--lang", default="hi")

    sp = add("update", cmd_update, write=True)
    sp.add_argument("video_id")
    sp.add_argument("--title")
    sp.add_argument("--desc-file")
    sp.add_argument("--tags")
    sp.add_argument("--privacy", choices=["private", "unlisted", "public"])
    sp.add_argument("--publish-at")
    sp.add_argument("--thumb")

    sp = add("visibility", cmd_visibility, write=True)
    sp.add_argument("video_id")
    sp.add_argument("privacy", choices=["private", "unlisted", "public"])

    add("delete", cmd_delete, write=True).add_argument("video_id")
    sp = add("bio", cmd_bio, write=True)
    sp.add_argument("--desc-file")
    sp.add_argument("--keywords")

    add("banner", cmd_banner, write=True).add_argument("image")

    sp = add("playlist-create", cmd_playlist_create, write=True)
    sp.add_argument("title")
    sp.add_argument("--desc")
    sp.add_argument("--privacy", choices=["private", "unlisted", "public"], default="public")

    sp = add("playlist-add", cmd_playlist_add, write=True)
    sp.add_argument("playlist_id")
    sp.add_argument("video_id")

    sp = add("section-add", cmd_section_add, write=True)
    sp.add_argument("playlist_id", nargs="+")
    sp.add_argument("--title", help="shelf title (needed for several playlists)")
    sp.add_argument("--position", type=int, default=0)

    add("section-delete", cmd_section_delete, write=True).add_argument("section_id")

    sp = add("reply", cmd_reply, write=True)
    sp.add_argument("comment_id")
    sp.add_argument("text")

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
