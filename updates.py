"""One-time corrections and additions to the records, run when the app starts. A backup is taken first."""
import datetime
import calc, charges, store, tally

IDP, KOTAK = 'IDP Education India Pvt. Ltd.', 'Kotak Mahindra Life Insurance Co. Ltd.'
BRIGHT, SHAREKHAN, FHPL = 'Bright Nutricare Pvt. Ltd.', 'Sharekhan Ltd.', 'Family Health Plan Insurance TPA Ltd.'

def run():
    first_additions()
    number_095()
    icici_fixed_only()
    sharekhan_december_rent()
    bright_differential()
    cesc_november_due()
    family_generator_not_in_tally()
    icici_rent_rounded()
    statements_for_litigation()

def family_generator_not_in_tally():
    """GEN/015 (Family Health, December 2026) was recorded as entered in Tally by hand, but it never was."""
    if store.get('update_gen015'):
        return
    r = store.get('run:gen:2026-12')
    bill = next((b for b in (r or {}).get('bills', []) if b['prefix'] == 'GEN' and b['no'] == 15), None)
    if not bill:
        return
    store.backup('before-gen015')
    bill['hand'] = False
    store.put(**{'run:gen:2026-12': r, 'update_gen015': True})

def icici_rent_rounded():
    """ICICI's rent is billed to the whole rupee from January 2027, like the other invoices."""
    if store.get('update_icici_round'):
        return
    icici = next((t['id'] for t in store.tenants() if t['name'] == 'ICICI Bank Ltd.'), None)
    all_c = charges.all_charges()
    mine = [c for c in all_c if c['tid'] == icici and c['kind'] == 'rent']
    if not mine:
        return
    store.backup('before-icici-rounding')
    for c in mine:
        c['round'] = True
    store.put(charges=all_c)
    key = 'run:adv:2027-01'
    r = store.get(key)
    # a January month already opened: round that bill too, unless it has gone to the live books
    live = [n for company, sent in store.get('sent:adv:2027-01', {}).items() if not tally.is_test(company) for n in sent]
    if r:
        for b in r['bills']:
            if b['tid'] == icici and b['prefix'] == 'RNT' and not b['hand'] and charges.number(b) not in live:
                b.update(charges.money_fields(b['items'], True))
        store.put(**{key: r})
    store.put(update_icici_round=True)

def statements_for_litigation():
    """Hindustan Wires and Atiar Rahman get a statement, as Nellimarla does: cases are pending with them."""
    if store.get('update_statements'):
        return
    store.backup('before-statements')
    ts = store.tenants()
    for t in ts:
        if t['name'] in ('Hindustan Wires Ltd.', 'Atiar Rahman', 'Nellimarla Jute Mills Co. Ltd.'):
            t['statement_only'] = True
    store.put(tenants=ts, update_statements=True)

def cesc_november_due():
    """Due date printed on the November 2026 CESC bill, so that it is watched until marked as paid."""
    if store.get('update_nov_due'):
        return
    store.backup('before-update-nov-due')
    all_p = store.get('cesc_payment', {})
    mine = all_p.get('2026-11-30', {})
    all_p['2026-11-30'] = {**mine, 'due': mine.get('due') or '2026-12-14'}
    store.put(cesc_payment=all_p, update_nov_due=True)

def first_additions():
    if store.get('update_dec24'):
        return
    store.backup('before-update-dec24')
    ids = {t['name']: t['id'] for t in store.tenants()}
    increases(ids)
    idp_differential(ids)
    generator_december(ids)
    sharekhan_final(ids)
    store.put(update_dec24=True)

def number_095():
    """094 was cancelled and 096 is Sharekhan's; 095 is unused, so the other December bills start there."""
    if store.get('update_dec25'):
        return
    p = store.get('period:2026-12-31')
    if p and p['status'] != 'approved' and p.get('first_number') in (94, 97):
        p['first_number'] = 95
        store.put(**{'period:2026-12-31': p})
    store.put(update_dec25=True)

def icici_fixed_only():
    """ICICI pays only the fixed monthly generator charge. Drop the running-hours charge that had been
    assumed for them, and the GEN/011 recorded against them on that assumption."""
    if store.get('update_icici'):
        return
    store.backup('before-icici-update')
    icici = next((t['id'] for t in store.tenants() if t['name'] == 'ICICI Bank Ltd.'), None)
    all_c = charges.all_charges()
    for c in all_c:
        if c['tid'] == icici and c['kind'] == 'gen_var':
            c['active'] = False
    store.put(charges=all_c)
    r = store.get('run:gen:2026-11')
    if r:
        r['bills'] = [b for b in r['bills'] if not (b['tid'] == icici and b['no'] == 11)]
        store.put(**{'run:gen:2026-11': r})
    store.put(update_icici=True)

def find(ids, name, kind, text=''):
    return next((c for c in charges.all_charges() if c['tid'] == ids.get(name) and c['kind'] == kind and text in c['item']), None)

def increases(ids):
    """Rent and service charge increases from the sub-leases."""
    wanted = [(IDP, 'rent', 'Unit-1B', '2026-07-01', 316250), (BRIGHT, 'rent', '', '2026-12-06', 46000),
              (KOTAK, 'rent', '', '2027-06-28', 324383), (KOTAK, 'amenities', '', '2027-06-28', 324383)]
    all_c = charges.all_charges()
    for name, kind, text, start, amount in wanted:
        c = find(ids, name, kind, text)
        if c:
            mine = next(x for x in all_c if x['id'] == c['id'])
            if not any(s >= start[:7] for s, _ in mine['rates']):
                mine['rates'].append([start, amount])
    store.put(charges=all_c)

def idp_differential(ids):
    """RNT/091 of 24.12.2026: Unit-1B differential rent, July to December 2026."""
    r = store.get('run:adv:2026-12')
    c = find(ids, IDP, 'rent', 'Unit-1B')
    if not r or not c or any(b['prefix'] == 'RNT' and b['no'] == 91 for b in r['bills']):
        return
    line = dict(cid=c['id'], name=c['item'], amount=247500.0,
                desc=['1st Floor, ' + charges.PREMISES, 'Differential Rent From 1st July 2026 to 31st December 2026',
                      'As Per Sub-Lease Dated 2nd June 2023', '(Rs.3,16,250 - Rs.2,75,000) * 6'])
    bill = charges.make_bill('RNT', c, datetime.date(2026, 12, 24), [line],
                             f'Differential Lease Rent receivable from {IDP} for July to December 2026')
    r['bills'].append(dict(bill, no=91, hand=True))
    store.put(**{'run:adv:2026-12': r})

def generator_december(ids):
    """GEN/014 (Sharekhan, to 24 December) and GEN/015 (Family Health), as billed."""
    old = store.get('run:gen:2026-12')
    fixed, var = find(ids, SHAREKHAN, 'gen_fixed'), find(ids, SHAREKHAN, 'gen_var')
    family = find(ids, FHPL, 'gen_var')
    if (old and old['status'] == 'approved') or not (fixed and var and family):
        return
    cost = lambda end: [f'from 1 December 2026 to {end} December 2026', "Cost of Diesel in Dec'26 Rs.99.82"]
    rate = '(Rs.28/58.91*99.82 = Rs.47.44)'
    one = charges.make_bill('GEN', fixed, datetime.date(2026, 12, 24), [
        dict(cid=fixed['id'], name=fixed['item'], amount=29400.0,
             desc=fixed['lines'] + ['For 70 KVA @ 420 Per KVA', 'From December 2026 to 24 December 2026']),
        dict(cid=var['id'], name=var['item'], amount=3320.8, desc=['Rs.47.44 x 70 KVA x 1 Hour', rate] + cost(24))],
        f"Generator charges receivable from {SHAREKHAN} for Dec'26")
    one.update(round_off=0.16, total=38610.7)  # as on the e-invoice: not rounded to the rupee
    two = charges.make_bill('GEN', family, datetime.date(2026, 12, 31), [
        dict(cid=family['id'], name=family['item'], amount=3320.8, desc=['Rs.47.44 x 70 KVA x 1 Hour', rate] + cost(31))],
        f"Generator charges receivable from {FHPL} for Dec'26")
    store.put(**{'run:gen:2026-12': dict(status='approved', skip=[], override={}, first={}, diesel=99.82, hours=1,
                                         bills=[dict(one, no=14, hand=True), dict(two, no=15, hand=True)])})

def sharekhan_final(ids):
    """ELR/096 and ELS/096: Sharekhan's last electricity bills. ELS/094 was cancelled."""
    if store.period_dates()[-1] == '2026-11-30':
        store.start_next_month()
    date = '2026-12-31'
    p = store.get('period:' + date)
    tid = str(ids.get(SHAREKHAN))
    if not p or p['status'] == 'approved' or tid not in p['rows'] or p['rows'][tid].get('final'):
        return
    bill = dict(units=38.0, rate=7.24, basic=275.12, fppas=3074.83, duty=586.24, excess=0.0, shortfall=0.0,
                reimb=3936.0, demand=26880.0, demand_duty=4704.0, demand_total=31584.0, maint_demand=6316.8,
                maint_reimb=787.2, maint=7104.0, taxable=38688.0, cgst=3481.92, sgst=3481.92, round_off=0.16,
                service=45652.0, base=42624.0, est_fppas=0.0, est_excess=0.0, est_shortfall=0.0, number=96)
    p['rows'][tid].update(prev=95389.0, present=95427.0, extra=0.0, est=dict(fppas=0.0, excess=0.0, shortfall=0.0),
                          final=dict(date='2026-12-17', bill=bill, hand=True))
    store.put(**{'period:' + date: p})

def sharekhan_december_rent():
    """RNT/092 and SCG/048 of 25.12.2026: Sharekhan's last rent and service charges, as entered in Tally."""
    if store.get('update_sharekhan_rent'):
        return
    r = store.get('run:adv:2026-12')
    tid = next((t['id'] for t in store.tenants() if t['name'] == SHAREKHAN), None)
    if not r or tid is None:
        return
    store.backup('before-sharekhan-rent')
    date = datetime.date(2026, 12, 25)
    where = f'3rd Floor, {charges.PREMISES}'
    for prefix, no, item, amount, what in (
            ('RNT', 92, 'Lease Rent for Office Space on 3rd Floor', 263340.0, 'Lease Rent'),
            ('SCG', 48, 'Amenities Charges for Office Space on 3rd Floor', 395010.0, 'Amenities Charges')):
        if any(b['prefix'] == prefix and b['no'] == no for b in r['bills']):
            continue
        line = dict(cid=0, name=item, amount=amount,  # no monthly master: they leave on 31 December
                    desc=[charges.PREMISES, 'From 1st December to 31st December 2026'])
        bill = charges.make_bill(prefix, dict(tid=tid, round=True), date, [line],
                                 f"{what} receivable from {SHAREKHAN} for, {where} for Dec'26")
        r['bills'].append(dict(bill, no=no, hand=True))
    r['bills'].sort(key=lambda b: b['prefix'])  # stable: rent, service and generator stay together
    store.put(**{'run:adv:2026-12': r, 'update_sharekhan_rent': True})

def bright_differential():
    """RNT/090 of 24.12.2026: Bright Nutricare's increase from 6 December, Rs.5,939 with GST in Tally."""
    if store.get('update_bright_diff'):
        return
    r = store.get('run:adv:2026-12')
    ids = {t['name']: t['id'] for t in store.tenants()}
    c = find(ids, BRIGHT, 'rent')
    if not r or not c:
        return
    mine = [b for b in r['bills'] if b['prefix'] == 'RNT' and b['tid'] == c['tid']]
    if len(mine) < 2 and not any(b['prefix'] == 'RNT' and b['no'] == 90 for b in r['bills']):
        store.backup('before-bright-differential')
        line = dict(cid=c['id'], name=c['item'], amount=5033.0,  # the whole-rupee figure that gives 5,939
                    desc=c['lines'] + ['Increase from 6th December 2026 to 31st December 2026'])
        bill = charges.make_bill('RNT', c, datetime.date(2026, 12, 24), [line],
                                 f"Differential Lease Rent receivable from {BRIGHT} from 6 to 31 December 2026")
        r['bills'].append(dict(bill, no=90, hand=True))
        r['bills'].sort(key=lambda b: (b['prefix'], b['no']))
        store.put(**{'run:adv:2026-12': r})
    store.put(update_bright_diff=True)
