from uuid import uuid4

from sqlalchemy import select

from app.models.entities import MenuCategory, MenuItem, MenuItemModifierGroup, ModifierGroup, ModifierOption
from app.services.orders import require


def add_item(db, data):
    category_id = db.scalar(select(MenuCategory.id).where(MenuCategory.code == data.category_code))
    require(db, MenuCategory, category_id)
    item = MenuItem(sku=f'MENU_{uuid4().hex}', category_id=category_id, name=data.name,
                    description=data.description, base_price=data.price, printer_group=data.printer_group)
    db.add(item)
    db.flush()

    groups = [('用餐方式', 0, 100, [('堂食', 0), ('打包', 0)])]
    if data.category_code == 'BEER':
        groups.insert(0, ('包装', 1, 0, [('每份', data.bottles_per_unit)]))
    for name, minimum, order, options in groups:
        group = ModifierGroup(name=name, minimum=minimum, maximum=1, display_order=order)
        db.add(group)
        db.flush()
        db.add(MenuItemModifierGroup(item_id=item.id, group_id=group.id))
        for index, (label, bottles) in enumerate(options):
            db.add(ModifierOption(group_id=group.id, name=label, price=0, bottles=bottles,
                                  unit_price=data.price if bottles else None,
                                  is_default=index == 0, display_order=index))
    return item
