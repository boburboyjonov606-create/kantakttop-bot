
import os
import sqlite3
import asyncio
from aiohttp import web
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
)
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN sozlanmagan")

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Ma'lumotlar bazasi
db = sqlite3.connect("kontakttop.db")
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
db.commit()


class Register(StatesGroup):
    name = State()
    profession = State()
    region = State()
    district = State()
    phone = State()


class Search(StatesGroup):
    profession = State()
    region = State()


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Usta topish")],
            [KeyboardButton(text="📝 Usta sifatida ro‘yxatdan o‘tish")],
            [KeyboardButton(text="ℹ️ Loyiha haqida")]
        ],
        resize_keyboard=True
    )


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🇺🇿 Assalomu alaykum!\n\n"
        "KontaktTop platformasiga xush kelibsiz!\n\n"
        "Bu yerda O‘zbekiston bo‘ylab kerakli "
        "usta va mutaxassislarni topishingiz mumkin.",
        reply_markup=main_menu()
    )


@dp.message(F.text == "ℹ️ Loyiha haqida")
async def about(message: Message):
    await message.answer(
        "🇺🇿 KontaktTop — O‘zbekiston bo‘ylab "
        "ustalar va mutaxassislar platformasi.\n\n"
        "🔎 Kasb va hudud bo‘yicha qidiruv.\n"
        "📍 Viloyat va tuman tanlash.\n"
        "🤝 Mijoz va ustalarni bog‘lash."
    )


@dp.message(F.text == "📝 Usta sifatida ro‘yxatdan o‘tish")
async def register_start(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Register.name)
    await message.answer("Ism va familiyangizni yozing:")


@dp.message(Register.name)
async def register_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(Register.profession)
    await message.answer("Qaysi kasb egasisiz? Masalan: Elektrik")


@dp.message(Register.profession)
async def register_profession(message: Message, state: FSMContext):
    await state.update_data(profession=message.text)
    await state.set_state(Register.region)
    await message.answer("Qaysi viloyatda ishlaysiz?")


@dp.message(Register.region)
async def register_region(message: Message, state: FSMContext):
    await state.update_data(region=message.text)
    await state.set_state(Register.district)
    await message.answer("Qaysi tuman yoki shaharda ishlaysiz?")


@dp.message(Register.district)
async def register_district(message: Message, state: FSMContext):
    await state.update_data(district=message.text)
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
        "Telefon raqamingizni tugma orqali yuboring:",
        reply_markup=keyboard
    )


@dp.message(Register.phone, F.contact)
async def register_phone(message: Message, state: FSMContext):
    if message.contact.user_id != message.from_user.id:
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
        message.contact.phone_number
    ))
    db.commit()

    await state.clear()
    await message.answer(
        "✅ Ro‘yxatdan o‘tish muvaffaqiyatli!\n"
        "Profilingiz saqlandi.",
        reply_markup=main_menu()
    )


@dp.message(F.text == "🔍 Usta topish")
async def search_start(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Search.profession)
    await message.answer("Qaysi kasb egasini qidiryapsiz?")


@dp.message(Search.profession)
async def search_profession(message: Message, state: FSMContext):
    await state.update_data(profession=message.text)
    await state.set_state(Search.region)
    await message.answer("Qaysi viloyatdan qidiramiz?")


@dp.message(Search.region)
async def search_region(message: Message, state: FSMContext):
    data = await state.get_data()
    profession = data["profession"]
    region = message.text

    results = db.execute("""
    SELECT user_id, name, profession, region, district
    FROM masters
    WHERE profession LIKE ? AND region LIKE ?
    LIMIT 10
    """, (f"%{profession}%", f"%{region}%")).fetchall()

    await state.clear()

    if not results:
        await message.answer(
            "Afsuski, hozircha mos usta topilmadi.",
            reply_markup=main_menu()
        )
        return

    for user_id, name, job, area, district in results:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(
                    text="📩 Aloqa so‘rash",
                    callback_data=f"ask:{user_id}"
                )
            ]]
        )
        await message.answer(
            f"👤 {name}\n"
            f"🔧 Kasb: {job}\n"
            f"📍 {area}, {district}",
            reply_markup=keyboard
        )

    await message.answer(
        "Qidiruv yakunlandi.",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data.startswith("ask:"))
async def request_contact(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[1])

    if master_id == callback.from_user.id:
        await callback.answer("Bu sizning profilingiz.", show_alert=True)
        return

    try:
        await bot.send_message(
            master_id,
            "📩 Sizning xizmatingizga yangi mijoz qiziqish bildirdi.\n"
            f"Mijoz: {callback.from_user.full_name}\n"
            f"Telegram ID: {callback.from_user.id}\n"
            "U bilan Telegram orqali bog‘lanishingiz mumkin."
        )
        await callback.answer("So‘rovingiz ustaga yuborildi!")
    except Exception:
        await callback.answer(
            "So‘rov yuborilmadi. Keyinroq urinib ko‘ring.",
            show_alert=True
        )


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Amal bekor qilindi.",
        reply_markup=main_menu()
    )


WEBHOOK_PATH = "/webhook"


async def on_startup(app):
    base_url = os.getenv("RENDER_EXTERNAL_URL")
    if not base_url:
        raise RuntimeError("RENDER_EXTERNAL_URL sozlanmagan")

    await bot.set_webhook(f"{base_url}{WEBHOOK_PATH}")


app = web.Application()

SimpleRequestHandler(
    dispatcher=dp,
    bot=bot
).register(app, path=WEBHOOK_PATH)

setup_application(app, dp, bot=bot)

app.on_startup.append(on_startup)


if __name__ == "__main__":
    web.run_app(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", 10000))
    )



