import logging
import time
from telebot import types
from config import *
from utils import *
from keyboards import main_ikb, confirm_ikb

# Настройка логирования
logger = logging.getLogger(__name__)

class TransfersHandlers:
    """Обработчики для переводов и транзакций"""
    
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.base_handlers = None
        self.economy_manager = None  # будет установлен из main
        self.chat_id = None
        self.waiting_for = {}

    # ---------- НАЧАЛО ПЕРЕВОДА ----------
    def start_transfer(self, call, user):
        """Начать процесс перевода (без указания суммы)"""
        self.chat_id = call.message.chat.id
        
        # Проверяем, может ли игрок совершать действия
        can, reason = can_do_action(user, "transfer")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if user["cigarettes"] <= 0:
            self.bot.send_message(
                call.message.chat.id,
                "❌ У тебя нет сигарет для перевода!",
                reply_markup=main_ikb()
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "transfer_amount"

        self.bot.send_message(
            call.message.chat.id,
            "🔄 ПЕРЕВОД СИГАРЕТ\n\n"
            f"💳 Твой баланс: {format_number(user['cigarettes'])}🚬\n\n"
            "📌 Введи сумму для перевода:\n\n"
            "❌ /cancel для отмены"
        )
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def start_transfer_with_amount(self, call, user, amount):
        """Начать процесс перевода с уже указанной суммой"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [transfers] start_transfer_with_amount: user={user['user_id']}, amount={amount}")
        
        # Проверяем, может ли игрок совершать действия
        can, reason = can_do_action(user, "transfer")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        # Проверяем сумму
        if amount <= 0:
            self.bot.send_message(call.message.chat.id, "❌ Сумма должна быть больше 0!")
            return

        if amount > user["cigarettes"]:
            self.bot.send_message(call.message.chat.id, f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬")
            return

        if amount < 1:
            self.bot.send_message(call.message.chat.id, "❌ Минимальная сумма перевода: 1🚬")
            return

        # Сохраняем сумму
        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "transfer_target"
            self.base_handlers.mini_games[user["user_id"]] = {"transfer_amount": amount}

        self.bot.send_message(
            call.message.chat.id,
            f"📌 Теперь отправь ID получателя для перевода {amount}🚬\n\n"
            f"💡 Чтобы узнать ID пользователя, попроси его написать /id\n\n"
            f"❌ /cancel для отмены"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ОБРАБОТКА СУММЫ ----------
    def process_transfer_amount(self, m):
        """Обработка введённой суммы"""
        self.chat_id = m.chat.id
        
        try:
            amount = int(m.text)
            user = self.db.get_user(m.from_user.id, self.chat_id)

            if not user:
                self.bot.send_message(m.chat.id, "❌ Пользователь не найден!")
                return

            # Проверяем, может ли игрок совершать действия
            can, reason = can_do_action(user, "transfer")
            if not can:
                self.bot.send_message(m.chat.id, reason)
                return

            if amount <= 0:
                self.bot.send_message(m.chat.id, "❌ Сумма должна быть больше 0!")
                return

            if amount > user["cigarettes"]:
                self.bot.send_message(m.chat.id, "❌ Недостаточно сигарет!")
                return

            # Минимальная сумма перевода
            if amount < 1:
                self.bot.send_message(m.chat.id, "❌ Минимальная сумма перевода: 1🚬")
                return

            # Сохраняем сумму в временном хранилище
            if self.base_handlers:
                self.base_handlers.waiting_for[m.from_user.id] = "transfer_target"
                self.base_handlers.mini_games[m.from_user.id] = {"transfer_amount": amount}

            self.bot.send_message(
                m.chat.id,
                f"📌 Теперь отправь ID получателя для перевода {amount}🚬\n\n"
                f"💡 Чтобы узнать ID пользователя, попроси его написать /id\n\n"
                f"❌ /cancel для отмены"
            )

        except ValueError:
            self.bot.send_message(m.chat.id, "❌ Введи число!")
        except Exception as e:
            logger.error(f"Ошибка в process_transfer_amount: {e}")
            self.bot.send_message(m.chat.id, "❌ Произошла ошибка")

    # ---------- ОБРАБОТКА ПОЛУЧАТЕЛЯ ----------
    def process_transfer_target(self, m):
        """Обработка введённого ID получателя"""
        self.chat_id = m.chat.id
        
        try:
            # Проверяем, есть ли данные о переводе
            if not self.base_handlers or m.from_user.id not in self.base_handlers.mini_games:
                self.bot.send_message(m.chat.id, "❌ Сначала укажи сумму!")
                return

            target_id = int(m.text)
            
            # Проверяем, что ID положительный
            if target_id <= 0:
                self.bot.send_message(m.chat.id, "❌ Некорректный ID!")
                return

            target_user = self.db.get_user(target_id, self.chat_id)

            if not target_user:
                self.bot.send_message(m.chat.id, "❌ Пользователь не найден!\n\nПроверь ID и попробуй снова.")
                return

            amount = self.base_handlers.mini_games[m.from_user.id]["transfer_amount"]

            # Нельзя переводить самому себе
            if target_id == m.from_user.id:
                self.bot.send_message(m.chat.id, "❌ Нельзя переводить самому себе!")
                return

            user = self.db.get_user(m.from_user.id, self.chat_id)
            if not user:
                self.bot.send_message(m.chat.id, "❌ Ошибка получения данных!")
                return

            # Проверяем, может ли получатель получать переводы
            can, reason = can_do_action(target_user, "receive_transfer")
            if not can:
                self.bot.send_message(
                    m.chat.id, 
                    f"❌ Получатель {reason.lower()} и не может получить перевод!"
                )
                return

            # Показываем подтверждение
            msg = create_beautiful_message(
                "🔄 ПОДТВЕРЖДЕНИЕ ПЕРЕВОДА",
                f"📤 Отправитель: {user['name']}\n"
                f"📥 Получатель: {target_user['name']}\n"
                f"💰 Сумма: {amount} сигарет\n\n"
                f"⚠️ Сумма будет уменьшена на налог (5-20%)\n"
                f"💡 Подтверди перевод:"
            )

            self.bot.send_message(
                m.chat.id,
                msg,
                reply_markup=confirm_ikb("transfer", target_id, amount)
            )

        except ValueError:
            self.bot.send_message(m.chat.id, "❌ Введите числовой ID!")
        except Exception as e:
            logger.error(f"Ошибка в process_transfer_target: {e}")
            self.bot.send_message(m.chat.id, "❌ Произошла ошибка")

    # ---------- ОБРАБОТКА ПОДТВЕРЖДЕНИЯ ----------
    def handle_confirmation(self, call, user, data):
        """Обработка подтверждения/отмены перевода"""
        self.chat_id = call.message.chat.id
        
        parts = data.split("_")
        if len(parts) < 3:
            self.bot.answer_callback_query(call.id, "❌ Некорректные данные")
            return

        action = parts[1]
        
        try:
            target_id = int(parts[2])
        except ValueError:
            self.bot.answer_callback_query(call.id, "❌ Некорректный ID")
            return

        if action == "transfer":
            amount = int(parts[3]) if len(parts) > 3 else 0
            self.process_transfer_confirmation(call, user, target_id, amount)
        else:
            self.bot.answer_callback_query(call.id, "❌ Неизвестное действие")

    def process_transfer_confirmation(self, call, user, target_id, amount):
        """Обработка подтверждённого перевода с учётом налога"""
        self.chat_id = call.message.chat.id
        
        # Проверяем наличие economy_manager
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            self.bot.answer_callback_query(call.id, "❌ Ошибка")
            self._clear_temp_data(user["user_id"])
            return
        
        # Получаем актуальные данные
        target_user = self.db.get_user(target_id, self.chat_id)
        sender = self.db.get_user(user["user_id"], self.chat_id)

        if not target_user or not sender:
            self.bot.send_message(call.message.chat.id, "❌ Ошибка получения данных!")
            self.bot.answer_callback_query(call.id, "❌ Ошибка")
            return

        # Проверяем, может ли отправитель совершать действия
        can, reason = can_do_action(sender, "transfer")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            self.bot.answer_callback_query(call.id, "❌ Действие невозможно")
            return

        # Проверяем, может ли получатель получать переводы
        can, reason = can_do_action(target_user, "receive_transfer")
        if not can:
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Получатель {reason.lower()} и не может получить перевод!"
            )
            self.bot.answer_callback_query(call.id, "❌ Действие невозможно")
            return

        if sender["cigarettes"] < amount:
            self.bot.send_message(
                call.message.chat.id, 
                "❌ Недостаточно сигарет! Баланс изменился с момента создания перевода."
            )
            self.bot.answer_callback_query(call.id, "❌ Недостаточно средств")
            
            # Очищаем временные данные
            self._clear_temp_data(user["user_id"])
            return

        # Рассчитываем налог
        tax = self.economy_manager.tax.calculate_tax(amount)
        amount_after_tax = amount - tax
        total_sender_cost = amount  # отправитель теряет всю сумму, налог удерживается из неё

        if amount_after_tax <= 0:
            self.bot.send_message(
                call.message.chat.id,
                "❌ После вычета налога получатель получит 0 сигарет. Перевод отменён."
            )
            self.bot.answer_callback_query(call.id, "❌ Сумма слишком мала")
            self._clear_temp_data(user["user_id"])
            return

        # Выполняем перевод в транзакции
        try:
            with self.db.transaction() as conn:
                # 1. Списываем полную сумму у отправителя
                self.db.update_user(
                    sender["user_id"], 
                    self.chat_id,
                    conn=conn,
                    cigarettes=sender["cigarettes"] - amount
                )

                # 2. Начисляем получателю сумму после вычета налога
                self.db.update_user(
                    target_id, 
                    self.chat_id,
                    conn=conn,
                    cigarettes=target_user["cigarettes"] + amount_after_tax
                )

                # 3. Распределяем налог
                if tax > 0:
                    self.economy_manager.tax.split_tax(
                        tax, 
                        self.chat_id, 
                        self.economy_manager.treasury,
                        f"transfer from {sender['user_id']} to {target_id}",
                        conn=conn
                    )

                # 4. Логируем транзакцию
                self.db.log_transaction(
                    self.chat_id,
                    sender["user_id"],
                    target_id,
                    amount_after_tax,
                    "transfer",
                    conn=conn
                )

                # 5. Обновляем статистику
                self.db.update_user(
                    sender["user_id"],
                    self.chat_id,
                    conn=conn,
                    total_spent=sender.get("total_spent", 0) + amount
                )
                self.db.update_user(
                    target_id,
                    self.chat_id,
                    conn=conn,
                    total_earned=target_user.get("total_earned", 0) + amount_after_tax
                )

                # 6. Логируем события
                self.db.log_event(
                    self.chat_id,
                    sender["user_id"],
                    "transfer_sent",
                    f"Отправил {amount}🚬 пользователю {target_user['name']}, налог {tax}🚬",
                    conn=conn
                )
                self.db.log_event(
                    self.chat_id,
                    target_id,
                    "transfer_received",
                    f"Получил {amount_after_tax}🚬 от пользователя {sender['name']} (налог {tax}🚬)",
                    conn=conn
                )

        except Exception as e:
            logger.error(f"Ошибка перевода: {e}")
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Ошибка перевода: {str(e)[:50]}"
            )
            self.bot.answer_callback_query(call.id, "❌ Ошибка")
            self._clear_temp_data(user["user_id"])
            return

        # Получаем обновлённые данные
        updated_sender = self.db.get_user(sender["user_id"], self.chat_id)
        updated_target = self.db.get_user(target_id, self.chat_id)

        # Сообщение отправителю
        msg_sender = create_beautiful_message(
            "✅ ПЕРЕВОД ВЫПОЛНЕН",
            f"📤 Отправитель: {sender['name']}\n"
            f"📥 Получатель: {target_user['name']}\n"
            f"💰 Сумма перевода: {amount}🚬\n"
            f"📊 Налог: {tax}🚬\n"
            f"💸 Получатель получил: {amount_after_tax}🚬\n"
            f"💳 Твой баланс: {format_number(updated_sender['cigarettes'])}🚬",
            "💸 Перевод успешно завершен!"
        )

        self.bot.send_message(
            call.message.chat.id, 
            msg_sender, 
            reply_markup=main_ikb()
        )

        # Уведомляем получателя
        try:
            msg_target = create_beautiful_message(
                "💰 ПОЛУЧЕН ПЕРЕВОД",
                f"📤 Отправитель: {sender['name']}\n"
                f"📥 Получатель: {target_user['name']}\n"
                f"💰 Сумма: +{amount_after_tax}🚬\n"
                f"📊 Удержан налог: {tax}🚬\n"
                f"💳 Твой баланс: {format_number(updated_target['cigarettes'])}🚬",
                "💸 Средства зачислены!"
            )
            
            self.bot.send_message(
                target_id,
                msg_target,
                reply_markup=main_ikb()
            )
        except Exception as e:
            logger.warning(f"Не удалось отправить уведомление получателю {target_id}: {e}")

        # Отвечаем на callback
        self.bot.answer_callback_query(call.id, f"✅ Перевод {amount}🚬 выполнен!")

        # Очищаем временные данные
        self._clear_temp_data(user["user_id"])

        # Удаляем сообщение с подтверждением
        try:
            self.bot.delete_message(call.message.chat.id, call.message.message_id)
        except:
            pass

    # ---------- ОТМЕНА ДЕЙСТВИЯ ----------
    def cancel_action(self, call, user):
        """Отмена действия"""
        user_id = call.from_user.id

        self._clear_temp_data(user_id)

        self.bot.send_message(
            call.message.chat.id,
            "❌ Операция отменена",
            reply_markup=main_ikb()
        )
        
        self.bot.answer_callback_query(call.id, "❌ Отменено")

        # Удаляем сообщение, если это возможно
        try:
            self.bot.delete_message(call.message.chat.id, call.message.message_id)
        except:
            pass

    # ---------- ПОКАЗ ИНФОРМАЦИИ О ТРАНЗАКЦИЯХ ----------
    def show_transaction_history(self, call, user, limit=10):
        """Показать историю транзакций пользователя"""
        self.chat_id = call.message.chat.id

        try:
            transactions = self.db.execute(
                """
                SELECT * FROM transactions 
                WHERE chat_id = ? AND (from_user_id = ? OR to_user_id = ?)
                ORDER BY timestamp DESC LIMIT ?
                """,
                (self.chat_id, user["user_id"], user["user_id"], limit),
                fetch_all=True
            )

            if not transactions:
                self.bot.send_message(
                    call.message.chat.id,
                    "📊 У тебя пока нет транзакций."
                )
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id)
                return

            msg = "📊 ИСТОРИЯ ТРАНЗАКЦИЙ\n\n"

            for t in transactions:
                timestamp = time.strftime('%d.%m %H:%M', time.localtime(t['timestamp']))
                
                if t['from_user_id'] == user["user_id"]:
                    # Исходящий перевод
                    if t['to_user_id'] == 0:
                        # Покупка в магазине или проигрыш
                        if t['type'] == 'game_lose':
                            msg += f"🎮 {timestamp} | -{t['amount']}🚬 | Проигрыш\n"
                        elif t['type'] == 'shop':
                            msg += f"🛒 {timestamp} | -{t['amount']}🚬 | Покупка\n"
                        else:
                            msg += f"📤 {timestamp} | -{t['amount']}🚬 | Системе\n"
                    else:
                        # Перевод другому игроку
                        to_user = self.db.get_user(t['to_user_id'], self.chat_id)
                        to_name = to_user['name'] if to_user else f"ID:{t['to_user_id']}"
                        msg += f"📤 {timestamp} | -{t['amount']}🚬 | {to_name}\n"
                else:
                    # Входящий перевод
                    if t['from_user_id'] == 0:
                        if t['type'] == 'daily_reward':
                            msg += f"🎁 {timestamp} | +{t['amount']}🚬 | Ежедневная\n"
                        elif t['type'] == 'game_win':
                            msg += f"🎮 {timestamp} | +{t['amount']}🚬 | Выигрыш\n"
                        elif t['type'] == 'duel_win':
                            msg += f"⚔️ {timestamp} | +{t['amount']}🚬 | Дуэль\n"
                        elif t['type'] == 'sell':
                            msg += f"💰 {timestamp} | +{t['amount']}🚬 | Продажа\n"
                        else:
                            msg += f"📥 {timestamp} | +{t['amount']}🚬 | Зачисление\n"
                    else:
                        from_user = self.db.get_user(t['from_user_id'], self.chat_id)
                        from_name = from_user['name'] if from_user else f"ID:{t['from_user_id']}"
                        msg += f"📥 {timestamp} | +{t['amount']}🚬 | От {from_name}\n"

            self.bot.send_message(call.message.chat.id, msg)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)

        except Exception as e:
            logger.error(f"Ошибка при показе истории транзакций: {e}")
            self.bot.send_message(call.message.chat.id, "❌ Ошибка при загрузке истории")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка")

    # ---------- ПОКАЗ БАЛАНСА ----------
    def show_balance(self, call, user):
        """Показать баланс пользователя"""
        self.chat_id = call.message.chat.id

        # Получаем актуальные данные
        user = self.db.get_user(user["user_id"], self.chat_id)
        if not user:
            self.bot.send_message(call.message.chat.id, "❌ Ошибка получения данных!")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        msg = create_beautiful_message(
            "💰 БАЛАНС",
            f"💳 Текущий баланс: {format_number(user['cigarettes'])}🚬\n\n"
            f"📊 Статистика:\n"
            f"• Всего заработано: {format_number(user.get('total_earned', 0))}🚬\n"
            f"• Всего потрачено: {format_number(user.get('total_spent', 0))}🚬\n\n"
            f"💡 Команды:\n"
            f"/transfer – перевести сигареты\n"
            f"/history – история транзакций",
            "💸 Будь осторожен с деньгами!"
        )

        self.bot.send_message(call.message.chat.id, msg)
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    # ---------- ПОКАЗ ID ПОЛЬЗОВАТЕЛЯ ----------
    def show_user_id(self, m):
        """Показать ID пользователя (для переводов)"""
        self.chat_id = m.chat.id

        msg = create_beautiful_message(
            "🆔 ТВОЙ ID",
            f"👤 {m.from_user.first_name}\n"
            f"📌 Твой ID: <code>{m.from_user.id}</code>\n\n"
            f"💡 Отправь этот ID тому, кто хочет перевести тебе сигареты.\n\n"
            f"📝 Чтобы перевести сигареты другому, используй:\n"
            f"/transfer → введи сумму → введи его ID\n"
            f"Или: перевод 50 → введи ID",
            "💰 Удачных переводов!"
        )

        self.bot.send_message(m.chat.id, msg, parse_mode='HTML')

    # ---------- ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ ----------
    def _clear_temp_data(self, user_id):
        """Очистить временные данные пользователя"""
        if self.base_handlers:
            if user_id in self.base_handlers.waiting_for:
                del self.base_handlers.waiting_for[user_id]
            if user_id in self.base_handlers.mini_games:
                del self.base_handlers.mini_games[user_id]

    # ---------- ОБРАБОТКА ТЕКСТОВЫХ КОМАНД ----------
    def handle_text_command(self, m, text):
        """Обработка текстовых команд, связанных с переводами"""
        self.chat_id = m.chat.id
        text_lower = text.lower().strip()

        # Команда для показа ID
        if text_lower in ["/id", "id", "мой id"]:
            self.show_user_id(m)
            return True

        # Команда для истории транзакций
        if text_lower in ["/history", "history", "история", "транзакции"]:
            user = self.db.get_user(m.from_user.id, self.chat_id)
            if user:
                fake_call = type('Call', (), {
                    'message': m,
                    'data': 'history',
                    'id': f"text_{m.message_id}",
                    'is_fake': True
                })()
                self.show_transaction_history(fake_call, user)
            return True

        # Команда для баланса
        if text_lower in ["/balance", "balance", "баланс", "сигареты"]:
            user = self.db.get_user(m.from_user.id, self.chat_id)
            if user:
                fake_call = type('Call', (), {
                    'message': m,
                    'data': 'balance',
                    'id': f"text_{m.message_id}",
                    'is_fake': True
                })()
                self.show_balance(fake_call, user)
            return True

        return False
