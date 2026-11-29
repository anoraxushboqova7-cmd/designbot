import os
from dotenv import load_dotenv

load_dotenv()


def _ids(value: str) -> set[int]:
    return {int(x) for x in value.replace(" ", "").split(",") if x.lstrip("-").isdigit()}


BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = _ids(os.getenv("ADMIN_IDS", "") + "," + os.getenv("ADMIN_ID", ""))
REQUIRED_CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")
MAX_PARALLEL = int(os.getenv("MAX_PARALLEL", "3"))
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "300"))

# --- Premium / to'lov (0 = cheksiz) ---
PREMIUM_DAYS = int(os.getenv("PREMIUM_DAYS", "30"))
PREMIUM_STARS = int(os.getenv("PREMIUM_STARS", "100"))   # 0 bo'lsa Stars o'chiq
PREMIUM_UZS = int(os.getenv("PREMIUM_UZS", "30000"))
CARD_NUMBER = os.getenv("CARD_NUMBER", "").strip()       # bo'sh bo'lsa karta usuli o'chiq
CARD_OWNER = os.getenv("CARD_OWNER", "").strip()
FREE_FILES = int(os.getenv("FREE_FILES_PER_DAY", "2"))   # bepul: kuniga nechta fayl (0 = cheksiz)
FREE_AI = int(os.getenv("FREE_AI_PER_DAY", "1"))
FREE_BG = int(os.getenv("FREE_BG_PER_DAY", "3"))
PREMIUM_AI = int(os.getenv("PREMIUM_AI_PER_DAY", "20"))
PREMIUM_BG = int(os.getenv("PREMIUM_BG_PER_DAY", "100"))
WATERMARK = os.getenv("WATERMARK", "@DizaynQilamanBot")  # bepul foydalanuvchi ko'rinishlarida; bo'sh = yo'q

DATA_DIR = os.getenv("DATA_DIR", "data")
DB_PATH = f"{DATA_DIR}/bot.db"
for _d in ("bg", "logos", "tmp"):
    os.makedirs(f"{DATA_DIR}/{_d}", exist_ok=True)


def bg_path(uid: int) -> str:
    return f"{DATA_DIR}/bg/{uid}.jpg"


def logo_path(uid: int) -> str:
    return f"{DATA_DIR}/logos/{uid}.png"


def tmp_path(uid: int, name: str) -> str:
    return f"{DATA_DIR}/tmp/{uid}_{name}"
