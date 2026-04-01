#!/bin/bash
set -e

echo "=== Updating system ==="
sudo apt update && sudo apt upgrade -y

echo "=== Installing dependencies ==="
sudo apt install -y python3 python3-pip python3-venv ffmpeg nodejs npm git

echo "=== Creating bot directory ==="
mkdir -p ~/vibez-bot
cd ~/vibez-bot

echo "=== Setting up Python environment ==="
python3 -m venv venv
source venv/bin/activate
pip install discord.py[voice] spotipy yt-dlp python-dotenv PyNaCl

echo ""
echo "========================================="
echo "  Dependencies installed!"
echo "========================================="