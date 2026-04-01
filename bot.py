"""
Vibez Bot — Spotify + YouTube Discord Music Bot
Slash commands only.
"""

import asyncio
import os
import logging
import random

import discord
from discord import app_commands
import spotipy
from spotipy.oauth2 import SpotifyOAuth
import yt_dlp

from dotenv import load_dotenv

load_dotenv()

# ── Logging ──────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("vibez-bot")

# ── Config ───────────────────────────────────────────────────────────
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")
DEFAULT_PLAYLIST_ID = os.getenv("DEFAULT_PLAYLIST_ID", "7HrsIv2BR2y5Fv8a22mMUj")

if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN not set in .env file")
if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
    raise ValueError("SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set in .env file")

# ── Spotify Auth ─────────────────────────────────────────────────────
sp_oauth = SpotifyOAuth(
    client_id=SPOTIFY_CLIENT_ID,
    client_secret=SPOTIFY_CLIENT_SECRET,
    redirect_uri=SPOTIFY_REDIRECT_URI,
    scope="user-read-currently-playing user-read-playback-state playlist-read-private playlist-read-collaborative",
    cache_path=".spotify_cache",
)
sp = spotipy.Spotify(auth_manager=sp_oauth)

# ── YT-DLP config ───────────────────────────────────────────────────
YDL_OPTIONS = {
    "format": "bestaudio[acodec=opus]/bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "extract_flat": False,
}

FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -probesize 200000 -analyzeduration 200000",
    "options": "-vn -bufsize 64k -ar 48000 -ac 2",
}


# ── Song Queue ───────────────────────────────────────────────────────
class SongQueue:
    def __init__(self):
        self.queue: list[dict] = []
        self.current: dict | None = None
        self.loop = False
        self._skipping = False

    def add(self, song: dict):
        self.queue.append(song)

    def add_top(self, song: dict):
        self.queue.insert(0, song)

    def next(self) -> dict | None:
        if self.loop and self.current:
            return self.current
        if self.queue:
            self.current = self.queue.pop(0)
            return self.current
        self.current = None
        return None

    def clear(self):
        self.queue.clear()
        self.current = None

    def is_empty(self) -> bool:
        return len(self.queue) == 0


# ── Helpers ──────────────────────────────────────────────────────────
def search_youtube(query: str) -> dict | None:
    with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
        try:
            info = ydl.extract_info(f"ytsearch5:{query} official audio", download=False)
            if info and "entries" in info and info["entries"]:
                entries = info["entries"]
                skip_words = ["live", "remix", "cover", "karaoke", "instrumental", "concert", "performance"]
                prefer_words = ["official", "audio", "lyric"]

                best = None
                best_score = -1
                for entry in entries:
                    if not entry:
                        continue
                    title_lower = entry.get("title", "").lower()
                    if any(w in title_lower for w in skip_words):
                        score = -1
                    else:
                        score = sum(1 for w in prefer_words if w in title_lower)
                    if score > best_score:
                        best_score = score
                        best = entry

                if best is None:
                    best = entries[0]

                return {
                    "title": best.get("title", "Unknown"),
                    "url": best["url"],
                    "webpage_url": best.get("webpage_url", ""),
                    "duration": best.get("duration", 0),
                    "search_query": query,
                }
        except Exception as e:
            log.error(f"YouTube search error: {e}")
    return None


def get_fresh_url(song: dict) -> str | None:
    with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
        try:
            target = song.get("webpage_url") or f"ytsearch:{song.get('search_query', song['title'])}"
            info = ydl.extract_info(target, download=False)
            if "entries" in info:
                info = info["entries"][0]
            return info.get("url")
        except Exception as e:
            log.error(f"Error refreshing URL: {e}")
    return None


def get_current_spotify_track() -> dict | None:
    try:
        result = sp.current_playback()
        if result and result.get("is_playing") and result.get("item"):
            track = result["item"]
            artists = ", ".join(a["name"] for a in track["artists"])
            return {
                "name": track["name"],
                "artists": artists,
                "album": track["album"]["name"],
                "cover": track["album"]["images"][0]["url"] if track["album"]["images"] else None,
                "spotify_url": track["external_urls"].get("spotify", ""),
                "search_query": f"{track['name']} {artists}",
            }
    except Exception as e:
        log.error(f"Spotify API error: {e}")
    return None


def format_duration(seconds: int) -> str:
    mins, secs = divmod(seconds, 60)
    return f"{mins}:{secs:02d}"


def extract_playlist_id(url_or_id: str) -> str:
    """Extract playlist ID from a Spotify URL or return as-is if already an ID."""
    if "playlist/" in url_or_id:
        # Handle URLs like https://open.spotify.com/playlist/ABC123?si=xyz
        part = url_or_id.split("playlist/")[1]
        return part.split("?")[0].split("&")[0]
    return url_or_id.strip()


def get_playlist_tracks(playlist_id: str) -> list[dict]:
    """Fetch all tracks from a Spotify playlist."""
    # API is restricted, so this is a no-op now
    return []


def load_playlist_from_file(filepath: str = "playlist.txt") -> list[dict]:
    """Load playlist from a text file. Supports 'Song - Artist' lines or Spotify URLs."""
    if not os.path.exists(filepath):
        log.error(f"Playlist file not found: {filepath}")
        return []

    with open(filepath, "r") as f:
        lines = [line.strip() for line in f if line.strip()]

    tracks = []
    spotify_urls = []
    for line in lines:
        if "open.spotify.com/track/" in line:
            spotify_urls.append(line)
        else:
            # Already a song name like "Song Name - Artist"
            tracks.append({"search_query": line, "name": line, "artists": ""})

    # For Spotify URLs, resolve names one at a time using sp.track()
    # Fall back: just use the URL as a yt-dlp query
    for url in spotify_urls:
        track_id = url.split("track/")[1].split("?")[0]
        try:
            track = sp.track(track_id)
            if track and track.get("name"):
                artists = ", ".join(a["name"] for a in track.get("artists", []))
                tracks.append({
                    "name": track["name"],
                    "artists": artists,
                    "search_query": f"{track['name']} {artists}",
                })
                continue
        except Exception:
            pass
        # If API fails, store the URL itself — yt-dlp can handle Spotify URLs
        tracks.append({
            "name": f"Track {track_id[:8]}",
            "artists": "",
            "search_query": url,
        })

    log.info(f"Loaded {len(tracks)} tracks from {filepath}")
    return tracks


# ── Bot Setup ────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.voice_states = True

client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)
queues: dict[int, SongQueue] = {}


def get_queue(guild_id: int) -> SongQueue:
    if guild_id not in queues:
        queues[guild_id] = SongQueue()
    return queues[guild_id]


# ── Shared Logic ─────────────────────────────────────────────────────

async def _ensure_voice(user: discord.Member, guild: discord.Guild) -> discord.VoiceClient | None:
    if not user.voice or not user.voice.channel:
        return None
    channel = user.voice.channel
    voice_client = guild.voice_client
    if voice_client and voice_client.is_connected():
        if voice_client.channel != channel:
            await voice_client.move_to(channel)
        return voice_client
    else:
        return await channel.connect()


async def play_next(guild: discord.Guild):
    voice_client = guild.voice_client
    if not voice_client or not voice_client.is_connected():
        return

    queue = get_queue(guild.id)
    song = queue.next()

    if song is None:
        await asyncio.sleep(1)
        if voice_client.is_connected() and not voice_client.is_playing():
            await voice_client.disconnect()
        return

    fresh_url = await asyncio.to_thread(get_fresh_url, song)
    if not fresh_url:
        log.error(f"Could not get fresh URL for: {song['title']}")
        asyncio.run_coroutine_threadsafe(play_next(guild), client.loop)
        return

    source = discord.FFmpegPCMAudio(fresh_url, **FFMPEG_OPTIONS)
    source = discord.PCMVolumeTransformer(source, volume=0.5)

    def after_play(error):
        if error:
            log.error(f"Playback error: {error}")
        asyncio.run_coroutine_threadsafe(play_next(guild), client.loop)

    voice_client.play(source, after=after_play)
    log.info(f"Now playing: {song['title']}")


async def _play_song(result: dict, guild: discord.Guild, voice_client: discord.VoiceClient, force_play: bool = False) -> str:
    queue = get_queue(guild.id)

    if voice_client.is_playing() and not force_play:
        queue.add_top(result)
        return f"Added to top of queue: **{result['title']}** ({format_duration(result['duration'])})"
    else:
        if voice_client.is_playing() or voice_client.is_paused():
            # Set a flag so the after_play callback knows not to call play_next
            queue._skipping = True
            voice_client.stop()
            # Wait for the stop to fully process
            await asyncio.sleep(0.5)
            queue._skipping = False

        queue.current = result
        source = discord.FFmpegPCMAudio(result["url"], **FFMPEG_OPTIONS)
        source = discord.PCMVolumeTransformer(source, volume=0.5)

        def after_play(error):
            if error:
                log.error(f"Playback error: {error}")
            if not getattr(queue, '_skipping', False):
                asyncio.run_coroutine_threadsafe(play_next(guild), client.loop)

        voice_client.play(source, after=after_play)
        return f"🎵 Playing: **{result['title']}** ({format_duration(result['duration'])})"


# ── Bot Events ───────────────────────────────────────────────────────
@client.event
async def on_ready():
    log.info(f"Logged in as {client.user} (ID: {client.user.id})")
    try:
        synced = await tree.sync()
        log.info(f"Synced {len(synced)} slash commands")
    except Exception as e:
        log.error(f"Failed to sync commands: {e}")


# ══════════════════════════════════════════════════════════════════════
# SLASH COMMANDS
# ══════════════════════════════════════════════════════════════════════

@tree.command(name="spotify", description="Play what you're listening to on Spotify")
async def slash_spotify(interaction: discord.Interaction):
    vc = await _ensure_voice(interaction.user, interaction.guild)
    if not vc:
        await interaction.response.send_message("You need to be in a voice channel first!", ephemeral=True)
        return

    await interaction.response.send_message("🔍 Checking your Spotify...")
    track = get_current_spotify_track()
    if not track:
        await interaction.edit_original_response(content="Nothing is currently playing on Spotify, or I can't access your playback.")
        return

    embed = discord.Embed(
        title="Now Playing from Spotify",
        description=f"**{track['name']}**\nby {track['artists']}",
        color=discord.Color.green(),
    )
    embed.set_footer(text=f"Album: {track['album']}")
    if track["cover"]:
        embed.set_thumbnail(url=track["cover"])
    await interaction.edit_original_response(content=None, embed=embed)

    result = await asyncio.to_thread(search_youtube, track["search_query"])
    if not result:
        await interaction.followup.send("Couldn't find that song on YouTube.")
        return

    msg = await _play_song(result, interaction.guild, vc, force_play=True)
    await interaction.followup.send(msg)


@tree.command(name="play", description="Instantly play a song (interrupts current)")
@app_commands.describe(query="Song name or search query")
async def slash_play(interaction: discord.Interaction, query: str):
    vc = await _ensure_voice(interaction.user, interaction.guild)
    if not vc:
        await interaction.response.send_message("You need to be in a voice channel first!", ephemeral=True)
        return

    await interaction.response.send_message(f"🔍 Searching: *{query}*...")
    result = await asyncio.to_thread(search_youtube, query)
    if not result:
        await interaction.edit_original_response(content="No results found. Try a different search.")
        return

    msg = await _play_song(result, interaction.guild, vc, force_play=True)
    await interaction.edit_original_response(content=msg)


@tree.command(name="add", description="Add a song to the queue")
@app_commands.describe(query="Song name or search query")
async def slash_add(interaction: discord.Interaction, query: str):
    vc = await _ensure_voice(interaction.user, interaction.guild)
    if not vc:
        await interaction.response.send_message("You need to be in a voice channel first!", ephemeral=True)
        return

    await interaction.response.send_message(f"🔍 Searching: *{query}*...")
    result = await asyncio.to_thread(search_youtube, query)
    if not result:
        await interaction.edit_original_response(content="No results found. Try a different search.")
        return

    msg = await _play_song(result, interaction.guild, vc, force_play=False)
    await interaction.edit_original_response(content=msg)


@tree.command(name="queue", description="Show the current song queue")
async def slash_queue(interaction: discord.Interaction):
    queue = get_queue(interaction.guild.id)
    if not queue.current and queue.is_empty():
        await interaction.response.send_message("Queue is empty. Use `/play` or `/add` to get started.", ephemeral=True)
        return

    embed = discord.Embed(title="Song Queue", color=discord.Color.blue())
    if queue.current:
        embed.add_field(name="Now Playing", value=f"**{queue.current['title']}**", inline=False)
    if queue.queue:
        upcoming = ""
        for i, song in enumerate(queue.queue[:10], 1):
            upcoming += f"`{i}.` {song['title']} ({format_duration(song['duration'])})\n"
        if len(queue.queue) > 10:
            upcoming += f"\n... and {len(queue.queue) - 10} more"
        embed.add_field(name="Up Next", value=upcoming, inline=False)
    else:
        embed.add_field(name="Up Next", value="Nothing in queue", inline=False)

    await interaction.response.send_message(embed=embed)


@tree.command(name="skip", description="Skip the current song")
async def slash_skip(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.stop()
        await interaction.response.send_message("⏭ Skipped!")
    else:
        await interaction.response.send_message("Nothing is playing right now.", ephemeral=True)


@tree.command(name="stop", description="Stop playback and clear the queue")
async def slash_stop(interaction: discord.Interaction):
    get_queue(interaction.guild.id).clear()
    vc = interaction.guild.voice_client
    if vc:
        vc.stop()
        await vc.disconnect()
    await interaction.response.send_message("⏹ Stopped and cleared the queue.")


@tree.command(name="pause", description="Pause the current song")
async def slash_pause(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await interaction.response.send_message("⏸ Paused.")
    else:
        await interaction.response.send_message("Nothing is playing.", ephemeral=True)


@tree.command(name="resume", description="Resume the paused song")
async def slash_resume(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await interaction.response.send_message("▶ Resumed.")
    else:
        await interaction.response.send_message("Nothing is paused.", ephemeral=True)


@tree.command(name="volume", description="Set playback volume")
@app_commands.describe(level="Volume level from 0 to 100")
async def slash_volume(interaction: discord.Interaction, level: app_commands.Range[int, 0, 100]):
    vc = interaction.guild.voice_client
    if not vc or not vc.source:
        await interaction.response.send_message("Nothing is playing.", ephemeral=True)
        return
    vc.source.volume = level / 100
    await interaction.response.send_message(f"🔊 Volume set to {level}%")


@tree.command(name="loop", description="Toggle looping the current song")
async def slash_loop(interaction: discord.Interaction):
    queue = get_queue(interaction.guild.id)
    queue.loop = not queue.loop
    await interaction.response.send_message(f"🔁 Loop {'enabled' if queue.loop else 'disabled'}.")


@tree.command(name="clear", description="Clear the queue but keep the current song")
async def slash_clear(interaction: discord.Interaction):
    get_queue(interaction.guild.id).queue.clear()
    await interaction.response.send_message("🗑 Queue cleared.")


@tree.command(name="shuffle", description="Shuffle play your default Spotify playlist")
async def slash_shuffle(interaction: discord.Interaction):
    vc = await _ensure_voice(interaction.user, interaction.guild)
    if not vc:
        await interaction.response.send_message("You need to be in a voice channel first!", ephemeral=True)
        return

    await interaction.response.send_message("🔀 Loading your playlist and shuffling...")

    tracks = await asyncio.to_thread(load_playlist_from_file, "playlist.txt")
    if not tracks:
        await interaction.edit_original_response(content="Couldn't load the playlist. Make sure `playlist.txt` exists in the bot folder.")
        return

    random.shuffle(tracks)
    queue = get_queue(interaction.guild.id)

    # Search YouTube for the first track and play it
    first_track = tracks[0]
    result = await asyncio.to_thread(search_youtube, first_track["search_query"])
    if not result:
        await interaction.edit_original_response(content=f"Couldn't find: {first_track['name']}")
        return

    # Queue the rest (just store the search queries, they'll be resolved when played)
    for track in tracks[1:]:
        queue.add({
            "title": f"{track['name']} - {track['artists']}",
            "url": "",
            "webpage_url": "",
            "duration": 0,
            "search_query": track["search_query"],
        })

    msg = await _play_song(result, interaction.guild, vc, force_play=True)
    await interaction.edit_original_response(
        content=f"🔀 Shuffled **{len(tracks)} songs** from your playlist!\n{msg}"
    )


@tree.command(name="playlist", description="Play a Spotify playlist (shuffled)")
@app_commands.describe(url="Spotify playlist link or ID (leave empty for your default playlist)")
async def slash_playlist(interaction: discord.Interaction, url: str = None):
    vc = await _ensure_voice(interaction.user, interaction.guild)
    if not vc:
        await interaction.response.send_message("You need to be in a voice channel first!", ephemeral=True)
        return

    await interaction.response.send_message("🔀 Loading playlist...")

    # Use file-based loading since Spotify API restricts playlist access
    tracks = await asyncio.to_thread(load_playlist_from_file, "playlist.txt")
    if not tracks:
        await interaction.edit_original_response(content="Couldn't load the playlist. Make sure `playlist.txt` exists in the bot folder.")
        return

    random.shuffle(tracks)
    queue = get_queue(interaction.guild.id)

    # Search YouTube for the first track and play it
    first_track = tracks[0]
    result = await asyncio.to_thread(search_youtube, first_track["search_query"])
    if not result:
        await interaction.edit_original_response(content=f"Couldn't find: {first_track['name']}")
        return

    # Queue the rest
    for track in tracks[1:]:
        queue.add({
            "title": f"{track['name']} - {track['artists']}",
            "url": "",
            "webpage_url": "",
            "duration": 0,
            "search_query": track["search_query"],
        })

    msg = await _play_song(result, interaction.guild, vc, force_play=True)
    await interaction.edit_original_response(
        content=f"🔀 Shuffled **{len(tracks)} songs** from playlist!\n{msg}"
    )


@tree.command(name="help", description="Show all available commands")
async def slash_help(interaction: discord.Interaction):
    embed = discord.Embed(title="Vibez Bot Commands", color=discord.Color.green())
    cmds = [
        ("`/spotify`", "Play what you're listening to on Spotify"),
        ("`/play <song>`", "Instantly play a song (interrupts current)"),
        ("`/add <song>`", "Add a song to the queue"),
        ("`/shuffle`", "Shuffle play your default playlist"),
        ("`/playlist [link]`", "Shuffle play any Spotify playlist"),
        ("`/queue`", "Show the current queue"),
        ("`/skip`", "Skip to the next song"),
        ("`/pause`", "Pause playback"),
        ("`/resume`", "Resume playback"),
        ("`/stop`", "Stop and clear queue"),
        ("`/volume <0-100>`", "Set volume"),
        ("`/loop`", "Toggle loop on current song"),
        ("`/clear`", "Clear queue (keeps current song)"),
    ]
    for name, desc in cmds:
        embed.add_field(name=name, value=desc, inline=False)
    await interaction.response.send_message(embed=embed)


# ── Run ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    client.run(DISCORD_TOKEN)