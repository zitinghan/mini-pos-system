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


@pytest.mark.parametrize('pack,price', [('单瓶', 2500), ('3瓶', 6900)])
def test_heineken_pack_prices(client, headers, pack, price):
    food = catalog(client, headers)['HEINEKEN']
    batch = draft(client, headers, open_session(client, headers))
    result = add(client, headers, batch, food, selections(food, pack), 2)
    assert result.status_code == 201
    assert result.json()['unit_price'] == price
    assert result.json()['line_total'] == 2 * price
