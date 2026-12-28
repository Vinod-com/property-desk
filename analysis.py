"""Patterns over time: units and amounts by tenant, month by month, year by year or one month across years."""
import csv, datetime, html, io, json

esc = lambda x: html.escape(str(x))
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
VIEWS = (('period', 'Month by month'), ('year', 'Year by year (April to March)'), ('month', 'Same month across years'))
SAME = {'Sharekhan-4': 'Sharekhan Ltd.', 'Sharekhan Ltd.- 3': 'Sharekhan Ltd.', 'Sharekhan Ltd.- 4': 'Sharekhan Ltd.'}

def short(ym):
    return datetime.date.fromisoformat(ym + '-01').strftime("%b'%y")

def fin(ym):
    y = int(ym[:4]) - (int(ym[5:]) < 4)
    return f'{y}-{(y + 1) % 100:02d}'

def choose(records, q):
    """records: (name, 'yyyy-mm', units or None, amount or None, estimated). Returns the choices made."""
    names = sorted({r[0] for r in records})
    months = sorted({r[1] for r in records})
    ticked = [v for k, v in q.items() if k.startswith('t_') and v in names]
    view = q.get('view') if q.get('view') in dict(VIEWS) else 'period'
    end = q.get('to') if q.get('to') in months else months[-1]
    start = q.get('from') if q.get('from') in months else months[max(0, months.index(end) - 11)]
    start, end = min(start, end), max(start, end)
    number = int(q['m']) if q.get('m', '').isdigit() and 1 <= int(q['m']) <= 12 else int(months[-1][5:])
    return dict(names=names, months=months, ticked=ticked, view=view, start=start, end=end, month=number)

def table(records, c):
    """Buckets in time order: label -> name -> [units, amount, estimated amount]; None where nothing is on record."""
    out = {}
    wanted = set(c['ticked'] or c['names'])
    for name, ym, units, amount, estimated in sorted(records, key=lambda r: r[1]):
        if name not in wanted:
            continue
        if c['view'] == 'period':
            if not c['start'] <= ym <= c['end']:
                continue
            label = short(ym)
        elif c['view'] == 'year':
            label = fin(ym)
        else:
            if int(ym[5:]) != c['month']:
                continue
            label = short(ym)
        cell = out.setdefault(label, {}).setdefault(name, [None, None, 0.0, set()])
        if units is not None:
            cell[0] = (cell[0] or 0) + units
        if amount is not None:
            cell[1] = (cell[1] or 0) + amount
            if estimated:
                cell[2] += amount
        cell[3].add(ym)
    return out

def total(cells, i):
    known = [x[i] for x in cells if x[i] is not None]
    return sum(known) if known else None

def show(x, places=0):
    return '-' if x is None else f'{x:,.{places}f}'

def bars(title, points):
    known = [v for _, v in points if v is not None]
    if not known or max(known) <= 0:
        return ''
    W, H, top, bottom = 620, 230, 18, 34
    hi = max(known) * 1.08
    step = W / len(points)
    every = max(1, -(-len(points) // 13))
    out = ''
    for i, (label, v) in enumerate(points):
        x = step * (i + 0.5)
        if v is not None:
            height = (H - top - bottom) * max(v, 0) / hi
            out += (f'<rect class=bar x="{x - step * .36:.1f}" y="{H - bottom - height:.1f}" width="{step * .72:.1f}" height="{height:.1f}" rx=2>'
                    f'<title>{esc(label)}: {v:,.0f}</title></rect>')
            if len(points) <= 13:
                brief = f'{v / 100000:.2f}L' if v >= 100000 else f'{v:,.0f}'
                out += f'<text class=vl x="{x:.1f}" y="{H - bottom - height - 4:.1f}">{brief}</text>'
        if i % every == 0:
            out += f'<text class=ax x="{x:.1f}" y="{H - bottom + 16}">{esc(label)}</text>'
    return (f'<div class=card><h3>{esc(title)}</h3><svg viewBox="0 0 {W} {H}" role=img aria-label="{esc(title)}">'
            f'<line class=base x1=0 x2={W} y1={H - bottom} y2={H - bottom} />{out}</svg></div>')

HINTS = {'period': 'Choose From and to. The Month box is not used.',
         'year': 'All financial years are shown. From, to and Month are not used.',
         'month': 'Choose the Month. From and to are not used.'}
USED = {'period': ('from', 'to'), 'year': (), 'month': ('m',)}
# dims and freezes the boxes the chosen view does not use; all are sent on Show, so choices are kept
SCRIPT = ('<script>(function(){var f=document.getElementById("anf"),used=%s,hint=%s;'
          'function set(){var v=f.elements.view.value;["from","to","m"].forEach(function(n){var e=f.elements[n],on=used[v].indexOf(n)>=0;'
          'e.disabled=!on;e.parentNode.style.opacity=on?1:.4});document.getElementById("anh").textContent=hint[v]}'
          'f.elements.view.addEventListener("change",set);'
          'f.addEventListener("submit",function(){["from","to","m"].forEach(function(n){f.elements[n].disabled=false})});'
          'window.addEventListener("pageshow",set);set()})()</script>') % (json.dumps(USED), json.dumps(HINTS))

def form(block, units, c):
    def options(values, chosen, text):
        return ''.join(f'<option value="{v}"{" selected" if v == chosen else ""}>{esc(text(v))}</option>' for v in values)
    ticks = ''.join(f'<label style="display:inline-block;min-width:240px;padding:3px 0"><input type=checkbox name="t_{i}" value="{esc(n)}"'
                    f'{" checked" if n in c["ticked"] else ""}> {esc(n)}</label>' for i, n in enumerate(c['names']))
    def box(label, name, inner):
        on = name in USED[c['view']]
        return f'<span style="opacity:{1 if on else .4}">{label} <select name={name}{"" if on else " disabled"}>{inner}</select></span>'
    return (f'<form method=get action="/analysis" class=noprint id=anf><input type=hidden name=b value="{block}">'
            f'<p>Show <select name=view>{options([v for v, _ in VIEWS], c["view"], lambda v: dict(VIEWS)[v])}</select> '
            f'&nbsp; {box("From", "from", options(c["months"], c["start"], short))} {box("to", "to", options(c["months"], c["end"], short))} '
            f'&nbsp; {box("Month", "m", options(range(1, 13), c["month"], lambda m: MONTHS[m - 1]))}</p>'
            f'<p><small id=anh>{HINTS[c["view"]]}</small></p>'
            f'<details{" open" if c["ticked"] else ""}><summary>Choose tenants ({len(c["ticked"]) or "all"} selected; tick none for all)</summary><p>{ticks}</p></details>'
            '<p><button>Show</button></p></form>' + SCRIPT)

def heading(c):
    who = 'All' if not c['ticked'] else ', '.join(c['ticked'][:3]) + (f' and {len(c["ticked"]) - 3} more' if len(c['ticked']) > 3 else '')
    when = {'period': f'{short(c["start"])} to {short(c["end"])}', 'year': 'year by year',
            'month': f'{MONTHS[c["month"] - 1]}, year by year'}[c['view']]
    return f'{who}: {when}'

def columns(units, estimates):
    return ([('Units', 0)] if units else []) + [('Amount (Rs.)', 1)] + ([('of which estimated', 2)] if estimates else [])

def render(block, records, q, units):
    c = choose(records, q)
    data = table(records, c)
    estimates = any(cell[2] for row in data.values() for cell in row.values())
    cols = columns(units, estimates)
    buckets = list(data)
    head = ''.join(f'<th class=n>{l}</th>' for l, _ in cols)
    first = {'period': 'Month', 'year': 'Year', 'month': 'Month'}[c['view']]
    by_time = ''
    for label in buckets:
        cells = list(data[label].values())
        months = len(set().union(*(x[3] for x in cells)))
        by_time += (f'<tr><td>{label}' + (f' <small>({months} months)</small>' if c['view'] == 'year' and months < 12 else '') + '</td>'
                    + ''.join(f'<td class=n>{show(total(cells, i)) if i < 2 or total(cells, i) else "-"}</td>' for _, i in cols) + '</tr>')
    everything = [x for row in data.values() for x in row.values()]
    foot = '<tr><th>Total</th>' + ''.join(f'<th class=n>{show(total(everything, i))}</th>' for _, i in cols) + '</tr>'
    names = sorted({n for row in data.values() for n in row})
    per = {n: [data[b][n] for b in buckets if n in data[b]] for n in names}
    by_name = ''.join(f'<tr><td>{esc(n)}</td>' + ''.join(f'<td class=n>{show(total(per[n], i)) if i < 2 or total(per[n], i) else "-"}</td>' for _, i in cols) + '</tr>'
                      for n in sorted(names, key=lambda n: -(total(per[n], 1) or 0)))
    charts = ''
    groups = [('', None)] + ([(n + ': ', n) for n in names] if 2 <= len(names) <= 4 and c['ticked'] else [])
    for prefix, name in groups:
        for label, i in cols[:2 if units else 1]:
            points = [(b, total([data[b][name]] if name in data[b] else [], i) if name else total(list(data[b].values()), i)) for b in buckets]
            charts += bars(prefix + label, points)
    link = '/analysis-csv?' + html.escape(__import__('urllib.parse').parse.urlencode(q))
    note = ''
    if estimates:
        note = ('<p><small>Estimated: unbilled meters have no bill, so their units are priced at CESC\'s average cost per unit for that month '
                '(CESC amount divided by CESC units).</small></p>')
    if not data:
        return form(block, units, c) + '<p class=warn>Nothing on record for that choice.</p>'
    return (form(block, units, c) + f'<h3>{esc(heading(c))}</h3><p><small>Amounts exclude GST. "-" means nothing on record.</small></p>{note}'
            f'<p class=noprint><a class=btn href="{link}">Download for Excel</a> <button onclick="window.print()">Print / Save as PDF</button></p>'
            f'<div class=grid>{charts}</div>'
            f'<table><tr><th>{first}</th>{head}</tr>{by_time}{foot}</table>'
            + (f'<h3>By tenant</h3><table><tr><th>Tenant</th>{head}</tr>{by_name}{foot}</table>' if len(names) > 1 else ''))

def as_csv(records, q, units):
    """One line per period and tenant, so that Excel can filter and pivot it."""
    c = choose(records, q)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['Period', 'Tenant'] + (['Units'] if units else []) + ['Amount excl GST', 'of which estimated'])
    for label, row in table(records, c).items():
        for name, x in sorted(row.items()):
            w.writerow([fin_label(label), name] + ([x[0]] if units else []) + [None if x[1] is None else round(x[1], 2), round(x[2], 2) or ''])
    return out.getvalue().encode('utf-8-sig')

def fin_label(label):
    return 'FY ' + label if label[:2] == '20' else label.replace("'", ' 20')
