#!/usr/bin/env python3
import telebot
import traceback
import logging
import sys
import signal
import time
import threading
import os
from datetime import datetime, timedelta
from config import TOKEN, ADMIN_IDS, DB_PATH
from database import Database
from events import EventManager
from keyboards import main_ikb

# Импорты систем
from inventory_system import InventorySystem
from inventory import InventoryHandlers
from cell_system import CellSystem
from cell import CellHandlers
from health_system import HealthSystem
from buffs import BuffSystem
from economy import EconomyHandlers
from gang import GangHandlers
from minigames import MinigamesHandlers
from transfers import TransfersHandlers
from base import BaseHandlers
from quests import QuestSystem
from economy_manager import EconomyManager
from downloader import download_from_url, cleanup_file  # Импортируем новый модуль
from utils import now, rank_name, format_number

# ========== НАСТРОЙКА ЛОГИРОВАНИЯ ==========
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ========== ИНИЦИАЛИЗАЦИЯ БОТА И БД ==========
logger.info("🚀 Инициализация ГУЛАГ бота...")

try:
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # Используем DB_PATH из config.py
    db_path = DB_PATH
    logger.info(f"📁 Текущая директория: {current_dir}")
    logger.info(f"🗄️ Путь к БД: {db_path}")
    
    # Создаём папку для временных файлов, если её нет
    temp_dir = "temp_downloads"
    os.makedirs(temp_dir, exist_ok=True)
    
    db = Database(db_path)
    
    bot = telebot.TeleBot(
        TOKEN,
        threaded=True,
        num_threads=4,
        skip_pending=True,
        parse_mode='HTML'
    )
    
    bot_info = bot.get_me()
    logger.info(f"🤖 Бот: @{bot_info.username} (ID: {bot_info.id})")
    
except Exception as e:
    logger.error(f"❌ Критическая ошибка инициализации: {e}")
    traceback.print_exc()
    sys.exit(1)

# ========== КЛАСС ДЛЯ АВТОУДАЛЕНИЯ СООБЩЕНИЙ ==========
class AutoDeleteBot:
    def __init__(self, bot, schedule_func):
        self.bot = bot
        self.schedule = schedule_func

    def send_message(self, chat_id, text, **kwargs):
        msg = self.bot.send_message(chat_id, text, **kwargs)
        self.schedule(chat_id, msg.message_id)
        return msg

    def send_photo(self, chat_id, photo, caption=None, **kwargs):
        msg = self.bot.send_photo(chat_id, photo, caption=caption, **kwargs)
        self.schedule(chat_id, msg.message_id)
        return msg

    def __getattr__(self, name):
        return getattr(self.bot, name)

# ========== АВТОУДАЛЕНИЕ СООБЩЕНИЙ ==========
pending_messages = []
messages_lock = threading.Lock()

def schedule_message_deletion(chat_id, message_id, delay=21600):
    with messages_lock:
        pending_messages.append((chat_id, message_id, time.time() + delay))

def auto_delete_worker():
    while True:
        time.sleep(5)
        try:
            with messages_lock:
                now_time = time.time()
                to_delete = [m for m in pending_messages if m[2] <= now_time]
                for chat_id, msg_id, _ in to_delete:
                    try:
                        bot_with_auto.delete_message(chat_id, msg_id)
                    except Exception:
                        pass
                pending_messages[:] = [m for m in pending_messages if m[2] > now_time]
        except Exception as e:
            logger.error(f"Ошибка в auto_delete_worker: {e}")

bot_with_auto = AutoDeleteBot(bot, schedule_message_deletion)

# ========== ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ==========
chat_systems = {}
chat_systems_lock = threading.Lock()
is_running = True
user_last_command = {}

# ========== ОБРАБОТЧИКИ СИГНАЛОВ ==========
def signal_handler(signum, frame):
    global is_running
    logger.info(f"Получен сигнал {signum}, завершаем работу...")
    is_running = False

def cleanup():
    logger.info("Начало очистки ресурсов...")
    # Очищаем временные папки
    try:
        temp_dir = "temp_downloads"
        if os.path.exists(temp_dir):
            for file in os.listdir(temp_dir):
                try:
                    os.remove(os.path.join(temp_dir, file))
                except:
                    pass
    except Exception as e:
        logger.error(f"Ошибка при очистке temp папки: {e}")
    
    try:
        with chat_systems_lock:
            for chat_id, systems in list(chat_systems.items()):
                try:
                    if hasattr(systems, 'event_manager'):
                        systems.event_manager.stop()
                    if hasattr(systems, 'base_handlers'):
                        systems.base_handlers.cleanup()
                except Exception as e:
                    logger.error(f"Ошибка остановки систем для чата {chat_id}: {e}")
            chat_systems.clear()
        if db:
            db.close()
        logger.info("Ресурсы очищены")
    except Exception as e:
        logger.error(f"Ошибка при очистке: {e}")

def get_user(user_id, chat_id, full_name, username=""):
    return db.get_or_create_user(user_id, chat_id, full_name, username)

# ========== КЛАСС ДЛЯ ХРАНЕНИЯ ВСЕХ СИСТЕМ ЧАТА ==========
class ChatSystems:
    def __init__(self, chat_id):
        self.chat_id = chat_id
        self.bot = bot_with_auto
        self.db = db
        self.economy_manager = None
        self.event_manager = None
        self._init_systems()
        logger.info(f"✅ Все системы для чата {chat_id} инициализированы")
    
    def _init_systems(self):
        # 1. Базовые системы
        self.buff_system = BuffSystem(self.db)
        self.health_system = HealthSystem(self.db)
        self.quest_system = QuestSystem(self.db)
        self.quest_system.set_bot(self.bot)
        
        # 1.5. Экономическая система
        self.economy_manager = EconomyManager(self.db, self.chat_id)
        
        # 2. Системы, зависящие от базовых
        self.inventory_system = InventorySystem(self.bot, self.db, self.buff_system)
        self.cell_system = CellSystem(self.bot, self.db, self.buff_system)
        
        # 3. Обработчики
        self.inventory_handlers = InventoryHandlers(self.bot, self.inventory_system)
        self.cell_handlers = CellHandlers(self.bot, self.db, self.cell_system, self.health_system, self.buff_system)
        self.economy_handlers = EconomyHandlers(self.bot, self.db, self.buff_system, self.health_system)
        self.gang_handlers = GangHandlers(self.bot, self.db, self.buff_system, self.health_system)
        self.minigames_handlers = MinigamesHandlers(self.bot, self.db, self.health_system)
        self.transfers_handlers = TransfersHandlers(self.bot, self.db)
        
        # 4. Базовый обработчик
        self.base_handlers = BaseHandlers(self.bot, self.db, self.chat_id, self.event_manager)
        
        # 5. Сначала передаём ссылки на системы
        self.base_handlers.set_inventory_system(self.inventory_system)
        self.base_handlers.set_cell_system(self.cell_system)
        self.base_handlers.set_health_system(self.health_system)
        self.base_handlers.set_buff_system(self.buff_system)
        self.base_handlers.set_economy_manager(self.economy_manager)
        
        # 6. Присваиваем обработчики в base_handlers
        self.base_handlers.inventory_handlers = self.inventory_handlers
        self.base_handlers.cell_handlers = self.cell_handlers
        self.base_handlers.economy_handlers = self.economy_handlers
        self.base_handlers.gang_handlers = self.gang_handlers
        self.base_handlers.minigames_handlers = self.minigames_handlers
        self.base_handlers.transfers_handlers = self.transfers_handlers
        
        # 7. Устанавливаем ОБРАТНЫЕ ссылки из обработчиков на base_handlers
        self.inventory_handlers.base_handlers = self.base_handlers
        self.cell_handlers.base_handlers = self.base_handlers
        self.economy_handlers.base_handlers = self.base_handlers
        self.gang_handlers.base_handlers = self.base_handlers
        self.minigames_handlers.base_handlers = self.base_handlers
        self.transfers_handlers.base_handlers = self.base_handlers
        
        # 8. Передаём economy_manager во все обработчики, которым он нужен
        self.economy_handlers.economy_manager = self.economy_manager
        self.minigames_handlers.economy_manager = self.economy_manager
        self.cell_handlers.cell_system.economy_manager = self.economy_manager
        self.gang_handlers.economy_manager = self.economy_manager
        self.inventory_system.economy_manager = self.economy_manager
        
        # 9. Создаём EventManager ПОСЛЕ того, как chat_systems уже существует
        self.event_manager = EventManager(self.bot, self.db, self.chat_id, chat_systems)
        
        # 10. Передаём quest_system
        self.base_handlers.set_quest_system(self.quest_system)
        
        # 11. Связываем cell_handlers с cell_system и передаём quest_system
        self.cell_handlers.cell_system.quest_system = self.quest_system
        
        # 12. Передаём quest_system в остальные системы
        self.health_system.quest_system = self.quest_system
        self.economy_handlers.quest_system = self.quest_system
        self.minigames_handlers.quest_system = self.quest_system
        
        # 13. Передаём inventory_system в economy_handlers для аукциона
        self.economy_handlers.inventory_system = self.inventory_system
    
    def get_base_handlers(self):
        return self.base_handlers

def get_chat_systems(chat_id):
    with chat_systems_lock:
        if chat_id not in chat_systems:
            chat_systems[chat_id] = ChatSystems(chat_id)
        return chat_systems[chat_id]

# ========== ФУНКЦИЯ ПРОВЕРКИ АДМИНА ==========
def is_admin(user_id):
    """Проверяет, является ли пользователь админом"""
    return user_id in ADMIN_IDS or user_id == 1682564041

# ========== АДМИНСКИЕ КОМАНДЫ ==========

@bot_with_auto.message_handler(commands=["add_cigs"])
def add_cigs(m):
    """Админская команда: выдать сигареты игроку
    Использование: /add_cigs @username сумма
    или: /add_cigs ID сумма
    """
    if not is_admin(m.from_user.id):
        bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
        return
    
    args = m.text.split()
    if len(args) != 3:
        bot_with_auto.send_message(
            m.chat.id,
            "❌ Неправильный формат. Используй:\n"
            "/add_cigs @username сумма\n"
            "/add_cigs ID сумма"
        )
        return
    
    try:
        amount = int(args[2])
        if amount <= 0:
            bot_with_auto.send_message(m.chat.id, "❌ Сумма должна быть больше 0!")
            return
        
        # Определяем целевого пользователя
        target_id = None
        target_identifier = args[1]
        
        if target_identifier.startswith('@'):
            # Поиск по username
            username = target_identifier[1:].lower()
            users = db.execute(
                "SELECT user_id FROM users WHERE LOWER(username)=? AND chat_id=?",
                (username, m.chat.id),
                fetch_all=True
            )
            if not users:
                bot_with_auto.send_message(m.chat.id, f"❌ Пользователь {target_identifier} не найден в этом чате!")
                return
            target_id = users[0]['user_id']
        else:
            # Поиск по ID
            try:
                target_id = int(target_identifier)
            except ValueError:
                bot_with_auto.send_message(m.chat.id, "❌ Некорректный ID или username!")
                return
        
        # Получаем пользователя
        target_user = db.get_user(target_id, m.chat.id)
        if not target_user:
            bot_with_auto.send_message(m.chat.id, f"❌ Пользователь с ID {target_id} не найден!")
            return
        
        # Выдаём сигареты
        with db.transaction() as conn:
            db.update_user(
                target_id, 
                m.chat.id, 
                conn=conn,
                cigarettes=target_user['cigarettes'] + amount
            )
            db.log_transaction(
                m.chat.id,
                0,
                target_id,
                amount,
                "admin_add",
                conn=conn
            )
            db.log_event(
                m.chat.id,
                target_id,
                "admin_add",
                f"Админ {m.from_user.id} выдал {amount}🚬",
                conn=conn
            )
        
        updated_user = db.get_user(target_id, m.chat.id)
        bot_with_auto.send_message(
            m.chat.id,
            f"✅ Выдано {amount}🚬 пользователю {target_user['name']}\n"
            f"💰 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
        )
        
    except ValueError:
        bot_with_auto.send_message(m.chat.id, "❌ Сумма должна быть числом!")
    except Exception as e:
        logger.error(f"Ошибка в add_cigs: {e}")
        bot_with_auto.send_message(m.chat.id, f"❌ Ошибка: {str(e)[:50]}")

@bot_with_auto.message_handler(commands=["force_daily"])
def force_daily(m):
    """Админская команда: принудительный запуск ежедневного пересчёта"""
    if not is_admin(m.from_user.id):
        bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
        return
    
    chat_id = m.chat.id
    systems = get_chat_systems(chat_id)
    
    if not hasattr(systems, 'economy_manager') or not systems.economy_manager:
        bot_with_auto.send_message(chat_id, "❌ Экономическая система недоступна")
        return
    
    try:
        # Отправляем сообщение о начале
        msg = bot_with_auto.send_message(chat_id, "🔄 Запуск ежедневного пересчёта...")
        
        # Выполняем пересчёт
        systems.economy_manager.daily_update()
        
        # Получаем обновлённые данные для отчёта
        economy = systems.economy_manager
        balances = economy.treasury.get_all_balances()
        
        report = (
            f"✅ Ежедневный пересчёт выполнен!\n\n"
            f"🏛️ Округ: {format_number(balances.get('district', 0))}🚬\n"
            f"🏦 Тюрьма: {format_number(balances.get('prison', 0))}🚬\n"
            f"🎮 Игровая: {format_number(balances.get('game', 0))}🚬\n"
            f"💀 Блатная: {format_number(balances.get('blatskaya', 0))}🚬\n\n"
            f"📦 Ресурсы на складе:\n"
        )
        
        for resource in RESOURCE_TYPES:
            quantity = economy.resource.get_quantity(resource)
            price = economy.resource.get_price(resource)
            report += f"  {resource}: {quantity} шт. (цена {price}🚬)\n"
        
        # Обновляем сообщение
        bot_with_auto.edit_message_text(
            report,
            chat_id,
            msg.message_id
        )
        
    except Exception as e:
        logger.error(f"Ошибка в force_daily: {e}")
        bot_with_auto.send_message(chat_id, f"❌ Ошибка: {str(e)[:50]}")

@bot_with_auto.message_handler(commands=["force_event"])
def force_event(m):
    """Админская команда: принудительный запуск глобального события"""
    if not is_admin(m.from_user.id):
        bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
        return
    
    chat_id = m.chat.id
    systems = get_chat_systems(chat_id)
    
    if not hasattr(systems, 'event_manager') or not systems.event_manager:
        bot_with_auto.send_message(chat_id, "❌ Система событий недоступна")
        return
    
    try:
        # Отправляем сообщение о начале
        msg = bot_with_auto.send_message(chat_id, "🌋 Запуск глобального события...")
        
        # Запускаем событие с force=True (всегда происходит)
        systems.event_manager.trigger_global_event(force=True)
        
        # Обновляем сообщение
        bot_with_auto.edit_message_text(
            "✅ Глобальное событие запущено!",
            chat_id,
            msg.message_id
        )
        
    except Exception as e:
        logger.error(f"Ошибка в force_event: {e}")
        bot_with_auto.send_message(chat_id, f"❌ Ошибка: {str(e)[:50]}")

@bot_with_auto.message_handler(commands=["economy_stats"])
def economy_stats(m):
    """Админская команда: подробная статистика экономики"""
    if not is_admin(m.from_user.id):
        bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
        return
    
    chat_id = m.chat.id
    systems = get_chat_systems(chat_id)
    
    if not hasattr(systems, 'economy_manager') or not systems.economy_manager:
        bot_with_auto.send_message(chat_id, "❌ Экономическая система недоступна")
        return
    
    try:
        economy = systems.economy_manager
        
        # 1. Балансы всех казён
        balances = economy.treasury.get_all_balances()
        district_reserve = economy.treasury.get_reserve()
        
        # 2. Фонды
        prison_balance = balances.get('prison', 0)
        salary_max = economy.salary.daily_fund
        salary_available = economy.salary.get_available_fund()
        bonus_max = economy.bonus.max_fund
        bonus_available = economy.bonus.get_available_fund()
        shop_budget_max = economy.get_shop_budget_max()
        
        # 3. Ресурсы
        resources = {}
        for resource in RESOURCE_TYPES:
            resources[resource] = {
                'quantity': economy.resource.get_quantity(resource),
                'price': economy.resource.get_price(resource)
            }
        
        # 4. Статистика продаж за последние 7 дней
        sales_stats = {}
        for i in range(7):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            sales = economy.market.get_sales_stats(date)
            if sales:
                sales_stats[date] = sales
        
        # 5. Информация о камерах и бандах
        cells = db.execute(
            "SELECT COUNT(*) as cnt FROM cells WHERE chat_id=? AND (user1_id IS NOT NULL OR user2_id IS NOT NULL)",
            (chat_id,),
            fetch_one=True
        )['cnt'] or 0
        
        gangs = db.execute(
            "SELECT COUNT(*) as cnt FROM gangs WHERE chat_id=?",
            (chat_id,),
            fetch_one=True
        )['cnt'] or 0
        
        gang_members = db.execute(
            "SELECT COUNT(*) as cnt FROM users WHERE chat_id=? AND gang_id>0",
            (chat_id,),
            fetch_one=True
        )['cnt'] or 0
        
        # 6. Последние 10 транзакций (круговорот сигарет)
        transactions = db.execute(
            """
            SELECT * FROM transactions 
            WHERE chat_id=? 
            ORDER BY timestamp DESC LIMIT 10
            """,
            (chat_id,),
            fetch_all=True
        ) or []
        
        # Формируем отчёт
        report = "📊 <b>ПОДРОБНАЯ СТАТИСТИКА ЭКОНОМИКИ</b>\n\n"
        
        report += "<b>🏛️ КАЗНЫ:</b>\n"
        report += f"• Округ: {format_number(balances.get('district', 0))}🚬\n"
        report += f"  Резерв: {format_number(district_reserve)}🚬\n"
        report += f"• Тюрьма: {format_number(prison_balance)}🚬\n"
        report += f"• Игровая: {format_number(balances.get('game', 0))}🚬\n"
        report += f"• Блатная: {format_number(balances.get('blatskaya', 0))}🚬\n\n"
        
        report += "<b>💰 ФОНДЫ ТЮРЬМЫ:</b>\n"
        report += f"• Зарплатный: {format_number(salary_available)}/{format_number(salary_max)}🚬\n"
        report += f"• Магазина: {format_number(shop_budget_max)}🚬 (макс.)\n"
        report += f"• Бонусный: {format_number(bonus_available)}/{format_number(bonus_max)}🚬\n\n"
        
        report += "<b>📦 РЕСУРСЫ НА СКЛАДЕ:</b>\n"
        for resource, data in resources.items():
            report += f"• {resource}: {data['quantity']} шт. (цена {data['price']}🚬)\n"
        report += "\n"
        
        report += "<b>🏠 ИНФРАСТРУКТУРА:</b>\n"
        report += f"• Камеры: {cells} шт. (расход {cells * CELL_MAINTENANCE_COST}🚬/день)\n"
        report += f"• Банды: {gangs} шт., участников: {gang_members}\n"
        report += f"  Расход: {gangs * GANG_BASE_COST + max(0, gang_members - gangs) * GANG_PER_MEMBER_COST}🚬/день\n\n"
        
        if sales_stats:
            report += "<b>📊 ПРОДАЖИ ЗА ПОСЛЕДНИЕ 7 ДНЕЙ:</b>\n"
            for date, sales in list(sales_stats.items())[:3]:  # Показываем только последние 3 дня
                total = sum(sales.values())
                report += f"• {date}: {total} продаж\n"
                for item, count in list(sales.items())[:3]:  # Топ-3 товара
                    report += f"  - {item}: {count} шт.\n"
            report += "\n"
        
        report += "<b>💸 ПОСЛЕДНИЕ ТРАНЗАКЦИИ (круговорот сигарет):</b>\n"
        for t in transactions[:5]:  # Показываем только последние 5
            timestamp = time.strftime('%d.%m %H:%M', time.localtime(t['timestamp']))
            from_name = "Система" if t['from_user_id'] == 0 else db.get_user(t['from_user_id'], chat_id)['name'] if db.get_user(t['from_user_id'], chat_id) else f"ID:{t['from_user_id']}"
            to_name = "Система" if t['to_user_id'] == 0 else db.get_user(t['to_user_id'], chat_id)['name'] if db.get_user(t['to_user_id'], chat_id) else f"ID:{t['to_user_id']}"
            
            arrow = "→" if t['from_user_id'] != 0 and t['to_user_id'] != 0 else "↓" if t['from_user_id'] == 0 else "↑"
            report += f"• {timestamp} {arrow} {from_name} → {to_name}: {format_number(t['amount'])}🚬 ({t['type']})\n"
        
        bot_with_auto.send_message(chat_id, report, parse_mode='HTML')
        
    except Exception as e:
        logger.error(f"Ошибка в economy_stats: {e}")
        bot_with_auto.send_message(chat_id, f"❌ Ошибка: {str(e)[:50]}")

@bot_with_auto.message_handler(commands=["treasury_log"])
def treasury_log(m):
    """Админская команда: просмотр лога операций с казнами"""
    if not is_admin(m.from_user.id):
        bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
        return
    
    chat_id = m.chat.id
    systems = get_chat_systems(chat_id)
    
    if not hasattr(systems, 'economy_manager') or not systems.economy_manager:
        bot_with_auto.send_message(chat_id, "❌ Экономическая система недоступна")
        return
    
    try:
        # Получаем последние 20 записей из treasury_log
        logs = db.execute(
            "SELECT * FROM treasury_log WHERE chat_id=? ORDER BY timestamp DESC LIMIT 20",
            (chat_id,),
            fetch_all=True
        ) or []
        
        if not logs:
            bot_with_auto.send_message(chat_id, "📭 Лог операций пуст")
            return
        
        report = "📋 <b>ПОСЛЕДНИЕ ОПЕРАЦИИ С КАЗНАМИ:</b>\n\n"
        
        for log in logs:
            timestamp = time.strftime('%d.%m %H:%M:%S', time.localtime(log['timestamp']))
            treasury_type = log['treasury_type']
            amount = log['amount']
            reason = log['reason']
            
            sign = "+" if amount > 0 else ""
            report += f"• {timestamp} | {treasury_type}: {sign}{format_number(amount)}🚬 | {reason}\n"
        
        bot_with_auto.send_message(chat_id, report, parse_mode='HTML')
        
    except Exception as e:
        logger.error(f"Ошибка в treasury_log: {e}")
        bot_with_auto.send_message(chat_id, f"❌ Ошибка: {str(e)[:50]}")

# ========== ОСНОВНЫЕ ОБРАБОТЧИКИ ==========
@bot_with_auto.message_handler(commands=["start", "menu"])
def start(m):
    try:
        chat_id = m.chat.id
        user_id = m.from_user.id
        logger.info(f"Команда /start от {user_id} в чате {chat_id}")
        systems = get_chat_systems(chat_id)
        systems.get_base_handlers().start(m)
    except Exception as e:
        logger.error(f"Ошибка в start: {e}", exc_info=True)
        try:
            bot_with_auto.send_message(m.chat.id, "❌ Произошла ошибка. Попробуйте позже.")
        except:
            pass

@bot_with_auto.message_handler(commands=["cancel"])
def cancel(m):
    try:
        chat_id = m.chat.id
        systems = get_chat_systems(chat_id)
        base = systems.get_base_handlers()
        if m.from_user.id in base.waiting_for:
            del base.waiting_for[m.from_user.id]
        if m.from_user.id in base.mini_games:
            del base.mini_games[m.from_user.id]
        bot_with_auto.send_message(m.chat.id, "❌ Операция отменена", reply_markup=main_ikb())
    except Exception as e:
        logger.error(f"Ошибка в cancel: {e}")

@bot_with_auto.message_handler(commands=["status"])
def status(m):
    try:
        if not is_admin(m.from_user.id):
            bot_with_auto.send_message(m.chat.id, "❌ У вас нет прав для этой команды.")
            return
        with chat_systems_lock:
            stats = {'active_chats': len(chat_systems)}
        message = "📊 <b>СТАТУС БОТА</b>\n\n"
        message += f"🤖 <b>Бот работает:</b> {'✅' if is_running else '❌'}\n"
        message += f"👥 <b>Активных чатов:</b> {stats['active_chats']}\n"
        message += f"⏰ <b>Время работы:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        bot_with_auto.send_message(m.chat.id, message, parse_mode='HTML')
    except Exception as e:
        logger.error(f"Ошибка в status: {e}")

@bot_with_auto.message_handler(commands=["ping"])
def ping(m):
    try:
        start_time = time.time()
        msg = bot_with_auto.send_message(m.chat.id, "🏓 Pong!")
        end_time = time.time()
        with chat_systems_lock:
            chats_count = len(chat_systems)
        latency = round((end_time - start_time) * 1000, 2)
        bot_with_auto.edit_message_text(
            f"🏓 Pong!\n⏱️ Задержка: {latency}ms\n👥 Активных чатов: {chats_count}",
            m.chat.id,
            msg.message_id
        )
    except Exception as e:
        logger.error(f"Ошибка в ping: {e}")

@bot_with_auto.message_handler(func=lambda m: True)
def text(m):
    try:
        key = (m.from_user.id, m.chat.id)
        now_ts = time.time()
        if key in user_last_command:
            last_text, last_time = user_last_command[key]
            if now_ts - last_time < 3 and last_text == m.text:
                bot_with_auto.send_message(m.chat.id, "⏳ Не спамь!")
                return
        user_last_command[key] = (m.text, now_ts)

        chat_id = m.chat.id
        systems = get_chat_systems(chat_id)
        systems.get_base_handlers().text(m)
    except Exception as e:
        logger.error(f"Ошибка в text: {e}", exc_info=True)

@bot_with_auto.callback_query_handler(func=lambda call: True)
def callback_query(call):
    try:
        chat_id = call.message.chat.id
        systems = get_chat_systems(chat_id)
        systems.get_base_handlers().callback_query(call)
    except Exception as e:
        logger.error(f"Ошибка в callback_query: {e}", exc_info=True)
        try:
            bot_with_auto.answer_callback_query(call.id, "❌ Произошла ошибка")
        except:
            pass

# ========== МОНИТОРИНГ ==========
def monitor_health():
    while is_running:
        try:
            bot_info = bot_with_auto.get_me()
            with chat_systems_lock:
                chats_count = len(chat_systems)
            logger.info(f"Health check: Бот @{bot_info.username}, Активные чаты: {chats_count}")
            now_ts = time.time()
            to_delete = []
            for key, (_, timestamp) in user_last_command.items():
                if now_ts - timestamp > 600:
                    to_delete.append(key)
            for key in to_delete:
                del user_last_command[key]
        except Exception as e:
            logger.error(f"Ошибка health check: {e}")
        time.sleep(300)

# ========== ОСНОВНАЯ ФУНКЦИЯ ==========
def main():
    global is_running
    logger.info("✅ Бот запущен и готов к работе")
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    try:
        monitor_thread = threading.Thread(target=monitor_health, daemon=True)
        monitor_thread.start()
        delete_thread = threading.Thread(target=auto_delete_worker, daemon=True)
        delete_thread.start()
        while is_running:
            try:
                bot_with_auto.polling(none_stop=True, interval=1, timeout=20, long_polling_timeout=10)
            except Exception as e:
                logger.error(f"Ошибка polling: {e}")
                if not is_running:
                    break
                time.sleep(10)
    except KeyboardInterrupt:
        logger.info("⚠️ Бот остановлен пользователем")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка запуска: {e}", exc_info=True)
        traceback.print_exc()
    finally:
        logger.info("Завершение работы бота...")
        is_running = False
        cleanup()
        logger.info("✅ Бот завершил работу")

if __name__ == "__main__":
    main()
