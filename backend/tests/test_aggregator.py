"""Unit-тесты агрегатора списка покупок."""

from app.core.skills.aggregator import aggregate_shopping_list


def test_aggregator_sums_items_by_name_and_unit():
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Рис", "amount": 80, "unit": "g"},
                            {"name": "Курица", "amount": 200, "unit": "g"},
                        ]
                    }
                ]
            },
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "рис", "amount": 90, "unit": "g"},
                            {"name": "Курица", "amount": 150, "unit": "g"},
                        ]
                    }
                ]
            },
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [
        {"name": "Курица", "amount": 350.0, "unit": "g"},
        {"name": "Рис", "amount": 170.0, "unit": "g"},
    ]


def test_aggregator_skips_empty_ingredient_names():
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "", "amount": 10, "unit": "g"},
                            {"name": "  ", "amount": 20, "unit": "g"},
                            {"name": "Тофу", "amount": 120, "unit": "g"},
                        ]
                    }
                ]
            }
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [{"name": "Тофу", "amount": 120.0, "unit": "g"}]


def test_aggregator_normalizes_spoons_and_pieces_before_grouping():
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Сахар", "amount": 22, "unit": "g"},
                            {"name": "сахар", "amount": 1.5, "unit": "tbsp"},
                            {"name": "Оливковое масло", "amount": 2, "unit": "ст. л."},
                            {"name": "Яйцо", "amount": 2, "unit": "шт"},
                        ]
                    }
                ]
            }
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [
        {"name": "Оливковое масло", "amount": 30.0, "unit": "ml"},
        {"name": "Сахар", "amount": 40.8, "unit": "g"},
        {"name": "Яйца", "amount": 110.0, "unit": "g"},
    ]


def test_aggregator_merges_same_liquid_split_across_grams_and_ml():
    """'Лимонный сок 4 г' и '1 мл' из разных рецептов должны слиться
    в одну строку, а не показываться двумя отдельными карточками."""
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Лимонный сок", "amount": 4, "unit": "g"},
                        ]
                    }
                ]
            },
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Лимонный сок", "amount": 1, "unit": "ml"},
                        ]
                    }
                ]
            },
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [{"name": "Лимонный сок", "amount": 5.0, "unit": "ml"}]


def test_aggregator_merges_oil_grams_and_ml_but_keeps_butter_by_weight():
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {
                                "name": "Масло растительное рафинированное",
                                "amount": 13,
                                "unit": "g",
                            },
                            {"name": "Масло сливочное", "amount": 20, "unit": "g"},
                        ]
                    }
                ]
            },
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {
                                "name": "масло растительное рафинированное",
                                "amount": 27,
                                "unit": "ml",
                            },
                        ]
                    }
                ]
            },
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [
        {"name": "Масло растительное рафинированное", "amount": 41.1, "unit": "ml"},
        {"name": "Масло сливочное", "amount": 20.0, "unit": "g"},
    ]


def test_aggregator_rounds_up_tiny_onion_and_lemon_to_a_realistic_unit():
    """Нельзя купить '1 г лука': округляем до минимальной штучной единицы,
    но разные виды лука друг с другом не смешиваем."""
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Лук белый", "amount": 1, "unit": "g"},
                            {"name": "Лук", "amount": 57, "unit": "g"},
                            {"name": "Лук красный", "amount": 38, "unit": "g"},
                            {"name": "Лук-порей", "amount": 16, "unit": "g"},
                            {"name": "Лук зелёный", "amount": 2, "unit": "g"},
                            {"name": "Лимон", "amount": 68, "unit": "g"},
                        ]
                    }
                ]
            }
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [
        {"name": "Лимон", "amount": 90.0, "unit": "g"},
        # "Лук белый" (1г) слит с "Лук" (57г) в один товар = 58, дальше потолок до 100
        {"name": "Лук", "amount": 100.0, "unit": "g"},
        {"name": "Лук зелёный", "amount": 15.0, "unit": "g"},
        {"name": "Лук красный", "amount": 100.0, "unit": "g"},
        {"name": "Лук-порей", "amount": 150.0, "unit": "g"},
    ]


def test_aggregator_leaves_small_spice_amounts_untouched():
    """Специи/заправки без известной "штучной" единицы не должны получать
    произвольный порог в 100 г."""
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Кардамон", "amount": 0.6, "unit": "g"},
                        ]
                    }
                ]
            }
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [{"name": "Кардамон", "amount": 0.6, "unit": "g"}]


def test_aggregator_does_not_inflate_ground_pepper_spice_to_bell_pepper_weight():
    """'Перец чёрный молотый' и 'перец белый молотый' — сухая специя,
    а не болгарский перец: её нельзя округлять до 160 г, как овощ.
    А болгарский/сладкий перец — всё ещё должен округляться.
    """
    plan_data = {
        "days": [
            {
                "meals": [
                    {
                        "ingredients_summary": [
                            {"name": "Перец чёрный молотый", "amount": 0.5, "unit": "g"},
                            {"name": "Перец белый молотый", "amount": 0.3, "unit": "g"},
                            {"name": "Перец сладкий красный", "amount": 40, "unit": "g"},
                        ]
                    }
                ]
            }
        ]
    }

    result = aggregate_shopping_list(plan_data)
    assert result == [
        {"name": "Перец белый молотый", "amount": 0.3, "unit": "g"},
        {"name": "Перец сладкий красный", "amount": 160.0, "unit": "g"},
        {"name": "Перец чёрный молотый", "amount": 0.5, "unit": "g"},
    ]
