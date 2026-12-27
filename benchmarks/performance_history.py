"""Validate comparable performance-history points against their public evidence."""

from datetime import date
import hashlib
import math
from pathlib import Path
import re

from tool_arguments import copy_object

ROOT = Path(__file__).resolve().parents[1]


def number(value, *, positive=False):
    if type(value) not in (int, float) or value < 0 or value > 1e15 or not math.isfinite(value) or positive and value == 0:
        raise ValueError('Expected finite nonnegative number, not bool')
    return value


def label(value, limit=500):
    if type(value) is not str or not value.strip() or len(value) > limit:
        raise ValueError('Invalid label')
    return value


def evidence(source, root=ROOT):
    if type(source) is not dict or source.get('kind') not in ('json', 'table', 'rate'):
        raise ValueError('Unknown evidence kind')
    common = {'kind', 'path', 'sha256'}
    required = common | ({'pointer', 'divisor'} if source['kind'] == 'json' else
                         {'row', 'column', 'tokens'} if source['kind'] == 'rate' else {'row', 'column'})
    if set(source) != required:
        raise ValueError('Missing/unknown evidence field')
    name = source['path']
    if (type(name) is not str or Path(name).is_absolute() or '..' in Path(name).parts
            or not name.startswith(('benchmarks/', 'docs/'))):
        raise ValueError('Evidence must be a public repository document')
    path = (root/name).resolve()
    if not path.is_relative_to(root.resolve()) or path.suffix not in ('.md', '.json'):
        raise ValueError('Invalid evidence target')
    raw = path.read_bytes()
    if source['kind'] == 'json':
        pointer = source['pointer']
        if type(pointer) is not list or not pointer:
            raise ValueError('Missing JSON pointer')
        value = copy_object(raw.decode())
        for key in pointer:
            if type(value) is list and type(key) is int and 0 <= key < len(value):
                value = value[key]
            elif type(value) is dict and type(key) is str and key in value:
                value = value[key]
            else:
                raise ValueError('JSON pointer mismatch')
        result = number(value)/number(source['divisor'], positive=True)
        bounds = None
        fingerprint = hashlib.sha256(raw).hexdigest()
    else:
        row = label(source['row'])
        column = source['column']
        if type(column) is not int or column < 1:
            raise ValueError('Invalid exact table column')
        matches = [line for line in raw.decode().splitlines() if line.startswith('|')
                   and line.strip('|').split('|')[0].strip().replace('**', '') == row]
        if len(matches) != 1:
            raise ValueError('Missing/duplicate source row')
        cells = matches[0].strip('|').split('|')
        if column >= len(cells):
            raise ValueError('Missing source column')
        cell = cells[column].strip().replace('**', '')
        fingerprint = hashlib.sha256(matches[0].encode()).hexdigest()
        if source['kind'] == 'rate':
            match = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)[–-]([0-9]+(?:\.[0-9]+)?)', cell)
            if not match:
                raise ValueError('Invalid throughput range')
            low, high = map(float, match.groups())
            number(low, positive=True); number(high, positive=True)
            tokens = source['tokens']
            if type(tokens) is not int or tokens < 1 or not 0 < low <= high:
                raise ValueError('Invalid fixed workload/rate')
            bounds = [tokens/high, tokens/low]
            result = bounds[1]
        else:
            match = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?) s', cell)
            if not match:
                raise ValueError('Expected seconds, not guessed units')
            result, bounds = float(match[1]), None
    if type(source['sha256']) is not str or fingerprint != source['sha256']:
        raise ValueError('Evidence bytes changed; reconcile the chart first')
    return number(result), bounds


def validate(data, root=ROOT):
    data = copy_object(data)
    if set(data) != {'version', 'title', 'series'} or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('Unknown history schema')
    label(data['title'])
    if type(data['series']) is not list or not 1 <= len(data['series']) <= 20:
        raise ValueError('Missing/bounded history series required')
    ids = set()
    for series in data['series']:
        if type(series) is not dict or set(series) != {
                'id', 'machine', 'title', 'metric', 'definition', 'status', 'caveat', 'points', 'missing_reason'}:
            raise ValueError('Invalid series fields')
        for key in ('id', 'title', 'definition', 'caveat'):
            label(series[key])
        if series['id'] in ids:
            raise ValueError('Duplicate series identity')
        ids.add(series['id'])
        if series['machine'] not in ('M5', 'Small', 'Intel') or series['metric'] not in (
                'answer_seconds', 'first_token_seconds', 'fixed_token_seconds'):
            raise ValueError('Unknown machine/metric')
        if series['status'] not in ('applied', 'owner_selected_unqualified', 'component_only', 'unavailable'):
            raise ValueError('Unknown deployment status')
        points = series['points']
        if type(points) is not list or len(points) > 20:
            raise ValueError('Invalid bounded points')
        if not points:
            if series['status'] != 'unavailable':
                raise ValueError('Missing points cannot be a measured pass')
            label(series['missing_reason'])
            continue
        if len(points) < 2 or series['status'] == 'unavailable' or series['missing_reason'] is not None:
            raise ValueError('A history needs at least two measured points')
        labels = set()
        previous_date = None
        for point in points:
            if type(point) is not dict or set(point) != {'label', 'date', 'seconds', 'source'}:
                raise ValueError('Unknown/missing point field')
            label(point['label'], 100)
            if point['label'] in labels:
                raise ValueError('Duplicate implementation step')
            labels.add(point['label'])
            if point['date'] is not None:
                if type(point['date']) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', point['date']):
                    raise ValueError('Invalid date type')
                when = date.fromisoformat(point['date'])
                if previous_date is not None and when < previous_date:
                    raise ValueError('Implementation steps out of date order')
                previous_date = when
            measured, bounds = evidence(point['source'], root)
            if not math.isclose(number(point['seconds']), measured, rel_tol=0, abs_tol=1e-12):
                raise ValueError('Point disagrees with source')
            if point['source']['kind'] == 'rate' and series['metric'] != 'fixed_token_seconds':
                raise ValueError('Token-rate time must not masquerade as a full answer')
            point['range_seconds'] = bounds
    return data


def load(path=ROOT/'benchmarks/performance-history-v1.json'):
    return validate(copy_object(Path(path).read_text()))


def change(before, after):
    number(before); number(after)
    return None if before == 0 else 100*(before-after)/before
