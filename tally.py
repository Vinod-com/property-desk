"""Sends an approved month's bills to TallyPrime running on this computer (XML over HTTP).

GST bills go as Sales vouchers, one each. Reimbursement bills go as one combined Journal voucher.
The entries follow the vouchers already made by hand in this company (ELS/083 and JNL/256).
"""
import datetime, html, os, re, urllib.request
import store

URL = os.environ.get('TALLY_URL', 'http://localhost:9000')
SALES_LEDGER = 'Electricity Service & Maintenance Charges'
CGST, SGST, ROUND = 'Output CGST @9%', 'Output SGST @9%', 'Rounding Off'
INCOME = 'Electricity Charges Received'
ITEM_DEMAND = 'Electricity Demand Charge'
ITEM_MAINT = 'Electricity Services & Maintenence Etc. Chrgs'  # spelt as in Tally
SERIES = 'Electricity Supply'
STATE = 'West Bengal'
# "dispatch from" and place of party, as on the e-invoiced vouchers already made in this company
DISPATCH_NAME, DISPATCH_ADDRESS = 'Rampuria Industries & Investments Ltd.', '10/2 Hungerford Street, Kolkata-700017'
DISPATCH_PINCODE, CITY = '700017', 'KOLKATA'

# Only &, <, > and " are escaped. An apostrophe goes as it is: Python's usual &#x27; is the suspected cause of
# "Unknown Request" from TallyPrime, as every voucher narration ("Nov'26") carried it.
esc = lambda x: html.escape(str(x), quote=False).replace('"', '&quot;')
item_duty = lambda s: f'Govt. Duty @ {s["duty"]:g}%'
norm = lambda x: ' '.join(html.unescape(x).split()).lower()

def call(body, timeout=20):
    """One request to Tally. Never goes through a proxy."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(URL, body.encode('utf-8'), {'Content-Type': 'text/xml; charset=utf-8'})
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read()
    except (OSError, ValueError):
        raise store.Problem('Cannot reach Tally. Open TallyPrime with the company loaded, and check that it is set '
                            'to "Both" on port 9000 (F1, Settings, Connectivity).')
    return raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', errors='replace')

def collection(kind, fields, company=None, period=None, timeout=20, formula=None):
    """Ask Tally for a list (companies, ledgers, stock items, vouchers)."""
    static = '<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>'
    if company:
        static += f'<SVCURRENTCOMPANY>{esc(company)}</SVCURRENTCOMPANY>'
    if period:
        static += f'<SVFROMDATE TYPE="Date">{period[0]}</SVFROMDATE><SVTODATE TYPE="Date">{period[1]}</SVTODATE>'
    xml = call('<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>'
               f'<ID>AppList</ID></HEADER><BODY><DESC><STATICVARIABLES>{static}</STATICVARIABLES><TDL><TDLMESSAGE>'
               f'<COLLECTION NAME="AppList" ISMODIFY="No"><TYPE>{kind}</TYPE><FETCH>{",".join(fields)}</FETCH>'
               + ('<FILTERS>AppOnly</FILTERS>' if formula else '') + '</COLLECTION>'
               + (f'<SYSTEM TYPE="Formulae" NAME="AppOnly">{esc(formula)}</SYSTEM>' if formula else '') +
               '</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>', timeout)
    if '<COLLECTION' not in xml:
        raise store.Problem('Tally did not return a list. Check that the company is open in Tally.')
    return xml

def names(xml, tag):
    """Names of the objects in a list: from the NAME attribute, else the NAME element."""
    found = []
    for attrs, inner in re.findall(rf'<{tag}(\s[^>]*)?>(.*?)</{tag}>', xml, re.S):
        m = re.search(r'\bNAME="([^"]*)"', attrs or '') or re.search(r'<NAME[^>]*>([^<]*)</NAME>', inner)
        if m:
            found.append(html.unescape(m.group(1)))
    return found

def companies():
    return names(collection('Company', ['Name']), 'COMPANY')

def is_test(company):
    return 'test' in company.lower()

def number(p, prefix, n, test):
    # in a test company the numbers start with T, so they cannot clash with the hand-made entries
    return store.bill_no(p, ('T' + prefix[1:]) if test else prefix, n)

def vouchers(p, company):
    """The vouchers for one month: a list of dicts with what is shown in the preview and the XML."""
    test = is_test(company)
    s = p['settings']
    month_end = datetime.date.fromisoformat(p['reading_date'])
    mon, mon_year = month_end.strftime("%b'%y"), month_end.strftime('%b %Y')
    out, debits = [], []
    for t in p['tenants']:
        b = p['bills'].get(str(t['id']))
        if not b or not b.get('number'):
            continue
        final = p['rows'][str(t['id'])].get('final')
        date = datetime.date.fromisoformat(final['date']) if final else month_end
        ledger = t['ledger'].strip()
        hand = bool(final and final.get('hand'))  # already entered in Tally by hand, both bills
        if b['reimb'] > 0 and not hand:
            debits.append((ledger, t['name'], b['reimb'], number(p, 'ELR', b['number'], test), date))
        if b['service'] > 0 and not hand:
            out.append(sales(t, b, s, ledger, date, mon, mon_year, number(p, 'ELS', b['number'], test)))
    if debits:
        out.append(journal(debits, month_end, mon, test))
        # a separate hand journal (on another date) must not be taken for this combined one
        out[-1]['same_date'] = any((r.get('final') or {}).get('hand') for r in p['rows'].values())
    return out

def amount_entry(name, amount, extra='', tag='LEDGERENTRIES.LIST'):
    return (f'<{tag}><LEDGERNAME>{esc(name)}</LEDGERNAME>{extra}<ISDEEMEDPOSITIVE>{"Yes" if amount < 0 else "No"}</ISDEEMEDPOSITIVE>'
            f'<AMOUNT>{amount:.2f}</AMOUNT></{tag}>')

def party_entry(ledger, amount, ref, tag):
    return (f'<{tag}><LEDGERNAME>{esc(ledger)}</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><ISPARTYLEDGER>Yes</ISPARTYLEDGER>'
            f'<AMOUNT>-{amount:.2f}</AMOUNT><BILLALLOCATIONS.LIST><NAME>{esc(ref)}</NAME><BILLTYPE>New Ref</BILLTYPE>'
            f'<AMOUNT>-{amount:.2f}</AMOUNT></BILLALLOCATIONS.LIST></{tag}>')

def item(name, amount, s, lines=(), kva=None, ledger=SALES_LEDGER, sac='996912', sac_text='Electricity Distribution Services'):
    desc = ''.join(f'<BASICUSERDESCRIPTION>{esc(x)}</BASICUSERDESCRIPTION>' for x in lines)
    desc = f'<BASICUSERDESCRIPTION.LIST TYPE="String">{desc}</BASICUSERDESCRIPTION.LIST>' if desc else ''
    qty = f'<ACTUALQTY> {kva:.2f} kVA</ACTUALQTY><BILLEDQTY> {kva:.2f} kVA</BILLEDQTY>' if kva else ''
    rate = f'<RATE>{s["demand_rate"]:.2f}/kVA</RATE>' if kva else ''
    rates = ''.join(f'<RATEDETAILS.LIST><GSTRATEDUTYHEAD>{h}</GSTRATEDUTYHEAD><GSTRATEVALUATIONTYPE>Based on Value</GSTRATEVALUATIONTYPE>'
                    f'<GSTRATE> {r:g}</GSTRATE></RATEDETAILS.LIST>'
                    for h, r in (('CGST', s['cgst']), ('SGST/UTGST', s['sgst']), ('IGST', s['cgst'] + s['sgst'])))
    return (f'<ALLINVENTORYENTRIES.LIST>{desc}<STOCKITEMNAME>{esc(name)}</STOCKITEMNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>'
            f'<GSTOVRDNTAXABILITY>Taxable</GSTOVRDNTAXABILITY><GSTOVRDNTYPEOFSUPPLY>Services</GSTOVRDNTYPEOFSUPPLY>'
            f'<GSTHSNNAME>{sac}</GSTHSNNAME><GSTHSNDESCRIPTION>{esc(sac_text)}</GSTHSNDESCRIPTION>'
            f'{rate}<AMOUNT>{amount:.2f}</AMOUNT>{qty}'
            f'<BATCHALLOCATIONS.LIST><GODOWNNAME>Main Location</GODOWNNAME><BATCHNAME>Primary Batch</BATCHNAME><AMOUNT>{amount:.2f}</AMOUNT>{qty}'
            f'</BATCHALLOCATIONS.LIST>{amount_entry(ledger, amount, tag="ACCOUNTINGALLOCATIONS.LIST")}{rates}</ALLINVENTORYENTRIES.LIST>')

def invoice(t, s, ledger, date, series, ref, narration, items, total, cgst, sgst, round_off, round_ledger=ROUND):
    """The XML of one Sales voucher in Item Invoice form."""
    ymd = date.strftime('%Y%m%d')
    pin = re.search(r'\b\d{6}\b', ' '.join(t['address']))
    gstin = t['gstin'].strip().upper()
    gstin = gstin if gstin.startswith('19') else ''  # only a West Bengal registration is sent
    address = ''.join(f'<ADDRESS>{esc(x)}</ADDRESS>' for x in t['address'])
    buyer = ''.join(f'<BASICBUYERADDRESS>{esc(x)}</BASICBUYERADDRESS>' for x in t['address'])
    party = (f'<PARTYGSTIN>{gstin}</PARTYGSTIN><CONSIGNEEGSTIN>{gstin}</CONSIGNEEGSTIN><GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE>'
             if gstin else '<GSTREGISTRATIONTYPE>Unregistered/Consumer</GSTREGISTRATIONTYPE>')
    pincode = f'<PARTYPINCODE>{pin[0]}</PARTYPINCODE><CONSIGNEEPINCODE>{pin[0]}</CONSIGNEEPINCODE>' if pin else ''
    entries = party_entry(ledger, total, ref, 'LEDGERENTRIES.LIST')
    entries += amount_entry(CGST, cgst) + amount_entry(SGST, sgst)
    if round_off:
        entries += (f'<LEDGERENTRIES.LIST><ROUNDTYPE>Normal Rounding</ROUNDTYPE><LEDGERNAME>{esc(round_ledger)}</LEDGERNAME>'
                    f'<ROUNDLIMIT> 1</ROUNDLIMIT><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>{round_off:.2f}</AMOUNT>'
                    f'<VATEXPAMOUNT>{round_off:.2f}</VATEXPAMOUNT></LEDGERENTRIES.LIST>')
    xml = (f'<VOUCHER VCHTYPE="Sales" ACTION="Create" OBJVIEW="Invoice Voucher View">'
           f'<ADDRESS.LIST TYPE="String">{address}</ADDRESS.LIST><BASICBUYERADDRESS.LIST TYPE="String">{buyer}</BASICBUYERADDRESS.LIST>'
           f'<DATE>{ymd}</DATE><EFFECTIVEDATE>{ymd}</EFFECTIVEDATE><VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>'
           f'<VOUCHERNUMBERSERIES>{series}</VOUCHERNUMBERSERIES><VOUCHERNUMBER>{ref}</VOUCHERNUMBER><NARRATION>{esc(narration)}</NARRATION>'
           f'<PARTYNAME>{esc(ledger)}</PARTYNAME><PARTYLEDGERNAME>{esc(ledger)}</PARTYLEDGERNAME><BASICBUYERNAME>{esc(ledger)}</BASICBUYERNAME>'
           f'<BASICBASEPARTYNAME>{esc(ledger)}</BASICBASEPARTYNAME><PARTYMAILINGNAME>{esc(t["name"])}</PARTYMAILINGNAME>'
           f'<CONSIGNEEMAILINGNAME>{esc(t["name"])}</CONSIGNEEMAILINGNAME>{party}{pincode}'
           f'<STATENAME>{STATE}</STATENAME><CONSIGNEESTATENAME>{STATE}</CONSIGNEESTATENAME><PLACEOFSUPPLY>{STATE}</PLACEOFSUPPLY>'
           f'<COUNTRYOFRESIDENCE>India</COUNTRYOFRESIDENCE><CMPGSTIN>{esc(s["gstin"])}</CMPGSTIN><CMPGSTSTATE>{STATE}</CMPGSTSTATE>'
           f'<BILLTOPLACE>{CITY}</BILLTOPLACE><SHIPTOPLACE>{CITY}</SHIPTOPLACE>'
           f'<DISPATCHFROMNAME>{esc(DISPATCH_NAME)}</DISPATCHFROMNAME><DISPATCHFROMSTATENAME>{STATE}</DISPATCHFROMSTATENAME>'
           f'<DISPATCHFROMPINCODE>{DISPATCH_PINCODE}</DISPATCHFROMPINCODE><DISPATCHFROMPLACE>{STATE}</DISPATCHFROMPLACE>'
           f'<DISPATCHFROMADDRESS.LIST TYPE="String"><DISPATCHFROMADDRESS>{esc(DISPATCH_ADDRESS)}</DISPATCHFROMADDRESS></DISPATCHFROMADDRESS.LIST>'
           '<PERSISTEDVIEW>Invoice Voucher View</PERSISTEDVIEW><VCHENTRYMODE>Item Invoice</VCHENTRYMODE><ISINVOICE>Yes</ISINVOICE>'
           f'{items}{entries}</VOUCHER>')
    return xml

def sales(t, b, s, ledger, date, mon, mon_year, ref):
    kva = t['kva'] if t['demand_mode'] == 'kva' and t['kva'] else None
    items = ''
    if b['demand']:
        items += item(ITEM_DEMAND, b['demand'], s, [f'As Per Rate Charged by CESC Ltd. for {mon_year}'], kva)
    if b['demand_duty']:
        items += item(item_duty(s), b['demand_duty'], s)
    if b['maint']:
        lines = [f'{s["maint"]:g}% On Rs.{x:.2f}'.replace('.00', '') for x in (b['demand_total'], b['reimb']) if x]
        items += item(ITEM_MAINT, b['maint'], s, lines)
    narration = f"Electricity Service & Maintenance charges receivable from {t['name']} for {mon}"
    xml = invoice(t, s, ledger, date, SERIES, ref, narration, items, b['service'], b['cgst'], b['sgst'], b['round_off'])
    return dict(key=ref, type='Sales', number=ref, party=ledger, amount=b['service'], date=date, narration=narration, xml=xml,
                ledgers=[ledger, SALES_LEDGER, CGST, SGST] + ([ROUND] if b['round_off'] else []),
                items=[n for n, v in ((ITEM_DEMAND, b['demand']), (item_duty(s), b['demand_duty']), (ITEM_MAINT, b['maint'])) if v])

def journal(debits, date, mon, test):
    ymd = date.strftime('%Y%m%d')
    total = sum(d[2] for d in debits)
    narration = f"{'TEST: ' if test else ''}Reimbursable Electric charges for {mon} receivable from sundries"
    entries = ''.join(party_entry(ledger, amount, ref, 'ALLLEDGERENTRIES.LIST') for ledger, _, amount, ref, _ in debits)
    entries += amount_entry(INCOME, total, tag='ALLLEDGERENTRIES.LIST')
    xml = (f'<VOUCHER VCHTYPE="Journal" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>{ymd}</DATE>'
           f'<EFFECTIVEDATE>{ymd}</EFFECTIVEDATE><VOUCHERTYPENAME>Journal</VOUCHERTYPENAME><NARRATION>{esc(narration)}</NARRATION>'
           f'<PARTYLEDGERNAME>{esc(debits[0][0])}</PARTYLEDGERNAME><PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW>'
           f'<VCHENTRYMODE>As Voucher</VCHENTRYMODE>{entries}</VOUCHER>')
    return dict(key='journal', type='Journal', number='(numbered by Tally)', party=f'{len(debits)} tenants', amount=total, date=date,
                narration=narration, xml=xml, ledgers=[d[0] for d in debits] + [INCOME], items=[],
                lines=[(ledger, amount, ref) for ledger, _, amount, ref, _ in debits])

def check(p, company):
    """Vouchers for the month, each marked 'ready', 'done' (found in Tally), 'sent' (by this app, not found) or what is wrong."""
    if company not in companies():
        raise store.Problem(f'The company "{company}" is not open in Tally.')
    if p['status'] != 'approved':
        raise store.Problem('Approve the month before sending it to Tally.')
    if p['reading_date'] == '2026-11-30' and not is_test(company):
        raise store.Problem('November 2026 was entered in Tally by hand. It can only be sent to a test company.')
    return mark(vouchers(p, company), company, datetime.date.fromisoformat(p['reading_date']), 'sent:' + p['reading_date'])

def mark(out, company, d, sent_key):
    """Set each voucher's state by comparing it with what is in the company."""
    ledgers = {norm(x) for x in names(collection('Ledger', ['Name'], company), 'LEDGER')}
    stock = {norm(x) for x in names(collection('StockItem', ['Name'], company), 'STOCKITEM')}
    fy = d.year if d.month >= 4 else d.year - 1
    listed = collection('Voucher', ['VoucherNumber', 'VoucherTypeName', 'Narration', 'PartyLedgerName', 'Date', 'IsCancelled'], company,
                        (f'{fy}0401', f'{fy + 1}0331'))
    there, journals = {}, []
    for block in re.findall(r'<VOUCHER[\s>].*?</VOUCHER>', listed, re.S):
        get = lambda tag: html.unescape((re.search(rf'<{tag}[^>]*>([^<]*)</{tag}>', block) or [0, ''])[1]).strip()
        there[get('VOUCHERNUMBER').upper()] = norm(get('PARTYLEDGERNAME'))
        if get('VOUCHERTYPENAME').lower() == 'journal':
            journals.append((norm(get('NARRATION')), get('DATE')))
    sent = store.get(sent_key, {}).get(company, [])
    for v in out:
        missing = [x for x in dict.fromkeys(v['ledgers']) if norm(x) not in ledgers] + [x for x in v['items'] if norm(x) not in stock]
        start = norm(v['narration'].split(' receivable')[0])
        found = there.get(v['number'].upper()) if v['type'] == 'Sales' else None
        if found is not None and found and found != norm(v['party']):
            v['state'] = 'This number is already used in Tally for another account'
        elif found is not None:
            v['state'] = 'done'
        elif v['type'] == 'Journal' and any(
                j.startswith(start) and not (v.get('same_date') and re.fullmatch(r'\d{8}', day) and day != v['date'].strftime('%Y%m%d'))
                for j, day in journals):
            v['state'] = 'done'
        elif v['key'] in sent:  # sent from here, but Tally's list does not show it
            v['state'] = 'sent'
        elif missing:
            v['state'] = 'Not found in Tally: ' + ', '.join(x or '(blank ledger name)' for x in missing)
        else:
            v['state'] = 'ready'
    return out

def log_file():
    return os.path.join(os.path.dirname(store.DB), 'tally_log.txt')

def post(v, company):
    """Create one voucher. Returns an error message, or '' if Tally accepted it."""
    # TallyPrime's own Import form: it answered the older "Import Data" form with "Unknown Request"
    request = ('<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Import</TALLYREQUEST><TYPE>Data</TYPE><ID>Vouchers</ID></HEADER>'
               f'<BODY><DESC><STATICVARIABLES><SVCURRENTCOMPANY>{esc(company)}</SVCURRENTCOMPANY></STATICVARIABLES></DESC>'
               f'<DATA><TALLYMESSAGE xmlns:UDF="TallyUDF">{v["xml"]}</TALLYMESSAGE></DATA></BODY></ENVELOPE>')
    reply = call(request, timeout=60)
    with open(log_file(), 'a', encoding='utf-8') as f:  # kept so a rejection can be diagnosed
        f.write(f'===== {datetime.datetime.now():%d.%m.%Y %H:%M:%S} {v["key"]} =====\n--- SENT ---\n{request}\n--- REPLY ---\n{reply}\n')
    count = lambda tag: int((re.search(rf'<{tag}>\s*(\d+)\s*</{tag}>', reply) or [0, 0])[1])
    if count('CREATED') == 1 and not count('ERRORS') and not count('EXCEPTIONS'):
        return ''
    why = re.findall(r'<LINEERROR>(.*?)</LINEERROR>', reply, re.S)
    counts = ', '.join(f'{k.lower()} {count(k)}' for k in ('CREATED', 'ALTERED', 'ERRORS', 'EXCEPTIONS') if f'<{k}>' in reply)
    said = '; '.join(html.unescape(x).strip() for x in why) or counts or ' '.join(re.sub(r'<[^>]+>', ' ', reply).split())[:200]
    return f'Tally did not accept it. Tally said: {said or "(empty reply)"}'

def send(p, company):
    """Send every electricity voucher that is ready. Returns (voucher, result) pairs."""
    return send_ready(check(p, company), company, 'sent:' + p['reading_date'])

def send_ready(vouchers, company, sent_key):
    results = []
    if os.path.exists(log_file()):
        os.remove(log_file())
    for v in vouchers:
        if v['state'] != 'ready':
            continue
        error = post(v, company)
        if not error:
            sent = store.get(sent_key, {})
            sent.setdefault(company, []).append(v['key'])
            store.put(**{sent_key: sent})
        results.append((v, error))
    return results
