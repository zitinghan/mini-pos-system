import pytest
from sqlalchemy import select

from app.database.db import transaction
from app.database.seed import seed
from app.models.entities import MenuItem


def test_admin_can_add_reprice_hide_and_restore_a_menu_item(client, headers):
    payload = {'name': ' Fish Cake ', 'category_code': 'SNACKS', 'price': 800,
               'description': '3 pcs', 'printer_group': 'RICE'}
    response = client.post('/api/menu/items', headers=headers, json=payload)
    assert response.status_code == 201
    item_id = response.json()['id']
    path = f'/api/menu/items/{item_id}'

    def catalog(path):
        return {item['id']: item for item in client.get(path, headers=headers).json()}

    item = catalog('/api/menu')[item_id]
    assert (item['name'], item['base_price'], item['description'], item['printer_group']) == (
        'Fish Cake', 800, '3 pcs', 'RICE')
    assert client.patch(path + '/visibility', headers=headers, json={'active': False}).status_code == 200
    assert item_id not in catalog('/api/menu')
    assert catalog('/api/menu/manage')[item_id]['active'] is False
    assert client.patch(path, headers=headers, json={'price': 900}).status_code == 200
    assert client.patch(path + '/visibility', headers=headers, json={'active': True}).status_code == 200
    assert catalog('/api/menu')[item_id]['base_price'] == 900


def test_staff_cannot_manage_the_catalog(client, headers):
    token = client.post('/api/auth/login', json={'name': 'staff', 'pin': '654321'}).json()['token']
    staff = {'Authorization': f'Bearer {token}'}
    item_id = client.get('/api/menu', headers=headers).json()[0]['id']
    assert client.get('/api/menu/manage', headers=staff).status_code == 403
    payload = {'name': 'Fish Cake', 'category_code': 'SNACKS', 'price': 800}
    assert client.post('/api/menu/items', headers=staff, json=payload).status_code == 403
    assert client.patch(f'/api/menu/items/{item_id}/visibility', headers=staff,
                        json={'active': False}).status_code == 403


def test_new_beer_has_a_priced_packaging_option_with_bottle_count(client, headers):
    response = client.post('/api/menu/items', headers=headers, json={
        'name': 'Bottled Beer', 'category_code': 'BEER', 'price': 2600, 'bottles_per_unit': 2,
    })
    assert response.status_code == 201
    item = next(item for item in client.get('/api/menu', headers=headers).json()
                if item['id'] == response.json()['id'])
    option = item['groups'][0]['options'][0]
    assert (option['unit_price'], option['bottles'], option['is_default']) == (2600, 2, True)


def test_salted_egg_nuggets_are_listed_as_a_five_piece_snack(client, headers):
    items = client.get('/api/menu', headers=headers).json()
    nuggets, = [item for item in items if item['sku'] == 'SALTED_EGG_NUGGETS']
    assert nuggets['name'] == '咸蛋鸡块'
    assert nuggets['category_code'] == 'SNACKS'
    assert nuggets['description'] == '5 pcs'
    assert nuggets['base_price'] == 900


@pytest.mark.parametrize('sku,old_name,new_name', [
    ('WANTAN_SOUP', '云吞汤', '云吞干'),
    ('SALTED_EGG_NUGGETS', 'Salted Egg Nuggets', '咸蛋鸡块'),
])
def test_existing_snacks_are_renamed_in_place_when_the_menu_is_seeded(client, headers, sku, old_name, new_name):
    with transaction() as db:
        item = db.scalar(select(MenuItem).where(MenuItem.sku == sku))
        item_id = item.id
        item.name, item.base_price = old_name, 850

    seed()
    seed()

    items = client.get('/api/menu', headers=headers).json()
    snack, = [item for item in items if item['sku'] == sku]
    assert (snack['id'], snack['name'], snack['base_price']) == (item_id, new_name, 850)
