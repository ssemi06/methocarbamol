"""Retrieve EPA EPI Suite physicalProperties results, preserving individual responses."""
import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API = 'https://episuite.dev/api/submit'
EPA = 'https://www.epa.gov/tsca-screening-tools/epi-suitetm-estimation-program-interface'


def property_values(prop):
    estimate = prop['estimatedValue']
    return {
        'estimate_C': estimate['value'],
        'selected_value': prop.get('selectedValue'),
        'database_evidence': [
            {key: record.get(key) for key in ('value', 'units', 'author', 'source', 'method', 'pressureMmHg')}
            for record in prop.get('experimentalValues', [])
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='JSON list of id + smiles or cas')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reuse-raw', action='store_true', help='Read existing raw responses before querying missing compounds')
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    molecules = json.loads(args.input.read_text(encoding='utf-8'))
    compound_ids = [molecule['id'] for molecule in molecules]
    if len(set(compound_ids)) != len(compound_ids) or not all(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', i) for i in compound_ids):
        parser.error('Provide unique, lower-case, hyphenated ASCII ids')
    report = {'documentation': EPA, 'api_contract': 'https://episuite.dev/api',
              'summary_created_utc': datetime.now(timezone.utc).isoformat(), 'compounds': []}
    for compound in molecules:
        out = args.output / (compound['id'] + '.json')
        params = {'cas': compound['cas']} if compound.get('cas') else {'smiles': compound['smiles']}
        url = API + '?' + urlencode({**params, 'modules': 'physicalProperties'})
        row = {'id': compound['id'], 'request_url': url}
        try:
            if not (args.reuse_raw and out.is_file()):
                with urlopen(Request(url, headers={'Accept': 'application/json'}), timeout=60) as response:
                    content = response.read()
                json.loads(content)  # do not replace a valid result with an HTML error page
                out.write_bytes(content)
            data = json.loads(out.read_bytes())
            row.update(smiles=data['parameters']['smiles'], raw_file=out.name,
                       model=data['meltingPoint']['output'].splitlines()[0],
                       melting=property_values(data['meltingPoint']), boiling=property_values(data['boilingPoint']))
        except (KeyError, TypeError, ValueError, OSError) as exc:
            row['error'] = f'{type(exc).__name__}: {exc}'
        report['compounds'].append(row)
    summary = args.output / 'summary.json'
    summary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (args.output / 'summary.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        table = csv.writer(stream)
        table.writerow(['compound', 'property', 'estimated_C', 'database_value_C', 'database_source', 'error'])
        for row in report['compounds']:
            if 'error' in row:
                table.writerow([row['id'], '', '', '', '', row['error']])
                continue
            for name in ('melting', 'boiling'):
                prop = row[name]
                for record in prop['database_evidence'] or [{}]:
                    table.writerow([row['id'], name, prop['estimate_C'], record.get('value'), record.get('source'), ''])
    return int(any('error' in row for row in report['compounds']))


if __name__ == '__main__':
    raise SystemExit(main())
