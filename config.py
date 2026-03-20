TOKEN = "8591181054:AAFeP-1VuMBezyof-70dZeJnMmH8eP9_WFc"

# ===== СИСТЕМА ЗВАНИЙ (ТОЛЬКО С МУЖИКА, РАСШИРЕННАЯ ДО 15) =====
# Игроки начинают с 5 ранга (Мужик) и могут повышаться до 15
ZEK_RANKS = {
    5: "👨 Мужик",
    6: "🐂 Бык",
    7: "⚜️ Шестерка",
    8: "👑 Вор",
    9: "👔 Блатной",
    10: "💀 Авторитет",
    11: "👁‍🗨 Смотрящий",
    12: "👑 Пахан",
    13: "🏆 Вор в законе",
    14: "👑 Король",
    15: "🦍 Хозяин"
}

# ===== ТРЕБОВАНИЯ АВТОРИТЕТА ДЛЯ ЗВАНИЙ =====
AUTHORITY_FOR_RANK = {
    5: 0,       # Мужик (начальный)
    6: 50,      # Бык
    7: 150,     # Шестерка
    8: 300,     # Вор
    9: 500,     # Блатной
    10: 800,    # Авторитет
    11: 1200,   # Смотрящий
    12: 1800,   # Пахан
    13: 2500,   # Вор в законе
    14: 3500,   # Король
    15: 5000    # Хозяин
}

# ===== ЭКОНОМИКА =====
START_CIGARETTES = 50
START_HEALTH = 100
MAX_HEALTH = 100
HEALTH_COST = 5  # Сигарет за 1 HP

WORK_CD = 3600    # 1 час
CRIME_CD = 7200   # 2 часа
EVENT_CD = 1200   # 20 минут КД на события

WORK_REWARD = (5, 25)
CRIME_REWARD = (30, 100)
CRIME_FINE = (10, 40)
CRIME_SUCCESS_CHANCE = 65

# ===== ОПЫТ =====
EXPERIENCE_FOR_RANK = {
    5: 0,     # Мужик
    6: 100,   # Бык
    7: 300,   # Шестерка
    8: 600,   # Вор
    9: 1000,  # Блатной
    10: 1500, # Авторитет
    11: 2100, # Смотрящий
    12: 2800, # Пахан
    13: 3600, # Вор в законе
    14: 4500, # Король
    15: 5500  # Хозяин
}

# Начисление авторитета
AUTHORITY_PER_SUCCESSFUL_CRIME = 10
AUTHORITY_PER_WORK = 2
AUTHORITY_PER_WIN = 15
AUTHORITY_PER_KILL = 8
AUTHORITY_PER_GANG_WIN = 20

# Потеря авторитета
AUTHORITY_PER_FAILED_CRIME = -5
AUTHORITY_PER_DEATH = -8
AUTHORITY_PER_GANG_LOSE = -10
AUTHORITY_PER_RANDOM_EVENT = -15

EXP_WORK = 10
EXP_CRIME = 25
EXP_WIN = 30
EXP_KILL = 20
EXP_HEAL = 5

# ===== СИСТЕМА ЗДОРОВЬЯ =====
HEALTH_PER_WORK = -5
HEALTH_PER_CRIME = -10
HEALTH_PER_FIGHT = -15
HEALTH_REGEN_PER_HOUR = 5

# Карцер при здоровье <= 0
CARCER_DURATION = 3600  # 1 час
CARCER_HEAL_RATE = 20

# ===== БАНДЫ =====
GANG_CREATE_MIN_RANK = 6  # Бык
GANG_WAR_COOLDOWN = 86400
GANG_WAR_PRIZE_PERCENT = 30

# Дипломатия банд
DIPLOMACY_TYPES = {
    "war": "⚔️ Война",
    "peace": "🕊️ Мир", 
    "alliance": "🤝 Союз",
    "neutral": "⚖️ Нейтралитет"
}

# ===== АУКЦИОН КОНТРАБАНДЫ =====
AUCTION_COOLDOWN = 604800
AUCTION_DURATION = 3600
AUCTION_ITEMS = [
    {"name": "💎 Алмаз", "min_price": 1000, "max_price": 5000, "effect": "статус+10, здоровье+50"},
    {"name": "🔫 Обрез", "min_price": 800, "max_price": 3000, "effect": "сила+15, побег+30%"},
    {"name": "🗺️ Карта побега", "min_price": 1500, "max_price": 10000, "effect": "побег+50%"},
    {"name": "💼 Кейс охраны", "min_price": 500, "max_price": 2000, "effect": "деньги+500, авторитет+20"},
    {"name": "📡 Спутниковый телефон", "min_price": 1200, "max_price": 4000, "effect": "связь с волей, доход+100%"},
    {"name": "💉 Стимулятор", "min_price": 300, "max_price": 1000, "effect": "здоровье+100, сила+20 на 24ч"},
    {"name": "🔐 Отмычка мастера", "min_price": 700, "max_price": 2500, "effect": "шанс побега+40%, можно открывать любые двери"},
    {"name": "🥷 Маскировочный костюм", "min_price": 900, "max_price": 3500, "effect": "невидимость для охраны 3ч"},
    {"name": "🧪 Яд", "min_price": 400, "max_price": 1500, "effect": "можно отравить врага (-50% здоровья)"},
    {"name": "💣 Взрывчатка", "min_price": 600, "max_price": 2200, "effect": "взорвать стену, побег+70%"}
]

# ===== ВИЗУАЛИЗАЦИЯ =====
PROGRESS_BAR_LENGTH = 10
HEALTH_BAR_LENGTH = 10

# ===== ИНВЕНТАРЬ =====
INVENTORY_SIZE = 15
SHOP_ITEMS_PER_PAGE = 6

ITEMS = {
    "knife": {
        "display": "🔪 Нож",
        "price": 150,
        "effect": "сила+5, драка+15%",
        "type": "buff",
        "buff": "knife_power",
        "duration": 3600,
        "consumable": False
    },
    "lighter": {
        "display": "🔥 Зажигалка",
        "price": 20,
        "effect": "разжечь огонь",
        "type": "tool",
        "consumable": False
    },
    "radio": {
        "display": "📻 Радио",
        "price": 100,
        "effect": "проигрывать музыку и видео по ссылкам",
        "type": "tool",
        "consumable": False  # Не тратится при использовании
    },
    "cards": {
        "display": "🎴 Карты",
        "price": 30,
        "effect": "играть в камере",
        "type": "tool",
        "consumable": False
    },
    "book": {
        "display": "📚 Книга",
        "price": 15,
        "effect": "опыт+25%",
        "type": "exp",
        "exp_multiplier": 0.25,
        "consumable": True
    },
    "medicine": {
        "display": "💊 Лекарство",
        "price": 45,
        "effect": "здоровье+30",
        "type": "heal",
        "heal": 30,
        "consumable": True
    },
    "canned_food": {
        "display": "🍖 Консервы",
        "price": 25,
        "effect": "здоровье+15, энергия+10",
        "type": "heal",
        "heal": 15,
        "consumable": True
    },
    "chain": {
        "display": "⛓️ Цепь",
        "price": 80,
        "effect": "статус+3, защита+5",
        "type": "buff",
        "buff": "protection",
        "duration": 5400,
        "consumable": False
    },
    "key": {
        "display": "🔑 Ключ",
        "price": 200,
        "effect": "побег+20%",
        "type": "buff",
        "buff": "escape_bonus",
        "duration": 3600,
        "consumable": True
    },
    "phone": {
        "display": "📱 Телефон",
        "price": 150,
        "effect": "доход+10%",
        "type": "buff",
        "buff": "income_bonus",
        "duration": 3600,
        "consumable": True
    },
    "bandage": {
        "display": "🩹 Бинт",
        "price": 10,
        "effect": "здоровье+10",
        "type": "heal",
        "heal": 10,
        "consumable": True
    },
    "moonshine": {
        "display": "🍾 Самогон",
        "price": 40,
        "effect": "здоровье-10, настроение+30",
        "type": "heal",
        "heal": -10,
        "consumable": True
    },
    "crystal": {
        "display": "💎 Кристалл",
        "price": 300,
        "effect": "статус+5, продать дорого",
        "type": "authority",
        "authority": 5,
        "consumable": True
    },
    "lockpick": {
        "display": "🛠️ Отмычка",
        "price": 120,
        "effect": "побег+15%",
        "type": "buff",
        "buff": "escape_bonus",
        "duration": 3600,
        "consumable": True
    },
    "compass": {
        "display": "🧭 Компас",
        "price": 90,
        "effect": "найти путь, побег+10%",
        "type": "buff",
        "buff": "luck",
        "duration": 3600,
        "consumable": True
    }
}

# ===== КАМЕРЫ =====
MAX_CELL_MATES = 1  # Только 1 сокамерник (всего 2 человека в камере)
CELL_BULLY_MIN_RANK = 6
CELL_BULLY_REQUIRES_KNIFE = True
CELL_BULLY_MUTE_TIME = 1800  # 30 минут

# ===== РП СИСТЕМА И СОБЫТИЯ =====
RP_EVENTS = [
    ("Нашел тайник", "positive", {"cigarettes": (10, 50)}),
    ("Подрался с сокамерником", "negative", {"health": (-20, -5), "authority": (-5, -2)}),
    ("Помог новичку", "positive", {"authority": (5, 15), "exp": (5, 10)}),
    ("Участвовал в бунте", "mixed", {"cigarettes": (20, 80), "health": (-30, -10), "authority": (10, 25)}),
    ("Выиграл в карты", "positive", {"cigarettes": (15, 40)}),
    ("Попал под раздачу", "negative", {"cigarettes": (-30, -10), "health": (-15, -5), "authority": (-10, -3)}),
    ("Заработал уважение", "positive", {"authority": (8, 20)}),
    ("Потерял вещь", "negative", {"item_loss": True}),
    ("Получил передачку", "positive", {"item_gain": True}),
    ("Попал в карцер", "negative", {"cigarettes": (-40, -20), "authority": (-20, -8), "mute": (300, 900)}),
    ("Нашел спрятанный алкоголь", "mixed", {"health": (-5, -2), "cigarettes": (5, 15)}),
    ("Помог охране", "positive", {"authority": (3, 10), "exp": (5, 15)}),
    ("Потерял лицо перед блатными", "negative", {"authority": (-25, -10), "exp": (-10, -5)}),
    ("Получил повышение от воров", "positive", {"authority": (20, 40), "exp": (15, 30)}),
    ("Сдал стукача", "mixed", {"authority": (15, 30), "cigarettes": (-20, -5)})
]

# Бафы/дебафы от событий
EVENT_BUFFS = {
    "work_bonus": {"multiplier": 1.5, "duration": 3600, "desc": "💼 Бонус к работе"},
    "crime_bonus": {"multiplier": 1.3, "duration": 3600, "desc": "🎲 Бонус к авантюрам"},
    "health_regen": {"regen": 2, "duration": 7200, "desc": "❤️ Ускоренная регенерация"},
    "protection": {"reduction": 0.5, "duration": 5400, "desc": "🛡️ Защита от потерь"},
    "luck": {"chance": 15, "duration": 3600, "desc": "🍀 Удача"},
    "income_bonus": {"multiplier": 1.1, "duration": 3600, "desc": "📈 Доход +10%"},
    "knife_power": {"power": 5, "duration": 3600, "desc": "🔪 Сила в драках +5"},
    "escape_bonus": {"chance": 20, "duration": 3600, "desc": "🏃 Шанс побега +20%"},
    
    # Бунт
    "riot_work_block": {"duration": 3600, "desc": "🚫 Работа недоступна"},
    "riot_crime_penalty": {"multiplier": 1.2, "duration": 7200, "desc": "⚠️ Авантюры опаснее (x1.2)"},
    "riot_carcer_chance": {"chance": 30, "duration": 7200, "desc": "⛓️ Шанс карцера +30%"},
    
    # Эпидемия
    "epidemic_heal_cost": {"multiplier": 1.5, "duration": 7200, "desc": "💊 Лечение дороже (x1.5)"},
    "epidemic_regen": {"regen": 0.5, "duration": 7200, "desc": "🐌 Регенерация -50%"},
    "epidemic_infection": {"chance": 15, "duration": 7200, "desc": "🤒 Шанс заражения +15%"},
    
    # Поставка еды
    "food_work_bonus": {"multiplier": 1.2, "duration": 7200, "desc": "🍞 Работа +20%"},
    "food_resource_bonus": {"multiplier": 1.5, "duration": 7200, "desc": "📦 Ресурсы +50%"},
    "food_shop_discount": {"discount": 0.3, "duration": 7200, "desc": "🏪 Скидка на еду 30%"},
    
    # Рейд охраны
    "raid_item_loss": {"chance": 25, "duration": 3600, "desc": "📦 Потеря предметов +25%"},
    "raid_cigarette_loss": {"percent": (5, 15), "duration": 3600, "desc": "🚬 Конфискация 5-15%"},
    "raid_carcer_penalty": {"multiplier": 1.5, "duration": 7200, "desc": "⛓️ Карцер +50%"},
    
    # Чёрный рынок
    "blackmarket_items": {"unlock": True, "duration": 7200, "desc": "🔓 Редкие товары"},
    "blackmarket_discount": {"discount": 0.2, "duration": 7200, "desc": "💰 Скидка 20% на оружие/наркотики"},
    "blackmarket_tax": {"multiplier": 1.05, "duration": 7200, "desc": "💸 Налог +5%"},
    
    # Инфляция
    "inflation_shop": {"multiplier": 1.5, "duration": 10800, "desc": "📈 Цены в магазине +50%"},
    "inflation_salary": {"multiplier": 1.3, "duration": 10800, "desc": "💰 Зарплаты +30%"},
    "inflation_crime": {"multiplier": 1.2, "duration": 10800, "desc": "🎲 Авантюры +20%"},
    
    # Бандитские
    "gang_war_damage": {"multiplier": 1.1, "duration": 14400, "desc": "⚔️ Урон в войнах +10%"},
    "gang_treasury_tax": {"percent": 5, "duration": 14400, "desc": "💀 Блатная казна -5%"},
    "gang_no_heal": {"block": True, "duration": 14400, "desc": "🏥 Лечение в лазарете запрещено"},
    
    "gang_influence_bonus": {"multiplier": 1.2, "duration": 86400, "desc": "👑 Влияние +20%"},
    "gang_leader_tax": {"percent": 10, "duration": 86400, "desc": "👤 Главари теряют 10% авторитета"},
    "gang_join_free": {"free": True, "duration": 86400, "desc": "🚪 Вступление без проверки ранга"},
    
    "territory_capture_bonus": {"multiplier": 1.3, "duration": 21600, "desc": "🏴 Захват территорий +30%"},
    "territory_defense_penalty": {"multiplier": 0.9, "duration": 21600, "desc": "🛡️ Защита -10%"},
    "gang_maintenance_tax": {"multiplier": 1.2, "duration": 21600, "desc": "💰 Содержание банд +20%"},
    
    # Редкие
    "escape_cells": {"duration": 43200, "desc": "🚪 Все вышли из камер"},
    "escape_no_maintenance": {"duration": 86400, "desc": "🏚️ Камеры не обслуживаются"},
    "escape_tax": {"multiplier": 1.1, "duration": 43200, "desc": "💸 Налог +10%"},
    
    "amnesty_carcer": {"duration": 86400, "desc": "🔓 Карцер пуст"},
    "amnesty_authority": {"bonus": 10, "duration": 86400, "desc": "👑 Авторитет +10 всем"},
    "amnesty_no_fines": {"duration": 86400, "desc": "✅ Штрафы отменены"},
    
    "omons_cigarettes": {"percent": 20, "desc": "🚬 Конфискация 20%"},
    "omons_items": {"chance": 30, "desc": "📦 Потеря предметов 30%"},
    "omons_gang_level": {"loss": 1, "desc": "📉 Банды теряют уровень"}
}

EVENT_DEBUFFS = {
    "weakness": {"multiplier": 0.7, "duration": 3600, "desc": "💪 Слабость"},
    "bad_luck": {"chance": -20, "duration": 3600, "desc": "☠️ Неудача"},
    "sickness": {"regen": -3, "duration": 7200, "desc": "🤒 Болезнь"},
    "paranoia": {"reduction": 1.5, "duration": 5400, "desc": "😱 Паранойя"},
    "exhaustion": {"work_penalty": 0.5, "duration": 7200, "desc": "😫 Истощение"}
}

# ===== АДМИНЫ =====
ADMIN_IDS = [123456789, 1682564041]

# ===== СИСТЕМА НАКАЗАНИЙ =====
MAX_MUTE_MINUTES = 1440
SEARCH_CONFISCATION_PERCENT = (10, 50)

# ===== ГЛОБАЛЬНЫЕ СОБЫТИЯ =====
GLOBAL_EVENT_COOLDOWN = 21600

# ===== СИСТЕМА ПРИГЛАШЕНИЙ В ЧАТЕ =====
CHAT_INVITATION_EXPIRE = 300  # 5 минут
INVITATION_MESSAGE_TEMPLATE = """
👥 <b>ПРИГЛАШЕНИЕ В КОМНАТУ</b>

<b>{from_name}</b> приглашает {target_mention} в свою камеру!

🚪 <b>Номер камеры:</b> №{cell_number}
💰 <b>Состояние:</b> {cigarettes}🚬
🏷 <b>Ранг:</b> {rank}
👑 <b>Авторитет:</b> {authority}

Приглашение действует 5 минут
"""

# ===== МИНИ-ИГРЫ =====
MINI_GAMES = {
    "dice": {
        "name": "🎲 Кости",
        "min_bet": 10,
        "max_bet": 1000,
        "description": "Бросок кубиков против бота. Выигрыш 2x при победе, ничья - возврат ставки",
        "command": "кости"
    },
    "slots": {
        "name": "🎰 Слоты",
        "min_bet": 5,
        "max_bet": 500,
        "description": "Классические игровые автоматы с тремя барабанами. Джекпот x50!",
        "command": "слоты"
    },
    "roulette": {
        "name": "🎡 Русская рулетка",
        "min_bet": 50,
        "max_bet": 5000,
        "description": "Заряди один патрон в барабан. Шанс выжить 5/6! Выигрыш x5",
        "command": "рулетка"
    },
    "coin": {
        "name": "🪙 Орёл и решка",
        "min_bet": 10,
        "max_bet": 1000,
        "description": "Просто угадай сторону монеты. Шанс 50%, выигрыш x2",
        "command": "монета"
    },
    "dice_duel": {
        "name": "⚔️ Дуэль на костях",
        "min_bet": 20,
        "max_bet": 2000,
        "description": "Брось вызов другому игроку! Победитель забирает ставку",
        "command": "дуэль"
    },
    "blackjack": {
        "name": "🃏 Блэкджек",
        "min_bet": 20,
        "max_bet": 2000,
        "description": "Набери 21 очко, но не переборщи",
        "command": "блэкджек"
    }
}

# ===== ДРАКИ В КАМЕРЕ =====
CELL_FIGHT_MIN_HEALTH = 20  # Минимальное здоровье для драки
CELL_FIGHT_COOLDOWN = 2400  # 40 минут КД между драками в секундах

# ===== СЛОТЫ КОМБИНАЦИИ =====
SLOTS_COMBINATIONS = {
    "777": {"multiplier": 50, "chance": 1},
    "🔔🔔🔔": {"multiplier": 25, "chance": 2},
    "🍒🍒🍒": {"multiplier": 10, "chance": 5},
    "⭐⭐⭐": {"multiplier": 8, "chance": 8},
    "💎💎💎": {"multiplier": 5, "chance": 10},
    "🍀🍀🍀": {"multiplier": 3, "chance": 15},
    "7XX": {"multiplier": 2, "chance": 30},
    "🍒🍒X": {"multiplier": 1.5, "chance": 40},
    "🔔🔔X": {"multiplier": 1.2, "chance": 50}
}

# ===== ДОПОЛНИТЕЛЬНЫЕ СОБЫТИЯ =====
RP_EVENTS.extend([
    ("Нашёл заначку", "positive", {"cigarettes": (20, 80), "item_gain": True}),
    ("Поймали на краже", "negative", {"cigarettes": (-50, -20), "authority": (-15, -5), "health": (-10, -5)}),
    ("Вступился за слабого", "positive", {"authority": (10, 25), "health": (-5, -2)}),
    ("Налётчик", "mixed", {"cigarettes": (30, 100), "health": (-20, -10), "authority": (5, 15)}),
    ("Поднялся в масти", "positive", {"authority": (20, 40), "exp": (30, 60)}),
    ("Опустили", "negative", {"authority": (-30, -15), "rank": -1}),
    ("Выиграл в кости", "positive", {"cigarettes": (15, 60)}),
    ("Проигрался в пух и прах", "negative", {"cigarettes": (-80, -30)}),
    ("Подружился с авторитетом", "positive", {"authority": (15, 30), "protection": True}),
    ("Попал в разборку", "negative", {"health": (-40, -20), "cigarettes": (-30, -10)}),
])

# ===== НОВАЯ ЭКОНОМИЧЕСКАЯ СИСТЕМА =====

# Типы ресурсов
RESOURCE_TYPES = ["boards", "food", "books", "vegetables", "tools"]

# Базовые цены ресурсов (за единицу)
RESOURCE_BASE_PRICES = {
    "boards": 10,      # доски
    "food": 12,        # еда
    "books": 8,        # книги
    "vegetables": 15,  # овощи
    "tools": 20        # инструменты
}

# Соответствие работ ресурсам
WORK_TO_RESOURCE = {
    "work_kitchen": "food",
    "work_sawmill": "boards",
    "work_library": "books",
    "work_field": "vegetables",
    "work_workshop": "tools"
}

# Начальные балансы казён
DISTRICT_START = 500_000  # округ стартует с 500к

# За каждого нового игрока:
# - округ получает 50_000
# - из этих 50_000: 10_000 идёт в тюрьму, 1_000 в блатную, остальное остаётся в округе
PRISON_PER_NEW_USER = 10_000    # сколько тюрьма получает за нового игрока
BLATNAYA_PER_NEW_USER = 1_000   # сколько блатная получает за нового игрока
DISTRICT_PER_NEW_USER = 39_000  # сколько остаётся округу (50к - 10к - 1к)

PRISON_START = 50_000  # стартовый капитал тюрьмы (не считая новых игроков)
GAME_START = 10_000    # стартовый капитал игровой казны
GAME_PER_ACTIVE_USER = 1_000  # дополнительно за каждого активного игрока
BLATNAYA_START = 10_000  # стартовый капитал блатной казны

# Процентные ставки для фондов тюрьмы (от казны тюрьмы)
SALARY_PERCENT = 0.2    # 20% на зарплаты
SHOP_PERCENT = 0.4      # 40% на закупку товаров для магазина
BONUS_PERCENT = 0.1     # 10% на ежедневные бонусы
RESERVE_PERCENT = 0.3   # 30% резерв

# Расходы на содержание
CELL_MAINTENANCE_COST = 5_000  # сигарет за камеру в день
CELL_BOARDS_REQUIRED = 2       # досок на камеру в день

GANG_BASE_COST = 3_000         # базовая стоимость банды в день
GANG_PER_MEMBER_COST = 1_000   # дополнительно за каждого участника сверх лидера

# ===== ИНФЛЯЦИЯ =====
INFLATION_DENOMINATOR = 500_000  # общая денежная масса делится на это число

INFLATION_IMPACT = {
    "work": 0.5,
    "crime": 0.7,
    "shop": 1.0,
    "daily": 0.3,
    "auction": 1.0,
    "heal": 0.2
}

MIN_WORK_REWARD = 5
MAX_WORK_REWARD = 50

MIN_CRIME_REWARD = 30
MAX_CRIME_REWARD = 300

MIN_DAILY_REWARD = 20
MAX_DAILY_REWARD = 200

MIN_HEAL_COST = 5
MAX_HEAL_COST = 50

# Коэффициенты влияния блатной казны на авантюры
BLAT_COEFF_MIN = 0.7
BLAT_COEFF_MAX = 1.5
BLAT_NORMALIZER = 50_000

# Прогрессивная шкала налогов
TAX_BRACKETS = [
    (1000, 0.05),
    (10000, 0.08),
    (100000, 0.13),
    (float('inf'), 0.20)
]

TAX_TO_GAME_PERCENT = 0.2
TAX_TO_PRISON_PERCENT = 0.8

# Целевой уровень казны тюрьмы для дотации
PRISON_TARGET_BASE = 50_000
PRISON_TARGET_PER_PRISONER = 10_000

# Целевой уровень игровой казны
GAME_TARGET_BASE = 10_000
GAME_TARGET_PER_ACTIVE = 1_000

# Лимиты округа
DISTRICT_LIMIT_MULTIPLIER = 10
DISTRICT_LIMIT_DEFAULT_AVG = 1

STATE_RESALE_MARKUP = 0.01
RESERVE_TRANSFER_THRESHOLD = 0.3

# ===== МАГАЗИН И ТОВАРЫ =====
SHOP_AVAILABLE_ITEMS = [
    "knife",
    "lighter",
    "radio",
    "cards",
    "book",
    "medicine",
    "canned_food",
    "chain",
    "bandage",
    "moonshine",
    "crystal",
]

SHOP_DEMAND_FACTOR = 0.7

# ===== ГЛОБАЛЬНЫЕ СОБЫТИЯ (НОВЫЕ) =====
GLOBAL_EVENTS = [
    {"name": "Бунт", "func": "event_riot", "weight": 10, "min_gangs": 0},
    {"name": "Эпидемия", "func": "event_epidemic", "weight": 10, "min_gangs": 0},
    {"name": "Поставка еды", "func": "event_food_supply", "weight": 10, "min_gangs": 0},
    {"name": "Рейд охраны", "func": "event_guard_raid", "weight": 10, "min_gangs": 0},
    {"name": "Чёрный рынок", "func": "event_black_market", "weight": 8, "min_gangs": 0},
    {"name": "Инфляция", "func": "event_inflation", "weight": 8, "min_gangs": 0},
    {"name": "Бандитская разборка", "func": "event_gang_fight", "weight": 6, "min_gangs": 2},
    {"name": "Воровской сход", "func": "event_gang_meeting", "weight": 5, "min_gangs": 1},
    {"name": "Передел территорий", "func": "event_territory_war", "weight": 5, "min_gangs": 2},
    {"name": "Побег", "func": "event_escape", "weight": 2, "min_gangs": 0},
    {"name": "Амнистия", "func": "event_amnesty", "weight": 2, "min_gangs": 0},
    {"name": "Налёт ОМОН", "func": "event_omon", "weight": 1, "min_gangs": 0},
]

EVENT_DURATIONS = {
    "riot": 7200,
    "epidemic": 7200,
    "food_supply": 7200,
    "guard_raid": 3600,
    "black_market": 7200,
    "inflation": 10800,
    "gang_fight": 14400,
    "gang_meeting": 86400,
    "territory_war": 21600,
    "escape": 43200,
    "amnesty": 86400,
    "omon": 0,
}

# ===== РАДИО И МЕДИА =====
SUPPORTED_DOMAINS = [
    'spotify.com',
    'open.spotify.com',
    'youtube.com',
    'youtu.be',
    'tiktok.com',
    'vm.tiktok.com',
    'soundcloud.com',
    'bandcamp.com',
    'vimeo.com',
    'dailymotion.com'
]

# Путь к базе данных (можно задать через переменную окружения)
import os
DB_PATH = os.environ.get('DB_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), "prison.db"))
