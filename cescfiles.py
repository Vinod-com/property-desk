"""CESC's own bills: the PDF files already kept on this computer, one folder per financial year."""
import os, re
import store

DEFAULT = r'D:\Documents\Real Estate\CESC Ltd\Bills\3A'
MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
NAME = re.compile(r'(?<![a-z])(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|'
                  r'sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])', re.I)

def folder():
    return store.get('cesc_folder', DEFAULT)

def fin_year(d):
    """'2026-11-30' -> 2026, the year in which its April-March year starts."""
    return int(d[:4]) - (int(d[5:7]) < 4)

def label(fy):
    return f'FY {fy}-{(fy + 1) % 100:02d}'

def years():
    """{starting year: folder path} for every year folder found."""
    out = {}
    try:
        entries = list(os.scandir(folder()))
    except OSError:
        return out
    for e in entries:
        m = re.search(r'(20\d\d)\s*[-_ ]\s*(?:20)?(\d\d)(?!\d)', e.name)
        if e.is_dir() and m and int(m[2]) == (int(m[1]) + 1) % 100:
            out[int(m[1])] = e.path
    return out

def files(fy):
    """PDFs of one year, as paths relative to the main folder."""
    path = years().get(fy)
    if not path:
        return []
    found = [os.path.relpath(os.path.join(top, n), folder())
             for top, _, names in os.walk(path) for n in names if n.lower().endswith('.pdf')]
    return sorted(found, key=order)

def order(rel):
    """April to March by the month in the file name; files without one go last."""
    name = os.path.basename(rel)
    months = [(m - 4) % 12 for m in months_in(name)]
    return (min(months) if months else 12, [int(x) for x in re.findall(r'\d+', name)], name.lower())

def months_in(name):
    """Month numbers that a file name mentions: 'Nov 2026', 'November', '2026-11', '05.11.2026' ..."""
    stem = os.path.splitext(name)[0]
    found = {MONTHS.index(m[:3].lower()) + 1 for m in NAME.findall(stem)}
    if not found:
        for pattern in (r'(?<!\d)20\d\d[-_. ](0[1-9]|1[0-2])(?!\d)', r'(?<!\d)(0[1-9]|1[0-2])[-_. ]20\d\d(?!\d)',
                        r'(?<!\d)20\d\d(0[1-9]|1[0-2])(?:[0-3]\d)?(?!\d)'):
            found = {int(m) for m in re.findall(pattern, stem)}
            if found:
                break
    return found

def chosen(d):
    """The file for a month: the one picked earlier, or those whose name mentions the month."""
    pick = store.get('cesc_pick', {}).get(d)
    all_files = files(fin_year(d))
    if pick in all_files:
        return [pick]
    return [f for f in all_files if int(d[5:7]) in months_in(os.path.basename(f))]

def pick(d, rel):
    if rel not in files(fin_year(d)):
        raise store.Problem('That file is not in the folder for this year.')
    store.put(cesc_pick={**store.get('cesc_pick', {}), d: rel})

def read(rel):
    base = os.path.realpath(folder())
    path = os.path.realpath(os.path.join(base, rel))
    # only PDFs inside the CESC folder are ever handed out
    if os.path.commonpath([base, path]) != base or not path.lower().endswith('.pdf') or not os.path.isfile(path):
        raise store.Problem('That bill file was not found.')
    with open(path, 'rb') as f:
        return f.read()
