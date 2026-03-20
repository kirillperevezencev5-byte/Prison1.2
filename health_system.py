import time
import json
import logging
from config import MAX_HEALTH, HEALTH_COST, CARCER_DURATION, CARCER_HEAL_RATE
from utils import now, apply_health_effect, get_stat_name_ru

# Настройка логирования
logger = logging.getLogger(__name__)

class HealthSystem:
    def __init__(self, db):
        self.db = db
        self.quest_system = None  # будет установлен из base_handlers

    def check_health(self, user, chat_id, conn=None):
        """Проверяет здоровье и отправляет в карцер при необходимости"""
        if user["health"] <= 0:
            carcer_until = now() + CARCER_DURATION

            updates = {
                "is_in_carcer": 1,
                "carcer_until": carcer_until,
                "health": CARCER_HEAL_RATE
            }

            if conn:
                self.db.update_user(user["user_id"], chat_id, conn=conn, **updates)
            else:
                self.db.update_user(user["user_id"], chat_id, **updates)

            # ===== ПОТЕРЯ ХАРАКТЕРИСТИК В КАРЦЕРЕ =====
            stat_loss_msg = ""
            if self.db:
                try:
                    stat, loss = self.db.apply_random_stat_loss(user["user_id"], chat_id, 10, conn)
                    stat_name_ru = get_stat_name_ru(stat)
                    stat_loss_msg = f" Потеряно {loss} {stat_name_ru}."
                    
                    # Логируем потерю
                    if conn:
                        self.db.log_event(
                            chat_id,
                            user["user_id"],
                            "stat_loss",
                            f"Потерял {loss} {stat_name_ru} в карцере",
                            conn=conn
                        )
                    else:
                        self.db.log_event(
                            chat_id,
                            user["user_id"],
                            "stat_loss",
                            f"Потерял {loss} {stat_name_ru} в карцере"
                        )
                    
                    logger.info(f"User {user['user_id']} потерял {loss} {stat_name_ru} в карцере")
                except Exception as e:
                    logger.error(f"Ошибка при потере характеристик: {e}")
                    stat_loss_msg = ""

            # Обновляем квесты (попадание в карцер)
            if self.quest_system:
                # Можно добавить квест на попадание в карцер, если нужно
                pass

            logger.info(f"User {user['user_id']} отправлен в карцер до {carcer_until}")
            return False, f"💀 Отправлен в карцер на лечение!{stat_loss_msg}"

        return True, ""

    def apply_damage(self, user_id, chat_id, damage, reason="", conn=None):
        """Наносит урон игроку"""
        user = self.db.get_user(user_id, chat_id)
        if not user:
            logger.warning(f"Пользователь {user_id} не найден при нанесении урона")
            return

        new_health = apply_health_effect(user, -damage)

        if conn:
            self.db.update_user(user_id, chat_id, conn=conn, health=new_health)
        else:
            self.db.update_user(user_id, chat_id, health=new_health)

        # Обновляем квесты (потеря здоровья)
        if self.quest_system:
            self.quest_system.update_daily_progress(user_id, chat_id, "health_lost", damage)

        if reason:
            if conn:
                self.db.log_event(chat_id, user_id, "damage", f"{reason}: -{damage}❤️", conn=conn)
            else:
                self.db.log_event(chat_id, user_id, "damage", f"{reason}: -{damage}❤️")

        logger.info(f"Пользователь {user_id} получил урон {damage}, новое здоровье: {new_health}")

        # Получаем свежего пользователя для проверки карцера
        updated_user = self.db.get_user(user_id, chat_id)
        if updated_user:
            self.check_health(updated_user, chat_id, conn=conn)

    def apply_heal(self, user_id, chat_id, heal_amount, reason="", conn=None):
        """Лечит игрока"""
        user = self.db.get_user(user_id, chat_id)
        if not user:
            logger.warning(f"Пользователь {user_id} не найден при лечении")
            return

        new_health = apply_health_effect(user, heal_amount)

        if conn:
            self.db.update_user(user_id, chat_id, conn=conn, health=new_health)
        else:
            self.db.update_user(user_id, chat_id, health=new_health)

        # Обновляем квесты (восстановление здоровья)
        if self.quest_system and heal_amount > 0:
            # Можно добавить квест на лечение, если нужно
            pass

        if reason:
            if conn:
                self.db.log_event(chat_id, user_id, "heal", f"{reason}: +{heal_amount}❤️", conn=conn)
            else:
                self.db.log_event(chat_id, user_id, "heal", f"{reason}: +{heal_amount}❤️")

        logger.info(f"Пользователь {user_id} вылечен на {heal_amount}, новое здоровье: {new_health}")

    def get_heal_cost(self, current_health):
        """Возвращает стоимость лечения"""
        needed = MAX_HEALTH - current_health
        return needed * HEALTH_COST

    def is_in_carcer(self, user):
        """Проверяет, в карцере ли игрок"""
        return user.get("is_in_carcer", 0) == 1 and user.get("carcer_until", 0) > now()

    def release_from_carcer(self, user_id, chat_id, conn=None):
        """Выпускает из карцера"""
        updates = {
            "is_in_carcer": 0,
            "carcer_until": 0,
            "health": MAX_HEALTH // 2  # Выходим с половинным здоровьем
        }

        if conn:
            self.db.update_user(user_id, chat_id, conn=conn, **updates)
        else:
            self.db.update_user(user_id, chat_id, **updates)

        if conn:
            self.db.log_event(chat_id, user_id, "release", "Выпущен из карцера", conn=conn)
        else:
            self.db.log_event(chat_id, user_id, "release", "Выпущен из карцера")

        logger.info(f"Пользователь {user_id} выпущен из карцера")

    def regen_health(self, user_id, chat_id, amount, conn=None):
        """Регенерирует здоровье"""
        user = self.db.get_user(user_id, chat_id)
        if not user or user["health"] >= MAX_HEALTH:
            return

        # Проверяем активные дебаффы
        has_sickness = False
        try:
            debuffs_str = user.get("active_debuffs", "[]")
            debuffs = json.loads(debuffs_str) if debuffs_str else []
            if "sickness" in debuffs:
                has_sickness = True
        except Exception as e:
            logger.error(f"Ошибка при парсинге дебаффов: {e}")

        # Применяем эффекты баффов/дебаффов
        if has_sickness:
            amount = max(1, amount // 2)

        new_health = min(MAX_HEALTH, user["health"] + amount)
        if new_health != user["health"]:
            if conn:
                self.db.update_user(user_id, chat_id, conn=conn, health=new_health)
            else:
                self.db.update_user(user_id, chat_id, health=new_health)

            # Обновляем квесты (восстановление здоровья через регенерацию)
            if self.quest_system and amount > 0:
                # Восстановление через регенерацию тоже считаем как лечение
                self.quest_system.update_daily_progress(user_id, chat_id, "health_lost", -amount)

            logger.info(f"Пользователь {user_id} восстановил {amount} здоровья, теперь {new_health}")
