import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import config, db

log = logging.getLogger(__name__)
router = Router()
router.message.filter(F.from_user.id.in_(config.ADMIN_IDS))
_tasks: set[asyncio.Task] = set()

HELP = (
    "<b>Admin buyruqlar</b>\n"
    "/stats — statistika\n"
    "/broadcast matn — hammaga xabar (yoki xabarga <i>reply</i> qilib /broadcast)\n"
    "/ban ID — bloklash\n/unban ID — blokdan chiqarish"
)


@router.message(Command("admin"))
async def admin_help(m: Message):
    await m.answer(HELP)


@router.message(Command("stats"))
async def stats(m: Message):
    s = await db.stats()
    await m.answer(
        "📊 <b>Statistika</b>\n"
        f"👥 Foydalanuvchilar: <b>{s['users']}</b> (bugun yangi: {s['new_today']})\n"
        f"🔥 Bugun faol: <b>{s['active_today']}</b>\n"
        f"🖼 Bugungi preview: {s['previews_today']}\n"
        f"📥 Jami olingan fayllar: {s['files_total']}\n"
        f"✨ AI logo: bugun {s['ai_today']}, jami {s['ai_total']}\n"
        f"✂️ Fon o'chirish (bugun): {s['bg_today']}\n"
        f"🚫 Botni bloklaganlar: {s['blocked']} | Banlanganlar: {s['banned']}"
    )


@router.message(Command("ban"))
async def ban(m: Message, command: CommandObject):
    if not (command.args and command.args.strip().lstrip("-").isdigit()):
        return await m.answer("Foydalanish: /ban 123456")
    uid = int(command.args.strip())
    await db.set_banned(uid, True)
    await m.answer(f"🚫 {uid} bloklandi.")


@router.message(Command("unban"))
async def unban(m: Message, command: CommandObject):
    if not (command.args and command.args.strip().lstrip("-").isdigit()):
        return await m.answer("Foydalanish: /unban 123456")
    uid = int(command.args.strip())
    await db.set_banned(uid, False)
    await m.answer(f"✅ {uid} blokdan chiqarildi.")


@router.message(Command("broadcast"))
async def broadcast(m: Message, command: CommandObject, bot: Bot):
    src = m.reply_to_message
    text = (command.args or "").strip()
    if not src and not text:
        return await m.answer("Foydalanish: /broadcast matn — yoki biror xabarga reply qilib /broadcast")
    ids = await db.all_user_ids()
    await m.answer(f"📤 Yuborish boshlandi: {len(ids)} ta foydalanuvchi.")
    task = asyncio.create_task(_run(bot, m.chat.id, ids, src.chat.id if src else None, src.message_id if src else None, text))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _run(bot: Bot, admin_chat: int, ids: list[int], src_chat, src_msg, text):
    ok = fail = 0
    for uid in ids:
        for attempt in range(3):
            try:
                if src_msg:
                    await bot.copy_message(uid, src_chat, src_msg)
                else:
                    await bot.send_message(uid, html.escape(text))
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:
                await db.mark_blocked(uid)
                fail += 1
                break
            except Exception:
                fail += 1
                break
        await asyncio.sleep(0.05)  # Telegram limiti: ~20 xabar/soniya
    try:
        await bot.send_message(admin_chat, f"✅ Yuborish tugadi.\nMuvaffaqiyatli: {ok}\nXato/bloklagan: {fail}")
    except Exception:
        log.exception("broadcast hisobotini yuborib bo'lmadi")
