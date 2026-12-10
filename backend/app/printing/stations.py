from typing import Literal


PrinterGroup = Literal['WANTAN_MEE', 'MEE_HOON_KUEH', 'RICE', 'SNACKS', 'BEVERAGE', 'KITCHEN']

PREP_GROUPS = (
    ('WANTAN_MEE', '云吞面'), ('MEE_HOON_KUEH', '面粉糕'), ('RICE', '饭类'),
    ('SNACKS', '小吃'), ('BEVERAGE', '饮料'),
)
# Submitted orders can still have the original kitchen group.
STATIONS = (('KITCHEN', '面档'), *PREP_GROUPS)
PRINTER_DESTINATIONS = {
    'WANTAN_MEE': 'kitchen', 'MEE_HOON_KUEH': 'kitchen', 'SNACKS': 'kitchen',
    'KITCHEN': 'kitchen', 'RICE': 'rice', 'BEVERAGE': 'beverage',
}


def prep_group(printer_group, category_code, sku=None):
    if printer_group and printer_group != 'KITCHEN':
        return printer_group
    if sku == 'MEE_HOON_KUEH':
        return 'MEE_HOON_KUEH'
    if category_code in ('DRINKS', 'BEER'):
        return 'BEVERAGE'
    if category_code == 'SNACKS':
        return 'SNACKS'
    return 'WANTAN_MEE'


def group_items(items):
    grouped = {group: [] for group, _ in STATIONS}
    for item in items:
        grouped[item['printer_group']].append(item)
    return ((group, relevant) for group, relevant in grouped.items() if relevant)
