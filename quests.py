import random
import time
import json
import logging
from config import *
from utils import now, format_number, get_progress_bar
from telebot import types

logger = logging.getLogger(__name__)

class QuestSystem:
    def __init__(self, db):
        self.db = db
        self._init_quests_tables()
        self.bot = None  # будет установлен из main

    def set_bot(self, bot):
        """Устанавливает экземпляр бота для отправки уведомлений"""
        self.bot = bot

    def get_user_mention(self, user_id, chat_id):
        """Создаёт упоминание пользователя по его ID"""
        user = self.db.get_user(user_id, chat_id)
        if user:
            name = user['name']
            return f"<a href='tg://user?id={user_id}'>{name}</a>"
        return f"ID:{user_id}"

    def _init_quests_tables(self):
        """Создаёт таблицы и заполняет шаблоны квестов, если их нет"""
        with self.db.transaction() as conn:
            # Таблица для обычных квестов
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quests (
                    quest_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quest_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    target_count INTEGER NOT NULL,
                    reward_cigarettes INTEGER DEFAULT 0,
                    reward_exp INTEGER DEFAULT 0,
                    reward_authority INTEGER DEFAULT 0,
                    reward_item_key TEXT DEFAULT NULL,
                    is_daily BOOLEAN DEFAULT 0,
                    is_repeatable BOOLEAN DEFAULT 0,
                    cooldown_hours INTEGER DEFAULT 0
                )
            """)

            # Таблица для прогресса обычных квестов
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_quests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    chat_id INTEGER,
                    quest_id INTEGER,
                    progress INTEGER DEFAULT 0,
                    completed BOOLEAN DEFAULT 0,
                    claimed BOOLEAN DEFAULT 0,
                    completed_at INTEGER DEFAULT 0,
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE,
                    FOREIGN KEY (quest_id) REFERENCES quests(quest_id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_quests_user ON user_quests(user_id, chat_id)")

            # Таблица для пула ежедневных квестов
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_quest_pool (
                    pool_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    target_count INTEGER NOT NULL,
                    reward_cigarettes INTEGER DEFAULT 0,
                    reward_exp INTEGER DEFAULT 0,
                    reward_authority INTEGER DEFAULT 0,
                    trigger_key TEXT,
                    weight INTEGER DEFAULT 10,
                    active BOOLEAN DEFAULT 1
                )
            """)

            # Таблица для ежедневных квестов пользователя
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_daily_quests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    chat_id INTEGER,
                    pool_id INTEGER,
                    progress INTEGER DEFAULT 0,
                    completed BOOLEAN DEFAULT 0,
                    claimed BOOLEAN DEFAULT 0,
                    assigned_date TEXT,
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE,
                    FOREIGN KEY (pool_id) REFERENCES daily_quest_pool(pool_id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_daily_quests ON user_daily_quests(user_id, chat_id, assigned_date)")

            # Заполняем таблицы начальными данными, если они пусты
            self._populate_initial_quests(conn)
            self._populate_daily_pool(conn)

    def _populate_initial_quests(self, conn):
        """Заполняет таблицу обычных квестов"""
        cur = conn.execute("SELECT COUNT(*) as cnt FROM quests")
        if cur.fetchone()['cnt'] > 0:
            logger.info("📊 Таблица quests уже заполнена")
            return

        templates = [
            # (type, name, description, target, reward_cigs, reward_exp, reward_auth)
            ('work', '💼 Трудяга', 'Выполни {count} работ', 3, 100, 50, 10),
            ('work', '💪 Ударник труда', 'Выполни {count} работ', 10, 300, 150, 30),
            ('crime', '🎲 Авантюрист', 'Соверши {count} удачных авантюр', 2, 150, 75, 20),
            ('crime', '🦹‍♂️ Махинатор', 'Соверши {count} удачных авантюр', 5, 400, 200, 50),
            ('fight', '🔪 Убийца', 'Одержи {count} побед в драках', 3, 200, 100, 30),
            ('fight', '🥊 Чемпион', 'Одержи {count} побед в драках', 10, 600, 300, 80),
            ('rich', '💰 Богач', 'Накопи {count} сигарет', 1000, 500, 150, 40),
            ('rich', '💎 Магнат', 'Накопи {count} сигарет', 5000, 2000, 500, 200),
            ('respected', '👑 Авторитет', 'Достигни {count} авторитета', 100, 300, 200, 50),
        ]

        for t in templates:
            conn.execute("""
                INSERT INTO quests 
                (quest_type, name, description, target_count, reward_cigarettes, reward_exp, reward_authority)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, t)
        
        logger.info(f"✅ Добавлено {len(templates)} обычных квестов")

    def _populate_daily_pool(self, conn):
        """Заполняет пул ежедневных квестов"""
        cur = conn.execute("SELECT COUNT(*) as cnt FROM daily_quest_pool")
        if cur.fetchone()['cnt'] > 0:
            logger.info("📊 Таблица daily_quest_pool уже заполнена")
            return

        templates = [
            # (name, description, target, reward_cigs, reward_exp, reward_auth, trigger_key, weight)
            ('🍳 Шеф-повар', 'Поработай на кухне {count} раза', 2, 60, 20, 5, 'work_kitchen', 10),
            ('📚 Библиотекарь', 'Поработай в библиотеке {count} раза', 2, 40, 30, 8, 'work_library', 10),
            ('⚒️ Мастер', 'Поработай в мастерской {count} раза', 2, 50, 25, 6, 'work_workshop', 10),
            ('🔪 Хладнокровный', 'Победи в {count} драках', 2, 80, 40, 15, 'fight_win', 8),
            ('🎲 Везунчик', 'Соверши {count} удачных авантюр', 2, 100, 50, 20, 'crime_success', 8),
            ('💰 Жадина', 'Заработай {count} сигарет', 300, 150, 30, 10, 'cigarettes_earned', 12),
            ('💪 Качок', 'Потрать {count} здоровья', 50, 70, 40, 12, 'health_lost', 8),
            ('👑 Авторитет', 'Заработай {count} авторитета', 30, 0, 100, 30, 'authority_gained', 6),
            ('🤝 Душа компании', 'Сыграй в карты {count} раза', 2, 50, 25, 8, 'cards_played', 8),
            ('🍵 Чифирист', 'Выпей чифир {count} раза', 2, 40, 20, 10, 'chifir_drunk', 6),
            ('🃏 Картёжник', 'Выиграй в карты {count} раз', 2, 70, 35, 12, 'cards_won', 7),
        ]

        for t in templates:
            conn.execute("""
                INSERT INTO daily_quest_pool 
                (name, description, target_count, reward_cigarettes, reward_exp, reward_authority, trigger_key, weight)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, t)
        
        logger.info(f"✅ Добавлено {len(templates)} ежедневных квестов в пул")

    # ========== МЕТОДЫ ДЛЯ ОБЫЧНЫХ КВЕСТОВ ==========

    def get_active_quests(self, user_id, chat_id):
        """Возвращает список активных квестов пользователя (все, включая завершённые)"""
        logger.info(f"🔍 get_active_quests: user={user_id}, chat={chat_id}")
        self._ensure_user_quests(user_id, chat_id)

        quests = self.db.execute("""
            SELECT q.*, uq.progress, uq.completed, uq.claimed, uq.id as user_quest_id
            FROM user_quests uq
            JOIN quests q ON uq.quest_id = q.quest_id
            WHERE uq.user_id = ? AND uq.chat_id = ?
            ORDER BY uq.completed ASC, q.quest_id
        """, (user_id, chat_id), fetch_all=True)
        
        logger.info(f"📊 Найдено {len(quests)} квестов для пользователя {user_id}")
        return quests

    def _ensure_user_quests(self, user_id, chat_id):
        """Гарантирует, что у пользователя есть записи по всем квестам"""
        logger.info(f"🔍 _ensure_user_quests: user={user_id}, chat={chat_id}")
        
        with self.db.transaction() as conn:
            quests = conn.execute("SELECT quest_id FROM quests").fetchall()
            added = 0
            for q in quests:
                exists = conn.execute("""
                    SELECT 1 FROM user_quests
                    WHERE user_id = ? AND chat_id = ? AND quest_id = ?
                """, (user_id, chat_id, q['quest_id'])).fetchone()
                if not exists:
                    conn.execute("""
                        INSERT INTO user_quests (user_id, chat_id, quest_id, progress, completed, claimed)
                        VALUES (?, ?, ?, 0, 0, 0)
                    """, (user_id, chat_id, q['quest_id']))
                    added += 1
            
            if added > 0:
                logger.info(f"✅ Добавлено {added} новых записей квестов для пользователя {user_id}")

    def update_progress(self, user_id, chat_id, quest_type, amount=1):
        """Обновляет прогресс по обычным квестам заданного типа"""
        logger.info(f"🔍 [quests] update_progress вызван: user={user_id}, type={quest_type}, amount={amount}")
        
        self._ensure_user_quests(user_id, chat_id)
        
        user = self.db.get_user(user_id, chat_id)
        if not user:
            logger.warning(f"❌ [quests] Пользователь {user_id} не найден")
            return

        with self.db.transaction() as conn:
            quests = conn.execute("""
                SELECT uq.id, uq.quest_id, uq.progress, q.target_count, q.name,
                       q.reward_cigarettes, q.reward_exp, q.reward_authority
                FROM user_quests uq
                JOIN quests q ON uq.quest_id = q.quest_id
                WHERE uq.user_id = ? AND uq.chat_id = ? AND q.quest_type = ? AND uq.completed = 0
            """, (user_id, chat_id, quest_type)).fetchall()

            logger.info(f"📊 [quests] Найдено активных квестов типа '{quest_type}': {len(quests)}")
            completed_quests = []

            for q in quests:
                new_progress = q['progress'] + amount
                completed = 1 if new_progress >= q['target_count'] else 0
                
                logger.info(f"🔄 [quests] Квест '{q['name']}': прогресс {q['progress']} -> {new_progress}, completed={completed}")
                
                conn.execute("""
                    UPDATE user_quests
                    SET progress = ?, completed = ?, completed_at = CASE WHEN ? THEN ? ELSE completed_at END
                    WHERE id = ?
                """, (new_progress, completed, completed, int(time.time()) if completed else 0, q['id']))

                if completed:
                    # Передаём conn в log_event, чтобы не создавать новую транзакцию
                    self.db.log_event(chat_id, user_id, "quest_complete",
                                      f"Quest {q['quest_id']} completed", conn=conn)
                    completed_quests.append(q)
            
            if not quests:
                logger.warning(f"⚠️ [quests] Нет активных квестов типа '{quest_type}' для пользователя {user_id}")

        # Отправляем уведомления ПОСЛЕ транзакции с упоминанием игрока
        for q in completed_quests:
            logger.info(f"✅ [quests] Квест '{q['name']}' выполнен!")
            if self.bot:
                try:
                    user_mention = self.get_user_mention(user_id, chat_id)
                    rewards = []
                    if q['reward_cigarettes']:
                        rewards.append(f"{q['reward_cigarettes']}🚬")
                    if q['reward_exp']:
                        rewards.append(f"{q['reward_exp']}⭐")
                    if q['reward_authority']:
                        rewards.append(f"{q['reward_authority']}👑")
                    
                    reward_text = ' + '.join(rewards) if rewards else "награда"
                    
                    msg = f"✅ {user_mention}, квест выполнен: {q['name']}\n"
                    msg += f"🎁 Награда: {reward_text}\n"
                    msg += f"📝 Забери награду в меню квестов!"
                    
                    self.bot.send_message(chat_id, msg, parse_mode='HTML')
                except Exception as e:
                    logger.error(f"Ошибка при отправке уведомления о выполнении квеста: {e}")

    def check_resource_quests(self, user_id, chat_id):
        """Проверяет квесты на накопление ресурсов (rich, respected)"""
        logger.info(f"🔍 check_resource_quests: user={user_id}")
        
        user = self.db.get_user(user_id, chat_id)
        if not user:
            return
        
        completed_quests = []
        
        with self.db.transaction() as conn:
            # Квесты на сигареты
            rich_quests = conn.execute("""
                SELECT uq.id, uq.progress, uq.completed, q.target_count, q.name,
                       q.reward_cigarettes, q.reward_exp, q.reward_authority
                FROM user_quests uq
                JOIN quests q ON uq.quest_id = q.quest_id
                WHERE uq.user_id = ? AND uq.chat_id = ? AND q.quest_type = 'rich' AND uq.completed = 0
            """, (user_id, chat_id)).fetchall()
            
            for q in rich_quests:
                new_progress = min(q['target_count'], user['cigarettes'])
                if new_progress != q['progress']:
                    completed = 1 if new_progress >= q['target_count'] else 0
                    conn.execute("""
                        UPDATE user_quests SET progress = ?, completed = ?, completed_at = CASE WHEN ? THEN ? ELSE completed_at END
                        WHERE id = ?
                    """, (new_progress, completed, completed, int(time.time()) if completed else 0, q['id']))
                    logger.info(f"📊 Квест rich обновлён: {q['progress']} -> {new_progress}")
                    
                    if completed:
                        # Передаём conn в log_event
                        self.db.log_event(chat_id, user_id, "quest_complete",
                                         f"Quest {q['id']} completed", conn=conn)
                        completed_quests.append(q)
            
            # Квесты на авторитет
            auth_quests = conn.execute("""
                SELECT uq.id, uq.progress, uq.completed, q.target_count, q.name,
                       q.reward_cigarettes, q.reward_exp, q.reward_authority
                FROM user_quests uq
                JOIN quests q ON uq.quest_id = q.quest_id
                WHERE uq.user_id = ? AND uq.chat_id = ? AND q.quest_type = 'respected' AND uq.completed = 0
            """, (user_id, chat_id)).fetchall()
            
            for q in auth_quests:
                new_progress = min(q['target_count'], user.get('authority', 0))
                if new_progress != q['progress']:
                    completed = 1 if new_progress >= q['target_count'] else 0
                    conn.execute("""
                        UPDATE user_quests SET progress = ?, completed = ?, completed_at = CASE WHEN ? THEN ? ELSE completed_at END
                        WHERE id = ?
                    """, (new_progress, completed, completed, int(time.time()) if completed else 0, q['id']))
                    logger.info(f"📊 Квест respected обновлён: {q['progress']} -> {new_progress}")
                    
                    if completed:
                        # Передаём conn в log_event
                        self.db.log_event(chat_id, user_id, "quest_complete",
                                         f"Quest {q['id']} completed", conn=conn)
                        completed_quests.append(q)

        # Отправляем уведомления ПОСЛЕ транзакции с упоминанием игрока
        for q in completed_quests:
            logger.info(f"✅ Квест '{q['name']}' выполнен!")
            if self.bot:
                try:
                    user_mention = self.get_user_mention(user_id, chat_id)
                    rewards = []
                    if q['reward_cigarettes']:
                        rewards.append(f"{q['reward_cigarettes']}🚬")
                    if q['reward_exp']:
                        rewards.append(f"{q['reward_exp']}⭐")
                    if q['reward_authority']:
                        rewards.append(f"{q['reward_authority']}👑")
                    
                    reward_text = ' + '.join(rewards) if rewards else "награда"
                    
                    msg = f"✅ {user_mention}, квест выполнен: {q['name']}\n"
                    msg += f"🎁 Награда: {reward_text}\n"
                    msg += f"📝 Забери награду в меню квестов!"
                    
                    self.bot.send_message(chat_id, msg, parse_mode='HTML')
                except Exception as e:
                    logger.error(f"Ошибка при отправке уведомления о выполнении квеста: {e}")

    def claim_reward(self, user_id, chat_id, user_quest_id):
        """Забрать награду за обычный квест"""
        logger.info(f"🔍 claim_reward: user={user_id}, quest_id={user_quest_id}")
        
        user = self.db.get_user(user_id, chat_id)
        if not user:
            return False, "❌ Пользователь не найден"

        with self.db.transaction() as conn:
            row = conn.execute("""
                SELECT uq.*, q.name, q.reward_cigarettes, q.reward_exp, q.reward_authority
                FROM user_quests uq
                JOIN quests q ON uq.quest_id = q.quest_id
                WHERE uq.id = ? AND uq.user_id = ? AND uq.chat_id = ?
            """, (user_quest_id, user_id, chat_id)).fetchone()

            if not row:
                return False, "❌ Квест не найден"
            if not row['completed']:
                return False, "❌ Квест ещё не выполнен"
            if row['claimed']:
                return False, "❌ Награда уже получена"

            updates = {}
            reward_text = []
            
            if row['reward_cigarettes']:
                updates['cigarettes'] = user['cigarettes'] + row['reward_cigarettes']
                reward_text.append(f"{row['reward_cigarettes']}🚬")
            if row['reward_exp']:
                updates['exp'] = user['exp'] + row['reward_exp']
                reward_text.append(f"{row['reward_exp']}⭐")
            if row['reward_authority']:
                updates['authority'] = user.get('authority', 0) + row['reward_authority']
                reward_text.append(f"{row['reward_authority']}👑")

            if updates:
                self.db.update_user(user_id, chat_id, conn=conn, **updates)

            conn.execute("UPDATE user_quests SET claimed = 1 WHERE id = ?", (row['id'],))
            # Передаём conn в log_event
            self.db.log_event(chat_id, user_id, "quest_reward", f"Claimed quest {row['name']}", conn=conn)

        logger.info(f"✅ Награда получена: {', '.join(reward_text)}")
        
        # Отправляем уведомление о получении награды с упоминанием игрока
        if self.bot:
            try:
                user_mention = self.get_user_mention(user_id, chat_id)
                msg = f"🎁 {user_mention}, награда за квест '{row['name']}' получена!\n"
                msg += f"💰 Получено: {', '.join(reward_text)}"
                self.bot.send_message(chat_id, msg, parse_mode='HTML')
            except Exception as e:
                logger.error(f"Ошибка при отправке уведомления о награде: {e}")
        
        return True, f"✅ Награда получена: {', '.join(reward_text)}"

    # ========== МЕТОДЫ ДЛЯ ЕЖЕДНЕВНЫХ КВЕСТОВ ==========

    def get_user_daily_quests(self, user_id, chat_id):
        """
        Возвращает ровно 3 ежедневных квеста для пользователя на сегодня.
        Если квестов меньше – добавляет новые, если больше – удаляет лишние.
        """
        logger.info(f"🔍 get_user_daily_quests: user={user_id}, chat={chat_id}")
        today = time.strftime("%Y-%m-%d")

        with self.db.transaction() as conn:
            # 1. Удаляем все квесты пользователя не за сегодня
            conn.execute(
                "DELETE FROM user_daily_quests WHERE user_id = ? AND chat_id = ? AND assigned_date != ?",
                (user_id, chat_id, today)
            )

            # 2. Получаем текущие квесты за сегодня
            existing = conn.execute(
                "SELECT id, pool_id FROM user_daily_quests WHERE user_id = ? AND chat_id = ? AND assigned_date = ?",
                (user_id, chat_id, today)
            ).fetchall()
            existing_count = len(existing)

            # 3. Если меньше 3 – добавляем недостающие
            if existing_count < 3:
                needed = 3 - existing_count
                # Получаем активные квесты из пула
                pool = conn.execute(
                    "SELECT * FROM daily_quest_pool WHERE active = 1"
                ).fetchall()
                if pool:
                    # Исключаем уже имеющиеся типы (чтобы не было дубликатов одного типа)
                    existing_pool_ids = [e['pool_id'] for e in existing]
                    available = [q for q in pool if q['pool_id'] not in existing_pool_ids]
                    if len(available) < needed:
                        # Если не хватает уникальных, берём любые (возможны дубликаты)
                        available = pool
                    selected = self._weighted_random_choices(available, k=needed)
                    for quest in selected:
                        conn.execute(
                            "INSERT INTO user_daily_quests (user_id, chat_id, pool_id, progress, completed, claimed, assigned_date) VALUES (?, ?, ?, 0, 0, 0, ?)",
                            (user_id, chat_id, quest['pool_id'], today)
                        )
                    logger.info(f"✅ Добавлено {len(selected)} новых ежедневных квестов")

            # 4. Если больше 3 – удаляем лишние (на всякий случай, но такого быть не должно)
            elif existing_count > 3:
                # Оставляем только первые 3 (по id)
                ids_to_keep = [e['id'] for e in existing[:3]]
                placeholders = ','.join(['?'] * len(ids_to_keep))
                conn.execute(
                    f"DELETE FROM user_daily_quests WHERE user_id = ? AND chat_id = ? AND assigned_date = ? AND id NOT IN ({placeholders})",
                    (user_id, chat_id, today, *ids_to_keep)
                )
                logger.info(f"✂️ Удалено лишних ежедневных квестов: {existing_count - 3}")

        # 5. Возвращаем финальный список (уже без транзакции)
        quests = self.db.execute("""
            SELECT udq.*, p.name, p.description, p.target_count, p.trigger_key,
                   p.reward_cigarettes, p.reward_exp, p.reward_authority
            FROM user_daily_quests udq
            JOIN daily_quest_pool p ON udq.pool_id = p.pool_id
            WHERE udq.user_id = ? AND udq.chat_id = ? AND udq.assigned_date = ?
            ORDER BY udq.completed, udq.id
        """, (user_id, chat_id, today), fetch_all=True)

        logger.info(f"📊 Итоговое количество ежедневных квестов: {len(quests)}")
        return quests

    def _weighted_random_choices(self, items, k=3):
        """Выбирает k случайных элементов с учётом веса"""
        if not items:
            return []
        
        items_copy = list(items)
        weights_copy = [item['weight'] for item in items_copy]
        selected = []
        
        for _ in range(min(k, len(items_copy))):
            if not items_copy:
                break
            total = sum(weights_copy)
            if total == 0:
                # Если все веса нулевые, выбираем равномерно
                chosen_idx = random.randrange(len(items_copy))
            else:
                probs = [w / total for w in weights_copy]
                chosen_idx = random.choices(range(len(items_copy)), weights=probs, k=1)[0]
            
            selected.append(items_copy.pop(chosen_idx))
            weights_copy.pop(chosen_idx)
        
        return selected

    def update_daily_progress(self, user_id, chat_id, trigger_key, amount=1):
        """Обновляет прогресс ежедневных квестов по триггеру"""
        logger.info(f"🔍 [quests] update_daily_progress: user={user_id}, trigger={trigger_key}, amount={amount}")
        
        today = time.strftime("%Y-%m-%d")
        completed_quests = []
        
        with self.db.transaction() as conn:
            # Обновляем прогресс
            updated = conn.execute("""
                UPDATE user_daily_quests
                SET progress = progress + ?
                WHERE user_id = ? AND chat_id = ? AND assigned_date = ? AND completed = 0
                AND pool_id IN (SELECT pool_id FROM daily_quest_pool WHERE trigger_key = ?)
            """, (amount, user_id, chat_id, today, trigger_key))
            
            logger.info(f"📊 [quests] Обновлено строк: {updated.rowcount}")
            
            # Получаем выполненные квесты
            completed = conn.execute("""
                SELECT udq.id, udq.progress, p.name, p.target_count,
                       p.reward_cigarettes, p.reward_exp, p.reward_authority
                FROM user_daily_quests udq
                JOIN daily_quest_pool p ON udq.pool_id = p.pool_id
                WHERE udq.user_id = ? AND udq.chat_id = ? AND udq.assigned_date = ? AND udq.completed = 0
                AND udq.progress >= p.target_count
            """, (user_id, chat_id, today)).fetchall()
            
            for q in completed:
                conn.execute("""
                    UPDATE user_daily_quests SET completed = 1 WHERE id = ?
                """, (q['id'],))
                
                logger.info(f"✅ [quests] Ежедневный квест выполнен: {q['name']}")
                completed_quests.append(q)
            
            if completed:
                logger.info(f"✅ [quests] Выполнено {len(completed)} ежедневных квестов!")

        # Отправляем уведомления ПОСЛЕ транзакции с упоминанием игрока
        for q in completed_quests:
            if self.bot:
                try:
                    user_mention = self.get_user_mention(user_id, chat_id)
                    rewards = []
                    if q['reward_cigarettes']:
                        rewards.append(f"{q['reward_cigarettes']}🚬")
                    if q['reward_exp']:
                        rewards.append(f"{q['reward_exp']}⭐")
                    if q['reward_authority']:
                        rewards.append(f"{q['reward_authority']}👑")
                    
                    reward_text = ' + '.join(rewards) if rewards else "награда"
                    
                    msg = f"⭐ {user_mention}, ежедневный квест выполнен: {q['name']}\n"
                    msg += f"🎁 Награда: {reward_text}\n"
                    msg += f"📝 Забери награду в меню квестов!"
                    
                    self.bot.send_message(chat_id, msg, parse_mode='HTML')
                except Exception as e:
                    logger.error(f"Ошибка при отправке уведомления о выполнении daily квеста: {e}")

    def claim_daily_reward(self, user_id, chat_id, user_daily_quest_id):
        """Забрать награду за ежедневный квест"""
        logger.info(f"🔍 claim_daily_reward: user={user_id}, daily_quest_id={user_daily_quest_id}")
        
        user = self.db.get_user(user_id, chat_id)
        if not user:
            return False, "❌ Пользователь не найден"
        
        with self.db.transaction() as conn:
            row = conn.execute("""
                SELECT udq.*, p.name, p.reward_cigarettes, p.reward_exp, p.reward_authority
                FROM user_daily_quests udq
                JOIN daily_quest_pool p ON udq.pool_id = p.pool_id
                WHERE udq.id = ? AND udq.user_id = ? AND udq.chat_id = ?
            """, (user_daily_quest_id, user_id, chat_id)).fetchone()
            
            if not row:
                return False, "❌ Квест не найден"
            if not row['completed']:
                return False, "❌ Квест ещё не выполнен"
            if row['claimed']:
                return False, "❌ Награда уже получена"
            
            updates = {}
            reward_text = []
            
            if row['reward_cigarettes']:
                updates['cigarettes'] = user['cigarettes'] + row['reward_cigarettes']
                reward_text.append(f"{row['reward_cigarettes']}🚬")
            if row['reward_exp']:
                updates['exp'] = user['exp'] + row['reward_exp']
                reward_text.append(f"{row['reward_exp']}⭐")
            if row['reward_authority']:
                updates['authority'] = user.get('authority', 0) + row['reward_authority']
                reward_text.append(f"{row['reward_authority']}👑")
            
            if updates:
                self.db.update_user(user_id, chat_id, conn=conn, **updates)
            
            conn.execute("UPDATE user_daily_quests SET claimed = 1 WHERE id = ?", (row['id'],))
            # Передаём conn в log_event
            self.db.log_event(chat_id, user_id, "daily_quest_reward", f"Claimed daily quest {row['name']}", conn=conn)
        
        logger.info(f"✅ Ежедневная награда получена: {', '.join(reward_text)}")
        
        # Отправляем уведомление о получении награды с упоминанием игрока
        if self.bot:
            try:
                user_mention = self.get_user_mention(user_id, chat_id)
                msg = f"🎁 {user_mention}, награда за ежедневный квест '{row['name']}' получена!\n"
                msg += f"💰 Получено: {', '.join(reward_text)}"
                self.bot.send_message(chat_id, msg, parse_mode='HTML')
            except Exception as e:
                logger.error(f"Ошибка при отправке уведомления о daily награде: {e}")
        
        return True, f"✅ Награда получена: {', '.join(reward_text)}"

    def reset_all_daily_quests(self):
        """
        Сбрасывает все ежедневные квесты.
        Вызывается автоматически в 00:00 из events.py
        """
        logger.info("🔄 Сброс всех ежедневных квестов...")
        with self.db.transaction() as conn:
            # Удаляем все записи о ежедневных квестах
            conn.execute("DELETE FROM user_daily_quests")
        logger.info("✅ Все ежедневные квесты сброшены. Новые будут созданы при следующем запросе.")
        return True
