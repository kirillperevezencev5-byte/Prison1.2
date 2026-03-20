from telebot import types

def main_ikb():
    """Главное меню - минималистичное"""
    ikb = types.InlineKeyboardMarkup(row_width=2)
    
    # Основные разделы
    ikb.add(
        types.InlineKeyboardButton("👤 Профиль", callback_data="profile"),
        types.InlineKeyboardButton("💰 Экономика", callback_data="economy_menu")
    )
    ikb.add(
        types.InlineKeyboardButton("🏢 Банда", callback_data="gang"),
        types.InlineKeyboardButton("🚪 Комната", callback_data="cell_info")
    )
    ikb.add(
        types.InlineKeyboardButton("🎒 Инвентарь", callback_data="inventory"),
        types.InlineKeyboardButton("🎮 Игры", callback_data="show_mini_games_list")
    )
    ikb.add(
        types.InlineKeyboardButton("📊 Топы", callback_data="top"),
        types.InlineKeyboardButton("❓ Помощь", callback_data="help")
    )
    
    return ikb

def back_ikb():
    """Только кнопка назад"""
    ikb = types.InlineKeyboardMarkup()
    ikb.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_main"))
    return ikb

def confirm_ikb(action, target_id, amount=None):
    """Кнопки подтверждения"""
    ikb = types.InlineKeyboardMarkup()
    
    if amount:
        ikb.add(types.InlineKeyboardButton(
            f"✅ Подтвердить ({amount}🚬)",
            callback_data=f"confirm_{action}_{target_id}_{amount}"
        ))
    else:
        ikb.add(types.InlineKeyboardButton(
            "✅ Подтвердить",
            callback_data=f"confirm_{action}_{target_id}"
        ))
    
    ikb.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel"))
    return ikb

# Заглушки для обратной совместимости (возвращают главное меню)
def profile_ikb(need_heal=True):
    return main_ikb()

def inventory_ikb():
    return main_ikb()

def shop_ikb():
    return main_ikb()

def gang_ikb(is_leader=False):
    return main_ikb()

def diplomacy_ikb(gang_id, relation_type):
    return main_ikb()

def cell_ikb(has_mates=True):
    return main_ikb()

def shop_pagination_ikb(current_page, total_pages):
    return main_ikb()
