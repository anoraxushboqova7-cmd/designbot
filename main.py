import asyncio
import html
import logging
import os
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, ErrorEvent

import admin, config, db, user
from mw import Gate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")
_last_alert: dict[str, float] = {}


async def heartbeat():
    while True:
        with open(f"{config.DATA_DIR}/heartbeat", "w") as f:
            f.write(str(time.time()))
        await asyncio.sleep(30)


async def cleanup():
    """Vaqtinchalik fayllarni tozalaydi (tmp: 1 kun, eski fon rasmlari: 30 kun)."""
    while True:
        now = time.time()
        for folder, ttl in (("tmp", 86400), ("bg", 30 * 86400)):
            d = f"{config.DATA_DIR}/{folder}"
            for name in os.listdir(d):
                path = os.path.join(d, name)
                try:
                    if now - os.path.getmtime(path) > ttl:
                        os.remove(path)
                except OSError:
                    pass
        await asyncio.sleep(3600)


async def main():
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini tekshiring.")
    await db.init()
    bot = Bot(config.BOT_TOKEN, session=AiohttpSession(timeout=60),
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    gate = Gate()
    dp.message.outer_middleware(gate)
    dp.callback_query.outer_middleware(gate)
    dp.include_router(admin.router)
    dp.include_router(user.router)

    @dp.errors()
    async def on_error(event: ErrorEvent):
        exc = event.exception
        log.exception("Handler xatosi", exc_info=exc)
        key = type(exc).__name__
        if config.ADMIN_IDS and time.time() - _last_alert.get(key, 0) > 60:  # admin xabarlari spam bo'lmasin
            _last_alert[key] = time.time()
            for admin_id in config.ADMIN_IDS:
                try:
                    await bot.send_message(admin_id, f"⚠️ <b>{html.escape(key)}</b>: {html.escape(str(exc))[:3000]}")
                except Exception:
                    pass
        upd = event.update
        target = upd.message or (upd.callback_query.message if upd.callback_query else None)
        if target:
            try:
                await target.answer("⚠️ Xatolik / Ошибка. /start")
            except Exception:
                pass
        return True

    tasks = [asyncio.create_task(heartbeat()), asyncio.create_task(cleanup())]
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Boshlash / Начать"),
            BotCommand(command="help", description="Yordam / Помощь"),
            BotCommand(command="lang", description="Til / Язык"),
            BotCommand(command="cancel", description="Bekor qilish / Отмена"),
        ])
    except Exception:
        log.warning("Buyruqlarni o'rnatib bo'lmadi")

    try:
        while True:  # tarmoq uzilsa ham bot o'zi qayta ulanadi
            try:
                await bot.delete_webhook(drop_pending_updates=False)
                await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
                break  # to'xtatish signali (docker stop): normal chiqish
            except Exception:
                log.exception("Polling yiqildi, 5 soniyadan so'ng qayta ulanadi")
                await asyncio.sleep(5)
    finally:
        for t in tasks:
            t.cancel()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
