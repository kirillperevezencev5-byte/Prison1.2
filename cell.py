from telebot import types
from config import *
from utils import *
from keyboards import main_ikb

class CellHandlers:
    """Обработчики для комнат (камер)"""
    
    def __init__(self, bot, db, cell_system, health_system, buff_system):
        self.bot = bot
        self.db = db
        self.cell_system = cell_system
        self.health_system = health_system
        self.buff_system = buff_system
        self.base_handlers = None
        self.chat_id = None

    # ---------- ОСНОВНАЯ ИНФОРМАЦИЯ ----------
    def show_cell_info(self, call, user):
        """Показать информацию о комнате"""
        self.chat_id = call.message.chat.id
        self.cell_system.show_cell_info(call, user)

    # ---------- ЗАНЯТЬ КОМНАТУ ----------
    def handle_occupy_cell(self, call, user):
        """Занять свободную комнату"""
        self.chat_id = call.message.chat.id
        self.cell_system.occupy_cell(call, user)

    # ---------- ПОКИНУТЬ КОМНАТУ ----------
    def handle_leave_cell(self, call, user):
        """Выйти из комнаты"""
        self.chat_id = call.message.chat.id
        self.cell_system.leave_cell(call, user)

    # ---------- ПРИГЛАШЕНИЯ ----------
    def handle_cell_invite_menu(self, call, user):
        """Показать список доступных для приглашения игроков"""
        self.chat_id = call.message.chat.id
        self.cell_system.show_invite_menu(call, user)

    def handle_send_invitation(self, call, user, target_id):
        """Отправить приглашение конкретному игроку"""
        self.chat_id = call.message.chat.id
        self.cell_system.send_invitation(call, user, self.chat_id, target_id)

    def handle_accept_invitation(self, call, user, invite_id):
        """Принять приглашение"""
        self.chat_id = call.message.chat.id
        self.cell_system.accept_invitation(call, user, self.chat_id, invite_id)

    def handle_reject_invitation(self, call, user, invite_id):
        """Отклонить приглашение"""
        self.chat_id = call.message.chat.id
        self.cell_system.reject_invitation(call, user, self.chat_id, invite_id)

    # ---------- ЗАПРОСЫ НА ЗАСЕЛЕНИЕ ----------
    def show_available_cells(self, call, user):
        """Показать доступные комнаты"""
        self.chat_id = call.message.chat.id
        self.cell_system.show_available_cells(call, user)

    def handle_join_request(self, call, user, cell_id):
        """Отправить запрос на заселение"""
        self.chat_id = call.message.chat.id
        self.cell_system.send_join_request(call, user, self.chat_id, cell_id)

    def handle_accept_join(self, call, user, invite_id):
        """Принять запрос на заселение"""
        self.chat_id = call.message.chat.id
        self.cell_system.accept_join_request(call, user, self.chat_id, invite_id)

    def handle_reject_join(self, call, user, invite_id):
        """Отклонить запрос на заселение"""
        self.chat_id = call.message.chat.id
        self.cell_system.reject_join_request(call, user, self.chat_id, invite_id)

    # ---------- ВЗАИМОДЕЙСТВИЯ ----------
    def handle_bully(self, call, user):
        """Петушить сокамерника"""
        self.chat_id = call.message.chat.id
        self.cell_system.bully_mate(call, user, self.chat_id)

    def handle_fight(self, call, user):
        """Подраться с сокамерником"""
        self.chat_id = call.message.chat.id
        self.cell_system.cell_fight(call, user, self.chat_id)

    def handle_cards(self, call, user):
        """Сыграть в карты"""
        self.chat_id = call.message.chat.id
        self.cell_system.play_cards(call, user, self.chat_id)

    def handle_chifir(self, call, user):
        """Выпить чифир"""
        self.chat_id = call.message.chat.id
        self.cell_system.drink_chifir(call, user, self.chat_id)

    def handle_kick_mate(self, call, user, mate_id):
        """Выселить сокамерника"""
        self.chat_id = call.message.chat.id
        self.cell_system.kick_mate(call, user, self.chat_id)

    # ---------- МИНИ-ИГРЫ ДЛЯ ДРАКИ ----------
    def handle_fight_game(self, call, user, mate_id):
        """Запустить мини-игру для драки"""
        self.chat_id = call.message.chat.id
        self.cell_system.fight_game(call, user, mate_id)

    def handle_fight_skip(self, call, user, mate_id):
        """Пропустить мини-игру и сразу начать драку"""
        self.chat_id = call.message.chat.id
        self.cell_system.fight_skip(call, user, mate_id)

    def handle_fight_speed_click(self, call, user, mate_id):
        """Обработка клика в игре на скорость"""
        self.chat_id = call.message.chat.id
        self.cell_system.fight_speed_click(call, user, mate_id)

    def handle_fight_find_choice(self, call, user, choice_index, mate_id):
        """Обработка выбора в игре на поиск"""
        self.chat_id = call.message.chat.id
        self.cell_system.fight_find_choice(call, user, choice_index, mate_id)

    def handle_fight_reaction_stop(self, call, user, mate_id):
        """Обработка нажатия СТОП в игре на реакцию"""
        self.chat_id = call.message.chat.id
        self.cell_system.fight_reaction_stop(call, user, mate_id)

    # ---------- УНИВЕРСАЛЬНЫЙ ОБРАБОТЧИК ----------
    def handle_cell_action(self, call, user, action):
        """Обработка всех действий с камерой"""
        self.chat_id = call.message.chat.id
        
        print(f"🔍 Cell action: {action}")
        
        if action == "cell_occupy":
            self.handle_occupy_cell(call, user)
        elif action == "cell_leave":
            self.handle_leave_cell(call, user)
        elif action == "cell_invite_menu":
            self.handle_cell_invite_menu(call, user)
        elif action == "cell_join_menu":
            self.show_available_cells(call, user)
        elif action == "cell_kick":
            self.handle_kick_mate(call, user, 0)
        elif action == "cell_bully":
            self.handle_bully(call, user)
        elif action == "cell_fight":
            self.handle_fight(call, user)
        elif action == "cell_cards":
            self.handle_cards(call, user)
        elif action == "cell_chifir":
            self.handle_chifir(call, user)
        elif action.startswith("invite_player_"):
            target_id = int(action.split("_")[2])
            self.handle_send_invitation(call, user, target_id)
        elif action.startswith("accept_invite_"):
            invite_id = int(action.split("_")[2])
            self.handle_accept_invitation(call, user, invite_id)
        elif action.startswith("reject_invite_"):
            invite_id = int(action.split("_")[2])
            self.handle_reject_invitation(call, user, invite_id)
        elif action.startswith("join_request_"):
            cell_id = int(action.split("_")[2])
            self.handle_join_request(call, user, cell_id)
        elif action.startswith("accept_join_"):
            invite_id = int(action.split("_")[2])
            self.handle_accept_join(call, user, invite_id)
        elif action.startswith("reject_join_"):
            invite_id = int(action.split("_")[2])
            self.handle_reject_join(call, user, invite_id)
        # Новые обработчики для мини-игр в драке
        elif action.startswith("fight_game_"):
            mate_id = int(action.split("_")[2])
            self.handle_fight_game(call, user, mate_id)
        elif action.startswith("fight_skip_"):
            mate_id = int(action.split("_")[2])
            self.handle_fight_skip(call, user, mate_id)
        elif action.startswith("fight_speed_click_"):
            mate_id = int(action.split("_")[3])
            self.handle_fight_speed_click(call, user, mate_id)
        elif action.startswith("fight_find_choice_"):
            parts = action.split("_")
            choice_index = int(parts[3])
            mate_id = int(parts[4])
            self.handle_fight_find_choice(call, user, choice_index, mate_id)
        elif action.startswith("fight_reaction_stop_"):
            mate_id = int(action.split("_")[3])
            self.handle_fight_reaction_stop(call, user, mate_id)
        else:
            print(f"❌ Неизвестное действие: {action}")
            self.bot.answer_callback_query(call.id, "❌ Неизвестное действие")
