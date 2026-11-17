"""Back up the local database and apply the November 17 menu additions."""
import sqlite3
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import DATABASE_URL
from app.database.db import transaction
from app.database.seed import seed
from app.models.entities import MenuItem


def main():
    assert DATABASE_URL.startswith('sqlite:///')
    source = Path(DATABASE_URL.removeprefix('sqlite:///'))
    assert source.is_file(), source
    target = source.with_name('pos-before-menu-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.db')
    with sqlite3.connect(source) as db, sqlite3.connect(target) as backup:
        db.backup(backup)
    seed()
    with transaction() as db:
        for item in db.scalars(select(MenuItem).where(MenuItem.sku.in_(
                ['MEE_HOON_KUEH', 'BRAISED_PORK_SIDE', 'CURRY_CHICKEN_SIDE', 'HEINEKEN']))):
            print(item.sku, item.name, item.base_price)
    print('Backup:', target)


if __name__ == '__main__':
    main()
