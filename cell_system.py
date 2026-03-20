import random
import time
import json
import hashlib
import logging
from telebot import types
from config import *
from utils import *
from keyboards import main_ikb

# Настройка логирования
logger = logging.getLogger(__name__)

class CellSystem:
    def __init__(self, bot, db, buff_system=None):
        self.bot = bot
        self.db = db
        self.buff_system = buff_system
        self.quest_system = None
        self.economy_manager = None
        self.base_handlers = None
        self.cell_cooldowns = {}  # больше не используется, оставлено для совместимости
        self.waiting_for_trade = {}
        self.consecutive_wins = {}
        self.fight_games = {}  # временное хранилище для данных мини-игр в драках

    # ---------- ВСПОМОГАТЕЛЬНЫЕ ----------
    def has_item(self, user_id, chat_id, item_key):
        """Проверяет наличие предмета в инвентаре"""
        try:
            inventory = self.db.get_inventory(user_id, chat_id)
            if not inventory:
                return False
            for item in inventory:
                if item['item_key'] == item_key and item['quantity'] > 0:
                    return True
            return False
        except Exception as e:
            logger.error(f"Ошибка в has_item: {e}")
            return False

    def get_cell_status(self, user):
        """Возвращает статус в камере на основе авторитета"""
        authority = user.get("authority", 0)
        if authority >= 50:
            return "👑 Пахан камеры"
        elif authority >= 30:
            return "⭐ Старший"
        elif authority >= 10:
            return "👊 Крутой"
        else:
            return "👶 Обычный"

    def get_user_mention(self, user):
        """Создаёт упоминание пользователя с гиперссылкой"""
        name = user['name']
        user_id = user['user_id']
        return f"<a href='tg://user?id={user_id}'>{name}</a>"

    def _send_updated_cell_info_to_all(self, cell, chat_id):
        """Отправляет обновлённую информацию о камере всем участникам"""
        try:
            participants = []
            if cell['user1_id']:
                participants.append(cell['user1_id'])
            if cell['user2_id']:
                participants.append(cell['user2_id'])
            
            for user_id in participants:
                self._send_updated_cell_info(user_id, chat_id)
        except Exception as e:
            logger.error(f"Ошибка в _send_updated_cell_info_to_all: {e}")

    def _send_updated_cell_info(self, user_id, chat_id):
        """Отправляет обновлённую информацию о камере конкретному пользователю"""
        try:
            user = self.db.get_user(user_id, chat_id)
            if not user:
                return
            cell = self.db.get_cell(user_id, chat_id)
            if not cell:
                return
            mates = self.db.get_cell_mates(user_id, chat_id)
            is_leader = (cell['leader_id'] == user_id)

            content = f"🚪 Комната №{cell['cell_number']}\n"
            if cell['leader_id']:
                leader = self.db.get_user(cell['leader_id'], chat_id)
                leader_name = self.get_user_mention(leader) if leader else "неизвестно"
            else:
                leader_name = "никто"
            content += f"👑 Глава: {'ты' if is_leader else leader_name}\n"
            content += f"👥 Сокамерников: {len(mates)}/{MAX_CELL_MATES}\n\n"
            content += f"👤 Ты: {self.get_user_mention(user)}\n"
            
            if mates:
                mate_id = mates[0]
                mate = self.db.get_user(mate_id, chat_id)
                if mate:
                    content += f"👥 Сокамерник: {self.get_user_mention(mate)} – {mate['cigarettes']}🚬\n"
                    content += f"❤️ Здоровье: {mate['health']}/{MAX_HEALTH}\n"
            else:
                content += "💡 В комнате пусто.\n"
            
            msg = create_beautiful_message(f"🚪 КОМНАТА №{cell['cell_number']}", content)
            
            try:
                self.bot.send_message(user_id, msg, parse_mode='HTML')
            except Exception as e:
                logger.warning(f"Не удалось отправить обновление пользователю {user_id}: {e}")
        except Exception as e:
            logger.error(f"Ошибка в _send_updated_cell_info: {e}")

    # ---------- ПОКАЗ ИНФОРМАЦИИ О КАМЕРЕ ----------
    def show_cell_info(self, call, user):
        """Показать информацию о камере"""
        chat_id = call.message.chat.id
        cell = self.db.get_cell(user["user_id"], chat_id)

        if not cell:
            msg = create_beautiful_message(
                "🚪 КОМНАТА",
                "У тебя нет комнаты.\n\n"
                "Что делать:\n"
                "• занять – занять свободную комнату\n"
                "• найти – найти комнату для заселения",
                "💡 Используй кнопки ниже"
            )
            ikb = types.InlineKeyboardMarkup(row_width=2)
            ikb.add(
                types.InlineKeyboardButton("🏠 Занять", callback_data="cell_occupy"),
                types.InlineKeyboardButton("🔍 Найти", callback_data="cell_join_menu")
            )
            ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
            self.bot.send_message(chat_id, msg, reply_markup=ikb)
            
            if call and not (hasattr(call, 'is_fake') and call.is_fake):
                try:
                    self.bot.answer_callback_query(call.id)
                except:
                    pass
            return

        cell_mates = self.db.get_cell_mates(user["user_id"], chat_id)
        has_mate = len(cell_mates) > 0
        is_leader = (cell['leader_id'] == user["user_id"])

        content = f"🚪 Комната №{cell['cell_number']}\n"
        if cell['leader_id']:
            leader = self.db.get_user(cell['leader_id'], chat_id)
            leader_name = self.get_user_mention(leader) if leader else "неизвестно"
        else:
            leader_name = "никто"
        content += f"👑 Глава: {'ты' if is_leader else leader_name}\n"
        content += f"👥 Сокамерников: {len(cell_mates)}/{MAX_CELL_MATES}\n\n"
        content += f"👤 Ты: {self.get_user_mention(user)}\n"

        if has_mate:
            mate_id = cell_mates[0]
            mate = self.db.get_user(mate_id, chat_id)
            if mate:
                content += f"👥 Сокамерник: {self.get_user_mention(mate)} – {mate['cigarettes']}🚬\n"
                content += f"❤️ Здоровье: {mate['health']}/{MAX_HEALTH}\n"
        else:
            content += "💡 В комнате пусто.\n"

        content += f"\n🎭 Твой статус: {self.get_cell_status(user)}"

        msg = create_beautiful_message(
            f"🚪 КОМНАТА №{cell['cell_number']}",
            content
        )

        ikb = types.InlineKeyboardMarkup(row_width=2)

        if not has_mate:
            ikb.add(types.InlineKeyboardButton("👥 Пригласить", callback_data="cell_invite_menu"))
        else:
            ikb.add(
                types.InlineKeyboardButton("🔪 Петушить", callback_data="cell_bully"),
                types.InlineKeyboardButton("🥊 Драться", callback_data="cell_fight")
            )
            ikb.add(
                types.InlineKeyboardButton("🎴 Карты", callback_data="cell_cards"),
                types.InlineKeyboardButton("🍵 Чифир", callback_data="cell_chifir")
            )

        if is_leader and has_mate:
            ikb.add(types.InlineKeyboardButton("👢 Выселить", callback_data="cell_kick"))

        ikb.add(types.InlineKeyboardButton("🚪 Выйти", callback_data="cell_leave"))
        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))

        self.bot.send_message(chat_id, msg, reply_markup=ikb, parse_mode='HTML')

        if call and not (hasattr(call, 'is_fake') and call.is_fake):
            try:
                self.bot.answer_callback_query(call.id)
            except:
                pass

    # ---------- ЗАНЯТЬ КОМНАТУ ----------
    def occupy_cell(self, call, user):
        """Занять свободную комнату (с проверкой ресурсов)"""
        chat_id = call.message.chat.id
        cell = self.db.get_cell(user["user_id"], chat_id)
        if cell:
            self.bot.answer_callback_query(call.id, "❌ У тебя уже есть комната!")
            return

        if not self.economy_manager:
            self.bot.answer_callback_query(call.id, "❌ Экономическая система недоступна")
            return

        prison_balance = self.economy_manager.treasury.get_balance('prison')
        boards_available = self.economy_manager.resource.get_quantity('boards')

        if prison_balance < CELL_MAINTENANCE_COST:
            self.bot.answer_callback_query(call.id, f"❌ В казне тюрьмы недостаточно средств для содержания камеры (нужно {CELL_MAINTENANCE_COST}🚬)")
            return

        if boards_available < CELL_BOARDS_REQUIRED:
            self.bot.answer_callback_query(call.id, f"❌ На складе недостаточно досок (нужно {CELL_BOARDS_REQUIRED} шт.)")
            return

        try:
            with self.db.transaction() as conn:
                cell_number = self.db.create_cell(chat_id, user["user_id"], conn=conn)
                
                self.economy_manager.treasury.subtract('prison', CELL_MAINTENANCE_COST, f"cell {cell_number} first day", conn)
                self.economy_manager.resource.remove('boards', CELL_BOARDS_REQUIRED, conn)
                
                self.db.log_event(
                    chat_id,
                    user["user_id"],
                    "cell_occupy",
                    f"Занял комнату №{cell_number}, списано {CELL_MAINTENANCE_COST}🚬 и {CELL_BOARDS_REQUIRED} досок",
                    conn=conn
                )

            self.bot.answer_callback_query(call.id, f"✅ Ты занял комнату №{cell_number}")
            self.show_cell_info(call, user)

        except Exception as e:
            logger.error(f"Ошибка при занятии комнаты: {e}")
            self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- ПОКИНУТЬ КОМНАТУ ----------
    def leave_cell(self, call, user):
        """Покинуть комнату"""
        chat_id = call.message.chat.id
        cell = self.db.get_cell(user["user_id"], chat_id)
        if not cell:
            self.bot.answer_callback_query(call.id, "❌ Ты не в комнате!")
            return

        try:
            mates = self.db.get_cell_mates(user["user_id"], chat_id)
            mate_id = mates[0] if mates else None

            self.db.leave_cell(user["user_id"], chat_id)

            if mate_id:
                mate = self.db.get_user(mate_id, chat_id)
                if mate:
                    self.bot.send_message(
                        chat_id,
                        f"🚪 {self.get_user_mention(user)} покинул комнату №{cell['cell_number']}. {self.get_user_mention(mate)} остался один.",
                        parse_mode='HTML'
                    )
                    self._send_updated_cell_info(mate_id, chat_id)

            self.bot.answer_callback_query(call.id, "✅ Ты покинул комнату")

            msg = create_beautiful_message(
                "🚪 ВЫХОД",
                "Ты покинул свою комнату.\n\n"
                "Что дальше:\n"
                "• занять – занять новую комнату\n"
                "• найти – найти комнату для заселения"
            )
            ikb = types.InlineKeyboardMarkup()
            ikb.add(
                types.InlineKeyboardButton("🏠 Занять", callback_data="cell_occupy"),
                types.InlineKeyboardButton("🔍 Найти", callback_data="cell_join_menu")
            )
            ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
            self.bot.send_message(chat_id, msg, reply_markup=ikb)

        except Exception as e:
            logger.error(f"Ошибка при выходе из комнаты: {e}")
            self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- ПРИГЛАШЕНИЯ ----------
    def show_invite_menu(self, call, user):
        """Показать список доступных для приглашения игроков"""
        chat_id = call.message.chat.id
        cell = self.db.get_cell(user["user_id"], chat_id)
        if not cell:
            self.bot.answer_callback_query(call.id, "❌ У тебя нет комнаты!")
            return

        cell_mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if len(cell_mates) >= MAX_CELL_MATES:
            self.bot.answer_callback_query(call.id, "❌ В камере нет мест!")
            return

        available = self.db.get_available_players_for_invitation(user["user_id"], chat_id)
        if not available:
            self.bot.answer_callback_query(call.id, "❌ Нет доступных игроков!")
            return

        msg = create_beautiful_message(
            "👥 ПРИГЛАШЕНИЕ",
            "Выбери игрока для приглашения:",
            f"📊 Всего: {len(available)} игроков"
        )

        ikb = types.InlineKeyboardMarkup(row_width=1)
        for player in available[:10]:
            btn_text = f"{player['name']} – {rank_name(player['rank'])} – {player['cigarettes']}🚬"
            ikb.add(types.InlineKeyboardButton(
                btn_text[:40],
                callback_data=f"invite_player_{player['user_id']}"
            ))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="cell_info"))
        self.bot.send_message(chat_id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def send_invitation(self, call, user, chat_id, target_id):
        """Отправить приглашение конкретному игроку"""
        try:
            cell = self.db.get_cell(user["user_id"], chat_id)
            if not cell:
                self.bot.answer_callback_query(call.id, "❌ У тебя нет комнаты!")
                return

            target = self.db.get_user(target_id, chat_id)
            if not target:
                self.bot.answer_callback_query(call.id, "❌ Игрок не найден!")
                return

            if target.get("cell_number", 0) > 0:
                self.bot.answer_callback_query(call.id, "❌ Игрок уже в комнате!")
                return

            invite_id = self.db.create_chat_invitation(
                chat_id=chat_id,
                from_user_id=user["user_id"],
                from_user_name=user["name"],
                target_user_id=target_id,
                target_username=target.get("username", ""),
                target_name=target["name"],
                cell_id=cell["cell_id"],
                cell_number=cell["cell_number"]
            )

            msg = create_beautiful_message(
                "👥 ПРИГЛАШЕНИЕ",
                f"{self.get_user_mention(user)} приглашает {self.get_user_mention(target)} в комнату №{cell['cell_number']}!\n\n"
                f"🏷 Ранг: {rank_name(user['rank'])}\n"
                f"💰 Сигарет: {user['cigarettes']}🚬\n"
                f"👑 Авторитет: {user.get('authority', 0)}",
                f"⏰ Приглашение действует 5 минут"
            )

            ikb = types.InlineKeyboardMarkup()
            ikb.add(
                types.InlineKeyboardButton("✅ Принять", callback_data=f"accept_invite_{invite_id}"),
                types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_invite_{invite_id}")
            )

            self.bot.send_message(chat_id, msg, reply_markup=ikb, parse_mode='HTML')
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"✅ Приглашение отправлено!")

            try:
                self.bot.delete_message(call.message.chat.id, call.message.message_id)
            except:
                pass

        except Exception as e:
            logger.error(f"Ошибка send_invitation: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при отправке приглашения")

    def accept_invitation(self, call, user, chat_id, invite_id):
        """Принять приглашение"""
        try:
            invite = self.db.get_chat_invitation(invite_id, chat_id)
            if not invite:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Приглашение не найдено!")
                return
            if invite["target_user_id"] != user["user_id"]:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Это не твоё приглашение!")
                return
            if time.time() > invite["expires"]:
                self.db.update_invitation_status(invite_id, chat_id, "expired")
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Приглашение истекло!")
                return

            cell = self.db.execute(
                "SELECT * FROM cells WHERE cell_id=? AND chat_id=?",
                (invite["cell_id"], chat_id),
                fetch_one=True
            )
            if not cell:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Комната не найдена!")
                return

            mates = self.db.get_cell_mates(invite["from_user_id"], chat_id)
            if len(mates) >= MAX_CELL_MATES:
                self.db.update_invitation_status(invite_id, chat_id, "no_space")
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ В комнате нет мест!")
                return

            success = self.db.add_to_cell(cell["cell_id"], user["user_id"], chat_id)
            if success:
                self.db.update_invitation_status(invite_id, chat_id, "accepted")

                try:
                    self.bot.delete_message(chat_id, call.message.message_id)
                except:
                    pass

                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "✅ Ты заселился!")

                owner = self.db.get_user(invite["from_user_id"], chat_id)

                self.bot.send_message(
                    chat_id,
                    f"👥 {self.get_user_mention(user)} принял приглашение и заселился в комнату №{cell['cell_number']} к {self.get_user_mention(owner)}!",
                    parse_mode='HTML'
                )

                self._send_updated_cell_info_to_all(cell, chat_id)

                updated_user = self.db.get_user(user["user_id"], chat_id)
                self.show_cell_info(call, updated_user)
            else:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка заселения!")

        except Exception as e:
            logger.error(f"Ошибка accept_invitation: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при принятии приглашения")

    def reject_invitation(self, call, user, chat_id, invite_id):
        """Отклонить приглашение"""
        try:
            invite = self.db.get_chat_invitation(invite_id, chat_id)
            if not invite:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Приглашение не найдено!")
                return

            self.db.update_invitation_status(invite_id, chat_id, "rejected")

            try:
                self.bot.edit_message_text(
                    f"❌ {self.get_user_mention(user)} отклонил приглашение.",
                    chat_id,
                    call.message.message_id,
                    parse_mode='HTML'
                )
            except:
                pass

            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Отклонено")

        except Exception as e:
            logger.error(f"Ошибка reject_invitation: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при отклонении")

    # ---------- ЗАПРОСЫ НА ЗАСЕЛЕНИЕ ----------
    def show_available_cells(self, call, user):
        """Показать доступные комнаты"""
        chat_id = call.message.chat.id
        cells = self.db.get_available_cells(chat_id)

        if not cells:
            self.bot.answer_callback_query(call.id, "❌ Нет доступных комнат!")
            return

        msg = create_beautiful_message(
            "🏠 ДОСТУПНЫЕ КОМНАТЫ",
            "Выбери комнату для отправки запроса:",
            f"📊 Найдено: {len(cells)} комнат"
        )

        ikb = types.InlineKeyboardMarkup(row_width=1)
        for cell in cells[:10]:
            free = 2 - (1 if cell['user1_id'] else 0) - (1 if cell['user2_id'] else 0)
            btn_text = f"№{cell['cell_number']} – {cell['owner_name']} – свободно {free} мест"
            ikb.add(types.InlineKeyboardButton(
                btn_text[:40],
                callback_data=f"join_request_{cell['cell_id']}"
            ))

        ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="cell_info"))
        self.bot.send_message(chat_id, msg, reply_markup=ikb)
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def send_join_request(self, call, user, chat_id, cell_id):
        """Отправить запрос на заселение"""
        try:
            cell = self.db.execute(
                "SELECT * FROM cells WHERE cell_id=? AND chat_id=?",
                (cell_id, chat_id),
                fetch_one=True
            )
            if not cell:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Комната не найдена!")
                return

            if cell['user1_id'] and cell['user2_id']:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Нет свободных мест!")
                return

            owner = self.db.get_user(cell['leader_id'], chat_id)
            if not owner:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Владелец не найден!")
                return

            invite_id = self.db.create_join_request(
                chat_id=chat_id,
                from_user_id=user["user_id"],
                from_user_name=user["name"],
                target_cell_id=cell_id,
                target_owner_id=cell['leader_id'],
                cell_number=cell['cell_number']
            )

            msg = create_beautiful_message(
                "🚪 ЗАПРОС НА ЗАСЕЛЕНИЕ",
                f"{self.get_user_mention(user)} хочет заселиться в комнату №{cell['cell_number']}!\n\n"
                f"🏷 Ранг: {rank_name(user['rank'])}\n"
                f"💰 Сигарет: {user['cigarettes']}🚬\n"
                f"👑 Авторитет: {user.get('authority', 0)}",
                f"⏰ Запрос действует 5 минут"
            )

            ikb = types.InlineKeyboardMarkup()
            ikb.add(
                types.InlineKeyboardButton("✅ Принять", callback_data=f"accept_join_{invite_id}"),
                types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_join_{invite_id}")
            )

            self.bot.send_message(chat_id, msg, reply_markup=ikb, parse_mode='HTML')
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Запрос отправлен!")

            try:
                self.bot.delete_message(call.message.chat.id, call.message.message_id)
            except:
                pass

        except Exception as e:
            logger.error(f"Ошибка send_join_request: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при отправке запроса")

    def accept_join_request(self, call, user, chat_id, invite_id):
        """Принять запрос на заселение"""
        try:
            invite = self.db.get_chat_invitation(invite_id, chat_id)
            if not invite:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Запрос не найден!")
                return
            if invite['type'] != 'join_request' or invite['target_user_id'] != user["user_id"]:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Это не твой запрос!")
                return
            if time.time() > invite['expires']:
                self.db.update_invitation_status(invite_id, chat_id, 'expired')
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Запрос истёк!")
                return

            cell = self.db.execute(
                "SELECT * FROM cells WHERE cell_id=? AND chat_id=?",
                (invite['cell_id'], chat_id),
                fetch_one=True
            )
            if not cell:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Комната не найдена!")
                return
            if cell['user1_id'] and cell['user2_id']:
                self.db.update_invitation_status(invite_id, chat_id, 'no_space')
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Нет мест!")
                return

            success = self.db.add_to_cell(cell['cell_id'], invite['from_user_id'], chat_id)
            if success:
                self.db.update_invitation_status(invite_id, chat_id, 'accepted')

                try:
                    self.bot.delete_message(chat_id, call.message.message_id)
                except:
                    pass

                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "✅ Запрос принят!")

                new_user = self.db.get_user(invite['from_user_id'], chat_id)

                self.bot.send_message(
                    chat_id,
                    f"👥 {self.get_user_mention(new_user)} заселился в комнату №{cell['cell_number']} к {self.get_user_mention(user)}!",
                    parse_mode='HTML'
                )

                self._send_updated_cell_info_to_all(cell, chat_id)

                updated_owner = self.db.get_user(user["user_id"], chat_id)
                self.show_cell_info(call, updated_owner)
            else:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка заселения!")

        except Exception as e:
            logger.error(f"Ошибка accept_join_request: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при принятии запроса")

    def reject_join_request(self, call, user, chat_id, invite_id):
        """Отклонить запрос на заселение"""
        try:
            invite = self.db.get_chat_invitation(invite_id, chat_id)
            if not invite:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Запрос не найден!")
                return

            self.db.update_invitation_status(invite_id, chat_id, 'rejected')

            try:
                self.bot.edit_message_text(
                    f"❌ {self.get_user_mention(user)} отклонил запрос.",
                    chat_id,
                    call.message.message_id,
                    parse_mode='HTML'
                )
            except:
                pass

            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Отклонено")

        except Exception as e:
            logger.error(f"Ошибка reject_join_request: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ошибка при отклонении")

    # ---------- ВЗАИМОДЕЙСТВИЯ ----------
    def bully_mate(self, call, user, chat_id):
        """Петушить сокамерника"""
        mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if not mates:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Нет сокамерника!")
            return

        mate_id = mates[0]
        mate = self.db.get_user(mate_id, chat_id)
        if not mate:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Сокамерник не найден!")
            return

        if user["rank"] < CELL_BULLY_MIN_RANK:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Нужен ранг {rank_name(CELL_BULLY_MIN_RANK)}!")
            return

        has_knife = self.has_item(user["user_id"], chat_id, "knife")
        if CELL_BULLY_REQUIRES_KNIFE and not has_knife:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ У тебя нет ножа! Купи в магазине.")
            return

        ok, remaining = self.db.check_cooldown(user["user_id"], chat_id, "bully", 3600)
        if not ok:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"⏳ КД: {format_time(remaining)}")
            return

        success = random.randint(1, 100) <= 70
        cell = None
        stolen = 0
        damage = 0

        try:
            cell = self.db.get_cell(user["user_id"], chat_id)
            
            with self.db.transaction() as conn:
                if success:
                    stolen = min(mate["cigarettes"], random.randint(20, 50))
                    
                    self.db.update_user(
                        mate_id, chat_id, conn=conn,
                        mute_until=now() + CELL_BULLY_MUTE_TIME,
                        authority=max(0, mate.get("authority", 0) - 20),
                        cigarettes=max(0, mate["cigarettes"] - stolen)
                    )
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        authority=user.get("authority", 0) + 10,
                        cigarettes=user["cigarettes"] + stolen
                    )
                else:
                    damage = random.randint(10, 30)
                    
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=max(0, user["cigarettes"] - damage),
                        authority=max(0, user.get("authority", 0) - 5)
                    )

                self.db.set_cooldown(user["user_id"], chat_id, "bully", int(time.time()), conn)

            if self.quest_system:
                if success:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", stolen)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", 10)
                else:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", -damage)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", -5)

            self._send_updated_cell_info_to_all(cell, chat_id)
            
            if success:
                self.bot.send_message(
                    chat_id,
                    f"🔪 {self.get_user_mention(user)} опустил {self.get_user_mention(mate)}! Теперь он петух! 🐔\n"
                    f"💰 {self.get_user_mention(user)} забрал {stolen}🚬\n"
                    f"👑 +10 авторитета",
                    parse_mode='HTML'
                )
            else:
                self.bot.send_message(
                    chat_id,
                    f"🔪 {self.get_user_mention(mate)} дал отпор {self.get_user_mention(user)} и отобрал {damage}🚬!\n"
                    f"👑 -5 авторитета",
                    parse_mode='HTML'
                )
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Действие выполнено")

        except Exception as e:
            logger.error(f"Ошибка в bully_mate: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    def play_cards(self, call, user, chat_id):
        """Сыграть в карты с сокамерником"""
        mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if not mates:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Нет сокамерника!")
            return

        mate_id = mates[0]
        mate = self.db.get_user(mate_id, chat_id)
        if not mate:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Сокамерник не найден!")
            return

        has_cards = self.has_item(user["user_id"], chat_id, "cards")
        if not has_cards:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ У тебя нет карт! Купи в магазине.")
            return

        ok, remaining = self.db.check_cooldown(user["user_id"], chat_id, "cards", 1800)
        if not ok:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"⏳ КД: {format_time(remaining)}")
            return

        bet = min(user["cigarettes"], mate["cigarettes"], 50)
        if bet < 10:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Недостаточно средств для игры (мин. 10🚬)")
            return

        win = random.choice([True, False])
        cell = None

        try:
            cell = self.db.get_cell(user["user_id"], chat_id)
            
            with self.db.transaction() as conn:
                if win:
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=user["cigarettes"] + bet,
                        authority=user.get("authority", 0) + 5
                    )
                    self.db.update_user(
                        mate_id, chat_id, conn=conn,
                        cigarettes=max(0, mate["cigarettes"] - bet),
                        authority=max(0, mate.get("authority", 0) - 3)
                    )
                else:
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=max(0, user["cigarettes"] - bet),
                        authority=max(0, user.get("authority", 0) - 3)
                    )
                    self.db.update_user(
                        mate_id, chat_id, conn=conn,
                        cigarettes=mate["cigarettes"] + bet,
                        authority=mate.get("authority", 0) + 5
                    )

                self.db.set_cooldown(user["user_id"], chat_id, "cards", int(time.time()), conn)

            if self.quest_system:
                self.quest_system.update_daily_progress(user["user_id"], chat_id, "cards_played", 1)
                if win:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cards_won", 1)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", bet)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", 5)
                else:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", -bet)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", -3)

            self._send_updated_cell_info_to_all(cell, chat_id)
            
            if win:
                self.bot.send_message(
                    chat_id,
                    f"🎴 {self.get_user_mention(user)} выиграл {bet}🚬 у {self.get_user_mention(mate)} в карты!\n"
                    f"👑 +5 авторитета",
                    parse_mode='HTML'
                )
            else:
                self.bot.send_message(
                    chat_id,
                    f"🎴 {self.get_user_mention(mate)} выиграл {bet}🚬 у {self.get_user_mention(user)} в карты!\n"
                    f"👑 +5 авторитета",
                    parse_mode='HTML'
                )
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "🎴 Игра завершена")

        except Exception as e:
            logger.error(f"Ошибка в play_cards: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    def drink_chifir(self, call, user, chat_id):
        """Выпить чифир с сокамерником"""
        mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if not mates:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Нет сокамерника!")
            return

        mate_id = mates[0]
        mate = self.db.get_user(mate_id, chat_id)
        if not mate:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Сокамерник не найден!")
            return

        has_lighter = self.has_item(user["user_id"], chat_id, "lighter")
        if not has_lighter:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ У тебя нет зажигалки! Купи в магазине.")
            return

        ok, remaining = self.db.check_cooldown(user["user_id"], chat_id, "chifir", 3600)
        if not ok:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"⏳ КД: {format_time(remaining)}")
            return

        heal = 15
        cell = None

        try:
            cell = self.db.get_cell(user["user_id"], chat_id)
            
            with self.db.transaction() as conn:
                new_user_health = min(MAX_HEALTH, user["health"] + heal)
                new_mate_health = min(MAX_HEALTH, mate["health"] + heal)

                self.db.update_user(
                    user["user_id"], chat_id, conn=conn,
                    health=new_user_health,
                    authority=user.get("authority", 0) + 3
                )
                self.db.update_user(
                    mate_id, chat_id, conn=conn,
                    health=new_mate_health,
                    authority=mate.get("authority", 0) + 3
                )

                self.db.set_cooldown(user["user_id"], chat_id, "chifir", int(time.time()), conn)

            if self.quest_system:
                self.quest_system.update_daily_progress(user["user_id"], chat_id, "chifir_drunk", 1)
                self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", 3)

            self.bot.send_message(
                chat_id,
                f"🍵 {self.get_user_mention(user)} и {self.get_user_mention(mate)} выпили чифир!\n"
                f"❤️ +{heal} здоровья обоим\n"
                f"👑 +3 авторитета",
                parse_mode='HTML'
            )
            
            self._send_updated_cell_info_to_all(cell, chat_id)
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "🍵 Чифир готов!")

        except Exception as e:
            logger.error(f"Ошибка в drink_chifir: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- ДРАКА С МИНИ-ИГРАМИ ----------
    def cell_fight(self, call, user, chat_id):
        """Подраться с сокамерником с возможностью мини-игры для повышения шансов"""
        mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if not mates:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Нет сокамерника!")
            return

        mate_id = mates[0]
        mate = self.db.get_user(mate_id, chat_id)
        if not mate:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Сокамерник не найден!")
            return

        if user["health"] < CELL_FIGHT_MIN_HEALTH:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Нужно мин. {CELL_FIGHT_MIN_HEALTH}❤️ (у тебя {user['health']}❤️)")
            return

        if mate["health"] < CELL_FIGHT_MIN_HEALTH:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ У {mate['name']} мало здоровья ({mate['health']}❤️)")
            return

        ok, remaining = self.db.check_cooldown(user["user_id"], chat_id, "fight", CELL_FIGHT_COOLDOWN)
        if not ok:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"⏳ КД: {format_time(remaining)}")
            return

        # Определяем базовый шанс на основе авторитета
        user_auth = user.get("authority", 0)
        mate_auth = mate.get("authority", 0)
        
        if user_auth > mate_auth:
            base_chance = 60
        elif user_auth < mate_auth:
            base_chance = 40
        else:
            base_chance = 50
            
        has_knife = self.has_item(user["user_id"], chat_id, "knife")
        if has_knife:
            base_chance += 15
            
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton("🎮 Сыграть в игру (+15% к шансу)", callback_data=f"fight_game_{mate_id}"),
            types.InlineKeyboardButton("⚔️ Пропустить", callback_data=f"fight_skip_{mate_id}")
        )
        
        self.bot.send_message(
            chat_id,
            f"🥊 ДРАКА С {mate['name']}\n\n"
            f"📊 Твой базовый шанс: {base_chance}%\n"
            f"{'🔪 Бонус за нож: +15%' if has_knife else ''}\n\n"
            f"Ты можешь сыграть в мини-игру, чтобы увеличить шанс на победу!\n"
            f"• Успех: +15% к шансу\n"
            f"• Провал: -8% к шансу",
            reply_markup=markup
        )
        
        # Сохраняем данные в собственном хранилище, а не через base_handlers
        self.fight_games[user["user_id"]] = {
            "action": "fight",
            "mate_id": mate_id,
            "base_chance": base_chance,
            "step": "choice"
        }
        
        if not (hasattr(call, 'is_fake') and call.is_fake):
            self.bot.answer_callback_query(call.id)

    def fight_game(self, call, user, mate_id):
        """Запуск случайной мини-игры для повышения шансов"""
        chat_id = call.message.chat.id
        
        game_data = self.fight_games.get(user["user_id"])
        if not game_data or game_data.get("action") != "fight" or game_data.get("mate_id") != mate_id:
            self.bot.answer_callback_query(call.id, "❌ Данные игры устарели")
            return
            
        base_chance = game_data.get("base_chance", 50)
        
        game_type = random.choice(["speed", "find", "reaction"])
        
        if game_type == "speed":
            self._start_speed_game(call, user, mate_id, base_chance)
        elif game_type == "find":
            self._start_find_game(call, user, mate_id, base_chance)
        else:
            self._start_reaction_game(call, user, mate_id, base_chance)

    def _start_speed_game(self, call, user, mate_id, base_chance):
        """Игра на скорость: нажать кнопку за 3 секунды"""
        chat_id = call.message.chat.id
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("⚡ НАЖМИ МЕНЯ ⚡", callback_data=f"fight_speed_click_{mate_id}"))
        
        self.bot.edit_message_text(
            f"⚡ ИГРА НА СКОРОСТЬ\n\n"
            f"У тебя есть 3 секунды, чтобы нажать на кнопку!\n\n"
            f"• Успеешь: +15% к шансу\n"
            f"• Не успеешь: -8% к шансу",
            chat_id,
            call.message.message_id,
            reply_markup=markup
        )
        
        self.fight_games[user["user_id"]].update({
            "step": "speed_game",
            "start_time": time.time(),
            "game_type": "speed"
        })

    def _start_find_game(self, call, user, mate_id, base_chance):
        """Игра на поиск: найти треугольник среди фигур"""
        chat_id = call.message.chat.id
        
        symbols = ["▲", "■", "●", "◆", "★", "♦", "♣", "♥"]
        random.shuffle(symbols)
        display_symbols = symbols[:4]
        
        if "▲" not in display_symbols:
            display_symbols[0] = "▲"
            random.shuffle(display_symbols)
        
        markup = types.InlineKeyboardMarkup(row_width=2)
        buttons = []
        for i, symbol in enumerate(display_symbols):
            buttons.append(
                types.InlineKeyboardButton(
                    symbol, 
                    callback_data=f"fight_find_choice_{i}_{mate_id}"
                )
            )
        markup.add(*buttons)
        
        self.bot.edit_message_text(
            f"🔍 НАЙДИ ТРЕУГОЛЬНИК\n\n"
            f"Нажми на кнопку с треугольником (▲)\n\n"
            f"• Угадаешь: +15% к шансу\n"
            f"• Ошибешься: -8% к шансу",
            chat_id,
            call.message.message_id,
            reply_markup=markup
        )
        
        self.fight_games[user["user_id"]].update({
            "step": "find_game",
            "correct_index": display_symbols.index("▲"),
            "game_type": "find"
        })

    def _start_reaction_game(self, call, user, mate_id, base_chance):
        """Игра на реакцию: нажать СТОП в нужный момент"""
        chat_id = call.message.chat.id
        
        target_time = random.randint(2, 5)
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("⏹️ СТОП", callback_data=f"fight_reaction_stop_{mate_id}"))
        
        self.bot.edit_message_text(
            f"⏱️ ИГРА НА РЕАКЦИЮ\n\n"
            f"Нажми СТОП через {target_time} секунды(у)!\n"
            f"Сейчас пойдёт отсчёт...\n\n"
            f"• Нажмёшь вовремя: +15% к шансу\n"
            f"• Ошибёшься: -8% к шансу",
            chat_id,
            call.message.message_id,
            reply_markup=markup
        )
        
        self.fight_games[user["user_id"]].update({
            "step": "reaction_game",
            "target_time": target_time,
            "start_time": time.time(),
            "game_type": "reaction"
        })

    def fight_speed_click(self, call, user, mate_id):
        """Обработка клика в игре на скорость"""
        chat_id = call.message.chat.id
        
        game_data = self.fight_games.get(user["user_id"])
        if not game_data or game_data.get("mate_id") != mate_id:
            self.bot.answer_callback_query(call.id, "❌ Данные игры устарели")
            return
            
        start_time = game_data.get("start_time", 0)
        base_chance = game_data.get("base_chance", 50)
        elapsed = time.time() - start_time
        
        if elapsed <= 3.0:
            final_chance = base_chance + 15
            result_text = f"✅ Отлично! Ты успел за {elapsed:.1f} секунд! Шанс увеличен!"
            game_result = "success"
        else:
            final_chance = base_chance - 8
            result_text = f"❌ Не успел! Прошло {elapsed:.1f} секунд. Шанс уменьшен."
            game_result = "fail"
        
        final_chance = max(10, min(90, final_chance))
        
        try:
            self.bot.delete_message(chat_id, call.message.message_id)
        except:
            pass
            
        self.bot.send_message(chat_id, result_text)
        
        self._execute_fight(call, user, mate_id, final_chance, game_result)

    def fight_find_choice(self, call, user, choice_index, mate_id):
        """Обработка выбора в игре на поиск"""
        chat_id = call.message.chat.id
        
        game_data = self.fight_games.get(user["user_id"])
        if not game_data or game_data.get("mate_id") != mate_id:
            self.bot.answer_callback_query(call.id, "❌ Данные игры устарели")
            return
            
        correct_index = game_data.get("correct_index")
        base_chance = game_data.get("base_chance", 50)
        
        if choice_index == correct_index:
            final_chance = base_chance + 15
            result_text = "✅ Правильно! Это треугольник! Шанс увеличен!"
            game_result = "success"
        else:
            final_chance = base_chance - 8
            result_text = "❌ Неправильно! Это не треугольник. Шанс уменьшен."
            game_result = "fail"
        
        final_chance = max(10, min(90, final_chance))
        
        try:
            self.bot.delete_message(chat_id, call.message.message_id)
        except:
            pass
            
        self.bot.send_message(chat_id, result_text)
        
        self._execute_fight(call, user, mate_id, final_chance, game_result)

    def fight_reaction_stop(self, call, user, mate_id):
        """Обработка нажатия СТОП в игре на реакцию"""
        chat_id = call.message.chat.id
        
        game_data = self.fight_games.get(user["user_id"])
        if not game_data or game_data.get("mate_id") != mate_id:
            self.bot.answer_callback_query(call.id, "❌ Данные игры устарели")
            return
            
        target_time = game_data.get("target_time", 3)
        start_time = game_data.get("start_time", 0)
        base_chance = game_data.get("base_chance", 50)
        elapsed = time.time() - start_time
        
        if abs(elapsed - target_time) <= 0.5:
            final_chance = base_chance + 15
            result_text = f"✅ Идеально! Ты нажал через {elapsed:.1f} секунд (нужно было {target_time})! Шанс увеличен!"
            game_result = "success"
        else:
            final_chance = base_chance - 8
            result_text = f"❌ Промах! Ты нажал через {elapsed:.1f} секунд (нужно было {target_time}). Шанс уменьшен."
            game_result = "fail"
        
        final_chance = max(10, min(90, final_chance))
        
        try:
            self.bot.delete_message(chat_id, call.message.message_id)
        except:
            pass
            
        self.bot.send_message(chat_id, result_text)
        
        self._execute_fight(call, user, mate_id, final_chance, game_result)

    def fight_skip(self, call, user, mate_id):
        """Пропустить мини-игру и сразу начать драку"""
        chat_id = call.message.chat.id
        
        game_data = self.fight_games.get(user["user_id"])
        if not game_data or game_data.get("mate_id") != mate_id:
            self.bot.answer_callback_query(call.id, "❌ Данные игры устарели")
            return
            
        base_chance = game_data.get("base_chance", 50)
        
        try:
            self.bot.delete_message(chat_id, call.message.message_id)
        except:
            pass
            
        self._execute_fight(call, user, mate_id, base_chance, "skip")

    def _execute_fight(self, call, user, mate_id, final_chance, game_result):
        """Выполнение драки с финальным шансом"""
        chat_id = call.message.chat.id
        
        mate = self.db.get_user(mate_id, chat_id)
        if not mate:
            self.bot.send_message(chat_id, "❌ Сокамерник не найден!")
            return
            
        game_text = {
            "success": "🎮 Бонус от игры: +15%",
            "fail": "🎮 Штраф от игры: -8%",
            "skip": "⚔️ Без игры"
        }.get(game_result, "")
            
        win = random.randint(1, 100) <= final_chance
        
        cell = None
        reward = 0
        loss = 0
        authority_stolen = 0
        
        try:
            cell = self.db.get_cell(user["user_id"], chat_id)
            
            with self.db.transaction() as conn:
                if win:
                    reward = random.randint(10, 30)
                    authority_stolen = int(mate.get("authority", 0) * 0.2)
                    
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=user["cigarettes"] + reward,
                        health=apply_health_effect(user, -15),
                        kills=user.get("kills",0)+1,
                        authority=user.get("authority",0) + authority_stolen
                    )
                    self.db.update_user(
                        mate_id, chat_id, conn=conn,
                        cigarettes=max(0, mate["cigarettes"] - reward),
                        health=apply_health_effect(mate, -25),
                        deaths=mate.get("deaths",0)+1,
                        authority=max(0, mate.get("authority",0) - authority_stolen)
                    )
                else:
                    loss = random.randint(5, 20)
                    authority_stolen = int(user.get("authority", 0) * 0.2)
                    
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=max(0, user["cigarettes"] - loss),
                        health=apply_health_effect(user, -25),
                        deaths=user.get("deaths",0)+1,
                        authority=max(0, user.get("authority",0) - authority_stolen)
                    )
                    self.db.update_user(
                        mate_id, chat_id, conn=conn,
                        cigarettes=mate["cigarettes"] + loss,
                        health=apply_health_effect(mate, -15),
                        kills=mate.get("kills",0)+1,
                        authority=mate.get("authority",0) + authority_stolen
                    )

                self.db.set_cooldown(user["user_id"], chat_id, "fight", int(time.time()), conn)

            if self.quest_system:
                if win:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "fight_win", 1)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", reward)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", authority_stolen)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "health_lost", 15)
                else:
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "cigarettes_earned", -loss)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "authority_gained", -authority_stolen)
                    self.quest_system.update_daily_progress(user["user_id"], chat_id, "health_lost", 25)

            self._send_updated_cell_info_to_all(cell, chat_id)
            
            result_lines = []
            if win:
                result_lines.append(f"🥊 {self.get_user_mention(user)} избил {self.get_user_mention(mate)}!")
                result_lines.append(f"💰 Забрал {reward}🚬")
                result_lines.append(f"👑 Забрал {authority_stolen} авторитета (20%)")
            else:
                result_lines.append(f"🥊 {self.get_user_mention(mate)} избил {self.get_user_mention(user)}!")
                result_lines.append(f"💰 Забрал {loss}🚬")
                result_lines.append(f"👑 Забрал {authority_stolen} авторитета (20%)")
            
            if game_text:
                result_lines.append(game_text)
            
            result_lines.append(f"🎯 Итоговый шанс: {final_chance}%")
            
            self.bot.send_message(
                chat_id,
                "\n".join(result_lines),
                parse_mode='HTML'
            )
            
            # Очищаем данные игры
            if user["user_id"] in self.fight_games:
                del self.fight_games[user["user_id"]]
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "🥊 Драка завершена")

        except Exception as e:
            logger.error(f"Ошибка в _execute_fight: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    def kick_mate(self, call, user, chat_id):
        """Выселить сокамерника"""
        cell = self.db.get_cell(user["user_id"], chat_id)
        if not cell or cell['leader_id'] != user["user_id"]:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Ты не глава комнаты!")
            return

        mates = self.db.get_cell_mates(user["user_id"], chat_id)
        if not mates:
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Нет сокамерника!")
            return

        mate_id = mates[0]
        mate = self.db.get_user(mate_id, chat_id)

        try:
            self.db.leave_cell(mate_id, chat_id)

            self.bot.send_message(
                chat_id,
                f"👢 {self.get_user_mention(user)} выселил {self.get_user_mention(mate)} из комнаты №{cell['cell_number']}!",
                parse_mode='HTML'
            )
            
            self._send_updated_cell_info(user["user_id"], chat_id)
            
            try:
                self.bot.send_message(mate_id, f"👢 Тебя выселили из комнаты №{cell['cell_number']}!")
            except:
                pass
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Выселено")

        except Exception as e:
            logger.error(f"Ошибка в kick_mate: {e}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, f"❌ Ошибка: {str(e)[:30]}")

    # ---------- УНИВЕРСАЛЬНЫЙ ОБРАБОТЧИК ----------
    def handle_cell_action(self, call, user, action):
        """Обработка всех действий с камерой"""
        chat_id = call.message.chat.id
        logger.info(f"Обработка действия с камерой: {action}")

        if action == "cell_occupy":
            self.occupy_cell(call, user)
        elif action == "cell_leave":
            self.leave_cell(call, user)
        elif action == "cell_invite_menu":
            self.show_invite_menu(call, user)
        elif action == "cell_join_menu":
            self.show_available_cells(call, user)
        elif action == "cell_kick":
            self.kick_mate(call, user, chat_id)
        elif action == "cell_bully":
            self.bully_mate(call, user, chat_id)
        elif action == "cell_fight":
            self.cell_fight(call, user, chat_id)
        elif action == "cell_cards":
            self.play_cards(call, user, chat_id)
        elif action == "cell_chifir":
            self.drink_chifir(call, user, chat_id)
        elif action.startswith("invite_player_"):
            target_id = int(action.split("_")[2])
            self.send_invitation(call, user, chat_id, target_id)
        elif action.startswith("accept_invite_"):
            invite_id = int(action.split("_")[2])
            self.accept_invitation(call, user, chat_id, invite_id)
        elif action.startswith("reject_invite_"):
            invite_id = int(action.split("_")[2])
            self.reject_invitation(call, user, chat_id, invite_id)
        elif action.startswith("join_request_"):
            cell_id = int(action.split("_")[2])
            self.send_join_request(call, user, chat_id, cell_id)
        elif action.startswith("accept_join_"):
            invite_id = int(action.split("_")[2])
            self.accept_join_request(call, user, chat_id, invite_id)
        elif action.startswith("reject_join_"):
            invite_id = int(action.split("_")[2])
            self.reject_join_request(call, user, chat_id, invite_id)
        elif action.startswith("fight_game_"):
            mate_id = int(action.split("_")[2])
            self.fight_game(call, user, mate_id)
        elif action.startswith("fight_speed_click_"):
            mate_id = int(action.split("_")[3])
            self.fight_speed_click(call, user, mate_id)
        elif action.startswith("fight_find_choice_"):
            parts = action.split("_")
            choice_index = int(parts[3])
            mate_id = int(parts[4])
            self.fight_find_choice(call, user, choice_index, mate_id)
        elif action.startswith("fight_reaction_stop_"):
            mate_id = int(action.split("_")[3])
            self.fight_reaction_stop(call, user, mate_id)
        elif action.startswith("fight_skip_"):
            mate_id = int(action.split("_")[2])
            self.fight_skip(call, user, mate_id)
        else:
            logger.warning(f"Неизвестное действие: {action}")
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Неизвестное действие")
