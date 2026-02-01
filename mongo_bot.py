import os
import json
from datetime import datetime
from typing import Optional, Dict, Any, List
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from telegram.constants import ParseMode
import logging
from dotenv import load_dotenv

# Загрузить переменные из .env файла
load_dotenv()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Константы
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

class MongoDBManager:
    """Менеджер для работы с MongoDB"""
    
    def __init__(self, uri: str):
        self.client = MongoClient(uri)
        self.db = None
        self.collection = None
    
    def get_databases(self) -> List[str]:
        """Получить список всех БД"""
        try:
            return self.client.list_database_names()
        except PyMongoError as e:
            return []
    
    def select_database(self, db_name: str) -> bool:
        """Выбрать БД"""
        try:
            self.db = self.client[db_name]
            return True
        except PyMongoError:
            return False
    
    def create_database(self, db_name: str, collection_name: str = "default") -> bool:
        """Создать новую БД"""
        try:
            self.db = self.client[db_name]
            self.db[collection_name].insert_one({"_init": True})
            self.db[collection_name].delete_one({"_init": True})
            return True
        except PyMongoError:
            return False
    
    def delete_database(self, db_name: str) -> bool:
        """Удалить БД"""
        try:
            self.client.drop_database(db_name)
            return True
        except PyMongoError:
            return False
    
    def get_collections(self) -> List[str]:
        """Получить список коллекций текущей БД"""
        if not self.db:
            return []
        try:
            return self.db.list_collection_names()
        except PyMongoError:
            return []
    
    def select_collection(self, collection_name: str) -> bool:
        """Выбрать коллекцию"""
        if not self.db:
            return False
        try:
            self.collection = self.db[collection_name]
            return True
        except PyMongoError:
            return False
    
    def create_collection(self, collection_name: str) -> bool:
        """Создать коллекцию"""
        if not self.db:
            return False
        try:
            self.db.create_collection(collection_name)
            return True
        except PyMongoError:
            return False
    
    def delete_collection(self, collection_name: str) -> bool:
        """Удалить коллекцию"""
        if not self.db:
            return False
        try:
            self.db[collection_name].drop()
            return True
        except PyMongoError:
            return False
    
    def insert_document(self, data: Dict[str, Any]) -> Optional[str]:
        """Вставить документ"""
        if not self.collection:
            return None
        try:
            result = self.collection.insert_one(data)
            return str(result.inserted_id)
        except PyMongoError as e:
            return None
    
    def find_documents(self, query: Dict = None, limit: int = 10) -> List[Dict]:
        """Найти документы"""
        if not self.collection:
            return []
        try:
            query = query or {}
            docs = list(self.collection.find(query).limit(limit))
            for doc in docs:
                doc['_id'] = str(doc['_id'])
            return docs
        except PyMongoError:
            return []
    
    def update_document(self, doc_id: str, update_data: Dict) -> bool:
        """Обновить документ"""
        if not self.collection:
            return False
        try:
            from bson.objectid import ObjectId
            self.collection.update_one(
                {"_id": ObjectId(doc_id)},
                {"$set": update_data}
            )
            return True
        except PyMongoError:
            return False
    
    def delete_document(self, doc_id: str) -> bool:
        """Удалить документ"""
        if not self.collection:
            return False
        try:
            from bson.objectid import ObjectId
            result = self.collection.delete_one({"_id": ObjectId(doc_id)})
            return result.deleted_count > 0
        except PyMongoError:
            return False
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """Получить статистику коллекции"""
        if not self.collection:
            return {}
        try:
            return {
                "count": self.collection.count_documents({}),
                "indexes": len(self.collection.list_indexes())
            }
        except PyMongoError:
            return {}

# Глобальный менеджер
db_manager = MongoDBManager(MONGO_URI)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start"""
    keyboard = [
        [InlineKeyboardButton("📊 Базы данных", callback_data="list_dbs")],
        [InlineKeyboardButton("➕ Создать БД", callback_data="create_db")],
        [InlineKeyboardButton("❌ Удалить БД", callback_data="delete_db")],
        [InlineKeyboardButton("ℹ️ Справка", callback_data="help")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "🤖 *MongoDB Manager Bot*\n\n"
        "Добро пожаловать! Выберите действие:",
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def list_databases(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Список БД"""
    dbs = db_manager.get_databases()
    
    if not dbs:
        await update.callback_query.answer("Нет баз данных")
        return
    
    keyboard = [[InlineKeyboardButton(db, callback_data=f"select_db:{db}")] for db in dbs]
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_main")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.callback_query.edit_message_text(
        f"📊 *Базы данных ({len(dbs)}):*\n\n" + "\n".join(f"• {db}" for db in dbs),
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def select_database(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбрать БД"""
    db_name = update.callback_query.data.split(":")[1]
    
    if db_manager.select_database(db_name):
        collections = db_manager.get_collections()
        
        keyboard = [
            [InlineKeyboardButton("📋 Коллекции", callback_data="list_collections")],
            [InlineKeyboardButton("➕ Создать коллекцию", callback_data="create_collection")],
            [InlineKeyboardButton("❌ Удалить коллекцию", callback_data="delete_collection")],
            [InlineKeyboardButton("◀️ Назад", callback_data="list_dbs")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.callback_query.edit_message_text(
            f"✅ *Выбрана БД: {db_name}*\n\n"
            f"Коллекций: {len(collections)}",
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN
        )
        context.user_data["current_db"] = db_name
    else:
        await update.callback_query.answer("❌ Ошибка при выборе БД")

async def list_collections(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Список коллекций"""
    collections = db_manager.get_collections()
    
    if not collections:
        await update.callback_query.answer("Нет коллекций")
        return
    
    keyboard = [[InlineKeyboardButton(col, callback_data=f"select_col:{col}")] for col in collections]
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data=f"select_db:{context.user_data.get('current_db')}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.callback_query.edit_message_text(
        f"📋 *Коллекции ({len(collections)}):*\n\n" + "\n".join(f"• {col}" for col in collections),
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def select_collection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбрать коллекцию"""
    col_name = update.callback_query.data.split(":")[1]
    
    if db_manager.select_collection(col_name):
        stats = db_manager.get_collection_stats()
        
        keyboard = [
            [InlineKeyboardButton("📄 Документы", callback_data="view_documents")],
            [InlineKeyboardButton("➕ Добавить документ", callback_data="add_document")],
            [InlineKeyboardButton("🔍 Поиск", callback_data="search_documents")],
            [InlineKeyboardButton("❌ Удалить коллекцию", callback_data=f"delete_col:{col_name}")],
            [InlineKeyboardButton("◀️ Назад", callback_data="list_collections")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.callback_query.edit_message_text(
            f"✅ *Коллекция: {col_name}*\n\n"
            f"Документов: {stats.get('count', 0)}\n"
            f"Индексов: {stats.get('indexes', 0)}",
            reply_markup=reply_markup,
            parse_mode=ParseMode.MARKDOWN
        )
        context.user_data["current_collection"] = col_name
    else:
        await update.callback_query.answer("❌ Ошибка при выборе коллекции")

async def view_documents(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Просмотр документов"""
    docs = db_manager.find_documents(limit=5)
    
    if not docs:
        await update.callback_query.answer("Нет документов")
        return
    
    text = "📄 *Документы:*\n\n"
    for i, doc in enumerate(docs, 1):
        doc_str = json.dumps(doc, ensure_ascii=False, indent=2)[:200]
        text += f"{i}. `{doc_str}...`\n\n"
    
    keyboard = [
        [InlineKeyboardButton("🗑️ Удалить документ", callback_data="delete_document")],
        [InlineKeyboardButton("✏️ Редактировать", callback_data="edit_document")],
        [InlineKeyboardButton("◀️ Назад", callback_data=f"select_col:{context.user_data.get('current_collection')}")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.callback_query.edit_message_text(
        text,
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def add_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить документ"""
    await update.callback_query.edit_message_text(
        "📝 *Отправьте JSON документ:*\n\n"
        "Пример: `{\"name\": \"John\", \"age\": 30}`",
        parse_mode=ParseMode.MARKDOWN
    )
    context.user_data["waiting_for_json"] = True

async def create_database(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Создать БД"""
    await update.callback_query.edit_message_text(
        "📝 *Введите имя новой базы данных:*"
    )
    context.user_data["waiting_for_db_name"] = True

async def delete_database(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удалить БД"""
    dbs = db_manager.get_databases()
    keyboard = [[InlineKeyboardButton(db, callback_data=f"confirm_delete_db:{db}")] for db in dbs]
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_main")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.callback_query.edit_message_text(
        "❌ *Выберите БД для удаления:*",
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def confirm_delete_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение удаления БД"""
    db_name = update.callback_query.data.split(":")[1]
    keyboard = [
        [InlineKeyboardButton("✅ Да, удалить", callback_data=f"do_delete_db:{db_name}")],
        [InlineKeyboardButton("❌ Отмена", callback_data="delete_database")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.callback_query.edit_message_text(
        f"⚠️ *Вы уверены? Это удалит БД: {db_name}*",
        reply_markup=reply_markup,
        parse_mode=ParseMode.MARKDOWN
    )

async def do_delete_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выполнить удаление БД"""
    db_name = update.callback_query.data.split(":")[1]
    
    if db_manager.delete_database(db_name):
        await update.callback_query.edit_message_text(
            f"✅ *БД {db_name} успешно удалена*",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        await update.callback_query.edit_message_text(
            f"❌ *Ошибка при удалении БД {db_name}*",
            parse_mode=ParseMode.MARKDOWN
        )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений"""
    text = update.message.text
    
    if context.user_data.get("waiting_for_json"):
        try:
            data = json.loads(text)
            doc_id = db_manager.insert_document(data)
            if doc_id:
                await update.message.reply_text(
                    f"✅ *Документ добавлен*\n\nID: `{doc_id}`",
                    parse_mode=ParseMode.MARKDOWN
                )
            else:
                await update.message.reply_text("❌ Ошибка при добавлении документа")
        except json.JSONDecodeError:
            await update.message.reply_text("❌ Неверный JSON формат")
        finally:
            context.user_data["waiting_for_json"] = False
    
    elif context.user_data.get("waiting_for_db_name"):
        if db_manager.create_database(text):
            await update.message.reply_text(
                f"✅ *БД {text} создана*",
                parse_mode=ParseMode.MARKDOWN
            )
        else:
            await update.message.reply_text("❌ Ошибка при создании БД")
        context.user_data["waiting_for_db_name"] = False

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == "list_dbs":
        await list_databases(update, context)
    elif data == "create_db":
        await create_database(update, context)
    elif data == "delete_db":
        await delete_database(update, context)
    elif data == "help":
        await query.edit_message_text(
            "ℹ️ *Справка*\n\n"
            "Команды:\n"
            "• /start - Главное меню\n"
            "• /status - Статус подключения\n\n"
            "Функции:\n"
            "• Управление БД (создание, удаление)\n"
            "• Управление коллекциями\n"
            "• CRUD операции с документами\n"
            "• Поиск и фильтрация\n"
            "• Просмотр статистики",
            parse_mode=ParseMode.MARKDOWN
        )
    elif data.startswith("select_db:"):
        await select_database(update, context)
    elif data == "list_collections":
        await list_collections(update, context)
    elif data.startswith("select_col:"):
        await select_collection(update, context)
    elif data == "view_documents":
        await view_documents(update, context)
    elif data == "add_document":
        await add_document(update, context)
    elif data == "create_collection":
        await query.edit_message_text("📝 *Введите имя коллекции:*")
        context.user_data["waiting_for_collection_name"] = True
    elif data == "delete_database":
        await delete_database(update, context)
    elif data.startswith("confirm_delete_db:"):
        await confirm_delete_db(update, context)
    elif data.startswith("do_delete_db:"):
        await do_delete_db(update, context)
    elif data == "back_main":
        await start(update, context)

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Статус подключения"""
    try:
        db_manager.client.admin.command('ping')
        dbs = len(db_manager.get_databases())
        await update.message.reply_text(
            f"✅ *Статус: Подключено*\n\n"
            f"Баз данных: {dbs}\n"
            f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            parse_mode=ParseMode.MARKDOWN
        )
    except Exception as e:
        await update.message.reply_text(
            f"❌ *Ошибка подключения:*\n`{str(e)}`",
            parse_mode=ParseMode.MARKDOWN
        )

def main():
    """Запуск бота"""
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN не установлен")
        return
    
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчики команд
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    
    # Обработчик кнопок
    app.add_handler(CallbackQueryHandler(button_callback))
    
    # Обработчик текста
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    logger.info("🤖 Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
