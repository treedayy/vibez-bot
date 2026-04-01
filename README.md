# Vibez Bot

A Discord music bot that plays songs from your Spotify playlist, your currently playing Spotify track, or any song you search for. Audio is streamed from YouTube into your voice channel.

## What It Does

- `/shuffle` — shuffles and plays your entire Spotify playlist
- `/play <song>` — instantly plays a song (interrupts current)
- `/add <song>` — adds a song to the top of the queue (plays next)
- `/spotify` — plays whatever you're currently listening to on Spotify
- `/playlist` — plays your default playlist (shuffled)
- Full queue system with skip, pause, resume, volume, loop

## Prerequisites

- Python 3.10+
- FFmpeg
- Spotify Premium account (required by Spotify's API)
- Node.js or Deno (needed by yt-dlp for YouTube extraction)

### Install FFmpeg

**Windows:** Download from https://www.gyan.dev/ffmpeg/builds/ (get the essentials build), extract to `C:\ffmpeg`, and add the `bin` folder to your PATH.

**macOS:** `brew install ffmpeg`

**Ubuntu/Debian:** `sudo apt update && sudo apt install ffmpeg`

## Setup

### 1. Create a Discord Bot

1. Go to https://discord.com/developers/applications
2. Click "New Application"
3. Go to **Bot** tab, click "Reset Token", copy the token
4. Enable **Message Content Intent** under Privileged Gateway Intents
5. Go to **OAuth2 > URL Generator**
   - Scopes: `bot` and `applications.commands`
   - Bot Permissions: Connect, Speak, Send Messages, Embed Links, Read Message History
6. Copy the URL, open it in your browser, and invite the bot to your server

### 2. Create a Spotify Developer App

1. Go to https://developer.spotify.com/dashboard
2. Click "Create App"
3. Set Redirect URI to `http://127.0.0.1:8888/callback`
4. Copy your **Client ID** and **Client Secret** from Settings

Note: Spotify requires a Premium account for Developer Mode apps.

### 3. Install and Configure

```bash
cd vibez-bot

python -m venv venv
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
```

Edit `.env` with your tokens:

```
DISCORD_TOKEN=your_discord_bot_token
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
```

### 4. Set Up Your Playlist

The bot reads songs from `playlist.txt` — one song per line in `Song - Artist` format.

If you have a list of Spotify track URLs, use the converter script to resolve them into song names:

```bash
pip install beautifulsoup4 requests
python convert_playlist.py
copy playlist_resolved.txt playlist.txt
```

You can edit `playlist.txt` anytime to add or remove songs.

### 5. First Run (Spotify Auth)

```bash
python bot.py
```

A browser window will open for Spotify authorization. Log in and authorize the app. This is a one-time setup — the token is cached in `.spotify_cache`.

### 6. Use It

Join a voice channel and use slash commands:

| Command | What it does |
|---------|-------------|
| `/shuffle` | Shuffle play your playlist |
| `/playlist [link]` | Play a Spotify playlist (shuffled) |
| `/spotify` | Play your current Spotify track |
| `/play <song>` | Instantly play a song (interrupts current) |
| `/add <song>` | Add a song to the top of the queue |
| `/queue` | Show the current queue |
| `/skip` | Skip to the next song |
| `/pause` | Pause playback |
| `/resume` | Resume playback |
| `/stop` | Stop and clear queue |
| `/volume <0-100>` | Set volume |
| `/loop` | Toggle loop on current song |
| `/clear` | Clear queue (keeps current song) |
| `/help` | Show all commands |

## Deploying to a VPS (24/7)

To keep the bot running all the time, deploy to a VPS like Hetzner (~$3.29/mo):

1. Create an Ubuntu 24.04 server
2. SSH in and run `setup-vps.sh`
3. Copy your bot files, `.env`, `.spotify_cache`, and `playlist.txt` to the server
4. Install the systemd service:

```bash
sudo cp vibez-bot.service /etc/systemd/system/
sudo systemctl enable vibez-bot
sudo systemctl start vibez-bot
```

Useful commands:

- `sudo systemctl status vibez-bot` — check status
- `sudo journalctl -u vibez-bot -f` — watch logs
- `sudo systemctl restart vibez-bot` — restart

## Files

- `bot.py` — the bot
- `playlist.txt` — your song list (Song - Artist, one per line)
- `convert_playlist.py` — converts Spotify URLs to song names
- `.env` — your tokens (never share this)
- `.spotify_cache` — Spotify auth token (auto-generated)
- `setup-vps.sh` — VPS setup script
- `vibez-bot.service` — systemd service for auto-start

## Troubleshooting

- **"Nothing is currently playing on Spotify"** — Make sure you're actively playing (not paused) on any Spotify device.
- **Bot joins but no audio** — Make sure FFmpeg is installed and in your PATH. Restart your terminal after adding it.
- **Spotify auth error** — Delete `.spotify_cache` and restart the bot to re-auth.
- **Slash commands not showing** — Wait a few minutes after first boot. If still missing, re-invite the bot with `applications.commands` scope.
- **"ffmpeg was not found"** — Your terminal doesn't have FFmpeg in PATH. Re-add it or restart your terminal.
- **Playlist not loading** — Make sure `playlist.txt` is in the same folder as `bot.py` and has song names (not Spotify URLs).