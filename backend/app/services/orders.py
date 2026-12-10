import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select
from app.services.pricing import SelectionGroup, PriceValidationError, calculate_price
from app.services import promotions
from app.services import prepayments
from app.services import order_numbers
from app.database.seed import CUSTOM_ITEM_SKU
from app.printing.stations import group_items, prep_group
from app.models.entities import (MenuItem, MenuCategory, ModifierGroup, ModifierOption, MenuItemModifierGroup,
    TableSession, RestaurantTable, OrderBatch, OrderItem, OrderItemModifier, PrintJob, Payment, PaymentReversal, AuditLog, now)


def require(db, model, identity):
    value = db.get(model, identity)
    if value is None:
        raise HTTPException(404, f'{model.__name__} not found')
    return value


def active_session(db, identity):
    session = require(db, TableSession, identity)
    if session.status not in ('OCCUPIED', 'PAYMENT_PENDING'):
        raise HTTPException(409, 'Table session is closed')
    return session


def menu(db, *, include_hidden=False):
    result = []
    campaigns = promotions.active_promotions(db)
    statement = select(MenuItem).join(MenuCategory, MenuItem.category_id == MenuCategory.id)
    if not include_hidden:
        statement = statement.where(MenuItem.active.is_(True))
    for item in db.scalars(statement.order_by(MenuCategory.display_order, MenuItem.display_order, MenuItem.id)):
        if item.sku == CUSTOM_ITEM_SKU:
            continue
        promotion = promotions.for_sku(campaigns, item.sku)
        category = db.get(MenuCategory, item.category_id)
        groups = list(db.scalars(select(ModifierGroup).join(MenuItemModifierGroup, MenuItemModifierGroup.group_id == ModifierGroup.id).where(MenuItemModifierGroup.item_id == item.id).order_by(ModifierGroup.display_order)))
        result.append({'id': item.id, 'name': item.name, 'category_id': item.category_id,
            'base_price': promotion.unit_price if promotion else item.base_price, 'regular_base_price': item.base_price,
            'active': item.active, 'sold_out': item.sold_out, 'promotion': promotions.data(promotion) if promotion else None,
            'sku': item.sku, 'category_code': category.code or 'MAINS', 'category_name': category.name,
            'printer_group': prep_group(item.printer_group or category.printer_group, category.code, item.sku),
            'display_order': item.display_order, 'description': item.description,
            'complimentary': item.complimentary, 'verification_required': item.verification_required,
            'verification_note': item.verification_note,
            'groups': [{'id': g.id, 'name': g.name, 'minimum': g.minimum, 'maximum': g.maximum, 'required': g.minimum > 0,
                'options': [{'id': o.id, 'name': o.name, 'price': o.price,
                             'unit_price': promotion.unit_price if promotion and o.unit_price is not None else o.unit_price,
                             'regular_unit_price': o.unit_price, 'bottles': o.bottles,
                             'enabled': o.enabled, 'incompatible_with': o.incompatible_with, 'is_default': o.is_default}
                            for o in db.scalars(select(ModifierOption).where(ModifierOption.group_id == g.id).order_by(ModifierOption.display_order))]} for g in groups]})
    return result


def price_item(db, item_id, quantity, option_ids, *, campaigns=None, allow_unavailable=False):
    item = require(db, MenuItem, item_id)
    if item.sku == CUSTOM_ITEM_SKU:
        raise HTTPException(422, '请使用自定义餐点入口')
    if not item.active and not allow_unavailable:
        raise HTTPException(422, 'Item is unavailable')
    if item.sold_out and not allow_unavailable:
        raise HTTPException(409, f'{item.name} 已售罄，请移除或改选其他项目。')
    groups = list(db.scalars(
        select(ModifierGroup)
        .join(MenuItemModifierGroup, MenuItemModifierGroup.group_id == ModifierGroup.id)
        .where(MenuItemModifierGroup.item_id == item.id)
    ))
    options = list(db.scalars(
        select(ModifierOption).join(ModifierGroup, ModifierGroup.id == ModifierOption.group_id)
        .where(ModifierOption.group_id.in_([g.id for g in groups]), ModifierOption.enabled == True)
        .order_by(ModifierGroup.display_order, ModifierOption.display_order, ModifierOption.id)
    ))
    selection_groups = [
        SelectionGroup(
            id=group.id,
            name=group.name,
            minimum=group.minimum,
            maximum=group.maximum,
            option_prices={o.id: o.price for o in options if o.group_id == group.id},
        )
        for group in groups
    ]
    try:
        quote = calculate_price(item.base_price, quantity, selection_groups, option_ids)
    except PriceValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    selected = [option for option in options if option.id in option_ids]
    if item.sku == 'MEE_HOON_KUEH':
        packing = {group.id for group in groups if group.name == '用餐方式'}
        soup = {group.id for group in groups if group.name == '打包设置'}
        if any(option.group_id in soup and option.name == '汤分开' for option in selected) and not any(
                option.group_id in packing and option.name == '打包' for option in selected):
            raise HTTPException(422, '汤分开只适用于打包，请先选择打包。')
    if any(set(option.incompatible_with) & set(option_ids) for option in selected):
        raise HTTPException(422, 'Incompatible modifier selections')
    variants = [option for option in selected if option.unit_price is not None]
    if len(variants) > 1:
        raise HTTPException(422, 'Choose only one price variant')
    unit = (variants[0].unit_price + sum(option.price for option in selected)) if variants else quote.unit_price
    promotion = promotions.for_sku(promotions.active_promotions(db) if campaigns is None else campaigns, item.sku)
    if promotion:
        unit = promotion.unit_price
    if unit < 0 or (unit == 0 and not item.complimentary):
        raise HTTPException(422, 'Only complimentary items may have a zero price')
    return item, selected, unit


def snapshot_item(db, item, source, options):
    category = db.get(MenuCategory, source.category_id)
    variant = next((option for option in options if option.unit_price is not None), None)
    item.sku, item.category_code = source.sku, category.code or 'MAINS'
    item.printer_group = prep_group(source.printer_group or category.printer_group, item.category_code, item.sku)
    item.description = source.description
    item.variant_name = variant.name if variant else None
    item.bottles_per_unit = variant.bottles if variant else 0
    item.physical_bottles = item.quantity * item.bottles_per_unit


def item_data(db, item):
    return {'id': item.id, 'name': item.name, 'quantity': item.quantity, 'base_price': item.base_price,
        'menu_item_id': item.menu_item_id,
        'is_custom': item.sku == CUSTOM_ITEM_SKU, 'takeaway': item.sku == CUSTOM_ITEM_SKU and item.description == '打包',
        'unit_price': item.unit_price, 'line_total': item.line_total, 'status': item.status,
        'sku': item.sku, 'category_code': item.category_code, 'printer_group': item.printer_group,
        'description': item.description, 'variant_name': item.variant_name, 'bottles_per_unit': item.bottles_per_unit,
        'physical_bottles': item.physical_bottles, 'notes': item.notes, 'revision': item.revision, 'cancellation_reason': item.cancellation_reason,
        'modifiers': [{'name': m.name, 'price': m.price, 'option_id': m.option_id} for m in db.scalars(select(OrderItemModifier).where(OrderItemModifier.item_id == item.id))]}


def batches(db, session_id):
    return [{'id': b.id, 'order_number': b.order_number, 'business_day': b.business_day, 'status': b.status, 'created_at': b.created_at, 'submitted_at': b.submitted_at, 'notes': b.notes,
             'prepaid_label': b.prepaid_label, 'prepaid_method': b.prepaid_method, 'prepaid_amount': b.prepaid_amount, 'info_revision': b.info_revision,
             'user_id': b.user_id,
             'items': [item_data(db, i) for i in db.scalars(select(OrderItem).where(OrderItem.batch_id == b.id).order_by(OrderItem.id))]}
        for b in db.scalars(select(OrderBatch).where(OrderBatch.session_id == session_id).order_by(OrderBatch.id))]


def bill(db, session_id):
    session = require(db, TableSession, session_id)
    items = list(db.scalars(select(OrderItem).join(OrderBatch).where(OrderBatch.session_id == session_id, OrderBatch.status == 'SUBMITTED', OrderItem.status == 'SUBMITTED')))
    batch_rows = list(db.scalars(select(OrderBatch).where(OrderBatch.session_id == session_id).order_by(OrderBatch.id)))
    all_rows = list(db.scalars(select(OrderItem).join(OrderBatch).where(OrderBatch.session_id == session_id).order_by(OrderItem.id)))
    draft_ids = {row.id for row in batch_rows if row.status == 'DRAFT'}
    credits = prepayments.summary(batch_rows, all_rows)
    for row in credits['rounds']:
        batch = next(b for b in batch_rows if b.id == row['batch_id'])
        row['order_number'] = batch.order_number or batch.id
    labelled = bool(credits['rounds'])
    recovery = db.scalar(select(PaymentReversal).where(PaymentReversal.restored_session_id == session_id))
    prior_payment = db.get(Payment, recovery.payment_id) if recovery else None
    item_snapshots = [item_data(db, item) for item in items]
    token = hashlib.sha256(json.dumps({'status': session.status, 'notes': session.notes, 'revision': session.metadata_revision,
        'batches': [(row.id, row.status, row.info_revision, row.notes, row.prepaid_label, row.prepaid_method, row.prepaid_amount) for row in batch_rows],
        'items': [(row.id, row.status, row.revision, row.quantity, row.line_total) for row in all_rows]}, sort_keys=True).encode()).hexdigest()
    return {'session_id': session.id, 'table': require(db, RestaurantTable, session.table_id).name,
        'table_notes': session.notes, 'metadata_revision': session.metadata_revision, 'change_token': token,
        'has_prepaid_label': labelled,
        'ordering_in_progress': any(row.status == 'DRAFT' and row.batch_id in draft_ids for row in all_rows),
        'prepaid_rounds': credits['rounds'], 'prepaid_total': credits['total'], 'prepaid_token': credits['token'],
        'remaining_amount': max(0, sum(i.line_total for i in items)-credits['total']),
        'overpaid_amount': max(0, credits['total']-sum(i.line_total for i in items)),
        'prepaid_label_status': ('ALL' if credits['total'] >= sum(i.line_total for i in items) else 'PARTIAL') if labelled else None,
        'recovery_offer': {'original_total': prior_payment.original_total if prior_payment.original_total is not None else sum(i.line_total for i in items),
            'total': prior_payment.total, 'offer_reason': prior_payment.offer_reason} if prior_payment else None,
        'all_takeaway': bool(item_snapshots) and all(item['takeaway'] or any(modifier['name'] == '打包' for modifier in item['modifiers']) for item in item_snapshots),
        'status': session.status, 'items': item_snapshots,
        'total': sum(i.line_total for i in items), 'item_count': sum(i.quantity for i in items),
        'opened_at': session.opened_at, 'first_order_at': session.first_order_at, 'paid_at': session.paid_at,
        'closed_at': session.closed_at, 'dining_duration_seconds': dining_duration(session),
        'order_notes': [{'batch_id': batch.id, 'order_number': batch.order_number or batch.id, 'notes': batch.notes} for batch in batch_rows
            if batch.notes and batch.id in {item.batch_id for item in items}],
        'has_drafts': bool(draft_ids)}


def editable_batch(db, identity, user):
    batch = require(db, OrderBatch, identity)
    active_session(db, batch.session_id)
    if batch.status != 'DRAFT':
        raise HTTPException(409, 'Batch is no longer a draft')
    if batch.user_id != user['id'] and user['role'] != 'ADMIN':
        raise HTTPException(403, 'This draft belongs to another staff member')
    return batch


def submit(db, identity, key, user, notes=None, prepaid_label=None, prepaid_method=None, method_provided=False, prepaid_amount=None, amount_provided=False):
    batch = require(db, OrderBatch, identity)
    if batch.user_id != user['id'] and user['role'] != 'ADMIN':
        raise HTTPException(403, 'This draft belongs to another staff member')
    previous = db.scalar(select(OrderBatch).where(OrderBatch.submission_key == key))
    if previous:
        if previous.id != identity:
            raise HTTPException(409, 'Idempotency key already used for another batch')
        original = db.scalar(select(AuditLog).where(AuditLog.action == 'SUBMIT_BATCH', AuditLog.request_key == key))
        original_notes = original.details['notes'] if original else previous.notes
        original_label = original.details['prepaid_label'] if original else previous.prepaid_label
        original_method = original.details.get('prepaid_method') if original else previous.prepaid_method
        original_amount = original.details.get('requested_prepaid_amount', original.details.get('prepaid_amount')) if original else previous.prepaid_amount
        if notes is not None and notes.strip() != original_notes:
            raise HTTPException(409, 'Idempotency key reused with different order notes')
        if prepaid_label is not None and prepaid_label != original_label:
            raise HTTPException(409, 'Idempotency key reused with different paid label')
        if method_provided and (prepaid_method if original_label else None) != original_method:
            raise HTTPException(409, 'Idempotency key reused with different paid method')
        if amount_provided and (prepaid_amount if original_label else None) != original_amount:
            raise HTTPException(409, 'Idempotency key reused with different paid amount')
        return submission_result(db, previous)
    editable_batch(db, identity, user)
    if notes is not None:
        batch.notes = notes.strip()
    if prepaid_label is not None:
        batch.prepaid_label = prepaid_label
    if method_provided:
        batch.prepaid_method = prepaid_method
    if not batch.prepaid_label:
        batch.prepaid_method = None
    if active_session(db, batch.session_id).status == 'PAYMENT_PENDING':
        raise HTTPException(409, 'Checkout in progress; cashier must resume ordering first')
    items = list(db.scalars(select(OrderItem).where(OrderItem.batch_id == identity, OrderItem.status == 'DRAFT').order_by(OrderItem.id)))
    if not items:
        raise HTTPException(422, 'Cannot submit an empty order')
    # Revalidate current menu and snapshot final authoritative prices at submission.
    campaigns = promotions.active_promotions(db)
    for item in items:
        if item.sku == CUSTOM_ITEM_SKU:
            from app.services.custom_items import validate_snapshot
            validate_snapshot(db, item)
            item.printer_group = prep_group(item.printer_group, item.category_code)
            item.line_total, item.status = item.unit_price * item.quantity, 'SUBMITTED'
            continue
        modifiers = list(db.scalars(select(OrderItemModifier).where(OrderItemModifier.item_id == item.id)))
        source, options, unit = price_item(db, item.menu_item_id, item.quantity, [m.option_id for m in modifiers], campaigns=campaigns)
        item.name, item.base_price, item.unit_price = source.name, source.base_price, unit
        item.line_total, item.status = unit * item.quantity, 'SUBMITTED'
        snapshot_item(db, item, source, options)
        for modifier in modifiers:
            option = next(o for o in options if o.id == modifier.option_id)
            modifier.name, modifier.price = option.name, option.price
    if batch.prepaid_label:
        batch.prepaid_amount = prepaid_amount if amount_provided and prepaid_amount is not None else (
            batch.prepaid_amount if batch.prepaid_amount is not None else sum(item.line_total for item in items))
    else:
        batch.prepaid_amount = None
    batch.status, batch.submission_key, batch.submitted_at = 'SUBMITTED', key, now()
    order_numbers.assign(db, batch)
    db.flush()
    session = require(db, TableSession, batch.session_id)
    order_type = 'ADD-ON' if session.first_order_at else 'NEW'
    if session.first_order_at is None:
        session.first_order_at = batch.submitted_at
    session.status = 'OCCUPIED'
    ticket = {'table': require(db, RestaurantTable, session.table_id).name, 'batch_id': batch.id,
        'order_number': batch.order_number, 'business_day': batch.business_day,
        'time': batch.submitted_at, 'order_type': order_type, 'restaurant': '可可·南洋咖啡店', 'notes': batch.notes,
        'table_notes': session.notes, 'prepaid_label': batch.prepaid_label, 'prepaid_method': batch.prepaid_method, 'prepaid_amount': batch.prepaid_amount,
        'items': [item_data(db, i) for i in items]}
    for station, station_items in group_items(ticket['items']):
        db.add(PrintJob(batch_id=batch.id, session_id=session.id, routing_group=station, ticket={**ticket, 'items': station_items}))
    db.add(AuditLog(user_id=user['id'], action='SUBMIT_BATCH', request_key=key,
        details={'batch_id': batch.id, 'notes': batch.notes, 'prepaid_label': batch.prepaid_label, 'prepaid_method': batch.prepaid_method,
            'prepaid_amount': batch.prepaid_amount, 'requested_prepaid_amount': prepaid_amount if batch.prepaid_label else None}))
    db.flush()
    return submission_result(db, batch)


def submission_result(db, batch):
    jobs = list(db.scalars(select(PrintJob).where(PrintJob.batch_id == batch.id).order_by(PrintJob.id)))
    job = jobs[0]
    return {'batch_id': batch.id, 'order_number': batch.order_number, 'business_day': batch.business_day, 'status': batch.status, 'print_job_id': job.id, 'print_status': job.status,
        'print_jobs': [{'id': job.id, 'routing_group': job.routing_group, 'status': job.status} for job in jobs if not job.reprint and job.change_id is None],
        'total': sum(i.line_total for i in db.scalars(select(OrderItem).where(OrderItem.batch_id == batch.id, OrderItem.status == 'SUBMITTED')))}


def payment_data(payment):
    return {k: getattr(payment, k) for k in ('id', 'session_id', 'method', 'total', 'original_total', 'offer_reason', 'settlement', 'received', 'change', 'created_at')}


def pay(db, session_id, data, key, user):
    details = data.model_dump()
    # Keep pre-upgrade retry identities valid when no offer was requested.
    if details['final_total'] is None: details.pop('final_total')
    if not details['offer_reason']: details.pop('offer_reason')
    if not details['print_receipt']: details.pop('print_receipt')
    for field in ('expected_prepaid_total','expected_prepaid_token'):
        if details[field] is None: details.pop(field)
    fingerprint = hashlib.sha256(json.dumps({'session_id': session_id, **details}, sort_keys=True).encode()).hexdigest()
    previous = db.scalar(select(Payment).where(Payment.idempotency_key == key))
    if previous:
        if previous.request_hash != fingerprint:
            raise HTTPException(409, 'Idempotency key reused with different payment details')
        if db.scalar(select(PaymentReversal.id).where(PaymentReversal.payment_id == previous.id)):
            raise HTTPException(409, '此收款已撤销，请从恢复后的桌台重新收款。')
        return payment_data(previous)
    session = active_session(db, session_id)
    current = bill(db, session_id)
    if not current['items']:
        raise HTTPException(422, 'Cannot pay an empty table')
    if current['total'] != data.expected_total:
        raise HTTPException(409, 'Bill changed; refresh before collecting payment')
    total = current['total'] if data.final_total is None else data.final_total
    if total > current['total']:
        raise HTTPException(422, '优惠后总价不可高于原价。')
    prepaid = current['prepaid_total']
    if prepaid and (data.expected_prepaid_total is None or data.expected_prepaid_token is None):
        raise HTTPException(409, '此桌已有已付金额，请刷新收银页后只收剩余金额。')
    if ((data.expected_prepaid_total is not None and data.expected_prepaid_total != prepaid)
            or (data.expected_prepaid_token is not None and data.expected_prepaid_token != current['prepaid_token'])):
        raise HTTPException(409, '已付金额或方式已改变，请刷新后重新核对。')
    remaining = max(0, total-prepaid)
    if remaining and data.method is None:
        raise HTTPException(422, '请选择剩余款项的付款方式。')
    if not remaining and prepaid and data.received:
        raise HTTPException(422, '此桌已付全款，本次无需再收款。')
    if current['has_drafts'] and not data.discard_drafts:
        raise HTTPException(409, 'Unsubmitted drafts exist; submit or explicitly discard them')
    if remaining and data.method == 'CASH' and data.received < remaining:
        raise HTTPException(422, 'Insufficient cash')
    if current['has_drafts']:
        for draft in db.scalars(select(OrderBatch).where(OrderBatch.session_id == session_id, OrderBatch.status == 'DRAFT')):
            draft.status = 'CANCELLED'
            for item in db.scalars(select(OrderItem).where(OrderItem.batch_id == draft.id)):
                item.status = 'CANCELLED'
    additional_received = data.received if remaining and data.method == 'CASH' else remaining
    received = prepaid+additional_received
    allocations = prepayments.allocate(current['prepaid_rounds'],data.method,remaining)
    # Attribute only net sales to payment methods; preserve gross prepaid amounts
    # separately and return the excess as change due.
    excess = max(0, prepaid-total)
    for allocation_method in reversed(list(allocations)):
        returned = min(excess, allocations[allocation_method])
        allocations[allocation_method] -= returned
        excess -= returned
    allocations = {name: amount for name, amount in allocations.items() if amount}
    method = next(iter(allocations)) if len(allocations)==1 else 'OTHER' if allocations else data.method or 'OTHER'
    settlement = {'prepaid_total':prepaid,'additional_collected':remaining,'allocations':allocations,
        'prepaid_rounds':current['prepaid_rounds'],'additional_method':data.method if remaining else None,
        'overpaid_amount':max(0, prepaid-total)}
    payment = Payment(session_id=session_id, user_id=user['id'], idempotency_key=key, request_hash=fingerprint,
        method=method, original_total=current['total'], total=total, offer_reason=data.offer_reason.strip() if total != current['total'] else '',
        received=received, change=received-total, settlement=settlement)
    db.add(payment)
    timestamp = now()
    payment.created_at = timestamp
    session.status, session.closed_at, session.paid_at = 'PAID', timestamp, timestamp
    db.add(AuditLog(user_id=user['id'], action='PAYMENT', details={'session_id': session_id, 'method': method, 'settlement':settlement,
        'original_total': current['total'], 'total': total, 'discount': current['total']-total, 'offer_reason': payment.offer_reason,
        'print_receipt': data.print_receipt}))
    db.flush()
    # Always freeze the receipt; only enqueue paper output when explicitly requested.
    from app.services.receipts import saved, queue_original
    saved(db, payment, create=True)
    if data.print_receipt:
        queue_original(db, payment)
    return payment_data(payment)


def dining_duration(session):
    from datetime import datetime
    if session.status != 'PAID' or not session.first_order_at or not session.paid_at:
        return None
    try:
        first, paid = datetime.fromisoformat(session.first_order_at), datetime.fromisoformat(session.paid_at)
        if first.tzinfo is None or paid.tzinfo is None:
            return None
        seconds = (paid - first).total_seconds()
        return int(seconds) if seconds >= 0 else None
    except (ValueError, TypeError, OverflowError):
        return None
