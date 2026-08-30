import os
import base64
import requests
import logging
import json
from pathlib import Path

# کتابخانه‌های تلگرام
from aiogram import Bot, Dispatcher, types, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.enums import ParseMode

# تنظیمات لاگ
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# فایل دیتابیس
DB_FILE = Path("users_db.json")

# وضعیت‌های ربات
class SubStates(StatesGroup):
    waiting_for_configs = State()

router = Router()

# ==================== توابع کمکی ====================

def load_db():
    """بارگذاری دیتابیس از فایل"""
    if DB_FILE.exists():
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_db(data):
    """ذخیره دیتابیس در فایل"""
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def create_or_update_gist(token, gist_id, content):
    """ساخت یا آپدیت گیست در گیت‌هاب"""
    url = "https://api.github.com/gists"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    data = {
        "description": "Subscription Link",
        "public": False,
        "files": {"sub.txt": {"content": content}}
    }
    
    try:
        if gist_id:
            # آپدیت گیست موجود
            response = requests.patch(f"{url}/{gist_id}", headers=headers, json=data, timeout=15)
        else:
            # ساخت گیست جدید
            response = requests.post(url, headers=headers, json=data, timeout=15)
        
        response.raise_for_status()
        result = response.json()
        return result['id'], result['files']['sub.txt']['raw_url']
    except Exception as e:
        logger.error(f"GitHub API Error: {e}")
        return None, None

# ==================== کیبوردها ====================

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ افزودن کانفیگ جدید", callback_data="add_config")],
        [InlineKeyboardButton(text="🔗 دریافت لینک ساب", callback_data="get_sub")],
        [InlineKeyboardButton(text="📋 مشاهده کانفیگ‌ها", callback_data="view_configs")],
        [InlineKeyboardButton(text="🗑 حذف همه کانفیگ‌ها", callback_data="delete_all")]
    ])

def back_button():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 بازگشت به منو", callback_data="back_to_menu")]
    ])

def sub_link_markup(raw_url):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔗 کپی لینک ساب", url=raw_url)],
        [InlineKeyboardButton(text="🔄 به‌روزرسانی ساب", callback_data="refresh_sub")],
        [InlineKeyboardButton(text="🔙 بازگشت به منو", callback_data="back_to_menu")]
    ])

# ==================== هندلرهای ربات ====================

@router.message(Command("start"))
async def cmd_start(message: types.Message):
    text = (
        "🌟 <b>به ربات سازنده ساب لینک خوش آمدید!</b>\n\n"
        "این ربات کانفیگ‌های شما را دریافت کرده و به یک لینک ساب دائمی تبدیل می‌کند.\n\n"
        "📌 <b>ویژگی‌ها:</b>\n"
        "• پشتیبانی از تمام پروتکل‌ها (vless, vmess, trojan, ss)\n"
        "• لینک ساب ثابت و دائمی\n"
        "• امکان افزودن و حذف کانفیگ\n"
        "• به‌روزرسانی خودکار\n\n"
        "از منوی زیر گزینه مورد نظر را انتخاب کنید:"
    )
    await message.answer(text, reply_markup=main_menu(), parse_mode=ParseMode.HTML)

@router.callback_query(lambda c: c.data == "back_to_menu")
async def back_to_menu(callback: types.CallbackQuery):
    text = "🌟 <b>منوی اصلی</b>\n\nاز گزینه‌های زیر استفاده کنید:"
    await callback.message.edit_text(text, reply_markup=main_menu(), parse_mode=ParseMode.HTML)
    await callback.answer()

@router.callback_query(lambda c: c.data == "add_config")
async def add_config(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(SubStates.waiting_for_configs)
    await callback.message.edit_text(
        "📝 <b>افزودن کانفیگ جدید</b>\n\n"
        "لطفاً کانفیگ‌های خود را ارسال کنید.\n\n"
        "⚠️ <b>نکات مهم:</b>\n"
        "• همه پروتکل‌ها پشتیبانی می‌شوند\n"
        "• می‌توانید چند کانفیگ را در یک پیام بفرستید\n"
        "• هر کانفیگ باید در یک خط باشد\n\n"
        "❌ برای لغو، /cancel را بزنید.",
        reply_markup=back_button(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@router.message(Command("cancel"))
async def cancel_handler(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        return
    await state.clear()
    await message.answer("❌ عملیات لغو شد.", reply_markup=main_menu())

@router.message(SubStates.waiting_for_configs)
async def process_configs(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ لطفاً فقط متن کانفیگ‌ها را بفرستید.")
        return
    
    # پیام لودینگ
    loading_msg = await message.answer(
        "⏳ <b>در حال پردازش...</b>\n\nلطفاً صبر کنید.",
        parse_mode=ParseMode.HTML
    )
    
    user_id = str(message.from_user.id)
    db = load_db()
    
    # ساخت کاربر جدید اگر وجود نداشت
    if user_id not in db:
        db[user_id] = {"configs": [], "gist_id": None}
    
    # افزودن کانفیگ‌های جدید
    new_configs = [line.strip() for line in message.text.strip().split('\n') if line.strip()]
    db[user_id]["configs"].extend(new_configs)
    
    # رمزگذاری Base64
    all_configs_text = '\n'.join(db[user_id]["configs"])
    encoded_sub = base64.b64encode(all_configs_text.encode('utf-8')).decode('utf-8')
    
    # دریافت توکن گیت‌هاب
    gh_token = os.getenv("GITHUB_TOKEN")
    if not gh_token:
        await loading_msg.edit_text("❌ خطای سرور: توکن گیت‌هاب تنظیم نشده است.")
        await state.clear()
        return
    
    # ساخت یا آپدیت گیست
    gist_id, raw_url = create_or_update_gist(gh_token, db[user_id]["gist_id"], encoded_sub)
    
    if gist_id and raw_url:
        db[user_id]["gist_id"] = gist_id
        save_db(db)
        
        success_text = (
            f"✅ <b>کانفیگ‌ها با موفقیت ذخیره شدند!</b>\n\n"
            f"📊 تعداد کل کانفیگ‌ها: {len(db[user_id]['configs'])}\n"
            f"🆕 کانفیگ‌های جدید: {len(new_configs)}\n\n"
            f"لینک ساب شما:\n<code>{raw_url}</code>\n\n"
            f"این لینک را در کلاینت خود (v2rayNG, Streisand, Shadowrocket) وارد کنید."
        )
        await loading_msg.edit_text(
            success_text,
            reply_markup=sub_link_markup(raw_url),
            parse_mode=ParseMode.HTML
        )
    else:
        await loading_msg.edit_text("❌ خطا در ارتباط با گیت‌هاب. لطفاً دوباره تلاش کنید.")
    
    await state.clear()

@router.callback_query(lambda c: c.data == "get_sub")
async def get_sub(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    db = load_db()
    
    if user_id not in db or not db[user_id].get("gist_id"):
        await callback.message.edit_text(
            "⚠️ <b>شما هنوز کانفیگی ثبت نکرده‌اید!</b>\n\nلطفاً ابتدا کانفیگ‌های خود را اضافه کنید.",
            reply_markup=back_button(),
            parse_mode=ParseMode.HTML
        )
        await callback.answer()
        return
    
    gh_token = os.getenv("GITHUB_TOKEN")
    gist_id = db[user_id]["gist_id"]
    
    try:
        headers = {
            "Authorization": f"token {gh_token}",
            "Accept": "application/vnd.github.v3+json"
        }
        response = requests.get(f"https://api.github.com/gists/{gist_id}", headers=headers, timeout=10)
        response.raise_for_status()
        raw_url = response.json()['files']['sub.txt']['raw_url']
        
        text = (
            f"🔗 <b>لینک ساب شما:</b>\n\n"
            f"<code>{raw_url}</code>\n\n"
            f"📊 تعداد کانفیگ‌ها: {len(db[user_id]['configs'])}\n\n"
            f"این لینک را در کلاینت خود وارد کنید."
        )
        await callback.message.edit_text(
            text,
            reply_markup=sub_link_markup(raw_url),
            parse_mode=ParseMode.HTML
        )
    except Exception as e:
        logger.error(f"Error getting gist: {e}")
        await callback.message.edit_text(
            "❌ خطا در دریافت لینک ساب. لطفاً دوباره تلاش کنید.",
            reply_markup=back_button(),
            parse_mode=ParseMode.HTML
        )
    
    await callback.answer()

@router.callback_query(lambda c: c.data == "view_configs")
async def view_configs(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    db = load_db()
    
    if user_id not in db or not db[user_id]["configs"]:
        await callback.message.edit_text(
            "📭 <b>شما هیچ کانفیگی ثبت نکرده‌اید.</b>",
            reply_markup=back_button(),
            parse_mode=ParseMode.HTML
        )
        await callback.answer()
        return
    
    configs = db[user_id]["configs"]
    text = f"📋 <b>لیست کانفیگ‌های شما:</b>\n\n📊 تعداد: {len(configs)}\n\n"
    
    # نمایش 5 کانفیگ اول
    for i, config in enumerate(configs[:5], 1):
        short_config = config[:50] + "..." if len(config) > 50 else config
        text += f"{i}. <code>{short_config}</code>\n"
    
    if len(configs) > 5:
        text += f"\n... و {len(configs) - 5} کانفیگ دیگر"
    
    await callback.message.edit_text(text, reply_markup=back_button(), parse_mode=ParseMode.HTML)
    await callback.answer()

@router.callback_query(lambda c: c.data == "delete_all")
async def delete_all(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    db = load_db()
    
    if user_id in db:
        del db[user_id]
        save_db(db)
    
    await callback.message.edit_text(
        "✅ <b>همه کانفیگ‌های شما حذف شدند.</b>",
        reply_markup=back_button(),
        parse_mode=ParseMode.HTML
    )
    await callback.answer()

@router.callback_query(lambda c: c.data == "refresh_sub")
async def refresh_sub(callback: types.CallbackQuery):
    await callback.answer("🔄 لطفاً در کلاینت خود دکمه به‌روزرسانی را بزنید.", show_alert=True)

# ==================== اجرای اصلی ====================

async def main():
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is not set in environment variables!")
        return
    
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    
    logger.info("Bot is starting...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")
