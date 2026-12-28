"""Bill arithmetic. Mirrors the formulas of the Excel workbook."""
import calendar, datetime
from decimal import Decimal, ROUND_HALF_UP

def rnd(x, places=2):
    """Excel-style ROUND (halves go away from zero)."""
    q = Decimal(1).scaleb(-places)
    return float(Decimal(repr(round(float(x), 9))).quantize(q, rounding=ROUND_HALF_UP))

def rate_for(month, s):
    if 3 <= month <= 6:
        return s['rate_summer']
    if 7 <= month <= 10:
        return s['rate_monsoon']
    return s['rate_winter']

def month_end(y, m):
    return datetime.date(y, m, calendar.monthrange(y, m)[1])

def next_month_end(d):
    return month_end(d.year + (d.month == 12), d.month % 12 + 1)

def fin_year(d):
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[2:]}"

def units_of(row):
    if row.get('present') is None:
        return None
    return rnd(row['present'] - row['prev'] + (row.get('extra') or 0), 3)

def bill_for(t, row, period, s, d):
    """Compute one tenant's charges for one month. Returns None for meter-only entries."""
    units = units_of(row)
    if t['mode'] == 'meter' or units is None:
        return None
    c = period['cesc']
    total = period['share_total']
    share = row['prev_units'] / total if total else 0
    rate = rate_for(d.month, s)
    basic = units * rate
    fppas = share * (c.get('fppas') or 0)
    # excess drawal and shortfall go on the reimbursement bill; duty applies to them, as CESC charges it
    excess = share * (c.get('excess') or 0)
    shortfall = share * (c.get('shortfall') or 0)
    # final account of a departing tenant: this month's CESC charges, not yet billed by CESC, taken on estimate
    est = row.get('est') or {}
    extra = {'est_' + k: est.get(k, 0.0) for k in ('fppas', 'excess', 'shortfall')}
    charges = basic + fppas + excess + shortfall + sum(extra.values())
    duty = charges * s['duty'] / 100
    reimb = rnd(charges + duty, 0)

    if t['demand_mode'] == 'share':
        demand = (c.get('prev_demand') or 0) * share
    else:
        demand = t['kva'] * s['demand_rate']
    demand = rnd(demand)
    d_duty = rnd(demand * s['duty'] / 100)
    maint_demand = rnd((demand + d_duty) * s['maint'] / 100)
    maint_reimb = rnd(reimb * s['maint'] / 100)
    maint = rnd(maint_demand + maint_reimb)
    taxable = rnd(demand + d_duty + maint)
    cgst = rnd(taxable * s['cgst'] / 100)
    sgst = rnd(taxable * s['sgst'] / 100)
    service = rnd(taxable + cgst + sgst, 0)
    return dict(units=units, rate=rate, basic=basic, fppas=fppas, duty=duty, excess=excess,
                shortfall=shortfall, reimb=reimb, demand=demand, demand_duty=d_duty,
                demand_total=rnd(demand + d_duty), maint_demand=maint_demand,
                maint_reimb=maint_reimb, maint=maint, taxable=taxable, cgst=cgst, sgst=sgst,
                round_off=rnd(service - taxable - cgst - sgst), service=service,
                base=rnd(reimb + rnd(service - cgst - sgst, 0), 0), **extra)

ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven',
        'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen']
TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']

def _words(n):
    out = []
    for size, name in ((10 ** 7, 'Crore'), (10 ** 5, 'Lac'), (1000, 'Thousand'), (100, 'Hundred')):
        if n >= size:
            out += [_words(n // size), name]
            n %= size
    if n >= 20:
        out += [TENS[n // 10], ONES[n % 10]]
    elif n:
        out.append(ONES[n])
    return ' '.join(x for x in out if x)

def rupees_in_words(n):
    n = int(rnd(n, 0))
    return f"Rupees {_words(n) if n else 'Zero'} Only"
