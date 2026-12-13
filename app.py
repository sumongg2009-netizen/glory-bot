import asyncio
import os
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT_DIR, os.path.join(ROOT_DIR, "src"), os.path.join(ROOT_DIR, "src", "proto")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.server import create_web_app, main
from telegram_bot import start_telegram_bot

if __name__ == "__main__":
    try:
        # টেলিগ্রাম বট চালু করার জন্য এই লাইনগুলো যোগ করা হলো
        import src.server as server_module
        start_telegram_bot(server_module)
        
        # মূল সার্ভার চালু করা
        asyncio.run(main())
    except KeyboardInterrupt:
        pass