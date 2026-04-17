#!/usr/bin/env python3
"""
ASM Global Item Report (IR) Fetcher
------------------------------------
Streams the ASM SUSHI API response to a temp file, then parses it
incrementally with ijson so arbitrarily large global reports never
have to fit in memory all at once.

Usage:
    python fetch_ir.py \
        --requestor-id you@example.org \
        --begin-date 2025-01-01 \
        --end-date 2025-12-31

Dependencies:
    pip install requests ijson
"""

import argparse
import csv
import os
import sys
import tempfile
from datetime import date

# ---------------------------------------------------------------------------
# Dependency checks
# ---------------------------------------------------------------------------
try:
    import requests
except ImportError:
    sys.exit("Missing dependency: pip install requests")

try:
    import ijson
except ImportError:
    sys.exit("Missing dependency: pip install ijson")


# ---------------------------------------------------------------------------
# URL builder  (mirrors worker.js buildApiUrl)
# ---------------------------------------------------------------------------
def build_url(requestor_id, customer_id, report_type, begin_date, end_date, version):
    base = (
        "https://journals.asm.org/r51/reports"
        if version == "5.1"
        else "https://journals.asm.org/reports"
    )
    params = "&".join([
        f"requestor_id={requestor_id}",
        f"customer_id={customer_id}",
        f"begin_date={begin_date}",
        f"end_date={end_date}",
    ])
    return f"{base}/{report_type}?{params}"


# ---------------------------------------------------------------------------
# Month-column helpers  (mirrors worker.js getMonthColumns / formatMonthKey)
# ---------------------------------------------------------------------------
_MONTH_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
               'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def _month_label(year, month):
    return f"{_MONTH_ABBR[month - 1]}-{str(year)[2:]}"


def get_month_columns(begin_date, end_date):
    begin = date.fromisoformat(begin_date)
    end   = date.fromisoformat(end_date)
    cols, y, m = [], begin.year, begin.month
    while date(y, m, 1) <= end:
        cols.append(_month_label(y, m))
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return cols


def api_month_to_label(api_month):
    """'2025-01' → 'Jan-25'"""
    y, m = api_month.split('-')
    return _month_label(int(y), int(m))


# ---------------------------------------------------------------------------
# Identifier helpers  (mirrors worker.js getInstitutionId / extractItemData)
# ---------------------------------------------------------------------------
def _get_institution_id(inst_id):
    if not inst_id:
        return ''
    if isinstance(inst_id, list):                     # v5: array of objects
        for obj in inst_id:
            if obj.get('Type') == 'Proprietary':
                return obj.get('Value', '')
    elif isinstance(inst_id, dict):                   # v5.1: object with keys
        prop = inst_id.get('Proprietary', '')
        return prop[0] if isinstance(prop, list) else prop
    return ''


def _extract_item_data(item):
    ids = item.get('Item_ID', {})
    doi = prop_id = print_issn = online_issn = ''

    if isinstance(ids, list):                         # v5
        for obj in ids:
            t, v = obj.get('Type', ''), obj.get('Value', '')
            if t == 'DOI':          doi        = v
            elif t == 'Proprietary': prop_id   = v
            elif t == 'Print_ISSN':  print_issn = v
            elif t == 'Online_ISSN': online_issn = v
    elif isinstance(ids, dict):                       # v5.1
        doi        = ids.get('DOI', '')
        prop_id    = ids.get('Proprietary', '')
        print_issn = ids.get('Print_ISSN', '')
        online_issn = ids.get('Online_ISSN', '')

    pub_ids = item.get('Publisher_ID', {})
    pub_id = ''
    if isinstance(pub_ids, list):
        for p in pub_ids:
            if p.get('Type') == 'Proprietary':
                pub_id = p.get('Value', '')
                break
    elif isinstance(pub_ids, dict):
        prop = pub_ids.get('Proprietary', '')
        pub_id = prop[0] if isinstance(prop, list) else prop

    return {
        'title':        item.get('Title') or item.get('Item') or '',
        'publisher':    item.get('Publisher', ''),
        'publisher_id': pub_id,
        'platform':     item.get('Platform', ''),
        'doi':          doi,
        'proprietary_id': prop_id,
        'print_issn':   print_issn,
        'online_issn':  online_issn,
    }


# ---------------------------------------------------------------------------
# Row builders  (mirrors worker.js processApiResponse v5 / v5.1 branches)
# ---------------------------------------------------------------------------
def _rows_from_item_v51(item, inst_name, inst_id, month_cols, report_type):
    base = _extract_item_data(item)
    rows = []
    for attr in item.get('Attribute_Performance', []):
        access_type = attr.get('Access_Type', '')
        yop         = attr.get('YOP', '')
        for metric_type, monthly in attr.get('Performance', {}).items():
            monthly_vals = {}
            total = 0
            for api_m, count in monthly.items():
                val = int(count) if count else 0
                total += val
                monthly_vals[api_month_to_label(api_m)] = val

            row = {
                'Institution_Name':       inst_name,
                'Institution_ID':         inst_id,
                'Title':                  base['title'],
                'Publisher':              base['publisher'],
                'Publisher_ID':           base['publisher_id'],
                'Platform':               base['platform'],
                'DOI':                    base['doi'],
                'Proprietary_ID':         base['proprietary_id'],
                'Print_ISSN':             base['print_issn'],
                'Online_ISSN':            base['online_issn'],
                'URI':                    '',
                'Metric_Type':            metric_type,
                'Reporting_Period_Total': total,
            }
            if report_type == 'tr_j3':
                row['Access_Type'] = access_type
            if report_type == 'tr_j4':
                row['YOP'] = yop
            for m in month_cols:
                row[m] = monthly_vals.get(m, 0)
            rows.append(row)
    return rows


def _rows_from_item_v5(item, inst_name, inst_id, month_cols, report_type):
    base        = _extract_item_data(item)
    access_type = item.get('Access_Type', '')
    metric_data = {}

    for perf in item.get('Performance', []):
        period = perf.get('Period', {})
        begin  = period.get('Begin_Date', '')
        if not begin:
            continue
        parts     = begin.split('-')
        month_key = _month_label(int(parts[0]), int(parts[1]))
        for inst in perf.get('Instance', []):
            mt    = inst.get('Metric_Type', '')
            count = int(inst.get('Count') or 0)
            if mt not in metric_data:
                metric_data[mt] = {'monthly': {}, 'total': 0}
            metric_data[mt]['monthly'][month_key] = count
            metric_data[mt]['total'] += count

    rows = []
    for metric_type, data in metric_data.items():
        row = {
            'Institution_Name':       inst_name,
            'Institution_ID':         inst_id,
            'Title':                  base['title'],
            'Publisher':              base['publisher'],
            'Publisher_ID':           base['publisher_id'],
            'Platform':               base['platform'],
            'DOI':                    base['doi'],
            'Proprietary_ID':         base['proprietary_id'],
            'Print_ISSN':             base['print_issn'],
            'Online_ISSN':            base['online_issn'],
            'URI':                    '',
            'Metric_Type':            metric_type,
            'Reporting_Period_Total': data['total'],
        }
        if report_type == 'tr_j3':
            row['Access_Type'] = access_type
        if report_type == 'tr_j4':
            row['YOP'] = item.get('YOP') or item.get('Year_of_Publication') or ''
        for m in month_cols:
            row[m] = data['monthly'].get(m, 0)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Step 1: stream HTTP response → temp file
# ---------------------------------------------------------------------------
def download_to_file(url, dest_path, timeout=600):
    print(f"Fetching: {url}", file=sys.stderr)
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        downloaded = 0
        with open(dest_path, 'wb') as fh:
            for chunk in resp.iter_content(chunk_size=65_536):
                fh.write(chunk)
                downloaded += len(chunk)
                print(
                    f"\r  Downloaded {downloaded / 1_048_576:.1f} MB ...",
                    end='', file=sys.stderr,
                )
    print(f"\r  Download complete: {downloaded / 1_048_576:.1f} MB    ", file=sys.stderr)


# ---------------------------------------------------------------------------
# Step 2: parse JSON file with ijson → write CSV
# ---------------------------------------------------------------------------
def parse_and_write(json_path, csv_path, report_type, begin_date, end_date):
    month_cols = get_month_columns(begin_date, end_date)
    is_ir      = report_type == 'ir'

    # CSV column order mirrors worker.js convertToCSV
    if is_ir:
        base_cols = [
            'Institution_Name', 'Institution_ID', 'Item',
            'Publisher', 'Publisher_ID', 'Platform',
            'DOI', 'Proprietary_ID', 'URI',
        ]
    else:
        base_cols = [
            'Institution_Name', 'Institution_ID', 'Title',
            'Publisher', 'Publisher_ID', 'Platform',
            'DOI', 'Proprietary_ID', 'Print_ISSN', 'Online_ISSN', 'URI',
        ]
    if report_type == 'tr_j4':
        base_cols.append('YOP')
    if report_type == 'tr_j3':
        base_cols.append('Access_Type')
    base_cols += ['Metric_Type', 'Reporting_Period_Total']
    all_cols = base_cols + month_cols

    # For IR the CSV header "Item" maps to the internal field "Title"
    header_to_field = {'Item': 'Title'} if is_ir else {}

    # ---- Pass 1: read Report_Header (tiny, at top of file) ----------------
    inst_name = ''
    inst_id   = ''
    with open(json_path, 'rb') as fh:
        try:
            header    = next(ijson.items(fh, 'Report_Header'))
            inst_name = header.get('Institution_Name', '')
            inst_id   = _get_institution_id(header.get('Institution_ID'))
        except StopIteration:
            pass

    # ---- Pass 2: stream Report_Items → CSV --------------------------------
    print("Parsing and writing CSV ...", file=sys.stderr)
    row_count = 0

    with open(json_path, 'rb') as fh, \
         open(csv_path, 'w', newline='', encoding='utf-8') as csvfh:

        writer = csv.writer(csvfh, quoting=csv.QUOTE_ALL)
        writer.writerow(all_cols)

        for report_item in ijson.items(fh, 'Report_Items.item'):
            # v5.1 wraps articles one level deeper: Report_Items[i].Items[j]
            if 'Items' in report_item:
                articles = report_item['Items']
                fn = _rows_from_item_v51
            elif 'Attribute_Performance' in report_item:
                articles = [report_item]
                fn = _rows_from_item_v51
            else:
                articles = [report_item]
                fn = _rows_from_item_v5

            for article in articles:
                for row in fn(article, inst_name, inst_id, month_cols, report_type):
                    csv_row = [
                        row.get(header_to_field.get(col, col), '')
                        for col in all_cols
                    ]
                    writer.writerow(csv_row)
                    row_count += 1

            if row_count % 5_000 == 0 and row_count:
                print(f"\r  {row_count:,} rows written ...", end='', file=sys.stderr)

    print(f"\r  Done: {row_count:,} rows written.          ", file=sys.stderr)
    return row_count


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(
        description="Fetch an ASM SUSHI report (handles large global IR files)."
    )
    p.add_argument('--requestor-id',  required=True,
                   help='Your email address / requestor ID')
    p.add_argument('--customer-id',   default='0000000000000000',
                   help='Customer ID (default: all-zero global report)')
    p.add_argument('--begin-date',    required=True,
                   help='Begin date  YYYY-MM-DD')
    p.add_argument('--end-date',      required=True,
                   help='End date    YYYY-MM-DD')
    p.add_argument('--report-type',   default='ir',
                   choices=['ir', 'tr_j1', 'tr_j2', 'tr_j3', 'tr_j4'],
                   help='COUNTER report type (default: ir)')
    p.add_argument('--version',       default='5.1', choices=['5', '5.1'],
                   help='COUNTER version (default: 5.1)')
    p.add_argument('--output',        default=None,
                   help='Output CSV path (auto-named if omitted)')
    p.add_argument('--keep-json',     action='store_true',
                   help='Keep the raw downloaded JSON file for inspection')
    p.add_argument('--timeout',       type=int, default=600,
                   help='HTTP read timeout in seconds (default: 600)')
    args = p.parse_args()

    url = build_url(
        args.requestor_id, args.customer_id,
        args.report_type,  args.begin_date, args.end_date, args.version,
    )

    if not args.output:
        ver_slug  = args.version.replace('.', '')
        date_slug = date.today().strftime('%Y%m%d')
        args.output = f"asm_{ver_slug}_{args.report_type}_{date_slug}.csv"

    # Use a named temp file so we can re-open it for ijson (two-pass parse)
    tmp_fd, json_path = tempfile.mkstemp(suffix='.json')
    os.close(tmp_fd)

    try:
        download_to_file(url, json_path, timeout=args.timeout)
        row_count = parse_and_write(
            json_path, args.output,
            args.report_type, args.begin_date, args.end_date,
        )
        print(f"\nSaved → {args.output}  ({row_count:,} rows)")
    finally:
        if args.keep_json:
            print(f"JSON retained → {json_path}", file=sys.stderr)
        else:
            os.unlink(json_path)


if __name__ == '__main__':
    main()
