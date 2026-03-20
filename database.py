import sqlite3
import threading
import time
import hashlib
import json
import logging
import os
from contextlib import contextmanager
from typing import Optional, Dict, List, Any, Tuple, Union
from datetime import datetime, timedelta
from functools import wraps

logger = logging.getLogger(__name__)

class DatabaseError(Exception):
    """Кастомное исключение для ошибок БД"""
    pass

def retry_on_lock(max_retries: int = 10, delay: float = 0.2):
    """Декоратор для повторных попыток при блокировке БД"""
    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(self, *args, **kwargs)
                except sqlite3.OperationalError as e:
                    if "database is locked" in str(e) and attempt < max_retries - 1:
                        time.sleep(delay * (2 ** attempt))
                        continue
                    raise
            return func(self, *args, **kwargs)
        return wrapper
    return decorator

class Database:
    """
    Профессиональная реализация базы данных с улучшенной обработкой блокировок.
    """

    BUSY_TIMEOUT = 30000
    CACHE_SIZE = 1000
    CACHE_TTL = 300
    SCHEMA_VERSION = 5  # Увеличиваем версию для новой экономики

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "prison.db")
        self._conn = None
        self._conn_lock = threading.RLock()
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._cache_lock = threading.RLock()
        self._shutdown_flag = False

        self.stats = {
            'queries': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'transactions': 0,
            'errors': 0
        }

        self._init_database()
        logger.info(f"✅ Database initialized at {self.db_path}")

    # ========== УПРАВЛЕНИЕ СОЕДИНЕНИЕМ ==========
    def _get_connection(self) -> sqlite3.Connection:
        with self._conn_lock:
            if self._conn is None:
                self._conn = self._create_connection()
            return self._conn

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            check_same_thread=False,
            timeout=30.0,
            isolation_level=None
        )

        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA busy_timeout = {self.BUSY_TIMEOUT}")
        conn.execute("PRAGMA cache_size = -20000")
        conn.execute("PRAGMA temp_store = MEMORY")

        conn.row_factory = self._dict_factory

        return conn

    @staticmethod
    def _dict_factory(cursor: sqlite3.Cursor, row: tuple) -> dict:
        return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}

    @contextmanager
    def connection(self):
        conn = self._get_connection()
        yield conn

    @contextmanager
    def transaction(self):
        conn = self._get_connection()
        try:
            with self._conn_lock:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
                self.stats['transactions'] += 1
        except Exception as e:
            try:
                conn.rollback()
            except:
                pass
            logger.error(f"Transaction error: {e}")
            raise DatabaseError(f"Transaction failed: {e}") from e

    # ========== ВСПОМОГАТЕЛЬНЫЙ МЕТОД ДЛЯ КЛЮЧА КЭША ==========
    def _make_cache_key(self, query: str, params: tuple) -> str:
        return hashlib.md5(f"{query}:{params}".encode()).hexdigest()

    # ========== ОСНОВНОЙ МЕТОД ВЫПОЛНЕНИЯ ЗАПРОСОВ ==========
    @retry_on_lock(max_retries=10)
    def execute(
        self,
        query: str,
        params: Union[dict, tuple, list] = None,
        fetch_one: bool = False,
        fetch_all: bool = False,
        conn: Optional[sqlite3.Connection] = None,
        use_cache: bool = True
    ) -> Optional[Union[dict, List[dict], int]]:
        self.stats['queries'] += 1
        is_select = query.strip().upper().startswith("SELECT")

        # Приводим params к tuple для консистентности
        if params is None:
            params_tuple = ()
        elif isinstance(params, dict):
            params_tuple = tuple(params.values())
        else:
            params_tuple = tuple(params)

        cache_key = None
        # Кэшируем только SELECT ... fetch_one, если разрешено use_cache и нет активного соединения
        if use_cache and is_select and fetch_one and params_tuple and conn is None:
            cache_key = self._make_cache_key(query, params_tuple)
            with self._cache_lock:
                if cache_key in self._cache:
                    result, ts = self._cache[cache_key]
                    if time.time() - ts < self.CACHE_TTL:
                        self.stats['cache_hits'] += 1
                        return result
                    else:
                        del self._cache[cache_key]
                self.stats['cache_misses'] += 1

        try:
            if conn is not None:
                cursor = conn.execute(query, params_tuple)
            else:
                with self._conn_lock:
                    cursor = self._get_connection().execute(query, params_tuple)

            if fetch_one:
                result = cursor.fetchone()
                # Если разрешено кэширование и есть ключ, сохраняем в кэш
                if use_cache and cache_key and result:
                    with self._cache_lock:
                        self._cache[cache_key] = (result, time.time())
                        if len(self._cache) > self.CACHE_SIZE:
                            oldest = min(self._cache.items(), key=lambda x: x[1][1])[0]
                            del self._cache[oldest]
                return result
            elif fetch_all:
                return cursor.fetchall()
            else:
                return cursor.lastrowid
        except sqlite3.Error as e:
            self.stats['errors'] += 1
            logger.error(f"Database error: {e}\nQuery: {query}\nParams: {params}")
            raise

    # ========== ИНИЦИАЛИЗАЦИЯ СХЕМЫ ==========
    def _init_database(self):
        self._create_tables()
        self._check_schema_version()

    def _create_tables(self):
        with self.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at INTEGER,
                    description TEXT
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER,
                    chat_id INTEGER,
                    name TEXT,
                    username TEXT DEFAULT '',
                    rank INTEGER DEFAULT 5,
                    exp INTEGER DEFAULT 0,
                    cigarettes INTEGER DEFAULT 50,
                    health INTEGER DEFAULT 100,
                    authority INTEGER DEFAULT 0,
                    gang_id INTEGER DEFAULT 0,
                    gang_rank TEXT DEFAULT 'рядовой',
                    mute_until INTEGER DEFAULT 0,
                    last_work INTEGER DEFAULT 0,
                    last_crime INTEGER DEFAULT 0,
                    last_event INTEGER DEFAULT 0,
                    last_heal INTEGER DEFAULT 0,
                    created INTEGER,
                    kills INTEGER DEFAULT 0,
                    deaths INTEGER DEFAULT 0,
                    cell_number INTEGER DEFAULT 0,
                    is_in_carcer INTEGER DEFAULT 0,
                    carcer_until INTEGER DEFAULT 0,
                    active_buffs TEXT DEFAULT '[]',
                    active_debuffs TEXT DEFAULT '[]',
                    buffs_until INTEGER DEFAULT 0,
                    zone INTEGER DEFAULT 1,
                    last_daily INTEGER DEFAULT 0,
                    last_login INTEGER DEFAULT 0,
                    last_seen INTEGER DEFAULT 0,
                    total_earned INTEGER DEFAULT 0,
                    total_spent INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, chat_id)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS gangs (
                    gang_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    name TEXT,
                    leader_id INTEGER,
                    cigarettes INTEGER DEFAULT 0,
                    created INTEGER,
                    wins INTEGER DEFAULT 0,
                    losses INTEGER DEFAULT 0,
                    member_limit INTEGER DEFAULT 10,
                    treasury_capacity INTEGER DEFAULT 10000,
                    level INTEGER DEFAULT 1,
                    description TEXT DEFAULT '',
                    experience INTEGER DEFAULT 0,
                    UNIQUE(chat_id, name)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS gang_diplomacy (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    gang1_id INTEGER,
                    gang2_id INTEGER,
                    relation_type TEXT DEFAULT 'neutral',
                    established INTEGER,
                    expires INTEGER,
                    UNIQUE(chat_id, gang1_id, gang2_id)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    item_name TEXT,
                    item_effect TEXT,
                    start_price INTEGER,
                    current_price INTEGER,
                    current_bidder INTEGER DEFAULT 0,
                    start_time INTEGER,
                    end_time INTEGER,
                    status TEXT DEFAULT 'active',
                    winner_id INTEGER DEFAULT 0
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS inventory (
                    user_id INTEGER,
                    chat_id INTEGER,
                    item_key TEXT,
                    quantity INTEGER DEFAULT 1,
                    PRIMARY KEY (user_id, chat_id, item_key),
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    from_user_id INTEGER,
                    to_user_id INTEGER,
                    amount INTEGER,
                    type TEXT,
                    timestamp INTEGER
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS events_log (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    user_id INTEGER,
                    event_type TEXT,
                    description TEXT,
                    timestamp INTEGER
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS cells (
                    cell_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    cell_number INTEGER,
                    user1_id INTEGER,
                    user2_id INTEGER,
                    leader_id INTEGER DEFAULT 0,
                    created INTEGER,
                    UNIQUE(chat_id, cell_number)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_invitations (
                    invite_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    message_id INTEGER,
                    from_user_id INTEGER,
                    from_user_name TEXT,
                    target_user_id INTEGER,
                    target_username TEXT,
                    target_name TEXT,
                    cell_id INTEGER,
                    cell_number INTEGER,
                    created INTEGER,
                    expires INTEGER,
                    status TEXT DEFAULT 'pending',
                    type TEXT DEFAULT 'invite',
                    FOREIGN KEY (cell_id) REFERENCES cells(cell_id) ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS mini_games (
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    user_id INTEGER,
                    game_type TEXT,
                    bet_amount INTEGER,
                    result TEXT,
                    win_amount INTEGER DEFAULT 0,
                    timestamp INTEGER,
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS statistics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    date TEXT,
                    active_users INTEGER DEFAULT 0,
                    total_transactions INTEGER DEFAULT 0,
                    total_cigarettes INTEGER DEFAULT 0,
                    created_at INTEGER
                )
            """)

            # ===== НОВЫЕ ТАБЛИЦЫ ДЛЯ ЭКОНОМИКИ (версия 5) =====
            
            # 1. Казны (4 типа)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS treasuries (
                    chat_id INTEGER,
                    type TEXT CHECK(type IN ('district', 'prison', 'game', 'blatskaya')),
                    balance INTEGER DEFAULT 0,
                    reserve INTEGER DEFAULT 0,  -- резерв только для district
                    updated_at INTEGER,
                    PRIMARY KEY (chat_id, type)
                )
            """)

            # 2. Склад ресурсов тюрьмы
            conn.execute("""
                CREATE TABLE IF NOT EXISTS warehouse (
                    chat_id INTEGER,
                    resource_key TEXT CHECK(resource_key IN ('boards', 'food', 'books', 'vegetables', 'tools')),
                    quantity INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, resource_key)
                )
            """)

            # 3. Динамические цены на ресурсы
            conn.execute("""
                CREATE TABLE IF NOT EXISTS resource_prices (
                    chat_id INTEGER,
                    resource_key TEXT,
                    price INTEGER DEFAULT 10,
                    updated_at INTEGER,
                    PRIMARY KEY (chat_id, resource_key)
                )
            """)

            # 4. Лимиты округа на закупку
            conn.execute("""
                CREATE TABLE IF NOT EXISTS district_limits (
                    limit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    resource_key TEXT,
                    chat_id INTEGER,
                    limit_amount INTEGER DEFAULT 0,
                    used_amount INTEGER DEFAULT 0,
                    period_date TEXT,
                    UNIQUE(resource_key, chat_id, period_date)
                )
            """)

            # 5. Магазин (товары с динамическими ценами)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS shop_items (
                    chat_id INTEGER,
                    item_key TEXT,
                    price INTEGER,
                    quantity INTEGER DEFAULT 0,
                    updated_at INTEGER,
                    PRIMARY KEY (chat_id, item_key)
                )
            """)

            # 6. Кулдауны (перенос из памяти в БД)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cooldowns (
                    user_id INTEGER,
                    chat_id INTEGER,
                    action_type TEXT,
                    last_used INTEGER,
                    PRIMARY KEY (user_id, chat_id, action_type)
                )
            """)

            # 7. Потребление ресурсов пользователями (для расчёта лимитов)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_resource_usage (
                    usage_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    chat_id INTEGER,
                    resource_key TEXT,
                    amount INTEGER DEFAULT 0,
                    period_date TEXT,
                    UNIQUE(user_id, chat_id, resource_key, period_date)
                )
            """)

            # 8. Лог операций с казнами (опционально, для отладки)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS treasury_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    treasury_type TEXT,
                    amount INTEGER,
                    reason TEXT,
                    timestamp INTEGER
                )
            """)

            # 9. Статистика по работам (для расчёта цен закупки)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS work_stats (
                    stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    work_type TEXT,
                    total_salary INTEGER DEFAULT 0,
                    total_resources INTEGER DEFAULT 0,
                    period_date TEXT,
                    UNIQUE(chat_id, work_type, period_date)
                )
            """)

            # ===== НОВАЯ ТАБЛИЦА ДЛЯ RPG СИСТЕМЫ =====
            conn.execute("""
                CREATE TABLE IF NOT EXISTS player_stats (
                    user_id INTEGER,
                    chat_id INTEGER,
                    strength INTEGER DEFAULT 10,
                    agility INTEGER DEFAULT 10,
                    endurance INTEGER DEFAULT 10,
                    charisma INTEGER DEFAULT 10,
                    influence INTEGER DEFAULT 10,
                    luck INTEGER DEFAULT 10,
                    PRIMARY KEY (user_id, chat_id),
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE
                )
            """)

            # Индексы для новых таблиц
            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_cooldowns_lookup ON cooldowns(user_id, chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_treasury_log_time ON treasury_log(timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_user_resource_period ON user_resource_usage(period_date)",
                "CREATE INDEX IF NOT EXISTS idx_district_limits_date ON district_limits(period_date)",
                "CREATE INDEX IF NOT EXISTS idx_work_stats_date ON work_stats(period_date)",
                "CREATE INDEX IF NOT EXISTS idx_treasuries_chat ON treasuries(chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_warehouse_chat ON warehouse(chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_player_stats_user ON player_stats(user_id, chat_id)",
            ]
            for idx in indexes:
                try:
                    conn.execute(idx)
                except sqlite3.Error as e:
                    logger.error(f"Error creating index: {e}")

            # Существующие индексы
            existing_indexes = [
                "CREATE INDEX IF NOT EXISTS idx_users_chat_id ON users(chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_users_rank ON users(rank)",
                "CREATE INDEX IF NOT EXISTS idx_users_cigarettes ON users(cigarettes)",
                "CREATE INDEX IF NOT EXISTS idx_users_authority ON users(authority)",
                "CREATE INDEX IF NOT EXISTS idx_users_gang_id ON users(gang_id)",
                "CREATE INDEX IF NOT EXISTS idx_gangs_chat_id ON gangs(chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_gangs_leader ON gangs(leader_id)",
                "CREATE INDEX IF NOT EXISTS idx_inventory_user ON inventory(user_id, chat_id)",
                "CREATE INDEX IF NOT EXISTS idx_transactions_chat ON transactions(chat_id, timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_cells_users ON cells(chat_id, user1_id, user2_id)",
                "CREATE INDEX IF NOT EXISTS idx_chat_invitations_expires ON chat_invitations(expires, status)",
                "CREATE INDEX IF NOT EXISTS idx_auctions_status ON auctions(status, end_time)",
                "CREATE INDEX IF NOT EXISTS idx_events_user ON events_log(user_id, timestamp)"
            ]
            for idx in existing_indexes:
                try:
                    conn.execute(idx)
                except sqlite3.Error as e:
                    logger.error(f"Error creating index: {e}")

            cur = conn.execute("SELECT COUNT(*) as cnt FROM schema_version")
            if cur.fetchone()['cnt'] == 0:
                conn.execute(
                    "INSERT INTO schema_version (version, applied_at, description) VALUES (?, ?, ?)",
                    (self.SCHEMA_VERSION, int(time.time()), "Initial schema")
                )

    def _check_schema_version(self):
        with self.transaction() as conn:
            cur = conn.execute("SELECT version FROM schema_version ORDER BY applied_at DESC LIMIT 1")
            row = cur.fetchone()
            current_version = row['version'] if row else 0
            if current_version < self.SCHEMA_VERSION:
                self._run_migrations(conn, current_version)

    def _run_migrations(self, conn: sqlite3.Connection, from_version: int):
        migrations = [
            self._migration_v1_to_v2,
            self._migration_v2_to_v3,
            self._migration_v3_to_v4,
            self._migration_v4_to_v5,
        ]
        for version, migration in enumerate(migrations, start=from_version + 1):
            if version <= self.SCHEMA_VERSION:
                logger.info(f"Running migration to version {version}")
                try:
                    migration(conn)
                    conn.execute(
                        "INSERT INTO schema_version (version, applied_at, description) VALUES (?, ?, ?)",
                        (version, int(time.time()), f"Migration to version {version}")
                    )
                    conn.commit()
                except sqlite3.OperationalError as e:
                    if "duplicate column name" in str(e).lower():
                        logger.warning(f"Migration {version} already applied")
                    else:
                        logger.error(f"Migration {version} failed: {e}")
                        raise

    def _migration_v1_to_v2(self, conn: sqlite3.Connection):
        try:
            conn.execute("ALTER TABLE users ADD COLUMN last_seen INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        try:
            conn.execute("ALTER TABLE users ADD COLUMN total_earned INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        try:
            conn.execute("ALTER TABLE users ADD COLUMN total_spent INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        try:
            conn.execute("ALTER TABLE gangs ADD COLUMN experience INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise

    def _migration_v2_to_v3(self, conn: sqlite3.Connection):
        try:
            conn.execute("ALTER TABLE cells ADD COLUMN leader_id INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        try:
            conn.execute("ALTER TABLE chat_invitations ADD COLUMN type TEXT DEFAULT 'invite'")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise

    def _migration_v3_to_v4(self, conn: sqlite3.Connection):
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='inventory'").fetchall()
        if not tables:
            return

        table_info = conn.execute("PRAGMA table_info(inventory)").fetchall()
        columns = [col['name'] for col in table_info]

        if 'item_name' in columns:
            logger.info("Migrating inventory from item_name to item_key...")

            name_to_key = {
                "🔪 нож": "knife",
                "🔥 зажигалка": "lighter",
                "📻 радио": "radio",
                "🎴 карты": "cards",
                "📚 книга": "book",
                "💊 лекарство": "medicine",
                "🍖 консервы": "canned_food",
                "⛓️ цепь": "chain",
                "🔑 ключ": "key",
                "📱 телефон": "phone",
                "🩹 бинт": "bandage",
                "🍾 самогон": "moonshine",
                "💎 кристалл": "crystal",
                "🛠️ отмычка": "lockpick",
                "🧭 компас": "compass",
                "нож": "knife",
                "зажигалка": "lighter",
                "радио": "radio",
                "карты": "cards",
                "книга": "book",
                "лекарство": "medicine",
                "консервы": "canned_food",
                "цепь": "chain",
                "ключ": "key",
                "телефон": "phone",
                "бинт": "bandage",
                "самогон": "moonshine",
                "кристалл": "crystal",
                "отмычка": "lockpick",
                "компас": "compass"
            }

            conn.execute("""
                CREATE TABLE inventory_new (
                    user_id INTEGER,
                    chat_id INTEGER,
                    item_key TEXT,
                    quantity INTEGER DEFAULT 1,
                    PRIMARY KEY (user_id, chat_id, item_key),
                    FOREIGN KEY (user_id, chat_id) REFERENCES users(user_id, chat_id) ON DELETE CASCADE
                )
            """)

            rows = conn.execute("SELECT user_id, chat_id, item_name, quantity FROM inventory").fetchall()
            migrated_count = 0
            skipped_count = 0
            
            for row in rows:
                old_name = row['item_name'].lower().strip()
                key = name_to_key.get(old_name)
                
                if not key:
                    for pattern, k in name_to_key.items():
                        if pattern in old_name or old_name in pattern:
                            key = k
                            break
                
                if key:
                    try:
                        conn.execute(
                            "INSERT INTO inventory_new (user_id, chat_id, item_key, quantity) VALUES (?, ?, ?, ?)",
                            (row['user_id'], row['chat_id'], key, row['quantity'])
                        )
                        migrated_count += 1
                    except sqlite3.IntegrityError:
                        conn.execute(
                            "UPDATE inventory_new SET quantity = quantity + ? WHERE user_id=? AND chat_id=? AND item_key=?",
                            (row['quantity'], row['user_id'], row['chat_id'], key)
                        )
                        migrated_count += 1
                else:
                    logger.warning(f"Unknown item name during migration: '{old_name}', skipping")
                    skipped_count += 1

            conn.execute("DROP TABLE inventory")
            conn.execute("ALTER TABLE inventory_new RENAME TO inventory")
            logger.info(f"Inventory migration completed. Migrated: {migrated_count}, Skipped: {skipped_count}")
        else:
            logger.info("Inventory already has new schema, skipping migration.")

    def _migration_v4_to_v5(self, conn: sqlite3.Connection):
        """Миграция до версии 5: добавление таблиц экономики и RPG"""
        logger.info("Running migration to version 5: adding economy tables and player_stats")
        
        # Таблицы уже создаются с IF NOT EXISTS в _create_tables,
        # поэтому просто логируем
        
        # Инициализация начальных данных для существующих чатов
        chats = conn.execute("SELECT DISTINCT chat_id FROM users").fetchall()
        for chat in chats:
            chat_id = chat['chat_id']
            
            # Инициализация казён для каждого чата
            treasuries = [
                (chat_id, 'prison', 0, 0),
                (chat_id, 'game', 0, 0),
                (chat_id, 'blatskaya', 0, 0),
            ]
            # Округ глобальный (chat_id = 0)
            treasuries.append((0, 'district', 0, 0))
            
            for treasury in treasuries:
                conn.execute("""
                    INSERT OR IGNORE INTO treasuries (chat_id, type, balance, reserve, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (treasury[0], treasury[1], treasury[2], treasury[3], int(time.time())))
            
            # Инициализация склада ресурсов
            from config import RESOURCE_TYPES
            for resource in RESOURCE_TYPES:
                conn.execute("""
                    INSERT OR IGNORE INTO warehouse (chat_id, resource_key, quantity)
                    VALUES (?, ?, 0)
                """, (chat_id, resource))
                
                conn.execute("""
                    INSERT OR IGNORE INTO resource_prices (chat_id, resource_key, price, updated_at)
                    VALUES (?, ?, ?, ?)
                """, (chat_id, resource, 10, int(time.time())))
            
            # Инициализация характеристик для пользователей чата
            users = conn.execute("SELECT user_id FROM users WHERE chat_id=?", (chat_id,)).fetchall()
            for user in users:
                conn.execute("""
                    INSERT OR IGNORE INTO player_stats (user_id, chat_id, strength, agility, endurance, charisma, influence, luck)
                    VALUES (?, ?, 10, 10, 10, 10, 10, 10)
                """, (user['user_id'], chat_id))
        
        logger.info(f"✅ Initialized economy and RPG data for {len(chats)} chats")

    # ========== ПОЛЬЗОВАТЕЛИ ==========
    def get_user(self, user_id: int, chat_id: int) -> Optional[Dict]:
        return self.execute(
            "SELECT * FROM users WHERE user_id = ? AND chat_id = ?",
            (user_id, chat_id),
            fetch_one=True
        )

    def get_or_create_user(self, user_id: int, chat_id: int, name: str, username: str = "") -> Dict:
        user = self.execute(
            "SELECT * FROM users WHERE user_id = ? AND chat_id = ?",
            (user_id, chat_id),
            fetch_one=True
        )
        if user:
            self.execute(
                "UPDATE users SET last_seen = ? WHERE user_id = ? AND chat_id = ?",
                (int(time.time()), user_id, chat_id)
            )
            return user

        with self.transaction() as conn:
            now_ts = int(time.time())
            conn.execute("""
                INSERT INTO users (user_id, chat_id, name, username, created, last_seen, cigarettes, health, rank, authority, exp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (user_id, chat_id, name, username, now_ts, now_ts, 50, 100, 5, 0, 0))
            
            # Создаём запись в player_stats
            conn.execute("""
                INSERT INTO player_stats (user_id, chat_id, strength, agility, endurance, charisma, influence, luck)
                VALUES (?, ?, 10, 10, 10, 10, 10, 10)
            """, (user_id, chat_id))
            
            cur = conn.execute(
                "SELECT * FROM users WHERE user_id = ? AND chat_id = ?",
                (user_id, chat_id)
            )
            
            # При создании нового игрока обновляем казны
            self._handle_new_user(conn, chat_id)
            
            return cur.fetchone()

    def _handle_new_user(self, conn: sqlite3.Connection, chat_id: int):
        """Обработка нового игрока: пополнение казён"""
        from config import (
            DISTRICT_PER_NEW_USER, PRISON_PER_NEW_USER, BLATNAYA_PER_NEW_USER,
            PRISON_START, GAME_START, GAME_PER_ACTIVE_USER, BLATNAYA_START
        )
        
        now_ts = int(time.time())
        
        # 1. Округ получает 39к за нового игрока
        conn.execute("""
            INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
            VALUES (?, 'district', ?, 0, ?)
            ON CONFLICT(chat_id, type) DO UPDATE SET
                balance = balance + excluded.balance,
                updated_at = excluded.updated_at
        """, (0, DISTRICT_PER_NEW_USER, now_ts))
        
        # 2. Тюрьма получает 10к за нового игрока
        conn.execute("""
            INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
            VALUES (?, 'prison', ?, 0, ?)
            ON CONFLICT(chat_id, type) DO UPDATE SET
                balance = balance + excluded.balance,
                updated_at = excluded.updated_at
        """, (chat_id, PRISON_PER_NEW_USER, now_ts))
        
        # 3. Блатная казна получает 1к за нового игрока
        conn.execute("""
            INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
            VALUES (?, 'blatskaya', ?, 0, ?)
            ON CONFLICT(chat_id, type) DO UPDATE SET
                balance = balance + excluded.balance,
                updated_at = excluded.updated_at
        """, (chat_id, BLATNAYA_PER_NEW_USER, now_ts))
        
        # 4. Проверяем, нужно ли инициализировать игровую казну
        game_exists = conn.execute(
            "SELECT 1 FROM treasuries WHERE chat_id=? AND type='game'",
            (chat_id,)
        ).fetchone()
        
        if not game_exists:
            # Первый игрок в чате - инициализируем все казны
            active_users = conn.execute(
                "SELECT COUNT(*) as cnt FROM users WHERE chat_id=?",
                (chat_id,)
            ).fetchone()['cnt']
            
            # Игровая казна: 10к + 1к за каждого активного
            game_balance = GAME_START + (active_users * GAME_PER_ACTIVE_USER)
            
            conn.execute("""
                INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
                VALUES (?, 'game', ?, 0, ?)
            """, (chat_id, game_balance, now_ts))
            
            # Блатная казна: добавляем стартовый капитал (если ещё не был добавлен)
            blatskaya_exists = conn.execute(
                "SELECT 1 FROM treasuries WHERE chat_id=? AND type='blatskaya'",
                (chat_id,)
            ).fetchone()
            
            if not blatskaya_exists:
                conn.execute("""
                    INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
                    VALUES (?, 'blatskaya', ?, 0, ?)
                """, (chat_id, BLATNAYA_START, now_ts))
            
            # Тюрьма: добавляем стартовый капитал (если ещё не был добавлен)
            prison_exists = conn.execute(
                "SELECT 1 FROM treasuries WHERE chat_id=? AND type='prison'",
                (chat_id,)
            ).fetchone()
            
            if not prison_exists:
                conn.execute("""
                    INSERT INTO treasuries (chat_id, type, balance, reserve, updated_at)
                    VALUES (?, 'prison', ?, 0, ?)
                """, (chat_id, PRISON_START, now_ts))
            
            # Инициализация склада ресурсов
            from config import RESOURCE_TYPES
            for resource in RESOURCE_TYPES:
                conn.execute("""
                    INSERT OR IGNORE INTO warehouse (chat_id, resource_key, quantity)
                    VALUES (?, ?, 0)
                """, (chat_id, resource))
                
                conn.execute("""
                    INSERT OR IGNORE INTO resource_prices (chat_id, resource_key, price, updated_at)
                    VALUES (?, ?, ?, ?)
                """, (chat_id, resource, 10, now_ts))

    def update_user(self, user_id: int, chat_id: int, conn: Optional[sqlite3.Connection] = None, **kwargs) -> bool:
        allowed_fields = {
            'name', 'username', 'rank', 'exp', 'cigarettes', 'health',
            'authority', 'gang_id', 'gang_rank', 'mute_until', 'last_work',
            'last_crime', 'last_event', 'last_heal', 'kills', 'deaths',
            'cell_number', 'is_in_carcer', 'carcer_until', 'active_buffs',
            'active_debuffs', 'buffs_until', 'zone', 'last_daily',
            'total_earned', 'total_spent', 'last_seen'
        }
        update_data = {k: v for k, v in kwargs.items() if k in allowed_fields}
        if not update_data:
            return False
        set_clause = ", ".join([f"{k} = ?" for k in update_data.keys()])
        values = list(update_data.values()) + [user_id, chat_id]

        def _update(conn):
            conn.execute(f"UPDATE users SET {set_clause} WHERE user_id = ? AND chat_id = ?", values)
            self._invalidate_user_cache(user_id, chat_id)

        if conn:
            _update(conn)
        else:
            with self.transaction() as conn:
                _update(conn)
        return True

    def _invalidate_user_cache(self, user_id, chat_id):
        """Инвалидирует кэш для конкретного пользователя"""
        query = "SELECT * FROM users WHERE user_id = ? AND chat_id = ?"
        params = (user_id, chat_id)
        cache_key = self._make_cache_key(query, params)
        with self._cache_lock:
            self._cache.pop(cache_key, None)

    # ========== ХАРАКТЕРИСТИКИ (RPG СИСТЕМА) ==========
    def get_player_stats(self, user_id: int, chat_id: int) -> Dict:
        """Получить характеристики игрока. Если нет – создать с значениями по умолчанию."""
        stats = self.execute(
            "SELECT * FROM player_stats WHERE user_id=? AND chat_id=?",
            (user_id, chat_id),
            fetch_one=True,
            use_cache=False
        )
        if stats:
            return stats
        # Создаём запись с дефолтными значениями
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO player_stats (user_id, chat_id) VALUES (?, ?)",
                (user_id, chat_id)
            )
            cur = conn.execute(
                "SELECT * FROM player_stats WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            )
            return cur.fetchone()

    def update_player_stat(self, user_id: int, chat_id: int, stat_name: str, delta: int, conn=None) -> bool:
        """Изменить значение характеристики на delta (может быть отрицательным)."""
        allowed_stats = {'strength', 'agility', 'endurance', 'charisma', 'influence', 'luck'}
        if stat_name not in allowed_stats:
            raise ValueError(f"Invalid stat name: {stat_name}")

        def _update(conn):
            # Получаем текущее значение
            cur = conn.execute(
                f"SELECT {stat_name} FROM player_stats WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            )
            row = cur.fetchone()
            if not row:
                # Если записи нет, создаём
                conn.execute(
                    "INSERT INTO player_stats (user_id, chat_id) VALUES (?, ?)",
                    (user_id, chat_id)
                )
                current = 10
            else:
                current = row[stat_name]

            new_value = max(1, min(100, current + delta))
            conn.execute(
                f"UPDATE player_stats SET {stat_name}=? WHERE user_id=? AND chat_id=?",
                (new_value, user_id, chat_id)
            )
            return True

        if conn:
            return _update(conn)
        else:
            with self.transaction() as conn:
                return _update(conn)

    def apply_random_stat_loss(self, user_id: int, chat_id: int, percent: int = 10, conn=None) -> Tuple[str, int]:
        """
        Уменьшает случайную характеристику на percent% (минимум 1).
        Возвращает (название_статы, потеряно_очков).
        """
        import random
        stats = ['strength', 'agility', 'endurance', 'charisma', 'influence', 'luck']
        stat = random.choice(stats)

        def _apply(conn):
            # Получаем текущее значение
            cur = conn.execute(
                f"SELECT {stat} FROM player_stats WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            )
            row = cur.fetchone()
            if not row:
                # Если записи нет, создаём и терять нечего
                conn.execute(
                    "INSERT INTO player_stats (user_id, chat_id) VALUES (?, ?)",
                    (user_id, chat_id)
                )
                return stat, 0

            current = row[stat]
            loss = max(1, int(current * percent / 100))
            new_value = current - loss
            if new_value < 1:
                new_value = 1
                loss = current - 1
            conn.execute(
                f"UPDATE player_stats SET {stat}=? WHERE user_id=? AND chat_id=?",
                (new_value, user_id, chat_id)
            )
            return stat, loss

        if conn:
            return _apply(conn)
        else:
            with self.transaction() as conn:
                return _apply(conn)

    # ========== КУЛДАУНЫ ==========
    def get_cooldown(self, user_id: int, chat_id: int, action_type: str) -> int:
        """Получить время последнего использования действия"""
        result = self.execute(
            "SELECT last_used FROM cooldowns WHERE user_id=? AND chat_id=? AND action_type=?",
            (user_id, chat_id, action_type),
            fetch_one=True
        )
        return result['last_used'] if result else 0

    def set_cooldown(self, user_id: int, chat_id: int, action_type: str, last_used: int, conn: Optional[sqlite3.Connection] = None):
        """Установить время последнего использования действия"""
        def _set(conn):
            conn.execute("""
                INSERT INTO cooldowns (user_id, chat_id, action_type, last_used)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, chat_id, action_type) DO UPDATE SET
                    last_used = excluded.last_used
            """, (user_id, chat_id, action_type, last_used))
        
        if conn:
            _set(conn)
        else:
            with self.transaction() as conn:
                _set(conn)

    def check_cooldown(self, user_id: int, chat_id: int, action_type: str, cooldown_seconds: int) -> Tuple[bool, int]:
        """
        Проверяет кулдаун.
        Возвращает (можно_ли_использовать, осталось_секунд)
        """
        last_used = self.get_cooldown(user_id, chat_id, action_type)
        if last_used == 0:
            return True, 0
        
        elapsed = int(time.time()) - last_used
        if elapsed >= cooldown_seconds:
            return True, 0
        else:
            return False, cooldown_seconds - elapsed

    # ========== ТОПЫ ==========
    def get_top_users(self, chat_id, limit=10):
        return self.execute(
            "SELECT user_id, name, cigarettes, rank, exp, authority FROM users WHERE chat_id=? ORDER BY cigarettes DESC LIMIT ?",
            (chat_id, limit),
            fetch_all=True
        )

    def get_top_by_authority(self, chat_id, limit=10):
        return self.execute(
            "SELECT user_id, name, authority, rank, exp FROM users WHERE chat_id=? ORDER BY authority DESC LIMIT ?",
            (chat_id, limit),
            fetch_all=True
        )

    # ========== КАМЕРЫ ==========
    def get_cell(self, user_id, chat_id):
        return self.execute(
            "SELECT * FROM cells WHERE chat_id=? AND (user1_id=? OR user2_id=?)",
            (chat_id, user_id, user_id),
            fetch_one=True,
            use_cache=False  # всегда свежие данные
        )

    def create_cell(self, chat_id, user_id, conn=None):
        """Создать новую камеру для пользователя"""
        def _create(conn):
            hash_str = f"{user_id}_{chat_id}"
            cell_number = int(hashlib.md5(hash_str.encode()).hexdigest()[:6], 16) % 1000 + 1
            cursor = conn.execute(
                "INSERT INTO cells (chat_id, cell_number, user1_id, created, leader_id) VALUES (?, ?, ?, ?, ?)",
                (chat_id, cell_number, user_id, int(time.time()), user_id)
            )
            cell_id = cursor.lastrowid
            conn.execute(
                "UPDATE users SET cell_number=? WHERE user_id=? AND chat_id=?",
                (cell_number, user_id, chat_id)
            )
            self._invalidate_user_cache(user_id, chat_id)
            return cell_number

        if conn:
            return _create(conn)
        else:
            with self.transaction() as conn:
                return _create(conn)

    def add_to_cell(self, cell_id, user_id, chat_id, conn=None):
        def _add(conn):
            cell = conn.execute("SELECT * FROM cells WHERE cell_id=?", (cell_id,)).fetchone()
            if not cell:
                return False

            existing = conn.execute(
                "SELECT cell_number FROM users WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            ).fetchone()
            if existing and existing['cell_number'] > 0:
                self.leave_cell(user_id, chat_id, conn)

            if not cell['user1_id']:
                conn.execute("UPDATE cells SET user1_id=? WHERE cell_id=?", (user_id, cell_id))
            elif not cell['user2_id']:
                conn.execute("UPDATE cells SET user2_id=? WHERE cell_id=?", (user_id, cell_id))
            else:
                return False

            conn.execute(
                "UPDATE users SET cell_number=? WHERE user_id=? AND chat_id=?",
                (cell['cell_number'], user_id, chat_id)
            )
            self.update_cell_leader(cell['cell_number'], chat_id, conn)
            self._invalidate_user_cache(user_id, chat_id)
            return True

        if conn:
            return _add(conn)
        else:
            with self.transaction() as conn:
                return _add(conn)

    def leave_cell(self, user_id, chat_id, conn=None):
        def _leave(conn):
            cell = conn.execute(
                "SELECT * FROM cells WHERE chat_id=? AND (user1_id=? OR user2_id=?)",
                (chat_id, user_id, user_id)
            ).fetchone()
            if not cell:
                return False

            if cell['user1_id'] == user_id:
                conn.execute("UPDATE cells SET user1_id=NULL WHERE cell_id=?", (cell['cell_id'],))
            elif cell['user2_id'] == user_id:
                conn.execute("UPDATE cells SET user2_id=NULL WHERE cell_id=?", (cell['cell_id'],))
            else:
                return False

            conn.execute(
                "UPDATE users SET cell_number=0 WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            )
            self.update_cell_leader(cell['cell_number'], chat_id, conn)
            self._invalidate_user_cache(user_id, chat_id)
            return True

        if conn:
            return _leave(conn)
        else:
            with self.transaction() as conn:
                return _leave(conn)

    def update_cell_leader(self, cell_number, chat_id, conn=None):
        def _update(conn):
            cell = conn.execute(
                "SELECT * FROM cells WHERE chat_id=? AND cell_number=?",
                (chat_id, cell_number)
            ).fetchone()
            if not cell:
                return

            auth1 = 0
            auth2 = 0
            if cell['user1_id']:
                u1 = conn.execute(
                    "SELECT authority FROM users WHERE user_id=? AND chat_id=?",
                    (cell['user1_id'], chat_id)
                ).fetchone()
                auth1 = u1['authority'] if u1 else 0
            if cell['user2_id']:
                u2 = conn.execute(
                    "SELECT authority FROM users WHERE user_id=? AND chat_id=?",
                    (cell['user2_id'], chat_id)
                ).fetchone()
                auth2 = u2['authority'] if u2 else 0

            if not cell['user1_id'] and not cell['user2_id']:
                leader_id = 0
            elif not cell['user1_id']:
                leader_id = cell['user2_id']
            elif not cell['user2_id']:
                leader_id = cell['user1_id']
            else:
                leader_id = cell['user1_id'] if auth1 >= auth2 else cell['user2_id']

            conn.execute(
                "UPDATE cells SET leader_id=? WHERE chat_id=? AND cell_number=?",
                (leader_id, chat_id, cell_number)
            )

        if conn:
            return _update(conn)
        else:
            with self.transaction() as conn:
                return _update(conn)

    def get_cell_mates(self, user_id, chat_id):
        cell = self.get_cell(user_id, chat_id)
        if not cell:
            return []
        mates = []
        if cell['user1_id'] and cell['user1_id'] != user_id:
            mates.append(cell['user1_id'])
        if cell['user2_id'] and cell['user2_id'] != user_id:
            mates.append(cell['user2_id'])
        return mates

    def get_available_cells(self, chat_id):
        return self.execute("""
            SELECT c.*, u.name as owner_name, u.username as owner_username
            FROM cells c
            JOIN users u ON u.user_id = c.leader_id AND u.chat_id = c.chat_id
            WHERE c.chat_id = ?
              AND ((c.user1_id IS NULL AND c.user2_id IS NULL)
                   OR (c.user1_id IS NOT NULL AND c.user2_id IS NULL)
                   OR (c.user1_id IS NULL AND c.user2_id IS NOT NULL))
        """, (chat_id,), fetch_all=True)

    # ========== ПРИГЛАШЕНИЯ ==========
    def get_available_players_for_invitation(self, user_id, chat_id):
        return self.execute("""
            SELECT user_id, name, username, rank, cigarettes, authority, health
            FROM users
            WHERE chat_id=? AND user_id!=? AND (cell_number=0 OR cell_number IS NULL) AND gang_id=0 AND is_in_carcer=0 AND health>0 AND mute_until<?
            ORDER BY authority DESC LIMIT 20
        """, (chat_id, user_id, int(time.time())), fetch_all=True)

    def create_chat_invitation(self, chat_id, from_user_id, from_user_name, target_user_id, target_username, target_name, cell_id, cell_number):
        from config import CHAT_INVITATION_EXPIRE
        expires = int(time.time()) + CHAT_INVITATION_EXPIRE
        return self.execute("""
            INSERT INTO chat_invitations (chat_id, from_user_id, from_user_name, target_user_id, target_username, target_name, cell_id, cell_number, created, expires, type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (chat_id, from_user_id, from_user_name, target_user_id, target_username, target_name, cell_id, cell_number, int(time.time()), expires, 'invite'))

    def create_join_request(self, chat_id, from_user_id, from_user_name, target_cell_id, target_owner_id, cell_number):
        from config import CHAT_INVITATION_EXPIRE
        expires = int(time.time()) + CHAT_INVITATION_EXPIRE
        return self.execute("""
            INSERT INTO chat_invitations (chat_id, from_user_id, from_user_name, target_user_id, cell_id, cell_number, created, expires, type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (chat_id, from_user_id, from_user_name, target_owner_id, target_cell_id, cell_number, int(time.time()), expires, 'join_request'))

    def get_chat_invitation(self, invite_id, chat_id):
        return self.execute(
            "SELECT * FROM chat_invitations WHERE invite_id=? AND chat_id=?",
            (invite_id, chat_id),
            fetch_one=True
        )

    def update_invitation_status(self, invite_id, chat_id, status, message_id=None):
        if message_id:
            self.execute(
                "UPDATE chat_invitations SET status=?, message_id=? WHERE invite_id=? AND chat_id=?",
                (status, message_id, invite_id, chat_id)
            )
        else:
            self.execute(
                "UPDATE chat_invitations SET status=? WHERE invite_id=? AND chat_id=?",
                (status, invite_id, chat_id)
            )

    def cleanup_expired_invitations(self):
        self.execute(
            "DELETE FROM chat_invitations WHERE expires < ? AND status='pending'",
            (int(time.time()),)
        )

    # ========== ИНВЕНТАРЬ ==========
    def get_inventory(self, user_id: int, chat_id: int) -> List[Dict]:
        return self.execute(
            "SELECT item_key, quantity FROM inventory WHERE user_id = ? AND chat_id = ? ORDER BY item_key",
            (user_id, chat_id),
            fetch_all=True
        )

    def add_item(self, user_id: int, chat_id: int, item_key: str, quantity: int = 1, conn: Optional[sqlite3.Connection] = None) -> bool:
        from config import INVENTORY_SIZE

        def _add(conn):
            total = conn.execute(
                "SELECT SUM(quantity) as total FROM inventory WHERE user_id=? AND chat_id=?",
                (user_id, chat_id)
            ).fetchone()
            current_total = total['total'] if total and total['total'] else 0

            existing = conn.execute(
                "SELECT quantity FROM inventory WHERE user_id=? AND chat_id=? AND item_key=?",
                (user_id, chat_id, item_key)
            ).fetchone()

            new_total = current_total + quantity
            if existing:
                if new_total > INVENTORY_SIZE:
                    raise DatabaseError(f"Inventory limit exceeded (max {INVENTORY_SIZE} items)")
                conn.execute(
                    "UPDATE inventory SET quantity = quantity + ? WHERE user_id=? AND chat_id=? AND item_key=?",
                    (quantity, user_id, chat_id, item_key)
                )
            else:
                if new_total > INVENTORY_SIZE:
                    raise DatabaseError(f"Inventory limit exceeded (max {INVENTORY_SIZE} items)")
                conn.execute(
                    "INSERT INTO inventory (user_id, chat_id, item_key, quantity) VALUES (?, ?, ?, ?)",
                    (user_id, chat_id, item_key, quantity)
                )
            return True

        if conn:
            return _add(conn)
        else:
            with self.transaction() as conn:
                return _add(conn)

    def remove_item(self, user_id: int, chat_id: int, item_key: str, quantity: int = 1, conn: Optional[sqlite3.Connection] = None) -> bool:
        def _remove(conn):
            existing = conn.execute(
                "SELECT quantity FROM inventory WHERE user_id=? AND chat_id=? AND item_key=?",
                (user_id, chat_id, item_key)
            ).fetchone()
            if not existing or existing['quantity'] < quantity:
                raise DatabaseError("Not enough items")
            if existing['quantity'] == quantity:
                conn.execute(
                    "DELETE FROM inventory WHERE user_id=? AND chat_id=? AND item_key=?",
                    (user_id, chat_id, item_key)
                )
            else:
                conn.execute(
                    "UPDATE inventory SET quantity = quantity - ? WHERE user_id=? AND chat_id=? AND item_key=?",
                    (quantity, user_id, chat_id, item_key)
                )
            return True

        if conn:
            return _remove(conn)
        else:
            with self.transaction() as conn:
                return _remove(conn)

    # ========== ТРАНЗАКЦИИ ==========
    def transfer_cigarettes(self, from_id: int, to_id: int, amount: int, chat_id: int, transaction_type: str = "transfer", conn: Optional[sqlite3.Connection] = None) -> bool:
        """
        Переводит сигареты между двумя реальными пользователями.
        Оба ID должны быть > 0.
        """
        if amount <= 0:
            raise DatabaseError("Amount must be positive")
        
        if from_id == 0 or to_id == 0:
            raise DatabaseError("Cannot transfer to/from system user (ID 0)")

        def _transfer(conn):
            sender = conn.execute("SELECT cigarettes FROM users WHERE user_id=? AND chat_id=?", (from_id, chat_id)).fetchone()
            if not sender or sender['cigarettes'] < amount:
                raise DatabaseError("Insufficient funds")
            conn.execute("UPDATE users SET cigarettes = cigarettes - ? WHERE user_id=? AND chat_id=?", (amount, from_id, chat_id))
            conn.execute("UPDATE users SET cigarettes = cigarettes + ? WHERE user_id=? AND chat_id=?", (amount, to_id, chat_id))
            self.log_transaction(chat_id, from_id, to_id, amount, transaction_type, conn=conn)
            self._invalidate_user_cache(from_id, chat_id)
            self._invalidate_user_cache(to_id, chat_id)
            return True

        if conn:
            return _transfer(conn)
        else:
            with self.transaction() as conn:
                return _transfer(conn)

    def log_transaction(self, chat_id: int, from_user_id: int, to_user_id: int, amount: int, trans_type: str, conn: Optional[sqlite3.Connection] = None) -> bool:
        """
        Логирует транзакцию в таблицу transactions без изменения баланса.
        Подходит для случаев, когда одна из сторон - система (ID 0).
        """
        if amount <= 0:
            raise DatabaseError("Amount must be positive")

        def _log(conn):
            conn.execute(
                "INSERT INTO transactions (chat_id, from_user_id, to_user_id, amount, type, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (chat_id, from_user_id, to_user_id, amount, trans_type, int(time.time()))
            )
            return True

        if conn:
            return _log(conn)
        else:
            with self.transaction() as conn:
                return _log(conn)

    def add_transaction(self, chat_id, from_user_id, to_user_id, amount, trans_type, conn: Optional[sqlite3.Connection] = None):
        """
        Устаревший метод. Для совместимости вызывает transfer_cigarettes если оба ID > 0,
        иначе log_transaction.
        """
        if from_user_id > 0 and to_user_id > 0:
            return self.transfer_cigarettes(from_user_id, to_user_id, amount, chat_id, trans_type, conn)
        else:
            return self.log_transaction(chat_id, from_user_id, to_user_id, amount, trans_type, conn)

    # ========== БАНДЫ ==========
    def get_gang(self, gang_id):
        return self.execute("SELECT * FROM gangs WHERE gang_id=?", (gang_id,), fetch_one=True)

    def get_gang_by_name(self, name, chat_id):
        return self.execute(
            "SELECT * FROM gangs WHERE chat_id=? AND name=?",
            (chat_id, name),
            fetch_one=True
        )

    def get_gang_members(self, gang_id, chat_id):
        return self.execute(
            "SELECT * FROM users WHERE gang_id=? AND chat_id=?",
            (gang_id, chat_id),
            fetch_all=True
        )

    def create_gang(self, name, leader_id, chat_id):
        with self.transaction() as conn:
            now_ts = int(time.time())
            cursor = conn.execute(
                "INSERT INTO gangs (chat_id, name, leader_id, created) VALUES (?, ?, ?, ?)",
                (chat_id, name, leader_id, now_ts)
            )
            gang_id = cursor.lastrowid
            conn.execute(
                "UPDATE users SET gang_id=?, gang_rank='лидер' WHERE user_id=? AND chat_id=?",
                (gang_id, leader_id, chat_id)
            )
            self._invalidate_user_cache(leader_id, chat_id)
            return gang_id

    def update_gang_treasury(self, gang_id, amount, operation):
        with self.transaction() as conn:
            if operation == 'add':
                conn.execute(
                    "UPDATE gangs SET cigarettes = cigarettes + ? WHERE gang_id=?",
                    (amount, gang_id)
                )
            elif operation == 'subtract':
                conn.execute(
                    "UPDATE gangs SET cigarettes = cigarettes - ? WHERE gang_id=?",
                    (amount, gang_id)
                )
            else:
                raise ValueError("Operation must be 'add' or 'subtract'")

    def get_gang_relations(self, chat_id, gang_id):
        return self.execute(
            "SELECT * FROM gang_diplomacy WHERE chat_id=? AND (gang1_id=? OR gang2_id=?)",
            (chat_id, gang_id, gang_id),
            fetch_all=True
        )

    def set_gang_relation(self, chat_id, gang1_id, gang2_id, relation_type):
        with self.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM gang_diplomacy WHERE chat_id=? AND ((gang1_id=? AND gang2_id=?) OR (gang1_id=? AND gang2_id=?))",
                (chat_id, gang1_id, gang2_id, gang2_id, gang1_id)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE gang_diplomacy SET relation_type=?, established=? WHERE id=?",
                    (relation_type, int(time.time()), existing['id'])
                )
            else:
                conn.execute(
                    "INSERT INTO gang_diplomacy (chat_id, gang1_id, gang2_id, relation_type, established) VALUES (?, ?, ?, ?, ?)",
                    (chat_id, gang1_id, gang2_id, relation_type, int(time.time()))
                )

    # ========== АУКЦИОН ==========
    def get_active_auction(self, chat_id):
        return self.execute(
            "SELECT * FROM auctions WHERE chat_id=? AND status='active' ORDER BY start_time DESC LIMIT 1",
            (chat_id,),
            fetch_one=True
        )

    def create_auction(self, chat_id: int, item_name: str, item_effect: str, start_price: int, duration: int = 3600) -> int:
        now_ts = int(time.time())
        return self.execute("""
            INSERT INTO auctions (chat_id, item_name, item_effect, start_price, current_price, start_time, end_time, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (chat_id, item_name, item_effect, start_price, start_price, now_ts, now_ts + duration, 'active'))

    def place_bid(self, auction_id: int, user_id: int, bid_amount: int, conn: Optional[sqlite3.Connection] = None) -> bool:
        def _place(conn):
            auction = conn.execute("SELECT * FROM auctions WHERE auction_id=? AND status='active'", (auction_id,)).fetchone()
            if not auction:
                raise DatabaseError("Auction not found or not active")
            if auction['end_time'] <= int(time.time()):
                raise DatabaseError("Auction has ended")
            if bid_amount <= auction['current_price']:
                raise DatabaseError("Bid must be higher than current price")
            conn.execute("UPDATE auctions SET current_price=?, current_bidder=? WHERE auction_id=?", (bid_amount, user_id, auction_id))
            return True

        if conn:
            return _place(conn)
        else:
            with self.transaction() as conn:
                return _place(conn)

    # ========== СОБЫТИЯ ==========
    def log_event(self, chat_id, user_id, event_type, description, conn=None):
        """
        Логирует событие. Если передан conn, использует его, иначе открывает новую транзакцию.
        """
        def _log(conn):
            conn.execute(
                "INSERT INTO events_log (chat_id, user_id, event_type, description, timestamp) VALUES (?, ?, ?, ?, ?)",
                (chat_id, user_id, event_type, description, int(time.time()))
            )
        
        if conn:
            _log(conn)
        else:
            with self.transaction() as conn:
                _log(conn)

    def get_all_users(self, chat_id):
        return self.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,), fetch_all=True)

    def get_users_in_carcer(self, chat_id, current_time):
        return self.execute(
            "SELECT * FROM users WHERE chat_id=? AND is_in_carcer=1 AND carcer_until > ?",
            (chat_id, current_time),
            fetch_all=True
        )

    def get_users_with_active_buffs(self, chat_id, current_time):
        return self.execute(
            "SELECT * FROM users WHERE chat_id=? AND buffs_until > ?",
            (chat_id, current_time),
            fetch_all=True
        )

    # ========== МЕТОДЫ ДЛЯ ЭКОНОМИКИ ==========
    def get_treasury(self, chat_id: int, treasury_type: str) -> Optional[Dict]:
        """Получить информацию о казне"""
        return self.execute(
            "SELECT * FROM treasuries WHERE chat_id=? AND type=?",
            (chat_id, treasury_type),
            fetch_one=True
        )
    
    def update_treasury(self, chat_id: int, treasury_type: str, balance_change: int = 0, 
                       reserve_change: int = 0, conn: Optional[sqlite3.Connection] = None):
        """Обновить баланс казны"""
        def _update(conn):
            now_ts = int(time.time())
            if balance_change != 0:
                conn.execute("""
                    UPDATE treasuries 
                    SET balance = balance + ?, updated_at = ?
                    WHERE chat_id=? AND type=?
                """, (balance_change, now_ts, chat_id, treasury_type))
            
            if reserve_change != 0 and treasury_type == 'district':
                conn.execute("""
                    UPDATE treasuries 
                    SET reserve = reserve + ?, updated_at = ?
                    WHERE chat_id=0 AND type='district'
                """, (reserve_change, now_ts, chat_id))
        
        if conn:
            _update(conn)
        else:
            with self.transaction() as conn:
                _update(conn)
    
    def log_treasury_operation(self, chat_id: int, treasury_type: str, amount: int, 
                              reason: str, conn: Optional[sqlite3.Connection] = None):
        """Логировать операцию с казной"""
        def _log(conn):
            conn.execute(
                "INSERT INTO treasury_log (chat_id, treasury_type, amount, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
                (chat_id, treasury_type, amount, reason, int(time.time()))
            )
        
        if conn:
            _log(conn)
        else:
            with self.transaction() as conn:
                _log(conn)
    
    def get_warehouse(self, chat_id: int, resource_key: str) -> int:
        """Получить количество ресурса на складе"""
        result = self.execute(
            "SELECT quantity FROM warehouse WHERE chat_id=? AND resource_key=?",
            (chat_id, resource_key),
            fetch_one=True
        )
        return result['quantity'] if result else 0
    
    def update_warehouse(self, chat_id: int, resource_key: str, change: int, 
                        conn: Optional[sqlite3.Connection] = None):
        """Изменить количество ресурса на складе"""
        def _update(conn):
            conn.execute("""
                UPDATE warehouse SET quantity = quantity + ?
                WHERE chat_id=? AND resource_key=?
            """, (change, chat_id, resource_key))
        
        if conn:
            _update(conn)
        else:
            with self.transaction() as conn:
                _update(conn)
    
    def record_resource_usage(self, user_id: int, chat_id: int, resource_key: str, 
                             amount: int, conn: Optional[sqlite3.Connection] = None):
        """Записать потребление ресурса пользователем"""
        today = time.strftime("%Y-%m-%d")
        
        def _record(conn):
            conn.execute("""
                INSERT INTO user_resource_usage (user_id, chat_id, resource_key, amount, period_date)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, chat_id, resource_key, period_date) 
                DO UPDATE SET amount = amount + excluded.amount
            """, (user_id, chat_id, resource_key, amount, today))
        
        if conn:
            _record(conn)
        else:
            with self.transaction() as conn:
                _record(conn)
    
    def add_work_stats(self, chat_id: int, work_type: str, total_salary: int, 
                      total_resources: int, conn: Optional[sqlite3.Connection] = None):
        """Добавить статистику по работе за день"""
        today = time.strftime("%Y-%m-%d")
        
        def _add(conn):
            conn.execute("""
                INSERT INTO work_stats (chat_id, work_type, total_salary, total_resources, period_date)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, work_type, period_date) 
                DO UPDATE SET 
                    total_salary = total_salary + excluded.total_salary,
                    total_resources = total_resources + excluded.total_resources
            """, (chat_id, work_type, total_salary, total_resources, today))
        
        if conn:
            _add(conn)
        else:
            with self.transaction() as conn:
                _add(conn)
    
    def get_work_stats(self, chat_id: int, date: str) -> List[Dict]:
        """Получить статистику по работам за указанную дату"""
        return self.execute(
            "SELECT * FROM work_stats WHERE chat_id=? AND period_date=?",
            (chat_id, date),
            fetch_all=True
        )

    # ========== СТАТИСТИКА ==========
    def get_stats(self):
        try:
            return {
                'cache_size': len(self._cache),
                **self.stats,
                **self.execute("""
                    SELECT (SELECT COUNT(*) FROM users) as total_users,
                           (SELECT COUNT(*) FROM gangs) as total_gangs,
                           (SELECT COUNT(*) FROM cells) as total_cells,
                           (SELECT SUM(cigarettes) FROM users) as total_cigarettes,
                           (SELECT AVG(cigarettes) FROM users) as avg_cigarettes,
                           (SELECT COUNT(*) FROM users WHERE last_seen > ?) as active_24h
                    FROM (VALUES(1))
                """, (int(time.time()) - 86400,), fetch_one=True)
            }
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {}

    def backup(self, backup_path: str = None) -> str:
        if not backup_path:
            backup_path = f"{self.db_path}.backup.{int(time.time())}"
        with self.connection() as conn:
            backup_conn = sqlite3.connect(backup_path)
            conn.backup(backup_conn)
            backup_conn.close()
        logger.info(f"Database backup created at {backup_path}")
        return backup_path

    def close(self):
        self._shutdown_flag = True
        with self._conn_lock:
            if self._conn:
                try:
                    self._conn.close()
                except:
                    pass
                self._conn = None
        logger.info("Database connection closed")
