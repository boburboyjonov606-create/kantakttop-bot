
import os
import sqlite3
import logging
from datetime import datetime

from aiohttp import web
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.webhook.aiohttp_server import (
    SimpleRequestHandler,
    setup_application
)

# =========================
# SOZLAMALAR
# =========================

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
PORT = int(os.getenv("PORT", "10000"))

WEBHOOK_PATH = "/webhook"

if not TOKEN:
    raise RuntimeError("BOT_TOKEN sozlanmagan!")

if not BASE_URL:
    raise RuntimeError("RENDER_EXTERNAL_URL sozlanmagan!")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# =========================
# DATABASE
# =========================

db = sqlite3.connect("kontakttop.db")
db.row_factory = sqlite3.Row

db.execute("PRAGMA journal_mode=WAL")
db.execute("PRAGMA foreign_keys=ON")


def init_db():
    # Eski ustalar jadvali saqlanadi
    db.execute("""
    CREATE TABLE IF NOT EXISTS masters (
        user_id INTEGER PRIMARY KEY,
        name TEXT,
        profession TEXT,
        region TEXT,
        district TEXT,
        phone TEXT
    )
    """)

    db.execute("""
    CREATE TABLE IF NOT EXISTS portfolio (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        master_id INTEGER NOT NULL,
        file_id TEXT NOT NULL,
        file_type TEXT NOT NULL,
        caption TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Barcha foydalanuvchilar
    db.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        full_name TEXT,
        username TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Ish va xizmat e'lonlari
    db.execute("""
    CREATE TABLE IF NOT EXISTS ads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        title TEXT NOT NULL,
        profession TEXT NOT NULL,
        region TEXT NOT NULL,
        district TEXT NOT NULL,
        description TEXT,
        active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Ustalarni baholash
    db.execute("""
    CREATE TABLE IF NOT EXISTS ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        master_id INTEGER NOT NULL,
        client_id INTEGER NOT NULL,
        rating INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(master_id, client_id)
    )
    """)

    db.commit()


init_db()


# =========================
# FSM HOLATLARI
# =========================

class Register(StatesGroup):
    name = State()
    profession = State()
    region = State()
    district = State()
    phone = State()


class Search(StatesGroup):
    profession = State()
    region = State()
    district = State()


class PortfolioState(StatesGroup):
    upload = State()


class AdState(StatesGroup):
    kind = State()
    title = State()
    profession = State()
    region = State()
    district = State()
    description = State()


# =========================
# MENYU
# =========================

def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Usta topish")],
            [KeyboardButton(text="📝 Ro‘yxatdan o‘tish")],
            [KeyboardButton(text="📢 Ish e’lon qilish")],
            [KeyboardButton(text="🔧 Xizmat e’lon qilish")],
            [KeyboardButton(text="📋 E’lonlarni ko‘rish")],
            [KeyboardButton(text="👤 Mening profilim")],
            [KeyboardButton(text="📸 Ishlarim")],
            [KeyboardButton(text="ℹ️ Loyiha haqida")]
        ],
        resize_keyboard=True
    )


def cancel_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True
    )


def ad_keyboard(ad_id, owner_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📩 Bog‘lanish",
                    callback_data=f"adcontact:{ad_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔒 E’lonni yopish",
                    callback_data=f"closead:{ad_id}"
                )
            ] if owner_id else []
        ]
    )


def master_keyboard(master_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👤 Profil va ish namunalari",
                    callback_data=f"profile:{master_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📩 Aloqa so‘rash",
                    callback_data=f"ask:{master_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⭐ Baholash",
                    callback_data=f"rate:{master_id}"
                )
            ]
        ]
    )


# =========================
# FOYDALANUVCHINI SAQLASH
# =========================

def save_user(message: Message):
    db.execute("""
        INSERT OR REPLACE INTO users
        (user_id, full_name, username)
        VALUES (?, ?, ?)
    """, (
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username
    ))
    db.commit()


# =========================
# START
# =========================

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    save_user(message)

    await message.answer(
        "🇺🇿 Assalomu alaykum!\n\n"
        "KontaktTop platformasiga xush kelibsiz!\n\n"
        "🔎 Kerakli ustani toping.\n"
        "🔧 Xizmatingizni taklif qiling.\n"
        "📢 Ishingiz uchun e’lon joylashtiring.\n\n"
        "Biz mijoz va ustalarni birlashtiramiz!",
        reply_markup=main_menu()
    )


# =========================
# RO‘YXATDAN O‘TISH
# =========================

@dp.message(F.text == "📝 Ro‘yxatdan o‘tish")
async def register_start(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Register.name)

    await message.answer(
        "Ism va familiyangizni yozing:",
        reply_markup=cancel_keyboard()
    )


@dp.message(Register.name)
async def register_name(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Ismingizni matn ko‘rinishida yozing.")
        return

    await state.update_data(name=message.text.strip())
    await state.set_state(Register.profession)

    await message.answer("Qaysi kasb egasisiz? Masalan: Elektrik")


@dp.message(Register.profession)
async def register_profession(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Kasbingizni yozing.")
        return

    await state.update_data(profession=message.text.strip())
    await state.set_state(Register.region)

    await message.answer("Qaysi viloyatda ishlaysiz?")


@dp.message(Register.region)
async def register_region(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Viloyat nomini yozing.")
        return

    await state.update_data(region=message.text.strip())
    await state.set_state(Register.district)

    await message.answer("Qaysi tuman yoki shaharda ishlaysiz?")


@dp.message(Register.district)
async def register_district(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Tuman yoki shahar nomini yozing.")
        return

    await state.update_data(district=message.text.strip())
    await state.set_state(Register.phone)

    keyboard = ReplyKeyboardMarkup(
        keyboard=[[
            KeyboardButton(
                text="📱 Telefon raqamimni yuborish",
                request_contact=True
            )
        ]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

    await message.answer(
        "Telefon raqamingizni yuboring:",
        reply_markup=keyboard
    )


@dp.message(Register.phone, F.contact)
async def register_phone(message: Message, state: FSMContext):
    contact = message.contact

    if contact.user_id != message.from_user.id:
        await message.answer("Iltimos, o‘z raqamingizni yuboring.")
        return

    data = await state.get_data()

    db.execute("""
        INSERT OR REPLACE INTO masters
        (user_id, name, profession, region, district, phone)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        message.from_user.id,
        data["name"],
        data["profession"],
        data["region"],
        data["district"],
        contact.phone_number
    ))
    db.commit()

    await state.clear()

    await message.answer(
        "✅ Tabriklaymiz!\n\n"
        "Usta profilingiz muvaffaqiyatli yaratildi.\n"
        "Endi mijozlar sizni qidiruv orqali topishi mumkin.",
        reply_markup=main_menu()
    )


@dp.message(Register.phone)
async def register_phone_error(message: Message):
    await message.answer(
        "Telefon raqamingizni maxsus tugma orqali yuboring."
    )


# =========================
# PROFIL
# =========================

@dp.message(F.text == "👤 Mening profilim")
async def my_profile(message: Message):
    master = db.execute("""
        SELECT * FROM masters WHERE user_id = ?
    """, (message.from_user.id,)).fetchone()

    if not master:
        await message.answer(
            "Siz hali usta sifatida ro‘yxatdan o‘tmagansiz.",
            reply_markup=main_menu()
        )
        return

    count = db.execute("""
        SELECT COUNT(*) FROM portfolio WHERE master_id = ?
    """, (message.from_user.id,)).fetchone()[0]

    rating = db.execute("""
        SELECT AVG(rating), COUNT(*) FROM ratings
        WHERE master_id = ?
    """, (message.from_user.id,)).fetchone()

    average = f"{rating[0]:.1f}" if rating[0] else "Hozircha yo‘q"

    await message.answer(
        f"👤 {master['name']}\n\n"
        f"🔧 Kasb: {master['profession']}\n"
        f"📍 Hudud: {master['region']}, {master['district']}\n"
        f"📞 Telefon: {master['phone']}\n"
        f"📸 Ish namunalari: {count} ta\n"
        f"⭐ Reyting: {average}\n"
        f"👥 Baholar soni: {rating[1]}",
        reply_markup=main_menu()
    )


# =========================
# PORTFOLIO
# =========================

@dp.message(F.text.in_({"📸 Ishlarim", "📸 Ishlarimni joylash"}))
async def portfolio_start(message: Message, state: FSMContext):
    master = db.execute(
        "SELECT user_id FROM masters WHERE user_id = ?",
        (message.from_user.id,)
    ).fetchone()

    if not master:
        await message.answer(
            "Avval usta sifatida ro‘yxatdan o‘ting."
        )
        return

    await state.set_state(PortfolioState.upload)

    await message.answer(
        "📸 Ishlaringiz surat yoki videosini yuboring.\n\n"
        "Har bir fayl profilingizga qo‘shiladi.\n"
        "Tugatish uchun /done yuboring.\n"
        "Bekor qilish uchun /cancel yuboring.",
        reply_markup=cancel_keyboard()
    )


@dp.message(PortfolioState.upload, F.photo)
async def portfolio_photo(message: Message):
    db.execute("""
        INSERT INTO portfolio
        (master_id, file_id, file_type, caption)
        VALUES (?, ?, ?, ?)
    """, (
        message.from_user.id,
        message.photo[-1].file_id,
        "photo",
        message.caption
    ))
    db.commit()

    await message.answer("✅ Surat profilingizga qo‘shildi.")


@dp.message(PortfolioState.upload, F.video)
async def portfolio_video(message: Message):
    db.execute("""
        INSERT INTO portfolio
        (master_id, file_id, file_type, caption)
        VALUES (?, ?, ?, ?)
    """, (
        message.from_user.id,
        message.video.file_id,
        "video",
        message.caption
    ))
    db.commit()

    await message.answer("✅ Video profilingizga qo‘shildi.")


@dp.message(PortfolioState.upload, Command("done"))
async def portfolio_done(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "✅ Ish namunalari saqlandi!",
        reply_markup=main_menu()
    )


@dp.message(PortfolioState.upload)
async def portfolio_wrong(message: Message):
    await message.answer("Iltimos, surat yoki video yuboring.")


# =========================
# USTA QIDIRISH
# =========================

@dp.message(F.text == "🔍 Usta topish")
async def search_start(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Search.profession)

    await message.answer(
        "Qaysi kasb egasini qidiryapsiz?",
        reply_markup=cancel_keyboard()
    )


@dp.message(Search.profession)
async def search_profession(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Kasb nomini yozing.")
        return

    await state.update_data(profession=message.text.strip())
    await state.set_state(Search.region)

    await message.answer("Qaysi viloyatdan qidiramiz?")


@dp.message(Search.region)
async def search_region(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Viloyat nomini yozing.")
        return

    await state.update_data(region=message.text.strip())
    await state.set_state(Search.district)

    await message.answer(
        "Qaysi tuman yoki shahar? Barcha tumanlar uchun «Hammasi» deb yozing."
    )


@dp.message(Search.district)
async def search_district(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Tuman yoki shahar nomini yozing.")
        return

    data = await state.get_data()

    profession = data["profession"]
    region = data["region"]
    district = message.text.strip()

    if district.lower() in ("hammasi", "barchasi"):
        results = db.execute("""
            SELECT * FROM masters
            WHERE profession LIKE ? AND region LIKE ?
            LIMIT 20
        """, (f"%{profession}%", f"%{region}%")).fetchall()
    else:
        results = db.execute("""
            SELECT * FROM masters
            WHERE profession LIKE ?
            AND region LIKE ?
            AND district LIKE ?
            LIMIT 20
        """, (
            f"%{profession}%",
            f"%{region}%",
            f"%{district}%"
        )).fetchall()

    await state.clear()

    if not results:
        await message.answer(
            "😔 Hozircha mos usta topilmadi.",
            reply_markup=main_menu()
        )
        return

    await message.answer(
        f"🔎 {len(results)} ta usta topildi:"
    )

    for master in results:
        rating = db.execute("""
            SELECT AVG(rating), COUNT(*)
            FROM ratings WHERE master_id = ?
        """, (master["user_id"],)).fetchone()

        average = f"{rating[0]:.1f}" if rating[0] else "Yangi"

        await message.answer(
            f"👤 {master['name']}\n"
            f"🔧 Kasb: {master['profession']}\n"
            f"📍 {master['region']}, {master['district']}\n"
            f"⭐ Reyting: {average}",
            reply_markup=master_keyboard(master["user_id"])
        )

    await message.answer(
        "Qidiruv yakunlandi.",
        reply_markup=main_menu()
    )


# =========================
# USTA PROFILINI KO‘RISH
# =========================

@dp.callback_query(F.data.startswith("profile:"))
async def view_master_profile(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[1])

    master = db.execute("""
        SELECT * FROM masters WHERE user_id = ?
    """, (master_id,)).fetchone()

    if not master:
        await callback.answer("Profil topilmadi.", show_alert=True)
        return

    rating = db.execute("""
        SELECT AVG(rating), COUNT(*)
        FROM ratings WHERE master_id = ?
    """, (master_id,)).fetchone()

    average = f"{rating[0]:.1f}" if rating[0] else "Yangi"

    await callback.message.answer(
        f"👤 {master['name']}\n"
        f"🔧 Kasb: {master['profession']}\n"
        f"📍 {master['region']}, {master['district']}\n"
        f"⭐ Reyting: {average}\n"
        f"📞 Telefon: {master['phone']}\n\n"
        "📸 Ish namunalari:"
    )

    files = db.execute("""
        SELECT file_id, file_type, caption
        FROM portfolio
        WHERE master_id = ?
        ORDER BY id DESC
        LIMIT 20
    """, (master_id,)).fetchall()

    if not files:
        await callback.message.answer(
            "Hozircha ish namunalari yo‘q."
        )
    else:
        for item in files:
            if item["file_type"] == "photo":
                await callback.message.answer_photo(
                    item["file_id"],
                    caption=item["caption"]
                )
            elif item["file_type"] == "video":
                await callback.message.answer_video(
                    item["file_id"],
                    caption=item["caption"]
                )

    await callback.answer()


# =========================
# ALOQA SO‘RASH
# =========================

@dp.callback_query(F.data.startswith("ask:"))
async def request_contact(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[1])

    if master_id == callback.from_user.id:
        await callback.answer(
            "Bu sizning profilingiz.",
            show_alert=True
        )
        return

    master = db.execute(
        "SELECT user_id FROM masters WHERE user_id = ?",
        (master_id,)
    ).fetchone()

    if not master:
        await callback.answer("Usta topilmadi.", show_alert=True)
        return

    try:
        await bot.send_message(
            master_id,
            "📩 Yangi mijoz siz bilan bog‘lanmoqchi!\n\n"
            f"👤 Mijoz: {callback.from_user.full_name}\n"
            f"🆔 Telegram ID: {callback.from_user.id}\n"
            "Telegram orqali mijoz bilan bog‘lanishingiz mumkin."
        )

        await callback.answer(
            "✅ Aloqa so‘rovi ustaga yuborildi!",
            show_alert=True
        )

    except Exception:
        await callback.answer(
            "Ustaga xabar yuborilmadi.",
            show_alert=True
        )


# =========================
# BAHOLASH
# =========================

@dp.callback_query(F.data.startswith("rate:"))
async def rate_master(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[1])

    if master_id == callback.from_user.id:
        await callback.answer(
            "O‘zingizni baholay olmaysiz.",
            show_alert=True
        )
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{i} ⭐",
                    callback_data=f"rating:{master_id}:{i}"
                )
                for i in range(1, 6)
            ]
        ]
    )

    await callback.message.answer(
        "Ustaga 1 dan 5 gacha baho bering:",
        reply_markup=keyboard
    )

    await callback.answer()


@dp.callback_query(F.data.startswith("rating:"))
async def save_rating(callback: CallbackQuery):
    _, master_id, value = callback.data.split(":")
    master_id = int(master_id)
    value = int(value)

    if master_id == callback.from_user.id:
        await callback.answer("O‘zingizni baholay olmaysiz.")
        return

    db.execute("""
        INSERT INTO ratings (master_id, client_id, rating)
        VALUES (?, ?, ?)
        ON CONFLICT(master_id, client_id)
        DO UPDATE SET rating = excluded.rating
    """, (master_id, callback.from_user.id, value))

    db.commit()

    await callback.answer("⭐ Bahoyingiz saqlandi!", show_alert=True)


# =========================
# E'LON YARATISH
# =========================

async def begin_ad(message: Message, state: FSMContext, kind: str):
    await state.clear()
    await state.update_data(kind=kind)
    await state.set_state(AdState.title)

    await message.answer(
        "E’lon uchun qisqa sarlavha yozing:",
        reply_markup=cancel_keyboard()
    )


@dp.message(F.text == "📢 Ish e’lon qilish")
async def job_ad_start(message: Message, state: FSMContext):
    await begin_ad(message, state, "job")


@dp.message(F.text == "🔧 Xizmat e’lon qilish")
async def service_ad_start(message: Message, state: FSMContext):
    master = db.execute(
        "SELECT user_id FROM masters WHERE user_id = ?",
        (message.from_user.id,)
    ).fetchone()

    if not master:
        await message.answer(
            "Xizmat e’lon qilish uchun avval usta sifatida ro‘yxatdan o‘ting."
        )
        return

    await begin_ad(message, state, "service")


@dp.message(AdState.title)
async def ad_title(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Sarlavhani matn ko‘rinishida yozing.")
        return

    await state.update_data(title=message.text.strip())
    await state.set_state(AdState.profession)

    await message.answer("Qaysi kasb yoki xizmat yo‘nalishi?")


@dp.message(AdState.profession)
async def ad_profession(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Kasb nomini yozing.")
        return

    await state.update_data(profession=message.text.strip())
    await state.set_state(AdState.region)

    await message.answer("Qaysi viloyat?")


@dp.message(AdState.region)
async def ad_region(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Viloyat nomini yozing.")
        return

    await state.update_data(region=message.text.strip())
    await state.set_state(AdState.district)

    await message.answer("Qaysi tuman yoki shahar?")


@dp.message(AdState.district)
async def ad_district(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Tuman nomini yozing.")
        return

    await state.update_data(district=message.text.strip())
    await state.set_state(AdState.description)

    await message.answer(
        "E’lon haqida batafsil ma’lumot yozing.\n"
        "Masalan: ish hajmi, talablar yoki xizmat tafsilotlari."
    )


@dp.message(AdState.description)
async def ad_description(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Ma’lumotni matn ko‘rinishida yozing.")
        return

    data = await state.get_data()

    cursor = db.execute("""
        INSERT INTO ads
        (owner_id, kind, title, profession, region, district, description)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        message.from_user.id,
        data["kind"],
        data["title"],
        data["profession"],
        data["region"],
        data["district"],
        message.text.strip()
    ))

    db.commit()
    ad_id = cursor.lastrowid

    await state.clear()

    await message.answer(
        f"✅ E’loningiz joylashtirildi!\n\n"
        f"📌 {data['title']}\n"
        f"🔧 {data['profession']}\n"
        f"📍 {data['region']}, {data['district']}\n"
        f"📝 {message.text}",
        reply_markup=main_menu()
    )

    # Mos ustalarga yoki foydalanuvchilarga tarqatish
    if data["kind"] == "job":
        recipients = db.execute("""
            SELECT user_id FROM masters
            WHERE profession LIKE ? AND region LIKE ?
            AND user_id != ?
        """, (
            f"%{data['profession']}%",
            f"%{data['region']}%",
            message.from_user.id
        )).fetchall()
    else:
        recipients = db.execute("""
            SELECT user_id FROM users
            WHERE user_id != ?
            AND user_id NOT IN (SELECT user_id FROM masters)
        """, (message.from_user.id,)).fetchall()

    sent = 0

    for recipient in recipients:
        try:
            await bot.send_message(
                recipient["user_id"],
                f"📢 Yangi e’lon!\n\n"
                f"📌 {data['title']}\n"
                f"🔧 {data['profession']}\n"
                f"📍 {data['region']}, {data['district']}\n"
                f"📝 {message.text}\n\n"
                f"E’lon raqami: #{ad_id}",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[
                        InlineKeyboardButton(
                            text="📩 Bog‘lanish",
                            callback_data=f"adcontact:{ad_id}"
                        )
                    ]]
                )
            )
            sent += 1
        except Exception:
            logger.info("E'lon yuborilmadi: %s", recipient["user_id"])

    await message.answer(
        f"📨 E’lon {sent} ta mos foydalanuvchiga yuborildi."
    )


# =========================
# E'LONLARNI KO‘RISH
# =========================

@dp.message(F.text == "📋 E’lonlarni ko‘rish")
async def show_ads(message: Message):
    ads = db.execute("""
        SELECT * FROM ads
        WHERE active = 1
        ORDER BY id DESC
        LIMIT 20
    """).fetchall()

    if not ads:
        await message.answer(
            "Hozircha faol e’lonlar yo‘q.",
            reply_markup=main_menu()
        )
        return

    for ad in ads:
        kind = "📢 Ish kerak" if ad["kind"] == "job" else "🔧 Xizmat taklifi"

        keyboard_rows = [[
            InlineKeyboardButton(
                text="📩 Bog‘lanish",
                callback_data=f"adcontact:{ad['id']}"
            )
        ]]

        if ad["owner_id"] == message.from_user.id:
            keyboard_rows.append([
                InlineKeyboardButton(
                    text="🔒 E’lonni yopish",
                    callback_data=f"closead:{ad['id']}"
                )
            ])

        await message.answer(
            f"{kind}\n\n"
            f"📌 {ad['title']}\n"
            f"🔧 {ad['profession']}\n"
            f"📍 {ad['region']}, {ad['district']}\n"
            f"📝 {ad['description']}\n"
            f"🆔 E’lon: #{ad['id']}",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=keyboard_rows
            )
        )


# =========================
# E'LON EGASI BILAN BOG‘LANISH
# =========================

@dp.callback_query(F.data.startswith("adcontact:"))
async def ad_contact(callback: CallbackQuery):
    ad_id = int(callback.data.split(":")[1])

    ad = db.execute("""
        SELECT owner_id, title, active
        FROM ads WHERE id = ?
    """, (ad_id,)).fetchone()

    if not ad or not ad["active"]:
        await callback.answer(
            "Bu e’lon endi faol emas.",
            show_alert=True
        )
        return

    if ad["owner_id"] == callback.from_user.id:
        await callback.answer(
            "Bu sizning e’loningiz.",
            show_alert=True
        )
        return

    try:
        await bot.send_message(
            ad["owner_id"],
            f"📩 E’loningizga qiziqish bildirildi!\n\n"
            f"📌 {ad['title']}\n"
            f"👤 Qiziqqan shaxs: {callback.from_user.full_name}\n"
            f"🆔 Telegram ID: {callback.from_user.id}"
        )

        await callback.answer(
            "Aloqa so‘rovi yuborildi!",
            show_alert=True
        )
    except Exception:
        await callback.answer(
            "E’lon egasiga xabar yuborilmadi.",
            show_alert=True
        )


# =========================
# E'LONNI YOPISH
# =========================

@dp.callback_query(F.data.startswith("closead:"))
async def close_ad(callback: CallbackQuery):
    ad_id = int(callback.data.split(":")[1])

    cursor = db.execute("""
        UPDATE ads SET active = 0
        WHERE id = ? AND owner_id = ? AND active = 1
    """, (ad_id, callback.from_user.id))

    db.commit()

    if cursor.rowcount:
        await callback.answer(
            "✅ E’lon yopildi!",
            show_alert=True
        )
        await callback.message.edit_reply_markup(reply_markup=None)
    else:
        await callback.answer(
            "E’lon topilmadi yoki sizga tegishli emas.",
            show_alert=True
        )


# =========================
# LOYIHA HAQIDA
# =========================

@dp.message(F.text == "ℹ️ Loyiha haqida")
async def about(message: Message):
    await message.answer(
        "🇺🇿 KontaktTop\n\n"
        "Mijozlar va ustalarni birlashtiruvchi platforma.\n\n"
        "🔍 Kasb va hudud bo‘yicha usta qidirish.\n"
        "📸 Ustalar ish namunalarini ko‘rish.\n"
        "📢 Ish e’lonlarini joylashtirish.\n"
        "🔧 Xizmatlarni taklif qilish.\n"
        "⭐ Ustalarni baholash.\n\n"
        "KontaktTop — kerakli usta, kerakli joyda!",
        reply_markup=main_menu()
    )


# =========================
# BEKOR QILISH
# =========================

@dp.message(Command("cancel"))
@dp.message(F.text == "❌ Bekor qilish")
async def cancel(message: Message, state: FSMContext):
    await state.clear()

    await message.answer(
        "Amal bekor qilindi.",
        reply_markup=main_menu()
    )


@dp.message(Command("done"))
async def done_outside(message: Message, state: FSMContext):
    await message.answer(
        "Bu buyruq faqat ish namunalari yuklash vaqtida ishlaydi."
    )


# =========================
# WEBHOOK
# =========================

async def on_startup(app):
    webhook_url = f"{BASE_URL}{WEBHOOK_PATH}"

    await bot.set_webhook(
        url=webhook_url,
        drop_pending_updates=True
    )

    info = await bot.get_webhook_info()

    logger.info("Webhook o‘rnatildi: %s", info.url)


async def on_shutdown(app):
    await bot.delete_webhook()
    await bot.session.close()
    db.close()


app = web.Application()

SimpleRequestHandler(
    dispatcher=dp,
    bot=bot
).register(app, path=WEBHOOK_PATH)

setup_application(app, dp, bot=bot)

app.on_startup.append(on_startup)
app.on_shutdown.append(on_shutdown)


if __name__ == "__main__":
    web.run_app(
        app,
        host="0.0.0.0",
        port=PORT
    )
