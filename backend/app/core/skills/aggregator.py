"""Агрегация списка покупок из плана питания."""

from __future__ import annotations

import re
from collections import defaultdict

_UNIT_ALIASES = {
    "g": "g",
    "gr": "g",
    "gram": "g",
    "grams": "g",
    "г": "g",
    "гр": "g",
    "грамм": "g",
    "грамма": "g",
    "граммов": "g",
    "kg": "kg",
    "кг": "kg",
    "ml": "ml",
    "мл": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "l": "l",
    "liter": "l",
    "liters": "l",
    "л": "l",
    "tbsp": "tbsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "ст. л.": "tbsp",
    "ст л": "tbsp",
    "столовая ложка": "tbsp",
    "столовые ложки": "tbsp",
    "столовых ложек": "tbsp",
    "tsp": "tsp",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "ч. л.": "tsp",
    "ч л": "tsp",
    "чайная ложка": "tsp",
    "чайные ложки": "tsp",
    "чайных ложек": "tsp",
    "piece": "piece",
    "pieces": "piece",
    "pc": "piece",
    "pcs": "piece",
    "шт": "piece",
    "штука": "piece",
    "штуки": "piece",
    "штук": "piece",
    "slice": "piece",
    "ломтик": "piece",
    "ломтика": "piece",
}

_LIQUID_NAME_RE = re.compile(
    r"вода|water|молоко|milk|кефир|йогурт питьевой|бульон|broth|сок|juice|"
    r"соевый соус|soy sauce|соус|sauce|уксус|vinegar",
    re.IGNORECASE,
)

# Сливочное масло/топлёное масло (ghee) продаются и меряются на вес, а не в мл -
# в отличие от растительных/оливковых масел. Их нельзя стричь одной гребёнкой
# с общим "масло|oil", иначе перепутаем единицы покупки.
_SOLID_FAT_RE = re.compile(r"сливочн|топлен|топлён|ghee|butter", re.IGNORECASE)


def _is_liquid_ingredient(name: str) -> bool:
    """Единая проверка "жидкий" ингредиент, используется и для tbsp/tsp, и для g.

    Нужна отдельно от _LIQUID_NAME_RE, потому что "масло" само по себе не значит
    жидкость: сливочное/топлёное масло покупается и хранится на вес.
    """
    return bool(_LIQUID_NAME_RE.search(name)) or (
        ("масло" in name or "oil" in name) and not _SOLID_FAT_RE.search(name)
    )


def _liquid_density(name: str) -> float:
    """г/мл для перевода веса в объём у жидких ингредиентов (грубая оценка)."""
    if "масло" in name or "oil" in name:
        return 0.92
    return 1.0


_TABLESPOON_GRAMS_BY_NAME: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"сахар|sugar", re.IGNORECASE), 12.5),
    (re.compile(r"мука|flour", re.IGNORECASE), 8.0),
    (re.compile(r"соль|salt", re.IGNORECASE), 18.0),
    (re.compile(r"мед|honey", re.IGNORECASE), 21.0),
    (re.compile(r"какао|cocoa", re.IGNORECASE), 7.0),
]

_PIECE_GRAMS_BY_NAME: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"яйц|egg", re.IGNORECASE), 55.0),
    (re.compile(r"лимон|lemon", re.IGNORECASE), 90.0),
    (re.compile(r"томат|помидор|tomato", re.IGNORECASE), 120.0),
    (re.compile(r"банан|banana", re.IGNORECASE), 120.0),
    (re.compile(r"авокадо|avocado", re.IGNORECASE), 170.0),
    (re.compile(r"яблок|apple", re.IGNORECASE), 170.0),
    # Виды лука — разные товары в магазине, поэтому не сливаем их друг с другом,
    # но у каждого своя реалистичная минимальная покупаемая единица. Порядок
    # важен: специфичные варианты должны идти раньше общего "лук".
    (re.compile(r"лук[\s-]*порей|leek", re.IGNORECASE), 150.0),
    (re.compile(r"лук[\s-]*шалот|shallot", re.IGNORECASE), 20.0),
    (re.compile(r"лук\s*зел|зелен\w*\s*лук|green onion|scallion", re.IGNORECASE), 15.0),
    (re.compile(r"лук(?!.*зел)|onion", re.IGNORECASE), 100.0),
    # Сладкий/болгарский перец — овощ, продаётся штучно. Нарочно чёрный/белый
    # молотый перец — специя, её нельзя под тот же шаблон паттерн —
    # иначе округлится вверх до абсурдных 160 г специи.
    (re.compile(r"перец сладкий|болгарский перец|bell pepper", re.IGNORECASE), 160.0),
    (re.compile(r"огур|cucumber", re.IGNORECASE), 120.0),
    (re.compile(r"кабач|zucchini", re.IGNORECASE), 250.0),
    (re.compile(r"баклажан|eggplant", re.IGNORECASE), 250.0),
    (re.compile(r"ломтик|slice|хлеб|bread", re.IGNORECASE), 30.0),
]

# Canonical form for ingredient name variants (all lowercase).
# Maps any alias → canonical name used as the grouping key.
_NAME_ALIASES: dict[str, str] = {
    # eggs — merge яйцо/яйца
    "яйцо": "яйца",
    "яиц": "яйца",
    # onion — "белый"/репчатый — это один и тот же обычный лук, а не отдельный
    # товар (в отличие от красного, зелёного лука, лука-порея и лука-шалота,
    # которые в магазине лежат отдельно и не смешиваются здесь).
    "лук репчатый": "лук",
    "лук репч.": "лук",
    "лук белый": "лук",
    # garlic
    "чеснок зубчик": "чеснок",
    "чеснок зубчики": "чеснок",
    # tomato
    "томат": "помидор",
    "томаты": "помидор",
    "помидоры": "помидор",
    # cucumber
    "огурцы": "огурец",
    # carrot
    "морковка": "морковь",
}


def _display_name(name: str) -> str:
    return name[0].upper() + name[1:] if name else name


def _normalize_name(name: object) -> str:
    lower = " ".join(str(name or "").strip().lower().split())
    return _NAME_ALIASES.get(lower, lower)


def _normalize_unit(unit: object) -> str:
    return _UNIT_ALIASES.get(" ".join(str(unit or "g").strip().lower().split()), "g")


def _tablespoon_grams(name: str) -> float:
    for pattern, grams in _TABLESPOON_GRAMS_BY_NAME:
        if pattern.search(name):
            return grams
    return 15.0


def _known_piece_grams(name: str) -> float | None:
    """Вес одной покупаемой единицы, если ингредиент относится к известному
    "штучному" виду (лук, лимон, яйцо...). None — если это не тот случай, чтобы
    не подставлять generic-фоллбэк туда, где он не имеет смысла (специи и т.п.).
    """
    for pattern, grams in _PIECE_GRAMS_BY_NAME:
        if pattern.search(name):
            return grams
    return None


def _piece_grams(name: str) -> float:
    return _known_piece_grams(name) or 100.0


def _normalize_amount(name: str, amount: float, unit: str) -> tuple[float, str]:
    if unit == "kg":
        return amount * 1000, "g"
    if unit == "l":
        return amount * 1000, "ml"
    if unit == "g" and _is_liquid_ingredient(name):
        # Рецепты пишут один и тот же жидкий ингредиент то в граммах, то в мл
        # ("лимонный сок 4 г" и "1 мл"), из-за чего он не суммируется в одну
        # строку. Приводим все жидкости к единому объёму.
        return amount / _liquid_density(name), "ml"
    if unit in {"g", "ml"}:
        return amount, unit
    if unit == "tbsp":
        if _is_liquid_ingredient(name):
            return amount * 15, "ml"
        return amount * _tablespoon_grams(name), "g"
    if unit == "tsp":
        if _is_liquid_ingredient(name):
            return amount * 5, "ml"
        return amount * (_tablespoon_grams(name) / 3), "g"
    if unit == "piece":
        return amount * _piece_grams(name), "g"
    return amount, "g"


def aggregate_shopping_list(plan_data: dict) -> list[dict]:
    """Агрегирует ингредиенты из всех дней плана в единый список покупок.

    Суммирует одинаковые ингредиенты после приведения единиц к граммам/мл,
    нормализуя имена (яйцо→яйца, томат→помидор и т.д.).
    """
    totals: dict[tuple[str, str], float] = defaultdict(float)

    for day in plan_data.get("days", []):
        for meal in day.get("meals", []):
            for ing in meal.get("ingredients_summary", []):
                name = _normalize_name(ing.get("name"))
                if not name:
                    continue
                amount, unit = _normalize_amount(
                    name,
                    float(ing.get("amount", 0) or 0),
                    _normalize_unit(ing.get("unit")),
                )
                totals[(name, unit)] += amount

    result = []
    for (name, unit), amount in sorted(totals.items()):
        if unit == "g":
            # Никто не продаёт "1 г лука": округляем вверх до минимальной
            # реально покупаемой единицы только для известных штучных позиций
            # (лук, лимон, яйцо...). Остальные малые количества (специи,
            # заправки) оставляем точными — там нет однозначной "штучной" единицы.
            floor = _known_piece_grams(name)
            if floor is not None and amount < floor:
                amount = floor
        result.append(
            {
                "name": _display_name(name),
                "amount": round(amount, 1),
                "unit": unit,
            }
        )

    return result
