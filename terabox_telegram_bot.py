import os
import re
import asyncio
import logging
import tempfile
from dotenv import load_dotenv

import aiohttp
import aiofiles
from aiogram import Bot, Dispatcher, executor, types

load_dotenv()

BOT_TOKEN = os.getenv("8070492601:AAEOsVXTGtyH-YbkgjBD-RZqIp9IJmrcs4g")
if not BOT_TOKEN:
    raise SystemExit("Missing BOT_TOKEN environment variable")

TELEGRAM_UPLOAD_LIMIT = int(os.getenv("TELEGRAM_UPLOAD_LIMIT", 2 * 1024 * 1024 * 1024))  # 2GB

SHARE_LIST_URL = "https://www.terabox.com/share/list"
FILEMETAS_URL = "https://d.teraboxapp.com/rest/2.0/xpan/multimedia"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot)

SHORT_URL_RE = re.compile(r"(?:terabox\\.com/s/|teraboxapp\\.com/share/)([A-Za-z0-9_-]+)")
FULL_LINK_RE = re.compile(r"https?://[^\"]+")

async def fetch_share_list(session: aiohttp.ClientSession, shorturl: str):
    params = {
        "app_id": "250528",
        "shorturl": shorturl,
        "root": "1",
    }
    async with session.get(SHARE_LIST_URL, params=params) as resp:
        resp.raise_for_status()
        return await resp.json()

async def fetch_dlink(session: aiohttp.ClientSession, fsid: int):
    params = {
        "method": "filemetas",
        "fsids": f"[{fsid}]",
        "dlink": "1",
        "app_id": "250528",
    }
    async with session.get(FILEMETAS_URL, params=params) as resp:
        resp.raise_for_status()
        return await resp.json()

async def download_to_temp(session: aiohttp.ClientSession, url: str, chunk_size: int = 1 << 20):
    tmp = tempfile.NamedTemporaryFile(delete=False)
    path = tmp.name
    tmp.close()
    size = 0
    async with session.get(url) as r:
        r.raise_for_status()
        async with aiofiles.open(path, 'wb') as f:
            async for chunk in r.content.iter_chunked(chunk_size):
                await f.write(chunk)
                size += len(chunk)
    return path, size

@dp.message_handler(commands=["start", "help"])
async def cmd_start(message: types.Message):
    await message.reply("Send a public TeraBox share link and I'll convert it to a downloadable link or upload the file if it's within Telegram limits.")

@dp.message_handler()
async def handle_message(message: types.Message):
    text = message.text or ''
    m = SHORT_URL_RE.search(text)
    if not m:
        possible = re.findall(FULL_LINK_RE, text)
        found = None
        for p in possible:
            mm = SHORT_URL_RE.search(p)
            if mm:
                found = mm.group(1)
                break
        if not found:
            await message.reply("Please send a valid TeraBox share link (e.g. https://terabox.com/s/XXXX)")
            return
        shortid = found
    else:
        shortid = m.group(1)

    await message.chat.do('typing')

    async with aiohttp.ClientSession() as session:
        try:
            share_json = await fetch_share_list(session, shortid)
            if share_json.get('errno') != 0:
                await message.reply("Failed to fetch share info from TeraBox.")
                logger.error("share_list errno != 0: %s", share_json)
                return

            file_list = share_json.get('list') or []
            if not file_list:
                await message.reply("No files found in that share link.")
                return

            item = file_list[0]
            fs_id = item.get('fs_id')
            filename = item.get('server_filename') or 'file'
            size = int(item.get('size', 0))

            filemeta = await fetch_dlink(session, fs_id)
            if filemeta.get('errno') != 0:
                await message.reply("Failed to get direct download link.")
                logger.error("filemetas errno != 0: %s", filemeta)
                return

            dlist = filemeta.get('list') or []
            if not dlist:
                await message.reply("No download link returned by TeraBox.")
                return

            dlink = dlist[0].get('dlink')
            if not dlink:
                await message.reply("Direct download link not available.")
                return

            if size > TELEGRAM_UPLOAD_LIMIT or size == 0:
                await message.reply(f"File is too large to upload to Telegram (size: {size} bytes). Here is the direct link:\n{dlink}")
                return

            await message.reply(f"Downloading {filename} ({size} bytes) and uploading to Telegram — please wait...")
            tmp_path, downloaded = await download_to_temp(session, dlink)

            if downloaded != size and size != 0:
                logger.warning("Reported size != downloaded size (%s != %s)", size, downloaded)

            await message.reply_document(open(tmp_path, 'rb'), caption=filename)

        except aiohttp.ClientResponseError as e:
            logger.exception("HTTP error")
            await message.reply(f"HTTP error while processing link: {e}")
        except Exception as e:
            logger.exception("Unexpected error")
            await message.reply(f"Unexpected error: {e}")
        finally:
            try:
                if 'tmp_path' in locals() and os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

if __name__ == '__main__':
    executor.start_polling(dp, skip_updates=True)
