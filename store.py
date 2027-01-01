"""SQLite storage, monthly cycle and backups."""
import datetime, hashlib, json, os, secrets, sqlite3
import calc

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get('ELEC_DB') or os.path.join(HERE, 'data', 'billing.db')
BACKUPS = os.path.join(os.path.dirname(DB), 'backups')

DEFAULTS = dict(
    company='RAMPURIA INDUSTRIES & INVESTMENTS LTD.',
    address='10/2, HUNGERFORD STREET, KOLKATA-700017',
    cin='U70200WB1964PLC026166', gstin='19AABCR6319P1ZS',
    rate_summer=7.30, rate_monsoon=7.27, rate_winter=7.24, duty=17.5, demand_rate=384.0,
    maint=20.0, cgst=9.0, sgst=9.0, pin='')

class Problem(Exception):
    pass

def db():
    con = sqlite3.connect(DB, timeout=10)
    con.execute('CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)')
    return con

def get(key, default=None):
    con = db()
    r = con.execute('SELECT v FROM kv WHERE k=?', (key,)).fetchone()
    con.close()
    return json.loads(r[0]) if r else default

def put(**items):
    con = db()
    with con:
        for k, v in items.items():
            con.execute('REPLACE INTO kv VALUES(?,?)', (k, json.dumps(v)))
    con.close()

def init():
    os.makedirs(BACKUPS, exist_ok=True)
    if get('settings') is None:
        with open(os.path.join(HERE, 'seed.json'), encoding='utf-8') as f:
            seed = json.load(f)
        nov = seed['november']
        s = dict(DEFAULTS)
        tenants = seed['tenants']
        nov.update(status='approved', settings=s, tenants=[dict(t) for t in tenants])
        nov['bills'] = compute(nov)
        # Departed from December 2026
        gone = {'Manash e-Commerce Pvt. Ltd.', 'Madhushree Enterprises', 'Quess Corp Ltd.',
                'Nuvama Wealth And Investment Ltd.', 'IndusInd ATM'}
        for t in tenants:
            if t['name'] in gone:
                t['active'] = False
        put(settings=s, tenants=tenants, **{'period:2026-11-30': nov})
    fix_madhushree()
    backup('start')

def fix_madhushree():
    """One-time correction: Madhushree's sub-meter stays on the reading sheet (not billed); it includes IndusInd ATM."""
    if get('fix_madhushree'):
        return
    backup('before-madhushree')
    ts = get('tenants', [])
    for t in ts:
        if t['name'] == 'Madhushree Enterprises':
            t.update(active=True, mode='meter', in_share=True)
            dates = period_dates()
            for before, date in zip(dates, dates[1:]):
                p, old = get('period:' + date), get('period:' + before)['rows'].get(str(t['id']))
                if p['status'] == 'approved' or old is None or str(t['id']) in p['rows']:
                    continue
                p['rows'][str(t['id'])] = dict(prev=old['present'] if old['present'] is not None else old['prev'],
                                              present=None, extra=0.0, prev_units=calc.units_of(old) or 0.0)
                put(**{'period:' + date: p})
        elif t['name'] == 'IndusInd ATM':
            t['active'] = False
    put(tenants=ts, fix_madhushree=True)

def backup(tag):
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    src = db()
    dst = sqlite3.connect(os.path.join(BACKUPS, f'billing-{stamp}-{tag}.db'))
    src.backup(dst)
    dst.close()
    src.close()

def settings():
    return dict(DEFAULTS, **get('settings', {}))

def tenants():
    return sorted(get('tenants', []), key=lambda t: (t['sort'], t['id']))

def period_dates():
    con = db()
    r = con.execute("SELECT k FROM kv WHERE k LIKE 'period:%' ORDER BY k").fetchall()
    con.close()
    return [k[0][7:] for k in r]

def from_bill(date):
    """Figures of a month that come from CESC's bill details: its own, and the charges of the bill before."""
    bills, out = get('cesc_bill', {}), {}
    if date in bills:
        out.update({k: bills[date]['figures'][k] for k in LATER})
    before = [x for x in period_dates() if x < date]
    if before and before[-1] in bills:
        out.update({k: bills[before[-1]]['figures'][k] for k in ('fppas', 'excess', 'shortfall')})
    return out

def is_vacant(t):
    """A tenant who has left a sub-metered space whose meter still has to be read."""
    return not t['active'] and t['mode'] == 'bill' and not t.get('meter_removed')

def departed_names():
    return {t['name'] for t in tenants() if not t['active']}

def period(date):
    p = get('period:' + date)
    if p is None:
        raise Problem('No such month')
    if p['status'] != 'approved':  # drafts follow the current masters and settings
        final = {i for i, r in p['rows'].items() if r.get('final')}  # stays on this month even if marked Left
        p['tenants'] = [dict(t, active=True) if str(t['id']) in final
                        else dict(t, active=True, mode='meter', vacant=True) if is_vacant(t) else t
                        for t in tenants() if t['active'] or str(t['id']) in final or is_vacant(t)]
        p['settings'] = settings()
        earlier = [x for x in period_dates() if x < date]
        known = get('period:' + earlier[-1])['rows'] if earlier else {}
        if earlier:  # may have been typed in after that month was approved
            p['cesc'] = dict(p['cesc'], prev_demand=get('period:' + earlier[-1])['cesc'].get('demand'))
        for t in p['tenants']:
            start = t['opening']
            if t.get('vacant') and str(t['id']) in known:  # carry on from the last reading taken
                last = known[str(t['id'])]
                start = last['present'] if last['present'] is not None else last['prev']
            row = p['rows'].setdefault(str(t['id']), dict(prev=start, present=None, extra=0.0, prev_units=0.0))
            if str(t['id']) not in known:  # new tenant: opening reading may be corrected in the master
                row['prev'] = t['opening']
            elif t.get('vacant'):  # always continues from last month's reading
                row['prev'] = start
        p['cesc'] = dict(p['cesc'], **from_bill(date))
        p['bills'] = compute(p)
    # a tenant who has left and used nothing is not listed; a bill already numbered was issued and stays
    gone = {t['id'] for t in tenants() if not t['active']}
    p['bills'] = {i: b for i, b in p['bills'].items() if not (int(i) in gone and not b.get('units') and not b.get('number'))}
    return p

def compute(p):
    """All bills of a month, with bill numbers assigned in tenant order."""
    s = p['settings']
    d = datetime.date.fromisoformat(p['reading_date'])
    fixed = p.get('numbers')
    nxt = p.get('first_number') or 1
    out = {}
    final = {i: r['final'] for i, r in p['rows'].items() if r.get('final')}
    reserved = {f['bill']['number'] for f in final.values()}
    for t in sorted(p['tenants'], key=lambda t: (t['sort'], t['id'])):
        if not t['active']:
            continue
        if str(t['id']) in final:  # already issued: figures and number stay as issued
            out[str(t['id'])] = final[str(t['id'])]['bill']
            continue
        b = calc.bill_for(t, p['rows'][str(t['id'])], p, s, d)
        if b is None or (b['reimb'] <= 0 and b['service'] <= 0):
            continue
        if fixed is not None:
            b['number'] = fixed.get(str(t['id']))
        else:
            while nxt in reserved:
                nxt += 1
            b['number'] = nxt
            nxt += 1
        out[str(t['id'])] = b
    return out

def bill_no(p, prefix, number):
    if not number:
        return '(no number)'
    return f"{prefix}/{number:03d}/{calc.fin_year(datetime.date.fromisoformat(p['reading_date']))}"

def start_next_month():
    dates = period_dates()
    last = period(dates[-1])
    if last['status'] != 'approved':
        raise Problem('Approve the open month before starting the next one.')
    d = calc.next_month_end(datetime.date.fromisoformat(last['reading_date']))
    in_share = {str(t['id']) for t in last['tenants'] if t['in_share']}
    rows, total = {}, 0.0
    for tid, r in last['rows'].items():
        u = calc.units_of(r)
        if tid in in_share and u:
            total += u  # includes tenants who have since left
    for t in tenants():
        r = last['rows'].get(str(t['id']))
        if not t['active'] and not is_vacant(t):
            continue
        if r is None:
            rows[str(t['id'])] = dict(prev=t['opening'], present=None, extra=0.0, prev_units=0.0)
        else:
            prev = r['present'] if r['present'] is not None else r['prev']
            rows[str(t['id'])] = dict(prev=prev, present=None, extra=0.0,
                                      prev_units=(calc.units_of(r) or 0.0) if t['in_share'] else 0.0)
    numbers = [b['number'] for b in last['bills'].values() if b.get('number')]
    first = 1 if d.month == 4 else (max(numbers) + 1 if numbers else last.get('first_number') or 1)
    p = dict(reading_date=d.isoformat(), status='draft', share_total=total, rows=rows, first_number=first,
             cesc=dict(units=None, paid=None, max_demand=None, power_factor=None, demand=None,
                       fppas=None, excess=None, shortfall=None, prev_demand=last['cesc'].get('demand')))
    put(**{'period:' + p['reading_date']: p})
    return p['reading_date']

CESC_FIELDS = [('units', 'Units consumed'), ('paid', 'Amount for e-Payment (Rs.)'), ('max_demand', 'Max demand'),
               ('power_factor', 'Power factor'), ('demand', 'Demand charge (Rs.)'), ('fppas', 'FPPAS (Rs.)'),
               ('excess', 'Excess drawal charge (Rs.)'), ('shortfall', 'Shortfall charge (Rs.)')]

# the month's own CESC bill arrives after billing, so these are for the record and may be filled in later
LATER = ('units', 'paid', 'max_demand', 'power_factor', 'demand')

def checks(p):
    """Returns (errors that block approval, warnings)."""
    errors, warnings = [], []
    if p['cesc'].get('prev_demand') is None and any(t['demand_mode'] == 'share' for t in p['tenants']):
        errors.append("Enter the demand charge from last month's CESC bill on last month's Readings screen.")
    for key, label in CESC_FIELDS:
        if key not in LATER and p['cesc'].get(key) is None:
            errors.append(f'CESC bill: "{label}" is blank (enter 0 if there is none).')
    for t in p['tenants']:
        r = p['rows'][str(t['id'])]
        u = calc.units_of(r)
        if u is None and t.get('vacant'):
            warnings.append(f"{t['name']} (vacant premises): no reading entered, so no units are counted this month.")
            continue
        if u is None:
            if t['mode'] != 'meter':
                errors.append(f"{t['name']}: present reading is missing.")
            elif t['in_share']:
                errors.append(f"{t['name']}: present reading is missing (needed for sharing next month).")
            continue
        if u < 0:
            errors.append(f"{t['name']}: present reading is below the previous one.")
        old = r['prev_units']
        if t['mode'] != 'meter' and old and (u > old * 1.5 or u < old * 0.5):
            warnings.append(f"{t['name']}: {u:g} units against {old:g} last month. Please re-check.")
    if not p['share_total'] and any(p['cesc'].get(k) for k in ('fppas', 'excess', 'shortfall')):
        errors.append('No previous units to share the CESC charges over.')
    return errors, warnings

def _hash(pin, salt):
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', pin.encode(), salt.encode(), 100_000).hex()

def check_pin(pin):
    """First use sets the approval PIN."""
    s = settings()
    if not s['pin']:
        if len(pin) < 4:
            raise Problem('Choose an approval PIN of at least 4 characters.')
        s['pin'] = _hash(pin, secrets.token_hex(8))
        put(settings=s)
    elif not secrets.compare_digest(_hash(pin, s['pin'].split(':')[0]), s['pin']):
        raise Problem('Wrong approval PIN.')

def finalise(date, tid, bill_date, given, pin):
    """Issue a departing tenant's last bill before the month is approved."""
    p = period(date)
    if p['status'] == 'approved':
        raise Problem('This month is locked.')
    t = next((t for t in p['tenants'] if str(t['id']) == tid and t['mode'] == 'bill'), None)
    if t is None:
        raise Problem('Choose the tenant.')
    row = p['rows'][tid]
    if row.get('final'):
        raise Problem('This final account is already saved. Cancel it first to change it.')
    units = calc.units_of(row)
    if units is None or units < 0:
        raise Problem(f"Enter and save the present reading of {t['name']} first.")
    if any(p['cesc'].get(k) is None for k in ('fppas', 'excess', 'shortfall')):
        raise Problem('Fill in FPPAS, excess drawal and shortfall and press Save first.')
    if t['demand_mode'] == 'share' and p['cesc'].get('prev_demand') is None:
        raise Problem("Enter the demand charge from last month's CESC bill first.")
    if bill_date[:7] != date[:7] or bill_date > date:
        raise Problem('The bill date must be within the month being billed.')
    datetime.date.fromisoformat(bill_date)
    check_pin(pin)
    total = p['share_total']
    est = {}
    for k in ('fppas', 'excess', 'shortfall'):
        v = given.get(k)
        if v is None:  # same rate per unit as the latest CESC bill
            v = p['cesc'][k] * units / total if total and t['in_share'] else 0.0
        est[k] = calc.rnd(v)
    row['est'] = est
    b = calc.bill_for(t, row, p, p['settings'], datetime.date.fromisoformat(date))
    used = {r['final']['bill']['number'] for r in p['rows'].values() if r.get('final')}
    number = p.get('first_number') or 1
    while number in used:
        number += 1
    b['number'] = number
    row['final'] = dict(date=bill_date, bill=b)
    stored = get('period:' + date)
    stored['rows'][tid] = row
    put(**{'period:' + date: stored})
    backup('final-' + date)

def cancel_final(date, tid, pin):
    p = get('period:' + date)
    if p is None or p['status'] == 'approved':
        raise Problem('This month is locked.')
    if (p['rows'][tid].get('final') or {}).get('hand'):
        raise Problem('This final bill is already entered in Tally, so it cannot be cancelled here.')
    check_pin(pin)
    p['rows'][tid].pop('final', None)
    p['rows'][tid].pop('est', None)
    put(**{'period:' + date: p})

def approve(date, pin):
    p = period(date)
    if p['status'] == 'approved':
        return
    errors, _ = checks(p)
    if errors:
        raise Problem('Cannot approve: ' + ' '.join(errors))
    check_pin(pin)
    p['settings'] = dict(settings(), pin='')
    p['status'] = 'approved'
    put(**{'period:' + date: p})
    backup('approved-' + date)

def reopen(date, pin):
    if date != period_dates()[-1]:
        raise Problem('Only the latest month can be reopened.')
    if date == '2026-11-30':
        raise Problem('November 2026 is the opening record taken from the workbook.')
    check_pin(pin)
    backup('before-reopen')
    p = get('period:' + date)
    p['status'] = 'draft'
    put(**{'period:' + date: p})
