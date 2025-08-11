# 📦 TeraBox Telegram Downloader Bot

A Telegram bot that converts **TeraBox share links** into **direct downloadable videos/files**, and uploads small files directly to Telegram.

## 🚀 Features
- Converts any **public TeraBox link** to a direct download link.
- Files ≤ 2GB are uploaded to Telegram.
- Powered by `aiogram` + `aiohttp`.
- One-click deploy to Railway.

## ⚙️ Local Setup
```bash
git clone https://github.com/YOUR-USERNAME/terabox-bot.git
cd terabox-bot
pip install -r requirements.txt
cp .env.example .env
# edit .env and add your BOT_TOKEN
python terabox_telegram_bot.py
