# YouTube API setup (one time, ~10 minutes)

Lets Claude upload videos, change visibility, edit titles/descriptions/thumbnails, update the channel bio
and banner, manage playlists and homepage sections, and read analytics, through `youtube.py`.

1. Open https://console.cloud.google.com/ with the Google account that owns the channel.
   Create a project, e.g. "YouTube Manager".
2. **APIs & Services → Library**: enable **YouTube Data API v3** and **YouTube Analytics API**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform):
   - User type **External**, app name "YouTube Manager", your email as support + developer contact.
   - **Audience → Test users**: add your own Google account.
   - Then **Publish app** ("In production"). Otherwise the sign-in expires every 7 days.
     Unverified is fine for personal use: at sign-in click *Advanced → Go to YouTube Manager (unsafe)*.
4. **Clients → Create client → Desktop app**. Download the JSON and save it as
   `secrets/client_secret.json` in this folder (the `secrets/` folder is never pushed to GitHub).
5. Sign in once:
   ```
   .\.venv\Scripts\python youtube.py auth
   ```

**Uploads stay Private until Google audits the app.** Videos uploaded by an unaudited API project are locked
to Private. Fix: submit the free *YouTube API Services audit* form
(https://support.google.com/youtube/contact/yt_api_form). Until it is approved, upload as private and switch
to Public in Studio (title, description, thumbnail, playlists etc. all still work through the API).

**Not possible through the API** (Studio only): channel name, handle, profile picture, channel trailer /
featured video, monetisation.

Safety: every command that changes the channel only previews unless run with `--yes`. Claude shows the
preview and asks the creator before applying it.
