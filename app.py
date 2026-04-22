import json, os, threading, asyncio
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (Application, CommandHandler, CallbackQueryHandler,
                           MessageHandler, filters, ContextTypes, ConversationHandler)

# ─── CONFIG ───────────────────────────────────────────────────────────────────
TOKEN     = "8735591318:AAFvGJlV9QotF8TimjOpaj3Ws8Fyqc-jFYk"
CHAT_ID   = "-1003910259602"
DATA_FILE = "data.json"
IMG_DIR   = "images"
PORT      = 8080

os.makedirs(IMG_DIR, exist_ok=True)

# ─── DATA ─────────────────────────────────────────────────────────────────────
def load():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)

def save(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ─── FLASK ────────────────────────────────────────────────────────────────────
web = Flask(__name__)
CORS(web)

@web.route("/")
@web.route("/underground-market.html")
def index():
    return send_from_directory(".", "underground-market.html")

@web.route("/api/data")
def api_data():
    return jsonify(load())

@web.route("/images/<path:filename>")
def serve_image(filename):
    return send_from_directory(IMG_DIR, filename)

def run_flask():
    web.run(port=PORT, use_reloader=False, debug=False)

# ─── BOT STATES ───────────────────────────────────────────────────────────────
(MENU, ITEMS_LIST, ITEM_DETAIL,
 EDIT_NAME, EDIT_DESC, EDIT_PRICE, EDIT_CAT, EDIT_STOCK, EDIT_PHOTO,
 ADD_NAME, ADD_ICON, ADD_DESC, ADD_PRICE, ADD_CAT, ADD_STOCK,
 PLACES_LIST, ADD_PLACE) = range(17)

UNLOCKED = set()

# ─── KEYBOARDS ────────────────────────────────────────────────────────────────
def main_kb():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("📦 Товары",       callback_data="items"),
        InlineKeyboardButton("📍 Места встречи", callback_data="places")
    ]])

def back_btn(cb):
    return InlineKeyboardButton("◀ Назад", callback_data=cb)

# ─── ENTRY ────────────────────────────────────────────────────────────────────
async def secret_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    UNLOCKED.add(update.effective_user.id)
    await update.message.reply_text("🔓 Добро пожаловать, продавец.", reply_markup=main_kb())
    return MENU

async def silence(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pass  # полная тишина для всех кто не ввёл секретную команду

# ─── MENU ─────────────────────────────────────────────────────────────────────
async def menu_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "items":  return await items_list(update, context)
    if q.data == "places": return await places_list(update, context)

# ─── ITEMS LIST ───────────────────────────────────────────────────────────────
async def items_list(update, context):
    data = load()
    rows = []
    for item in data["items"]:
        stock = item.get("stock", 0)
        rows.append([InlineKeyboardButton(
            f"{item['icon']} {item['name']} — {item['price']} | {stock} шт.",
            callback_data=f"i_{item['id']}"
        )])
    rows += [
        [InlineKeyboardButton("➕ Добавить товар", callback_data="add_item")],
        [back_btn("back_menu")]
    ]
    kb = InlineKeyboardMarkup(rows)
    await update.callback_query.edit_message_text("📦 Товары:", reply_markup=kb)
    return ITEMS_LIST

async def items_cb(update, context):
    q = update.callback_query
    await q.answer()
    if q.data == "back_menu":
        await q.edit_message_text("Выбери раздел:", reply_markup=main_kb())
        return MENU
    if q.data == "add_item":
        await q.edit_message_text("Введи название нового товара:")
        return ADD_NAME
    if q.data.startswith("i_"):
        context.user_data["eid"] = int(q.data[2:])
        return await item_detail_show(update, context, edit_fn=update.callback_query.edit_message_text)

# ─── ITEM DETAIL ──────────────────────────────────────────────────────────────
async def item_detail_show(update, context, edit_fn=None):
    eid = context.user_data["eid"]
    data = load()
    item = next(i for i in data["items"] if i["id"] == eid)
    stock = item.get("stock", 0)
    photo_status = "✅ есть" if item.get("photo") else "❌ нет"
    text = (
        f"<b>{item['icon']} {item['name']}</b>\n\n"
        f"🏷 Категория: <code>{item['category']}</code>\n"
        f"📝 Описание: {item['desc']}\n"
        f"💰 Цена: <code>{item['price']}</code>\n"
        f"📦 В наличии: <code>{stock} шт.</code>\n"
        f"🖼 Фото: {photo_status}"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Название",  callback_data="e_name"),
         InlineKeyboardButton("📝 Описание",  callback_data="e_desc")],
        [InlineKeyboardButton("💰 Цена",      callback_data="e_price"),
         InlineKeyboardButton("🏷 Категория", callback_data="e_cat")],
        [InlineKeyboardButton("📦 Наличие",   callback_data="e_stock"),
         InlineKeyboardButton("🖼 Фото",      callback_data="e_photo")],
        [InlineKeyboardButton("🗑 Удалить товар", callback_data="e_del")],
        [back_btn("back_items")]
    ])
    fn = edit_fn or update.message.reply_text
    await fn(text, reply_markup=kb, parse_mode="HTML")
    return ITEM_DETAIL

async def item_detail_cb(update, context):
    q = update.callback_query
    await q.answer()
    if q.data == "back_items":
        return await items_list(update, context)
    if q.data == "e_del":
        eid = context.user_data["eid"]
        data = load()
        data["items"] = [i for i in data["items"] if i["id"] != eid]
        save(data)
        await q.edit_message_text("🗑 Товар удалён.")
        return await items_list(update, context)
    prompts = {
        "e_name":  ("✏️ Введи новое название:",           EDIT_NAME),
        "e_desc":  ("📝 Введи новое описание:",           EDIT_DESC),
        "e_price": ("💰 Введи новую цену (напр. 1,500 ₽):", EDIT_PRICE),
        "e_cat":   ("🏷 Введи новую категорию:",          EDIT_CAT),
        "e_stock": ("📦 Введи количество в наличии:",     EDIT_STOCK),
        "e_photo": ("🖼 Отправь фото товара:",            EDIT_PHOTO),
    }
    if q.data in prompts:
        txt, state = prompts[q.data]
        await q.edit_message_text(txt)
        return state

# ─── EDIT FIELDS ──────────────────────────────────────────────────────────────
def edit_field(field):
    async def handler(update, context):
        eid = context.user_data["eid"]
        data = load()
        item = next(i for i in data["items"] if i["id"] == eid)
        val = update.message.text.strip()
        if field == "stock":
            try: val = int(val)
            except: val = 0
        item[field] = val
        save(data)
        await update.message.reply_text("✅ Сохранено.")
        return await item_detail_show(update, context, edit_fn=update.message.reply_text)
    return handler

async def edit_photo(update, context):
    if not update.message.photo:
        await update.message.reply_text("⚠ Отправь именно фото (не файл).")
        return EDIT_PHOTO
    eid = context.user_data["eid"]
    photo = update.message.photo[-1]
    file = await photo.get_file()
    fname = f"{eid}.jpg"
    await file.download_to_drive(os.path.join(IMG_DIR, fname))
    data = load()
    item = next(i for i in data["items"] if i["id"] == eid)
    item["photo"] = fname
    save(data)
    await update.message.reply_text("✅ Фото сохранено.")
    return await item_detail_show(update, context, edit_fn=update.message.reply_text)

# ─── ADD ITEM ─────────────────────────────────────────────────────────────────
async def ai_name(update, context):
    context.user_data["ni"] = {"name": update.message.text.strip()}
    await update.message.reply_text("Введи иконку (одно эмодзи, напр. 🔫):")
    return ADD_ICON

async def ai_icon(update, context):
    context.user_data["ni"]["icon"] = update.message.text.strip()
    await update.message.reply_text("Введи описание товара:")
    return ADD_DESC

async def ai_desc(update, context):
    context.user_data["ni"]["desc"] = update.message.text.strip()
    await update.message.reply_text("Введи цену (напр. 5,000 ₽):")
    return ADD_PRICE

async def ai_price(update, context):
    context.user_data["ni"]["price"] = update.message.text.strip()
    await update.message.reply_text("Введи категорию (напр. ОРУЖИЕ):")
    return ADD_CAT

async def ai_cat(update, context):
    context.user_data["ni"]["category"] = update.message.text.strip().upper()
    await update.message.reply_text("Введи количество в наличии (число):")
    return ADD_STOCK

async def ai_stock(update, context):
    try: stock = int(update.message.text.strip())
    except: stock = 0
    data = load()
    new_id = max((i["id"] for i in data["items"]), default=0) + 1
    new_item = {**context.user_data["ni"], "id": new_id, "stock": stock, "photo": None}
    data["items"].append(new_item)
    save(data)
    await update.message.reply_text(
        f"✅ Товар «{new_item['name']}» добавлен в каталог!",
        reply_markup=main_kb()
    )
    return MENU

# ─── PLACES ───────────────────────────────────────────────────────────────────
async def places_list(update, context):
    data = load()
    rows = []
    for idx, place in enumerate(data["places"]):
        rows.append([
            InlineKeyboardButton(place, callback_data="noop"),
            InlineKeyboardButton("🗑", callback_data=f"dp_{idx}")
        ])
    rows += [
        [InlineKeyboardButton("➕ Добавить место", callback_data="add_place")],
        [back_btn("back_menu")]
    ]
    kb = InlineKeyboardMarkup(rows)
    fn = (update.callback_query.edit_message_text
          if update.callback_query else update.message.reply_text)
    await fn("📍 Места встречи:", reply_markup=kb)
    return PLACES_LIST

async def places_cb(update, context):
    q = update.callback_query
    await q.answer()
    if q.data == "noop":     return PLACES_LIST
    if q.data == "back_menu":
        await q.edit_message_text("Выбери раздел:", reply_markup=main_kb())
        return MENU
    if q.data == "add_place":
        await q.edit_message_text("Введи название нового места встречи:")
        return ADD_PLACE
    if q.data.startswith("dp_"):
        idx = int(q.data[3:])
        data = load()
        removed = data["places"].pop(idx)
        save(data)
        await q.answer(f"Удалено: {removed}", show_alert=False)
        return await places_list(update, context)

async def add_place(update, context):
    data = load()
    data["places"].append(update.message.text.strip())
    save(data)
    await update.message.reply_text("✅ Место добавлено.")
    # показать обновлённый список
    class _FQ:
        callback_query = None
    u = _FQ()
    u.message = update.message
    u.callback_query = None
    return await places_list(u, context)

# ─── BOT MAIN ─────────────────────────────────────────────────────────────────
async def bot_main():
    application = Application.builder().token(TOKEN).build()

    TEXT = filters.TEXT & ~filters.COMMAND

    conv = ConversationHandler(
        entry_points=[CommandHandler("darkmarketseller", secret_cmd)],
        states={
            MENU:        [CallbackQueryHandler(menu_cb)],
            ITEMS_LIST:  [CallbackQueryHandler(items_cb)],
            ITEM_DETAIL: [CallbackQueryHandler(item_detail_cb)],
            EDIT_NAME:   [MessageHandler(TEXT,          edit_field("name"))],
            EDIT_DESC:   [MessageHandler(TEXT,          edit_field("desc"))],
            EDIT_PRICE:  [MessageHandler(TEXT,          edit_field("price"))],
            EDIT_CAT:    [MessageHandler(TEXT,          edit_field("category"))],
            EDIT_STOCK:  [MessageHandler(TEXT,          edit_field("stock"))],
            EDIT_PHOTO:  [MessageHandler(filters.PHOTO, edit_photo)],
            ADD_NAME:    [MessageHandler(TEXT, ai_name)],
            ADD_ICON:    [MessageHandler(TEXT, ai_icon)],
            ADD_DESC:    [MessageHandler(TEXT, ai_desc)],
            ADD_PRICE:   [MessageHandler(TEXT, ai_price)],
            ADD_CAT:     [MessageHandler(TEXT, ai_cat)],
            ADD_STOCK:   [MessageHandler(TEXT, ai_stock)],
            PLACES_LIST: [CallbackQueryHandler(places_cb)],
            ADD_PLACE:   [MessageHandler(TEXT, add_place)],
        },
        fallbacks=[MessageHandler(filters.ALL, silence)],
        per_user=True,
        allow_reentry=True,
    )

    application.add_handler(conv)
    application.add_handler(MessageHandler(filters.ALL, silence))

    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    print("🤖 Telegram бот запущен. Напиши /darkmarketseller боту.")
    await asyncio.Event().wait()

# ─── ENTRY POINT ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    t = threading.Thread(target=run_flask, daemon=True)
    t.start()
    print(f"🌐 Сайт запущен: http://localhost:{PORT}/underground-market.html")
    asyncio.run(bot_main())
