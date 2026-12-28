"""Credit notes (and replacement bills) read from TallyPrime. Tally is only read, never altered.

A confirmed credit note reduces the bill it names, everywhere the app adds up figures. The bill itself
stays on screen, marked with the credit note's number.
"""
import datetime, html, os, re, time
import store, tally

PREFIXES = ('RNT', 'SCG', 'CAM', 'GSC', 'GEN')  # series whose missing bills can be added to the app
# Credit notes for bills that are already left out of the app's history.
ALREADY = {'CRN/001/2023-24': 'GEN/012/2023-24 of 31.08.2023', 'CRN/002/2023-24': 'GEN/013/2023-24 of 01.09.2023',
           'CRN/003/2024-25': 'GEN/018/2023-24 of 31.10.2024'}
REVERSED = {('GEN/012/2023-24', '2023-08-31'), ('GEN/013/2023-24', '2023-09-01'), ('GEN/018/2023-24', '2024-10-31')}
MONTHS = dict(jan=1, feb=2, mar=3, apr=4, may=5, jun=6, jul=7, aug=8, sep=9, oct=10, nov=11, dec=12)

def saved():
    """Confirmed credit notes, keyed by their Tally number."""
    return store.get('credits', {})

def added():
    """Bills raised directly in Tally that were added to the app."""
    return store.get('added_bills', [])

def offs():
    """{(bill number, date): (taxable, total, [credit note numbers])} for every bill touched."""
    out = {}
    for crn, c in saved().items():
        for t in c['bills']:
            if t.get('month_end'):
                continue
            taxable, total, by = out.get((t['no'], t['date']), (0.0, 0.0, []))
            out[(t['no'], t['date'])] = (taxable + t['taxable'], total + t['total'], by + [crn])
    return out

def off(no, date):
    """What credit notes take off one bill: (taxable, total, [credit note numbers])."""
    return offs().get((no, date), (0.0, 0.0, []))

def off_month(d):
    """For electricity months before the app: {tenant name: (taxable to deduct, [numbers])}."""
    out = {}
    for crn, c in saved().items():
        for t in c['bills']:
            if t.get('month_end') == d:
                amount, by = out.get(t['who'], (0.0, []))
                out[t['who']] = (amount + t['taxable'], by + [crn])
    return out

# ---------- reading Tally ----------
def blocks(xml, tag):
    return re.findall(rf'<{tag}(?:\s[^>]*)?>(.*?)</{tag}>', xml, re.S)

def text(block, tag):
    m = re.search(rf'<{tag}(?:\s[^>]*)?>([^<]*)</{tag}>', block)
    return html.unescape(m.group(1)).strip() if m else ''

def amount(x):
    m = re.search(r'-?\d+(?:\.\d+)?', x.replace(',', ''))
    return float(m.group()) if m else 0.0

def entries(voucher, *tags):
    """The first of these lists that has anything in it (Tally may give the same entries under two names)."""
    for tag in tags:
        found = [b for b in blocks(voucher, re.escape(tag)) if b.strip()]
        if found:
            return found
    return []

def parse(block):
    """One <VOUCHER> from Tally."""
    ledgers = entries(block, 'ALLLEDGERENTRIES.LIST', 'LEDGERENTRIES.LIST')
    items = entries(block, 'ALLINVENTORYENTRIES.LIST', 'INVENTORYENTRIES.LIST')
    # the voucher's own fields, without the lists inside it
    top = re.sub(r'<([A-Z]+(?:\.[A-Z]+)*\.LIST)(?:\s[^>]*)?(?<!/)>.*?</\1>', '', block, flags=re.S)
    ymd = text(top, 'DATE')
    v = dict(number=text(top, 'VOUCHERNUMBER'), type=text(top, 'VOUCHERTYPENAME'),
             date=f'{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}' if len(ymd) >= 8 else '',
             party=text(top, 'PARTYLEDGERNAME'), narration=text(top, 'NARRATION'), cancelled=text(top, 'ISCANCELLED') == 'Yes')
    total = cgst = sgst = other = 0.0
    refs = []
    for e in ledgers:
        allocations = blocks(e, r'BILLALLOCATIONS\.LIST')
        own = re.sub(r'<([A-Z]+\.[A-Z.]*LIST|BILLALLOCATIONS\.LIST)(?:\s[^>]*)?(?<!/)>.*?</\1>', '', e, flags=re.S)
        name, value = text(own, 'LEDGERNAME'), amount(text(own, 'AMOUNT'))
        if tally.norm(name) == tally.norm(v['party']):
            total += value
            refs += [(text(a, 'NAME'), abs(amount(text(a, 'AMOUNT')))) for a in allocations if text(a, 'BILLTYPE') == 'Agst Ref']
        elif 'cgst' in name.lower():
            cgst += value
        elif 'sgst' in name.lower():
            sgst += value
        elif 'round' not in name.lower():
            other += value
    values, names = 0.0, []
    for i in items:
        own = re.sub(r'<([A-Z]+(?:\.[A-Z]+)*\.LIST)(?:\s[^>]*)?(?<!/)>.*?</\1>', '', i, flags=re.S)
        values += amount(text(own, 'AMOUNT'))
        names.append(text(own, 'STOCKITEMNAME'))
    v.update(total=round(abs(total), 2), taxable=round(abs(values if items else other), 2),
             cgst=round(abs(cgst), 2), sgst=round(abs(sgst), 2), refs=refs, what=' + '.join(x for x in names if x))
    return v

FIELDS = ['VoucherNumber', 'VoucherTypeName', 'Date', 'PartyLedgerName', 'Narration', 'IsCancelled',
          'AllLedgerEntries', 'LedgerEntries', 'AllInventoryEntries', 'InventoryEntries']
# Ask Tally to hand over only the two kinds of voucher needed, and only for the chosen year.
ONLY = '($$IsSales:$VoucherTypeName OR $$IsCreditNote:$VoucherTypeName) AND $Date >= ##SVFromDate AND $Date <= ##SVToDate'
CACHE = {}  # (company, year) -> the last reading, so that confirming does not read Tally again

def vouchers_in(xml):
    return re.findall(r'<VOUCHER(?:\s[^>]*)?>.*?</VOUCHER>', xml, re.S)

def read(company, fy, again=True):
    """The credit notes and sales vouchers of one financial year. With again=False the last reading serves."""
    if not again and (company, fy) in CACHE:
        return CACHE[company, fy]
    started = time.time()
    if company not in tally.companies():
        raise store.Problem(f'The company "{company}" is not open in Tally.')
    period = (f'{fy}0401', f'{fy + 1}0331')
    try:
        raw = vouchers_in(tally.collection('Voucher', FIELDS, company, period, timeout=120, formula=ONLY))
    except store.Problem:
        raw = []
    narrowed = bool(raw)
    if not narrowed:  # a year without one sale is unlikely: read everything, in case this Tally ignores the narrowing
        raw = vouchers_in(tally.collection('Voucher', FIELDS, company, period, timeout=180))
    credit, sales, kept = [], [], []
    for block in raw:
        v = parse(block)
        if v['cancelled'] or not (f'{fy}-04-01' <= v['date'] <= f'{fy + 1}-03-31'):
            continue
        if 'credit note' in v['type'].lower():
            credit.append(v)
            kept.append(block)
        elif v['type'].lower() == 'sales':
            sales.append(v)
    with open(os.path.join(os.path.dirname(store.DB), 'tally_creditnotes.xml'), 'w', encoding='utf-8') as f:
        f.write(f'<!-- {company}, {fy}-{fy + 1}: {len(raw)} vouchers read, narrowed: {narrowed} -->\n' + '\n'.join(kept))  # for diagnosis
    by_date = lambda v: (v['date'], v['number'])
    how = f'{len(raw)} vouchers read in {time.time() - started:.0f} seconds{"" if narrowed else " (all kinds)"}'
    CACHE[company, fy] = sorted(credit, key=by_date), sorted(sales, key=by_date), how
    return CACHE[company, fy]

# ---------- matching ----------
def clean(party):
    return re.sub(r'\s*-?\s*\(?\b(DRS|S\.D)\)?\s*$', '', party).strip()

def service_month(t):
    """The month a narration speaks of ("Apr'25", "September 2026"), as yyyy-mm, or None."""
    found = re.findall(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*['’, -]*\s*(\d{4}|\d{2})\b(?![/-])", t, re.I)
    if not found:
        return None
    m, y = found[0]
    return f'{int(y) + (2000 if int(y) < 100 else 0)}-{MONTHS[m[:3].lower()]:02d}'

def words(name):
    return [w for w in re.findall(r'[a-z]+', name.lower()) if w not in ('pvt', 'ltd', 'private', 'limited', 'co', 'drs', 'india')]

def same_party(a, b):
    a, b = words(a), words(b)
    return bool(a and b) and a[0] == b[0]

def record(v):
    """A sales voucher as a bill of the app's history."""
    prefix = v['number'].split('/')[0]
    month = v['date'][:7]
    if prefix in ('GEN', 'GSC', 'CAM') and 'for the period' not in v['narration']:
        month = service_month(v['narration']) or month
    return dict(s=prefix, no=v['number'], date=v['date'], month=month, who=clean(v['party']), what=v['what'],
                taxable=v['taxable'], cgst=v['cgst'], sgst=v['sgst'], total=v['total'], added=True)

def missing(sales, known):
    """Rent, service, CAM and generator bills in Tally that the app does not have. known: {(number, date)} and numbers."""
    pairs, numbers = known
    return [record(v) for v in sales if v['number'].split('/')[0] in PREFIXES and (v['number'], v['date']) not in pairs
            and v['number'] not in numbers and (v['number'], v['date']) not in REVERSED]

# ---------- saving ----------
def confirm(crn, note, bills):
    """bills: [{no, date, who, taxable, total, month_end?}]. An empty list: noted, nothing changed."""
    store.backup('before-credit-note')
    found = saved()
    found[crn] = dict(date=note['date'], party=note['party'], taxable=note['taxable'], total=note['total'], bills=bills,
                      on=datetime.date.today().isoformat())
    store.put(credits=found)

def undo(crn):
    found = saved()
    if found.pop(crn, None) is not None:
        store.put(credits=found)

def add(records):
    have = added()
    seen = {(b['no'], b['date']) for b in have}
    store.put(added_bills=have + [b for b in records if (b['no'], b['date']) not in seen])
