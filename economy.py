import random
import time
import json
import logging
from telebot import types
from config import *
from utils import *
from keyboards import main_ikb
from utils import get_stat_name_ru

# Настройка логирования
logger = logging.getLogger(__name__)

class EconomyHandlers:
    """Обработчики экономики: работа, криминал, аукцион, ежедневная, информация о казнах"""
    
    def __init__(self, bot, db, buff_system, health_system):
        self.bot = bot
        self.db = db
        self.buff_system = buff_system
        self.health_system = health_system
        self.quest_system = None
        self.economy_manager = None
        self.inventory_system = None
        self.base_handlers = None
        self.chat_id = None

    # ---------- ИНФОРМАЦИЯ ОБ ЭКОНОМИКЕ ----------
    def show_economy_info(self, call, user):
        """Показать информацию о состоянии экономики тюрьмы"""
        self.chat_id = call.message.chat.id
        
        if not hasattr(self, 'economy_manager') or not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        economy = self.economy_manager

        prison_balance = economy.treasury.get_balance('prison')
        game_balance = economy.treasury.get_balance('game')
        blatskaya_balance = economy.treasury.get_balance('blatskaya')
        district_balance = economy.treasury.get_balance('district')
        district_reserve = economy.treasury.get_reserve()

        salary_available = economy.salary.get_available_fund()
        salary_max = economy.salary.daily_fund
        bonus_available = economy.bonus.get_available_fund()
        bonus_max = economy.bonus.max_fund
        shop_budget_max = economy.get_shop_budget_max()

        # Инфляционные коэффициенты
        work_inflation = economy.get_inflation_factor("work")
        crime_inflation = economy.get_inflation_factor("crime")
        shop_inflation = economy.get_inflation_factor("shop")
        daily_inflation = economy.get_inflation_factor("daily")
        auction_inflation = economy.get_inflation_factor("auction")
        heal_inflation = economy.get_inflation_factor("heal")

        resources_list = []
        resource_names = {
            'boards': 'доски',
            'food': 'еда',
            'books': 'книги',
            'vegetables': 'овощи',
            'tools': 'инструменты'
        }
        resource_icons = {
            'boards': '🪵',
            'food': '🍖',
            'books': '📚',
            'vegetables': '🥕',
            'tools': '🔧'
        }

        for resource in RESOURCE_TYPES:
            quantity = economy.resource.get_quantity(resource)
            price = economy.resource.get_price(resource)
            if quantity > 0:
                icon = resource_icons.get(resource, '📦')
                name = resource_names.get(resource, resource)
                resources_list.append(f"{icon}{name} {quantity} шт. (рынок {price}🚬)")

        resources_text = "\n   ".join(resources_list) if resources_list else "нет"

        cells_count = self.db.execute(
            "SELECT COUNT(*) as cnt FROM cells WHERE chat_id=? AND (user1_id IS NOT NULL OR user2_id IS NOT NULL)",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )['cnt'] or 0

        gangs_count = self.db.execute(
            "SELECT COUNT(*) as cnt FROM gangs WHERE chat_id=?",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )['cnt'] or 0

        gang_members = self.db.execute(
            "SELECT COUNT(*) as cnt FROM users WHERE chat_id=? AND gang_id>0",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )['cnt'] or 0

        cells_expense = cells_count * CELL_MAINTENANCE_COST
        gangs_expense = gangs_count * GANG_BASE_COST + max(0, gang_members - gangs_count) * GANG_PER_MEMBER_COST

        shop_items = economy.market.get_all_items()
        total_shop_value = 0
        for item in shop_items:
            total_shop_value += item['price'] * item['quantity']

        msg = (
            f"🏛️ ОКРУГ: {format_number(district_balance)}🚬"
            f"{f' (резерв: {format_number(district_reserve)}🚬)' if district_reserve > 0 else ''}\n\n"

            f"🏦 КАЗНА ТЮРЬМЫ: {format_number(prison_balance)}🚬\n"
            f"   ├─ Фонд зарплат: {format_number(salary_available)}🚬 / {format_number(salary_max)}🚬 (осталось)\n"
            f"   ├─ Бюджет магазина: {format_number(shop_budget_max)}🚬 (макс.)\n"
            f"   ├─ Фонд бонусов: {format_number(bonus_available)}🚬 / {format_number(bonus_max)}🚬 (осталось)\n"
            f"   └─ Резерв: {format_number(prison_balance - salary_max - shop_budget_max - bonus_max)}🚬 (не распределено)\n"
            f"\n"
            f"📊 ИНФЛЯЦИЯ:\n"
            f"   • Работа: x{work_inflation:.2f}\n"
            f"   • Криминал: x{crime_inflation:.2f}\n"
            f"   • Магазин: x{shop_inflation:.2f}\n"
            f"   • Бонусы: x{daily_inflation:.2f}\n"
            f"   • Аукцион: x{auction_inflation:.2f}\n"
            f"   • Лечение: x{heal_inflation:.2f}\n"
            f"\n"
            f"🎮 ИГРОВАЯ КАЗНА: {format_number(game_balance)}🚬\n"
            f"💀 БЛАТНАЯ КАЗНА: {format_number(blatskaya_balance)}🚬\n"
            f"\n"
            f"📦 НА СКЛАДЕ:\n"
            f"   {resources_text}\n"
            f"\n"
            f"💰 ДОСТУПНО ЗАРПЛАТ СЕГОДНЯ: {format_number(salary_available)}🚬\n"
            f"\n"
            f"🏠 КАМЕРЫ: {cells_count} шт. (расход {cells_expense}🚬/день)\n"
            f"💀 БАНДЫ: {gangs_count} шт., участников: {gang_members} (расход {gangs_expense}🚬/день)\n"
            f"🛒 ТОВАРОВ В МАГАЗИНЕ: на {format_number(total_shop_value)}🚬\n"
            f"\n"
            f"💡 Ставки налогов: 5-20% | Авантюры: 20% в блатную"
        )

        full_msg = create_beautiful_message(
            "💰 ЭКОНОМИКА ТЮРЬМЫ",
            msg,
            "Выбери действие текстовой командой: работа, криминал, аукцион, ежедневная, магазин"
        )

        ikb = types.InlineKeyboardMarkup(row_width=2)
        ikb.add(
            types.InlineKeyboardButton("💼 Работа", callback_data="work"),
            types.InlineKeyboardButton("🎲 Криминал", callback_data="crime"),
            types.InlineKeyboardButton("💰 Аукцион", callback_data="auction"),
            types.InlineKeyboardButton("🎁 Ежедневная", callback_data="daily"),
            types.InlineKeyboardButton("🛒 Магазин", callback_data="shop"),
            types.InlineKeyboardButton("🔄 Обновить", callback_data="economy_menu"),
            types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main")
        )

        self.bot.send_message(call.message.chat.id, full_msg, reply_markup=ikb, parse_mode='HTML')

        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- РАБОТА ----------
    def handle_work(self, call, user):
        """Показать меню работы"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [economy] handle_work: user={user['user_id']}")
        
        can, reason = can_do_action(user, "work")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not cooldown_ok(user["last_work"], WORK_CD):
            time_left = WORK_CD - (now() - user["last_work"])
            self.bot.send_message(
                call.message.chat.id,
                f"⏳ Отдохни еще {format_time(time_left)}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        # Получаем инфляционный коэффициент для работы
        if self.economy_manager:
            work_inflation = self.economy_manager.get_inflation_factor("work")
            work_range_info = f" (с учётом инфляции x{work_inflation:.2f})"
        else:
            work_range_info = ""

        msg = create_beautiful_message(
            "💼 РАБОТА",
            f"Выбери работу, написав её название:{work_range_info}\n\n"
            "🍳 кухня     | 5-15🚬  | +1 авт.\n"
            "⚒️ мастерская | 8-20🚬  | +2 авт.\n"
            "📚 библиотека | 3-10🚬  | +3 авт.\n"
            "🪵 лесопилка  | 10-25🚬 | +2 авт.\n"
            "🚜 поле       | 15-30🚬 | +3 авт.\n\n"
            "Пример: кухня",
            "💡 Работа даёт сигареты, опыт и авторитет"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_work(self, call, user, work_type):
        """Обработка выбранной работы"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [economy] process_work: user={user['user_id']}, work_type={work_type}")
        
        if not cooldown_ok(user["last_work"], WORK_CD):
            time_left = WORK_CD - (now() - user["last_work"])
            self.bot.send_message(
                call.message.chat.id,
                f"⏳ Отдохни еще {format_time(time_left)}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        if not self.economy_manager:
            logger.error("❌ economy_manager не найден в EconomyHandlers")
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
            return
        
        work_data = {
            "work_kitchen": {"min": 5, "max": 15, "exp": 8, "health": -3, "authority": 1, "resource": "food"},
            "work_workshop": {"min": 8, "max": 20, "exp": 10, "health": -5, "authority": 2, "resource": "tools"},
            "work_library": {"min": 3, "max": 10, "exp": 15, "health": -2, "authority": 3, "resource": "books"},
            "work_sawmill": {"min": 10, "max": 25, "exp": 12, "health": -8, "authority": 2, "resource": "boards"},
            "work_field": {"min": 15, "max": 30, "exp": 15, "health": -10, "authority": 3, "resource": "vegetables"}
        }

        data = work_data.get(work_type, {"min": 5, "max": 15, "exp": 10, "health": -5, "authority": 2, "resource": None})
        base_reward = random.randint(data["min"], data["max"])
        exp_gain = data["exp"]
        health_loss = data["health"]
        authority_gain = data["authority"]

        can_work, max_salary = self.economy_manager.salary.allocate_work(work_type)
        if not can_work:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Сегодня рабочие места закончились. Приходи завтра! (макс. зарплата: {max_salary}🚬)"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        # Получаем инфляционный коэффициент для работы
        inflation_factor = self.economy_manager.get_inflation_factor("work")
        
        # Применяем инфляцию к базовой награде
        inflated_reward = int(base_reward * inflation_factor)
        inflated_reward = max(MIN_WORK_REWARD, min(MAX_WORK_REWARD, inflated_reward))

        if self.buff_system:
            multiplier = self.buff_system.get_work_multiplier(user)
            reward = int(inflated_reward * multiplier)
            fail_chance = 10
            if self.buff_system.has_buff(user, "luck"):
                fail_chance -= 5
        else:
            reward = inflated_reward
            fail_chance = 10

        if random.randint(1, 100) <= fail_chance:
            self._process_work_failure(call, user, exp_gain, health_loss, authority_gain, work_type)
        else:
            self._process_work_success(call, user, reward, exp_gain, health_loss, authority_gain, work_type, data.get("resource"), inflation_factor)

    def _process_work_success(self, call, user, reward, exp_gain, health_loss, authority_gain, work_type, resource_key=None, inflation_factor=1.0):
        try:
            logger.info(f"🔍 [economy] _process_work_success: user={user['user_id']}, work_type={work_type}, reward={reward}")
            
            new_health = apply_health_effect(user, health_loss)
            new_authority = user.get("authority", 0) + authority_gain
    
            level_up, new_rank = check_level_up({**user, "authority": new_authority})
    
            with self.db.transaction() as conn:
                updates = {
                    "cigarettes": user["cigarettes"] + reward,
                    "exp": user["exp"] + exp_gain,
                    "health": new_health,
                    "last_work": now(),
                    "authority": new_authority
                }
                if level_up:
                    updates["rank"] = new_rank
                
                self.db.update_user(user["user_id"], self.chat_id, conn=conn, **updates)
                
                if self.economy_manager:
                    self.economy_manager.treasury.subtract('prison', reward, f"work payment to {user['user_id']}", conn)
                    
                    if resource_key:
                        produced = random.randint(1, 3)
                        self.economy_manager.resource.add(resource_key, produced, conn)
                        
                        self.db.add_work_stats(
                            self.chat_id, 
                            work_type, 
                            reward, 
                            produced, 
                            conn=conn
                        )
                    
                    self.economy_manager.salary.finalize_work(work_type, reward)
    
                self.db.log_transaction(
                    self.chat_id,
                    0,
                    user["user_id"],
                    reward,
                    "work",
                    conn=conn
                )
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "work",
                    f"Работал {work_type}, заработал {reward}🚬 (инфляция x{inflation_factor:.2f})",
                    conn=conn
                )
    
            # ===== ПРОКАЧКА ХАРАКТЕРИСТИК =====
            upgrade_messages = []
            
            # Определяем, какие статы может прокачать эта работа
            work_stat_chances = {
                "work_kitchen": [("agility", 5)],  # 5% шанс на ловкость
                "work_workshop": [("agility", 3), ("strength", 3)],  # 3% на ловкость, 3% на силу
                "work_library": [("influence", 4), ("luck", 4)],  # 4% на влияние, 4% на удачу
                "work_sawmill": [("strength", 5), ("endurance", 5)],  # 5% на силу, 5% на выносливость
                "work_field": [("strength", 6), ("endurance", 6)],  # 6% на силу, 6% на выносливость
            }
            
            chances = work_stat_chances.get(work_type, [])
            for stat_name, chance in chances:
                if random.randint(1, 100) <= chance:
                    with self.db.transaction() as conn:
                        self.db.update_player_stat(user["user_id"], self.chat_id, stat_name, 1, conn)
                        self.db.log_event(
                            self.chat_id,
                            user["user_id"],
                            "stat_upgrade",
                            f"Получил +1 к {get_stat_name_ru(stat_name)} за работу",
                            conn=conn
                        )
                    upgrade_messages.append(f"+1 к {get_stat_name_ru(stat_name)}")
            
            # Обновляем квесты
            if self.quest_system:
                self.quest_system.update_progress(user["user_id"], self.chat_id, "work", 1)
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, work_type, 1)
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", reward)
                if health_loss < 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "health_lost", abs(health_loss))
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
    
            work_desc = generate_work_desc(work_type)
            msg = create_beautiful_message(
                "💼 РАБОТА ВЫПОЛНЕНА",
                f"📝 Ты {work_desc}\n"
                f"🚬 Заработано: +{reward}\n"
                f"❤️ Здоровье: {health_loss}\n"
                f"⭐ Опыт: +{exp_gain}\n"
                f"👑 Авторитет: +{authority_gain}\n"
                f"💳 Баланс: {format_number(updated_user['cigarettes'])}"
            )
    
            if level_up:
                msg += f"\n\n🎉 ПОВЫШЕНИЕ! Новое звание: {rank_name(new_rank)}"
            
            if upgrade_messages:
                msg += f"\n\n✨ Прокачка: {', '.join(upgrade_messages)}"
    
            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
    
        except Exception as e:
            logger.error(f"❌ Ошибка в _process_work_success: {e}")
            self.bot.send_message(call.message.chat.id, "❌ Произошла ошибка")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")
    
    def _process_work_failure(self, call, user, exp_gain, health_loss, authority_gain, work_type):
        """Обработка проваленной работы"""
        try:
            logger.info(f"🔍 [economy] _process_work_failure: user={user['user_id']}")
            
            base_fine = random.randint(2, 5)
            if self.buff_system:
                fine = self.buff_system.get_loss_reduction(user, base_fine)
            else:
                fine = base_fine

            exp_gain //= 2
            health_loss *= 2
            authority_change = -2

            new_health = apply_health_effect(user, health_loss)
            new_authority = max(0, user.get("authority", 0) + authority_change)

            with self.db.transaction() as conn:
                updates = {
                    "cigarettes": max(0, user["cigarettes"] - fine),
                    "exp": user["exp"] + exp_gain,
                    "health": new_health,
                    "last_work": now(),
                    "authority": new_authority
                }
                self.db.update_user(user["user_id"], self.chat_id, conn=conn, **updates)
                
                if fine > 0 and self.economy_manager:
                    self.economy_manager.treasury.add('prison', fine, f"work fine from {user['user_id']}", conn)
                    
                    self.db.add_work_stats(
                        self.chat_id, 
                        work_type, 
                        0, 
                        0, 
                        conn=conn
                    )
                    
                    self.economy_manager.salary.finalize_work(work_type, 0)
                
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "work_fail",
                    f"Провалил работу {work_type}, штраф {fine}🚬",
                    conn=conn
                )

            if self.quest_system and health_loss < 0:
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "health_lost", abs(health_loss))
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user

            work_desc = generate_work_desc(work_type)
            msg = create_beautiful_message(
                "💼 РАБОТА ПРОВАЛЕНА",
                f"📝 Ты {work_desc}, но испортил работу\n"
                f"🚬 Штраф: -{fine} сигарет\n"
                f"❤️ Здоровье: {health_loss}\n"
                f"⭐ Опыт: +{exp_gain}\n"
                f"👑 Авторитет: {authority_change}\n"
                f"💳 Баланс: {format_number(updated_user['cigarettes'])}",
                "⚠️ Будь внимательнее!"
            )

            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)

        except Exception as e:
            logger.error(f"❌ Ошибка в _process_work_failure: {e}")
            self.bot.send_message(call.message.chat.id, "❌ Произошла ошибка")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")

    # ---------- КРИМИНАЛ ----------
    def handle_crime(self, call, user):
        """Показать меню криминала"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [economy] handle_crime: user={user['user_id']}")
        
        can, reason = can_do_action(user, "crime")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
            return

        # Получаем инфляционный коэффициент для криминала
        crime_inflation = self.economy_manager.get_inflation_factor("crime")
        crime_range_info = f" (с учётом инфляции x{crime_inflation:.2f})"

        msg = create_beautiful_message(
            "🎲 КРИМИНАЛ",
            f"Выбери тип активности:{crime_range_info}\n\n"
            "📌 авантюры – рискованные дела (КД 2ч)\n"
            "📌 мини-игры – быстрые игры без КД\n\n"
            "Пример: авантюры\n"
            "Или напиши: мини-игры\n\n"
            "⚠️ Авантюры влияют на авторитет и здоровье\n"
            "🎮 Мини-игры только на сигареты",
            "💫 Удачи!"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def show_crime_list(self, call, user):
        """Показать список авантюр"""
        self.chat_id = call.message.chat.id
        
        can, reason = can_do_action(user, "crime")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not cooldown_ok(user["last_crime"], CRIME_CD):
            time_left = CRIME_CD - (now() - user["last_crime"])
            self.bot.send_message(
                call.message.chat.id,
                f"⏳ Жди {format_time(time_left)}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if self.buff_system:
            chance = self.buff_system.get_crime_chance(user, CRIME_SUCCESS_CHANCE)
        else:
            chance = CRIME_SUCCESS_CHANCE

        # Получаем инфляционный коэффициент для криминала
        crime_inflation = self.economy_manager.get_inflation_factor("crime")

        msg = create_beautiful_message(
            "🎲 АВАНТЮРЫ",
            f"🎲 карты     | {int(20*crime_inflation)}-{int(50*crime_inflation)}🚬 | +8 авт.\n"
            f"💰 кража     | {int(30*crime_inflation)}-{int(80*crime_inflation)}🚬 | +10 авт.\n"
            f"🤝 сделка    | {int(15*crime_inflation)}-{int(40*crime_inflation)}🚬 | +12 авт.\n"
            f"🗺️ тайник    | {int(40*crime_inflation)}-{int(100*crime_inflation)}🚬 | +15 авт.\n"
            f"💣 диверсия  | {int(50*crime_inflation)}-{int(150*crime_inflation)}🚬 | +20 авт.\n\n"
            f"🎯 Шанс успеха: {chance}%\n"
            f"⏳ КД: {format_time(CRIME_CD)}\n"
            f"📈 Инфляция: x{crime_inflation:.2f}\n\n"
            "Пример: кража",
            "⚠️ Провал = потеря авторитета и здоровья"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_crime(self, call, user, crime_type):
        """Обработка выбранной авантюры"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [economy] process_crime: user={user['user_id']}, crime_type={crime_type}")
        
        if not cooldown_ok(user["last_crime"], CRIME_CD):
            time_left = CRIME_CD - (now() - user["last_crime"])
            self.bot.send_message(
                call.message.chat.id,
                f"⏳ Жди {format_time(time_left)}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        crime_data = {
            "crime_cards": {"success": (20, 50), "fail": (5, 20), "authority_success": 8, "authority_fail": -3},
            "crime_theft": {"success": (30, 80), "fail": (10, 40), "authority_success": 10, "authority_fail": -5},
            "crime_deal": {"success": (15, 40), "fail": (5, 25), "authority_success": 12, "authority_fail": -4},
            "crime_cache": {"success": (40, 100), "fail": (15, 50), "authority_success": 15, "authority_fail": -6},
            "crime_sabotage": {"success": (50, 150), "fail": (20, 80), "authority_success": 20, "authority_fail": -8}
        }

        data = crime_data.get(crime_type, {"success": (20, 50), "fail": (10, 30), "authority_success": 10, "authority_fail": -5})

        if self.buff_system:
            chance = self.buff_system.get_crime_chance(user, CRIME_SUCCESS_CHANCE)
        else:
            chance = CRIME_SUCCESS_CHANCE

        success = random.randint(1, 100) <= chance

        if success:
            self._process_crime_success(call, user, data, crime_type)
        else:
            self._process_crime_failure(call, user, data, crime_type)

    def _process_crime_success(self, call, user, data, crime_type):
        """Обработка успешной авантюры с учётом инфляции"""
        try:
            logger.info(f"🔍 [economy] _process_crime_success: user={user['user_id']}, crime_type={crime_type}")
            
            if not self.economy_manager:
                self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
                return
            
            # Получаем инфляционный коэффициент для криминала
            inflation_factor = self.economy_manager.get_inflation_factor("crime")
            
            base_reward = random.randint(*data["success"])
            exp_gain = EXP_CRIME
            health_loss = HEALTH_PER_CRIME
            authority_gain = data["authority_success"]
    
            # Применяем инфляцию
            inflated_reward = int(base_reward * inflation_factor)
            inflated_reward = max(MIN_CRIME_REWARD, min(MAX_CRIME_REWARD, inflated_reward))
    
            # Коэффициент от блатной казны
            blat_coeff = self.economy_manager.get_blatnaya_coefficient()
            
            # Применяем коэффициент к награде
            reward = int(inflated_reward * (0.8 + 0.2 * blat_coeff))
            
            if self.buff_system and self.buff_system.has_buff(user, "crime_bonus"):
                reward = int(reward * 1.3)
    
            # Налог в блатную казну (20% от полной суммы)
            crime_tax = int(reward * 0.2)
            player_reward = reward - crime_tax
    
            new_health = apply_health_effect(user, health_loss)
            new_authority = user.get("authority", 0) + authority_gain
    
            level_up, new_rank = check_level_up({**user, "authority": new_authority})
    
            with self.db.transaction() as conn:
                self.economy_manager.treasury.subtract('prison', reward, f"crime payment to {user['user_id']}", conn)
                
                self.economy_manager.treasury.add('blatskaya', crime_tax, f"crime tax from {user['user_id']}", conn)
                
                updates = {
                    "cigarettes": user["cigarettes"] + player_reward,
                    "exp": user["exp"] + exp_gain,
                    "health": new_health,
                    "kills": user.get("kills", 0) + 1,
                    "last_crime": now(),
                    "authority": new_authority
                }
                if level_up:
                    updates["rank"] = new_rank
                
                self.db.update_user(user["user_id"], self.chat_id, conn=conn, **updates)
                
                self.db.log_transaction(
                    self.chat_id,
                    0,
                    user["user_id"],
                    player_reward,
                    "crime_win",
                    conn=conn
                )
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "crime_success",
                    f"Успешная авантюра {crime_type}, выигрыш {reward}🚬, налог {crime_tax}🚬 (инфляция x{inflation_factor:.2f})",
                    conn=conn
                )
    
            # ===== ПРОКАЧКА ХАРАКТЕРИСТИК =====
            upgrade_messages = []
            
            # Шансы для разных типов авантюр
            crime_stat_chances = {
                "crime_cards": [("charisma", 8), ("luck", 8)],  # 8% на харизму, 8% на удачу
                "crime_theft": [("agility", 8), ("luck", 8)],    # 8% на ловкость, 8% на удачу
                "crime_deal": [("charisma", 8), ("influence", 8)],  # 8% на харизму, 8% на влияние
                "crime_cache": [("agility", 10), ("luck", 10)],   # 10% на ловкость, 10% на удачу
                "crime_sabotage": [("strength", 10), ("agility", 10)],  # 10% на силу, 10% на ловкость
            }
            
            chances = crime_stat_chances.get(crime_type, [])
            for stat_name, chance in chances:
                if random.randint(1, 100) <= chance:
                    with self.db.transaction() as conn:
                        self.db.update_player_stat(user["user_id"], self.chat_id, stat_name, 1, conn)
                        self.db.log_event(
                            self.chat_id,
                            user["user_id"],
                            "stat_upgrade",
                            f"Получил +1 к {get_stat_name_ru(stat_name)} за авантюру",
                            conn=conn
                        )
                    upgrade_messages.append(f"+1 к {get_stat_name_ru(stat_name)}")
    
            if self.quest_system:
                self.quest_system.update_progress(user["user_id"], self.chat_id, "crime", 1)
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "crime_success", 1)
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", player_reward)
                if health_loss < 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "health_lost", abs(health_loss))
                if authority_gain > 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "authority_gained", authority_gain)
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
    
            crime_desc = generate_crime_success()
            msg = create_beautiful_message(
                "✅ АВАНТЮРА УДАЛАСЬ!",
                f"🎲 Ты {crime_desc}\n"
                f"🚬 Добыча: +{player_reward} (налог {crime_tax}🚬 в общак)\n"
                f"❤️ Здоровье: {health_loss}\n"
                f"⭐ Опыт: +{exp_gain}\n"
                f"👑 Авторитет: +{authority_gain}\n"
                f"💳 Баланс: {format_number(updated_user['cigarettes'])}\n"
                f"📈 Инфляция: x{inflation_factor:.2f}"
            )
    
            if level_up:
                msg += f"\n\n🎉 ПОВЫШЕНИЕ! Новое звание: {rank_name(new_rank)}"
            
            if upgrade_messages:
                msg += f"\n\n✨ Прокачка: {', '.join(upgrade_messages)}"
    
            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Успех!")
    
        except Exception as e:
            logger.error(f"❌ Ошибка в _process_crime_success: {e}")
            self.bot.send_message(call.message.chat.id, "❌ Произошла ошибка")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")
    
    def _process_crime_failure(self, call, user, data, crime_type):
        """Обработка проваленной авантюры"""
        try:
            logger.info(f"🔍 [economy] _process_crime_failure: user={user['user_id']}")
            
            escape_chance = 20
            if self.buff_system and self.buff_system.has_debuff(user, "bad_luck"):
                escape_chance -= 10

            if random.randint(1, 100) <= escape_chance:
                fine = 0
                escape = "\n💨 Тебе удалось скрыться!"
                authority_loss = 0
            else:
                base_fine = random.randint(*data["fail"])
                if self.buff_system:
                    fine = self.buff_system.get_loss_reduction(user, base_fine)
                else:
                    fine = base_fine
                escape = ""
                authority_loss = data["authority_fail"]

            exp_gain = EXP_CRIME // 2
            health_loss = HEALTH_PER_CRIME * 2

            new_health = apply_health_effect(user, health_loss)
            new_authority = max(0, user.get("authority", 0) + authority_loss)

            level_down, lower_rank = check_rank_decrease({**user, "authority": new_authority})

            with self.db.transaction() as conn:
                updates = {
                    "cigarettes": max(0, user["cigarettes"] - fine),
                    "exp": user["exp"] + exp_gain,
                    "health": new_health,
                    "deaths": user.get("deaths", 0) + 1,
                    "last_crime": now(),
                    "authority": new_authority
                }
                if level_down:
                    updates["rank"] = lower_rank
                
                self.db.update_user(user["user_id"], self.chat_id, conn=conn, **updates)
                
                if fine > 0 and self.economy_manager:
                    self.economy_manager.treasury.add('prison', fine, f"crime fine from {user['user_id']}", conn)
                
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "crime_fail",
                    f"Провал авантюры {crime_type}, потеря {fine}🚬",
                    conn=conn
                )

            if self.quest_system:
                if health_loss < 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "health_lost", abs(health_loss))
                if authority_loss < 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "authority_gained", authority_loss)
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user

            crime_desc = generate_crime_failure()
            msg = create_beautiful_message(
                "❌ АВАНТЮРА ПРОВАЛИЛАСЬ",
                f"💀 Ты {crime_desc}\n"
                f"🚬 Потеряно: {fine}\n"
                f"❤️ Здоровье: {health_loss}\n"
                f"⭐ Опыт: +{exp_gain}\n"
                f"👑 Авторитет: {authority_loss}{escape}\n"
                f"💳 Баланс: {format_number(updated_user['cigarettes'])}"
            )

            if level_down:
                msg += f"\n\n📉 ПОНИЖЕНИЕ! Новое звание: {rank_name(lower_rank)}"

            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Провал")

        except Exception as e:
            logger.error(f"❌ Ошибка в _process_crime_failure: {e}")
            self.bot.send_message(call.message.chat.id, "❌ Произошла ошибка")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")

    # ---------- АУКЦИОН ----------
    def show_auction(self, call, user):
        """Показать текущий аукцион"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return
        
        auction = self.db.get_active_auction(self.chat_id)

        if not auction:
            self._create_next_auction(self.chat_id)
            auction = self.db.get_active_auction(self.chat_id)
            if not auction:
                self.bot.send_message(call.message.chat.id, "❌ Не удалось создать аукцион")
                return

        time_left = auction["end_time"] - now()
        
        # Получаем инфляционный коэффициент для аукциона
        auction_inflation = self.economy_manager.get_inflation_factor("auction")

        leader_name = "Аноним"
        if auction["current_bidder"] and auction["current_bidder"] > 0:
            leader = self.db.get_user(auction["current_bidder"], self.chat_id)
            if leader:
                leader_name = leader['name']

        msg = create_beautiful_message(
            "💰 АУКЦИОН",
            f"🎁 {auction['item_name']}\n"
            f"📝 {auction['item_effect']}\n\n"
            f"💰 Текущая ставка: {format_number(auction['current_price'])}🚬\n"
            f"⏳ Осталось: {format_time(max(0, time_left))}\n"
            f"📈 Инфляция аукциона: x{auction_inflation:.2f}\n\n"
            "📌 Чтобы сделать ставку, напиши:\n"
            f"<code>ставка [сумма]</code>\n"
            f"Пример: ставка 500\n\n"
            f"⚠️ С выигрыша будет удержан налог (5-20%)",
            f"👤 Лидер: {leader_name}"
        )

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🔄 Обновить", callback_data="auction"))
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))

        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb, parse_mode='HTML')
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def place_bid(self, call, user, bid_amount):
        """Разместить ставку на аукционе"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.answer_callback_query(call.id, "❌ Экономическая система недоступна")
            return
        
        auction = self.db.get_active_auction(self.chat_id)

        if not auction:
            self.bot.answer_callback_query(call.id, "❌ Аукцион не найден!")
            return

        if user["cigarettes"] < bid_amount:
            self.bot.answer_callback_query(call.id, "❌ Недостаточно сигарет!")
            return

        if bid_amount <= auction["current_price"]:
            self.bot.answer_callback_query(call.id, "❌ Ставка должна быть выше текущей!")
            return

        if auction["end_time"] <= now():
            self.bot.answer_callback_query(call.id, "❌ Аукцион уже завершен!")
            return

        try:
            with self.db.transaction() as conn:
                # Если есть предыдущий лидер, возвращаем ему деньги
                if auction["current_bidder"] and auction["current_bidder"] > 0:
                    prev_leader = self.db.get_user(auction["current_bidder"], self.chat_id)
                    if prev_leader:
                        self.db.update_user(
                            auction["current_bidder"],
                            self.chat_id,
                            conn=conn,
                            cigarettes=prev_leader["cigarettes"] + auction["current_price"]
                        )

                # Размещаем новую ставку
                self.db.place_bid(auction["auction_id"], user["user_id"], bid_amount, conn)

                # Списание ставки с игрока
                self.db.update_user(
                    user["user_id"],
                    self.chat_id,
                    conn=conn,
                    cigarettes=user["cigarettes"] - bid_amount
                )

                # Логируем ставку
                self.db.log_transaction(
                    self.chat_id,
                    user["user_id"],
                    0,
                    bid_amount,
                    "auction_bid",
                    conn=conn
                )

            self.bot.answer_callback_query(call.id, f"✅ Ставка {bid_amount}🚬 принята!")
            self.show_auction(call, user)

        except Exception as e:
            logger.error(f"Ошибка при ставке: {e}")
            self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    def finish_auction(self, chat_id):
        """
        Завершает активный аукцион, определяет победителя и начисляет выигрыш с налогом.
        Возвращает True, если аукцион был завершён.
        """
        auction = self.db.get_active_auction(chat_id)
        if not auction or auction['end_time'] > now():
            return False

        winner_id = auction['current_bidder']
        win_amount = auction['current_price']
        item_name = auction['item_name']
        item_effect = auction['item_effect']

        with self.db.transaction() as conn:
            # Помечаем аукцион как завершённый
            conn.execute(
                "UPDATE auctions SET status='ended', winner_id=? WHERE auction_id=?",
                (winner_id, auction['auction_id'])
            )

            if winner_id and winner_id > 0:
                winner = self.db.get_user(winner_id, chat_id)
                if winner:
                    # Рассчитываем налог на выигрыш
                    tax = self.economy_manager.tax.calculate_tax(win_amount)
                    prize = win_amount - tax

                    # Начисляем приз победителю
                    self.db.update_user(
                        winner_id,
                        chat_id,
                        conn=conn,
                        cigarettes=winner["cigarettes"] + prize
                    )

                    # Распределяем налог
                    if tax > 0:
                        self.economy_manager.tax.split_tax(
                            tax,
                            chat_id,
                            self.economy_manager.treasury,
                            f"auction win by {winner_id}",
                            conn=conn
                        )

                    # Ищем ключ предмета по названию (для выдачи в инвентарь)
                    item_key = None
                    from config import ITEMS
                    for key, data in ITEMS.items():
                        if data['display'] == item_name:
                            item_key = key
                            break
                    
                    # Если нашли ключ и есть inventory_system, выдаём предмет
                    if item_key and self.inventory_system:
                        try:
                            self.inventory_system.db.add_item(
                                winner_id, 
                                chat_id, 
                                item_key, 
                                1, 
                                conn=conn
                            )
                            item_given = True
                        except Exception as e:
                            logger.error(f"Failed to give auction item to {winner_id}: {e}")
                            item_given = False
                    else:
                        item_given = False
                        logger.warning(f"Item key not found for {item_name}")

                    # Логируем выигрыш
                    self.db.log_transaction(
                        chat_id,
                        0,
                        winner_id,
                        prize,
                        "auction_win",
                        conn=conn
                    )
                    self.db.log_event(
                        chat_id,
                        winner_id,
                        "auction_win",
                        f"Выиграл аукцион: {item_name} за {win_amount}🚬, налог {tax}🚬",
                        conn=conn
                    )

                    # Отправляем уведомление победителю
                    try:
                        item_text = f"🎁 Предмет '{item_name}' появился в твоём инвентаре!" if item_given else "🎁 Предмет будет выдан позже."
                        msg = create_beautiful_message(
                            "🎉 ПОБЕДА В АУКЦИОНЕ!",
                            f"🎁 Лот: {item_name}\n"
                            f"📝 Эффект: {item_effect}\n"
                            f"💰 Твоя ставка: {win_amount}🚬\n"
                            f"📊 Налог: {tax}🚬\n"
                            f"💳 Получено: {prize}🚬\n\n"
                            f"{item_text}",
                            "🏆 Поздравляем с победой!"
                        )
                        self.bot.send_message(winner_id, msg)
                    except Exception as e:
                        logger.error(f"Failed to notify auction winner {winner_id}: {e}")

                    logger.info(f"Player {winner_id} won auction: {item_name} for {win_amount}🚬")
            else:
                # Никто не ставил
                logger.info(f"Auction {auction['auction_id']} ended with no bids")

        # Создаём новый аукцион
        self._create_next_auction(chat_id)
        return True

    def _create_next_auction(self, chat_id):
        """Создаёт новый аукцион с учётом инфляции"""
        item = random.choice(AUCTION_ITEMS)
        base_min = item["min_price"]
        base_max = item["max_price"]
        
        # Применяем инфляцию к стартовой цене
        if self.economy_manager:
            inflation_factor = self.economy_manager.get_inflation_factor("auction")
            min_price = int(base_min * inflation_factor)
            max_price = int(base_max * inflation_factor)
        else:
            min_price = base_min
            max_price = base_max
            
        start_price = random.randint(min_price, max_price)
        self.db.create_auction(chat_id, item["name"], item["effect"], start_price)
        logger.info(f"New auction created in chat {chat_id}: {item['name']} start {start_price}🚬")
        
        # Оповещаем чат о новом аукционе
        try:
            msg = create_beautiful_message(
                "🆕 НОВЫЙ АУКЦИОН!",
                f"🎁 {item['name']}\n"
                f"📝 {item['effect']}\n"
                f"💰 Стартовая цена: {start_price}🚬\n\n"
                f"💡 Введи /auction чтобы посмотреть",
                "⚡ Торги начинаются!"
            )
            self.bot.send_message(chat_id, msg)
        except:
            pass

    # ---------- ПОПОЛНЕНИЕ БЛАТНОЙ КАЗНЫ ----------
    def handle_donate_blatnaya(self, call, user):
        """Начать пополнение блатной казны"""
        self.chat_id = call.message.chat.id
        self.bot.send_message(
            call.message.chat.id,
            "💀 ПОПОЛНЕНИЕ ОБЩАКА\n\n"
            "Введи сумму, которую хочешь пожертвовать в блатную казну:\n\n"
            "❌ /cancel для отмены"
        )
        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "donate_blatnaya"
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_donate_blatnaya(self, call, user, amount):
        """Обработка пополнения блатной казны"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
            return
        
        if amount <= 0:
            self.bot.send_message(call.message.chat.id, "❌ Сумма должна быть больше 0!")
            return
        
        if amount > user["cigarettes"]:
            self.bot.send_message(call.message.chat.id, f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬")
            return
        
        try:
            with self.db.transaction() as conn:
                self.db.update_user(
                    user["user_id"], 
                    self.chat_id, 
                    conn=conn,
                    cigarettes=user["cigarettes"] - amount
                )
                
                self.economy_manager.treasury.add('blatskaya', amount, f"donation from {user['user_id']}", conn)
                
                self.db.log_transaction(
                    self.chat_id,
                    user["user_id"],
                    0,
                    amount,
                    "donate_blatnaya",
                    conn=conn
                )
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "donate",
                    f"Пожертвовал {amount}🚬 в общак",
                    conn=conn
                )
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
            new_blat_balance = self.economy_manager.treasury.get_balance('blatskaya')
            
            msg = create_beautiful_message(
                "✅ ПОЖЕРТВОВАНИЕ ПРИНЯТО",
                f"💀 Ты пожертвовал {amount}🚬 в общак\n"
                f"💰 Твой баланс: {format_number(updated_user['cigarettes'])}🚬\n"
                f"🏦 Блатная казна: {format_number(new_blat_balance)}🚬\n\n"
                f"Чем богаче общак, тем выше награды за авантюры!",
                "🙏 Спасибо за вклад!"
            )
            
            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Пожертвование принято!")
                
        except Exception as e:
            logger.error(f"Ошибка при пожертвовании: {e}")
            self.bot.send_message(call.message.chat.id, f"❌ Ошибка: {str(e)[:50]}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")

    # ---------- МИНИ-ИГРЫ (заглушка) ----------
    def show_mini_games_list(self, call, user):
        """Показать список мини-игр"""
        self.chat_id = call.message.chat.id
        
        msg = create_beautiful_message(
            "🎮 МИНИ-ИГРЫ",
            "🎲 кости     | 10-1000🚬 | x2 при победе\n"
            "🎰 слоты     | 5-500🚬  | x50 джекпот\n"
            "🎡 рулетка   | 50-5000🚬 | x5 при победе\n"
            "🪙 монета    | 10-1000🚬 | x2 при победе\n"
            "⚔️ дуэль     | 20-2000🚬 | против игрока\n"
            "🃏 блэкджек  | 20-2000🚬 | 21 очко\n\n"
            "Пример: кости",
            f"💰 Твой баланс: {format_number(user['cigarettes'])}🚬"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ЕЖЕДНЕВНАЯ НАГРАДА ----------
    def handle_daily(self, call, user):
        """Выдать ежедневную награду с учётом инфляции"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [economy] handle_daily: user={user['user_id']}")
        
        last_daily = user.get("last_daily", 0)
        if now() - last_daily < 86400:
            time_left = 86400 - (now() - last_daily)
            self.bot.send_message(
                call.message.chat.id,
                f"⏳ Следующая награда через {format_time(time_left)}"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система временно недоступна")
            return

        # Получаем рекомендуемую сумму с учётом инфляции
        reward = self.economy_manager.bonus.get_daily_reward_amount()
        
        if reward <= 0:
            self.bot.send_message(call.message.chat.id, "❌ Сегодня бонусы закончились. Приходи завтра!")
            return

        exp = 25
        authority = random.randint(5, 15)
        
        # Получаем инфляционный коэффициент для отображения
        inflation_factor = self.economy_manager.get_inflation_factor("daily")

        if not self.economy_manager.bonus.use_fund(reward):
            self.bot.send_message(call.message.chat.id, "❌ Ошибка резервирования бонуса. Попробуй позже.")
            return

        try:
            with self.db.transaction() as conn:
                self.economy_manager.treasury.subtract('prison', reward, f"daily bonus to {user['user_id']}", conn)
                
                self.db.update_user(
                    user["user_id"], self.chat_id, conn=conn,
                    cigarettes=user["cigarettes"] + reward,
                    exp=user["exp"] + exp,
                    authority=user.get("authority", 0) + authority,
                    last_daily=now()
                )

                self.db.log_transaction(
                    self.chat_id, 0, user["user_id"], reward, "daily_reward", conn=conn
                )
            
            if self.quest_system:
                self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", reward)
                if authority > 0:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "authority_gained", authority)
            
            updated_user = self.db.get_user(user["user_id"], self.chat_id) or user

        except Exception as e:
            logger.error(f"❌ Ошибка при выдаче ежедневной награды: {e}")
            self.bot.send_message(call.message.chat.id, f"❌ Ошибка: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")
            return

        msg = create_beautiful_message(
            "🎁 ЕЖЕДНЕВНАЯ НАГРАДА",
            f"🚬 Сигареты: +{reward}\n"
            f"⭐ Опыт: +{exp}\n"
            f"👑 Авторитет: +{authority}\n"
            f"💳 Баланс: {format_number(updated_user['cigarettes'])}\n"
            f"📈 Инфляция: x{inflation_factor:.2f}",
            "💫 Заходи завтра!"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id, "✅ Награда получена!")
