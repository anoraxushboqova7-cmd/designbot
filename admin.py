import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

import config, db
from i18n import T

log = logging.getLogger(__name__)
router = Router()
router.message.filter(F.from_user.id.in_(config.ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(config.ADMIN_IDS))
_tasks: set[asyncio.Task] = set()

HELP = (
    "<b>Admin buyruqlar</b>\n"
    "/stats — statistika va daromad\n"
    "/give ID [kun] — Premium berish\n"
    "/revoke ID — Premium'ni olib qo'yish\n"
    "/refund CHEK_ID — Stars to'lovni qaytarish\n"
    "/broadcast matn — hammaga xabar (yoki xabarga <i>reply</i> qilib /broadcast)\n"
    "/ban ID — bloklash\n/unban ID — blokdan chiqarish\n\n"
    "Karta to'lovlari chek bilan keladi: ✅ yoki ❌ tugmasini bosing."
)


def _id(command: CommandObject):
    args = (command.args or "").split()
    return int(args[0]) if args and args[0].lstrip("-").isdigit() else None, args


@router.message(Command("admin"))
async def admin_help(m: Message):
    await m.answer(HELP)


@router.message(Command("stats"))
async def stats(m: Message):
    s = await db.stats()
    r = await db.revenue()
    await m.answer(
        "📊 <b>Statistika</b>\n"
        f"👥 Foydalanuvchilar: <b>{s['users']}</b> (bugun yangi: {s['new_today']})\n"
        f"🔥 Bugun faol: <b>{s['active_today']}</b>\n"
        f"🖼 Bugungi preview: {s['previews_today']}\n"
        f"📥 Jami olingan fayllar: {s['files_total']}\n"
        f"✨ AI logo: bugun {s['ai_today']}, jami {s['ai_total']}\n"
        f"✂️ Fon o'chirish (bugun): {s['bg_today']}\n"
        f"🚫 Botni bloklaganlar: {s['blocked']} | Banlanganlar: {s['banned']}\n\n"
        "💎 <b>Premium</b>\n"
        f"Faol: <b>{r['premium_active']}</b>\n"
        f"⭐ Stars: {r['stars_total']} ({r['stars_count']} ta to'lov)\n"
        f"💳 Karta: {r['card_total']:,} so'm ({r['card_count']} ta)".replace(",", " ")
        + f"\n⏳ Kutilayotgan chek: {r['pending']}"
    )


@router.message(Command("give"))
async def give(m: Message, command: CommandObject, bot: Bot):
    uid, args = _id(command)
    if uid is None:
        return await m.answer("Foydalanish: /give 123456 [kun]")
    days = int(args[1]) if len(args) > 1 and args[1].isdigit() else config.PREMIUM_DAYS
    until = await db.grant_premium(uid, days)
    await m.answer(f"✅ {uid} ga Premium berildi: {db.fmt_ts(until)} gacha")
    try:
        await bot.send_message(uid, T(await db.get_lang(uid), "premium_granted", date=db.fmt_ts(until)))
    except Exception:
        pass


@router.message(Command("revoke"))
async def revoke(m: Message, command: CommandObject):
    uid, _ = _id(command)
    if uid is None:
        return await m.answer("Foydalanish: /revoke 123456")
    await db.revoke_premium(uid)
    await m.answer(f"✅ {uid} dan Premium olib qo'yildi.")


@router.message(Command("refund"))
async def refund(m: Message, command: CommandObject, bot: Bot):
    cid = (command.args or "").strip()
    p = await db.get_payment_by_charge(cid) if cid else None
    if not p or p["method"] != "stars" or p["status"] != "paid":
        return await m.answer("Foydalanish: /refund CHEK_ID (Stars to'lov xabaridagi chek ID).")
    try:
        await bot.refund_star_payment(user_id=p["user_id"], telegram_payment_charge_id=cid)
    except Exception as e:
        return await m.answer(f"❌ Qaytarib bo'lmadi: {html.escape(str(e))[:500]}")
    await db.set_payment_status(p["id"], "refunded")
    await db.revoke_premium(p["user_id"])
    await m.answer(f"✅ {p['amount']} Stars qaytarildi, Premium olib qo'yildi.")


@router.message(Command("ban"))
async def ban(m: Message, command: CommandObject):
    uid, _ = _id(command)
    if uid is None:
        return await m.answer("Foydalanish: /ban 123456")
    await db.set_banned(uid, True)
    await m.answer(f"🚫 {uid} bloklandi.")


@router.message(Command("unban"))
async def unban(m: Message, command: CommandObject):
    uid, _ = _id(command)
    if uid is None:
        return await m.answer("Foydalanish: /unban 123456")
    await db.set_banned(uid, False)
    await m.answer(f"✅ {uid} blokdan chiqarildi.")


# ---------------- karta to'lovini tasdiqlash
@router.callback_query(F.data.startswith("pay:"))
async def pay_decide(c: CallbackQuery, bot: Bot):
    try:
        _, action, pid = c.data.split(":")
        pid = int(pid)
    except ValueError:
        return await c.answer()
    p = await db.get_payment(pid)
    new_status = "approved" if action == "ok" else "rejected"
    if not p or p["method"] != "card" or not await db.claim_payment(pid, new_status):
        return await c.answer("Bu so'rov allaqachon ko'rib chiqilgan.", show_alert=True)

    uid = p["user_id"]
    lang = await db.get_lang(uid)
    if action == "ok":
        until = await db.grant_premium(uid, config.PREMIUM_DAYS)
        user_text, label = T(lang, "premium_granted", date=db.fmt_ts(until)), "✅ Tasdiqlandi"
    else:
        user_text, label = T(lang, "card_rejected"), "❌ Rad etildi"
    try:
        await bot.send_message(uid, user_text)
    except Exception:
        label += " (foydalanuvchiga xabar yetmadi)"
    try:
        await c.message.edit_caption(caption=f"{c.message.html_text}\n\n{label} — {html.escape(c.from_user.full_name or '')}", reply_markup=None)
    except Exception:
        log.warning("admin xabarini yangilab bo'lmadi")
    await c.answer(label)


# ---------------- hammaga xabar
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
