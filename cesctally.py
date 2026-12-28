"""The two vouchers for a CESC bill: the Journal when it is received and the Payment when it is paid.

The entries follow the vouchers made by hand in this company (JNL/244 and PMT/526 of 2026-27).
"""
import datetime, html, re
import store, tally
from tally import esc, norm

EXPENSE, CESC = 'Electric Charges Paid', 'CESC Ltd. (S/C)'
BANKS = (('HDFC Bank Ltd.', 'HDFC Bank'), ('Kotak Mahindra Bank', 'Kotak Mahindra Bank'), ('ICICI Bank Kolkata', 'ICICI Bank'))
MODES = ('RTGS', 'NEFT')
# CESC's receiving account, as entered by hand on PMT/541 of 2026-27
PAYEE_ACCOUNT, PAYEE_IFSC, PAYEE_BANK = 'CESC HT01 0560 0201 1', 'ICIC0000106', 'ICICI BANK LIMITED'

def _voucher(kind, date, narration, entries, extra=''):
    ymd = date.strftime('%Y%m%d')
    return (f'<VOUCHER VCHTYPE="{kind}" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>{ymd}</DATE>'
            f'<EFFECTIVEDATE>{ymd}</EFFECTIVEDATE><VOUCHERTYPENAME>{kind}</VOUCHERTYPENAME><NARRATION>{esc(narration)}</NARRATION>'
            f'{extra}<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW><VCHENTRYMODE>As Voucher</VCHENTRYMODE>{entries}</VOUCHER>')

def _made(kind, date, amount, party, narration, xml, lines, **more):
    return dict(key=kind.lower(), type=kind, number='(numbered by Tally)', date=date, amount=amount, party=party,
                narration=narration, xml=xml, lines=lines, ledgers=[x for x, _, _ in lines], items=[], **more)

def entry(name, amount, extra=''):
    return tally.amount_entry(name, amount, extra, 'ALLLEDGERENTRIES.LIST')

def journal(month_end, date, units, amount, bill_id, test):
    narration = (f"{'TEST: ' if test else ''}Electricity charges payable for 3A Shakespeare Sarani for the month of "
                 f"{month_end:%b'%y} for {units:g} units accounted for against their Bill ID:{bill_id}")
    xml = _voucher('Journal', date, narration, entry(EXPENSE, -amount) + entry(CESC, amount))
    return _made('Journal', date, amount, CESC, narration, xml, [(EXPENSE, amount, 'Dr'), (CESC, amount, 'Cr')], bill_id=bill_id, ref='')

def payment(month_end, date, amount, bank, mode, ref, bill_id, test):
    short = dict(BANKS)[bank]
    narration = (f"{'TEST: ' if test else ''}{mode} No. {ref} payment made from {short} netbanking to CESC Ltd. "
                 f"for electricity for {month_end:%b'%y} against Bill ID {bill_id}")
    ymd = date.strftime('%Y%m%d')
    bankside = (f'<BANKALLOCATIONS.LIST><DATE>{ymd}</DATE><INSTRUMENTDATE>{ymd}</INSTRUMENTDATE>'
                f'<TRANSACTIONTYPE>Inter Bank Transfer</TRANSACTIONTYPE><IFSCODE>{PAYEE_IFSC}</IFSCODE><BANKNAME>{PAYEE_BANK}</BANKNAME>'
                f'<ACCOUNTNUMBER>{PAYEE_ACCOUNT}</ACCOUNTNUMBER><PAYMENTFAVOURING>{esc(CESC)}</PAYMENTFAVOURING>'
                f'<TRANSFERMODE>{mode}</TRANSFERMODE><INSTRUMENTNUMBER>{esc(ref)}</INSTRUMENTNUMBER>'
                f'<PAYMENTMODE>Transacted</PAYMENTMODE><BANKPARTYNAME>{esc(CESC)}</BANKPARTYNAME>'
                f'<AMOUNT>{amount:.2f}</AMOUNT></BANKALLOCATIONS.LIST>')
    entries = entry(CESC, -amount) + (f'<ALLLEDGERENTRIES.LIST><LEDGERNAME>{esc(bank)}</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>'
                                      f'<ISPARTYLEDGER>Yes</ISPARTYLEDGER><AMOUNT>{amount:.2f}</AMOUNT>{bankside}</ALLLEDGERENTRIES.LIST>')
    xml = _voucher('Payment', date, narration, entries, f'<PARTYLEDGERNAME>{esc(bank)}</PARTYLEDGERNAME>')
    return _made('Payment', date, amount, bank, narration, xml, [(CESC, amount, 'Dr'), (bank, amount, 'Cr')], bill_id=bill_id, ref=ref,
                 payee=f'A/c {PAYEE_ACCOUNT}, IFSC {PAYEE_IFSC}, {PAYEE_BANK}')

def in_tally(company, date):
    """(type, narration) of every live voucher in the financial year of a date."""
    fy = date.year if date.month >= 4 else date.year - 1
    listed = tally.collection('Voucher', ['VoucherTypeName', 'Narration', 'Date', 'IsCancelled'], company,
                              (f'{fy}0401', f'{fy + 1}0331'))
    out = []
    for block in re.findall(r'<VOUCHER[\s>].*?</VOUCHER>', listed, re.S):
        get = lambda tag: html.unescape((re.search(rf'<{tag}[^>]*>([^<]*)</{tag}>', block) or [0, ''])[1]).strip()
        if get('ISCANCELLED').lower() != 'yes':
            out.append((get('VOUCHERTYPENAME').lower(), norm(get('NARRATION'))))
    return out

def same(v, narration, month_end):
    """Whether a voucher already in Tally is this one."""
    if re.search(rf"bill id\s*[:.]?\s*{re.escape(v['bill_id'])}(?!\d)", narration):
        return True
    if v['type'] == 'Payment':
        return norm(v['ref']) in narration.split()
    return f"payable for 3a shakespeare sarani for the month of {month_end:%b'%y}".lower() in narration

def check(v, month_end, company, sent_key):
    """Marks the voucher 'ready', 'done' (found in Tally), 'sent' (by this app, not found) or says what is wrong."""
    if company not in tally.companies():
        raise store.Problem(f'The company "{company}" is not open in Tally.')
    if month_end == datetime.date(2026, 11, 30) and not tally.is_test(company):
        raise store.Problem('November 2026 was entered in Tally by hand. It can only be sent to a test company.')
    ledgers = {norm(x) for x in tally.names(tally.collection('Ledger', ['Name'], company), 'LEDGER')}
    missing = [x for x in v['ledgers'] if norm(x) not in ledgers]
    if any(kind == v['type'].lower() and same(v, n, month_end) for kind, n in in_tally(company, v['date'])):
        v['state'] = 'done'
    elif v['key'] in store.get(sent_key, {}).get(company, []) and not tally.is_test(company):  # a test can be repeated
        v['state'] = 'sent'
    elif missing:
        v['state'] = 'Not found in Tally: ' + ', '.join(missing)
    else:
        v['state'] = 'ready'
    return v
