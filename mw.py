import logging
import time

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

import config, db
from i18n import T
from keyboards import sub_kb

log = logging.getLogger(__name__)


class Gate(BaseMiddleware):
    """Ban, flood-himoya, til va (ixtiyoriy) majburiy obuna tekshiruvi."""

    def __init__(self):
        self.last: dict[int, float] = {}
        self.sub_ok: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user is None or user.is_bot:
            return await handler(event, data)
        uid = user.id
        is_cb = isinstance(event, CallbackQuery)
        is_payment = isinstance(event, Message) and event.successful_payment is not None  # to'lovni hech qachon tashlab yubormaymiz

        if uid in db.BANNED:
            if is_cb:
                await event.answer()
            return

        is_admin = uid in config.ADMIN_IDS
        if not is_admin and not is_payment:
            now = time.monotonic()
            if now - self.last.get(uid, 0) < 0.35:  # juda tez bosish/yozish
                if is_cb:
                    await event.answer()
                return
            self.last[uid] = now
            if len(self.last) > 20000:
                self.last.clear()

        lang = await db.get_lang(uid)
        data["lang"] = lang

        if config.REQUIRED_CHANNEL and not is_admin and not is_payment and not await self._subscribed(data["bot"], uid):
            if is_cb:
                await event.answer(T(lang, "sub_not_yet") if event.data == "chk" else T(lang, "sub_required"), show_alert=True)
            elif isinstance(event, Message):
                await event.answer(T(lang, "sub_required"), reply_markup=sub_kb(lang, config.REQUIRED_CHANNEL))
            return
        return await handler(event, data)

    async def _subscribed(self, bot, uid: int) -> bool:
        ts = self.sub_ok.get(uid)
        if ts and time.monotonic() - ts < 300:
            return True
        try:
            m = await bot.get_chat_member(config.REQUIRED_CHANNEL, uid)
            ok = m.status in ("member", "administrator", "creator")
        except Exception as e:  # kanal noto'g'ri yoki bot admin emas: foydalanuvchini to'smaymiz
            log.warning("Obuna tekshiruvi ishlamadi: %s", e)
            return True
        if ok:
            self.sub_ok[uid] = time.monotonic()
            if len(self.sub_ok) > 50000:
                self.sub_ok.clear()
        return ok
