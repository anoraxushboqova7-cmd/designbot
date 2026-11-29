import asyncio
import html
import io
import logging
import os
import random
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BufferedInputFile, CallbackQuery, FSInputFile, InputMediaPhoto, Message)

import ai, config, db, design
from i18n import LANGS, T, TEXTS, all_langs
from keyboards import KIND_KEYS, lang_kb, logo_kb, menu, result_kb, single_kb

log = logging.getLogger(__name__)
router = Router()
SEM = asyncio.Semaphore(config.MAX_PARALLEL)  # og'ir ishlar navbati: bot qotib qolmaydi
MAX_FILE = 10 * 1024 * 1024


class S(StatesGroup):
    title = State()
    subtitle = State()
    bg = State()
    logo = State()
    ai = State()
    bgrm = State()


KIND_BY_TEXT = {TEXTS[l][k]: kind for l in TEXTS for k, kind in KIND_KEYS.items()}


def btn(key: str):
    return F.text.in_(all_langs(key))


async def heavy(func, *args, timeout=120):
    async with SEM:
        return await asyncio.wait_for(asyncio.to_thread(func, *args), timeout=timeout)


def cycle(options, current):
    try:
        return options[(options.index(current) + 1) % len(options)]
    except ValueError:
        return options[0]


async def over_limit(uid: int, kind: str, limit: int) -> bool:
    return limit > 0 and uid not in config.ADMIN_IDS and await db.count_usage(uid, kind) >= limit


async def get_image(m: Message, bot: Bot, lang: str) -> bytes | None:
    if m.photo:
        f = m.photo[-1]
    elif m.document and (m.document.mime_type or "").startswith("image/"):
        f = m.document
    else:
        await m.answer(T(lang, "not_image"))
        return None
    if (getattr(f, "file_size", 0) or 0) > MAX_FILE:
        await m.answer(T(lang, "too_big"))
        return None
    buf = io.BytesIO()
    await bot.download(f, destination=buf)
    return buf.getvalue()


def render_args(uid: int, p: dict, fmt: str):
    bgp = config.bg_path(uid) if p.get("bg") and os.path.exists(config.bg_path(uid)) else None
    lgp = config.logo_path(uid) if p.get("logo") and os.path.exists(config.logo_path(uid)) else None
    return (p["kind"], p["title"], p.get("subtitle", ""), p["layout"], p["theme"], p["font"], bgp, lgp, fmt)


async def send_preview(m: Message, uid: int, p: dict, lang: str, edit: bool = False):
    """Dizayn ko'rinishini yuboradi yoki mavjud xabarni yangilaydi."""
    jpg = await heavy(design.render, *render_args(uid, p, "JPEG"))
    await db.add_usage(uid, "render")
    kb = result_kb(p, lang)
    if edit:
        try:
            await m.edit_media(InputMediaPhoto(media=BufferedInputFile(jpg, "preview.jpg")), reply_markup=kb)
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                raise
    else:
        await m.answer_photo(BufferedInputFile(jpg, "preview.jpg"), reply_markup=kb)


def new_draft(uid: int, kind: str, title: str, subtitle: str) -> dict:
    return {
        "kind": kind, "title": title, "subtitle": subtitle,
        "layout": random.choice(design.LAYOUTS), "theme": random.choice(list(design.THEMES)),
        "font": "sans", "bg": False, "logo": os.path.exists(config.logo_path(uid)),
    }


# ======================================================== start / til / yordam
@router.message(CommandStart())
async def start(m: Message, state: FSMContext, lang: str):
    await state.clear()
    is_new = await db.upsert_user(m.from_user.id, m.from_user.full_name or "")
    if is_new:
        await m.answer(T("uz", "choose_lang"), reply_markup=lang_kb())
        return
    await m.answer(T(lang, "welcome", name=html.escape(m.from_user.first_name or "")), reply_markup=menu(lang))


@router.message(Command("lang"))
@router.message(btn("b_lang"))
async def choose_lang(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(T("uz", "choose_lang"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def set_lang(c: CallbackQuery):
    lang = c.data.split(":", 1)[1]
    if lang not in LANGS:
        return await c.answer()
    await db.upsert_user(c.from_user.id, c.from_user.full_name or "")
    await db.set_lang(c.from_user.id, lang)
    await c.answer(T(lang, "lang_set"))
    await c.message.answer(T(lang, "welcome", name=html.escape(c.from_user.first_name or "")), reply_markup=menu(lang))


@router.callback_query(F.data == "chk")
async def check_sub(c: CallbackQuery, lang: str):
    await c.answer()
    await c.message.answer(T(lang, "menu_hint"), reply_markup=menu(lang))


@router.message(Command("help"))
@router.message(btn("b_help"))
async def help_(m: Message, state: FSMContext, lang: str):
    await state.clear()
    await m.answer(T(lang, "help"), reply_markup=menu(lang))


@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext, lang: str):
    await state.clear()
    await m.answer(T(lang, "cancelled"), reply_markup=menu(lang))


# ======================================================== dizayn yaratish
@router.message(F.text.in_(set(KIND_BY_TEXT)))
async def pick_kind(m: Message, state: FSMContext, lang: str):
    await state.clear()
    await state.update_data(kind=KIND_BY_TEXT[m.text])
    await state.set_state(S.title)
    await m.answer(T(lang, "ask_title"))


@router.message(S.title, F.text)
async def got_title(m: Message, state: FSMContext, lang: str):
    title = design.clean_text(m.text)
    if not title or len(title) > 200:
        return await m.answer(T(lang, "bad_title"))
    await state.update_data(title=title)
    await state.set_state(S.subtitle)
    await m.answer(T(lang, "ask_sub"))


@router.message(S.subtitle, F.text)
async def got_subtitle(m: Message, state: FSMContext, bot: Bot, lang: str):
    uid = m.from_user.id
    sub = "" if m.text.strip() == "-" else design.clean_text(m.text)[:300]
    data = await state.get_data()
    if await over_limit(uid, "render", config.DAILY_LIMIT):
        await state.clear()
        return await m.answer(T(lang, "limit"), reply_markup=menu(lang))
    if data.get("edit") and (old := await db.get_draft(uid)):
        p = {**old, "title": data["title"], "subtitle": sub}
    else:
        p = new_draft(uid, data.get("kind", "banner"), data["title"], sub)
    await state.clear()
    wait = await m.answer(T(lang, "rendering"))
    try:
        await db.save_draft(uid, p)
        await send_preview(m, uid, p, lang)
    except Exception:
        log.exception("render xatosi")
        await m.answer(T(lang, "err"), reply_markup=menu(lang))
    finally:
        try:
            await wait.delete()
        except Exception:
            pass


@router.message(S.title)
@router.message(S.subtitle)
async def need_text(m: Message, lang: str):
    await m.answer(T(lang, "ask_title"))


# ======================================================== tugmalar (inline)
@router.callback_query(F.data.startswith("e:"))
async def edit_cb(c: CallbackQuery, state: FSMContext, lang: str):
    uid = c.from_user.id
    action = c.data[2:]
    p = await db.get_draft(uid)
    if not p:
        return await c.answer(T(lang, "stale"), show_alert=True)

    toast = None
    if action == "layout":
        p["layout"] = cycle(design.LAYOUTS, p["layout"])
        toast = p["layout"]
    elif action == "theme":
        p["theme"] = cycle(list(design.THEMES), p["theme"])
        toast = design.THEMES[p["theme"]][0]
    elif action == "font":
        p["font"] = cycle(design.FONTS, p["font"])
        toast = p["font"]
    elif action == "size":
        p["kind"] = cycle(list(design.SIZES), p["kind"])
        w, h = design.SIZES[p["kind"]]
        toast = f"{p['kind']} {w}×{h}"
    elif action == "bgoff":
        p["bg"] = False
    elif action == "logooff":
        p["logo"] = False
    elif action == "logo":
        if not os.path.exists(config.logo_path(uid)):
            await state.set_state(S.logo)
            await state.update_data(origin="draft")
            await c.answer()
            return await c.message.answer(T(lang, "ask_logo"))
        p["logo"] = True
    elif action == "bg":
        await state.set_state(S.bg)
        await c.answer()
        return await c.message.answer(T(lang, "ask_bg"))
    elif action == "text":
        await state.set_state(S.title)
        await state.update_data(edit=True)
        await c.answer()
        return await c.message.answer(T(lang, "ask_title"))
    elif action == "file":
        return await send_file(c, p, lang)
    else:
        return await c.answer()

    if await over_limit(uid, "render", config.DAILY_LIMIT):
        return await c.answer(T(lang, "limit"), show_alert=True)
    await c.answer(toast)
    try:
        await db.save_draft(uid, p)
        await send_preview(c.message, uid, p, lang, edit=True)
    except Exception:
        log.exception("preview xatosi")
        await c.message.answer(T(lang, "err"))


async def send_file(c: CallbackQuery, p: dict, lang: str):
    uid = c.from_user.id
    await c.answer(T(lang, "rendering"))
    try:
        png = await heavy(design.render, *render_args(uid, p, "PNG"))
        doc = await c.message.answer_document(
            BufferedInputFile(png, f"{p['kind']}_{int(time.time())}.png"), caption=T(lang, "file_caption"))
        await db.add_design(uid, p["kind"], doc.document.file_id)
    except Exception:
        log.exception("fayl xatosi")
        await c.message.answer(T(lang, "err"))


# ======================================================== fon va logotip yuklash
@router.message(S.bg, F.photo | F.document)
async def got_bg(m: Message, state: FSMContext, bot: Bot, lang: str):
    uid = m.from_user.id
    data = await get_image(m, bot, lang)
    if data is None:
        return
    try:
        await heavy(design.save_bg, data, config.bg_path(uid))
    except Exception:
        log.exception("fon xatosi")
        return await m.answer(T(lang, "not_image"))
    await state.clear()
    p = await db.get_draft(uid)
    if not p:
        return await m.answer(T(lang, "bg_set"), reply_markup=menu(lang))
    p["bg"] = True
    await db.save_draft(uid, p)
    await send_preview(m, uid, p, lang)


@router.message(S.logo, F.photo | F.document)
async def got_logo(m: Message, state: FSMContext, bot: Bot, lang: str):
    uid = m.from_user.id
    data = await get_image(m, bot, lang)
    if data is None:
        return
    try:
        await heavy(design.save_logo, data, config.logo_path(uid))
    except Exception:
        log.exception("logo xatosi")
        return await m.answer(T(lang, "not_image"))
    origin = (await state.get_data()).get("origin")
    await state.clear()
    p = await db.get_draft(uid)
    if origin == "draft" and p:
        p["logo"] = True
        await db.save_draft(uid, p)
        await send_preview(m, uid, p, lang)
    else:
        await m.answer(T(lang, "logo_saved"), reply_markup=menu(lang))


@router.message(S.bg)
@router.message(S.logo)
@router.message(S.bgrm)
async def need_image(m: Message, lang: str):
    await m.answer(T(lang, "not_image"))


# ======================================================== mening logotipim
@router.message(btn("b_mylogo"))
async def my_logo(m: Message, state: FSMContext, lang: str):
    await state.clear()
    path = config.logo_path(m.from_user.id)
    if os.path.exists(path):
        await m.answer_document(FSInputFile(path, "logo.png"), caption=T(lang, "logo_current"), reply_markup=logo_kb(lang, True))
    else:
        await m.answer(T(lang, "logo_none"), reply_markup=logo_kb(lang, False))


@router.callback_query(F.data == "logo:new")
async def logo_new(c: CallbackQuery, state: FSMContext, lang: str):
    await c.answer()
    await state.set_state(S.logo)
    await state.update_data(origin="menu")
    await c.message.answer(T(lang, "ask_logo"))


@router.callback_query(F.data == "logo:del")
async def logo_del(c: CallbackQuery, lang: str):
    try:
        os.remove(config.logo_path(c.from_user.id))
    except FileNotFoundError:
        pass
    await c.answer(T(lang, "logo_deleted"), show_alert=True)


@router.callback_query(F.data == "savelogo")
async def save_as_logo(c: CallbackQuery, lang: str):
    uid = c.from_user.id
    src = config.tmp_path(uid, "last.png")
    if not os.path.exists(src):
        return await c.answer(T(lang, "stale"), show_alert=True)
    with open(src, "rb") as f:
        await heavy(design.save_logo, f.read(), config.logo_path(uid))
    await c.answer(T(lang, "saved_logo_ok"), show_alert=True)


# ======================================================== logo (AI)
@router.message(btn("b_logo"))
async def ai_start(m: Message, state: FSMContext, lang: str):
    await state.clear()
    if not ai.enabled():
        return await m.answer(T(lang, "ai_off"))
    await state.set_state(S.ai)
    await m.answer(T(lang, "ask_ai"))


@router.message(S.ai, F.text)
async def ai_make(m: Message, state: FSMContext, lang: str):
    uid = m.from_user.id
    if await over_limit(uid, "ai", config.AI_DAILY_LIMIT):
        await state.clear()
        return await m.answer(T(lang, "limit"), reply_markup=menu(lang))
    wait = await m.answer(T(lang, "ai_wait"))
    try:
        async with SEM:
            png = await asyncio.wait_for(ai.generate_logo(m.text.strip()[:500]), timeout=150)
    except ai.AIDisabled:
        await wait.edit_text(T(lang, "ai_off"))
        return
    except Exception:
        log.exception("AI xatosi")
        await wait.edit_text(T(lang, "ai_fail"))
        return
    await state.clear()
    await db.add_usage(uid, "ai")
    with open(config.tmp_path(uid, "last.png"), "wb") as f:
        f.write(png)
    doc = await m.answer_document(BufferedInputFile(png, "logo.png"), caption=T(lang, "ai_done"),
                                  reply_markup=single_kb(lang, "i_savelogo", "savelogo"))
    await db.add_design(uid, "logo", doc.document.file_id)
    await wait.delete()


@router.message(S.ai)
async def ai_need_text(m: Message, lang: str):
    await m.answer(T(lang, "ask_ai"))


# ======================================================== fon o'chirish
@router.message(btn("b_bg"))
async def bgrm_start(m: Message, state: FSMContext, lang: str):
    await state.clear()
    await state.set_state(S.bgrm)
    await m.answer(T(lang, "ask_bgrm"))


@router.message(S.bgrm, F.photo | F.document)
async def bgrm_do(m: Message, state: FSMContext, bot: Bot, lang: str):
    uid = m.from_user.id
    if await over_limit(uid, "bg", config.BG_DAILY_LIMIT):
        await state.clear()
        return await m.answer(T(lang, "limit"), reply_markup=menu(lang))
    data = await get_image(m, bot, lang)
    if data is None:
        return
    wait = await m.answer(T(lang, "bgrm_wait"))
    try:
        out = await heavy(design.remove_bg, data, timeout=180)
    except Exception:
        log.exception("rembg xatosi")
        await wait.edit_text(T(lang, "bgrm_fail"))
        return
    await state.clear()
    await db.add_usage(uid, "bg")
    with open(config.tmp_path(uid, "last.png"), "wb") as f:
        f.write(out)
    doc = await m.answer_document(BufferedInputFile(out, "no_bg.png"), caption=T(lang, "bgrm_done"),
                                  reply_markup=single_kb(lang, "i_savelogo", "savelogo"))
    await db.add_design(uid, "no_bg", doc.document.file_id)
    await wait.delete()


# ======================================================== mening dizaynlarim
@router.message(btn("b_my"))
async def my_designs(m: Message, state: FSMContext, lang: str):
    await state.clear()
    rows = await db.last_designs(m.from_user.id)
    if not rows:
        return await m.answer(T(lang, "no_designs"))
    for kind, file_id in reversed(rows):
        try:
            await m.answer_document(file_id, caption=kind)
        except Exception:
            log.warning("eski fayl yuborilmadi")


@router.message()
async def fallback(m: Message, lang: str):
    await m.answer(T(lang, "menu_hint"), reply_markup=menu(lang))
