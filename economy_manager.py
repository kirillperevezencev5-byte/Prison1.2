"""
Менеджер экономики - центральный класс, объединяющий все подсистемы
"""
import time
import logging
from typing import Optional, Dict, List, Tuple
from config import *
from database import Database

logger = logging.getLogger(__name__)


class TreasurySystem:
    """Система управления казнами (4 типа: district, prison, game, blatskaya)"""
    
    TREASURY_TYPES = ['district', 'prison', 'game', 'blatskaya']
    
    def __init__(self, db: Database, chat_id: int):
        self.db = db
        self.chat_id = chat_id
        self._ensure_treasuries()
    
    def _ensure_treasuries(self):
        """Создаёт записи казны для чата, если их нет"""
        for t in self.TREASURY_TYPES:
            # Для округа chat_id = 0 (глобальный)
            treasury_chat_id = 0 if t == 'district' else self.chat_id
            
            existing = self.db.execute(
                "SELECT 1 FROM treasuries WHERE chat_id=? AND type=?",
                (treasury_chat_id, t),
                fetch_one=True,
                use_cache=False
            )
            
            if not existing:
                initial_balance = self._get_initial_balance(t, treasury_chat_id)
                self.db.execute(
                    """INSERT INTO treasuries 
                       (chat_id, type, balance, reserve, updated_at) 
                       VALUES (?, ?, ?, 0, ?)""",
                    (treasury_chat_id, t, initial_balance, int(time.time()))
                )
    
    def _get_initial_balance(self, treasury_type: str, chat_id: int) -> int:
        """Начальный баланс для разных типов казны"""
        if treasury_type == 'district' and chat_id == 0:
            return DISTRICT_START
        elif treasury_type == 'prison':
            return PRISON_START
        elif treasury_type == 'game':
            return GAME_START
        elif treasury_type == 'blatskaya':
            return BLATNAYA_START
        return 0
    
    def get_balance(self, treasury_type: str) -> int:
        """Получить баланс указанной казны (без кэша)"""
        treasury_chat_id = 0 if treasury_type == 'district' else self.chat_id
        result = self.db.execute(
            "SELECT balance FROM treasuries WHERE chat_id=? AND type=?",
            (treasury_chat_id, treasury_type),
            fetch_one=True,
            use_cache=False
        )
        return result['balance'] if result else 0
    
    def get_reserve(self) -> int:
        """Получить резерв округа"""
        result = self.db.execute(
            "SELECT reserve FROM treasuries WHERE chat_id=0 AND type='district'",
            fetch_one=True,
            use_cache=False
        )
        return result['reserve'] if result else 0
    
    def add(self, treasury_type: str, amount: int, reason: str = "", conn=None) -> bool:
        """Добавить средства в казну"""
        if amount <= 0:
            return False
        
        treasury_chat_id = 0 if treasury_type == 'district' else self.chat_id
        
        def _add(conn):
            conn.execute(
                """UPDATE treasuries 
                   SET balance = balance + ?, updated_at = ? 
                   WHERE chat_id=? AND type=?""",
                (amount, int(time.time()), treasury_chat_id, treasury_type)
            )
            if reason:
                conn.execute(
                    """INSERT INTO treasury_log 
                       (chat_id, treasury_type, amount, reason, timestamp) 
                       VALUES (?, ?, ?, ?, ?)""",
                    (treasury_chat_id, treasury_type, amount, reason, int(time.time()))
                )
        
        if conn:
            _add(conn)
        else:
            with self.db.transaction() as conn:
                _add(conn)
        return True
    
    def subtract(self, treasury_type: str, amount: int, reason: str = "", conn=None) -> bool:
        """Списать средства из казны (с проверкой достаточности)"""
        if amount <= 0:
            return False
        
        current = self.get_balance(treasury_type)
        if current < amount:
            raise ValueError(f"Insufficient funds in {treasury_type} treasury: {current} < {amount}")
        
        treasury_chat_id = 0 if treasury_type == 'district' else self.chat_id
        
        def _sub(conn):
            conn.execute(
                """UPDATE treasuries 
                   SET balance = balance - ?, updated_at = ? 
                   WHERE chat_id=? AND type=?""",
                (amount, int(time.time()), treasury_chat_id, treasury_type)
            )
            if reason:
                conn.execute(
                    """INSERT INTO treasury_log 
                       (chat_id, treasury_type, amount, reason, timestamp) 
                       VALUES (?, ?, ?, ?, ?)""",
                    (treasury_chat_id, treasury_type, -amount, reason, int(time.time()))
                )
        
        if conn:
            _sub(conn)
        else:
            with self.db.transaction() as conn:
                _sub(conn)
        return True
    
    def transfer(self, from_type: str, to_type: str, amount: int, reason: str = "", conn=None) -> bool:
        """Перевод между казнами"""
        self.subtract(from_type, amount, f"transfer to {to_type}: {reason}", conn)
        self.add(to_type, amount, f"transfer from {from_type}: {reason}", conn)
        return True
    
    def add_to_reserve(self, amount: int, reason: str = "", conn=None) -> bool:
        """Добавить средства в резерв округа"""
        if amount <= 0:
            return False
        
        def _add(conn):
            conn.execute(
                """UPDATE treasuries 
                   SET reserve = reserve + ?, updated_at = ? 
                   WHERE chat_id=0 AND type='district'""",
                (amount, int(time.time()))
            )
            if reason:
                conn.execute(
                    """INSERT INTO treasury_log 
                       (chat_id, treasury_type, amount, reason, timestamp) 
                       VALUES (0, 'district_reserve', ?, ?, ?)""",
                    (amount, reason, int(time.time()))
                )
        
        if conn:
            _add(conn)
        else:
            with self.db.transaction() as conn:
                _add(conn)
        return True
    
    def transfer_reserve_to_balance(self, conn=None) -> int:
        """
        Переводит резерв в основную казну округа, если резерв >= 30% от казны.
        Возвращает сумму перевода.
        """
        balance = self.get_balance('district')
        reserve = self.get_reserve()
        
        if reserve >= balance * RESERVE_TRANSFER_THRESHOLD:
            # Переводим ВЕСЬ резерв в основную казну
            def _transfer(conn):
                conn.execute(
                    """UPDATE treasuries 
                       SET balance = balance + ?, reserve = 0, updated_at = ? 
                       WHERE chat_id=0 AND type='district'""",
                    (reserve, int(time.time()))
                )
                conn.execute(
                    """INSERT INTO treasury_log 
                       (chat_id, treasury_type, amount, reason, timestamp) 
                       VALUES (0, 'district', ?, 'reserve transfer', ?)""",
                    (reserve, int(time.time()))
                )
            
            if conn:
                _transfer(conn)
            else:
                with self.db.transaction() as conn:
                    _transfer(conn)
            
            logger.info(f"Transferred {reserve} from reserve to district balance")
            return reserve
        
        return 0
    
    def get_all_balances(self) -> Dict[str, int]:
        """Получить балансы всех казён для этого чата (без кэша)"""
        result = {}
        for t in self.TREASURY_TYPES:
            result[t] = self.get_balance(t)
        return result


class ResourceSystem:
    """Система ресурсов и склада"""
    
    def __init__(self, db: Database, chat_id: int):
        self.db = db
        self.chat_id = chat_id
        self._ensure_warehouse()
    
    def _ensure_warehouse(self):
        """Гарантирует наличие записей для всех ресурсов"""
        for resource in RESOURCE_TYPES:
            self.db.execute(
                """INSERT OR IGNORE INTO warehouse 
                   (chat_id, resource_key, quantity) VALUES (?, ?, 0)""",
                (self.chat_id, resource)
            )
            self.db.execute(
                """INSERT OR IGNORE INTO resource_prices 
                   (chat_id, resource_key, price, updated_at) VALUES (?, ?, ?, ?)""",
                (self.chat_id, resource, RESOURCE_BASE_PRICES[resource], int(time.time()))
            )
    
    def get_quantity(self, resource_key: str) -> int:
        """Получить количество ресурса на складе (без кэша)"""
        result = self.db.execute(
            "SELECT quantity FROM warehouse WHERE chat_id=? AND resource_key=?",
            (self.chat_id, resource_key),
            fetch_one=True,
            use_cache=False
        )
        return result['quantity'] if result else 0
    
    def add(self, resource_key: str, amount: int, conn=None) -> bool:
        """Добавить ресурсы на склад"""
        if amount <= 0:
            return False
        
        def _add(conn):
            conn.execute(
                """UPDATE warehouse SET quantity = quantity + ? 
                   WHERE chat_id=? AND resource_key=?""",
                (amount, self.chat_id, resource_key)
            )
        
        if conn:
            _add(conn)
        else:
            with self.db.transaction() as conn:
                _add(conn)
        return True
    
    def remove(self, resource_key: str, amount: int, conn=None) -> bool:
        """Списать ресурсы со склада (с проверкой)"""
        if amount <= 0:
            return False
        
        current = self.get_quantity(resource_key)
        if current < amount:
            raise ValueError(f"Not enough {resource_key} in warehouse: {current} < {amount}")
        
        def _remove(conn):
            conn.execute(
                """UPDATE warehouse SET quantity = quantity - ? 
                   WHERE chat_id=? AND resource_key=?""",
                (amount, self.chat_id, resource_key)
            )
        
        if conn:
            _remove(conn)
        else:
            with self.db.transaction() as conn:
                _remove(conn)
        return True
    
    def get_price(self, resource_key: str) -> int:
        """Получить текущую цену ресурса"""
        result = self.db.execute(
            "SELECT price FROM resource_prices WHERE chat_id=? AND resource_key=?",
            (self.chat_id, resource_key),
            fetch_one=True,
            use_cache=False
        )
        return result['price'] if result else RESOURCE_BASE_PRICES[resource_key]
    
    def update_price(self, resource_key: str, new_price: int, conn=None):
        """Обновить цену ресурса"""
        def _update(conn):
            conn.execute(
                """UPDATE resource_prices 
                   SET price=?, updated_at=? 
                   WHERE chat_id=? AND resource_key=?""",
                (new_price, int(time.time()), self.chat_id, resource_key)
            )
        
        if conn:
            _update(conn)
        else:
            with self.db.transaction() as conn:
                _update(conn)
    
    def record_consumption(self, user_id: int, resource_key: str, amount: int, conn=None):
        """Записать потребление ресурса пользователем"""
        self.db.record_resource_usage(user_id, self.chat_id, resource_key, amount, conn)


class TaxSystem:
    """Налоговая система"""
    
    def __init__(self, db: Database):
        self.db = db
    
    def calculate_tax(self, amount: int) -> int:
        """Рассчитать сумму налога по прогрессивной шкале"""
        for limit, rate in TAX_BRACKETS:
            if amount <= limit:
                return int(amount * rate)
        return int(amount * 0.20)  # на всякий случай
    
    def split_tax(self, tax_amount: int, chat_id: int, treasury: TreasurySystem, 
                 reason: str = "", conn=None) -> Tuple[int, int]:
        """
        Распределение налога:
        - 20% в игровую казну
        - 80% в казну тюрьмы
        Возвращает (to_game, to_prison)
        """
        to_game = int(tax_amount * TAX_TO_GAME_PERCENT)
        to_prison = tax_amount - to_game
        
        if to_game > 0:
            treasury.add('game', to_game, f"{reason} (tax share)", conn)
        if to_prison > 0:
            treasury.add('prison', to_prison, f"{reason} (tax share)", conn)
        
        return to_game, to_prison
    
    def apply_tax(self, amount: int, user_id: int, chat_id: int, 
                 treasury: TreasurySystem, reason: str = "", conn=None) -> int:
        """
        Применить налог к операции.
        Возвращает сумму налога.
        """
        tax = self.calculate_tax(amount)
        if tax == 0:
            return 0
        
        # Распределяем по казнам
        self.split_tax(tax, chat_id, treasury, reason, conn)
        
        return tax
    
    def apply_crime_tax(self, profit: int, chat_id: int, treasury: TreasurySystem, 
                       conn=None) -> int:
        """
        Специальный налог на криминал: 20% в блатную казну.
        Возвращает сумму налога.
        """
        tax = int(profit * 0.20)
        if tax == 0:
            return 0
        
        treasury.add('blatskaya', tax, "crime tax", conn)
        return tax


class DistrictLimitSystem:
    """Система лимитов округа на закупку ресурсов"""
    
    def __init__(self, db: Database):
        self.db = db
    
    def calculate_limits(self, chat_id: int, date: str = None):
        """
        Рассчитать лимиты для конкретной тюрьмы на указанную дату.
        Если date не указана, используется завтрашняя дата.
        Формула: общее_количество_игроков * 10 * среднее_потребление_на_пользователя
        """
        if date is None:
            # Лимиты на завтра
            date = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
        
        # Общее количество игроков в тюрьме
        total_players = self.db.execute(
            "SELECT COUNT(*) as cnt FROM users WHERE chat_id=?",
            (chat_id,),
            fetch_one=True,
            use_cache=False
        )['cnt']
        
        if total_players == 0:
            return
        
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        
        for resource in RESOURCE_TYPES:
            # Получаем всех пользователей, кто потреблял этот ресурс за последние 24 часа
            consumers = self.db.execute(
                """SELECT user_id, SUM(amount) as total
                   FROM user_resource_usage
                   WHERE chat_id=? AND resource_key=? AND period_date=?
                   GROUP BY user_id""",
                (chat_id, resource, yesterday),
                fetch_all=True,
                use_cache=False
            ) or []
            
            if consumers:
                # Среднее потребление среди тех, кто потреблял
                total_consumed = sum(c['total'] for c in consumers)
                avg_consumption = total_consumed // len(consumers)
            else:
                avg_consumption = DISTRICT_LIMIT_DEFAULT_AVG
            
            # Лимит = общее_количество_игроков * множитель * среднее_потребление
            limit = total_players * DISTRICT_LIMIT_MULTIPLIER * avg_consumption
            
            # Сохраняем лимит
            self.db.execute("""
                INSERT INTO district_limits (resource_key, chat_id, limit_amount, used_amount, period_date)
                VALUES (?, ?, ?, 0, ?)
                ON CONFLICT(resource_key, chat_id, period_date) 
                DO UPDATE SET limit_amount = excluded.limit_amount
            """, (resource, chat_id, limit, date))
    
    def get_remaining_limit(self, resource_key: str, chat_id: int, date: str = None) -> int:
        """Получить оставшийся лимит на указанную дату"""
        if date is None:
            date = time.strftime("%Y-%m-%d")
        
        result = self.db.execute(
            """SELECT limit_amount, used_amount 
               FROM district_limits 
               WHERE resource_key=? AND chat_id=? AND period_date=?""",
            (resource_key, chat_id, date),
            fetch_one=True,
            use_cache=False
        )
        if result:
            return result['limit_amount'] - result['used_amount']
        return 0
    
    def consume_limit(self, resource_key: str, chat_id: int, amount: int, 
                     date: str = None, conn=None) -> bool:
        """Использовать часть лимита (при продаже ресурсов округу)"""
        if date is None:
            date = time.strftime("%Y-%m-%d")
        
        remaining = self.get_remaining_limit(resource_key, chat_id, date)
        if remaining < amount:
            return False
        
        def _consume(conn):
            conn.execute("""
                UPDATE district_limits 
                SET used_amount = used_amount + ?
                WHERE resource_key=? AND chat_id=? AND period_date=?
            """, (amount, resource_key, chat_id, date))
        
        if conn:
            _consume(conn)
        else:
            with self.db.transaction() as conn:
                _consume(conn)
        return True


class SalarySystem:
    """Система зарплат и рабочих мест"""
    
    # Максимальные зарплаты по типам работ (из конфига)
    MAX_SALARIES = {
        'work_kitchen': 15,
        'work_workshop': 20,
        'work_library': 10,
        'work_sawmill': 25,
        'work_field': 30
    }
    
    def __init__(self, db: Database, chat_id: int, treasury: TreasurySystem):
        self.db = db
        self.chat_id = chat_id
        self.treasury = treasury
        self.daily_fund = 0
        self.used_fund = 0
        self.last_reset = 0
    
    def reset_fund(self):
        """Сброс фонда (вызывается ежедневно)"""
        prison_balance = self.treasury.get_balance('prison')
        self.daily_fund = int(prison_balance * SALARY_PERCENT)
        self.used_fund = 0
        self.last_reset = int(time.time())
        logger.info(f"Salary fund reset for chat {self.chat_id}: {self.daily_fund}")
    
    def get_available_fund(self) -> int:
        """Получить доступный остаток фонда"""
        # Проверяем, не пора ли сбросить (если прошло больше 24 часов)
        if time.time() - self.last_reset > 86400:
            self.reset_fund()
        return self.daily_fund - self.used_fund
    
    def allocate_work(self, work_type: str) -> Tuple[bool, int]:
        """
        Проверить, есть ли место в фонде для работы.
        Возвращает (можно_ли_работать, максимальная_зарплата_для_этой_работы)
        """
        max_salary = self.MAX_SALARIES.get(work_type, 15)
        
        if self.get_available_fund() < max_salary:
            return False, max_salary
        
        # Резервируем максимальную сумму
        self.used_fund += max_salary
        return True, max_salary
    
    def finalize_work(self, work_type: str, actual_payout: int):
        """
        Завершить работу: вернуть разницу между зарезервированной и фактической зарплатой
        """
        max_salary = self.MAX_SALARIES.get(work_type, 15)
        diff = max_salary - actual_payout
        
        if diff > 0:
            self.used_fund -= diff
            # Разница остаётся в казне (мы её не тратили)


class MarketSystem:
    """Система магазина с динамическими ценами и учётом спроса"""

    def __init__(self, db: Database, chat_id: int, treasury: TreasurySystem, economy_manager):
        self.db = db
        self.chat_id = chat_id
        self.treasury = treasury
        self.economy_manager = economy_manager
        self._ensure_sales_table()

    def _ensure_sales_table(self):
        """Создаёт таблицу для статистики продаж, если её нет"""
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS shop_sales (
                chat_id INTEGER,
                item_key TEXT,
                sale_date TEXT,
                sold_count INTEGER DEFAULT 0,
                PRIMARY KEY (chat_id, item_key, sale_date)
            )
        """)

    def record_sale(self, item_key: str, quantity: int = 1, conn=None):
        """Записывает факт продажи товара (увеличение счётчика)"""
        today = time.strftime("%Y-%m-%d")
        def _record(conn):
            conn.execute("""
                INSERT INTO shop_sales (chat_id, item_key, sale_date, sold_count)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id, item_key, sale_date) DO UPDATE SET
                    sold_count = sold_count + excluded.sold_count
            """, (self.chat_id, item_key, today, quantity))
        if conn:
            _record(conn)
        else:
            with self.db.transaction() as conn:
                _record(conn)

    def get_sales_stats(self, date: str = None) -> dict:
        """Возвращает словарь {item_key: sold_count} за указанную дату (по умолчанию вчера)"""
        if date is None:
            date = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        rows = self.db.execute(
            "SELECT item_key, sold_count FROM shop_sales WHERE chat_id=? AND sale_date=?",
            (self.chat_id, date),
            fetch_all=True,
            use_cache=False
        ) or []
        return {row['item_key']: row['sold_count'] for row in rows}

    def restock_from_sale(self, item_key: str, conn=None):
        """
        При продаже предмета игроком (sell) – увеличиваем количество в магазине на 1,
        как будто государство выкупило предмет.
        """
        def _restock(conn):
            # Проверяем, есть ли такой товар в магазине
            existing = conn.execute(
                "SELECT quantity FROM shop_items WHERE chat_id=? AND item_key=?",
                (self.chat_id, item_key)
            ).fetchone()
            
            if existing:
                # Если есть, увеличиваем количество
                conn.execute("""
                    UPDATE shop_items SET quantity = quantity + 1
                    WHERE chat_id=? AND item_key=?
                """, (self.chat_id, item_key))
            else:
                # Если товара нет в магазине (например, его исключили из ассортимента),
                # не добавляем (или можно добавить с ценой по умолчанию)
                pass
        if conn:
            _restock(conn)
        else:
            with self.db.transaction() as conn:
                _restock(conn)

    def clean_old_sales(self, days=30):
        """Удаляет записи о продажах старше days дней"""
        cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
        self.db.execute("DELETE FROM shop_sales WHERE sale_date < ?", (cutoff,))

    def update_prices_and_stock(self):
        """
        Ежедневное обновление цен и ассортимента магазина.
        - Цены на товары зависят от общей денежной массы (инфляция).
        - Бюджет на закупку = 20% казны тюрьмы.
        - Распределение бюджета между товарами с учётом спроса за предыдущий день.
        """
        from config import ITEMS, SHOP_AVAILABLE_ITEMS, SHOP_DEMAND_FACTOR

        # Получаем инфляционный коэффициент для магазина
        inflation_factor = self.economy_manager.get_inflation_factor("shop")

        # Бюджет на закупку = 20% казны тюрьмы
        prison_balance = self.treasury.get_balance('prison')
        purchase_budget = int(prison_balance * SHOP_PERCENT)

        # Получаем статистику продаж за вчера
        sales_stats = self.get_sales_stats()  # за вчера

        # Определяем список товаров для магазина
        available_items = [key for key in SHOP_AVAILABLE_ITEMS if key in ITEMS]

        if not available_items:
            logger.warning(f"No available items for shop in chat {self.chat_id}")
            return

        # Рассчитываем "вес" каждого товара на основе продаж
        total_sales = sum(sales_stats.values())
        weights = {}
        
        # Базовая равномерная доля
        base_weight = 1.0 / len(available_items)
        
        for key in available_items:
            if total_sales > 0:
                # Вес = (доля продаж * фактор спроса) + (базовая доля * (1 - фактор спроса))
                sales_share = sales_stats.get(key, 0) / total_sales
                weight = sales_share * SHOP_DEMAND_FACTOR + base_weight * (1 - SHOP_DEMAND_FACTOR)
            else:
                # Если продаж не было, все товары равны
                weight = base_weight
            weights[key] = weight

        # Нормализуем веса (на всякий случай, хотя сумма должна быть 1)
        total_weight = sum(weights.values())
        if total_weight > 0:
            for key in weights:
                weights[key] /= total_weight

        # Очищаем старые записи
        self.db.execute("DELETE FROM shop_items WHERE chat_id=?", (self.chat_id,))

        # Для каждого товара вычисляем цену с учётом инфляции и количество
        for item_key in available_items:
            item_data = ITEMS[item_key]
            base_price = item_data['price']
            # Цена с учётом инфляции
            new_price = int(base_price * inflation_factor)
            if new_price < 1:
                new_price = 1

            # Количество, которое можем купить на выделенную долю бюджета
            allocated_budget = int(purchase_budget * weights[item_key])
            max_qty = allocated_budget // new_price if new_price > 0 else 0

            if max_qty > 0:
                self.db.execute(
                    """INSERT INTO shop_items 
                       (chat_id, item_key, price, quantity, updated_at) 
                       VALUES (?, ?, ?, ?, ?)""",
                    (self.chat_id, item_key, new_price, max_qty, int(time.time()))
                )
                logger.debug(f"Shop: {item_key} price={new_price}, qty={max_qty} (weight={weights[item_key]:.3f})")

        logger.info(f"Shop updated for chat {self.chat_id}: budget={purchase_budget}, "
                   f"inflation={inflation_factor:.2f}, total items={len(available_items)}")

    def get_item_info(self, item_key: str) -> Optional[Dict]:
        """Получить информацию о товаре в магазине"""
        return self.db.execute(
            "SELECT * FROM shop_items WHERE chat_id=? AND item_key=?",
            (self.chat_id, item_key),
            fetch_one=True,
            use_cache=False
        )

    def get_all_items(self) -> List[Dict]:
        """Получить все товары в магазине"""
        return self.db.execute(
            "SELECT * FROM shop_items WHERE chat_id=? ORDER BY item_key",
            (self.chat_id,),
            fetch_all=True,
            use_cache=False
        ) or []

    def get_total_shop_value(self) -> int:
        """Общая стоимость всех товаров в магазине (по текущим ценам)"""
        items = self.get_all_items()
        total = 0
        for item in items:
            total += item['price'] * item['quantity']
        return total


class BonusFundSystem:
    """Система фонда бонусов (ежедневные награды)"""
    
    def __init__(self, db: Database, chat_id: int, treasury: TreasurySystem, economy_manager):
        self.db = db
        self.chat_id = chat_id
        self.treasury = treasury
        self.economy_manager = economy_manager
        self.max_fund = 0
        self.used_fund = 0
        self.last_reset = 0
    
    def reset_fund(self):
        """Сброс фонда (вызывается ежедневно)"""
        prison_balance = self.treasury.get_balance('prison')
        self.max_fund = int(prison_balance * BONUS_PERCENT)
        self.used_fund = 0
        self.last_reset = int(time.time())
        logger.info(f"Bonus fund reset for chat {self.chat_id}: {self.max_fund}")
    
    def get_available_fund(self) -> int:
        """Оставшийся фонд бонусов на сегодня"""
        if time.time() - self.last_reset > 86400:
            self.reset_fund()
        return self.max_fund - self.used_fund
    
    def use_fund(self, amount: int) -> bool:
        """
        Попытка использовать amount из фонда бонусов.
        Возвращает True, если успешно (средства зарезервированы).
        """
        if self.get_available_fund() < amount:
            return False
        self.used_fund += amount
        return True
    
    def get_daily_reward_amount(self) -> int:
        """
        Возвращает рекомендуемую сумму ежедневной награды с учётом инфляции.
        """
        available = self.get_available_fund()
        if available <= 0:
            return 0
        
        # Получаем инфляционный коэффициент для ежедневных бонусов
        inflation_factor = self.economy_manager.get_inflation_factor("daily")
        
        # Базовая награда с учётом инфляции
        base_reward = int(50 * inflation_factor)  # 50 - базовое значение
        base_reward = max(MIN_DAILY_REWARD, min(MAX_DAILY_REWARD, base_reward))
        
        # Но не больше доступного фонда
        return min(base_reward, available)


class EconomyManager:
    """
    Центральный менеджер экономики, объединяющий все подсистемы
    """
    
    def __init__(self, db: Database, chat_id: int):
        self.db = db
        self.chat_id = chat_id
        
        # Подсистемы
        self.treasury = TreasurySystem(db, chat_id)
        self.resource = ResourceSystem(db, chat_id)
        self.tax = TaxSystem(db)
        self.district_limits = DistrictLimitSystem(db)
        self.salary = SalarySystem(db, chat_id, self.treasury)
        self.market = MarketSystem(db, chat_id, self.treasury, self)
        self.bonus = BonusFundSystem(db, chat_id, self.treasury, self)
        
        # Инициализация фондов
        self.salary.reset_fund()
        self.bonus.reset_fund()
        
        # Если в магазине нет товаров, создать начальный ассортимент
        if not self.market.get_all_items():
            self.market.update_prices_and_stock()
        
        logger.info(f"✅ EconomyManager initialized for chat {chat_id}")
    
    def get_inflation_factor(self, impact_type: str = "shop") -> float:
        """
        Возвращает коэффициент инфляции для указанного типа активности.
        
        impact_type может быть: 'work', 'crime', 'shop', 'daily', 'auction', 'heal'
        """
        # Рассчитываем общую денежную массу
        total_money = self._calculate_total_money_supply()
        
        # Базовый коэффициент инфляции
        base_factor = max(1.0, total_money / INFLATION_DENOMINATOR)
        
        # Применяем влияние для конкретного типа
        impact = INFLATION_IMPACT.get(impact_type, 1.0)
        
        # Инфляционный коэффициент = 1 + (base_factor - 1) * impact
        # То есть если impact=0.5, то инфляция будет вполовину слабее
        inflation_factor = 1.0 + (base_factor - 1.0) * impact
        
        return inflation_factor
    
    def _calculate_total_money_supply(self) -> int:
        """
        Общая денежная масса = сумма всех казн + сигареты на руках у игроков
        """
        # Сумма казн (для этого чата + округ)
        treasuries = self.db.execute(
            """SELECT SUM(balance) as total FROM treasuries 
               WHERE (chat_id=? AND type IN ('prison', 'game', 'blatskaya')) 
               OR (chat_id=0 AND type='district')""",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )
        treasury_total = treasuries['total'] if treasuries and treasuries['total'] else 0
        
        # Сигареты у игроков
        players = self.db.execute(
            "SELECT SUM(cigarettes) as total FROM users WHERE chat_id=?",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )
        players_total = players['total'] if players and players['total'] else 0
        
        return treasury_total + players_total
    
    def get_shop_budget_max(self) -> int:
        """Максимальный бюджет магазина на сегодня (20% от казны тюрьмы)"""
        prison_balance = self.treasury.get_balance('prison')
        return int(prison_balance * SHOP_PERCENT)
    
    def get_blatnaya_coefficient(self) -> float:
        """
        Получить коэффициент влияния блатной казны на авантюры.
        Чем больше казна, тем выше коэффициент (от BLAT_COEFF_MIN до BLAT_COEFF_MAX)
        """
        balance = self.treasury.get_balance('blatskaya')
        
        if balance >= BLAT_NORMALIZER:
            return BLAT_COEFF_MAX
        elif balance <= 0:
            return BLAT_COEFF_MIN
        else:
            return BLAT_COEFF_MIN + (balance / BLAT_NORMALIZER) * (BLAT_COEFF_MAX - BLAT_COEFF_MIN)
    
    # ---------- ЕЖЕДНЕВНЫЙ ПЕРЕСЧЁТ ----------
    def daily_update(self):
        """
        Ежедневное обновление экономики (вызывается в 00:05)
        """
        logger.info(f"Starting daily economy update for chat {self.chat_id}")
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        
        with self.db.transaction() as conn:
            # 1. Сбор статистики по работам за вчера
            work_stats = self.db.get_work_stats(self.chat_id, yesterday)
            
            # 2. Расчёт цен закупки ресурсов и выкуп округом
            self._process_resource_purchase(work_stats, conn)
            
            # 3. Расчёт лимитов на следующий день
            self.district_limits.calculate_limits(self.chat_id)
            
            # 4. Содержание камер и банд
            self._charge_maintenance(conn)
            
            # 5. Дотация тюрьме (если нужно)
            self._apply_dotation(conn)
            
            # 6. Аудит игровой казны
            self._audit_game_treasury(conn)
            
            # 7. Пересчёт цен ресурсов
            self._update_resource_prices(conn)
            
            # 8. Обновление магазина
            self.market.update_prices_and_stock()
            
            # 9. Очистка старых записей о продажах
            self.market.clean_old_sales(days=30)
            
            # 10. Сброс зарплатного фонда и фонда бонусов
            self.salary.reset_fund()
            self.bonus.reset_fund()
            
            # 11. Проверка резерва округа
            self.treasury.transfer_reserve_to_balance(conn)
        
        logger.info(f"Daily economy update completed for chat {self.chat_id}")
    
    def _process_resource_purchase(self, work_stats: List[Dict], conn):
        """
        Обработка выкупа ресурсов округом
        """
        from config import WORK_TO_RESOURCE
        
        total_payment = 0
        
        for stat in work_stats:
            work_type = stat['work_type']
            total_salary = stat['total_salary']
            total_resources = stat['total_resources']
            
            if total_resources == 0:
                continue
            
            # Получаем resource_key из WORK_TO_RESOURCE по work_type
            resource_key = WORK_TO_RESOURCE.get(work_type)
            if not resource_key:
                logger.warning(f"No resource mapping for work type {work_type}")
                continue
            
            base_price = RESOURCE_BASE_PRICES.get(resource_key, 10)
            
            # Цена закупки = (базовая_цена * кол-во + зарплаты) / кол-во
            purchase_price = (base_price * total_resources + total_salary) // total_resources
            if purchase_price < 1:
                purchase_price = 1
            
            # Округ выкупает все ресурсы
            amount = total_resources * purchase_price
            
            # Округ платит тюрьме
            self.treasury.subtract('district', amount, f"resource purchase: {resource_key}", conn)
            self.treasury.add('prison', amount, f"sold resources: {resource_key}", conn)
            
            # Ресурсы переходят на склад округа (списываем со склада тюрьмы)
            self.resource.remove(resource_key, total_resources, conn)
            
            total_payment += amount
            
            logger.info(f"District purchased {total_resources} {resource_key} for {amount}")
        
        if total_payment > 0:
            logger.info(f"Total resource purchase: {total_payment}")
    
    def _charge_maintenance(self, conn):
        """
        Списание за содержание камер и банд
        """
        # Камеры
        cells = self.db.execute(
            "SELECT COUNT(*) as cnt FROM cells WHERE chat_id=? AND (user1_id IS NOT NULL OR user2_id IS NOT NULL)",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )
        cell_count = cells['cnt'] if cells else 0
        
        if cell_count > 0:
            # Списание денег
            cell_cost = cell_count * CELL_MAINTENANCE_COST
            try:
                self.treasury.subtract('prison', cell_cost, "cell maintenance", conn)
                self.treasury.add('district', cell_cost, "cell maintenance income", conn)
                
                # Списание досок
                boards_needed = cell_count * CELL_BOARDS_REQUIRED
                self.resource.remove('boards', boards_needed, conn)
                
                logger.info(f"Charged {cell_cost} and {boards_needed} boards for {cell_count} cells")
            except ValueError as e:
                logger.error(f"Failed to charge cell maintenance: {e}")
                # Если не хватает денег или досок - выселяем из камер
                self._evict_all_from_cells(conn)
        
        # Банды
        gangs = self.db.execute(
            """SELECT g.gang_id, COUNT(u.user_id) as members 
               FROM gangs g
               LEFT JOIN users u ON u.gang_id = g.gang_id AND u.chat_id = g.chat_id
               WHERE g.chat_id=?
               GROUP BY g.gang_id""",
            (self.chat_id,),
            fetch_all=True,
            use_cache=False
        ) or []
        
        total_gang_cost = 0
        gangs_to_disband = []
        
        for gang in gangs:
            gang_cost = GANG_BASE_COST + (gang['members'] - 1) * GANG_PER_MEMBER_COST
            total_gang_cost += gang_cost
            gangs_to_disband.append((gang['gang_id'], gang_cost))
        
        if total_gang_cost > 0:
            try:
                self.treasury.subtract('blatskaya', total_gang_cost, "gang maintenance", conn)
                self.treasury.add('district', total_gang_cost, "gang maintenance income", conn)
                logger.info(f"Charged {total_gang_cost} for {len(gangs)} gangs")
            except ValueError as e:
                logger.error(f"Failed to charge gang maintenance: {e}")
                # Если не хватает денег - расформировываем банды, пока не хватит
                blatskaya_balance = self.treasury.get_balance('blatskaya')
                # Сортируем банды по убыванию стоимости (сначала дорогие)
                gangs_to_disband.sort(key=lambda x: x[1], reverse=True)
                
                for gang_id, cost in gangs_to_disband:
                    if blatskaya_balance >= total_gang_cost:
                        break
                    # Расформировываем банду
                    self.db.execute(
                        "UPDATE users SET gang_id=0, gang_rank='' WHERE gang_id=? AND chat_id=?",
                        (gang_id, self.chat_id),
                        conn=conn
                    )
                    self.db.execute(
                        "DELETE FROM gangs WHERE gang_id=?",
                        (gang_id,),
                        conn=conn
                    )
                    total_gang_cost -= cost
                    logger.info(f"Disbanded gang {gang_id} due to insufficient funds")
    
    def _evict_all_from_cells(self, conn):
        """Выселить всех из камер (при нехватке ресурсов)"""
        cells = self.db.execute(
            "SELECT cell_id, user1_id, user2_id FROM cells WHERE chat_id=?",
            (self.chat_id,),
            fetch_all=True,
            use_cache=False
        ) or []
        
        for cell in cells:
            if cell['user1_id']:
                self.db.leave_cell(cell['user1_id'], self.chat_id, conn)
            if cell['user2_id']:
                self.db.leave_cell(cell['user2_id'], self.chat_id, conn)
        
        logger.warning(f"Evicted all from cells in chat {self.chat_id}")
    
    def _apply_dotation(self, conn):
        """
        Дотация округа тюрьме, если казна тюрьмы ниже целевого уровня
        """
        prison_balance = self.treasury.get_balance('prison')
        
        # Количество заключённых
        prisoners = self.db.execute(
            "SELECT COUNT(*) as cnt FROM users WHERE chat_id=?",
            (self.chat_id,),
            fetch_one=True,
            use_cache=False
        )['cnt']
        
        target = PRISON_TARGET_BASE + prisoners * PRISON_TARGET_PER_PRISONER
        
        if prison_balance < target:
            deficit = target - prison_balance
            try:
                self.treasury.transfer('district', 'prison', deficit, "daily dotation", conn)
                logger.info(f"Applied dotation of {deficit} to prison (target {target})")
            except ValueError as e:
                logger.error(f"Failed to apply dotation: {e}")
    
    def _audit_game_treasury(self, conn):
        """
        Аудит игровой казны: излишек → в тюрьму, недостаток ← из тюрьмы
        """
        game_balance = self.treasury.get_balance('game')
        
        # Активные игроки за 24ч
        cutoff = int(time.time()) - 86400
        active = self.db.execute(
            "SELECT COUNT(DISTINCT user_id) as cnt FROM events_log WHERE chat_id=? AND timestamp>?",
            (self.chat_id, cutoff),
            fetch_one=True,
            use_cache=False
        )['cnt'] or 1  # минимум 1, чтобы не делить на ноль
        
        target = GAME_TARGET_BASE + active * GAME_TARGET_PER_ACTIVE
        
        if game_balance > target:
            surplus = game_balance - target
            self.treasury.transfer('game', 'prison', surplus, "game treasury surplus", conn)
            logger.info(f"Transferred {surplus} surplus from game to prison")
        elif game_balance < target:
            deficit = target - game_balance
            try:
                self.treasury.transfer('prison', 'game', deficit, "game treasury top-up", conn)
                logger.info(f"Topped up game treasury with {deficit} from prison")
            except ValueError as e:
                logger.error(f"Failed to top up game treasury: {e}")
    
    def _update_resource_prices(self, conn):
        """
        Пересчёт цен на ресурсы на основе спроса и предложения
        """
        from config import RESOURCE_TYPES, WORK_TO_RESOURCE
        
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        
        # Сначала получаем все работы за вчера, чтобы сгруппировать по ресурсам
        work_stats = self.db.execute(
            "SELECT * FROM work_stats WHERE chat_id=? AND period_date=?",
            (self.chat_id, yesterday),
            fetch_all=True,
            use_cache=False
        ) or []
        
        # Группируем производство по ресурсам
        production_by_resource = {}
        for stat in work_stats:
            work_type = stat['work_type']
            total_resources = stat['total_resources']
            
            # Получаем resource_key из WORK_TO_RESOURCE
            resource_key = WORK_TO_RESOURCE.get(work_type)
            if resource_key:
                if resource_key not in production_by_resource:
                    production_by_resource[resource_key] = 0
                production_by_resource[resource_key] += total_resources
        
        for resource in RESOURCE_TYPES:
            # Получаем потребление за вчера
            consumption = self.db.execute(
                "SELECT SUM(amount) as total FROM user_resource_usage WHERE chat_id=? AND resource_key=? AND period_date=?",
                (self.chat_id, resource, yesterday),
                fetch_one=True,
                use_cache=False
            )
            consumed = consumption['total'] if consumption and consumption['total'] else 0
            
            # Получаем производство за вчера из нашей сгруппированной статистики
            produced = production_by_resource.get(resource, 0)
            
            current_price = self.resource.get_price(resource)
            
            # Простая формула: если потребление > производства, цена растёт
            if produced > 0:
                ratio = consumed / produced
                if ratio > 1.2:  # потребление значительно выше производства
                    new_price = int(current_price * 1.1)  # +10%
                elif ratio < 0.8:  # производство значительно выше потребления
                    new_price = max(5, int(current_price * 0.9))  # -10% (минимум 5)
                else:
                    new_price = current_price
            else:
                new_price = current_price
            
            self.resource.update_price(resource, new_price, conn)
