import json
import time
import re
import logging
from telebot import types
from config import ITEMS, INVENTORY_SIZE, SHOP_ITEMS_PER_PAGE, MAX_HEALTH
from utils import format_number, create_beautiful_message
from keyboards import main_ikb

logger = logging.getLogger(__name__)

class InventorySystem:
    """
    Система инвентаря и магазина.
    Поддерживает:
    - Просмотр инвентаря с нумерацией предметов (1-15)
    - Магазин с пагинацией и кнопками (цены берутся из shop_items)
    - Покупка предметов (с налогом, проверкой наличия в магазине)
    - Продажа предметов (с налогом, за 75% от базовой цены, предмет возвращается в магазин)
    - Использование предметов по номеру
    - Подтверждение для опасных предметов
    - Проверка наличия предмета (для радио и других функций)
    """

    def __init__(self, bot, db, buff_system=None):
        self.bot = bot
        self.db = db
        self.buff_system = buff_system
        self.economy_manager = None  # будет установлен из main

    # ---------- ВСПОМОГАТЕЛЬНЫЕ ----------
    def get_item_info(self, item_key):
        """Получает информацию о предмете по ключу из ITEMS"""
        return ITEMS.get(item_key)

    def has_item(self, user_id: int, chat_id: int, item_key: str) -> bool:
        """Проверяет, есть ли у пользователя предмет с указанным ключом."""
        try:
            inventory = self.db.get_inventory(user_id, chat_id)
            for item in inventory:
                if item['item_key'] == item_key and item['quantity'] > 0:
                    return True
            return False
        except Exception as e:
            logger.error(f"Ошибка в has_item: {e}")
            return False

    def get_inventory_with_numbers(self, user_id, chat_id):
        """
        Возвращает инвентарь с присвоенными номерами позиций (1-15)
        Каждый предмет с количеством > 1 занимает одну позицию с номером
        """
        try:
            inventory = self.db.get_inventory(user_id, chat_id)
            numbered_inventory = []
            
            for idx, item in enumerate(inventory, 1):
                numbered_inventory.append({
                    'number': idx,
                    'item_key': item['item_key'],
                    'quantity': item['quantity'],
                    'item_info': self.get_item_info(item['item_key'])
                })
            
            return numbered_inventory
        except Exception as e:
            logger.error(f"Ошибка в get_inventory_with_numbers: {e}")
            return []

    def find_item_by_number(self, user_id, chat_id, number):
        """Находит предмет в инвентаре по его номеру"""
        try:
            numbered = self.get_inventory_with_numbers(user_id, chat_id)
            for item in numbered:
                if item['number'] == number:
                    return item
            return None
        except Exception as e:
            logger.error(f"Ошибка в find_item_by_number: {e}")
            return None

    # ---------- ПОКАЗ ИНВЕНТАРЯ С НОМЕРАМИ ----------
    def show_inventory(self, call, user, chat_id):
        """Показывает инвентарь пользователя с нумерацией"""
        try:
            current_user = self.db.get_user(user["user_id"], chat_id)
            if not current_user:
                current_user = user

            numbered_inventory = self.get_inventory_with_numbers(user["user_id"], chat_id)

            if not numbered_inventory:
                msg = create_beautiful_message(
                    "🎒 ИНВЕНТАРЬ",
                    "📦 Твой инвентарь пуст\n\n"
                    "🛒 Заходи в магазин, чтобы купить предметы!\n\n"
                    "📝 Как использовать:\n"
                    "предмет использовать [номер]\n"
                    "предмет продать [номер]",
                    f"💰 Баланс: {format_number(current_user['cigarettes'])}🚬"
                )
                ikb = types.InlineKeyboardMarkup()
                ikb.add(types.InlineKeyboardButton("🛒 Магазин", callback_data="shop"))
                ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
                self.bot.send_message(chat_id, msg, reply_markup=ikb)
                
                if call:
                    try:
                        self.bot.answer_callback_query(call.id)
                    except:
                        pass
            else:
                total_items = sum(item['quantity'] for item in numbered_inventory)
                total_value = 0

                msg = f"🎒 ИНВЕНТАРЬ ({total_items}/{INVENTORY_SIZE})\n\n"
                
                for item in numbered_inventory:
                    display = item['item_info']['display']
                    price = item['item_info']['price']
                    quantity = item['quantity']
                    item_value = price * quantity
                    total_value += item_value
                    
                    msg += f"{item['number']}. {display} x{quantity} — {price}🚬/шт\n"
                    msg += f"   {item['item_info']['effect']}\n\n"

                msg += f"📊 Всего: {total_items} | 💰 Стоимость: {format_number(total_value)}🚬\n\n"
                msg += "📝 Команды:\n"
                msg += "предмет использовать [номер]\n"
                msg += "предмет продать [номер]"

                ikb = types.InlineKeyboardMarkup()
                ikb.add(
                    types.InlineKeyboardButton("🛒 Магазин", callback_data="shop"),
                    types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main")
                )
                self.bot.send_message(chat_id, msg, reply_markup=ikb)
                
                if call:
                    try:
                        self.bot.answer_callback_query(call.id)
                    except:
                        pass

        except Exception as e:
            error_msg = f"❌ Ошибка при показе инвентаря: {e}"
            logger.error(error_msg)
            self.bot.send_message(chat_id, error_msg)
            if call:
                try:
                    self.bot.answer_callback_query(call.id, "❌ Ошибка показа инвентаря")
                except:
                    pass

    # ---------- МАГАЗИН С ДИНАМИЧЕСКИМИ ЦЕНАМИ ----------
    def show_shop(self, call, user, chat_id, page=0):
        """Показывает магазин с пагинацией и кнопками, используя shop_items"""
        try:
            if not self.economy_manager:
                self.bot.send_message(chat_id, "❌ Экономическая система недоступна")
                if call:
                    try:
                        self.bot.answer_callback_query(call.id, "❌ Ошибка")
                    except:
                        pass
                return

            current_user = self.db.get_user(user["user_id"], chat_id)
            if not current_user:
                current_user = user

            # Получаем товары из market_system
            items_list = self.economy_manager.market.get_all_items()
            
            # Если товаров нет, пробуем инициализировать магазин
            if not items_list:
                self.economy_manager.market.update_prices_and_stock()
                items_list = self.economy_manager.market.get_all_items()
                
                if not items_list:
                    msg = create_beautiful_message(
                        "🛒 МАГАЗИН",
                        "📭 В магазине пока нет товаров. Загляни позже!",
                        f"💰 Твой баланс: {format_number(current_user['cigarettes'])}🚬"
                    )
                    ikb = types.InlineKeyboardMarkup()
                    ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
                    self.bot.send_message(chat_id, msg, reply_markup=ikb)
                    if call:
                        try:
                            self.bot.answer_callback_query(call.id)
                        except:
                            pass
                    return

            # Пагинация
            total_pages = (len(items_list) + SHOP_ITEMS_PER_PAGE - 1) // SHOP_ITEMS_PER_PAGE
            start_idx = page * SHOP_ITEMS_PER_PAGE
            end_idx = min(start_idx + SHOP_ITEMS_PER_PAGE, len(items_list))
            page_items = items_list[start_idx:end_idx]

            msg = f"🛒 МАГАЗИН (стр.{page+1}/{total_pages})\n\n"
            msg += f"💰 Твой баланс: {format_number(current_user['cigarettes'])}🚬\n\n"

            for item in page_items:
                item_key = item['item_key']
                item_data = ITEMS.get(item_key, {})
                display = item_data.get('display', item_key)
                effect = item_data.get('effect', '')
                msg += f"{display} — {item['price']}🚬 (в наличии: {item['quantity']} шт.)\n"
                msg += f"   {effect}\n\n"

            ikb = types.InlineKeyboardMarkup(row_width=2)
            
            for item in page_items:
                item_key = item['item_key']
                item_data = ITEMS.get(item_key, {})
                display = item_data.get('display', item_key)
                # Добавляем кнопку только если товар есть в наличии
                if item['quantity'] > 0:
                    ikb.add(types.InlineKeyboardButton(
                        f"🛒 {display}",
                        callback_data=f"buy_{item_key}"
                    ))

            # Навигация
            nav_buttons = []
            if page > 0:
                nav_buttons.append(types.InlineKeyboardButton("◀️", callback_data=f"shop_page_{page-1}"))
            nav_buttons.append(types.InlineKeyboardButton(f"{page+1}/{total_pages}", callback_data="noop"))
            if page < total_pages - 1:
                nav_buttons.append(types.InlineKeyboardButton("▶️", callback_data=f"shop_page_{page+1}"))
            if nav_buttons:
                ikb.add(*nav_buttons)

            ikb.add(types.InlineKeyboardButton("🎒 Инвентарь", callback_data="inventory"))
            ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))

            self.bot.send_message(chat_id, msg, reply_markup=ikb)
            
            if call:
                try:
                    self.bot.answer_callback_query(call.id)
                except:
                    pass

        except Exception as e:
            error_msg = f"❌ Ошибка при показе магазина: {e}"
            logger.error(error_msg)
            self.bot.send_message(chat_id, error_msg)
            if call:
                try:
                    self.bot.answer_callback_query(call.id, "❌ Ошибка показа магазина")
                except:
                    pass

    def show_shop_page(self, call, user, chat_id, page):
        """Переключает страницу магазина"""
        self.show_shop(call, user, chat_id, page)

    # ---------- ПОКУПКА (С НАЛОГОМ И ЗАПИСЬЮ ПРОДАЖИ) ----------
    def buy_item(self, call, user, chat_id, item_key):
        """Покупка предмета через кнопки"""
        try:
            if not self.economy_manager:
                self.bot.send_message(chat_id, "❌ Экономическая система недоступна")
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка")
                return

            # Получаем информацию о товаре из shop_items
            shop_item = self.economy_manager.market.get_item_info(item_key)
            if not shop_item or shop_item['quantity'] <= 0:
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, "❌ Товар отсутствует в магазине!")
                else:
                    self.bot.answer_callback_query(call.id, "❌ Товар отсутствует!")
                return

            price = shop_item['price']
            item_data = self.get_item_info(item_key)
            if not item_data:
                self.bot.send_message(chat_id, "❌ Ошибка: предмет не найден")
                return

            # Рассчитываем налог
            tax = self.economy_manager.tax.calculate_tax(price)
            total_cost = price + tax

            if user["cigarettes"] < total_cost:
                error_msg = f"❌ Недостаточно средств! Нужно {total_cost}🚬 (цена {price}🚬 + налог {tax}🚬)"
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, error_msg)
                else:
                    self.bot.answer_callback_query(call.id, error_msg)
                return

            # Проверка места в инвентаре
            inventory = self.db.get_inventory(user["user_id"], chat_id)
            total_items = sum(item["quantity"] for item in inventory) if inventory else 0
            if total_items >= INVENTORY_SIZE:
                error_msg = f"❌ Инвентарь полон! Максимум {INVENTORY_SIZE} предметов."
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, error_msg)
                else:
                    self.bot.answer_callback_query(call.id, error_msg)
                return

            try:
                with self.db.transaction() as conn:
                    # 1. Списание с игрока (цена + налог)
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=user["cigarettes"] - total_cost
                    )

                    # 2. Зачисление цены товара в казну тюрьмы
                    self.economy_manager.treasury.add('prison', price, f"shop purchase {item_key}", conn)

                    # 3. Распределение налога
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, chat_id, self.economy_manager.treasury,
                                                           f"shop tax {item_key}", conn)

                    # 4. Уменьшение количества товара в магазине
                    conn.execute(
                        "UPDATE shop_items SET quantity = quantity - 1 WHERE chat_id=? AND item_key=?",
                        (chat_id, item_key)
                    )

                    # 5. Добавление предмета в инвентарь
                    self.db.add_item(user["user_id"], chat_id, item_key, 1, conn=conn)

                    # 6. Запись статистики продажи (для будущего распределения бюджета)
                    self.economy_manager.market.record_sale(item_key, 1, conn=conn)

                    # 7. Логирование транзакции
                    self.db.log_transaction(
                        chat_id, user["user_id"], 0, total_cost, "shop", conn=conn
                    )

                # Обновляем данные пользователя
                updated_user = self.db.get_user(user["user_id"], chat_id) or user

                # Уведомление об успешной покупке
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, f"✅ Куплено: {item_data['display']}")
                else:
                    self.bot.answer_callback_query(call.id, f"✅ Куплено: {item_data['display']}")

                # Публичное сообщение в чат
                self.bot.send_message(
                    chat_id,
                    f"🛒 {user['name']} купил {item_data['display']} за {price}🚬 + налог {tax}🚬"
                )

                # Личное сообщение с деталями
                try:
                    msg = create_beautiful_message(
                        "🛒 ПОКУПКА",
                        f"🎁 Куплен: {item_data['display']}\n"
                        f"💰 Цена: {price}🚬\n"
                        f"📊 Налог: {tax}🚬\n"
                        f"💳 Списано: {total_cost}🚬\n"
                        f"📝 Эффект: {item_data['effect']}\n"
                        f"💳 Остаток: {format_number(updated_user['cigarettes'])}🚬\n\n"
                        f"📝 Номер предмета в инвентаре: /inventory"
                    )
                    self.bot.send_message(user["user_id"], msg)
                except Exception as e:
                    logger.warning(f"Не удалось отправить личное сообщение пользователю {user['user_id']}: {e}")

            except Exception as e:
                error_msg = f"❌ Ошибка покупки: {e}"
                logger.error(error_msg)
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, error_msg)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Ошибка при покупке")

        except Exception as e:
            error_msg = f"❌ Критическая ошибка при покупке: {e}"
            logger.error(error_msg)
            try:
                if hasattr(call, 'is_fake') and call.is_fake:
                    self.bot.send_message(chat_id, error_msg)
                else:
                    self.bot.answer_callback_query(call.id, "❌ Произошла ошибка")
            except:
                pass

    # ---------- ПРОДАЖА (С НАЛОГОМ И ВОЗВРАТОМ В МАГАЗИН) ----------
    def sell_item_by_number(self, message, user, chat_id, item_number):
        """Продажа предмета по его номеру в инвентаре (с налогом, предмет возвращается в магазин)"""
        try:
            if not self.economy_manager:
                self.bot.send_message(chat_id, "❌ Экономическая система недоступна")
                return

            logger.info(f"🔍 Продажа предмета №{item_number}")
            
            item_data = self.find_item_by_number(user["user_id"], chat_id, item_number)
            
            if not item_data:
                self.bot.send_message(
                    chat_id,
                    f"❌ Предмет с номером {item_number} не найден в инвентаре!\n"
                    f"Используй /inventory чтобы увидеть номера предметов."
                )
                return

            item_key = item_data['item_key']
            item = item_data['item_info']
            base_sell_price = int(item['price'] * 0.75)  # 75% от базовой цены

            # Рассчитываем налог с продажи
            tax = self.economy_manager.tax.calculate_tax(base_sell_price)
            final_payment = base_sell_price - tax

            if final_payment < 0:
                final_payment = 0
                tax = base_sell_price

            try:
                with self.db.transaction() as conn:
                    # 1. Удаление предмета из инвентаря
                    self.db.remove_item(user["user_id"], chat_id, item_key, 1, conn=conn)

                    # 2. Начисление игроку (за вычетом налога)
                    self.db.update_user(
                        user["user_id"], chat_id, conn=conn,
                        cigarettes=user["cigarettes"] + final_payment
                    )

                    # 3. Распределение налога
                    if tax > 0:
                        self.economy_manager.tax.split_tax(tax, chat_id, self.economy_manager.treasury,
                                                           f"sell tax {item_key}", conn)

                    # 4. Возврат предмета в магазин (государство выкупает)
                    self.economy_manager.market.restock_from_sale(item_key, conn=conn)

                    # 5. Запись статистики продажи (для будущего распределения бюджета)
                    self.economy_manager.market.record_sale(item_key, 1, conn=conn)

                    # 6. Логирование транзакции
                    self.db.log_transaction(
                        chat_id, user["user_id"], 0, final_payment, "sell", conn=conn
                    )

                updated_user = self.db.get_user(user["user_id"], chat_id) or user

                # Публичное сообщение
                self.bot.send_message(
                    chat_id,
                    f"💰 {user['name']} продал {item['display']} за {final_payment}🚬 (налог {tax}🚬)"
                )

                # Личное сообщение
                try:
                    msg = create_beautiful_message(
                        "💰 ПРОДАЖА",
                        f"🎁 {item['display']} (№{item_number})\n"
                        f"💰 Получено: {final_payment}🚬 (налог {tax}🚬)\n"
                        f"💳 Баланс: {format_number(updated_user['cigarettes'])}🚬"
                    )
                    self.bot.send_message(user["user_id"], msg)
                except Exception as e:
                    logger.warning(f"Не удалось отправить личное сообщение: {e}")
                    
                logger.info(f"✅ Продажа успешна")

            except Exception as e:
                error_msg = f"❌ Ошибка при продаже: {e}"
                logger.error(error_msg)
                self.bot.send_message(chat_id, error_msg)

        except Exception as e:
            error_msg = f"❌ Критическая ошибка: {e}"
            logger.error(error_msg)
            self.bot.send_message(chat_id, error_msg)

    # ---------- ИСПОЛЬЗОВАНИЕ ПО НОМЕРУ ----------
    def use_item_by_number(self, message, user, chat_id, item_number):
        """Использование предмета по его номеру в инвентаре"""
        try:
            logger.info(f"🔍 Использование предмета №{item_number}")
            
            item_data = self.find_item_by_number(user["user_id"], chat_id, item_number)
            
            if not item_data:
                self.bot.send_message(
                    chat_id,
                    f"❌ Предмет с номером {item_number} не найден в инвентаре!\n"
                    f"Используй /inventory чтобы увидеть номера предметов."
                )
                return

            item_key = item_data['item_key']
            item = item_data['item_info']

            if item.get('type') == 'heal' and item.get('heal', 0) < 0:
                self._ask_confirmation(message, user, chat_id, item_number, item)
                return

            self._apply_item_use(message, user, chat_id, item_number, item_key, item)

        except Exception as e:
            error_msg = f"❌ Ошибка при использовании: {e}"
            logger.error(error_msg)
            self.bot.send_message(chat_id, error_msg)

    def _ask_confirmation(self, message, user, chat_id, item_number, item):
        """Запрашивает подтверждение для опасных предметов"""
        try:
            markup = types.InlineKeyboardMarkup()
            markup.add(
                types.InlineKeyboardButton("✅ Да", callback_data=f"confirm_use_num_{item_number}"),
                types.InlineKeyboardButton("❌ Нет", callback_data="cancel_use")
            )
            self.bot.send_message(
                chat_id,
                f"⚠️ {user['name']}, ты действительно хочешь использовать {item['display']} (№{item_number})?\n\n"
                f"Эффект: {item['effect']}",
                reply_markup=markup
            )
        except Exception as e:
            logger.error(f"Ошибка в _ask_confirmation: {e}")

    def _apply_item_use(self, message, user, chat_id, item_number, item_key, item):
        """Применение предмета"""
        try:
            result_msg = f"✅ Использован {item['display']} (№{item_number})\n"
            updates = {}
            need_remove = item.get('consumable', True)

            if item['type'] == 'heal':
                heal_amount = item.get('heal', 0)
                new_health = min(MAX_HEALTH, max(0, user['health'] + heal_amount))
                updates['health'] = new_health
                result_msg += f"❤️ Здоровье: {'+' if heal_amount > 0 else ''}{heal_amount}"
                
                if heal_amount > 0:
                    self.bot.send_message(
                        chat_id,
                        f"💊 {user['name']} использовал {item['display']} и восстановил {heal_amount}❤️"
                    )
                else:
                    self.bot.send_message(
                        chat_id,
                        f"☠️ {user['name']} использовал {item['display']} и потерял {abs(heal_amount)}❤️"
                    )
                    
            elif item['type'] == 'exp':
                multiplier = item.get('exp_multiplier', 0)
                bonus = int(user['exp'] * multiplier)
                updates['exp'] = user['exp'] + bonus
                result_msg += f"⭐ Опыт: +{bonus}"
                self.bot.send_message(
                    chat_id,
                    f"📚 {user['name']} использовал {item['display']} и получил {bonus} опыта"
                )
                
            elif item['type'] == 'authority':
                authority_amount = item.get('authority', 0)
                updates['authority'] = user.get('authority', 0) + authority_amount
                result_msg += f"👑 Авторитет: +{authority_amount}"
                self.bot.send_message(
                    chat_id,
                    f"👑 {user['name']} использовал {item['display']} и получил +{authority_amount} авторитета"
                )
                
            elif item['type'] == 'buff':
                buff_name = item.get('buff')
                duration = item.get('duration', 3600)
                if self.buff_system and buff_name:
                    buffs_str, buffs_until = self.buff_system.apply_buff(user, buff_name, duration)
                    updates['active_buffs'] = buffs_str
                    updates['buffs_until'] = buffs_until
                    from config import EVENT_BUFFS
                    buff_desc = EVENT_BUFFS.get(buff_name, {}).get('desc', buff_name)
                    result_msg += f"✨ Получен бафф: {buff_desc}"
                    self.bot.send_message(
                        chat_id,
                        f"✨ {user['name']} получил бафф: {buff_desc}"
                    )
                else:
                    result_msg += f"📝 {item['effect']}"
                    
            elif item['type'] == 'tool':
                result_msg += f"🔧 {item['effect']}"
                need_remove = False
                self.bot.send_message(
                    chat_id,
                    f"🔧 {user['name']} использовал {item['display']}: {item['effect']}"
                )
            else:
                result_msg += f"📝 {item['effect']}"

            with self.db.transaction() as conn:
                if need_remove:
                    self.db.remove_item(user["user_id"], chat_id, item_key, 1, conn=conn)
                if updates:
                    self.db.update_user(user["user_id"], chat_id, conn=conn, **updates)
                if 'authority' in updates:
                    from utils import check_level_up, rank_name
                    level_up, new_rank = check_level_up({**user, 'authority': updates['authority']})
                    if level_up:
                        self.db.update_user(user["user_id"], chat_id, conn=conn, rank=new_rank)
                        result_msg += f"\n\n🎉 ПОВЫШЕНИЕ! Новое звание: {rank_name(new_rank)}"
                        self.bot.send_message(
                            chat_id,
                            f"🎉 {user['name']} получил повышение до {rank_name(new_rank)}!"
                        )

            updated_user = self.db.get_user(user["user_id"], chat_id) or user

            final_msg = create_beautiful_message(
                f"🎁 {item['display']}",
                result_msg,
                f"💳 Баланс: {format_number(updated_user.get('cigarettes', user['cigarettes']))}"
            )
            
            try:
                self.bot.send_message(user["user_id"], final_msg)
            except Exception as e:
                logger.warning(f"Не удалось отправить личное сообщение: {e}")

        except Exception as e:
            error_msg = f"❌ Ошибка при применении: {e}"
            logger.error(error_msg)
            self.bot.send_message(chat_id, error_msg)

    # ---------- МЕТОДЫ ДЛЯ КНОПОК ----------
    def sell_item_by_number_callback(self, call, user, chat_id, item_number):
        """Продажа по callback"""
        try:
            self.sell_item_by_number(call.message, user, chat_id, item_number)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
        except Exception as e:
            logger.error(f"Ошибка в sell_item_by_number_callback: {e}")
            try:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка при продаже")
            except:
                pass

    def use_item_by_number_callback(self, call, user, chat_id, item_number):
        """Использование по callback"""
        try:
            self.use_item_by_number(call.message, user, chat_id, item_number)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id)
        except Exception as e:
            logger.error(f"Ошибка в use_item_by_number_callback: {e}")
            try:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка при использовании")
            except:
                pass

    def confirm_use_item_by_number(self, call, user, item_number):
        """Подтверждение использования"""
        chat_id = call.message.chat.id
        try:
            item_data = self.find_item_by_number(user["user_id"], chat_id, item_number)
            if item_data:
                self._apply_item_use(
                    call.message, user, chat_id, item_number,
                    item_data['item_key'], item_data['item_info']
                )
            
            try:
                self.bot.delete_message(chat_id, call.message.message_id)
            except:
                pass
            
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "✅ Предмет использован")
            
        except Exception as e:
            logger.error(f"Ошибка в confirm_use_item_by_number: {e}")
            try:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка при использовании")
            except:
                pass

    def cancel_use(self, call, user):
        """Отмена использования"""
        chat_id = call.message.chat.id
        try:
            self.bot.delete_message(chat_id, call.message.message_id)
            if not (hasattr(call, 'is_fake') and call.is_fake):
                self.bot.answer_callback_query(call.id, "❌ Отменено")
        except Exception as e:
            logger.error(f"Ошибка в cancel_use: {e}")
            try:
                if not (hasattr(call, 'is_fake') and call.is_fake):
                    self.bot.answer_callback_query(call.id, "❌ Ошибка")
            except:
                pass

    # ---------- ТЕКСТОВЫЕ КОМАНДЫ ДЛЯ ИНВЕНТАРЯ ----------
    def handle_text_command(self, message, user, text):
        """
        Обрабатывает текстовые команды типа:
        - предмет продать 1
        - предмет использовать 1
        - продать 1
        - использовать 1
        - купить нож
        """
        try:
            logger.info(f"🔍 InventorySystem.handle_text_command: '{text}'")
            text_lower = text.lower().strip()
            
            sell_patterns = [
                r'^предмет\s+продать\s+(\d+)$',
                r'^продать\s+предмет\s+(\d+)$',
                r'^продать\s+(\d+)$',
                r'^продай\s+(\d+)$',
                r'^sell\s+(\d+)$'
            ]
            
            use_patterns = [
                r'^предмет\s+использовать\s+(\d+)$',
                r'^использовать\s+предмет\s+(\d+)$',
                r'^использовать\s+(\d+)$',
                r'^используй\s+(\d+)$',
                r'^use\s+(\d+)$'
            ]
            
            buy_patterns = [
                r'^купить\s+(.+)$',
                r'^buy\s+(.+)$'
            ]
            
            for pattern in sell_patterns:
                match = re.match(pattern, text_lower)
                if match:
                    item_number = int(match.group(1))
                    logger.info(f"✅ InventorySystem: распознана продажа предмета №{item_number}")
                    
                    fake_call = type('Call', (), {
                        'id': f"text_{message.message_id}",
                        'message': message,
                        'is_fake': True
                    })()
                    
                    self.sell_item_by_number_callback(fake_call, user, message.chat.id, item_number)
                    return ('sell', item_number)
            
            for pattern in use_patterns:
                match = re.match(pattern, text_lower)
                if match:
                    item_number = int(match.group(1))
                    logger.info(f"✅ InventorySystem: распознано использование предмета №{item_number}")
                    
                    fake_call = type('Call', (), {
                        'id': f"text_{message.message_id}",
                        'message': message,
                        'is_fake': True
                    })()
                    
                    self.use_item_by_number_callback(fake_call, user, message.chat.id, item_number)
                    return ('use', item_number)
            
            for pattern in buy_patterns:
                match = re.match(pattern, text_lower)
                if match:
                    item_name = match.group(1).strip()
                    logger.info(f"✅ InventorySystem: распознана покупка предмета '{item_name}'")
                    
                    # Ищем ключ по названию (с учётом эмодзи)
                    found_key = None
                    for key, data in ITEMS.items():
                        display_lower = data['display'].lower()
                        if item_name in display_lower or display_lower in item_name:
                            found_key = key
                            break
                    
                    if found_key:
                        fake_call = type('Call', (), {
                            'id': f"text_{message.message_id}",
                            'message': message,
                            'is_fake': True
                        })()
                        
                        self.buy_item(fake_call, user, message.chat.id, found_key)
                        return ('buy', found_key)
                    else:
                        self.bot.send_message(
                            message.chat.id,
                            f"❌ Предмет '{item_name}' не найден в магазине!\n"
                            f"Используй /shop чтобы увидеть список предметов."
                        )
                        return ('buy_not_found', item_name)
            
            logger.info(f"❌ InventorySystem: команда не распознана")
            return None
            
        except Exception as e:
            logger.error(f"Ошибка в handle_text_command: {e}")
            return None
