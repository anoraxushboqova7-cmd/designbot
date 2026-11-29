from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from i18n import T

KIND_KEYS = {
    "b_banner": "banner", "b_post": "post", "b_story": "story",
    "b_card": "card", "b_avatar": "avatar", "b_cover": "cover",
}


def menu(lang: str) -> ReplyKeyboardMarkup:
    def b(k):
        return KeyboardButton(text=T(lang, k))

    return ReplyKeyboardMarkup(
        keyboard=[
            [b("b_banner"), b("b_post")],
            [b("b_story"), b("b_card")],
            [b("b_avatar"), b("b_cover")],
            [b("b_logo"), b("b_bg")],
            [b("b_mylogo"), b("b_my")],
            [b("b_lang"), b("b_help")],
        ],
        resize_keyboard=True,
    )


def lang_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🇺🇿 O'zbekcha", callback_data="lang:uz")
    kb.button(text="🇷🇺 Русский", callback_data="lang:ru")
    kb.adjust(2)
    return kb.as_markup()


def result_kb(p: dict, lang: str):
    kb = InlineKeyboardBuilder()
    kb.button(text=T(lang, "i_layout"), callback_data="e:layout")
    kb.button(text=T(lang, "i_theme"), callback_data="e:theme")
    kb.button(text=T(lang, "i_font"), callback_data="e:font")
    kb.button(text=T(lang, "i_size"), callback_data="e:size")
    kb.button(text=T(lang, "i_bg_off" if p.get("bg") else "i_bg"), callback_data="e:bgoff" if p.get("bg") else "e:bg")
    kb.button(text=T(lang, "i_logo_off" if p.get("logo") else "i_logo"), callback_data="e:logooff" if p.get("logo") else "e:logo")
    kb.button(text=T(lang, "i_text"), callback_data="e:text")
    kb.button(text=T(lang, "i_file"), callback_data="e:file")
    kb.adjust(2)
    return kb.as_markup()


def single_kb(lang: str, text_key: str, data: str):
    kb = InlineKeyboardBuilder()
    kb.button(text=T(lang, text_key), callback_data=data)
    return kb.as_markup()


def logo_kb(lang: str, has_logo: bool):
    kb = InlineKeyboardBuilder()
    if has_logo:
        kb.button(text=T(lang, "b_replace"), callback_data="logo:new")
        kb.button(text=T(lang, "b_delete"), callback_data="logo:del")
    else:
        kb.button(text=T(lang, "b_upload"), callback_data="logo:new")
    kb.adjust(2)
    return kb.as_markup()


def sub_kb(lang: str, channel: str):
    kb = InlineKeyboardBuilder()
    kb.button(text=T(lang, "sub_join"), url="https://t.me/" + channel.lstrip("@"))
    kb.button(text=T(lang, "sub_check"), callback_data="chk")
    kb.adjust(1)
    return kb.as_markup()
