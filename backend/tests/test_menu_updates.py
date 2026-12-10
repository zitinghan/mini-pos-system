import pytest
from sqlalchemy import select

from app.database.db import transaction
from app.database.seed import seed
from app.models.entities import MenuItem, MenuItemModifierGroup, ModifierGroup, ModifierOption
from test_v11 import catalog, selections
from test_workflows import open_session, draft, add


@pytest.mark.parametrize('spice', ['不辣', '辣', '少辣'])
def test_dry_kueh_spice_is_free_and_conflicts_with_soup(client, headers, spice):
    food = catalog(client, headers)['MEE_HOON_KUEH']
    batch = draft(client, headers, open_session(client, headers))
    response = add(client, headers, batch, food, selections(food, '干', spice))
    assert response.status_code == 201
    assert response.json()['unit_price'] == 800
    assert add(client, headers, batch, food, selections(food, '汤', spice)).status_code == 422


def test_existing_menu_upgrades_once_preserving_prices_and_configuration(client, headers):
    foods = catalog(client, headers)
    food = foods['MEE_HOON_KUEH']
    spice = next(group for group in food['groups'] if group['name'] == '辣度')
    with transaction() as db:
        for option in spice['options']:
            db.delete(db.get(ModifierOption, option['id']))
        link = db.scalar(select(MenuItemModifierGroup).where(
            MenuItemModifierGroup.item_id == food['id'], MenuItemModifierGroup.group_id == spice['id']))
        db.delete(link)
        db.flush()
        db.delete(db.get(ModifierGroup, spice['id']))
        for sku, name in [('BRAISED_PORK_SIDE', '卤肉'), ('CURRY_CHICKEN_SIDE', '咖喱鸡')]:
            item = db.get(MenuItem, foods[sku]['id'])
            item.name, item.base_price = name, 850
    seed()
    seed()
    after = catalog(client, headers)
    assert len([group for group in after['MEE_HOON_KUEH']['groups'] if group['name'] == '辣度']) == 1
    for sku, name in [('BRAISED_PORK_SIDE', '卤肉小吃'), ('CURRY_CHICKEN_SIDE', '咖喱鸡小吃')]:
        assert after[sku]['name'] == name
        assert after[sku]['id'] == foods[sku]['id']
        assert after[sku]['base_price'] == 850
    assert len([item for item in after.values() if item['sku'] == 'HEINEKEN']) == 1


def test_existing_plain_water_gets_one_warm_option_at_its_configured_price(client, headers):
    water = catalog(client, headers)['PLAIN_WATER']
    temperatures = next(group for group in water['groups'] if group['name'] == '温度')
    with transaction() as db:
        item = db.get(MenuItem, water['id'])
        item.base_price, item.complimentary = 70, False
        for entry in temperatures['options']:
            option = db.get(ModifierOption, entry['id'])
            if option.name == '温':
                db.delete(option)
            else:
                option.unit_price = 70

    seed()
    seed()

    water = catalog(client, headers)['PLAIN_WATER']
    temperatures = next(group for group in water['groups'] if group['name'] == '温度')
    assert [(option['name'], option['unit_price'], option['is_default']) for option in temperatures['options']] == [
        ('冷', 70, True), ('热', 70, False), ('温', 70, False),
    ]
    batch = draft(client, headers, open_session(client, headers))
    result = add(client, headers, batch, water, selections(water, '温'), 2)
    assert result.status_code == 201
    assert result.json()['line_total'] == 140


@pytest.mark.parametrize('sku,pack,price,bottles', [
    ('HEINEKEN', '单瓶', 2500, 1), ('HEINEKEN', '3瓶', 6900, 3),
    ('TSINGDAO', '单瓶', 1800, 1), ('TSINGDAO', '3瓶', 5000, 3),
])
def test_beer_pack_prices_and_bottle_counts(client, headers, sku, pack, price, bottles):
    food = catalog(client, headers)[sku]
    batch = draft(client, headers, open_session(client, headers))
    result = add(client, headers, batch, food, selections(food, pack), 2)
    assert result.status_code == 201
    assert result.json()['unit_price'] == price
    assert result.json()['line_total'] == 2 * price
    assert result.json()['physical_bottles'] == 2 * bottles
