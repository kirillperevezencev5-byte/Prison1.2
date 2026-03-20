import random
import time
import traceback
import json
import re
from telebot import types
from config import *
from utils import *
from keyboards import main_ikb, back_ikb, confirm_ikb

# Импортируем системы и обработчики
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
from quests import QuestSystem
from utils import (
    now, rank_name, get_progress_bar, get_health_bar, format_number,
    get_user_status, create_beautiful_message, is_in_carcer,
    format_stats_tree
)

# Настройка логирования
import logging
logger = logging.getLogger(__name__)

class BaseHandlers:
    """Базовые обработчики: старт, профиль, помощь, текстовые команды"""

    # Расширенный словарь текстовых команд
    TEXT_COMMANDS = {
        # Основные
        "профиль": "profile",
        "проф": "profile",
        "работа": "work",
        "раб": "work",
        "криминал": "crime",
        "крим": "crime",
        "банда": "gang",
        "инвентарь": "inventory",
        "инв": "inventory",
        "комната": "cell_info",
        "камера": "cell_info",
        "лечение": "heal",
        "лечиться": "heal",
        "аукцион": "auction",
        "топ": "top",
        "топы": "top",
        "ежедневная": "daily",
        "дейли": "daily",
        "перевод": "transfer",
        "перевести": "transfer",
        "магазин": "shop",
        "шоп": "shop",
        "меню": "menu",
        "главное меню": "menu",
        "главная": "menu",
        "апгрейд": "upgrade",
        "улучшить": "upgrade",
        "повысить": "upgrade",
        "/upgrade": "upgrade",
        
        # Команды с /
        "/profile": "profile",
        "/work": "work",
        "/crime": "crime",
        "/gang": "gang",
        "/inventory": "inventory",
        "/cell": "cell_info",
        "/heal": "heal",
        "/auction": "auction",
        "/top": "top",
        "/daily": "daily",
        "/transfer": "transfer",
        "/shop": "shop",
        "/menu": "menu",
        "/help": "help",
        "/rules": "rules",
        "/history": "history",
        "/balance": "balance",
        "/id": "show_id",

        # Работа (конкретные места)
        "кухня": "work_kitchen",
        "мастерская": "work_workshop",
        "библиотека": "work_library",
        "лесопилка": "work_sawmill",
        "поле": "work_field",

        # Криминал (конкретные авантюры)
        "карты": "crime_cards",
        "кража": "crime_theft",
        "сделка": "crime_deal",
        "тайник": "crime_cache",
        "диверсия": "crime_sabotage",

        # Мини-игры
        "кости": "dice",
        "костя": "dice",
        "кубик": "dice",
        "слоты": "slots",
        "однорукий": "slots",
        "бандит": "slots",
        "рулетка": "roulette",
        "русская рулетка": "roulette",
        "монета": "coin",
        "монетка": "coin",
        "орёл": "coin_or",
        "орел": "coin_or",
        "решка": "coin_re",
        "дуэль": "dice_duel",
        "кости дуэль": "dice_duel",
        "блэкджек": "blackjack",

        # Команды для комнат
        "занять": "cell_occupy",
        "найти": "cell_find",
        "пригласить": "cell_invite",
        "выйти": "cell_leave",
        "покинуть комнату": "cell_leave",
        "запрос": "cell_request",
        "петушить": "cell_bully",
        "драться": "cell_fight",
        "чифир": "cell_chifir",

        # Помощь и правила
        "помощь": "help",
        "хелп": "help",
        "команды": "help",
        "правила": "rules",

        # Квесты
        "квесты": "quests",
        "задания": "quests",

        # Статус
        "статус": "status",
        "баланс": "balance",
        "сигареты": "balance",
        
        # Команда для пополнения блатной казны
        "в общак": "donate_blatnaya",
        "общак": "donate_blatnaya",
    }

    def __init__(self, bot, db, chat_id, event_manager):
        self.bot = bot
        self.db = db
        self.chat_id = chat_id
        self.event_manager = event_manager
        self.waiting_for = {}
        self.mini_games = {}

        # Системы
        self.inventory_system = None
        self.cell_system = None
        self.health_system = None
        self.buff_system = None
        self.quest_system = None
        self.economy_manager = None

        # Обработчики
        self.inventory_handlers = None
        self.cell_handlers = None
        self.economy_handlers = None
        self.gang_handlers = None
        self.minigames_handlers = None
        self.transfers_handlers = None

        self.processed_calls = set()
        self.last_callback_time = {}

        logger.info(f"✅ BaseHandlers инициализирован для чата {chat_id}")

    def set_inventory_system(self, inventory_system):
        self.inventory_system = inventory_system
        logger.info(f"✅ inventory_system установлен для чата {self.chat_id}")

    def set_cell_system(self, cell_system):
        self.cell_system = cell_system
        logger.info(f"✅ cell_system установлен для чата {self.chat_id}")

    def set_health_system(self, health_system):
        self.health_system = health_system
        logger.info(f"✅ health_system установлен для чата {self.chat_id}")

    def set_buff_system(self, buff_system):
        self.buff_system = buff_system
        logger.info(f"✅ buff_system установлен для чата {self.chat_id}")
        
    def set_economy_manager(self, economy_manager):
        """Устанавливает менеджер экономики"""
        self.economy_manager = economy_manager
        logger.info(f"✅ economy_manager установлен для чата {self.chat_id}")

    def set_quest_system(self, quest_system):
        """Устанавливает систему квестов и передаёт ссылки во все дочерние системы"""
        logger.info(f"🔍 [base] set_quest_system для чата {self.chat_id}")
        logger.info(f"📌 [base] quest_system объект: {quest_system}")
        
        self.quest_system = quest_system
        
        if self.economy_handlers:
            logger.info(f"✅ [base] Передаём quest_system в economy_handlers")
            self.economy_handlers.quest_system = quest_system
            logger.info(f"📌 [base] economy_handlers.quest_system теперь = {self.economy_handlers.quest_system}")
        else:
            logger.error(f"❌ [base] economy_handlers не найден!")
        
        if self.cell_handlers and self.cell_handlers.cell_system:
            logger.info(f"✅ [base] Передаём quest_system в cell_system")
            self.cell_handlers.cell_system.quest_system = quest_system
        
        if self.health_system:
            logger.info(f"✅ [base] Передаём quest_system в health_system")
            self.health_system.quest_system = quest_system
        
        if self.minigames_handlers:
            logger.info(f"✅ [base] Передаём quest_system в minigames_handlers")
            self.minigames_handlers.quest_system = quest_system
        
        logger.info(f"✅ [base] set_quest_system завершён для чата {self.chat_id}")

    def get_user_mention(self, user):
        """Создаёт упоминание пользователя"""
        name = user['name']
        user_id = user['user_id']
        return f"<a href='tg://user?id={user_id}'>{name}</a>"

    # ---------- СТАРТ ----------
    def start(self, m):
        try:
            user_id = m.from_user.id
            name = m.from_user.first_name
            username = m.from_user.username or ""

            user = self.db.get_or_create_user(user_id, self.chat_id, name, username)

            if user.get("created", 0) > time.time() - 10:
                welcome = (
                    f"🚀 Привет, {self.get_user_mention(user)}! Рад видеть тебя в <b>Prison Bot</b>.\n\n"
                    f"🔐 Здесь ты окунёшься в суровую жизнь заключённого: работай, крути авантюры, создавай банды и выживай.\n\n"
                    f"📋 Основные команды:\n"
                    f"• профиль – твоя статистика\n"
                    f"• работа – заработать сигареты\n"
                    f"• криминал – рискованные дела\n"
                    f"• магазин – купить предметы\n"
                    f"• комната – информация о камере\n"
                    f"• банда – меню банды\n"
                    f"• квесты – ежедневные задания\n"
                    f"• помощь – список всех команд\n\n"
                    f"📢 <a href='https://t.me/gulagytop1'>Наш канал</a> | 💬 <a href='https://t.me/gulagytop1'>Наш чат</a>\n\n"
                    f"⚡ Желаю удачи и поменьше карцера!"
                )
                self.bot.send_message(self.chat_id, welcome, parse_mode='HTML', reply_markup=main_ikb())
            else:
                self.show_profile(m)

        except Exception as e:
            logger.error(f"Ошибка в start: {e}")
            traceback.print_exc()

    # ---------- ПРОФИЛЬ ----------
    def show_profile_callback(self, call, user):
        # Получаем актуальные данные пользователя из БД
        user = self.db.get_user(user["user_id"], self.chat_id)
        if not user:
            self.bot.send_message(call.message.chat.id, "❌ Ошибка получения профиля")
            return

        level_up, new_rank = check_level_up(user)
        level_down, lower_rank = check_rank_decrease(user)

        if level_up:
            self.db.update_user(user["user_id"], self.chat_id, rank=new_rank)
            user["rank"] = new_rank

        if level_down:
            self.db.update_user(user["user_id"], self.chat_id, rank=lower_rank)
            user["rank"] = lower_rank

        next_rank = user["rank"] + 1
        if next_rank <= 15:
            needed_authority = AUTHORITY_FOR_RANK.get(next_rank, 999999)
            current_authority = user.get("authority", 0)
            progress_bar = get_progress_bar(current_authority, needed_authority)
            progress_text = f"До {rank_name(next_rank)}: {current_authority}/{needed_authority}"
        else:
            progress_bar = "█" * PROGRESS_BAR_LENGTH + " МАКСИМУМ"
            progress_text = "Максимальное звание!"

        gang_info = ""
        if user["gang_id"] > 0:
            gang = self.db.get_gang(user["gang_id"])
            if gang:
                gang_info = f"\n🏢 Банда: {gang['name']} ({user['gang_rank']})"

        cell_info = ""
        if user.get("cell_number", 0) > 0:
            cell_info = f"\n🚪 Комната: №{user['cell_number']}"

        buffs_info = ""
        if user.get("buffs_until", 0) > now():
            buffs = json.loads(user.get("active_buffs", "[]"))
            debuffs = json.loads(user.get("active_debuffs", "[]"))

            if buffs:
                buffs_info += "\n\n✨ Активные баффы:"
                for buff in buffs[:3]:
                    if buff in EVENT_BUFFS:
                        buffs_info += f"\n{EVENT_BUFFS[buff]['desc']}"

            if debuffs:
                buffs_info += "\n\n⚠️ Активные дебаффы:"
                for debuff in debuffs[:3]:
                    if debuff in EVENT_DEBUFFS:
                        buffs_info += f"\n{EVENT_DEBUFFS[debuff]['desc']}"
        
        # Получаем характеристики игрока
        stats = self.db.get_player_stats(user["user_id"], self.chat_id)
        
        # Формируем словарь характеристик для отображения
        stats_dict = {
            "strength": stats.get("strength", 10),
            "agility": stats.get("agility", 10),
            "endurance": stats.get("endurance", 10),
            "charisma": stats.get("charisma", 10),
            "influence": stats.get("influence", 10),
            "luck": stats.get("luck", 10)
        }
        
        # Форматируем древовидную структуру
        stats_tree = format_stats_tree(self.get_user_mention(user), stats_dict)
        
        # Добавляем в сообщение
        msg = create_beautiful_message(
            f"📋 ПРОФИЛЬ | {get_user_status(user)}",
            f"👤 {self.get_user_mention(user)}\n"
            f"🏷 {rank_name(user['rank'])}\n"
            f"⭐ Опыт: {format_number(user['exp'])}\n"
            f"👑 Авторитет: {user.get('authority', 0)}\n"
            f"{progress_bar}\n{progress_text}\n\n"
            f"❤️ Здоровье: {get_health_bar(user['health'])}\n"
            f"🚬 Сигареты: {format_number(user['cigarettes'])}\n"
            f"⚔️ Победы/Поражения: {user.get('kills', 0)}/{user.get('deaths', 0)}"
            f"{gang_info}"
            f"{cell_info}"
            f"{buffs_info}\n\n"
            f"📊 ХАРАКТЕРИСТИКИ\n"
            f"{stats_tree}",
            "💪 Меню для навигации"
        )

        self.bot.send_message(call.message.chat.id, msg, parse_mode='HTML')

    # ---------- КВЕСТЫ ----------
    def show_quests(self, call, user):
        """Показать список квестов с кнопками"""
        chat_id = call.message.chat.id
        logger.info(f"🔍 [base] show_quests: user={user['user_id']}")
        logger.info(f"📌 [base] quest_system = {self.quest_system}")
        
        if not self.quest_system:
            logger.error(f"❌ [base] quest_system is None!")
            self.bot.send_message(chat_id, "❌ Система квестов временно недоступна")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        self.quest_system.check_resource_quests(user["user_id"], chat_id)
        regular_quests = self.quest_system.get_active_quests(user["user_id"], chat_id)
        logger.info(f"📊 [base] Получено обычных квестов: {len(regular_quests)}")
        
        daily_quests = self.quest_system.get_user_daily_quests(user["user_id"], chat_id)
        logger.info(f"📊 [base] Получено ежедневных квестов: {len(daily_quests)}")
        
        msg = "📜 КВЕСТЫ\n\n"
        ikb = types.InlineKeyboardMarkup(row_width=1)
        
        if daily_quests:
            msg += "⭐ ЕЖЕДНЕВНЫЕ (обновляются каждый день):\n\n"
            for q in daily_quests:
                progress_bar = get_progress_bar(q['progress'], q['target_count'], length=10)
                status = "✅" if q['completed'] else "🔄"
                
                rewards = []
                if q['reward_cigarettes']:
                    rewards.append(f"{q['reward_cigarettes']}🚬")
                if q['reward_exp']:
                    rewards.append(f"{q['reward_exp']}⭐")
                if q['reward_authority']:
                    rewards.append(f"{q['reward_authority']}👑")
                
                msg += f"{status} {q['name']}\n"
                msg += f"   {q['description'].replace('{count}', str(q['target_count']))}\n"
                msg += f"   {progress_bar} {q['progress']}/{q['target_count']}\n"
                msg += f"   🎁 {' + '.join(rewards)}\n\n"
                
                if q['completed'] and not q['claimed']:
                    btn_text = f"✅ Забрать: {q['name']}"
                    if len(btn_text) > 40:
                        btn_text = btn_text[:37] + "..."
                    ikb.add(types.InlineKeyboardButton(
                        btn_text,
                        callback_data=f"claim_daily_{q['id']}"
                    ))
        
        if regular_quests:
            active = [q for q in regular_quests if not q['completed']]
            completed = [q for q in regular_quests if q['completed'] and not q['claimed']]
            
            if active:
                msg += "📌 ОСНОВНЫЕ ЗАДАНИЯ:\n\n"
                for q in active:
                    progress_bar = get_progress_bar(q['progress'], q['target_count'], length=10)
                    msg += f"{q['name']}\n"
                    msg += f"   {q['description'].replace('{count}', str(q['target_count']))}\n"
                    msg += f"   {progress_bar} {q['progress']}/{q['target_count']}\n\n"
            
            for q in completed:
                rewards = []
                if q['reward_cigarettes']:
                    rewards.append(f"{q['reward_cigarettes']}🚬")
                if q['reward_exp']:
                    rewards.append(f"{q['reward_exp']}⭐")
                if q['reward_authority']:
                    rewards.append(f"{q['reward_authority']}👑")
                
                btn_text = f"✅ Забрать: {q['name']} — {' + '.join(rewards)}"
                if len(btn_text) > 40:
                    btn_text = btn_text[:37] + "..."
                ikb.add(types.InlineKeyboardButton(
                    btn_text,
                    callback_data=f"claim_quest_{q['user_quest_id']}"
                ))
        
        if not daily_quests and not regular_quests:
            msg += "У тебя пока нет активных квестов.\n\n"
            msg += "Загляни завтра за новыми ежедневными заданиями!"
        
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
        
        self.bot.send_message(chat_id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def claim_quest(self, call, user, user_quest_id):
        """Забрать награду за обычный квест"""
        logger.info(f"🔍 [base] claim_quest: user={user['user_id']}, quest_id={user_quest_id}")
        
        if not self.quest_system:
            self.bot.answer_callback_query(call.id, "❌ Система квестов недоступна")
            return
        
        success, message = self.quest_system.claim_reward(user["user_id"], self.chat_id, user_quest_id)
        self.bot.answer_callback_query(call.id, message)
        if success:
            self.show_quests(call, user)

    def claim_daily_quest(self, call, user, user_daily_quest_id):
        """Забрать награду за ежедневный квест"""
        logger.info(f"🔍 [base] claim_daily_quest: user={user['user_id']}, daily_quest_id={user_daily_quest_id}")
        
        if not self.quest_system:
            self.bot.answer_callback_query(call.id, "❌ Система квестов недоступна")
            return
        
        success, message = self.quest_system.claim_daily_reward(user["user_id"], self.chat_id, user_daily_quest_id)
        self.bot.answer_callback_query(call.id, message)
        if success:
            self.show_quests(call, user)

    # ---------- ПОМОЩЬ И ПРАВИЛА ----------
    def show_help(self, m):
        help_text = create_beautiful_message(
            "📚 ПОМОЩЬ ПО КОМАНДАМ",
            "📌 <b>Основные команды:</b>\n"
            "профиль / проф – твой профиль\n"
            "работа / раб – пойти на работу\n"
            "криминал / крим – заняться криминалом\n"
            "банда – меню банды\n"
            "инвентарь / инв – твой инвентарь\n"
            "комната / камера – информация о камере\n"
            "лечение / лечиться – восстановить здоровье\n"
            "аукцион – участвовать в аукционе\n"
            "топ / топы – таблица лидеров\n"
            "ежедневная / дейли – получить награду\n"
            "перевод / перевести – передать сигареты\n"
            "магазин / шоп – купить предметы\n"
            "квесты / задания – ежедневные задания\n"
            "в общак / общак [сумма] – пополнить блатную казну\n\n"

            "📌 <b>Мини-игры:</b>\n"
            "кости – бросить кубики (x2)\n"
            "слоты – игровой автомат (x50 джекпот)\n"
            "рулетка – русская рулетка (x5)\n"
            "монета – орёл или решка (x2)\n"
            "дуэль – вызвать игрока на дуэль\n\n"

            "📌 <b>Авантюры:</b>\n"
            "карты, кража, сделка, тайник, диверсия\n\n"

            "📌 <b>Команды для инвентаря:</b>\n"
            "предмет продать [номер] – продать предмет\n"
            "предмет использовать [номер] – использовать предмет\n"
            "продать [номер] – продать предмет\n"
            "использовать [номер] – использовать предмет\n"
            "купить [название] – купить предмет из магазина\n\n"

            "📌 <b>Комнаты:</b>\n"
            "занять – занять свободную комнату\n"
            "найти – найти комнату для заселения\n"
            "пригласить – пригласить игрока\n"
            "выйти – покинуть комнату\n"
            "петушить – опустить сокамерника\n"
            "драться – подраться с сокамерником\n"
            "карты – сыграть в карты\n"
            "чифир – выпить чифир\n\n"

            "📌 <b>Прочее:</b>\n"
            "/id – показать свой ID\n"
            "/history – история транзакций\n"
            "/balance – показать баланс\n"
            "правила – правила игры\n"
            "меню – главное меню\n\n"

            "❓ Для подробной информации используй помощь [команда]"
        )
        self.bot.send_message(m.chat.id, help_text)

    def show_rules(self, m):
        rules_text = create_beautiful_message(
            "📜 ПРАВИЛА ИГРЫ",
            "🔹 <b>Как зарабатывать?</b>\n"
            "   • Работа – стабильный доход, небольшой риск.\n"
            "   • Криминал – рискованные авантюры, крупный куш.\n"
            "   • Мини-игры – быстрая удача или проигрыш.\n"
            "   • Ежедневная награда – бесплатные сигареты раз в сутки.\n"
            "   • Ежедневные квесты – дополнительные задания с наградами.\n\n"

            "🔹 <b>Авторитет и звания</b>\n"
            "   Авторитет растёт от успешных действий. При достижении определённой суммы повышается звание:\n"
            "   Мужик (5) → Бык (6) → Шестерка (7) → Вор (8) → Блатной (9) → Авторитет (10) → Смотрящий (11) → Пахан (12) → Вор в законе (13) → Король (14) → Хозяин (15).\n"
            "   Высшие звания открывают доступ к созданию банд и другим плюшкам.\n\n"

            "🔹 <b>Здоровье и карцер</b>\n"
            "   ❤️ Тратится почти за любое действие. Если упадёт до 0 – ты попадаешь в карцер на 1 час, откуда нельзя работать, криминалить и т.п. После выхода здоровье восстанавливается до 20.\n"
            "   Лечиться можно командой лечение или предметами.\n\n"

            "🔹 <b>Комнаты (камеры)</b>\n"
            "   В каждой камере максимум 2 человека. Можно занять свободную, пригласить сокамерника, а также драться, играть в карты, пить чифир. Глава определяется по авторитету.\n\n"

            "🔹 <b>Банды</b>\n"
            "   Объединение игроков. Лидер (6+ звание) создаёт банду, приглашает участников. Можно вести дипломатию (война, союз) и управлять казной.\n\n"

            "🔹 <b>Экономика</b>\n"
            "   Главная валюта – сигареты (🚬). Все операции с ними логируются. Будь осторожен: не трать всё сразу.\n\n"

            "🔹 <b>Блатная казна</b>\n"
            "   Нелегальный общак, контролируемый авторитетами. Пополняется налогом с авантюр (20%) и добровольными взносами игроков. Из неё финансируются банды. Чем богаче общак, тем выше награды за авантюры.\n\n"

            "🔹 <b>Радио</b>\n"
            "   Если у тебя есть 📻 Радио, ты можешь отправлять ссылки на YouTube, Spotify, TikTok и другие сервисы – бот пришлёт тебе аудио или видео файл.\n\n"

            "⚠️ <b>Запрещено</b>\n"
            "   • Оскорбления и буллинг\n"
            "   • Использование багов\n"
            "   • Мультиаккаунтинг\n\n"

            "Нарушения караются баном. Обо всех багах сообщайте админу.\n\n"
            "📢 <a href='https://t.me/gulagytop1'>Наш канал</a> | 💬 <a href='https://t.me/gulagytop1'>Чат</a>"
        )
        self.bot.send_message(m.chat.id, rules_text, parse_mode='HTML')

    # ---------- ПАРСИНГ КОМАНД С ЧИСЛОМ ----------
    def parse_command_with_number(self, text):
        """Пытается распарсить команду вида 'кости 100' или 'дуэль 300 123456' или 'перевод 50' или 'в общак 100'"""
        text = text.lower().strip()
        
        # Проверяем пополнение общака: в общак 100
        obshak_match = re.match(r'^в общак\s+(\d+)$', text) or re.match(r'^общак\s+(\d+)$', text)
        if obshak_match:
            amount = int(obshak_match.group(1))
            return ('donate_blatnaya', amount, None)
        
        # Сначала проверим перевод с суммой: перевод 50
        transfer_match = re.match(r'^перевод\s+(\d+)$', text)
        if transfer_match:
            amount = int(transfer_match.group(1))
            return ('transfer_with_amount', amount, None)
        
        # Сначала проверим дуэль с двумя числами: дуэль 300 123456
        duel_with_id_match = re.match(r'^дуэль\s+(\d+)\s+(\d+)$', text)
        if duel_with_id_match:
            bet = int(duel_with_id_match.group(1))
            target_id = int(duel_with_id_match.group(2))
            # Проверяем, что ставка в допустимых пределах
            if MINI_GAMES["dice_duel"]["min_bet"] <= bet <= MINI_GAMES["dice_duel"]["max_bet"]:
                return ('dice_duel', bet, target_id)
            else:
                logger.info(f"❌ Ставка {bet} вне допустимого диапазона для дуэли")
        
        # Затем дуэль с одним числом: дуэль 300 (для ответа на сообщение)
        duel_match = re.match(r'^дуэль\s+(\d+)$', text)
        if duel_match:
            bet = int(duel_match.group(1))
            # Проверяем, что ставка в допустимых пределах
            if MINI_GAMES["dice_duel"]["min_bet"] <= bet <= MINI_GAMES["dice_duel"]["max_bet"]:
                return ('dice_duel', bet, None)
            else:
                logger.info(f"❌ Ставка {bet} вне допустимого диапазона для дуэли")
        
        # Затем общий случай: игра число
        game_patterns = [
            ('кости', 'dice'),
            ('костя', 'dice'),
            ('кубик', 'dice'),
            ('слоты', 'slots'),
            ('однорукий', 'slots'),
            ('бандит', 'slots'),
            ('рулетка', 'roulette'),
            ('монета', 'coin'),
            ('монетка', 'coin')
        ]
        
        for name, cmd in game_patterns:
            pattern = rf'^{name}\s+(\d+)$'
            match = re.match(pattern, text)
            if match:
                bet = int(match.group(1))
                game_info = MINI_GAMES.get(cmd)
                if game_info and game_info["min_bet"] <= bet <= game_info["max_bet"]:
                    return (cmd, bet, None)
                else:
                    logger.info(f"❌ Ставка {bet} вне допустимого диапазона для {name}")
        
        return (None, None, None)

    # ---------- ПРОВЕРКА ССЫЛОК ДЛЯ РАДИО ----------
    def _is_supported_url(self, text: str) -> bool:
        """Проверяет, является ли текст ссылкой на поддерживаемый домен."""
        from config import SUPPORTED_DOMAINS
        text_lower = text.lower()
        for domain in SUPPORTED_DOMAINS:
            if domain in text_lower:
                return True
        return False

    def _handle_media_request(self, m, user, url: str):
        """Обрабатывает запрос на скачивание медиа по ссылке."""
        # Проверяем наличие радио в инвентаре
        if not self.inventory_system or not self.inventory_system.has_item(user["user_id"], self.chat_id, "radio"):
            self.bot.send_message(
                m.chat.id,
                "❌ У тебя нет радио! Купи его в магазине, чтобы слушать музыку и смотреть видео."
            )
            return

        # Отправляем сообщение о начале загрузки
        status_msg = self.bot.send_message(m.chat.id, "⏳ Загружаю... это может занять несколько секунд.")

        # Импортируем функцию скачивания (здесь, чтобы избежать циклических импортов)
        from downloader import download_from_url, cleanup_file

        result = download_from_url(url)
        if not result:
            self.bot.edit_message_text(
                "❌ Не удалось загрузить файл. Проверь ссылку или попробуй позже.",
                m.chat.id,
                status_msg.message_id
            )
            return

        file_path, title, ext = result

        try:
            # Определяем тип файла и отправляем
            if ext.lower() in ['mp3', 'm4a', 'ogg', 'wav']:
                with open(file_path, 'rb') as audio:
                    self.bot.send_audio(
                        m.chat.id,
                        audio,
                        title=title,
                        performer="Radio",
                        caption=f"📻 {title}\n[Источник]({url})",
                        parse_mode='Markdown'
                    )
            else:
                with open(file_path, 'rb') as video:
                    self.bot.send_video(
                        m.chat.id,
                        video,
                        caption=f"📻 {title}\n[Источник]({url})",
                        parse_mode='Markdown'
                    )

            # Удаляем статусное сообщение
            self.bot.delete_message(m.chat.id, status_msg.message_id)

        except Exception as e:
            logger.error(f"Ошибка при отправке файла: {e}")
            self.bot.edit_message_text(
                "❌ Ошибка при отправке файла.",
                m.chat.id,
                status_msg.message_id
            )
        finally:
            # Удаляем временный файл
            cleanup_file(file_path)

    # ---------- ОБРАБОТКА ТЕКСТОВЫХ КОМАНД ----------
    def handle_text_command(self, m, text):
        text_lower = text.lower().strip()
        logger.info(f"BaseHandlers.handle_text_command: '{text_lower}'")

        # Сначала проверяем команды инвентаря
        if self.inventory_handlers:
            user = self.db.get_user(m.from_user.id, self.chat_id)
            if not user:
                user = self.db.get_or_create_user(
                    m.from_user.id,
                    self.chat_id,
                    m.from_user.first_name,
                    m.from_user.username or ""
                )
            result = self.inventory_handlers.handle_text_command(m, user, text_lower)
            if result:
                logger.info(f"inventory_handlers вернул {result}, команда обработана")
                return True

        # Затем проверяем стандартные текстовые команды
        if text_lower in self.TEXT_COMMANDS:
            command = self.TEXT_COMMANDS[text_lower]
            user = self.db.get_user(m.from_user.id, self.chat_id)
            if not user:
                user = self.db.get_or_create_user(
                    m.from_user.id,
                    self.chat_id,
                    m.from_user.first_name,
                    m.from_user.username or ""
                )

            fake_call = type('Call', (), {
                'message': m,
                'data': command,
                'id': None,
                'is_fake': True
            })()

            # Основные команды
            if command == "profile":
                self.show_profile_callback(fake_call, user)
            elif command == "work":
                if self.economy_handlers:
                    self.economy_handlers.handle_work(fake_call, user)
            elif command == "crime":
                if self.economy_handlers:
                    self.economy_handlers.handle_crime(fake_call, user)
            elif command == "gang":
                if self.gang_handlers:
                    self.gang_handlers.handle_gang(fake_call, user)
            elif command == "inventory":
                if self.inventory_handlers:
                    self.inventory_handlers.show_inventory(fake_call, user)
            elif command == "cell_info":
                if self.cell_handlers:
                    self.cell_handlers.show_cell_info(fake_call, user)
            elif command == "heal":
                self.handle_heal(fake_call, user)
            elif command == "auction":
                if self.economy_handlers:
                    self.economy_handlers.show_auction(fake_call, user)
            elif command == "top":
                self.show_top(fake_call, user)
            elif command == "daily":
                if self.economy_handlers:
                    self.economy_handlers.handle_daily(fake_call, user)
            elif command == "transfer":
                if self.transfers_handlers:
                    self.transfers_handlers.start_transfer(fake_call, user)
            elif command == "shop":
                if self.inventory_handlers:
                    self.inventory_handlers.show_shop(fake_call, user)
            elif command == "menu":
                self.back_to_main(fake_call, user)
            elif command == "quests":
                self.show_quests(fake_call, user)
            elif command == "help":
                self.show_help(m)
            elif command == "rules":
                self.show_rules(m)
            elif command == "history":
                if self.transfers_handlers:
                    self.transfers_handlers.show_transaction_history(fake_call, user)
            elif command == "balance":
                if self.transfers_handlers:
                    self.transfers_handlers.show_balance(fake_call, user)
            elif command == "show_id":
                if self.transfers_handlers:
                    self.transfers_handlers.show_user_id(m)
            elif command == "donate_blatnaya":
                if self.economy_handlers:
                    self.economy_handlers.handle_donate_blatnaya(fake_call, user)
            elif command == "upgrade":
                self.show_upgrade_menu(fake_call, user)

            # Мини-игры
            elif command == "dice":
                if self.minigames_handlers:
                    if self.minigames_handlers.base_handlers is None:
                        self.minigames_handlers.base_handlers = self
                    self.minigames_handlers.handle_game_command(fake_call, user, "dice")
            elif command == "slots":
                if self.minigames_handlers:
                    self.minigames_handlers.handle_game_command(fake_call, user, "slots")
            elif command == "roulette":
                if self.minigames_handlers:
                    self.minigames_handlers.handle_game_command(fake_call, user, "roulette")
            elif command == "coin":
                if self.minigames_handlers:
                    self.minigames_handlers.handle_game_command(fake_call, user, "coin")
            elif command == "dice_duel":
                if self.minigames_handlers:
                    if self.minigames_handlers.base_handlers is None:
                        self.minigames_handlers.base_handlers = self
                    self.minigames_handlers.handle_game_command(fake_call, user, "dice_duel")

            # Работа (конкретные места)
            elif command.startswith("work_"):
                if self.economy_handlers:
                    self.economy_handlers.process_work(fake_call, user, command)

            # Криминал (конкретные авантюры)
            elif command.startswith("crime_"):
                if self.economy_handlers:
                    self.economy_handlers.process_crime(fake_call, user, command)

            # Команды для комнат
            elif command == "cell_occupy":
                if self.cell_handlers:
                    self.cell_handlers.handle_occupy_cell(fake_call, user)
            elif command == "cell_find":
                if self.cell_handlers:
                    self.cell_handlers.show_available_cells(fake_call, user)
            elif command == "cell_invite":
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_invite_menu(fake_call, user)
            elif command == "cell_leave":
                if self.cell_handlers:
                    self.cell_handlers.leave_cell_command(fake_call, user)
            elif command == "cell_bully":
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_action(fake_call, user, "cell_bully")
            elif command == "cell_fight":
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_action(fake_call, user, "cell_fight")
            elif command == "cell_chifir":
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_action(fake_call, user, "cell_chifir")

            return True

        logger.info("BaseHandlers.handle_text_command: команда не распознана")
        return False

    # ---------- ВОЗВРАТ В ГЛАВНОЕ МЕНЮ ----------
    def back_to_main(self, call, user):
        self.bot.send_message(
            call.message.chat.id,
            "🏠 Главное меню",
            reply_markup=main_ikb()
        )

    # ---------- ПРОФИЛЬ ЧЕРЕЗ КОМАНДУ ----------
    def show_profile(self, m):
        user_id = m.from_user.id
        user = self.db.get_user(user_id, self.chat_id)
        if user:
            fake_call = type('Call', (), {
                'message': m,
                'data': 'profile',
                'id': None,
                'is_fake': True
            })()
            self.show_profile_callback(fake_call, user)
        else:
            self.start(m)

    # ---------- ТОП ----------
    def show_top(self, call, user):
        top_users = self.db.get_top_users(self.chat_id, limit=10)

        msg = "🏆 ТОП-10 БОГАЧЕЙ\n\n"
        for i, u in enumerate(top_users, 1):
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
            msg += f"{medal} {u['name']} — {format_number(u['cigarettes'])}🚬\n"

        msg += "\nтоп по авторитету – топ по авторитету"

        self.bot.send_message(call.message.chat.id, msg)

    # ---------- ЛЕЧЕНИЕ ----------
    def handle_heal(self, call, user):
        if user["health"] >= MAX_HEALTH:
            self.bot.send_message(
                call.message.chat.id,
                "❤️ У тебя уже полное здоровье!"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        cost = calculate_heal_cost(user["health"])

        if user["cigarettes"] < cost:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Недостаточно сигарет! Нужно {cost}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        ikb = types.InlineKeyboardMarkup()
        ikb.add(
            types.InlineKeyboardButton("✅ Да", callback_data="heal_confirm"),
            types.InlineKeyboardButton("❌ Нет", callback_data="back_main")
        )

        self.bot.send_message(
            call.message.chat.id,
            f"💊 Лечение\n\n"
            f"❤️ Твое здоровье: {user['health']}/{MAX_HEALTH}\n"
            f"💰 Стоимость лечения: {cost}🚬\n\n"
            f"Подтверждаешь?",
            reply_markup=ikb
        )
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def show_upgrade_menu(self, call, user):
        """Показать меню выбора характеристики для улучшения"""
        # Проверяем, есть ли у игрока достаточно опыта
        if user["exp"] < 100:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Недостаточно опыта! Нужно 100, у тебя {user['exp']}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        # Получаем текущие характеристики
        stats = self.db.get_player_stats(user["user_id"], self.chat_id)
        
        # Формируем клавиатуру с характеристиками
        ikb = types.InlineKeyboardMarkup(row_width=2)
        ikb.add(
            types.InlineKeyboardButton("💪 Сила", callback_data="upgrade_strength"),
            types.InlineKeyboardButton("🏃 Ловкость", callback_data="upgrade_agility"),
            types.InlineKeyboardButton("❤️ Выносливость", callback_data="upgrade_endurance"),
            types.InlineKeyboardButton("🗣️ Харизма", callback_data="upgrade_charisma"),
            types.InlineKeyboardButton("👑 Влияние", callback_data="upgrade_influence"),
            types.InlineKeyboardButton("🍀 Удача", callback_data="upgrade_luck")
        )
        ikb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel"))
        
        msg = (
            f"📊 ПОВЫШЕНИЕ ХАРАКТЕРИСТИКИ\n\n"
            f"💰 Твой опыт: {user['exp']}\n"
            f"⚡ Стоимость: 100 опыта за +1 к характеристике\n\n"
            f"Текущие значения:\n"
            f"💪 Сила: {stats['strength']}/100\n"
            f"🏃 Ловкость: {stats['agility']}/100\n"
            f"❤️ Выносливость: {stats['endurance']}/100\n"
            f"🗣️ Харизма: {stats['charisma']}/100\n"
            f"👑 Влияние: {stats['influence']}/100\n"
            f"🍀 Удача: {stats['luck']}/100\n\n"
            f"Выбери, что хочешь улучшить:"
        )
        
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)
    
    def process_upgrade(self, call, user, stat_name):
        """Обработка улучшения характеристики"""
        # Проверяем опыт
        if user["exp"] < 100:
            self.bot.answer_callback_query(call.id, f"❌ Нужно 100 опыта, у тебя {user['exp']}")
            return
        
        # Получаем русское название для сообщения
        stat_names = {
            "strength": "Сила",
            "agility": "Ловкость",
            "endurance": "Выносливость",
            "charisma": "Харизма",
            "influence": "Влияние",
            "luck": "Удача"
        }
        stat_name_ru = stat_names.get(stat_name, stat_name)
        
        try:
            with self.db.transaction() as conn:
                # Обновляем характеристику
                self.db.update_player_stat(user["user_id"], self.chat_id, stat_name, 1, conn)
                
                # Списываем опыт
                self.db.update_user(
                    user["user_id"], 
                    self.chat_id, 
                    conn=conn,
                    exp=user["exp"] - 100
                )
                
                # Логируем событие
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "upgrade",
                    f"Повысил {stat_name_ru} на 1",
                    conn=conn
                )
            
            # Получаем обновлённые данные
            updated_user = self.db.get_user(user["user_id"], self.chat_id)
            updated_stats = self.db.get_player_stats(user["user_id"], self.chat_id)
            
            msg = (
                f"✅ Характеристика повышена!\n\n"
                f"📈 {stat_name_ru} теперь: {updated_stats[stat_name]}/100\n"
                f"⭐ Осталось опыта: {updated_user['exp']}"
            )
            
            # Пытаемся удалить сообщение с меню
            try:
                self.bot.delete_message(call.message.chat.id, call.message.message_id)
            except:
                pass
            
            self.bot.send_message(call.message.chat.id, msg)
            self.bot.answer_callback_query(call.id, f"✅ {stat_name_ru} +1")
            
        except Exception as e:
            logger.error(f"Ошибка при улучшении: {e}")
            self.bot.answer_callback_query(call.id, "❌ Ошибка")
    
    # ---------- ОСНОВНОЙ ОБРАБОТЧИК ТЕКСТОВЫХ СООБЩЕНИЙ ----------
    def text(self, m):
        user_id = m.from_user.id
        text = m.text.strip()
        logger.info(f"📨 Получено сообщение: '{text}' от {user_id}")
        
        # Проверяем, является ли сообщение ссылкой на поддерживаемый сервис
        if self._is_supported_url(text):
            user = self.db.get_user(user_id, self.chat_id)
            if not user:
                user = self.db.get_or_create_user(
                    user_id,
                    self.chat_id,
                    m.from_user.first_name,
                    m.from_user.username or ""
                )
            self._handle_media_request(m, user, text)
            return

        # Проверяем, является ли сообщение ответом на другое сообщение
        reply_to_user_id = None
        if m.reply_to_message and m.reply_to_message.from_user:
            reply_to_user_id = m.reply_to_message.from_user.id
            logger.info(f"📌 Это ответ на сообщение пользователя {reply_to_user_id}")

        # Проверяем ожидание ввода
        if user_id in self.waiting_for:
            action = self.waiting_for.pop(user_id)
            logger.info(f"⏳ Обработка ожидания: {action}")

            if action == "create_gang_name":
                if self.gang_handlers:
                    self.gang_handlers.process_gang_creation(m)
            elif action == "transfer_amount":
                if self.transfers_handlers:
                    self.transfers_handlers.process_transfer_amount(m)
            elif action == "transfer_target":
                if self.transfers_handlers:
                    self.transfers_handlers.process_transfer_target(m)
            elif action == "gang_deposit":
                if self.gang_handlers:
                    self.gang_handlers.process_gang_deposit(m)
            elif action == "gang_withdraw":
                if self.gang_handlers:
                    self.gang_handlers.process_gang_withdraw(m)
            elif action == "donate_blatnaya":
                if self.economy_handlers:
                    try:
                        amount = int(m.text.strip())
                        fake_call = type('Call', (), {
                            'message': m,
                            'data': 'donate_blatnaya',
                            'id': None,
                            'is_fake': True
                        })()
                        user = self.db.get_user(m.from_user.id, self.chat_id)
                        self.economy_handlers.process_donate_blatnaya(fake_call, user, amount)
                    except ValueError:
                        self.bot.send_message(m.chat.id, "❌ Введите числовую сумму!")
                return
            elif action == "duel_target":
                if self.minigames_handlers:
                    try:
                        target_id = int(m.text.strip())
                        self.minigames_handlers.process_duel_target(m, target_id)
                    except ValueError:
                        self.bot.send_message(m.chat.id, "❌ Введите числовой ID!")
                return
            return

        # Проверяем, не в процессе ли игры
        if user_id in self.mini_games:
            game_data = self.mini_games[user_id]
            if game_data.get("step") == "waiting_bet":
                game_type = game_data.get("game")
                try:
                    bet = int(text)
                    if game_type in MINI_GAMES:
                        min_bet = MINI_GAMES[game_type]["min_bet"]
                        max_bet = MINI_GAMES[game_type]["max_bet"]
                        if bet < min_bet or bet > max_bet:
                            self.bot.send_message(
                                m.chat.id,
                                f"❌ Ставка должна быть от {min_bet} до {max_bet}🚬"
                            )
                            if user_id in self.mini_games:
                                del self.mini_games[user_id]
                            return

                    if self.minigames_handlers:
                        fake_call = type('Call', (), {
                            'message': m,
                            'data': f"mini_game_{game_type}_bet_{bet}",
                            'id': None,
                            'is_fake': True
                        })()

                        user = self.db.get_user(user_id, self.chat_id)
                        if not user:
                            user = self.db.get_or_create_user(
                                user_id,
                                self.chat_id,
                                m.from_user.first_name,
                                m.from_user.username or ""
                            )

                        if game_type == "dice":
                            self.minigames_handlers.play_dice(fake_call, user, bet)
                        elif game_type == "slots":
                            self.minigames_handlers.play_slots(fake_call, user, bet)
                        elif game_type == "roulette":
                            self.minigames_handlers.play_roulette(fake_call, user, bet)
                        elif game_type == "coin":
                            self.minigames_handlers.show_coin_choice(fake_call, user, bet)

                        if user_id in self.mini_games:
                            del self.mini_games[user_id]

                except ValueError:
                    self.bot.send_message(m.chat.id, "❌ Введи число!")
                    if user_id in self.mini_games:
                        del self.mini_games[user_id]
                return

        # Получаем пользователя
        user = self.db.get_user(user_id, self.chat_id)
        if not user:
            user = self.db.get_or_create_user(
                user_id,
                self.chat_id,
                m.from_user.first_name,
                m.from_user.username or ""
            )

        # Сначала проверяем команды инвентаря
        if self.inventory_handlers:
            result = self.inventory_handlers.handle_text_command(m, user, text)
            if result:
                logger.info(f"✅ Команда обработана инвентарём: {result}")
                return

        # Если не инвентарь, проверяем по словарю команд и с числом
        text_lower = text.lower().strip()
        
        # Сначала пробуем распарсить команду с числом
        cmd, bet, target_id = self.parse_command_with_number(text_lower)
        
        # Обработка пополнения блатной казны
        if cmd == "donate_blatnaya" and bet is not None:
            logger.info(f"💰 Обнаружено пополнение блатной казны: {bet}")
            if self.economy_handlers:
                fake_call = type('Call', (), {
                    'message': m,
                    'data': 'donate_blatnaya',
                    'id': None,
                    'is_fake': True
                })()
                self.economy_handlers.process_donate_blatnaya(fake_call, user, bet)
            return True
        
        # Обработка перевода с суммой
        if cmd == "transfer_with_amount" and bet is not None:
            logger.info(f"💰 Обнаружен перевод с суммой: {bet}")
            if self.transfers_handlers:
                fake_call = type('Call', (), {
                    'message': m,
                    'data': 'transfer',
                    'id': None,
                    'is_fake': True
                })()
                self.transfers_handlers.start_transfer_with_amount(fake_call, user, bet)
            return True
        
        # Если это дуэль и есть reply, используем ID из reply
        if cmd == "dice_duel" and bet is not None and reply_to_user_id is not None:
            logger.info(f"🎯 Обнаружена дуэль в ответ на сообщение: target={reply_to_user_id}, bet={bet}")
            if self.minigames_handlers:
                if self.minigames_handlers.base_handlers is None:
                    self.minigames_handlers.base_handlers = self
                fake_call = type('Call', (), {
                    'message': m,
                    'data': cmd,
                    'id': None,
                    'is_fake': True
                })()
                self.minigames_handlers.handle_duel_direct(fake_call, user, bet, reply_to_user_id)
            return True
        elif cmd == "dice_duel" and target_id is not None:
            # Дуэль с ID и ставкой (прямое сообщение)
            if self.minigames_handlers:
                if self.minigames_handlers.base_handlers is None:
                    self.minigames_handlers.base_handlers = self
                fake_call = type('Call', (), {
                    'message': m,
                    'data': cmd,
                    'id': None,
                    'is_fake': True
                })()
                self.minigames_handlers.handle_duel_direct(fake_call, user, bet, target_id)
            return True
        elif bet is not None:
            # Обычная игра со ставкой
            if self.minigames_handlers:
                if self.minigames_handlers.base_handlers is None:
                    self.minigames_handlers.base_handlers = self
                fake_call = type('Call', (), {
                    'message': m,
                    'data': cmd,
                    'id': None,
                    'is_fake': True
                })()
                self.minigames_handlers.handle_game_command(fake_call, user, cmd, bet)
            return True

        # Если не нашли с числом, проверяем обычные команды
        if text_lower in self.TEXT_COMMANDS:
            logger.info(f"✅ Найдена команда: '{text_lower}' -> {self.TEXT_COMMANDS[text_lower]}")
            if self.handle_text_command(m, text):
                return

        logger.info(f"ℹ️ Игнорируем сообщение: '{text}' - не является командой")

    # ---------- ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ ----------
    def process_heal(self, call, user):
        cost = calculate_heal_cost(user["health"])

        if user["cigarettes"] < cost:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Недостаточно сигарет! Нужно {cost}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        try:
            with self.db.transaction() as conn:
                self.db.update_user(
                    user["user_id"], self.chat_id, conn=conn,
                    health=MAX_HEALTH,
                    cigarettes=user["cigarettes"] - cost
                )
        except Exception as e:
            logger.error(f"Ошибка при лечении: {e}")
            self.bot.send_message(call.message.chat.id, f"❌ Ошибка: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")
            return

        self.bot.send_message(
            call.message.chat.id,
            f"✅ Ты вылечился!\n"
            f"❤️ Здоровье: 100/100\n"
            f"💰 Потрачено: {cost}🚬\n"
            f"💳 Осталось: {format_number(user['cigarettes'] - cost)}🚬"
        )
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id, "✅ Здоровье восстановлено")

    def show_top_authority(self, call, user):
        top_users = self.db.get_top_by_authority(self.chat_id, limit=10)

        msg = "👑 ТОП-10 ПО АВТОРИТЕТУ\n\n"
        for i, u in enumerate(top_users, 1):
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
            msg += f"{medal} {u['name']} — {u['authority']} авторитета\n"

        msg += "\nтоп – топ по сигаретам"

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ОБРАБОТЧИК CALLBACK'ОВ ----------
    def callback_query(self, call):
        try:
            user_id = call.from_user.id
            current_time = now()

            last_time = self.last_callback_time.get(user_id, 0)
            if current_time - last_time < 0.5:
                self.bot.answer_callback_query(call.id)
                return
            self.last_callback_time[user_id] = current_time

            call_id = f"{user_id}_{call.message.message_id}_{call.data}"
            if call_id in self.processed_calls:
                self.bot.answer_callback_query(call.id)
                return
            self.processed_calls.add(call_id)

            if len(self.processed_calls) > 1000:
                self.processed_calls = set(list(self.processed_calls)[-500:])

            user = self.db.get_user(user_id, self.chat_id)
            if not user:
                user = self.db.get_or_create_user(
                    user_id,
                    self.chat_id,
                    call.from_user.first_name,
                    call.from_user.username or ""
                )

            data = call.data
            logger.info(f"📞 Callback: {data} от user={user_id}")

            if is_in_carcer(user):
                if data not in ["profile", "heal", "back_main", "heal_confirm", "quests"]:
                    self.bot.send_message(
                        call.message.chat.id,
                        "🔒 Ты в карцере! Отдыхай и лечись."
                    )
                    self.bot.answer_callback_query(call.id, "⛓️ Ты в карцере!")
                    return

            # --- Основные меню ---
            if data == "profile":
                self.show_profile_callback(call, user)
                self.bot.answer_callback_query(call.id)
            elif data == "work":
                if self.economy_handlers:
                    self.economy_handlers.handle_work(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "crime":
                if self.economy_handlers:
                    self.economy_handlers.handle_crime(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "economy_menu":
                if self.economy_handlers:
                    self.economy_handlers.show_economy_info(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "inventory":
                if self.inventory_handlers:
                    self.inventory_handlers.show_inventory(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "transfer":
                if self.transfers_handlers:
                    self.transfers_handlers.start_transfer(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "heal":
                self.handle_heal(call, user)
            elif data == "heal_confirm":
                self.process_heal(call, user)
            elif data == "auction":
                if self.economy_handlers:
                    self.economy_handlers.show_auction(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "top":
                self.show_top(call, user)
                self.bot.answer_callback_query(call.id)
            elif data == "top_authority":
                self.show_top_authority(call, user)
            elif data == "daily":
                if self.economy_handlers:
                    self.economy_handlers.handle_daily(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "quests":
                self.show_quests(call, user)
            elif data == "back_main":
                self.back_to_main(call, user)
                self.bot.answer_callback_query(call.id)

            # --- Магазин и предметы ---
            elif data == "shop":
                if self.inventory_handlers:
                    self.inventory_handlers.show_shop(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("shop_page_"):
                if self.inventory_handlers:
                    page = int(data.split("_")[2])
                    self.inventory_handlers.show_shop_page(call, user, page)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("buy_"):
                if self.inventory_handlers:
                    item_name = data[4:]
                    self.inventory_handlers.buy_item(call, user, item_name)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("sell_num_"):
                if self.inventory_handlers:
                    item_number = int(data.split("_")[2])
                    self.inventory_handlers.sell_item_by_number_callback(call, user, item_number)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("use_num_"):
                if self.inventory_handlers:
                    item_number = int(data.split("_")[2])
                    self.inventory_handlers.use_item_by_number_callback(call, user, item_number)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("confirm_use_num_"):
                if self.inventory_handlers:
                    item_number = int(data.split("_")[3])
                    self.inventory_handlers.confirm_use_item_by_number(call, user, item_number)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "cancel_use":
                if self.inventory_handlers:
                    self.inventory_handlers.cancel_use(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Активности (экономика) ---
            elif data.startswith("work_"):
                if self.economy_handlers:
                    self.economy_handlers.process_work(call, user, data)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("crime_"):
                if self.economy_handlers:
                    self.economy_handlers.process_crime(call, user, data)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("bid_"):
                if self.economy_handlers:
                    bid_amount = int(data.split("_")[1])
                    self.economy_handlers.place_bid(call, user, bid_amount)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Камеры ---
            elif data == "cell_info":
                if self.cell_handlers:
                    self.cell_handlers.show_cell_info(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "cell_occupy":
                if self.cell_handlers:
                    self.cell_handlers.handle_occupy_cell(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "cell_join_menu":
                if self.cell_handlers:
                    self.cell_handlers.show_available_cells(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "cell_invite_menu":
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_invite_menu(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("join_request_"):
                if self.cell_handlers:
                    cell_id = int(data.split("_")[2])
                    self.cell_handlers.handle_join_request(call, user, cell_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("accept_join_"):
                if self.cell_handlers:
                    invite_id = int(data.split("_")[2])
                    self.cell_handlers.handle_accept_join(call, user, invite_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("reject_join_"):
                if self.cell_handlers:
                    invite_id = int(data.split("_")[2])
                    self.cell_handlers.handle_reject_join(call, user, invite_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("invite_player_"):
                if self.cell_handlers:
                    target_user_id = int(data.split("_")[2])
                    self.cell_handlers.handle_send_invitation(call, user, target_user_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("accept_invite_"):
                if self.cell_handlers:
                    invite_id = int(data.split("_")[2])
                    self.cell_handlers.handle_accept_invitation(call, user, invite_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("reject_invite_"):
                if self.cell_handlers:
                    invite_id = int(data.split("_")[2])
                    self.cell_handlers.handle_reject_invitation(call, user, invite_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("cell_kick_"):
                if self.cell_handlers:
                    mate_id = int(data.split("_")[2])
                    self.cell_handlers.handle_kick_mate(call, user, mate_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("fight_game_"):
                if self.cell_handlers:
                    mate_id = int(data.split("_")[2])
                    self.cell_handlers.handle_cell_action(call, user, f"fight_game_{mate_id}")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("fight_skip_"):
                if self.cell_handlers:
                    mate_id = int(data.split("_")[2])
                    self.cell_handlers.handle_cell_action(call, user, f"fight_skip_{mate_id}")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("fight_speed_click_"):
                if self.cell_handlers:
                    parts = data.split("_")
                    mate_id = int(parts[3])
                    self.cell_handlers.handle_cell_action(call, user, f"fight_speed_click_{mate_id}")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("fight_find_choice_"):
                if self.cell_handlers:
                    parts = data.split("_")
                    choice_index = int(parts[3])
                    mate_id = int(parts[4])
                    self.cell_handlers.handle_cell_action(call, user, f"fight_find_choice_{choice_index}_{mate_id}")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("fight_reaction_stop_"):
                if self.cell_handlers:
                    parts = data.split("_")
                    mate_id = int(parts[3])
                    self.cell_handlers.handle_cell_action(call, user, f"fight_reaction_stop_{mate_id}")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("cell_"):
                if self.cell_handlers:
                    self.cell_handlers.handle_cell_action(call, user, data)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Квесты ---
            elif data.startswith("claim_quest_"):
                user_quest_id = int(data.split("_")[2])
                self.claim_quest(call, user, user_quest_id)
            elif data.startswith("claim_daily_"):
                user_daily_quest_id = int(data.split("_")[2])
                self.claim_daily_quest(call, user, user_daily_quest_id)

            # --- Банды ---
            elif data == "gang":
                if self.gang_handlers:
                    self.gang_handlers.handle_gang(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "create_gang":
                if self.gang_handlers:
                    self.gang_handlers.create_gang_start(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "join_gang":
                if self.gang_handlers:
                    self.gang_handlers.process_join_gang(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("join_gang_"):
                if self.gang_handlers:
                    gang_id = int(data.split("_")[2])
                    self.gang_handlers.process_join_gang_request(call, user, gang_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "gang_members":
                if self.gang_handlers:
                    self.gang_handlers.show_gang_members(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "gang_info":
                if self.gang_handlers:
                    self.gang_handlers.show_gang_info(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "gang_treasury":
                if self.gang_handlers:
                    self.gang_handlers.show_gang_treasury(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "gang_diplomacy":
                if self.gang_handlers:
                    self.gang_handlers.show_diplomacy(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "declare_war":
                if self.gang_handlers:
                    self.gang_handlers.declare_war(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("declare_war_"):
                if self.gang_handlers:
                    gang_id = int(data.split("_")[2])
                    self.gang_handlers.declare_war_to_gang(call, user, gang_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "gang_stats":
                if self.gang_handlers:
                    self.gang_handlers.show_gang_stats(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data in ["gang_deposit", "gang_withdraw", "gang_distribute", "gang_treasury_stats"]:
                if self.gang_handlers:
                    self.gang_handlers.handle_gang_treasury_actions(call, user, data)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Мини-игры ---
            elif data == "show_mini_games_list":
                if self.minigames_handlers:
                    self.minigames_handlers.show_mini_games_list(call, user)
                    self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("mini_game_"):
                if self.minigames_handlers:
                    parts = data.split("_")
                    if len(parts) >= 3:
                        game_type = parts[2]
                        if len(parts) == 3:
                            self.minigames_handlers.handle_game_command(call, user, game_type)
                            self.bot.answer_callback_query(call.id)
                        elif len(parts) == 5 and parts[3] == "bet":
                            bet = int(parts[4])
                            if game_type == "dice":
                                self.minigames_handlers.play_dice(call, user, bet)
                            elif game_type == "slots":
                                self.minigames_handlers.play_slots(call, user, bet)
                            elif game_type == "roulette":
                                self.minigames_handlers.play_roulette(call, user, bet)
                            elif game_type == "coin":
                                self.minigames_handlers.show_coin_choice(call, user, bet)
                                self.bot.answer_callback_query(call.id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("coin_choice_"):
                if self.minigames_handlers:
                    parts = data.split("_")
                    choice = parts[2]
                    bet = int(parts[3])
                    self.minigames_handlers.play_coin(call, user, bet, choice)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Дуэль ---
            elif data.startswith("accept_duel_"):
                duel_id = data[12:]
                if self.minigames_handlers:
                    self.minigames_handlers.accept_duel(call, user, duel_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data.startswith("reject_duel_"):
                duel_id = data[12:]
                if self.minigames_handlers:
                    self.minigames_handlers.reject_duel(call, user, duel_id)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")

            # --- Переводы ---
            elif data.startswith("confirm_"):
                if self.transfers_handlers:
                    self.transfers_handlers.handle_confirmation(call, user, data)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            elif data == "cancel":
                if self.transfers_handlers:
                    self.transfers_handlers.cancel_action(call, user)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Система не готова")
            
            # --- Прокачка характеристик ---
            elif data.startswith("upgrade_"):
                stat_name = data.split("_")[1]
                self.process_upgrade(call, user, stat_name)
            else:
                self.bot.answer_callback_query(call.id, "❌ Неизвестная команда")

        except Exception as e:
            logger.error(f"Ошибка в callback_query: {e}")
            traceback.print_exc()
            try:
                self.bot.answer_callback_query(call.id, "❌ Произошла ошибка")
            except Exception:
                pass

    def cleanup(self):
        if self.event_manager:
            self.event_manager.running = False
