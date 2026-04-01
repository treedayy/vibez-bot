"""
Convert Spotify track URLs to "Song Name - Artist" using Spotify's public oEmbed API.
No authentication needed.
"""

import requests
import time
import re

INPUT_FILE = "playlist.txt"
OUTPUT_FILE = "playlist_resolved.txt"


def get_track_info(url: str) -> str | None:
    """Get 'Song - Artist' from Spotify's oEmbed endpoint and page title."""
    # Try oEmbed first
    oembed_url = f"https://open.spotify.com/oembed?url={url}"
    try:
        r = requests.get(oembed_url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            # oEmbed "title" is the song name
            # oEmbed "description" or the HTML may contain the artist
            title = data.get("title", "")
            # The embedded HTML sometimes has artist info
            html = data.get("html", "")
            # Try to get artist from the iframe title attribute
            # Format is often "Song by Artist"
            if title:
                # Fall through to page scrape for artist
                pass
    except Exception:
        pass

    # Scrape the regular track page for "Song - Artist" from <title> tag
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            start = r.text.find("<title>")
            end = r.text.find("</title>")
            if start != -1 and end != -1:
                raw_title = r.text[start + 7:end].strip()
                # Format: "Song - song and lyrics by Artist | Spotify"
                # or: "Song - song by Artist | Spotify"
                raw_title = raw_title.replace(" | Spotify", "")
                
                # Try to extract "Song - Artist" from various formats
                # Pattern: "Song - song and lyrics by Artist"
                match = re.match(r"(.+?) - song and lyrics by (.+)", raw_title)
                if match:
                    return f"{match.group(1).strip()} - {match.group(2).strip()}"
                
                # Pattern: "Song - song by Artist"
                match = re.match(r"(.+?) - song by (.+)", raw_title)
                if match:
                    return f"{match.group(1).strip()} - {match.group(2).strip()}"

                # Pattern: "Song · Artist"
                if " · " in raw_title:
                    parts = raw_title.split(" · ")
                    return f"{parts[0].strip()} - {parts[1].strip()}"
                
                # Just return whatever we got
                if raw_title and raw_title != "Spotify":
                    return raw_title
    except Exception as e:
        print(f"  Error: {e}")

    return None


def main():
    with open(INPUT_FILE, "r") as f:
        lines = [line.strip() for line in f if line.strip()]

    print(f"Found {len(lines)} tracks. Resolving names...\n")
    resolved = []
    failed = 0

    for i, line in enumerate(lines):
        if "open.spotify.com/track/" not in line:
            resolved.append(line)
            print(f"  [{i+1}/{len(lines)}] (already resolved) {line}")
            continue

        name = get_track_info(line)
        if name:
            resolved.append(name)
            print(f"  [{i+1}/{len(lines)}] {name}")
        else:
            failed += 1
            resolved.append(line)
            print(f"  [{i+1}/{len(lines)}] FAILED: {line}")

        time.sleep(0.3)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for name in resolved:
            f.write(name + "\n")

    print(f"\nDone! Resolved {len(resolved) - failed}/{len(lines)} tracks.")
    print(f"Saved to {OUTPUT_FILE}")
    if failed:
        print(f"{failed} tracks failed - their URLs were kept as fallback.")
    print(f"\nNext step: rename {OUTPUT_FILE} to playlist.txt and restart the bot.")


if __name__ == "__main__":
    main()