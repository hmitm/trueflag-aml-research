"""Lossless, row-preserving DataRobot cleaning; no learned preprocessing."""
from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path


METADATA = ['source_sha256', 'source_record_number', 'technical_row_id']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True,
                                    ensure_ascii=True, allow_nan=False) + '\n')


def write_csv(path, fields, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def read_source(path, config):
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != config['expected_sha256'] or len(raw) != config['expected_bytes']:
        raise ValueError('Source identity mismatch; cleaning is blocked.')
    text = raw.decode('utf-8', errors='strict')
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=',', quotechar='"',
                        doublequote=True, skipinitialspace=False, strict=True)
    fields = next(reader)
    if fields != config['original_fields'] or len(fields) != len(set(fields)):
        raise ValueError('Unexpected or duplicate schema fields.')
    rows, locations = [], []
    while True:
        start = reader.line_num + 1
        try:
            values = next(reader)
        except StopIteration:
            break
        if len(values) != len(fields):
            raise ValueError(f'Malformed record {len(rows)+1}: {len(values)} fields')
        rows.append(dict(zip(fields, values)))
        locations.append({'source_record_number': len(rows),
                          'physical_line_start': start, 'physical_line_end': reader.line_num})
    identity = {'sha256': sha, 'bytes': len(raw), 'rows': len(rows), 'columns': len(fields),
                'column_names': fields, 'encoding': 'UTF-8 strict; ASCII subset' if raw.isascii() else 'UTF-8 strict',
                'bom_present': raw.startswith(b'\xef\xbb\xbf'), 'malformed_records': 0,
                'parser': {'library': 'Python csv.reader', 'delimiter': ',', 'quotechar': '"',
                           'doublequote': True, 'skipinitialspace': False, 'strict': True,
                           'newline': '', 'automatic_na_inference': False},
                'record_numbering': '1-based logical CSV data records excluding header; physical lines in row_trace.csv'}
    return rows, locations, identity


def number(token):
    if token == '':
        return None
    try:
        value = Decimal(token)
    except InvalidOperation as exc:
        raise ValueError(f'Invalid numeric token: {token!r}') from exc
    if not value.is_finite():
        raise ValueError(f'Nonfinite numeric token: {token!r}')
    return value


def transform(rows, config):
    """Preserve numeric lexemes and nonblank text; encode explicit nulls only."""
    null = config['missing_token']
    result = []
    changes = {'blank_notes_to_missing': 0, 'empty_income_serialized_as_missing': 0,
               'numeric_value_changes': 0, 'numeric_lexeme_changes': 0,
               'nonblank_note_changes': 0, 'target_changes': 0, 'rows_removed': 0,
               'original_columns_removed': 0, 'metadata_columns_added': len(METADATA)}
    for index, row in enumerate(rows, 1):
        if any(token == null for token in row.values()):
            raise ValueError('Missing-value sentinel collides with source content.')
        for field in config['numeric_fields']:
            value = number(row[field])
            if value is None and field != 'income':
                raise ValueError(f'Unapproved missing numeric field: {field}')
        clean = dict(row)
        if clean['income'] == '':
            clean['income'] = null
            changes['empty_income_serialized_as_missing'] += 1
        if not clean['csrNotes'].strip():
            clean['csrNotes'] = null
            changes['blank_notes_to_missing'] += 1
        clean['source_sha256'] = config['expected_sha256']
        clean['source_record_number'] = str(index)
        clean['technical_row_id'] = config['expected_sha256'] + ':' + f'{index:06d}'
        result.append(clean)
    return result, changes


def reload_clean(path, config):
    with Path(path).open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != config['original_fields'] + METADATA:
            raise ValueError('Cleaned schema mismatch')
        rows = list(reader)
    for row in rows:
        for field in ('income', 'csrNotes'):
            if row[field] == config['missing_token']:
                row[field] = None
    return rows


def validate_roundtrip(raw_rows, path, config):
    clean = reload_clean(path, config)
    assert len(clean) == len(raw_rows)
    seen = set()
    for index, (raw, row) in enumerate(zip(raw_rows, clean), 1):
        assert row['technical_row_id'] == config['expected_sha256'] + ':' + f'{index:06d}'
        assert row['source_sha256'] == config['expected_sha256']
        assert row['source_record_number'] == str(index)
        assert row['technical_row_id'] not in seen
        seen.add(row['technical_row_id'])
        for field in config['original_fields']:
            expected = raw[field]
            if (field == 'income' and expected == '') or (field == 'csrNotes' and not expected.strip()):
                expected = None
            assert row[field] == expected, (index, field)
        for field in config['numeric_fields']:
            assert number(raw[field]) == (None if row[field] is None else number(row[field]))
    assert 'SAR' not in config['proposed_structured_predictors']
    assert not set(METADATA).intersection(config['proposed_structured_predictors'])
    return {'status': 'passed', 'rows_checked': len(clean), 'all_original_cells_checked': len(clean)*len(config['original_fields']),
            'raw_to_clean_numeric_values_and_lexemes_unchanged': True, 'SAR_unchanged': True,
            'nonblank_notes_verbatim': True, 'unique_technical_ids': len(seen),
            'explicit_nulls_roundtrip': True, 'no_record_or_original_column_removal': True}
