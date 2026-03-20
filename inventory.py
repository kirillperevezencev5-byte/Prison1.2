from telebot import types
from config import *
from utils import *
from keyboards import main_ikb

class InventoryHandlers:
    """Обработчики для инвентаря и магазина"""

    def __init__(self, bot, inventory_system):
        self.bot = bot
        self.inventory_system = inventory_system
        self.economy_manager = None  # будет установлен из main
        self.base_handlers = None
        self.chat_id = None

    def show_inventory(self, call, user):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            self.bot.send_message(call.message.chat.id, "❌ Система инвентаря не инициализирована!")
            return
        self.inventory_system.show_inventory(call, user, self.chat_id)

    def show_shop(self, call, user):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.show_shop(call, user, self.chat_id, page=0)

    def show_shop_page(self, call, user, page):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.show_shop_page(call, user, self.chat_id, page)

    def buy_item(self, call, user, item_name):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.buy_item(call, user, self.chat_id, item_name)

    def sell_item_by_number_callback(self, call, user, item_number):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.sell_item_by_number_callback(call, user, self.chat_id, item_number)

    def use_item_by_number_callback(self, call, user, item_number):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.use_item_by_number_callback(call, user, self.chat_id, item_number)

    def confirm_use_item_by_number(self, call, user, item_number):
        self.chat_id = call.message.chat.id
        if not self.inventory_system:
            return
        self.inventory_system.confirm_use_item_by_number(call, user, item_number)

    def cancel_use(self, call, user):
        self.bot.answer_callback_query(call.id, "❌ Отменено")

    def handle_text_command(self, message, user, text):
        """Обрабатывает только команды инвентаря, остальные пропускает"""
        self.chat_id = message.chat.id
        if not self.inventory_system:
            return False

        # Проверяем, похоже ли сообщение на команду инвентаря
        text_lower = text.lower().strip()
        
        inventory_keywords = [
            'предмет продать', 'продать предмет', 'продать', 'sell',
            'предмет использовать', 'использовать предмет', 'использовать', 'use',
            'купить', 'buy'
        ]
        
        is_inventory_command = any(keyword in text_lower for keyword in inventory_keywords)
        
        if not is_inventory_command:
            return False  # Пропускаем другие команды

        print(f"🔍 InventoryHandlers: обрабатываем '{text}'")
        result = self.inventory_system.handle_text_command(message, user, text)
        return result is not None
