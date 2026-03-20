import random
import time
import logging
import re
from telebot import types
from config import *
from utils import *
from keyboards import main_ikb

# Настройка логирования
logger = logging.getLogger(__name__)

class MinigamesHandlers:
    """Обработчики для мини-игр с интеграцией экономической системы"""
    
    def __init__(self, bot, db, health_system):
        self.bot = bot
        self.db = db
        self.health_system = health_system
        self.quest_system = None
        self.economy_manager = None  # будет установлен из main
        self.base_handlers = None
        self.chat_id = None
        self.active_duels = {}  # {duel_id: {'player1': user_id, 'player2': user_id, 'bet': amount, 'status': 'waiting'}}

    # ---------- ПОКАЗ СПИСКА МИНИ-ИГР ----------
    def show_mini_games_list(self, call, user):
        """Показать список доступных мини-игр"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] show_mini_games_list: user={user['user_id']}")
        
        msg = create_beautiful_message(
            "🎮 МИНИ-ИГРЫ",
            "Выбери игру, написав её название и ставку:\n\n"
            "🎲 кости     | 10-1000🚬 | x2 при победе\n"
            "   Пример: кости 100\n\n"
            "🎰 слоты     | 5-500🚬  | x50 джекпот\n"
            "   Пример: слоты 50\n\n"
            "🎡 рулетка   | 50-5000🚬 | x5 при победе\n"
            "   Пример: рулетка 500\n\n"
            "🪙 монета    | 10-1000🚬 | x2 при победе\n"
            "   Пример: монета 200\n\n"
            "⚔️ дуэль     | 20-2000🚬 | против игрока\n"
            "   Пример: дуэль 300 123456 или ответь на сообщение дуэль 300\n\n"
            "💡 Можно писать в одну строку: игра ставка\n"
            "   Для дуэли: дуэль ставка ID или ответь на сообщение",
            f"💰 Твой баланс: {format_number(user['cigarettes'])}🚬"
        )

        self.bot.send_message(call.message.chat.id, msg)
        
        if call and not (hasattr(call, 'is_fake') and call.is_fake):
            try:
                self.bot.answer_callback_query(call.id)
            except:
                pass

    # ---------- ОБРАБОТКА ТЕКСТОВЫХ КОМАНД ----------
    def handle_game_command(self, call, user, game_type, bet=None):
        """Обработка команды игры с возможной ставкой"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] handle_game_command: user={user['user_id']}, game_type={game_type}, bet={bet}")
        
        can, reason = can_do_action(user, "game")
        if not can:
            self.bot.send_message(call.message.chat.id, reason)
            if call and not (hasattr(call, 'is_fake') and call.is_fake):
                try:
                    self.bot.answer_callback_query(call.id)
                except:
                    pass
            return

        game_info = MINI_GAMES.get(game_type)
        if not game_info:
            self.bot.send_message(call.message.chat.id, "❌ Игра не найдена!")
            if call and not (hasattr(call, 'is_fake') and call.is_fake):
                try:
                    self.bot.answer_callback_query(call.id)
                except:
                    pass
            return

        # Если это дуэль
        if game_type == "dice_duel":
            logger.info(f"📌 [minigames] запуск дуэли для user={user['user_id']}")
            if bet is not None:
                # Если ставка указана сразу, сохраняем её и переходим к вводу ID
                if self.base_handlers:
                    self.base_handlers.mini_games[user["user_id"]] = {
                        "game": "dice_duel",
                        "step": "waiting_target",
                        "bet": bet
                    }
                self.start_duel_setup(call, user, bet)
            else:
                self.start_duel_setup(call, user)
            return

        # Если ставка указана в команде
        if bet is not None:
            # Проверяем допустимость ставки
            if bet < game_info["min_bet"] or bet > game_info["max_bet"]:
                self.bot.send_message(
                    call.message.chat.id,
                    f"❌ Ставка должна быть от {game_info['min_bet']} до {game_info['max_bet']}🚬"
                )
                return
            
            # Проверяем достаточно ли сигарет
            if user["cigarettes"] < bet:
                self.bot.send_message(
                    call.message.chat.id, 
                    f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬"
                )
                return
            
            # Сразу запускаем игру
            if game_type == "dice":
                self.play_dice(call, user, bet)
            elif game_type == "slots":
                self.play_slots(call, user, bet)
            elif game_type == "roulette":
                self.play_roulette(call, user, bet)
            elif game_type == "coin":
                self.show_coin_choice(call, user, bet)
            return

        # Если ставка не указана - запрашиваем
        if self.base_handlers:
            self.base_handlers.mini_games[user["user_id"]] = {
                "game": game_type,
                "step": "waiting_bet"
            }

        self.bot.send_message(
            call.message.chat.id,
            f"{game_info['name']}\n\n"
            f"{game_info['description']}\n\n"
            f"💰 Введи ставку от {game_info['min_bet']} до {game_info['max_bet']}🚬:\n\n"
            f"❌ /cancel для отмены"
        )
        
        if call and not (hasattr(call, 'is_fake') and call.is_fake):
            try:
                self.bot.answer_callback_query(call.id)
            except:
                pass

    # ---------- ИГРА В КОСТИ ----------
    def play_dice(self, call, user, bet):
        """Игра в кости с использованием игровой казны (без автодозаправки)"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] play_dice: user={user['user_id']}, bet={bet}")
        
        # Проверка ставки
        if bet < MINI_GAMES["dice"]["min_bet"] or bet > MINI_GAMES["dice"]["max_bet"]:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Ставка должна быть от {MINI_GAMES['dice']['min_bet']} до {MINI_GAMES['dice']['max_bet']}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        # Проверка баланса игрока
        if user["cigarettes"] < bet:
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        # Проверяем наличие economy_manager
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        player_roll = random.randint(1, 6)
        bot_roll = random.randint(1, 6)

        result_text = f"🎲 Твой бросок: {player_roll}\n"
        result_text += f"🎲 Бросок бота: {bot_roll}\n\n"

        if player_roll > bot_roll:
            # Выигрыш
            win_amount = bet  # выигрыш равен ставке (x2)
            
            # Проверяем, достаточно ли средств в игровой казне
            game_balance = self.economy_manager.treasury.get_balance('game')
            if game_balance < win_amount:
                self.bot.send_message(
                    call.message.chat.id,
                    f"❌ В игровой казне недостаточно средств для выплаты. Попробуй позже."
                )
                return

            # Рассчитываем налог на выигрыш
            tax = self.economy_manager.tax.calculate_tax(win_amount)
            player_gets = win_amount - tax

            try:
                with self.db.transaction() as conn:
                    # 1. Списание выигрыша из игровой казны
                    self.economy_manager.treasury.subtract('game', win_amount, f"dice win to {user['user_id']}", conn)
                    
                    # 2. Начисление игроку (за вычетом налога)
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] + player_gets
                    )
                    
                    # 3. Распределение налога
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, self.chat_id, self.economy_manager.treasury,
                                                           f"dice win tax", conn)
                    
                    # 4. Логирование
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        user["user_id"],
                        player_gets,
                        "game_win",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_win",
                        f"Выиграл {win_amount}🚬 в кости, налог {tax}🚬",
                        conn=conn
                    )

                # Обновляем квесты
                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", player_gets)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"✅ Ты выиграл! +{player_gets}🚬 (налог {tax}🚬)"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"✅ Выигрыш {player_gets}🚬!")

            except Exception as e:
                logger.error(f"❌ Ошибка при обработке выигрыша: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        elif player_roll < bot_roll:
            # Проигрыш
            try:
                with self.db.transaction() as conn:
                    # 1. Списание проигрыша с игрока
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] - bet
                    )
                    
                    # 2. Зачисление в игровую казну
                    self.economy_manager.treasury.add('game', bet, f"dice loss from {user['user_id']}", conn)
                    
                    # 3. Логирование
                    self.db.log_transaction(
                        self.chat_id,
                        user["user_id"],
                        0,
                        bet,
                        "game_lose",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_lose",
                        f"Проиграл {bet}🚬 в кости",
                        conn=conn
                    )

                # Обновляем квесты
                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", -bet)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"❌ Ты проиграл! -{bet}🚬"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"❌ Проигрыш {bet}🚬")

            except Exception as e:
                logger.error(f"❌ Ошибка при обработке проигрыша: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        else:
            # Ничья - без изменений баланса
            updated_user = user
            result_text += f"🤝 Ничья! Ставка возвращена."
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "🤝 Ничья!")

        result_text += f"\n\n💳 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
        self.bot.send_message(call.message.chat.id, result_text)

    # ---------- ИГРА В СЛОТЫ ----------
    def play_slots(self, call, user, bet):
        """Игра в слоты с использованием игровой казны (без автодозаправки)"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] play_slots: user={user['user_id']}, bet={bet}")
        
        if bet < MINI_GAMES["slots"]["min_bet"] or bet > MINI_GAMES["slots"]["max_bet"]:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Ставка должна быть от {MINI_GAMES['slots']['min_bet']} до {MINI_GAMES['slots']['max_bet']}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if user["cigarettes"] < bet:
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        symbols = ["🍒", "🍋", "🍊", "🍇", "🔔", "💎", "7", "⭐"]
        
        slot1 = random.choice(symbols)
        slot2 = random.choice(symbols)
        slot3 = random.choice(symbols)
        
        result_text = f"🎰 СЛОТЫ\n\n"
        result_text += f"╔═══╦═══╦═══╗\n"
        result_text += f"║ {slot1} ║ {slot2} ║ {slot3} ║\n"
        result_text += f"╚═══╩═══╩═══╝\n\n"

        multiplier = self._check_slots_win(slot1, slot2, slot3)

        if multiplier > 0:
            win_amount = int(bet * multiplier)
            
            # Проверяем игровую казну
            game_balance = self.economy_manager.treasury.get_balance('game')
            if game_balance < win_amount:
                self.bot.send_message(
                    call.message.chat.id,
                    f"❌ В игровой казне недостаточно средств для выплаты. Попробуй позже."
                )
                return

            tax = self.economy_manager.tax.calculate_tax(win_amount)
            player_gets = win_amount - tax

            try:
                with self.db.transaction() as conn:
                    self.economy_manager.treasury.subtract('game', win_amount, f"slots win to {user['user_id']}", conn)
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] + player_gets
                    )
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, self.chat_id, self.economy_manager.treasury,
                                                           f"slots win tax", conn)
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        user["user_id"],
                        player_gets,
                        "game_win",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_win",
                        f"Выиграл {win_amount}🚬 в слоты (x{multiplier}), налог {tax}🚬",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", player_gets)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"🎉 ВЫИГРЫШ! x{multiplier}\n"
                result_text += f"💰 +{player_gets}🚬 (налог {tax}🚬)"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"🎉 Выигрыш {player_gets}🚬!")

            except Exception as e:
                logger.error(f"❌ Ошибка при выигрыше в слоты: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        else:
            # Проигрыш
            try:
                with self.db.transaction() as conn:
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] - bet
                    )
                    self.economy_manager.treasury.add('game', bet, f"slots loss from {user['user_id']}", conn)
                    self.db.log_transaction(
                        self.chat_id,
                        user["user_id"],
                        0,
                        bet,
                        "game_lose",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_lose",
                        f"Проиграл {bet}🚬 в слоты",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", -bet)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"❌ Проигрыш! -{bet}🚬"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"❌ Проигрыш {bet}🚬")

            except Exception as e:
                logger.error(f"❌ Ошибка при проигрыше в слоты: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        result_text += f"\n\n💳 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
        self.bot.send_message(call.message.chat.id, result_text)

    def _check_slots_win(self, s1, s2, s3):
        """Проверка выигрыша в слотах"""
        if s1 == "7" and s2 == "7" and s3 == "7":
            return 50
        elif s1 == s2 == s3:
            if s1 == "💎":
                return 25
            elif s1 == "🔔":
                return 20
            elif s1 == "⭐":
                return 15
            elif s1 == "🍒":
                return 10
            else:
                return 8
        elif s1 == s2 or s2 == s3 or s1 == s3:
            return 2
        elif s1 == "7" or s2 == "7" or s3 == "7":
            return 1.5
        else:
            return 0

    # ---------- РУССКАЯ РУЛЕТКА ----------
    def play_roulette(self, call, user, bet):
        """Русская рулетка с интеграцией игровой казны (без автодозаправки)"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] play_roulette: user={user['user_id']}, bet={bet}")
        
        if bet < MINI_GAMES["roulette"]["min_bet"] or bet > MINI_GAMES["roulette"]["max_bet"]:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Ставка должна быть от {MINI_GAMES['roulette']['min_bet']} до {MINI_GAMES['roulette']['max_bet']}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if user["cigarettes"] < bet:
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        chamber = random.randint(1, 6)
        
        result_text = f"🎡 РУССКАЯ РУЛЕТКА\n\n"
        result_text += f"🔫 В барабане 1 патрон из 6\n"
        result_text += f"💥 Крутим барабан...\n\n"

        if chamber == 1:
            # Проигрыш (стрельнуло)
            damage = random.randint(20, 40)
            new_health = max(0, user["health"] - damage)
            
            result_text += f"💥 БАХ! Тебе не повезло...\n"
            result_text += f"❤️ Потеряно здоровья: {damage}\n"
            
            try:
                with self.db.transaction() as conn:
                    # Списание проигрыша с игрока (ставка)
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] - bet,
                        health=new_health
                    )
                    # Проигранная ставка идёт в игровую казну
                    self.economy_manager.treasury.add('game', bet, f"roulette loss from {user['user_id']}", conn)
                    
                    self.db.log_transaction(
                        self.chat_id,
                        user["user_id"],
                        0,
                        bet,
                        "game_lose",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_lose",
                        f"Проиграл {bet}🚬 в рулетку, урон {damage}❤️",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", -bet)
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "health_lost", damage)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"\n\n💳 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
                result_text += f"\n❤️ Здоровье: {updated_user['health']}/{MAX_HEALTH}"
                
                self.bot.send_message(call.message.chat.id, result_text)
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"💥 Проигрыш {bet}🚬")
                
                if new_health <= 0:
                    self.health_system.check_health(
                        self.db.get_user(user["user_id"], self.chat_id), 
                        self.chat_id
                    )

            except Exception as e:
                logger.error(f"❌ Ошибка при проигрыше в рулетку: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        else:
            # Выигрыш (повезло)
            win_amount = bet * 5
            
            # Проверка игровой казны
            game_balance = self.economy_manager.treasury.get_balance('game')
            if game_balance < win_amount:
                self.bot.send_message(
                    call.message.chat.id,
                    f"❌ В игровой казне недостаточно средств для выплаты. Попробуй позже."
                )
                return

            tax = self.economy_manager.tax.calculate_tax(win_amount)
            player_gets = win_amount - tax

            result_text += f"😌 Щелчок... Тебе повезло!\n"
            
            try:
                with self.db.transaction() as conn:
                    self.economy_manager.treasury.subtract('game', win_amount, f"roulette win to {user['user_id']}", conn)
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] + player_gets
                    )
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, self.chat_id, self.economy_manager.treasury,
                                                           f"roulette win tax", conn)
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        user["user_id"],
                        player_gets,
                        "game_win",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_win",
                        f"Выиграл {win_amount}🚬 в рулетку, налог {tax}🚬",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", player_gets)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"💰 Выигрыш: +{player_gets}🚬 (налог {tax}🚬)"
                result_text += f"\n\n💳 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
                
                self.bot.send_message(call.message.chat.id, result_text)
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"💰 Выигрыш {player_gets}🚬!")

            except Exception as e:
                logger.error(f"❌ Ошибка при выигрыше в рулетку: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

    # ---------- ОРЁЛ И РЕШКА ----------
    def show_coin_choice(self, call, user, bet):
        """Показать выбор стороны монеты"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] show_coin_choice: user={user['user_id']}, bet={bet}")
        
        if bet < MINI_GAMES["coin"]["min_bet"] or bet > MINI_GAMES["coin"]["max_bet"]:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Ставка должна быть от {MINI_GAMES['coin']['min_bet']} до {MINI_GAMES['coin']['max_bet']}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        if user["cigarettes"] < bet:
            self.bot.send_message(
                call.message.chat.id, 
                f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬"
            )
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
            return

        ikb = types.InlineKeyboardMarkup(row_width=2)
        ikb.add(
            types.InlineKeyboardButton("🦅 Орёл", callback_data=f"coin_choice_орёл_{bet}"),
            types.InlineKeyboardButton("💀 Решка", callback_data=f"coin_choice_решка_{bet}")
        )
        ikb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel"))

        self.bot.send_message(
            call.message.chat.id,
            f"🪙 ОРЁЛ ИЛИ РЕШКА?\n\n"
            f"💰 Ставка: {bet}🚬\n\n"
            f"Выбери сторону:",
            reply_markup=ikb
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def play_coin(self, call, user, bet, choice):
        """Игра в орёл и решку с интеграцией игровой казны (без автодозаправки)"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] play_coin: user={user['user_id']}, bet={bet}, choice={choice}")
        
        if not self.economy_manager:
            self.bot.send_message(call.message.chat.id, "❌ Экономическая система недоступна")
            return

        result = random.choice(["орёл", "решка"])
        
        result_text = f"🪙 ОРЁЛ И РЕШКА\n\n"
        result_text += f"🎲 Выпало: {'🦅 ' + result.upper() if result == 'орёл' else '💀 ' + result.upper()}\n"
        result_text += f"🎯 Твой выбор: {'🦅 ' + choice.upper() if choice == 'орёл' else '💀 ' + choice.upper()}\n\n"

        if result == choice:
            # Выигрыш
            win_amount = bet
            
            # Проверка игровой казны
            game_balance = self.economy_manager.treasury.get_balance('game')
            if game_balance < win_amount:
                self.bot.send_message(
                    call.message.chat.id,
                    f"❌ В игровой казне недостаточно средств для выплаты. Попробуй позже."
                )
                return

            tax = self.economy_manager.tax.calculate_tax(win_amount)
            player_gets = win_amount - tax

            try:
                with self.db.transaction() as conn:
                    self.economy_manager.treasury.subtract('game', win_amount, f"coin win to {user['user_id']}", conn)
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] + player_gets
                    )
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, self.chat_id, self.economy_manager.treasury,
                                                           f"coin win tax", conn)
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        user["user_id"],
                        player_gets,
                        "game_win",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_win",
                        f"Выиграл {win_amount}🚬 в монетку, налог {tax}🚬",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", player_gets)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"✅ Ты угадал! +{player_gets}🚬 (налог {tax}🚬)"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"✅ Выигрыш {player_gets}🚬!")

            except Exception as e:
                logger.error(f"❌ Ошибка при выигрыше в монетку: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        else:
            # Проигрыш
            try:
                with self.db.transaction() as conn:
                    self.db.update_user(
                        user["user_id"], 
                        self.chat_id, 
                        conn=conn,
                        cigarettes=user["cigarettes"] - bet
                    )
                    self.economy_manager.treasury.add('game', bet, f"coin loss from {user['user_id']}", conn)
                    self.db.log_transaction(
                        self.chat_id,
                        user["user_id"],
                        0,
                        bet,
                        "game_lose",
                        conn=conn
                    )
                    self.db.log_event(
                        self.chat_id,
                        user["user_id"],
                        "game_lose",
                        f"Проиграл {bet}🚬 в монетку",
                        conn=conn
                    )

                if self.quest_system:
                    self.quest_system.update_daily_progress(user["user_id"], self.chat_id, "cigarettes_earned", -bet)

                updated_user = self.db.get_user(user["user_id"], self.chat_id) or user
                result_text += f"❌ Ты не угадал! -{bet}🚬"
                
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, f"❌ Проигрыш {bet}🚬")

            except Exception as e:
                logger.error(f"❌ Ошибка при проигрыше в монетку: {e}")
                self.bot.send_message(call.message.chat.id, f"❌ Произошла ошибка: {str(e)[:50]}")
                return

        result_text += f"\n\n💳 Новый баланс: {format_number(updated_user['cigarettes'])}🚬"
        self.bot.send_message(call.message.chat.id, result_text)

    # ---------- ДУЭЛЬ ----------
    def handle_duel_direct(self, call, user, bet, target_id):
        """Обработка дуэли, когда ставка и ID указаны в одной строке"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] handle_duel_direct: user={user['user_id']}, bet={bet}, target_id={target_id}")
        
        # Проверка ставки
        if bet < MINI_GAMES["dice_duel"]["min_bet"] or bet > MINI_GAMES["dice_duel"]["max_bet"]:
            self.bot.send_message(
                call.message.chat.id,
                f"❌ Ставка должна быть от {MINI_GAMES['dice_duel']['min_bet']} до {MINI_GAMES['dice_duel']['max_bet']}🚬"
            )
            return

        if user["cigarettes"] < bet:
            self.bot.send_message(call.message.chat.id, f"❌ Недостаточно сигарет! У тебя {user['cigarettes']}🚬, нужно {bet}🚬")
            return

        target = self.db.get_user(target_id, self.chat_id)
        if not target:
            self.bot.send_message(call.message.chat.id, "❌ Игрок не найден!")
            return

        if target_id == user["user_id"]:
            self.bot.send_message(call.message.chat.id, "❌ Нельзя вызвать на дуэль самого себя!")
            return

        can, reason = can_do_action(target, "game")
        if not can:
            self.bot.send_message(call.message.chat.id, f"❌ Противник {reason.lower()}!")
            return

        # Проверяем кулдаун (5 минут между дуэлями с одним и тем же игроком)
        ok, remaining = self.db.check_cooldown(user["user_id"], self.chat_id, f"duel_{target_id}", 300)
        if not ok:
            self.bot.send_message(call.message.chat.id, f"⏳ Нельзя так часто вызывать на дуэль. Подожди {format_time(remaining)}")
            return

        # Создаём дуэль
        duel_id = f"{user['user_id']}_{target_id}_{int(time.time())}"
        
        self.active_duels[duel_id] = {
            "player1": user["user_id"],
            "player1_name": user["name"],
            "player2": target_id,
            "player2_name": target['name'],
            "bet": bet,
            "status": "waiting",
            "created": time.time()
        }

        ikb = types.InlineKeyboardMarkup()
        ikb.add(
            types.InlineKeyboardButton("⚔️ Принять", callback_data=f"accept_duel_{duel_id}"),
            types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_duel_{duel_id}")
        )

        self.bot.send_message(
            self.chat_id,
            f"⚔️ ДУЭЛЬ\n\n"
            f"{user['name']} вызывает {target['name']} на дуэль!\n"
            f"💰 Ставка: {bet}🚬\n\n"
            f"{target['name']}, прими вызов!",
            reply_markup=ikb
        )

        self.bot.send_message(
            user["user_id"],
            f"✅ Вызов отправлен {target['name']}!"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id, "✅ Вызов отправлен!")

    def start_duel_setup(self, call, user, bet=None):
        """Начать настройку дуэли"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] start_duel_setup: user={user['user_id']}, bet={bet}")
        
        if bet:
            if self.base_handlers:
                self.base_handlers.mini_games[user["user_id"]] = {
                    "game": "dice_duel",
                    "step": "waiting_target",
                    "bet": bet
                }
        
        if self.base_handlers:
            self.base_handlers.waiting_for[user["user_id"]] = "duel_target"

        self.bot.send_message(
            call.message.chat.id,
            "⚔️ ДУЭЛЬ\n\n"
            "Отправь ID противника для дуэли:\n\n"
            "❌ /cancel для отмены"
        )
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def process_duel_target(self, m, target_id):
        """Обработка выбора противника для дуэли"""
        self.chat_id = m.chat.id
        logger.info(f"🔍 [minigames] process_duel_target: user={m.from_user.id}, target_id={target_id}")
        
        target = self.db.get_user(target_id, self.chat_id)
        if not target:
            self.bot.send_message(m.chat.id, "❌ Игрок не найден!")
            return

        if target_id == m.from_user.id:
            self.bot.send_message(m.chat.id, "❌ Нельзя вызвать на дуэль самого себя!")
            return

        can, reason = can_do_action(target, "game")
        if not can:
            self.bot.send_message(m.chat.id, f"❌ Противник {reason.lower()}!")
            return

        bet = None
        if self.base_handlers and m.from_user.id in self.base_handlers.mini_games:
            game_data = self.base_handlers.mini_games.get(m.from_user.id, {})
            bet = game_data.get("bet")
        
        if bet:
            fake_call = type('Call', (), {
                'message': m,
                'data': 'dice_duel',
                'id': None,
                'is_fake': True
            })()
            user = self.db.get_user(m.from_user.id, self.chat_id)
            self.handle_duel_direct(fake_call, user, bet, target_id)
            
            if self.base_handlers and m.from_user.id in self.base_handlers.mini_games:
                del self.base_handlers.mini_games[m.from_user.id]
        else:
            if self.base_handlers:
                self.base_handlers.mini_games[m.from_user.id] = {
                    "game": "dice_duel",
                    "step": "waiting_bet",
                    "target_id": target_id,
                    "target_name": target['name']
                }

            self.bot.send_message(
                m.chat.id,
                f"⚔️ ДУЭЛЬ С {target['name']}\n\n"
                f"💰 Введи ставку от {MINI_GAMES['dice_duel']['min_bet']} до {MINI_GAMES['dice_duel']['max_bet']}🚬:\n\n"
                f"❌ /cancel для отмены"
            )

    def accept_duel(self, call, user, duel_id):
        """Принять дуэль (исправленная логика начисления)"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] accept_duel: user={user['user_id']}, duel_id={duel_id}")
        
        duel = self.active_duels.get(duel_id)
        if not duel:
            self.bot.answer_callback_query(call.id, "❌ Дуэль не найдена или истекла!")
            return

        if duel["player2"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Это не твоя дуэль!")
            return

        if duel["status"] != "waiting":
            self.bot.answer_callback_query(call.id, "❌ Дуэль уже начата или завершена!")
            return

        player1 = self.db.get_user(duel["player1"], self.chat_id)
        player2 = self.db.get_user(duel["player2"], self.chat_id)

        if not player1 or not player2:
            self.bot.answer_callback_query(call.id, "❌ Один из игроков не найден!")
            return

        if player1["cigarettes"] < duel["bet"]:
            self.bot.send_message(
                self.chat_id,
                f"❌ {duel['player1_name']} не может участвовать - недостаточно средств! У него {player1['cigarettes']}🚬, нужно {duel['bet']}🚬"
            )
            self.bot.answer_callback_query(call.id, "❌ У противника нет средств!")
            del self.active_duels[duel_id]
            return

        if player2["cigarettes"] < duel["bet"]:
            self.bot.send_message(
                self.chat_id,
                f"❌ {duel['player2_name']} не может участвовать - недостаточно средств! У тебя {player2['cigarettes']}🚬, нужно {duel['bet']}🚬"
            )
            self.bot.answer_callback_query(call.id, "❌ У тебя недостаточно средств!")
            del self.active_duels[duel_id]
            return

        duel["status"] = "active"
        
        try:
            with self.db.transaction() as conn:
                # Правильная логика: списываем ставки у обоих
                conn.execute(
                    "UPDATE users SET cigarettes = cigarettes - ? WHERE user_id=? AND chat_id=?",
                    (duel["bet"], duel["player1"], self.chat_id)
                )
                conn.execute(
                    "UPDATE users SET cigarettes = cigarettes - ? WHERE user_id=? AND chat_id=?",
                    (duel["bet"], duel["player2"], self.chat_id)
                )
                
                player1_roll = random.randint(1, 6)
                player2_roll = random.randint(1, 6)

                result_text = f"⚔️ ДУЭЛЬ: {duel['player1_name']} vs {duel['player2_name']}\n\n"
                result_text += f"🎲 {duel['player1_name']} бросил: {player1_roll}\n"
                result_text += f"🎲 {duel['player2_name']} бросил: {player2_roll}\n\n"

                if player1_roll > player2_roll:
                    # Победитель получает обе ставки (2*bet)
                    conn.execute(
                        "UPDATE users SET cigarettes = cigarettes + ? WHERE user_id=? AND chat_id=?",
                        (2 * duel["bet"], duel["player1"], self.chat_id)
                    )
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        duel["player1"],
                        duel["bet"],
                        "duel_win",
                        conn=conn
                    )
                    result_text += f"🏆 Победил {duel['player1_name']}!\n"
                    result_text += f"💰 Выигрыш: +{duel['bet']}🚬"
                    
                    # Записываем кулдаун для победителя (чтобы не спамить дуэлями)
                    self.db.set_cooldown(duel["player1"], self.chat_id, f"duel_{duel['player2']}", int(time.time()), conn)

                elif player2_roll > player1_roll:
                    conn.execute(
                        "UPDATE users SET cigarettes = cigarettes + ? WHERE user_id=? AND chat_id=?",
                        (2 * duel["bet"], duel["player2"], self.chat_id)
                    )
                    self.db.log_transaction(
                        self.chat_id,
                        0,
                        duel["player2"],
                        duel["bet"],
                        "duel_win",
                        conn=conn
                    )
                    result_text += f"🏆 Победил {duel['player2_name']}!\n"
                    result_text += f"💰 Выигрыш: +{duel['bet']}🚬"
                    
                    self.db.set_cooldown(duel["player2"], self.chat_id, f"duel_{duel['player1']}", int(time.time()), conn)

                else:
                    # Ничья - возвращаем ставки
                    conn.execute(
                        "UPDATE users SET cigarettes = cigarettes + ? WHERE user_id=? AND chat_id=?",
                        (duel["bet"], duel["player1"], self.chat_id)
                    )
                    conn.execute(
                        "UPDATE users SET cigarettes = cigarettes + ? WHERE user_id=? AND chat_id=?",
                        (duel["bet"], duel["player2"], self.chat_id)
                    )
                    result_text += f"🤝 Ничья! Ставки возвращены."

                self.bot.send_message(self.chat_id, result_text)

            # Обновляем квесты (налог на выигрыш в дуэли не применяется)
            if self.quest_system and player1_roll != player2_roll:
                winner = duel["player1"] if player1_roll > player2_roll else duel["player2"]
                self.quest_system.update_daily_progress(winner, self.chat_id, "cigarettes_earned", duel["bet"])

            try:
                self.bot.delete_message(self.chat_id, call.message.message_id)
            except:
                pass

            del self.active_duels[duel_id]
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Дуэль проведена!")

        except Exception as e:
            logger.error(f"❌ Ошибка при обработке дуэли: {e}")
            self.bot.answer_callback_query(call.id, "❌ Ошибка при начале дуэли!")
            del self.active_duels[duel_id]

    def reject_duel(self, call, user, duel_id):
        """Отклонить дуэль"""
        self.chat_id = call.message.chat.id
        logger.info(f"🔍 [minigames] reject_duel: user={user['user_id']}, duel_id={duel_id}")
        
        duel = self.active_duels.get(duel_id)
        if not duel:
            self.bot.answer_callback_query(call.id, "❌ Дуэль не найдена!")
            return

        if duel["player2"] != user["user_id"]:
            self.bot.answer_callback_query(call.id, "❌ Это не твоя дуэль!")
            return

        self.bot.send_message(
            self.chat_id,
            f"❌ {user['name']} отклонил вызов на дуэль!"
        )

        try:
            self.bot.send_message(
                duel["player1"],
                f"❌ {user['name']} отклонил твой вызов на дуэль!"
            )
        except:
            pass

        del self.active_duels[duel_id]
        
        try:
            self.bot.delete_message(self.chat_id, call.message.message_id)
        except:
            pass

        self.bot.answer_callback_query(call.id, "❌ Дуэль отклонена")

    # ---------- ОЧИСТКА ПРОСРОЧЕННЫХ ДУЭЛЕЙ ----------
    def cleanup_expired_duels(self):
        """Очистка просроченных дуэлей (вызывается периодически)"""
        current_time = time.time()
        expired = []
        
        for duel_id, duel in self.active_duels.items():
            if current_time - duel["created"] > 300:  # 5 минут
                expired.append(duel_id)
                
                try:
                    self.bot.send_message(
                        duel["player1"],
                        f"⏰ Вызов на дуэль истёк (противник не ответил)"
                    )
                except:
                    pass
                    
        for duel_id in expired:
            del self.active_duels[duel_id]
