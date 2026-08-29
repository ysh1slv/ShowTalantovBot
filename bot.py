from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, CommandHandler, filters, ContextTypes
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import datetime

# ===== НАСТРОЙКИ =====
TOKEN = "8849819705:AAG6eIh7Iuzlv4ZLn_fmuDhQt1A-YWXrG3I"  # Вставь сюда свой токен
OWNER_ID = 6247099848  # Вставь сюда свой Telegram ID (узнай у @userinfobot)

# Google Sheets настройки
GOOGLE_SHEETS_NAME = "Заявки Brawl Show"  # Название таблицы
CREDENTIALS_FILE = "credentials.json"  # Имя файла с ключом
# =====================

# Хранилища
user_map = {}
WAITING_COMMENT = {}

# ===== ПОДКЛЮЧЕНИЕ К GOOGLE SHEETS =====
def connect_google_sheets():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name(CREDENTIALS_FILE, scope)
    client = gspread.authorize(creds)
    
    try:
        sheet = client.open(GOOGLE_SHEETS_NAME).sheet1
    except:
        sheet = client.create(GOOGLE_SHEETS_NAME).sheet1
        # Добавляем заголовки
        sheet.append_row([
            "Дата", "Имя пользователя", "Username", "ID", "Текст/Описание", "Статус", "Решение"
        ])
    return sheet

# ===== СОХРАНЕНИЕ В ТАБЛИЦУ =====
async def save_to_google_sheets(update, context, status, decision):
    try:
        sheet = connect_google_sheets()
        user = update.effective_user
        msg = update.message
        
        # Определяем тип сообщения
        if msg and msg.text and not msg.text.startswith("/"):
            content = msg.text
        elif msg and msg.photo:
            content = f"Фото (file_id: {msg.photo[-1].file_id})"
        elif msg and msg.video:
            content = f"Видео (file_id: {msg.video.file_id})"
        else:
            content = "Сообщение без текста"
        
        # Добавляем строку
        sheet.append_row([
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            user.first_name or "Без имени",
            user.username or "Нет username",
            str(user.id),
            content,
            status,
            decision
        ])
        print("✅ Данные сохранены в Google Таблицу")
    except Exception as e:
        print(f"❌ Ошибка сохранения в Google Sheets: {e}")

# ===== ОСНОВНЫЕ ФУНКЦИИ =====
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.message

    if msg.text and msg.text.startswith("/start"):
        await msg.reply_text(
            "👋 Привет! Просто напиши мне своё сообщение или отправь фото/видео — "
            "и оно уйдёт организатору шоу талантов Brawl Stars!"
        )
        return

    # Если владелец отправляет комментарий
    if user.id == OWNER_ID and msg.reply_to_message:
        if WAITING_COMMENT.get(user.id):
            user_id = WAITING_COMMENT[user.id]
            comment = msg.text
            
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"📝 Сообщение от организатора:\n\n{comment}"
                )
                await msg.reply_text("✅ Комментарий отправлен участнику!")
                
                # Сохраняем комментарий в таблицу
                await save_to_google_sheets(update, context, "Комментарий отправлен", comment)
            except:
                await msg.reply_text("❌ Не удалось отправить комментарий.")
            
            WAITING_COMMENT.pop(user.id, None)
            return

    user_map[user.id] = user.id

    # Формируем сообщение для владельца
    if msg.text and not msg.text.startswith("/"):
        text = f"📩 Сообщение от @{user.username or user.first_name} (ID: {user.id}):\n\n{msg.text}"
        caption = None
    elif msg.photo:
        text = f"📸 Фото от @{user.username or user.first_name} (ID: {user.id})"
        caption = text
        text = None
    elif msg.video:
        text = f"🎬 Видео от @{user.username or user.first_name} (ID: {user.id})"
        caption = text
        text = None
    else:
        await msg.reply_text("Пока я принимаю только текст, фото и видео 😅")
        return

    # КНОПКИ (4 штуки)
    keyboard = [
        [
            InlineKeyboardButton("✅ Принять", callback_data=f"accept_{user.id}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{user.id}")
        ],
        [
            InlineKeyboardButton("📝 Комментарий", callback_data=f"comment_{user.id}"),
            InlineKeyboardButton("↩️ Отменить решение", callback_data=f"undo_{user.id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # Отправляем владельцу
    if msg.photo:
        await context.bot.send_photo(
            chat_id=OWNER_ID,
            photo=msg.photo[-1].file_id,
            caption=caption,
            reply_markup=reply_markup
        )
    elif msg.video:
        await context.bot.send_video(
            chat_id=OWNER_ID,
            video=msg.video.file_id,
            caption=caption,
            reply_markup=reply_markup
        )
    else:
        await context.bot.send_message(
            chat_id=OWNER_ID,
            text=text,
            reply_markup=reply_markup
        )

    await msg.reply_text("✅ Твоё сообщение отправлено организатору! Ответ придёт сюда.")
    
    # Сохраняем в Google Таблицу со статусом "Новая"
    await save_to_google_sheets(update, context, "Новая заявка", "Ожидает решения")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != OWNER_ID:
        await query.edit_message_text("⛔ Только организатор может это делать!")
        return

    parts = query.data.split("_")
    action = parts[0]
    user_id = int(parts[1])

    # ===== КНОПКА "КОММЕНТАРИЙ" =====
    if action == "comment":
        await query.edit_message_text(
            text=f"✏️ Напиши комментарий для участника (ID: {user_id}) в ответ на это сообщение.",
            reply_markup=None
        )
        WAITING_COMMENT[OWNER_ID] = user_id
        return

    # ===== КНОПКА "ОТМЕНИТЬ РЕШЕНИЕ" =====
    if action == "undo":
        current_text = query.message.caption or query.message.text
        
        if "✅ ПРИНЯТО" not in current_text and "❌ ОТКЛОНЕНО" not in current_text:
            await query.edit_message_text(
                text="ℹ️ Нет решения для отмены.",
                reply_markup=None
            )
            return
        
        # Восстанавливаем кнопки
        keyboard = [
            [
                InlineKeyboardButton("✅ Принять", callback_data=f"accept_{user_id}"),
                InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{user_id}")
            ],
            [
                InlineKeyboardButton("📝 Комментарий", callback_data=f"comment_{user_id}"),
                InlineKeyboardButton("↩️ Отменить решение", callback_data=f"undo_{user_id}")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        new_text = current_text.replace("\n\n✅ ПРИНЯТО 🎉", "").replace("\n\n❌ ОТКЛОНЕНО", "")
        
        if query.message.caption:
            await query.edit_message_caption(caption=new_text, reply_markup=reply_markup)
        else:
            await query.edit_message_text(text=new_text, reply_markup=reply_markup)
        
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="🔄 Решение по твоей заявке было отменено организатором. Ожидай нового решения."
            )
        except:
            pass
            
        await save_to_google_sheets(update, context, "Решение отменено", "Ожидает повторного решения")
        return

    # ===== ПРИНЯТИЕ/ОТКЛОНЕНИЕ =====
    current_text = query.message.caption or query.message.text
    
    if "✅ ПРИНЯТО" in current_text or "❌ ОТКЛОНЕНО" in current_text:
        await query.edit_message_text(
            text="⏳ Эта заявка уже обработана!",
            reply_markup=None
        )
        return

    if action == "accept":
        new_status = "✅ ПРИНЯТО 🎉"
        answer_text = "🎉 Поздравляем! Ты принят на шоу талантов Brawl Stars! Жди начала."
        status = "Принято"
    else:
        new_status = "❌ ОТКЛОНЕНО"
        answer_text = "😔 К сожалению, твоя заявка отклонена. Не расстраивайся, участвуй в следующем шоу!"
        status = "Отклонено"

    if query.message.caption:
        new_caption = query.message.caption + f"\n\n{new_status}"
        await query.edit_message_caption(caption=new_caption, reply_markup=None)
    else:
        new_text = query.message.text + f"\n\n{new_status}"
        await query.edit_message_text(text=new_text, reply_markup=None)

    try:
        await context.bot.send_message(chat_id=user_id, text=answer_text)
    except:
        pass
    
    await save_to_google_sheets(update, context, status, "Решение принято")

async def cancel_comment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == OWNER_ID:
        WAITING_COMMENT.pop(OWNER_ID, None)
        await update.message.reply_text("❌ Отправка комментария отменена.")

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", handle_message))
    app.add_handler(CommandHandler("cancel", cancel_comment))
    app.add_handler(MessageHandler(filters.ALL, handle_message))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("🤖 Бот запущен!")
    print(f"👤 Владелец: {OWNER_ID}")
    app.run_polling()

if __name__ == "__main__":
    main()