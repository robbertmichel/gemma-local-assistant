"""Validate stored job receipts before exposing a proposal to a caller."""

import math

FLAGS = {'cleanup_confirmed', 'original_state_restored', 'validation_required',
         'private_settings_preserved'}
FIELDS = FLAGS | {'job_id', 'status', 'elapsed_seconds', 'original_backend', 'load_seconds',
    'model', 'backend', 'proposal', 'generation_seconds', 'input_tokens', 'context',
    'metal_budget_bytes', 'thinking', 'code_applied', 'tests_executed', 'resources', 'error_type', 'trust'}
METRICS = {'peak_tree_rss_bytes', 'peak_tree_charged_bytes', 'sampled_tree_cpu_seconds',
           'host_swap_before', 'host_swap_peak', 'host_swap_after'}


def receipt(row, identifier):
    if type(row) is not dict or set(row)-FIELDS or row.get('job_id') != identifier:
        raise ValueError('Invalid job receipt identity/fields')
    if row.get('status') not in ('failed', 'cancelled', 'unverified_proposal'):
        raise ValueError('Invalid final job status')
    if not FLAGS <= row.keys() or any(type(row[key]) is not bool for key in FLAGS) \
            or row['validation_required'] is not True:
        raise ValueError('Invalid job receipt flags')
    for key, limit in (('model', 200), ('error_type', 100), ('trust', 1000)):
        if key in row and (type(row[key]) is not str or not row[key].strip() or len(row[key]) > limit):
            raise ValueError('Invalid receipt text field')
    if row.get('original_backend') not in (None, 'llama', 'litert'):
        raise ValueError('Unknown restored backend')
    for key in ('thinking', 'code_applied', 'tests_executed'):
        if key in row and type(row[key]) is not bool:
            raise ValueError('Invalid proposal action flag')
    for key in ('elapsed_seconds', 'load_seconds', 'generation_seconds', 'input_tokens',
                'context', 'metal_budget_bytes'):
        if key in row and (type(row[key]) not in (int, float) or not 0 <= row[key] <= 2**63 or not math.isfinite(row[key])):
            raise ValueError('Invalid job metric')
    if 'elapsed_seconds' not in row:
        raise ValueError('Missing job elapsed time')
    resources = row.get('resources', {})
    if type(resources) is not dict or set(resources)-(METRICS | {'guard_stop_reason'}):
        raise ValueError('Invalid resource receipt fields')
    for key in METRICS & resources.keys():
        value = resources[key]
        if type(value) not in (int, float) or not 0 <= value <= 2**63 or not math.isfinite(value):
            raise ValueError('Invalid resource receipt value')
    if resources.get('guard_stop_reason') is not None and type(resources['guard_stop_reason']) is not str:
        raise ValueError('Invalid resource guard reason')
    if row['status'] != 'unverified_proposal':
        if 'proposal' in row:
            raise ValueError('Failed/cancelled proposal must be withheld')
        return row
    from programmer_config import pinned
    required = {'proposal', 'model', 'backend', 'thinking', 'code_applied', 'tests_executed',
                'load_seconds', 'generation_seconds', 'input_tokens', 'context', 'metal_budget_bytes', 'trust'}
    if (not required <= row.keys() or not all(row[key] for key in FLAGS) or 'error_type' in row
            or any(row[key] is not False for key in ('thinking', 'code_applied', 'tests_executed'))
            or row['backend'] != 'splash' or row['model'] != pinned()['weights']['repository']+':UD-Q4_K_M'
            or type(row['context']) is not int or row['context'] != 16384
            or type(row['metal_budget_bytes']) is not int or row['metal_budget_bytes'] != 9*1024**3
            or type(row['input_tokens']) is not int or row['input_tokens'] < 1
            or type(row['proposal']) is not str or not row['proposal'].strip()
            or len(row['proposal'].encode()) > 32000 or not METRICS | {'guard_stop_reason'} <= resources.keys()
            or resources.get('guard_stop_reason') is not None
            or resources['host_swap_peak'] < resources['host_swap_before']
            or max(resources['host_swap_peak'], resources['host_swap_after'])-resources['host_swap_before'] > 256*1024**2):
        raise ValueError('Unverified proposal lacks a complete valid execution receipt')
    return row
