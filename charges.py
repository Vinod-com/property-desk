"""Rent, service (amenities) and generator invoices.

Two kinds of monthly run:
  adv  rent, amenities and ICICI's monthly generator charge, billed in advance, dated the 1st
  gen  generator charges for the month just run, dated the last day of the month
"""
import calendar, datetime, os, re
import calc, store, tally
from calc import rnd

KINDS = {'rent': 'Rent', 'amenities': 'Service / amenities', 'gsc': 'Generator monthly charge (in advance)',
         'gen_fixed': 'Generator fixed charge (after the month)', 'gen_var': 'Generator variable (by hours run)'}
TYPES = {'adv': ('rent', 'amenities', 'gsc'), 'gen': ('gen_fixed', 'gen_var')}
TITLES = {'adv': 'Rent & service', 'gen': 'Generator'}
SERIES = {  # prefix: (Tally voucher series, income ledger, SAC, SAC description, round-off ledger)
    'RNT': ('Rent', 'Rent Received', '997212', 'Rent', 'Rounding Off'),
    'SCG': ('Amenities', 'Service Charges Received', '997212', 'Rent', 'Rounding Off'),
    'GSC': ('Generator Amenities Chrgs for ICICI Bank', 'Generator Amenities Charges (From ICICI Bank)',
            '997221', 'Property Management Services', 'Rounding Off'),
    'GEN': ('Generator Charges Received', 'Generator Charges Received', '997221', 'Property Management Services', 'Round Off')}
PREFIX = {'rent': 'RNT', 'amenities': 'SCG', 'gsc': 'GSC', 'gen_fixed': 'GEN', 'gen_var': 'GEN'}
GEN_ITEM = 'Generator Power Supply Charges'
PREMISES = '3A Shakespeare Sarani, Kolkata-700071'

def parts(key):
    kind, ym = key.split(':')
    y, m = map(int, ym.split('-'))
    return kind, datetime.date(y, m, 1), calc.month_end(y, m)

def bill_date(key):
    kind, first, last = parts(key)
    return first if kind == 'adv' else last

def ordinal(n):
    return f'{n}{"th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'

def long_day(d):
    return f'{ordinal(d.day)} {d:%B %Y}'

# ---------- masters ----------
def init():
    """First run: the charges as on the December 2026 invoices, and those months recorded as already in Tally."""
    if store.get('charges') is not None:
        return
    store.backup('before-charges')
    ids = {t['name']: t['id'] for t in store.tenants()}
    out = []
    def add(name, kind, item='', lines=(), where='', amount=None, kva=None, rate=None, round_=True, end=''):
        if name in ids:
            out.append(dict(id=len(out) + 1, tid=ids[name], kind=kind, item=item, lines=list(lines), where=where,
                            rates=[['2000-01-01', amount]] if amount is not None else [], kva=kva, rate=rate,
                            round=round_, end=end, active=True))
    at = 'At ' + PREMISES
    floor = lambda f: f'{f}, {PREMISES}'
    icici, idp, kotak = 'ICICI Bank Ltd.', 'IDP Education India Pvt. Ltd.', 'Kotak Mahindra Life Insurance Co. Ltd.'
    fhpl, deal = 'Family Health Plan Insurance TPA Ltd.', 'Dealskart Online Services Pvt. Ltd.'
    gatim, bright, sk = 'Gatim Fashions Pvt. Ltd.', 'Bright Nutricare Pvt. Ltd.', 'Sharekhan Ltd.'
    add(icici, 'rent', 'Lease Rent for Immovable Property at Ground Floor', [at], floor('Ground Floor'), 473607, round_=False)
    add(idp, 'rent', 'Lease Rent for Office Space for Unit-1A, 1st Floor', ['1st Floor. ' + PREMISES], floor('Unit-1A, 1st Floor'), 297563)
    add(idp, 'rent', 'Lease Rent for Office Space for Unit-1B, 1st Floor', ['1st Floor, ' + PREMISES], floor('Unit-1B, 1st Floor'), 275000)
    add(kotak, 'rent', 'Lease Rent for Office Space on 4th Floor', [PREMISES], floor('4th Floor'), 282072)
    add(fhpl, 'rent', 'Lease Rent for Office Space on 7th Floor', [PREMISES], floor('7th Floor'), 323219)
    add(deal, 'rent', 'Lease Rent for One Shop Room on Ground Floor', [at], floor('Ground Floor'), 85963)
    add(gatim, 'rent', 'Rent for A Shop Room at Ground Floor', ['Measuring 225 Sq ft Carpet Area'], floor('Ground Floor'), 70000)
    add(bright, 'rent', 'Lease Rent for One Shop Room on Ground Floor', [at, 'A Shop-Room Measuring 125 Sq ft'], floor('Ground Floor'), 40000)
    add(idp, 'amenities', 'Amenities Charges for Office Space for Unit-1A', ['1st Floor. ' + PREMISES], floor('Unit-1A, 1st Floor'), 297563)
    add(kotak, 'amenities', 'Amenities Charges for Office Space on 4th Floor', [PREMISES], floor('4th Floor'), 282072)
    add(fhpl, 'amenities', 'Amenities Charges for Office Space on 7th Floor', [PREMISES], floor('7th Floor'), 323219)
    add(deal, 'amenities', 'Amenities Charges for A Shop Room on Ground Floor', [at, 'Measuring 516 Sq ft'], floor('Ground Floor'), 84640)
    add(icici, 'gsc', GEN_ITEM, [at], kva=20, rate=930)
    add(icici, 'gen_var', GEN_ITEM, kva=20)
    add(sk, 'gen_fixed', GEN_ITEM, [at], kva=70, rate=420, end='2026-12-31')
    add(sk, 'gen_var', 'Variable Cost :', kva=70, end='2026-12-31')
    add(fhpl, 'gen_var', GEN_ITEM, kva=70)
    store.put(charges=out)
    # already entered in Tally by hand
    for key, first, extra in (('adv:2026-12', dict(RNT=82, SCG=44, GSC=9), {}),
                              ('gen:2026-11', dict(GEN=11), dict(diesel=99.82, hours=1))):
        r = dict(dict(status='draft', skip=[], override={}, first=first, diesel=None, hours=None, bills=[]), **extra)
        r['bills'] = [dict(b, hand=True) for b in build(key, r)]
        r['status'] = 'approved'
        store.put(**{'run:' + key: r})

def all_charges():
    return store.get('charges', [])

def amount_for(c, key):
    """The month's amount. A change or an end date inside the month is charged by days."""
    kind, first, last = parts(key)
    if c['kind'] in ('gsc', 'gen_fixed'):
        rates = [['2000-01-01', rnd(c['kva'] * c['rate'])]]
    else:
        rates = sorted(c['rates'])
    total = 0.0
    for n in range((last - first).days + 1):
        day = (first + datetime.timedelta(n)).isoformat()
        if c['end'] and day > c['end']:
            break
        due = [a for start, a in rates if start <= day]
        total += due[-1] if due else 0
    return rnd(total / last.day)

def per_hour(diesel):
    return rnd(28 / 58.91 * diesel)

# ---------- monthly runs ----------
def keys():
    con = store.db()
    r = con.execute("SELECT k FROM kv WHERE k LIKE 'run:%'").fetchall()
    con.close()
    return sorted((k[0][4:] for k in r), key=lambda k: (k.split(':')[1], k))

def run(key):
    r = store.get('run:' + key)
    if r is None:
        raise store.Problem('No such month')
    if r['status'] != 'approved':
        if parts(key)[0] == 'gen' and r['hours'] is None:
            r['hours'] = meter_hours(key)  # the reading may have been entered after the draft was opened
        r['bills'] = build(key, r)
    return r

def fin_start(d):
    return datetime.date(d.year if d.month >= 4 else d.year - 1, 4, 1).isoformat()

def used_numbers(prefix, date):
    out = []
    for k in keys():
        for b in store.get('run:' + k).get('bills', []):
            if store.get('run:' + k)['status'] == 'approved' and b['prefix'] == prefix and fin_start(datetime.date.fromisoformat(b['date'])) == fin_start(date):
                out.append(b['no'])
    return out

def next_number(prefix, date):
    return max(used_numbers(prefix, date), default=0) + 1

def money_fields(items, round_):
    taxable = rnd(sum(i['amount'] for i in items))
    s = store.settings()
    cgst, sgst = rnd(taxable * s['cgst'] / 100), rnd(taxable * s['sgst'] / 100)
    gross = rnd(taxable + cgst + sgst)
    total = rnd(gross, 0) if round_ else gross
    return dict(items=items, taxable=taxable, cgst=cgst, sgst=sgst, round_off=rnd(total - gross), total=total)

def make_bill(prefix, c_first, date, items, narration):
    return dict(money_fields(items, c_first['round']), prefix=prefix, tid=c_first['tid'], date=date.isoformat(),
                narration=narration, hand=False)

def names():
    return {t['id']: t for t in store.tenants()}

def narrate(c, date):
    who = names()[c['tid']]['name']
    mon = date.strftime("%b'%y")
    if c['kind'] == 'rent':
        return f"Lease Rent receivable from {who} for {c['where']} for {mon}"
    if c['kind'] == 'amenities':
        return f"Amenities Charges receivable from {who} for {c['where']} for {mon}"
    return f'Generator charges receivable from {who} for {mon}'

def line_for(c, key, r):
    """One invoice line for a charge in this run, or None if nothing is due."""
    kind, first, last = parts(key)
    end = last if not c['end'] else min(last, datetime.date.fromisoformat(c['end']))
    name = c['item']
    if c['kind'] == 'gen_var':
        hours, diesel = r.get('hours'), r.get('diesel')
        if not hours or not diesel or hours < 1 or (c['end'] and c['end'] < first.isoformat()):
            return None
        rate = per_hour(diesel)
        amount = rnd(rate * c['kva'] * hours)
        desc = [f'Rs.{rate:.2f} x {c["kva"]:g} KVA x {hours:g} Hour{"" if hours == 1 else "s"}',
                f'(Rs.28/58.91*{diesel:g} = Rs.{rate:.2f})', f'from 1 {first:%B %Y} to {end.day} {end:%B %Y}',
                f"Cost of Diesel in {first:%b'%y} Rs.{diesel:g}"]
    else:
        amount = amount_for(c, key)
        if c['kind'] == 'gsc':
            desc = c['lines'] + [f'For {c["kva"]:g} KVA @ Rs.{c["rate"]:g} Per KVA',
                                 f"From 1st {first:%b'%y} to {ordinal(end.day)} {end:%b'%y}"]
        elif c['kind'] == 'gen_fixed':
            desc = c['lines'] + [f'For {c["kva"]:g} KVA @ {c["rate"]:g} Per KVA', f'from 1 {first:%B %Y} to {end.day} {end:%B %Y}']
        else:
            desc = c['lines'] + [f'From {long_day(first)} to {long_day(end)}']
    override = r['override'].get(str(c['id']))
    if override is not None:
        amount = override
    if amount <= 0:
        return None
    return dict(cid=c['id'], name=name, amount=amount, desc=desc)

def due(key, r):
    """(charge, line) for everything that can go into this run, in tenant order."""
    order = {t['id']: (t['sort'], t['id']) for t in store.tenants()}
    kinds = TYPES[parts(key)[0]]
    mine = sorted((c for c in all_charges() if c['active'] and c['kind'] in kinds),
                  key=lambda c: (kinds.index(c['kind']) if parts(key)[0] == 'adv' else 0, order[c['tid']], c['id']))
    return [(c, line) for c in mine for line in [line_for(c, key, r)] if line]

def build(key, r):
    """The bills of a run. Rent and amenities: one per charge. Generator (after the month): one per tenant."""
    date = bill_date(key)
    groups = {}
    for c, line in due(key, r):
        if c['id'] in r['skip']:
            continue
        prefix = PREFIX[c['kind']]
        k = (prefix, c['tid']) if prefix == 'GEN' else (prefix, c['id'])
        groups.setdefault(k, (c, []))[1].append(line)
    bills, nxt = [], {}
    for (prefix, _), (c, items) in groups.items():
        no = nxt.get(prefix) or r['first'].get(prefix) or next_number(prefix, date)
        nxt[prefix] = no + 1
        bills.append(dict(make_bill(prefix, c, date, items, narrate(c, date)), no=no))
    return bills

def number(b, test=False):
    return f"{'T' if test else ''}{b['prefix']}/{b['no']:03d}/{calc.fin_year(datetime.date.fromisoformat(b['date']))}"

def startable():
    """The next month that can be opened for each type: (key, previous month approved)."""
    out = {}
    for kind in TYPES:
        mine = [k for k in keys() if k.startswith(kind)]
        if mine:
            nxt = calc.next_month_end(parts(mine[-1])[2])
            out[kind] = (f'{kind}:{nxt:%Y-%m}', store.get('run:' + mine[-1])['status'] == 'approved')
    return out

def meter_hours(key):
    """Running hours from the Generator meter on the electricity reading sheet."""
    p = store.get('period:' + parts(key)[2].isoformat())
    t = next((t for t in store.tenants() if t['name'].lower() == 'generator'), None)
    return calc.units_of(p['rows'].get(str(t['id']), {'present': None})) if p and t else None

def start(kind):
    key, ok = startable()[kind]
    if not ok:
        raise store.Problem('Approve the open month before starting the next one.')
    r = dict(status='draft', skip=[], override={}, first={}, diesel=None, hours=None, bills=[])
    if kind == 'gen':
        r['hours'], r['diesel'] = meter_hours(key), last_diesel(key)  # to be checked before approval
    store.put(**{'run:' + key: r})
    return key

def save(key, skip, override, first, diesel, hours):
    r = store.get('run:' + key)
    if r is None or r['status'] == 'approved':
        raise store.Problem('This month is locked.')
    r.update(skip=skip, override=override, first=first, diesel=diesel, hours=hours, bills=[])
    store.put(**{'run:' + key: r})

def approve(key, pin):
    r = run(key)
    if r['status'] == 'approved':
        return
    if parts(key)[0] == 'gen' and any(c['kind'] == 'gen_var' for c in all_charges() if c['active']):
        if r['hours'] is None or (r['hours'] >= 1 and not r['diesel']):
            raise store.Problem('Enter the running hours and the diesel price, then press Save.')
    if not r['bills']:
        raise store.Problem('There is nothing to bill.')
    for b in r['bills']:
        if b['no'] in used_numbers(b['prefix'], datetime.date.fromisoformat(b['date'])):
            raise store.Problem(f'Number {number(b)} is already used. Change the starting number.')
    store.check_pin(pin)
    r['status'] = 'approved'
    store.put(**{'run:' + key: r})
    store.backup('approved-' + key.replace(':', '-'))

def reopen(key, pin):
    r = run(key)
    if any(b['hand'] for b in r['bills']):
        raise store.Problem('These were entered in Tally by hand. They cannot be reopened.')
    sent = store.get('sent:' + key, {})
    if any(v and not tally.is_test(c) for c, v in sent.items()):
        raise store.Problem('Some of these are already in your live books. Correct them in Tally instead.')
    store.check_pin(pin)
    r['status'] = 'draft'
    store.put(**{'run:' + key: r})

# ---------- supplementary bills (an increase that applies to a month already billed) ----------
def shortfalls(key):
    """(charge, difference, from date) where an approved month has been billed less than is now due."""
    r = run(key)
    if r['status'] != 'approved' or parts(key)[0] != 'adv':
        return []
    billed = {}
    for b in r['bills']:
        for i in b['items']:
            billed[i['cid']] = billed.get(i['cid'], 0) + i['amount']
    out = []
    first, last = parts(key)[1:]
    for c in all_charges():
        # only a dated increase in rent or amenities, on a charge this month actually billed
        changes = [s for s, _ in sorted(c['rates'])[1:] if s <= last.isoformat()]
        if (not c['active'] or c['kind'] not in ('rent', 'amenities') or c['id'] not in billed or not changes
                or str(c['id']) in r['override']):
            continue
        diff = rnd(amount_for(c, key) - billed.get(c['id'], 0))
        if diff >= 1:
            since = max(first.isoformat(), max(changes))
            out.append((c, diff, datetime.date.fromisoformat(since)))
    return out

def supplement(key, cid, date, pin, no=None):
    found = next((x for x in shortfalls(key) if x[0]['id'] == cid), None)
    if not found:
        raise store.Problem('Nothing further is due for this charge.')
    c, diff, since = found
    date = datetime.date.fromisoformat(date)
    store.check_pin(pin)
    r = run(key)
    last = parts(key)[2]
    prefix = PREFIX[c['kind']]
    no = int(no or next_number(prefix, date))
    if no < 1 or no in used_numbers(prefix, date):
        raise store.Problem('That number is already used. Enter another.')
    line = dict(cid=c['id'], name=c['item'], amount=diff,
                desc=c['lines'] + [f'Increase from {long_day(since)} to {long_day(last)}'])
    narration = f'{narrate(c, parts(key)[1])} (increase from {since:%d.%m.%Y})'
    r['bills'].append(dict(make_bill(prefix, c, date, [line], narration), no=no))
    store.put(**{'run:' + key: r})
    store.backup('supplement-' + key.replace(':', '-'))

# ---------- Tally ----------
def vouchers(key, company):
    r, test, s, tenants = run(key), tally.is_test(company), store.settings(), names()
    out = []
    for b in r['bills']:
        series, ledger, sac, sac_text, round_ledger = SERIES[b['prefix']]
        t = tenants[b['tid']]
        party, ref, date = t['ledger'].strip(), number(b, test), datetime.date.fromisoformat(b['date'])
        items = ''.join(tally.item(i['name'], i['amount'], s, i['desc'], ledger=ledger, sac=sac, sac_text=sac_text)
                        for i in b['items'])
        xml = tally.invoice(t, s, party, date, series, ref, b['narration'], items, b['total'], b['cgst'], b['sgst'],
                            b['round_off'], round_ledger)
        out.append(dict(key=ref, type='Sales', number=ref, party=party, amount=b['total'], date=date, narration=b['narration'],
                        xml=xml, hand=b['hand'], items=list(dict.fromkeys(i['name'] for i in b['items'])),
                        ledgers=[party, ledger, tally.CGST, tally.SGST] + ([round_ledger] if b['round_off'] else [])))
    return out

def check(key, company):
    if company not in tally.companies():
        raise store.Problem(f'The company "{company}" is not open in Tally.')
    if run(key)['status'] != 'approved':
        raise store.Problem('Approve the month before sending it to Tally.')
    out = tally.mark(vouchers(key, company), company, bill_date(key), 'sent:' + key)
    for v in out:
        if v['hand'] and not tally.is_test(company) and v['state'] != 'done':
            v['state'] = 'Entered by hand: only for a test company'
    return out

# ---------- drafts prepared by the app itself ----------
def today():
    return datetime.date.fromisoformat(os.environ.get('ELEC_TODAY') or datetime.date.today().isoformat())

def auto_drafts():
    """Open the next month's drafts when they fall due. Nothing is ever approved or sent here.
    Rent and service: from the 25th of the month before. Generator: from the 25th of the month itself.
    Electricity: from the 1st of the month. Each waits until the previous month is approved."""
    now = today()
    for kind, (key, ok) in startable().items():
        first = parts(key)[1]
        opens = (first - datetime.timedelta(1)).replace(day=25) if kind == 'adv' else first.replace(day=25)
        if ok and now >= opens:
            start(kind)
    last = store.period_dates()[-1]
    if store.period(last)['status'] == 'approved' and now.isoformat() > last:
        store.start_next_month()

def last_diesel(key):
    for k in reversed([k for k in keys() if k.startswith('gen:') and k < key]):
        if store.get('run:' + k).get('diesel'):
            return store.get('run:' + k)['diesel']
    return None

def increases_ahead():
    """(date, charge, new amount) for increases not yet in force."""
    now = today().isoformat()
    return sorted(((s, c, a) for c in all_charges() if c['active'] and c['kind'] in ('rent', 'amenities')
                   for s, a in c['rates'] if s > now), key=lambda x: x[0])
