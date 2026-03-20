import time
import random
import logging
from telebot import types
from config import *
from utils import *
from keyboards import *

# Настройка логирования
logger = logging.getLogger(__name__)

class GangHandlers:
    """Обработчики для банд с интеграцией экономической системы"""
    
    def __init__(self, bot, db, buff_system, health_system):
        self.bot = bot
        self.db = db
        self.buff_system = buff_system
        self.health_system = health_system
        self.economy_manager = None  # будет установлен из main
        self.base_handlers = None
        self.chat_id = None
        self.waiting_for = {}

    def get_user_mention(self, user):
        """Создаёт упоминание пользователя"""
        name = user['name']
        user_id = user['user_id']
        return f"<a href='tg://user?id={user_id}'>{name}</a>"

    # ---------- ОСНОВНОЕ МЕНЮ БАНДЫ ----------
    def handle_gang(self, call, user):
        """Показать меню банды"""
        self.chat_id = call.message.chat.id
        
        # Проверяем наличие economy_manager
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return
        
        if user["gang_id"] == 0:
            msg = create_beautiful_message(
                "🏢 СИСТЕМА БАНД",
                "Ты не состоишь в банде!\n\n"
                "📌 Преимущества банды:\n"
                "• Защита от нападений\n"
                "• Совместные заработки\n"
                "• Войны за территории\n"
                "• Дипломатия с другими бандами\n\n"
                f"⚠️ Для создания банды нужно звание {rank_name(GANG_CREATE_MIN_RANK)} или выше\n"
                f"💰 Ежедневное содержание банды: {GANG_BASE_COST}🚬 + {GANG_PER_MEMBER_COST}🚬 за каждого участника сверх лидера\n"
                f"💀 Средства списываются из блатной казны"
            )

            ikb = types.InlineKeyboardMarkup()
            if user["rank"] >= GANG_CREATE_MIN_RANK:
                ikb.add(types.InlineKeyboardButton("🏢 Создать банду", callback_data="create_gang"))
            ikb.add(types.InlineKeyboardButton("➕ Вступить", callback_data="join_gang"))
            ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
            
            self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.db.update_user(user["user_id"], self.chat_id, gang_id=0, gang_rank="")
            self.bot.send_message(
                call.message.chat.id,
                "❌ Твоя банда была удалена!",
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        is_leader = gang["leader_id"] == user["user_id"]
        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        
        # Получаем баланс блатной казны для информации
        blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')
        daily_cost = GANG_BASE_COST + (len(members) - 1) * GANG_PER_MEMBER_COST

        msg = create_beautiful_message(
            f"🏢 БАНДА: {gang['name']}",
            f"👑 Лидер: {'Ты' if is_leader else self._get_user_mention(gang['leader_id'])}\n"
            f"💰 Казна банды: {format_number(gang['cigarettes'])}🚬\n"
            f"👥 Участников: {len(members)}/{gang['member_limit']}\n"
            f"⚔️ Победы/Поражения: {gang['wins']}/{gang['losses']}\n"
            f"📊 Уровень: {gang.get('level', 1)}\n"
            f"📅 Основана: {time.strftime('%d.%m.%Y', time.localtime(gang['created']))}\n\n"
            f"💀 Ежедневное содержание: {daily_cost}🚬\n"
            f"🏦 Блатная казна: {format_number(blatskaya_balance)}🚬\n\n"
            f"💡 Используй дипломатию для установки отношений с другими бандами"
        )

        self.bot.send_message(call.message.chat.id, msg, reply_markup=self._gang_ikb(is_leader))
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def _gang_ikb(self, is_leader):
        """Создать клавиатуру для банды"""
        ikb = types.InlineKeyboardMarkup(row_width=2)
        
        ikb.add(
            types.InlineKeyboardButton("👥 Участники", callback_data="gang_members"),
            types.InlineKeyboardButton("ℹ️ Информация", callback_data="gang_info")
        )
        ikb.add(
            types.InlineKeyboardButton("💰 Казна", callback_data="gang_treasury"),
            types.InlineKeyboardButton("🤝 Дипломатия", callback_data="gang_diplomacy")
        )
        
        if is_leader:
            ikb.add(
                types.InlineKeyboardButton("⚔️ Война", callback_data="declare_war"),
                types.InlineKeyboardButton("📊 Статистика", callback_data="gang_stats")
            )
            ikb.add(
                types.InlineKeyboardButton("🔨 Управление", callback_data="gang_management")
            )
        
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
        
        return ikb

    def _get_user_mention(self, user_id):
        """Получить упоминание пользователя по ID"""
        user = self.db.get_user(user_id, self.chat_id)
        return self.get_user_mention(user) if user else f"ID:{user_id}"

    # ---------- СОЗДАНИЕ БАНДЫ ----------
    def create_gang_start(self, call, user):
        """Начать создание банды"""
        self.chat_id = call.message.chat.id
        
        if user["rank"] < GANG_CREATE_MIN_RANK:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Нужно звание {rank_name(GANG_CREATE_MIN_RANK)} или выше!\n"
                f"Твое звание: {rank_name(user['rank'])}",
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if user["gang_id"] != 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты уже в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "create_gang_name"

        self.bot.send_message(
            call.message.chat.id,
            "🏢 СОЗДАНИЕ БАНДЫ\n" + "━" * 30 + "\n"
            "📌 Придумай название банды (3-20 символов):\n\n"
            "💡 Примеры: Братки, Волки, Теневые\n"
            "🚫 Запрещены оскорбительные названия\n\n"
            "❌ /cancel для отмены"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_gang_creation(self, m):
        """Обработка создания банды"""
        self.chat_id = m.chat.id
        gang_name = m.text.strip()

        if len(gang_name) < 3 or len(gang_name) > 20:
            self.bot.send_message(m.chat.id, "❌ Название должно быть от 3 до 20 символов!")
            return

        if not gang_name.replace(' ', '').isalnum():
            self.bot.send_message(m.chat.id, "❌ Название может содержать только буквы, цифры и пробелы!")
            return

        existing = self.db.get_gang_by_name(gang_name, self.chat_id)
        if existing:
            self.bot.send_message(m.chat.id, "❌ Банда с таким названием уже существует!")
            return

        user = self.db.get_user(m.from_user.id, self.chat_id)
        if not user:
            return

        if user["gang_id"] != 0:
            self.bot.send_message(m.chat.id, "❌ Ты уже в банде!")
            return

        # Проверяем, хватит ли средств в блатной казне на первый день
        if self.economy_manager:
            blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')
            first_day_cost = GANG_BASE_COST  # только лидер, без дополнительных участников
            if blatskaya_balance < first_day_cost:
                self.bot.send_message(
                    m.chat.id, 
                    f"❌ В блатной казне недостаточно средств для содержания банды в первый день. Нужно {first_day_cost}🚬"
                )
                return

        try:
            with self.db.transaction() as conn:
                gang_id = self.db.create_gang(gang_name, user["user_id"], self.chat_id)
                
                # Сразу списываем стоимость первого дня из блатной казны
                if self.economy_manager:
                    self.economy_manager.treasury.subtract(
                        'blatskaya', 
                        GANG_BASE_COST, 
                        f"gang creation: {gang_name}", 
                        conn
                    )
                    
                    # Логируем событие
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "gang_create",
                        f"Создал банду {gang_name}, списано {GANG_BASE_COST}🚬 из блатной казны",
                        conn=conn
                    )
        except Exception as e:
            logger.error(f"Ошибка создания банды: {e}")
            self.bot.send_message(m.chat.id, f"❌ Ошибка создания банды: {str(e)[:50]}")
            return

        if gang_id:
            updated_user = self.db.get_user(user["user_id"], self.chat_id)
            new_blat_balance = self.economy_manager.treasury.get_balance('blatskaya') if self.economy_manager else 0

            msg = create_beautiful_message(
                "🏢 БАНДА СОЗДАНА!",
                f"Название: {gang_name}\n"
                f"Лидер: {self.get_user_mention(updated_user)}\n"
                f"💀 Списано за первый день: {GANG_BASE_COST}🚬 из блатной казны\n"
                f"🏦 Остаток в блатной казне: {format_number(new_blat_balance)}🚬\n\n"
                f"Теперь ты можешь:\n"
                f"• Приглашать участников\n"
                f"• Воевать с другими бандами\n"
                f"• Управлять дипломатией\n"
                f"• Собирать дань с территорий",
                "💪 Удачи в борьбе за влияние!"
            )
            self.bot.send_message(m.chat.id, msg, parse_mode='HTML', reply_markup=main_ikb())

    # ---------- ВСТУПЛЕНИЕ В БАНДУ ----------
    def process_join_gang(self, call, user):
        """Показать список доступных банд для вступления"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] != 0:
            self.bot.answer_callback_query(call.id, "❌ Ты уже в банде!")
            return

        gangs = self._get_available_gangs()

        if not gangs:
            self.bot.send_message(
                call.message.chat.id, 
                "❌ Нет доступных банд для вступления!", 
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        msg = "🏢 ВЫБЕРИ БАНДУ ДЛЯ ВСТУПЛЕНИЯ:\n" + "━" * 30 + "\n"
        ikb = types.InlineKeyboardMarkup(row_width=1)

        for gang in gangs[:10]:
            # Получаем информацию о блатной казне для предупреждения
            blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya') if self.economy_manager else 0
            daily_cost = GANG_BASE_COST + gang['members'] * GANG_PER_MEMBER_COST
            
            msg += f"• {gang['name']} (лидер: {gang['leader_name']}, участников: {gang['members']})\n"
            msg += f"  💰 Ежедневное содержание: {daily_cost}🚬\n"
            ikb.add(types.InlineKeyboardButton(
                f"🏢 {gang['name']}", 
                callback_data=f"join_gang_{gang['gang_id']}"
            ))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_join_gang_request(self, call, user, gang_id):
        """Обработка запроса на вступление в банду"""
        self.chat_id = call.message.chat.id
        
        gang = self.db.get_gang(gang_id)

        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        if user["gang_id"] != 0:
            self.bot.answer_callback_query(call.id, "❌ Ты уже состоишь в банде!")
            return

        if gang["leader_id"] == user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Ты лидер этой банды! Используй создание.")
            return

        members = self.db.get_gang_members(gang_id, self.chat_id)
        if len(members) >= gang["member_limit"]:
            self.bot.answer_callback_query(call.id, "❌ В банде нет мест!")
            return

        # Проверяем, хватит ли средств в блатной казне на дополнительного участника
        if self.economy_manager:
            blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')
            new_daily_cost = GANG_BASE_COST + len(members) * GANG_PER_MEMBER_COST
            
            if blatskaya_balance < new_daily_cost:
                self.bot.answer_callback_query(
                    call.id, 
                    f"❌ В блатной казне недостаточно средств для содержания банды с новым участником (нужно {new_daily_cost}🚬 в день)"
                )
                return

        try:
            with self.db.transaction() as conn:
                self.db.update_user(
                    user["user_id"], 
                    self.chat_id, 
                    gang_id=gang_id, 
                    gang_rank="рядовой"
                )
                
                self.db.log_event(
                    self.chat_id, 
                    user["user_id"], 
                    "gang_join", 
                    f"Вступил в банду {gang['name']}",
                    conn=conn
                )

            updated_user = self.db.get_user(user["user_id"], self.chat_id)
            new_blat_balance = self.economy_manager.treasury.get_balance('blatskaya') if self.economy_manager else 0
            new_daily_cost = GANG_BASE_COST + len(members) * GANG_PER_MEMBER_COST

            msg = create_beautiful_message(
                "✅ ТЫ ВСТУПИЛ В БАНДУ!",
                f"🏢 Банда: {gang['name']}\n"
                f"👑 Лидер: {self._get_user_mention(gang['leader_id'])}\n"
                f"💰 Казна банды: {format_number(gang['cigarettes'])}🚬\n"
                f"💀 Новый ежедневный расход: {new_daily_cost}🚬\n"
                f"🏦 Остаток в блатной казне: {format_number(new_blat_balance)}🚬\n\n"
                f"Теперь ты можешь:\n"
                f"• Участвовать в войнах банд\n"
                f"• Вносить вклад в казну\n"
                f"• Получать защиту от банды",
                "💪 Удачи в борьбе за территорию!"
            )
            self.bot.send_message(call.message.chat.id, msg, parse_mode='HTML', reply_markup=main_ikb())
            self.bot.answer_callback_query(call.id, "✅ Ты вступил в банду!")

            try:
                self.bot.send_message(
                    gang["leader_id"],
                    f"👥 {updated_user['name']} вступил в твою банду {gang['name']}!"
                )
            except:
                pass

        except Exception as e:
            logger.error(f"Ошибка при вступлении в банду: {e}")
            self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- УПРАВЛЕНИЕ БАНДОЙ ----------
    def show_gang_members(self, call, user):
        """Показать участников банды"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        members = self.db.get_gang_members(user["gang_id"], self.chat_id)
        gang = self.db.get_gang(user["gang_id"])
        
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        msg = f"👥 УЧАСТНИКИ БАНДЫ: {gang['name']}\n" + "━" * 30 + "\n"

        members.sort(key=lambda x: (x["user_id"] != gang["leader_id"], x.get("authority", 0)), reverse=True)

        for i, member in enumerate(members, 1):
            status = "👑" if member["user_id"] == gang["leader_id"] else "👤"
            rank = member.get('gang_rank', 'рядовой')
            msg += f"{i}. {status} {member['name']} — {rank} — {member['cigarettes']}🚬\n"

        msg += f"\n📊 Всего участников: {len(members)}/{gang['member_limit']}"
        
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def show_gang_info(self, call, user):
        """Показать информацию о банде"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')
        daily_cost = GANG_BASE_COST + (len(members) - 1) * GANG_PER_MEMBER_COST
        
        total_authority = sum(m.get("authority", 0) for m in members)
        total_cigarettes = sum(m["cigarettes"] for m in members)
        avg_authority = total_authority // len(members) if members else 0

        # Проверяем, сколько дней ещё продержится банда при текущей блатной казне
        days_left = blatskaya_balance // daily_cost if daily_cost > 0 else 0

        msg = create_beautiful_message(
            f"🏢 ИНФОРМАЦИЯ О БАНДЕ: {gang['name']}",
            f"👑 Лидер: {self._get_user_mention(gang['leader_id'])}\n"
            f"💰 Казна банды: {format_number(gang['cigarettes'])}🚬\n"
            f"👥 Участников: {len(members)}/{gang['member_limit']}\n"
            f"⚔️ Победы/Поражения: {gang['wins']}/{gang['losses']}\n"
            f"📊 Уровень: {gang.get('level', 1)}\n"
            f"📅 Основана: {time.strftime('%d.%m.%Y', time.localtime(gang['created']))}\n\n"
            f"📊 Статистика участников:\n"
            f"• Общий авторитет: {total_authority}\n"
            f"• Средний авторитет: {avg_authority}\n"
            f"• Общее богатство: {format_number(total_cigarettes)}🚬\n\n"
            f"💀 Экономика:\n"
            f"• Ежедневное содержание: {daily_cost}🚬\n"
            f"• Блатная казна: {format_number(blatskaya_balance)}🚬\n"
            f"• Дней до расформирования: {days_left}\n\n"
            f"📊 Отношения с другими бандами:\n"
            f"• Война: {self._count_gang_relations(gang['gang_id'], 'war')}\n"
            f"• Мир: {self._count_gang_relations(gang['gang_id'], 'peace')}\n"
            f"• Союз: {self._count_gang_relations(gang['gang_id'], 'alliance')}\n"
            f"• Нейтралитет: {self._count_gang_relations(gang['gang_id'], 'neutral')}"
        )

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, parse_mode='HTML', reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def _count_gang_relations(self, gang_id, relation_type):
        """Подсчёт количества отношений определённого типа"""
        relations = self.db.get_gang_relations(self.chat_id, gang_id)
        return sum(1 for r in relations if r["relation_type"] == relation_type)

    def show_gang_treasury(self, call, user):
        """Показать казну банды"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        daily_cost = GANG_BASE_COST + (len(members) - 1) * GANG_PER_MEMBER_COST
        blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')

        msg = create_beautiful_message(
            f"💰 КАЗНА БАНДЫ: {gang['name']}",
            f"🚬 В казне банды: {format_number(gang['cigarettes'])}\n"
            f"📊 Вместимость: {format_number(gang.get('treasury_capacity', 10000))}🚬\n\n"
            f"💀 Ежедневное содержание: {daily_cost}🚬\n"
            f"🏦 Блатная казна: {format_number(blatskaya_balance)}🚬\n\n"
            f"💡 Доступные действия:\n"
            f"• Внести вклад (пополнить казну банды)\n"
            f"• Снять средства (только лидер)\n"
            f"• Распределить между участниками"
        )

        ikb = types.InlineKeyboardMarkup(row_width=2)

        if gang["leader_id"] == user["user_id"]:
            ikb.add(
                types.InlineKeyboardButton("💵 Внести", callback_data="gang_deposit"),
                types.InlineKeyboardButton("🏧 Снять", callback_data="gang_withdraw")
            )
            ikb.add(
                types.InlineKeyboardButton("🤝 Распределить", callback_data="gang_distribute"),
                types.InlineKeyboardButton("📊 Статистика", callback_data="gang_treasury_stats")
            )
        else:
            ikb.add(types.InlineKeyboardButton("💵 Внести вклад", callback_data="gang_deposit"))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def show_gang_management(self, call, user):
        """Показать меню управления бандой (только для лидера)"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang or gang["leader_id"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Только лидер может управлять!")
            return

        msg = create_beautiful_message(
            "🔨 УПРАВЛЕНИЕ БАНДОЙ",
            f"🏢 Банда: {gang['name']}\n\n"
            f"📌 Доступные действия:\n"
            f"• Изменить описание банды\n"
            f"• Повысить/понизить участников\n"
            f"• Исключить участника\n"
            f"• Передать лидерство\n"
            f"• Расформировать банду\n\n"
            f"⚠️ Будьте осторожны с этими действиями!"
        )

        ikb = types.InlineKeyboardMarkup(row_width=2)
        ikb.add(
            types.InlineKeyboardButton("📝 Описание", callback_data="gang_edit_desc"),
            types.InlineKeyboardButton("👥 Роли", callback_data="gang_manage_roles")
        )
        ikb.add(
            types.InlineKeyboardButton("👢 Исключить", callback_data="gang_kick_member"),
            types.InlineKeyboardButton("👑 Передать", callback_data="gang_transfer_leadership")
        )
        ikb.add(
            types.InlineKeyboardButton("💥 Расформировать", callback_data="gang_disband_confirm")
        )
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))

        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- УПРАВЛЕНИЕ КАЗНОЙ ----------
    def handle_gang_treasury_actions(self, call, user, action):
        """Обработка действий с казной"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        if action == "gang_deposit":
            self.start_gang_deposit(call, user)
        elif action == "gang_withdraw":
            self.start_gang_withdraw(call, user)
        elif action == "gang_distribute":
            self.start_gang_distribute(call, user)
        elif action == "gang_treasury_stats":
            self.show_gang_treasury_stats(call, user)
        else:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Неизвестное действие")

    def start_gang_deposit(self, call, user):
        """Начать внесение в казну банды"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        if gang["cigarettes"] >= gang.get("treasury_capacity", 10000):
            self.bot.answer_callback_query(call.id, "❌ Казна банды переполнена!")
            return

        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "gang_deposit"

        self.bot.send_message(
            call.message.chat.id,
            f"💵 ВНЕСЕНИЕ В КАЗНУ БАНДЫ\n" + "━" * 30 + "\n"
            f"💳 Твой баланс: {format_number(user['cigarettes'])}🚬\n"
            f"💰 Баланс казны банды: {format_number(gang['cigarettes'])}🚬\n"
            f"📊 Вместимость: {format_number(gang.get('treasury_capacity', 10000))}🚬\n\n"
            f"📌 Введи сумму для внесения:\n\n"
            f"❌ /cancel для отмены"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_gang_deposit(self, m):
        """Обработка внесения в казну банды"""
        self.chat_id = m.chat.id
        
        try:
            amount = int(m.text)
            user = self.db.get_user(m.from_user.id, self.chat_id)

            if not user or user["gang_id"] == 0:
                self.bot.send_message(m.chat.id, "❌ Ты не в банде!")
                return

            if amount <= 0:
                self.bot.send_message(m.chat.id, "❌ Сумма должна быть больше 0!")
                return

            if amount > user["cigarettes"]:
                self.bot.send_message(m.chat.id, "❌ Недостаточно сигарет!")
                return

            gang = self.db.get_gang(user["gang_id"])
            if not gang:
                self.bot.send_message(m.chat.id, "❌ Банда не найдена!")
                return

            if gang["cigarettes"] + amount > gang.get("treasury_capacity", 10000):
                self.bot.send_message(
                    m.chat.id, 
                    f"❌ Казна переполнена! Максимум {gang.get('treasury_capacity', 10000)}🚬"
                )
                return

            try:
                with self.db.transaction() as conn:
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        cigarettes=user["cigarettes"] - amount
                    )
                    self.db.update_gang_treasury(gang["gang_id"], amount, 'add')
                    self.db.log_transaction(
                        self.chat_id, 
                        user["user_id"], 
                        0, 
                        amount, 
                        "gang_deposit",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "gang_deposit",
                        f"Внёс {amount}🚬 в казну банды {gang['name']}",
                        conn=conn
                    )

                updated_user = self.db.get_user(user["user_id"], self.chat_id)
                updated_gang = self.db.get_gang(gang["gang_id"])
                
                msg = create_beautiful_message(
                    "✅ ВКЛАД ВНЕСЕН!",
                    f"💰 Сумма: {amount}🚬\n"
                    f"💳 Твой баланс: {format_number(updated_user['cigarettes'])}🚬\n"
                    f"🏦 Баланс казны банды: {format_number(updated_gang['cigarettes'])}🚬",
                    "💪 Спасибо за вклад в общее дело!"
                )
                self.bot.send_message(m.chat.id, msg, reply_markup=main_ikb())

            except Exception as e:
                logger.error(f"Ошибка при внесении вклада: {e}")
                self.bot.send_message(m.chat.id, f"❌ Ошибка при внесении вклада: {str(e)[:50]}")

        except ValueError:
            self.bot.send_message(m.chat.id, "❌ Введи число!")

    def start_gang_withdraw(self, call, user):
        """Начать снятие из казны банды"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        if gang["leader_id"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Только лидер может снимать из казны!")
            return

        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "gang_withdraw"

        self.bot.send_message(
            call.message.chat.id,
            f"🏧 СНЯТИЕ ИЗ КАЗНЫ БАНДЫ\n" + "━" * 30 + "\n"
            f"💰 Баланс казны: {format_number(gang['cigarettes'])}🚬\n\n"
            f"📌 Введи сумму для снятия:\n\n"
            f"❌ /cancel для отмены"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_gang_withdraw(self, m):
        """Обработка снятия из казны банды"""
        self.chat_id = m.chat.id
        
        try:
            amount = int(m.text)
            user = self.db.get_user(m.from_user.id, self.chat_id)

            if not user or user["gang_id"] == 0:
                self.bot.send_message(m.chat.id, "❌ Ты не в банде!")
                return

            gang = self.db.get_gang(user["gang_id"])
            if not gang or gang["leader_id"] != user["user_id"]:
                self.bot.send_message(m.chat.id, "❌ Только лидер может снимать из казны!")
                return

            if amount <= 0:
                self.bot.send_message(m.chat.id, "❌ Сумма должна быть больше 0!")
                return

            if amount > gang["cigarettes"]:
                self.bot.send_message(m.chat.id, "❌ Недостаточно средств в казне!")
                return

            try:
                with self.db.transaction() as conn:
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        cigarettes=user["cigarettes"] + amount
                    )
                    self.db.update_gang_treasury(gang["gang_id"], amount, 'subtract')
                    self.db.log_transaction(
                        self.chat_id, 
                        0, 
                        user["user_id"], 
                        amount, 
                        "gang_withdraw",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "gang_withdraw",
                        f"Снял {amount}🚬 из казны банды {gang['name']}",
                        conn=conn
                    )

                updated_user = self.db.get_user(user["user_id"], self.chat_id)
                updated_gang = self.db.get_gang(gang["gang_id"])
                
                msg = create_beautiful_message(
                    "✅ СРЕДСТВА СНЯТЫ!",
                    f"💰 Сумма: {amount}🚬\n"
                    f"💳 Твой баланс: {format_number(updated_user['cigarettes'])}🚬\n"
                    f"🏦 Баланс казны банды: {format_number(updated_gang['cigarettes'])}🚬",
                    "💸 Средства успешно сняты!"
                )
                self.bot.send_message(m.chat.id, msg, reply_markup=main_ikb())

            except Exception as e:
                logger.error(f"Ошибка при снятии средств: {e}")
                self.bot.send_message(m.chat.id, f"❌ Ошибка при снятии средств: {str(e)[:50]}")

        except ValueError:
            self.bot.send_message(m.chat.id, "❌ Введи число!")

    def start_gang_distribute(self, call, user):
        """Начать распределение казны"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        if gang["leader_id"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Только лидер может распределять казну!")
            return

        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        if len(members) <= 1:
            self.bot.answer_callback_query(call.id, "❌ В банде только ты!")
            return

        msg = create_beautiful_message(
            "🤝 РАСПРЕДЕЛЕНИЕ КАЗНЫ",
            f"💰 Баланс казны: {format_number(gang['cigarettes'])}🚬\n"
            f"👥 Участников: {len(members)}\n\n"
            f"📌 Выбери вариант распределения:",
            "💸 Каждый участник получит равную долю"
        )

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("✅ Распределить поровну", callback_data="gang_distribute_equal"))
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang_treasury"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def show_gang_treasury_stats(self, call, user):
        """Показать статистику казны"""
        self.chat_id = call.message.chat.id
        
        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        total_deposits = 0  # Можно добавить позже, если будем хранить историю

        msg = create_beautiful_message(
            f"📊 СТАТИСТИКА КАЗНЫ: {gang['name']}",
            f"💰 Текущий баланс: {format_number(gang['cigarettes'])}🚬\n"
            f"📊 Вместимость: {format_number(gang.get('treasury_capacity', 10000))}🚬\n"
            f"👥 Участников: {len(members)}\n"
            f"🏦 Средний вклад на участника: {format_number(gang['cigarettes'] // len(members) if members else 0)}🚬\n\n"
            f"💸 Всего внесено: {format_number(total_deposits)}🚬"
        )

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang_treasury"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ДИПЛОМАТИЯ ----------
    def show_diplomacy(self, call, user):
        """Показать меню дипломатии"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        is_leader = gang["leader_id"] == user["user_id"]
        if not is_leader:
            self.bot.send_message(
                call.message.chat.id, 
                "❌ Только лидер банды может управлять дипломатией!", 
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        relations = self.db.get_gang_relations(self.chat_id, gang["gang_id"])

        msg = create_beautiful_message(
            "🤝 ДИПЛОМАТИЯ БАНД",
            f"🏢 Твоя банда: {gang['name']}\n\n"
            "📌 Выбери отношение к другим бандам:\n"
            "⚔️ Война - атаки без предупреждения\n"
            "🕊️ Мир - временное перемирие\n"
            "🤝 Союз - помощь в войнах\n"
            "⚖️ Нейтралитет - стандартные отношения\n\n"
            "⚠️ Дипломатия влияет на:\n"
            "• Доход от территорий\n"
            "• Шанс победы в войнах\n"
            "• Доступ к торговле"
        )

        ikb = types.InlineKeyboardMarkup()
        
        other_gangs = self._get_other_gangs(gang["gang_id"])
        
        if other_gangs:
            for other in other_gangs[:5]:
                current_relation = "neutral"
                for r in relations:
                    if r["gang2_id"] == other["gang_id"]:
                        current_relation = r["relation_type"]
                        break
                
                relation_emoji = {
                    "war": "⚔️",
                    "peace": "🕊️",
                    "alliance": "🤝",
                    "neutral": "⚖️"
                }.get(current_relation, "⚖️")
                
                ikb.add(types.InlineKeyboardButton(
                    f"{relation_emoji} {other['name']}",
                    callback_data=f"gang_diplomacy_{other['gang_id']}"
                ))
        else:
            ikb.add(types.InlineKeyboardButton(
                "❌ Нет других банд",
                callback_data="noop"
            ))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ВОЙНЫ ----------
    def declare_war(self, call, user):
        """Показать список банд для объявления войны"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if gang["leader_id"] != user["user_id"]:
            self.bot.send_message(
                call.message.chat.id, 
                "❌ Только лидер может объявлять войну!", 
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        other_gangs = self._get_other_gangs(gang["gang_id"])

        if not other_gangs:
            self.bot.send_message(
                call.message.chat.id, 
                "❌ Нет других банд для объявления войны!", 
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        msg = "⚔️ ВЫБЕРИ БАНДУ ДЛЯ ОБЪЯВЛЕНИЯ ВОЙНЫ:\n" + "━" * 30 + "\n"
        ikb = types.InlineKeyboardMarkup(row_width=1)

        for other_gang in other_gangs[:10]:
            msg += f"• {other_gang['name']} (участников: {other_gang['members']})\n"
            ikb.add(types.InlineKeyboardButton(
                f"⚔️ {other_gang['name']}", 
                callback_data=f"declare_war_{other_gang['gang_id']}"
            ))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def declare_war_to_gang(self, call, user, gang_id):
        """Объявить войну конкретной банде"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.answer_callback_query(call.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.answer_callback_query(call.id, "❌ Ты не в банде!")
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.answer_callback_query(call.id, "❌ Твоя банда не найдена!")
            return

        if gang["leader_id"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Только лидер может объявлять войну!")
            return

        target_gang = self.db.get_gang(gang_id)
        if not target_gang:
            self.bot.answer_callback_query(call.id, "❌ Банда не найдена!")
            return

        # Проверяем кулдаун на объявление войны
        ok, remaining = self.db.check_cooldown(user["user_id"], self.chat_id, f"war_{gang_id}", GANG_WAR_COOLDOWN)
        if not ok:
            self.bot.answer_callback_query(call.id, f"⏳ Нельзя так часто объявлять войну. Подожди {format_time(remaining)}")
            return

        relations = self.db.get_gang_relations(self.chat_id, gang["gang_id"])
        for r in relations:
            if r["gang2_id"] == gang_id and r["relation_type"] == "war":
                self.bot.answer_callback_query(call.id, "❌ Война уже объявлена!")
                return

        try:
            with self.db.transaction() as conn:
                self.db.set_gang_relation(self.chat_id, gang["gang_id"], gang_id, "war")
                self.db.set_cooldown(user["user_id"], self.chat_id, f"war_{gang_id}", int(time.time()), conn)
                
                self.db.log_event(
                    self.chat_id,
                    user["user_id"],
                    "gang_war",
                    f"Объявил войну банде {target_gang['name']}",
                    conn=conn
                )

            msg = create_beautiful_message(
                "⚔️ ВОЙНА ОБЪЯВЛЕНА!",
                f"🏢 Твоя банда: {gang['name']}\n"
                f"🎯 Противник: {target_gang['name']}\n\n"
                f"⚠️ Эффекты войны:\n"
                f"• -30% дохода от территорий\n"
                f"• +50% урона в войнах\n"
                f"• Постоянные конфликты\n\n"
                f"💡 Теперь вы можете атаковать друг друга!",
                "⚔️ Удачи на поле боя!"
            )
            self.bot.send_message(call.message.chat.id, msg, reply_markup=main_ikb())
            self.bot.answer_callback_query(call.id, "⚔️ Война объявлена!")

            try:
                self.bot.send_message(
                    target_gang["leader_id"],
                    f"⚔️ Банда {gang['name']} объявила войну твоей банде!"
                )
            except:
                pass

        except Exception as e:
            logger.error(f"Ошибка при объявлении войны: {e}")
            self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- СТАТИСТИКА БАНДЫ ----------
    def show_gang_stats(self, call, user):
        """Показать подробную статистику банды"""
        self.chat_id = call.message.chat.id
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        if user["gang_id"] == 0:
            self.bot.send_message(call.message.chat.id, "❌ Ты не в банде!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        gang = self.db.get_gang(user["gang_id"])
        if not gang:
            self.bot.send_message(call.message.chat.id, "❌ Банда не найдена!", reply_markup=main_ikb())
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        members = self.db.get_gang_members(gang["gang_id"], self.chat_id)
        blatskaya_balance = self.economy_manager.treasury.get_balance('blatskaya')
        daily_cost = GANG_BASE_COST + (len(members) - 1) * GANG_PER_MEMBER_COST
        days_left = blatskaya_balance // daily_cost if daily_cost > 0 else 0

        total_cigarettes = sum(m["cigarettes"] for m in members)
        total_kills = sum(m.get("kills", 0) for m in members)
        total_deaths = sum(m.get("deaths", 0) for m in members)
        total_authority = sum(m.get("authority", 0) for m in members)
        total_exp = sum(m.get("exp", 0) for m in members)

        avg_cigarettes = total_cigarettes // len(members) if members else 0
        avg_kills = total_kills // len(members) if members else 0
        avg_deaths = total_deaths // len(members) if members else 0
        avg_authority = total_authority // len(members) if members else 0

        richest = max(members, key=lambda x: x["cigarettes"]) if members else None
        most_kills = max(members, key=lambda x: x.get("kills", 0)) if members else None
        most_authority = max(members, key=lambda x: x.get("authority", 0)) if members else None

        msg = create_beautiful_message(
            f"📊 СТАТИСТИКА БАНДЫ: {gang['name']}",
            f"👥 Участников: {len(members)}/{gang['member_limit']}\n"
            f"💰 Общее богатство: {format_number(total_cigarettes)}🚬\n"
            f"🏆 Среднее на участника: {format_number(avg_cigarettes)}🚬\n\n"
            f"💀 Экономика:\n"
            f"• Ежедневное содержание: {daily_cost}🚬\n"
            f"• Блатная казна: {format_number(blatskaya_balance)}🚬\n"
            f"• Дней до расформирования: {days_left}\n\n"
            f"⚔️ Боевая статистика:\n"
            f"• Всего побед: {gang['wins']}\n"
            f"• Всего поражений: {gang['losses']}\n"
            f"• Убийств участниками: {total_kills}\n"
            f"• Смертей участников: {total_deaths}\n"
            f"• Средний K/D: {total_kills/max(1, total_deaths):.2f}\n\n"
            f"👑 Авторитет:\n"
            f"• Общий авторитет: {total_authority}\n"
            f"• Средний авторитет: {avg_authority}\n\n"
            f"⭐ Опыт:\n"
            f"• Общий опыт: {total_exp}\n\n"
            f"🏆 Лучшие участники:\n"
            f"• Богатейший: {richest['name'] if richest else 'Нет'} ({richest['cigarettes'] if richest else 0}🚬)\n"
            f"• Самый авторитетный: {most_authority['name'] if most_authority else 'Нет'} ({most_authority['authority'] if most_authority else 0}👑)\n"
            f"• Самый опасный: {most_kills['name'] if most_kills else 'Нет'} ({most_kills.get('kills', 0) if most_kills else 0}🔪)"
        )

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="gang"))
        self.bot.send_message(call.message.chat.id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ВСПОМОГАТЕЛЬНЫЕ ----------
    def _get_available_gangs(self):
        """Получить список доступных для вступления банд"""
        try:
            gangs = self.db.execute(
                """
                SELECT g.*, 
                       COUNT(m.user_id) as members,
                       (SELECT name FROM users WHERE user_id = g.leader_id) as leader_name
                FROM gangs g
                LEFT JOIN users m ON m.gang_id = g.gang_id AND m.chat_id = g.chat_id
                WHERE g.chat_id = ?
                GROUP BY g.gang_id
                HAVING members < g.member_limit
                ORDER BY members DESC, g.created ASC
                """,
                (self.chat_id,),
                fetch_all=True
            )
            return gangs or []
        except Exception as e:
            logger.error(f"Ошибка в _get_available_gangs: {e}")
            return []

    def _get_other_gangs(self, current_gang_id):
        """Получить список других банд"""
        try:
            gangs = self.db.execute(
                """
                SELECT g.*, 
                       COUNT(m.user_id) as members,
                       (SELECT name FROM users WHERE user_id = g.leader_id) as leader_name
                FROM gangs g
                LEFT JOIN users m ON m.gang_id = g.gang_id AND m.chat_id = g.chat_id
                WHERE g.chat_id = ? AND g.gang_id != ?
                GROUP BY g.gang_id
                ORDER BY members DESC
                """,
                (self.chat_id, current_gang_id),
                fetch_all=True
            )
            return gangs or []
        except Exception as e:
            logger.error(f"Ошибка в _get_other_gangs: {e}")
            return []
