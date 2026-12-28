"""The company's own CESC bill: reading the PDF, working out the figures, and what a late payment costs."""
import calendar, datetime, math, re, zlib
import calc

FROM = '2026-11'            # full bill details are kept from this month
REBATE = 1.0                # % each, for timely payment and for e-payment
LF_RATE = 0.30              # Rs. per unit short of the 25% load factor level
DPS_RATE = 15.0             # % a year on a 360-day year, as worked out from the February 2026 bill

# name, label, may be negative
FIELDS = [('units', 'Units consumed', False), ('bill_kva', 'Billing demand (kVA)', False), ('md_kw', 'Max demand (kW)', False),
          ('pf', 'Power factor (%)', False), ('rate', 'Unit rate (Rs.)', False), ('demand', 'Demand charge as billed (Rs.)', False),
          ('pf_pct', 'Power factor rebate % (minus if a surcharge)', True), ('lf', 'Load factor surcharge (Rs.)', True),
          ('excess', 'Excess drawal charge (Rs.)', False), ('fppas_pct', 'FPPAS % (if the bill gives a percentage)', True),
          ('fppas_unit', 'FPPAS paise per unit (if the bill gives a rate per unit)', True),
          ('other1', 'Other charge or credit, before rebate and duty (Rs.)', True),
          ('other2', 'Other charge or credit, after duty (Rs.)', True), ('rent', 'Rental of meters (Rs.)', False),
          ('bf', 'Unpaid amount or paise brought forward (Rs.)', True), ('dps', 'Delayed payment surcharge (Rs.)', False),
          ('reversal', 'Timely payment rebate taken back (Rs.)', False),
          ('printed', 'Amount for e-Payment printed on the bill (Rs.)', False)]
NEEDED = ('units', 'rate', 'demand', 'pf', 'md_kw')

def compute(b, duty_pct):
    """Every line of the bill, from the figures entered."""
    v = lambda k: b.get(k) or 0.0
    energy = calc.rnd(v('units') * v('rate'))
    pf = calc.rnd(energy * v('pf_pct') / 100)
    parts = v('lf') + v('excess') - pf
    # CESC has charged FPPAS both as a percentage and as a rate per unit
    fppas = (calc.rnd(v('units') * v('fppas_unit') / 100) if v('fppas_unit')
             else calc.rnd((energy + v('demand') + parts) * v('fppas_pct') / 100))
    base = calc.rnd(energy + v('demand') + parts + fppas + v('other1'))
    rebate = calc.rnd(base * REBATE / 100)
    net_charge = calc.rnd(base - rebate)
    duty = calc.rnd(net_charge * duty_pct / 100)
    gross = calc.rnd(base + duty + v('rent') + v('other2') + v('bf') + v('dps') + v('reversal'))
    net = calc.rnd(gross - rebate)
    epay = calc.rnd(net - rebate)
    return dict(energy=energy, pf=pf, fppas=fppas, base=base, rebate=rebate, net_charge=net_charge, duty=duty,
                gross=gross, net=net, epay=epay, pay_epay=math.floor(epay + 1e-6), pay_other=math.floor(net + 1e-6))

def days_in(d):
    return calendar.monthrange(int(d[:4]), int(d[5:7]))[1]

def load_factor(b, d, load_kw):
    """Units against the highest demand (never less than 85% of the contracted load), all hours of the month."""
    kw = max(b.get('md_kw') or 0, 0.85 * load_kw)
    return 100 * (b.get('units') or 0) / (kw * 24 * days_in(d)) if kw else 0

def expected_lf(b, d, load_kw):
    """Surcharge for using less than 25% of the billing demand."""
    level = 0.25 * 0.85 * (b.get('bill_kva') or load_kw) * 24 * days_in(d)
    return calc.rnd(max(0.0, level - (b.get('units') or 0)) * LF_RATE)

def settle(c, due, paid_on, paid_amt):
    """What paying this bill that way brings into the next one, and the rebates really earned."""
    late = bool(due and paid_on and paid_on > due)
    paid = c['pay_epay'] if paid_amt is None else paid_amt
    by_epay = paid <= c['pay_epay'] + 0.5
    if late:
        days = (datetime.date.fromisoformat(paid_on) - datetime.date.fromisoformat(due)).days
        return dict(late=True, days=days, bf=calc.rnd(c['net'] - paid), dps=calc.rnd(c['net'] * DPS_RATE * days / 36000),
                    reversal=c['rebate'], earned_epay=0.0, earned_timely=0.0)
    return dict(late=False, days=0, bf=calc.rnd((c['epay'] if by_epay else c['net']) - paid), dps=0.0, reversal=0.0,
                earned_epay=c['rebate'] if by_epay else 0.0, earned_timely=c['rebate'])

# ---------- reading CESC's PDF ----------
def pages(data):
    """The text of each page, line by line. CESC's files use plain fonts, so no extra software is needed."""
    out = []
    for m in re.finditer(rb'stream\r?\n(.*?)endstream', data, re.S):
        try:
            s = zlib.decompressobj().decompress(m[1])
        except zlib.error:
            continue
        if b'BT' not in s or b'Tj' not in s:
            continue
        lines = {}
        for bt in re.findall(rb'\bBT\b(.*?)\bET\b', s, re.S):
            at = re.search(rb'([\d.]+) 0 0 ([\d.]+) ([\d.]+) ([\d.]+) Tm', bt)
            if not at:
                continue
            for t in re.findall(rb'\(((?:\\.|[^\\)])*)\)\s*Tj', bt, re.S):
                text = re.sub(rb'\\(.)', rb'\1', t).decode('cp1252', 'replace')
                lines.setdefault(round(float(at[4])), []).append((float(at[3]), text))
        out.append([' '.join(t for _, t in sorted(v)) for _, v in sorted(lines.items(), reverse=True)])
    return out

def _date(text, fmt):
    try:
        return datetime.datetime.strptime(text, fmt).date().isoformat()
    except ValueError:
        return None

def read_pdf(data):
    """Figures found in a bill. Returns None if the file is not a readable CESC bill."""
    seen, lines = set(), []
    for page in pages(data):  # the printed frame repeats on every page
        for line in page:
            line = line.strip()
            if line and line not in seen:
                seen.add(line)
                lines.append(line)
    text = '\n'.join(lines)

    def find(pattern, group=1):
        m = re.search(pattern, text)
        return m[group] if m else None

    def amount(pattern):
        x = find(pattern)
        return None if x is None else float(x)

    units = amount(r'CHARGEABLE UNITS\s*-\s*(\d+)')
    month = re.search(r'\b(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER) +(20\d\d)\b', text)
    if units is None or not month:
        return None
    b = dict(units=units)
    b['month'] = _date(f'{month[1]} {month[2]}', '%B %Y')[:7]
    money = r'\s*([\d]+\.\d\d)'
    b['bill_kva'] = amount(r'BILLING DEMAND IN \S+\s*=\s*([\d.]+)')
    b['demand'] = amount(r'DEMAND CHARGE @[^\n]*?KVA +RS\.' + money)
    paise = amount(r'UNIT CHARGE @P\s*(\d+)')
    b['rate'] = None if paise is None else paise / 100
    b['md_kw'] = amount(r'MAX\. DEMAND +([\d.]+) +KW')
    b['pf'] = amount(r'MAX\. DEMAND +[\d.]+ +KW +([\d.]+)')
    b['fppas_pct'] = amount(r'\(A4\)\s*:\s*(-?[\d.]+)%')
    b['fppas_unit'] = amount(r'\(FPPAS\)\s*\n\s*CHARGEABLE +FOR +THE +MONTH[\s\S]*?([\d.]+) +P/UNIT')
    fppas = amount(r'A5 = [^\n]*?:\s*(-?[\d.]+)') or amount(r'\(FPPAS\) *= *RS\.\s*([\d.]+)')
    pf = re.search(r'(CR|DR) P\.F\. \w+ *@ *([\d.]+)%', text)
    b['pf_pct'] = (1 if pf[1] == 'CR' else -1) * float(pf[2]) if pf else 0.0
    lf = re.search(r'(CR|DR) LOAD FACTOR (?:SURCHARGE|REBATE)[\s\S]*?RS\.' + money, text)
    b['lf'] = (1 if lf[1] == 'DR' else -1) * float(lf[2]) if lf else 0.0
    a3 = amount(r'\(A3\)\s*:\s*(-?[\d.]+)')
    energy = calc.rnd(units * (b['rate'] or 0))
    # whatever CESC's total of other components holds beyond the two lines above is excess drawal
    rest = calc.rnd(a3 - b['lf'] + calc.rnd(energy * b['pf_pct'] / 100)) if a3 is not None else 0.0
    drawn = calc.rnd(sum(float(x) for x in re.findall(r'DR (?:DEMAND|ENERGY) CHARGE FOR EXCESS DRAWAL +RS\.\s*([\d.]+)', text)))
    b['excess'] = drawn or (rest if rest > 0.05 else 0.0)
    b['other1'] = rest if rest < -0.05 else 0.0
    b['other2'] = 0.0
    b['rent'] = amount(r'RENTAL OF METERS[ .]*RS\.' + money)
    un = re.search(r'(DR|CR) (?:UNREALISED|EXCESS)[^\n]*?RS\.' + money, text)
    bf = (1 if un[1] == 'DR' else -1) * float(un[2]) if un else 0.0
    b['bf'] = calc.rnd(bf + (amount(r'DR SHORT PAID[^\n]*?RS\.' + money) or 0))
    b['dps'] = amount(r'DR DELAYED PAYMENT SURCHARGE[^\n]*?RS\.' + money) or 0.0
    b['reversal'] = amount(r'DR REBATE FOR NONPAYMENT[\s\S]*?RS\.' + money) or 0.0
    printed = amount(r'RS\.\*+(\d+)\s+RS\.\*+\d+')
    b['printed'] = printed
    due = find(r'(\d\d [A-Z]{3} 20\d\d) +RS\.\*+')
    b['due'] = _date(due, '%d %b %Y') if due else None
    billed = find(r'\b\d{11} +(\d\d [A-Z]{3} 20\d\d)')
    b['bill_date'] = _date(billed, '%d %b %Y') if billed else None
    b['bill_id'] = find(r'BILL ID *: *(\d+)')
    b['meter'] = find(r'(\d{6,8}) *- *DIK')
    # the bill also says how last month's was paid
    paid = re.search(r'RS\. +([\d.]+) +\([^)]*\), ON (\d\d/\d\d/\d\d)', text)
    b['prev_paid_amt'] = float(paid[1]) if paid else None
    b['prev_paid_on'] = _date(paid[2], '%d/%m/%y') if paid else None
    b['total_on_bill'] = amount(r'NET +AMOUNT +\.\.\.[ .]*RS\.' + money)
    b['fppas_on_bill'] = fppas
    return b
