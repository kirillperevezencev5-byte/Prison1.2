import time
import random
import json
from config import *

def now():
    return int(time.time())

def cooldown_ok(last, cd):
    return now() - last >= cd

def is_muted(user):
    return user.get("mute_until", 0) > now()

def is_in_carcer(user):
    return user.get("is_in_carcer", 0) == 1 and user.get("carcer_until", 0) > now()

def rank_name(rank):
    return ZEK_RANKS.get(rank, f"Ранг {rank}")

def check_level_up(user):
    current_rank = user["rank"]
    authority = user.get("authority", 0)
    
    if current_rank == 15:  # Максимальный ранг
        return False, current_rank
    
    next_rank = current_rank + 1
    needed_authority = AUTHORITY_FOR_RANK.get(next_rank, 999999)
    
    if authority >= needed_authority:
        return True, next_rank
    return False, current_rank

def check_rank_decrease(user):
    current_rank = user["rank"]
    authority = user.get("authority", 0)
    
    if current_rank <= 5:  # Ниже мужика не опускаемся
        return False, current_rank
    
    needed_authority = AUTHORITY_FOR_RANK.get(current_rank, 0)
    
    if authority < needed_authority:
        new_rank = current_rank - 1
        return True, new_rank
    return False, current_rank

def get_progress_bar(current, target, length=PROGRESS_BAR_LENGTH):
    if target <= 0:
        return "█" * length
    filled = min(length, int((current / target) * length))
    return "█" * filled + "░" * (length - filled)

def get_health_bar(health, max_health=MAX_HEALTH):
    filled = int((health / max_health) * HEALTH_BAR_LENGTH)
    return "█" * filled + "░" * (HEALTH_BAR_LENGTH - filled)

def format_time(seconds):
    if seconds < 60:
        return f"{seconds}с"
    elif seconds < 3600:
        return f"{seconds//60}м"
    elif seconds < 86400:
        return f"{seconds//3600}ч"
    else:
        return f"{seconds//86400}д"

def format_number(num):
    return f"{num:,}".replace(",", " ")

def is_admin(user_id):
    return user_id in ADMIN_IDS

def get_user_status(user):
    if is_in_carcer(user):
        return "⛓️ КАРЦЕР"
    elif user["gang_id"] > 0:
        return "🏢 БАНДА"
    elif user["rank"] >= 12:
        return "👑 ПАХАН"
    elif user["rank"] >= 9:
        return "👔 БЛАТНОЙ"
    elif user["rank"] >= 6:
        return "🐂 БЫК"
    else:
        return "👤 МУЖИК"

def can_do_action(user, action):
    if is_in_carcer(user):
        return False, "⛓️ Ты в карцере"
    if is_muted(user):
        return False, "🔇 Ты в муте"
    if user["health"] <= 0:
        return False, "💀 Ты при смерти. Лечись."
    return True, ""

def apply_health_effect(user, effect):
    new_health = user["health"] + effect
    if new_health > MAX_HEALTH:
        new_health = MAX_HEALTH
    elif new_health < 0:
        new_health = 0
    return new_health

def calculate_heal_cost(current_health):
    needed = MAX_HEALTH - current_health
    return needed * HEALTH_COST

def create_beautiful_message(title, content, footer=""):
    """Красивое сообщение с экранированием HTML"""
    result = f"<b>{title}</b>\n\n"
    result += f"{content}\n"
    if footer:
        result += f"\n{footer}"
    return result

def generate_work_desc(work_type):
    """
    Возвращает описание работы в зависимости от типа.
    work_type может быть: work_kitchen, work_workshop, work_library, work_sawmill, work_field
    """
    works = {
        "work_kitchen": "чистил картошку на кухне",
        "work_workshop": "работал в мастерской",
        "work_library": "читал книги в библиотеке",
        "work_sawmill": "пилил доски на лесопилке",
        "work_field": "копал картошку в поле"
    }
    return works.get(work_type, "работал")

def generate_crime_success():
    successes = [
        "обчистил карманы",
        "украл передачку",
        "провернул сделку",
        "нашёл тайник",
        "устроил диверсию"
    ]
    return random.choice(successes)

def generate_crime_failure():
    failures = [
        "попался охране",
        "потерял всё",
        "обманули",
        "тайник был пуст",
        "завалил дело"
    ]
    return random.choice(failures)

def get_rank_by_authority(authority):
    for rank in range(15, 4, -1):
        if authority >= AUTHORITY_FOR_RANK.get(rank, 999999):
            return rank
    return 5

def get_item_display_name(item_key):
    """
    Возвращает отображаемое имя предмета по его ключу.
    Если ключ не найден, возвращает сам ключ.
    """
    from config import ITEMS
    item = ITEMS.get(item_key)
    return item["display"] if item else item_key

# ===== НОВЫЕ ФУНКЦИИ ДЛЯ ХАРАКТЕРИСТИК =====

def format_stat_bar(value, max_value=100, length=10):
    """Форматирует прогресс-бар для характеристики"""
    filled = int((value / max_value) * length)
    return "█" * filled + "░" * (length - filled)

def get_stat_emoji(stat_name):
    """Возвращает эмодзи для названия характеристики"""
    emojis = {
        "strength": "💪",
        "agility": "🏃",
        "endurance": "❤️",
        "charisma": "🗣️",
        "influence": "👑",
        "luck": "🍀"
    }
    return emojis.get(stat_name, "📊")

def get_stat_name_ru(stat_name):
    """Возвращает русское название характеристики"""
    names = {
        "strength": "Сила",
        "agility": "Ловкость",
        "endurance": "Выносливость",
        "charisma": "Харизма",
        "influence": "Влияние",
        "luck": "Удача"
    }
    return names.get(stat_name, stat_name)

def format_stats_tree(username, stats_dict):
    """
    Форматирует характеристики в виде древовидной структуры.
    
    Пример:
    👤 @username
    ├─ 💪 Сила: 45/100 █████░░░░░
    ├─ 🏃 Ловкость: 32/100 ███░░░░░░░
    ├─ ❤️ Выносливость: 28/100 ██░░░░░░░░
    ├─ 🗣️ Харизма: 15/100 █░░░░░░░░░
    ├─ 👑 Влияние: 22/100 ██░░░░░░░░
    └─ 🍀 Удача: 10/100 █░░░░░░░░░
    """
    lines = []
    lines.append(f"👤 {username}")
    
    stat_items = list(stats_dict.items())
    for i, (stat_name, value) in enumerate(stat_items):
        prefix = "└─ " if i == len(stat_items) - 1 else "├─ "
        emoji = get_stat_emoji(stat_name)
        name_ru = get_stat_name_ru(stat_name)
        bar = format_stat_bar(value)
        lines.append(f"{prefix}{emoji} {name_ru}: {value}/100 {bar}")
    
    return "\n".join(lines)

def calculate_stat_bonus(stat_name, value):
    """
    Рассчитывает бонус от характеристики.
    Возвращает строку с описанием бонуса.
    """
    if stat_name == "strength":
        bonus = value / 10  # +0.1 урона за очко
        return f"+{bonus:.1f} урона"
    elif stat_name == "agility":
        bonus = value / 20  # +0.05 уклонения за очко
        return f"+{bonus:.1f}% уклонения"
    elif stat_name == "endurance":
        bonus = value  # +1 HP за очко
        return f"+{bonus} HP"
    elif stat_name == "charisma":
        bonus = value / 20  # +0.05% к цене продажи
        return f"+{bonus:.1f}% к цене"
    elif stat_name == "influence":
        bonus = value / 10  # +0.1 авторитета в день
        return f"+{bonus:.1f} авторитета/день"
    elif stat_name == "luck":
        bonus = value / 10  # +0.1% к удаче
        return f"+{bonus:.1f}% удачи"
    return ""
