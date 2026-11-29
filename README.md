# Telegram Dizayn Bot

## Railway Variables
Majburiy: BOT_TOKEN, ADMIN_IDS (vergul bilan: 111,222)
Ixtiyoriy: OPENAI_API_KEY, REQUIRED_CHANNEL, WATERMARK

Premium / to'lov:
- FREE_FILES_PER_DAY=2      bepul: kuniga fayl (0 = cheksiz)
- PREMIUM_DAYS=30
- PREMIUM_UZS=30000         karta narxi (so'm)
- CARD_NUMBER=...           bo'sh bo'lsa karta usuli o'chiq
- CARD_OWNER=...
- PREMIUM_STARS=100         Stars narxi (0 = Stars o'chiq)
- FREE_AI_PER_DAY=1, FREE_BG_PER_DAY=3, PREMIUM_AI_PER_DAY=20, PREMIUM_BG_PER_DAY=100

Muhim: Railway'da Volume yarating va uni /app/data ga ulang, aks holda
har deploy'da baza (Premium, to'lovlar) o'chib ketadi.

## Admin buyruqlari
/stats /give ID [kun] /revoke ID /refund CHEK_ID /broadcast /ban /unban
Karta to'lovi chek bilan adminga keladi: ✅ Tasdiqlash / ❌ Rad etish.
