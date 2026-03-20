import threading
import time
import random
import json
from datetime import datetime, timedelta
from utils import now, create_beautiful_message, cooldown_ok, format_time
from config import *
from keyboards import main_ikb

class EventManager:
    def __init__(self, bot, db, chat_id, chat_systems_ref=None):
        self.bot = bot
        self.db = db
        self.chat_id = chat_id
        self.chat_systems_ref = chat_systems_ref
        self.running = True
        self.start_background_tasks()

    def start_background_tasks(self):
        """Запускает фоновые задачи"""
        # Проверка здоровья каждую минуту
        threading.Thread(target=self.health_regen_task, daemon=True).start()

        # Проверка карцера каждые 30 секунд
        threading.Thread(target=self.check_carcer_task, daemon=True).start()

        # Проверка баффов/дебаффов каждые 30 секунд
        threading.Thread(target=self.check_buffs_task, daemon=True).start()

        # Глобальные события каждые 3 часа по расписанию
        threading.Thread(target=self.scheduled_global_event_task, daemon=True).start()

        # Очистка просроченных приглашений
        threading.Thread(target=self.cleanup_expired_invitations_task, daemon=True).start()

        # Ежедневный пересчёт экономики
        threading.Thread(target=self.daily_update_task, daemon=True).start()

    def health_regen_task(self):
        """Регенерация здоровья"""
        while self.running:
            time.sleep(60)
            try:
                current_time = now()
                users = self.db.get_all_users(self.chat_id)
                for user in users:
                    if user.get("is_in_carcer", 0) == 1 and user.get("carcer_until", 0) > current_time:
                        continue
                    
                    # Проверяем наличие дебаффа эпидемии
                    regen_amount = HEALTH_REGEN_PER_HOUR // 60
                    debuffs = json.loads(user.get("active_debuffs", "[]"))
                    if "epidemic_regen" in debuffs:
                        regen_amount = regen_amount // 2
                    
                    if regen_amount != 0 and user["health"] < MAX_HEALTH:
                        new_health = min(MAX_HEALTH, user["health"] + regen_amount)
                        if new_health != user["health"]:
                            self.db.update_user(user["user_id"], self.chat_id, health=new_health)
            except Exception as e:
                print(f"Ошибка в health_regen_task: {e}")

    def check_carcer_task(self):
        """Проверка карцера"""
        while self.running:
            time.sleep(30)
            try:
                current_time = now()
                users_in_carcer = self.db.get_users_in_carcer(self.chat_id, current_time)
                for user in users_in_carcer:
                    if user["carcer_until"] <= current_time:
                        healed_health = min(MAX_HEALTH, user["health"] + CARCER_HEAL_RATE)
                        self.db.update_user(
                            user["user_id"], self.chat_id,
                            is_in_carcer=0,
                            carcer_until=0,
                            health=healed_health
                        )
                        try:
                            self.bot.send_message(
                                user["user_id"],
                                create_beautiful_message(
                                    "🔓 ВЫШЕЛ ИЗ КАРЦЕРА",
                                    f"Ты отбыл наказание и вышел из карцера!\n"
                                    f"❤️ Здоровье восстановлено до {healed_health}\n"
                                    f"⚠️ Впредь будь осторожнее!",
                                    "💪 Возвращайся к делам!"
                                ),
                                reply_markup=main_ikb()
                            )
                        except BaseException:
                            pass
            except Exception as e:
                print(f"Ошибка в check_carcer_task: {e}")

    def cleanup_expired_invitations_task(self):
        """Очистка просроченных приглашений"""
        while self.running:
            time.sleep(60)
            try:
                self.db.cleanup_expired_invitations()
            except Exception as e:
                print(f"Ошибка в cleanup_expired_invitations_task: {e}")

    def check_buffs_task(self):
        """Проверяет истечение баффов/дебаффов"""
        while self.running:
            time.sleep(30)
            try:
                current_time = now()
                users_with_buffs = self.db.get_users_with_active_buffs(self.chat_id, current_time)
                for user in users_with_buffs:
                    if user["buffs_until"] <= current_time:
                        self.db.update_user(
                            user["user_id"], self.chat_id,
                            active_buffs="[]",
                            active_debuffs="[]",
                            buffs_until=0
                        )
                        try:
                            self.bot.send_message(
                                user["user_id"],
                                "⏰ Срок действия баффов/дебаффов истек!",
                                reply_markup=main_ikb()
                            )
                        except BaseException:
                            pass
            except Exception as e:
                print(f"Ошибка в check_buffs_task: {e}")

    def scheduled_global_event_task(self):
        """Глобальные события по расписанию (каждые 3 часа)"""
        while self.running:
            try:
                now_time = datetime.now()
                current_hour = now_time.hour
                next_hour = ((current_hour // 3) + 1) * 3
                if next_hour >= 24:
                    next_hour = 0
                    next_run = now_time.replace(hour=next_hour, minute=0, second=0, microsecond=0) + timedelta(days=1)
                else:
                    next_run = now_time.replace(hour=next_hour, minute=0, second=0, microsecond=0)
                sleep_seconds = (next_run - now_time).total_seconds()
                print(f"Следующее глобальное событие в {next_run.strftime('%H:%M')}, через {sleep_seconds/3600:.1f} часов")
                time.sleep(sleep_seconds)
                # Запускаем глобальное событие со случайным шансом
                self.trigger_global_event()
            except Exception as e:
                print(f"Ошибка в scheduled_global_event_task: {e}")
                time.sleep(60)

    def daily_update_task(self):
        """Ежедневный пересчёт экономики в 00:05"""
        while self.running:
            try:
                now_time = datetime.now()
                next_run = now_time.replace(hour=0, minute=5, second=0, microsecond=0)
                if now_time >= next_run:
                    next_run += timedelta(days=1)
                sleep_seconds = (next_run - now_time).total_seconds()
                print(f"Следующий daily_update через {sleep_seconds/3600:.1f} часов")
                time.sleep(sleep_seconds)
                if self.chat_systems_ref:
                    for chat_id, systems in self.chat_systems_ref.items():
                        try:
                            if hasattr(systems, 'economy_manager') and systems.economy_manager:
                                systems.economy_manager.daily_update()
                                print(f"Daily update completed for chat {chat_id}")
                        except Exception as e:
                            print(f"Error in daily_update for chat {chat_id}: {e}")
            except Exception as e:
                print(f"Error in daily_update_task: {e}")
                time.sleep(60)

    def trigger_global_event(self, force=False):
        """Выбирает и запускает случайное глобальное событие с учётом условий"""
        # Проверяем количество банд в чате
        gangs = self.db.execute(
            "SELECT COUNT(*) as cnt FROM gangs WHERE chat_id=?",
            (self.chat_id,),
            fetch_one=True
        )['cnt'] or 0
        
        # Фильтруем события по количеству банд
        available_events = [e for e in GLOBAL_EVENTS if e["min_gangs"] <= gangs]
        
        if not available_events:
            print("Нет доступных событий для текущего чата")
            return
        
        # Выбираем событие с учётом веса
        weights = [e["weight"] for e in available_events]
        total_weight = sum(weights)
        r = random.randint(1, total_weight)
        cumulative = 0
        selected = None
        for i, event in enumerate(available_events):
            cumulative += weights[i]
            if r <= cumulative:
                selected = event
                break
        
        if not selected:
            selected = random.choice(available_events)
        
        # Запускаем выбранное событие
        event_func = getattr(self, selected["func"], None)
        if event_func:
            if force or random.randint(1, 100) <= 50:
                event_func()
            else:
                print(f"Событие {selected['name']} не произошло (50% шанс)")
        else:
            print(f"Функция {selected['func']} не найдена")

    # ========== ОСНОВНЫЕ СОБЫТИЯ ==========
    
    def event_riot(self):
        """Бунт в зоне"""
        msg = create_beautiful_message(
            "🔥 БУНТ В ЗОНЕ!",
            "Зеки подняли бунт! Охрана вводит усиленный режим.\n\n"
            "📢 Всем зекам:\n"
            "• Работа приостановлена на 1 час\n"
            "• Авантюры опаснее на 20%\n"
            "• Шанс попасть в карцер +30%\n\n"
            "⚠️ Событие продлится 2 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Применяем эффекты ко всем пользователям
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                debuffs = json.loads(user.get("active_debuffs", "[]"))
                
                # Добавляем дебаффы
                if "riot_work_block" not in debuffs:
                    debuffs.append("riot_work_block")
                if "riot_crime_penalty" not in debuffs:
                    debuffs.append("riot_crime_penalty")
                if "riot_carcer_chance" not in debuffs:
                    debuffs.append("riot_carcer_chance")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 7200)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    active_debuffs=json.dumps(debuffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события riot: {e}")

    def event_epidemic(self):
        """Эпидемия"""
        msg = create_beautiful_message(
            "🤒 ЭПИДЕМИЯ!",
            "В зоне вспышка болезни! Медпункт переполнен.\n\n"
            "⚠️ Всем зекам:\n"
            "• Здоровье восстанавливается на 50% медленнее\n"
            "• Цена лечения +50%\n"
            "• Шанс заразиться при работе +15%\n\n"
            "💡 Рекомендуется лечиться заранее"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                debuffs = json.loads(user.get("active_debuffs", "[]"))
                
                if "epidemic_heal_cost" not in debuffs:
                    debuffs.append("epidemic_heal_cost")
                if "epidemic_regen" not in debuffs:
                    debuffs.append("epidemic_regen")
                if "epidemic_infection" not in debuffs:
                    debuffs.append("epidemic_infection")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 7200)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    active_debuffs=json.dumps(debuffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события epidemic: {e}")

    def event_food_supply(self):
        """Поставка еды"""
        msg = create_beautiful_message(
            "🍖 ПОСТАВКА ЕДЫ!",
            "Привезли свежую поставку продуктов!\n\n"
            "🎁 Всем зекам:\n"
            "• Работа дает +20% сигарет\n"
            "• Производство ресурсов +50%\n"
            "• В магазине скидка 30% на еду\n\n"
            "⚡ Событие продлится 2 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                
                if "food_work_bonus" not in buffs:
                    buffs.append("food_work_bonus")
                if "food_resource_bonus" not in buffs:
                    buffs.append("food_resource_bonus")
                if "food_shop_discount" not in buffs:
                    buffs.append("food_shop_discount")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 7200)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события food_supply: {e}")

    def event_guard_raid(self):
        """Рейд охраны"""
        msg = create_beautiful_message(
            "👮 РЕЙД ОХРАНЫ!",
            "Охрана проводит внеплановую проверку!\n\n"
            "⚠️ Всем зекам:\n"
            "• Шанс потерять предметы +25%\n"
            "• Сигареты могут быть конфискованы\n"
            "• Карцер за нарушения +50%\n\n"
            "💡 Спрячь ценности!"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Применяем мгновенные эффекты
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                # 30% шанс потерять предмет (увеличено до 30% из-за события)
                if random.randint(1, 100) <= 30:
                    inventory = self.db.get_inventory(user["user_id"], self.chat_id)
                    if inventory:
                        item = random.choice(inventory)
                        self.db.remove_item(user["user_id"], self.chat_id, item["item_key"], 1)
                        try:
                            from utils import get_item_display_name
                            item_display_name = get_item_display_name(item["item_key"])
                            self.bot.send_message(
                                user["user_id"],
                                f"👮 Охрана конфисковала {item_display_name} во время рейда!",
                                reply_markup=main_ikb()
                            )
                        except BaseException:
                            pass

                # 25% шанс потерять сигареты (увеличено)
                if random.randint(1, 100) <= 25:
                    loss_percent = random.randint(10, 20)  # больше обычного
                    loss = max(1, user["cigarettes"] * loss_percent // 100)
                    new_cigarettes = max(0, user["cigarettes"] - loss)
                    if loss > 0:
                        self.db.update_user(user["user_id"], self.chat_id, cigarettes=new_cigarettes)
                        try:
                            self.bot.send_message(
                                user["user_id"],
                                f"👮 Охрана конфисковала {loss}🚬 во время рейда!",
                                reply_markup=main_ikb()
                            )
                        except BaseException:
                            pass
            
            # Добавляем временные дебаффы
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                debuffs = json.loads(user.get("active_debuffs", "[]"))
                
                if "raid_item_loss" not in debuffs:
                    debuffs.append("raid_item_loss")
                if "raid_cigarette_loss" not in debuffs:
                    debuffs.append("raid_cigarette_loss")
                if "raid_carcer_penalty" not in debuffs:
                    debuffs.append("raid_carcer_penalty")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 3600)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    active_debuffs=json.dumps(debuffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события guard_raid: {e}")

    def event_black_market(self):
        """Чёрный рынок"""
        msg = create_beautiful_message(
            "💀 ЧЁРНЫЙ РЫНОК!",
            "В зону завезли контрабанду!\n\n"
            "🎁 Всем зекам:\n"
            "• В магазине появились редкие предметы\n"
            "• Скидка 20% на оружие и наркотики\n"
            "• Налог на покупки +5%\n\n"
            "⚡ Событие продлится 2 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Временно добавляем редкие предметы в магазин
            # Это будет обрабатываться в market_system при следующем обновлении
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                
                if "blackmarket_items" not in buffs:
                    buffs.append("blackmarket_items")
                if "blackmarket_discount" not in buffs:
                    buffs.append("blackmarket_discount")
                if "blackmarket_tax" not in buffs:
                    buffs.append("blackmarket_tax")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 7200)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события black_market: {e}")

    def event_inflation(self):
        """Инфляция"""
        msg = create_beautiful_message(
            "📈 ИНФЛЯЦИЯ!",
            "Экономика тюрьмы перегревается!\n\n"
            "📊 Всем зекам:\n"
            "• Цены в магазине +50%\n"
            "• Зарплаты +30%\n"
            "• Авантюры +20%\n\n"
            "⚡ Событие продлится 3 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                
                if "inflation_shop" not in buffs:
                    buffs.append("inflation_shop")
                if "inflation_salary" not in buffs:
                    buffs.append("inflation_salary")
                if "inflation_crime" not in buffs:
                    buffs.append("inflation_crime")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 10800)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события inflation: {e}")

    # ========== БАНДИТСКИЕ СОБЫТИЯ ==========
    
    def event_gang_fight(self):
        """Бандитская разборка"""
        msg = create_beautiful_message(
            "⚔️ БАНДИТСКАЯ РАЗБОРКА!",
            "Война между бандами выходит на новый уровень!\n\n"
            "📢 Всем членам банд:\n"
            "• Урон в войнах +10%\n"
            "• Блатная казна уменьшена на 5%\n"
            "• Лечение в лазарете запрещено\n\n"
            "⚡ Событие продлится 4 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Уменьшаем блатную казну на 5%
            if self.chat_systems_ref and self.chat_id in self.chat_systems_ref:
                economy = self.chat_systems_ref[self.chat_id].economy_manager
                if economy:
                    blatskaya = economy.treasury.get_balance('blatskaya')
                    tax = int(blatskaya * 0.05)
                    economy.treasury.subtract('blatskaya', tax, "gang fight event")
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                if user["gang_id"] > 0:
                    buffs = json.loads(user.get("active_buffs", "[]"))
                    debuffs = json.loads(user.get("active_debuffs", "[]"))
                    
                    if "gang_war_damage" not in buffs:
                        buffs.append("gang_war_damage")
                    if "gang_treasury_tax" not in debuffs:
                        debuffs.append("gang_treasury_tax")
                    if "gang_no_heal" not in debuffs:
                        debuffs.append("gang_no_heal")
                    
                    buffs_until = max(user.get("buffs_until", 0), now() + 14400)
                    
                    self.db.update_user(
                        user["user_id"], self.chat_id,
                        active_buffs=json.dumps(buffs),
                        active_debuffs=json.dumps(debuffs),
                        buffs_until=buffs_until
                    )
        except Exception as e:
            print(f"Ошибка при отправке события gang_fight: {e}")

    def event_gang_meeting(self):
        """Воровской сход"""
        msg = create_beautiful_message(
            "👑 ВОРОВСКОЙ СХОД!",
            "Авторитеты собрались на совет.\n\n"
            "📢 Всем членам банд:\n"
            "• Влияние банды +20% на 24 часа\n"
            "• Главари теряют 10% авторитета\n"
            "• Вступление без проверки ранга\n\n"
            "⚡ Событие продлится 24 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                if user["gang_id"] > 0:
                    buffs = json.loads(user.get("active_buffs", "[]"))
                    
                    if "gang_influence_bonus" not in buffs:
                        buffs.append("gang_influence_bonus")
                    if "gang_join_free" not in buffs:
                        buffs.append("gang_join_free")
                    
                    # Главари теряют авторитет
                    if user.get("gang_rank") == "лидер":
                        new_authority = max(0, user.get("authority", 0) - int(user.get("authority", 0) * 0.1))
                        self.db.update_user(user["user_id"], self.chat_id, authority=new_authority)
                    
                    buffs_until = max(user.get("buffs_until", 0), now() + 86400)
                    
                    self.db.update_user(
                        user["user_id"], self.chat_id,
                        active_buffs=json.dumps(buffs),
                        buffs_until=buffs_until
                    )
        except Exception as e:
            print(f"Ошибка при отправке события gang_meeting: {e}")

    def event_territory_war(self):
        """Передел территорий"""
        msg = create_beautiful_message(
            "🏴 ПЕРЕДЕЛ ТЕРРИТОРИЙ!",
            "Банды борются за влияние.\n\n"
            "📢 Всем членам банд:\n"
            "• Захват территорий +30% влияния\n"
            "• Защита территорий сложнее (-10%)\n"
            "• Содержание банд +20%\n\n"
            "⚡ Событие продлится 6 часов"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                if user["gang_id"] > 0:
                    buffs = json.loads(user.get("active_buffs", "[]"))
                    debuffs = json.loads(user.get("active_debuffs", "[]"))
                    
                    if "territory_capture_bonus" not in buffs:
                        buffs.append("territory_capture_bonus")
                    if "territory_defense_penalty" not in debuffs:
                        debuffs.append("territory_defense_penalty")
                    if "gang_maintenance_tax" not in debuffs:
                        debuffs.append("gang_maintenance_tax")
                    
                    buffs_until = max(user.get("buffs_until", 0), now() + 21600)
                    
                    self.db.update_user(
                        user["user_id"], self.chat_id,
                        active_buffs=json.dumps(buffs),
                        active_debuffs=json.dumps(debuffs),
                        buffs_until=buffs_until
                    )
        except Exception as e:
            print(f"Ошибка при отправке события territory_war: {e}")

    # ========== РЕДКИЕ СОБЫТИЯ ==========
    
    def event_escape(self):
        """Побег"""
        msg = create_beautiful_message(
            "🏃 МАССОВЫЙ ПОБЕГ!",
            "Зеки прорываются на волю!\n\n"
            "📢 Всем зекам:\n"
            "• Все временно вышли из камер\n"
            "• Камеры не обслуживаются 1 день\n"
            "• Охрана в бешенстве (налог +10%)\n\n"
            "⚡ Событие продлится 12 часов"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Выселяем всех из камер
            cells = self.db.execute(
                "SELECT cell_id, user1_id, user2_id FROM cells WHERE chat_id=?",
                (self.chat_id,),
                fetch_all=True
            ) or []
            
            for cell in cells:
                if cell['user1_id']:
                    self.db.leave_cell(cell['user1_id'], self.chat_id)
                if cell['user2_id']:
                    self.db.leave_cell(cell['user2_id'], self.chat_id)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                buffs = json.loads(user.get("active_buffs", "[]"))
                debuffs = json.loads(user.get("active_debuffs", "[]"))
                
                if "escape_cells" not in buffs:
                    buffs.append("escape_cells")
                if "escape_no_maintenance" not in buffs:
                    buffs.append("escape_no_maintenance")
                if "escape_tax" not in debuffs:
                    debuffs.append("escape_tax")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 43200)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_buffs=json.dumps(buffs),
                    active_debuffs=json.dumps(debuffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события escape: {e}")

    def event_amnesty(self):
        """Амнистия"""
        msg = create_beautiful_message(
            "🕊️ АМНИСТИЯ!",
            "В честь праздника объявлена амнистия!\n\n"
            "🎁 Всем зекам:\n"
            "• Все в карцере выходят\n"
            "• Авторитет +10 всем\n"
            "• Штрафы отменены на 24 часа\n\n"
            "⚡ Событие продлится 24 часа"
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            # Освобождаем всех из карцера
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                if user.get("is_in_carcer", 0) == 1:
                    self.db.update_user(
                        user["user_id"], self.chat_id,
                        is_in_carcer=0,
                        carcer_until=0,
                        health=MAX_HEALTH // 2
                    )
                
                # Добавляем авторитет
                new_authority = user.get("authority", 0) + 10
                
                buffs = json.loads(user.get("active_buffs", "[]"))
                if "amnesty_authority" not in buffs:
                    buffs.append("amnesty_authority")
                if "amnesty_no_fines" not in buffs:
                    buffs.append("amnesty_no_fines")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 86400)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    authority=new_authority,
                    active_buffs=json.dumps(buffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события amnesty: {e}")

    def event_omon(self):
        """Налёт ОМОН"""
        msg = create_beautiful_message(
            "🚓 НАЛЁТ ОМОН!",
            "Спецназ врывается в зону!\n\n"
            "⚠️ Всем зекам:\n"
            "• Конфискация 20% сигарет у всех\n"
            "• 30% шанс потерять каждый предмет\n"
            "• Банды теряют 1 уровень\n\n"
            "💡 Это было жёстко..."
        )
        try:
            self.bot.send_message(self.chat_id, msg)
            
            users = self.db.get_all_users(self.chat_id)
            for user in users:
                # Конфискация сигарет
                loss = int(user["cigarettes"] * 0.2)
                if loss > 0:
                    new_cigarettes = user["cigarettes"] - loss
                    self.db.update_user(user["user_id"], self.chat_id, cigarettes=new_cigarettes)
                    try:
                        self.bot.send_message(
                            user["user_id"],
                            f"🚓 ОМОН конфисковал {loss}🚬!",
                            reply_markup=main_ikb()
                        )
                    except:
                        pass
                
                # Шанс потерять предметы
                inventory = self.db.get_inventory(user["user_id"], self.chat_id)
                for item in inventory:
                    if random.randint(1, 100) <= 30:
                        self.db.remove_item(user["user_id"], self.chat_id, item["item_key"], 1)
                        try:
                            from utils import get_item_display_name
                            item_display_name = get_item_display_name(item["item_key"])
                            self.bot.send_message(
                                user["user_id"],
                                f"🚓 ОМОН конфисковал {item_display_name}!",
                                reply_markup=main_ikb()
                            )
                        except:
                            pass
            
            # Банды теряют уровень
            gangs = self.db.execute(
                "SELECT gang_id FROM gangs WHERE chat_id=?",
                (self.chat_id,),
                fetch_all=True
            ) or []
            
            for gang in gangs:
                current_level = self.db.execute(
                    "SELECT level FROM gangs WHERE gang_id=?",
                    (gang['gang_id'],),
                    fetch_one=True
                )['level']
                
                new_level = max(1, current_level - 1)
                self.db.execute(
                    "UPDATE gangs SET level=? WHERE gang_id=?",
                    (new_level, gang['gang_id'])
                )
            
            # Добавляем дебаффы
            for user in users:
                debuffs = json.loads(user.get("active_debuffs", "[]"))
                if "weakness" not in debuffs:
                    debuffs.append("weakness")
                
                buffs_until = max(user.get("buffs_until", 0), now() + 3600)
                
                self.db.update_user(
                    user["user_id"], self.chat_id,
                    active_debuffs=json.dumps(debuffs),
                    buffs_until=buffs_until
                )
        except Exception as e:
            print(f"Ошибка при отправке события omon: {e}")

    def stop(self):
        """Остановка фоновых задач"""
        self.running = False
