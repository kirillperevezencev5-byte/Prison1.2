import json
import time
from config import EVENT_BUFFS, EVENT_DEBUFFS
from utils import now

class BuffSystem:
    def __init__(self, db):
        self.db = db
    
    def apply_buff(self, user, buff_name, duration):
        """Применяет бафф к пользователю"""
        buffs = self._get_buffs(user, 'active_buffs')
        if buff_name not in buffs:
            buffs.append(buff_name)
        buffs_until = max(user.get("buffs_until", 0), now() + duration)
        return json.dumps(buffs), buffs_until
    
    def apply_debuff(self, user, debuff_name, duration):
        """Применяет дебафф к пользователю"""
        debuffs = self._get_buffs(user, 'active_debuffs')
        if debuff_name not in debuffs:
            debuffs.append(debuff_name)
        buffs_until = max(user.get("buffs_until", 0), now() + duration)
        return json.dumps(debuffs), buffs_until
    
    def remove_buff(self, user_id, chat_id, buff_name):
        """Удаляет конкретный бафф"""
        user = self.db.get_user(user_id, chat_id)
        if not user:
            return
        buffs = self._get_buffs(user, 'active_buffs')
        if buff_name in buffs:
            buffs.remove(buff_name)
            self.db.update_user(user_id, chat_id, active_buffs=json.dumps(buffs))
    
    def remove_debuff(self, user_id, chat_id, debuff_name):
        """Удаляет конкретный дебафф"""
        user = self.db.get_user(user_id, chat_id)
        if not user:
            return
        debuffs = self._get_buffs(user, 'active_debuffs')
        if debuff_name in debuffs:
            debuffs.remove(debuff_name)
            self.db.update_user(user_id, chat_id, active_debuffs=json.dumps(debuffs))
    
    def clear_all_buffs(self, user_id, chat_id):
        """Очищает все баффы и дебаффы"""
        self.db.update_user(
            user_id, chat_id,
            active_buffs="[]",
            active_debuffs="[]",
            buffs_until=0
        )
    
    def has_buff(self, user, buff_name):
        """Проверяет наличие баффа"""
        buffs = self._get_buffs(user, 'active_buffs')
        return buff_name in buffs
    
    def has_debuff(self, user, debuff_name):
        """Проверяет наличие дебаффа"""
        debuffs = self._get_buffs(user, 'active_debuffs')
        return debuff_name in debuffs
    
    # ===== НОВЫЕ МЕТОДЫ ДЛЯ ХАРАКТЕРИСТИК =====
    
    def get_player_stats(self, user_id, chat_id):
        """Получает характеристики игрока из БД"""
        try:
            return self.db.get_player_stats(user_id, chat_id)
        except Exception as e:
            print(f"Ошибка получения характеристик: {e}")
            return {
                "strength": 10,
                "agility": 10,
                "endurance": 10,
                "charisma": 10,
                "influence": 10,
                "luck": 10
            }
    
    def get_damage_bonus(self, user):
        """Бонус к урону от силы"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        strength = stats.get("strength", 10)
        # +0.1 урона за очко силы (при 100 силы → +10 урона)
        return strength / 10
    
    def get_dodge_chance(self, user):
        """Шанс уклонения от ловкости"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        agility = stats.get("agility", 10)
        # +0.1% уклонения за очко ловкости (при 100 ловкости → 10% уклонения)
        return agility / 10
    
    def get_max_health_bonus(self, user):
        """Бонус к максимальному здоровью от выносливости"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        endurance = stats.get("endurance", 10)
        # +1 HP за очко выносливости (при 100 выносливости → +100 HP)
        return endurance
    
    def get_sell_price_multiplier(self, user):
        """Множитель цены продажи от харизмы"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        charisma = stats.get("charisma", 10)
        # +0.5% к цене продажи за очко харизмы (при 100 харизмы → +50%)
        return 1.0 + (charisma / 200)
    
    def get_authority_gain_multiplier(self, user):
        """Множитель получения авторитета от влияния"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        influence = stats.get("influence", 10)
        # +0.5% к получаемому авторитету за очко влияния (при 100 влияния → +50%)
        return 1.0 + (influence / 200)
    
    def get_crit_chance(self, user):
        """Шанс критического успеха от удачи"""
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        luck = stats.get("luck", 10)
        # +0.1% критического шанса за очко удачи (при 100 удачи → 10% крита)
        return luck / 10
    
    def apply_crit_effect(self, base_value, user):
        """Применяет эффект критического успеха (если повезло)"""
        crit_chance = self.get_crit_chance(user) / 100  # переводим проценты в доли
        if random.random() < crit_chance:
            return int(base_value * 1.5)  # крит даёт +50%
        return base_value
    
    # ===== МОДИФИЦИРОВАННЫЕ МЕТОДЫ =====
    
    def get_work_multiplier(self, user):
        """Возвращает множитель для работы (с учётом характеристик)"""
        multiplier = 1.0
        buffs = self._get_buffs(user, 'active_buffs')
        debuffs = self._get_buffs(user, 'active_debuffs')
        
        # Баффы/дебаффы
        if "work_bonus" in buffs:
            multiplier *= EVENT_BUFFS["work_bonus"]["multiplier"]
        if "weakness" in debuffs:
            multiplier *= EVENT_DEBUFFS["weakness"]["multiplier"]
        if "exhaustion" in debuffs:
            multiplier *= (1 - EVENT_DEBUFFS["exhaustion"]["work_penalty"])
        
        # Характеристики: сила и выносливость влияют на работу
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        strength_bonus = 1.0 + (stats.get("strength", 10) / 200)  # +0.5% за очко силы
        endurance_bonus = 1.0 + (stats.get("endurance", 10) / 200)  # +0.5% за очко выносливости
        
        multiplier *= strength_bonus
        multiplier *= endurance_bonus
        
        return multiplier
    
    def get_crime_chance(self, user, base_chance):
        """Возвращает модифицированный шанс криминала (с учётом характеристик)"""
        chance = base_chance
        buffs = self._get_buffs(user, 'active_buffs')
        debuffs = self._get_buffs(user, 'active_debuffs')
        
        # Баффы/дебаффы
        if "luck" in buffs:
            chance += EVENT_BUFFS["luck"]["chance"]
        if "bad_luck" in debuffs:
            chance += EVENT_DEBUFFS["bad_luck"]["chance"]
        
        # Характеристики: ловкость и удача влияют на шанс
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        agility_bonus = stats.get("agility", 10) / 5  # +0.2% за очко ловкости
        luck_bonus = stats.get("luck", 10) / 5  # +0.2% за очко удачи
        
        chance += agility_bonus
        chance += luck_bonus
        
        return min(95, max(5, chance))
    
    def get_loss_reduction(self, user, loss):
        """Возвращает уменьшение потерь (с учётом характеристик)"""
        reduction = 1.0
        buffs = self._get_buffs(user, 'active_buffs')
        debuffs = self._get_buffs(user, 'active_debuffs')
        
        # Баффы/дебаффы
        if "protection" in buffs:
            reduction *= EVENT_BUFFS["protection"]["reduction"]
        if "paranoia" in debuffs:
            reduction *= EVENT_DEBUFFS["paranoia"]["reduction"]
        
        # Характеристики: выносливость уменьшает потери
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        endurance_reduction = 1.0 - (stats.get("endurance", 10) / 500)  # -0.2% за очко выносливости (макс -20%)
        reduction *= max(0.5, endurance_reduction)
        
        return int(loss * reduction)
    
    def get_fight_power_modifier(self, user, base_power):
        """
        Возвращает модификатор силы в драке.
        Учитывает:
        - Бафф knife_power (+5 к силе при наличии ножа)
        - Дебафф weakness (сила * 0.7)
        - Характеристики: сила и ловкость
        """
        power = base_power
        
        # Применяем бафф ножа
        if self.has_buff(user, "knife_power"):
            power += EVENT_BUFFS["knife_power"]["power"]
        
        # Применяем дебафф слабости
        if self.has_debuff(user, "weakness"):
            power = int(power * 0.7)
        
        # Характеристики
        stats = self.get_player_stats(user["user_id"], user.get("chat_id", 0))
        strength_bonus = stats.get("strength", 10) / 10  # +0.1 силы за очко
        agility_bonus = stats.get("agility", 10) / 20  # +0.05 силы за очко ловкости
        
        power += strength_bonus
        power += agility_bonus
        
        return power
    
    def calculate_fight_chance(self, attacker, defender):
        """
        Рассчитывает шанс победы в драке с учётом:
        - Рангов (званий)
        - Наличия ножа у обоих участников
        - Баффов/дебаффов
        - Характеристик (сила, ловкость, удача)
        """
        # Базовая сила атакующего (ранг + авторитет/20)
        attacker_power = attacker["rank"] + attacker.get("authority", 0) // 20
        defender_power = defender["rank"] + defender.get("authority", 0) // 20
        
        # Применяем модификаторы от баффов/дебаффов и характеристик
        attacker_power = self.get_fight_power_modifier(attacker, attacker_power)
        defender_power = self.get_fight_power_modifier(defender, defender_power)
        
        # Проверяем наличие ножа у каждого
        attacker_has_knife = self.has_buff(attacker, "knife_power")
        defender_has_knife = self.has_buff(defender, "knife_power")
        
        # Базовая разница сил
        power_diff = attacker_power - defender_power
        
        # Базовый шанс при равных силах
        if power_diff == 0:
            # Если у обоих ножи - 50/50
            if attacker_has_knife and defender_has_knife:
                base_chance = 50
            # Если только у атакующего нож - 70%
            elif attacker_has_knife and not defender_has_knife:
                base_chance = 70
            # Если только у защитника нож - 30% (70% у защитника)
            elif not attacker_has_knife and defender_has_knife:
                base_chance = 30
            # Если ни у кого нет ножа - 50/50 (но с шансом на ничью)
            else:
                base_chance = 50
        else:
            # При разнице в силах добавляем по 10% за каждое очко разницы
            base_chance = 50 + (power_diff * 10)
            
            # Корректируем наличие ножа
            if attacker_has_knife and not defender_has_knife:
                base_chance += 20
            elif not attacker_has_knife and defender_has_knife:
                base_chance -= 20
        
        # Добавляем влияние удачи (до ±5%)
        attacker_luck = self.get_player_stats(attacker["user_id"], attacker.get("chat_id", 0)).get("luck", 10)
        defender_luck = self.get_player_stats(defender["user_id"], defender.get("chat_id", 0)).get("luck", 10)
        
        luck_advantage = (attacker_luck - defender_luck) / 10  # ±0.1% за очко разницы
        base_chance += luck_advantage
        
        # Ограничиваем шанс от 10% до 90%
        return max(10, min(90, base_chance))
    
    def _get_buffs(self, user, key):
        """Безопасно получает список баффов"""
        try:
            buffs_str = user.get(key, "[]")
            return json.loads(buffs_str) if buffs_str else []
        except (json.JSONDecodeError, TypeError):
            return []
