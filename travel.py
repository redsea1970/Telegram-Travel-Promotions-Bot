import sqlite3
import requests
from bs4 import BeautifulSoup
import telebot
from telebot import types
import logging
import time

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Конфигурация бота (ЗАМЕНИТЕ ЭТИ ЗНАЧЕНИЯ!)
BOT_TOKEN = "7590906767:AAFqcyHzSJoOiexe1a8lscl447wTtsKAMt4"  # Получить у @BotFather
ADMIN_ID = 123456789  # Ваш Telegram ID (узнать у @userinfobot)

# Инициализация бота
try:
    bot = telebot.TeleBot(BOT_TOKEN)
    logger.info("Бот инициализирован")
except Exception as e:
    logger.error(f"Ошибка инициализации бота: {e}")
    exit(1)


# Инициализация базы данных
def init_db():
    conn = None
    try:
        conn = sqlite3.connect('travel_promotions.db')
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS promotions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                link TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        conn.commit()
        logger.info("База данных инициализирована")
    except Exception as e:
        logger.error(f"Ошибка инициализации БД: {e}")
    finally:
        if conn:
            conn.close()


# Улучшенный парсинг сайтов
def parse_website(url, item_selector, title_selector, link_attr='href', domain=None):
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        logger.info(f"Парсинг URL: {url}")
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, 'html.parser')
        promotions = []

        for item in soup.select(item_selector):
            try:
                title = item.select_one(title_selector).get_text(strip=True)
                link = item.get(link_attr, '')

                if not link.startswith('http'):
                    if domain:
                        link = f"{domain}{link if not link.startswith('/') else link}"
                    else:
                        link = f"{url}{link if not link.startswith('/') else link}"

                promotions.append({
                    'title': title,
                    'link': link,
                    'source': url.split('//')[1].split('/')[0]
                })
            except Exception as e:
                logger.warning(f"Ошибка парсинга элемента: {e}")
                continue

        return promotions
    except Exception as e:
        logger.error(f"Ошибка парсинга {url}: {e}")
        return []


# Парсинг конкретных сайтов
def parse_coral():
    return parse_website(
        url="https://www.coral.ru/poleznaya-informatsiya/offers/hot-offers/",
        item_selector=".hot-offers__item",
        title_selector=".hot-offers__title",
        domain="https://www.coral.ru"
    )


def parse_anex():
    return parse_website(
        url="https://anextour.ru/actions",
        item_selector=".promo-item",
        title_selector=".promo-item__title",
        domain="https://anextour.ru"
    )


def parse_sunmar():
    return parse_website(
        url="https://www.sunmar.ru/info-actions/",
        item_selector=".action-item",
        title_selector=".action-item__title",
        domain="https://www.sunmar.ru"
    )


# Обновление базы данных
def update_database():
    conn = None
    try:
        all_promotions = []
        all_promotions.extend(parse_coral())
        all_promotions.extend(parse_anex())
        all_promotions.extend(parse_sunmar())

        logger.info(f"Найдено предложений: {len(all_promotions)}")

        conn = sqlite3.connect('travel_promotions.db')
        cursor = conn.cursor()

        # Очищаем старые данные
        cursor.execute("DELETE FROM promotions")

        # Добавляем новые
        for promo in all_promotions:
            cursor.execute(
                "INSERT INTO promotions (title, link, source) VALUES (?, ?, ?)",
                (promo['title'], promo['link'], promo['source'])
            )

        conn.commit()
        return len(all_promotions)
    except Exception as e:
        logger.error(f"Ошибка обновления БД: {e}")
        return 0
    finally:
        if conn:
            conn.close()


# Получение предложений из базы
def get_promotions(limit=10):
    conn = None
    try:
        conn = sqlite3.connect('travel_promotions.db')
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, link, source 
            FROM promotions 
            ORDER BY created_at DESC 
            LIMIT ?
        """, (limit,))
        return cursor.fetchall()
    except Exception as e:
        logger.error(f"Ошибка получения предложений: {e}")
        return []
    finally:
        if conn:
            conn.close()


# Регистрация пользователя
def register_user(user):
    conn = None
    try:
        conn = sqlite3.connect('travel_promotions.db')
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO users (user_id, username, first_name, last_name)
            VALUES (?, ?, ?, ?)
        """, (user.id, user.username, user.first_name, user.last_name))
        conn.commit()
    except Exception as e:
        logger.error(f"Ошибка регистрации пользователя: {e}")
    finally:
        if conn:
            conn.close()


# Команда /start
@bot.message_handler(commands=['start'])
def send_welcome(message):
    register_user(message.from_user)

    # Создаем клавиатуру с командами
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row('/promo', '/help')
    if message.from_user.id == ADMIN_ID:
        markup.row('/update', '/stats')

    welcome_text = """
    ✈️ <b>Travel Deals Bot</b> ✈️

    Я собираю горящие туристические предложения с:
    - Coral Travel
    - Anex Tour
    - Sunmar

    Используйте кнопки ниже или команды:
    /promo - Показать горящие предложения
    /help - Помощь по боту
    """

    bot.send_message(
        message.chat.id,
        welcome_text,
        parse_mode='HTML',
        reply_markup=markup
    )


# Команда /help
@bot.message_handler(commands=['help'])
def send_help(message):
    help_text = """
    ℹ️ <b>Помощь по боту</b>

    <b>Основные команды:</b>
    /promo - Показать 10 горящих предложений
    /update - Обновить базу предложений (только для админа)
    /stats - Статистика (только для админа)

    Бот автоматически парсит сайты при запуске и по команде /update.
    """
    bot.send_message(message.chat.id, help_text, parse_mode='HTML')


# Команда /promo
@bot.message_handler(commands=['promo'])
def send_promotions(message):
    try:
        promotions = get_promotions(10)

        if not promotions:
            bot.send_message(
                message.chat.id,
                "⏳ В базе пока нет предложений. Попробуйте позже или запросите обновление.",
                reply_markup=types.ReplyKeyboardRemove()
            )
            return

        response = "🔥 <b>Горящие туристические предложения</b> 🔥\n\n"

        for idx, (_, title, link, source) in enumerate(promotions, 1):
            response += (
                f"{idx}. <b>{title}</b>\n"
                f"🔗 <a href='{link}'>Подробнее</a>\n"
                f"🏷️ Источник: {source}\n\n"
            )

        bot.send_message(
            message.chat.id,
            response,
            parse_mode='HTML',
            disable_web_page_preview=True,
            reply_markup=types.ReplyKeyboardRemove()
        )
    except Exception as e:
        logger.error(f"Ошибка отправки предложений: {e}")
        bot.send_message(
            message.chat.id,
            "⚠️ Произошла ошибка при получении предложений. Попробуйте позже.",
            reply_markup=types.ReplyKeyboardRemove()
        )


# Команда /update
@bot.message_handler(commands=['update'])
def handle_update(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(
            message.chat.id,
            "⛔ У вас нет прав для этой команды.",
            reply_markup=types.ReplyKeyboardRemove()
        )
        return

    msg = bot.send_message(
        message.chat.id,
        "🔄 Начинаю обновление базы данных...",
        reply_markup=types.ReplyKeyboardRemove()
    )

    try:
        count = update_database()
        if count > 0:
            bot.edit_message_text(
                f"✅ База обновлена! Добавлено {count} предложений.",
                message.chat.id,
                msg.message_id
            )
        else:
            bot.edit_message_text(
                "⚠️ Не удалось получить новые предложения. Проверьте логи.",
                message.chat.id,
                msg.message_id
            )
    except Exception as e:
        logger.error(f"Ошибка обновления: {e}")
        bot.edit_message_text(
            "❌ Ошибка при обновлении. Подробности в логах.",
            message.chat.id,
            msg.message_id
        )


# Команда /stats
@bot.message_handler(commands=['stats'])
def handle_stats(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(
            message.chat.id,
            "⛔ У вас нет прав для этой команды.",
            reply_markup=types.ReplyKeyboardRemove()
        )
        return

    conn = None
    try:
        conn = sqlite3.connect('travel_promotions.db')
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM promotions")
        total_promos = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]

        cursor.execute("SELECT source, COUNT(*) FROM promotions GROUP BY source")
        sources = cursor.fetchall()

        stats_text = f"""
📊 <b>Статистика бота</b>

Всего предложений: {total_promos}
Всего пользователей: {total_users}

<b>По источникам:</b>
"""
        for source, count in sources:
            stats_text += f"\n{source}: {count}"

        bot.send_message(
            message.chat.id,
            stats_text,
            parse_mode='HTML',
            reply_markup=types.ReplyKeyboardRemove()
        )
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        bot.send_message(
            message.chat.id,
            "❌ Ошибка при получении статистики",
            reply_markup=types.ReplyKeyboardRemove()
        )
    finally:
        if conn:
            conn.close()


# Инициализация и запуск
if __name__ == "__main__":
    try:
        init_db()

        # Первоначальное обновление базы
        if ADMIN_ID:
            logger.info("Выполняю первоначальное обновление базы...")
            update_count = update_database()
            logger.info(f"Первоначальное обновление завершено. Добавлено {update_count} предложений")

        logger.info("Запуск бота...")
        bot.infinity_polling()
    except Exception as e:
        logger.critical(f"Критическая ошибка: {e}")