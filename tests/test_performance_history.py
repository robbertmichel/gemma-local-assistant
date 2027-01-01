"""Source-bound units, malformed history, honest gaps and regression arithmetic."""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from benchmarks.performance_history import validate, evidence, change, number
from benchmarks.render_performance_history import draw, percent, render, normalize_svg, steps, STYLES


def fixture(root):
    path = root/'benchmarks/sample.json'
    path.parent.mkdir(parents=True)
    path.write_text('{"ms":[2000,1000]}')
    source = dict(kind='json', path='benchmarks/sample.json',
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(), divisor=1000)
    points = [dict(label=label, date='2026-12-27', seconds=seconds,
                   source=dict(source, pointer=['ms', index]))
              for index, (label, seconds) in enumerate([('Reference', 2.0), ('Improvement', 1.0)])]
    return dict(version=1, title='Fixture', series=[dict(id='case', machine='M5', title='Test',
        metric='answer_seconds', definition='Fixed test', status='applied', caveat='Synthetic fixture.',
        points=points, missing_reason=None)])


class PerformanceHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.data = fixture(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_seconds_conversion_and_nonmutation(self):
        before = copy.deepcopy(self.data)
        result = validate(self.data, self.root)
        self.assertEqual([p['seconds'] for p in result['series'][0]['points']], [2, 1])
        result['series'][0]['points'][0]['label'] = 'edited'
        self.assertEqual(self.data, before)

    def test_exact_numeric_types_and_boundaries(self):
        for value in (True, False, -1, float('inf'), float('nan'), '1', 10**400):
            with self.assertRaises(ValueError):
                number(value)
        self.assertEqual(number(0), 0)
        self.assertIsNone(change(0, 1))
        self.assertEqual(change(2, 1), 50)
        self.assertEqual(change(2, 3), -50)

    def test_missing_unknown_and_wrong_values_rejected(self):
        changes = [('version', True), ('extra', 1), ('series', []), ('title', None)]
        for key, value in changes:
            data = copy.deepcopy(self.data); data[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(data, self.root)
        data = copy.deepcopy(self.data)
        del data['series'][0]['points'][0]['source']
        with self.assertRaises(ValueError):
            validate(data, self.root)

    def test_wrong_measurement_and_changed_source_block_rendering(self):
        data = copy.deepcopy(self.data)
        data['series'][0]['points'][0]['seconds'] = 1.99
        with self.assertRaises(ValueError):
            validate(data, self.root)
        (self.root/'benchmarks/sample.json').write_text('{"ms":[2000,999]}')
        with self.assertRaises(ValueError):
            validate(self.data, self.root)

    def test_duplicate_ids_steps_and_date_order(self):
        data = copy.deepcopy(self.data); data['series'].append(copy.deepcopy(data['series'][0]))
        with self.assertRaises(ValueError):
            validate(data, self.root)
        for mutation in ('duplicate', 'reverse-date', 'bad-date'):
            data = copy.deepcopy(self.data); points = data['series'][0]['points']
            if mutation == 'duplicate': points[1]['label'] = points[0]['label']
            elif mutation == 'reverse-date': points[1]['date'] = '2026-12-26'
            else: points[0]['date'] = '20261227'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate(data, self.root)

    def test_unavailable_is_a_gap_not_zero(self):
        data = copy.deepcopy(self.data)
        series = data['series'][0]
        series.update(machine='Small', points=[], status='unavailable', missing_reason='Guarded baseline.')
        result = validate(data, self.root)['series'][0]
        self.assertEqual(percent(result), 'No qualified pair')
        axis = Mock(); draw(axis, result)
        axis.plot.assert_not_called()
        axis.set_axis_off.assert_not_called()
        series['status'] = 'applied'
        with self.assertRaises(ValueError):
            validate(data, self.root)

    def test_rate_range_is_not_a_full_answer(self):
        path = self.root/'docs/build.md'; path.parent.mkdir()
        line = '| Build | 8–16 |'
        path.write_text(line+'\n')
        source = dict(kind='rate', path='docs/build.md', row='Build', column=1, tokens=32,
                      sha256=hashlib.sha256(line.encode()).hexdigest())
        value, bounds = evidence(source, self.root)
        self.assertEqual(value, 4)
        self.assertEqual(bounds, [2, 4])
        data = copy.deepcopy(self.data)
        for point in data['series'][0]['points']:
            point.update(seconds=4, source=source)
        with self.assertRaises(ValueError):
            validate(data, self.root)
        data['series'][0].update(machine='Intel', metric='fixed_token_seconds', status='component_only')
        self.assertEqual(validate(data, self.root)['series'][0]['points'][0]['range_seconds'], [2, 4])
        path.write_text(line+'\n'+line+'\n')
        with self.assertRaises(ValueError):
            evidence(source, self.root)

    def test_evidence_unknown_fields_paths_and_boolean_indices(self):
        source = self.data['series'][0]['points'][0]['source']
        for key, value in (('extra', 1), ('path', '../private.json'), ('path', '/etc/test.json'),
                           ('divisor', False), ('pointer', ['ms', True]), ('pointer', ['ms', -1])):
            changed = dict(source, **{key: value})
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                evidence(changed, self.root)

    def test_duplicate_json_source_keys_rejected(self):
        path = self.root/'benchmarks/sample.json'
        path.write_text('{"ms":[2000,1000],"ms":[2000,1000]}')
        source = dict(self.data['series'][0]['points'][0]['source'],
                      sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        with self.assertRaises(ValueError):
            evidence(source, self.root)

    def test_regression_visible_and_no_silent_panel_drop(self):
        series = validate(self.data, self.root)['series'][0]
        series['points'][1]['seconds'] = 3
        self.assertEqual(percent(series), '50.0% longer')
        with self.assertRaises(ValueError):
            render({'series': [series]*10}, None)

    def test_production_data_loads_and_has_all_three_machines(self):
        from benchmarks.performance_history import load
        data = load()
        self.assertEqual({s['machine'] for s in data['series']}, {'M5', 'Small', 'Intel'})
        missing = next(s for s in data['series'] if s['machine'] == 'Small')
        self.assertEqual(missing['points'], [])
        regression = next(s for s in data['series'] if s['metric'] == 'first_token_seconds')
        self.assertIn('longer', percent(regression))

    def test_svg_normalization_keeps_path_token_separators(self):
        import xml.etree.ElementTree as ET
        path = self.root/'preview.svg'
        original = '<svg><path d="M 0 0  \nL 1 2"/> \n</svg> \n'
        path.write_text(original)
        tokens = ET.fromstring(original).find('path').attrib['d'].split()
        normalize_svg(path)
        self.assertEqual(ET.parse(path).find('path').attrib['d'].split(), tokens)
        self.assertTrue(all(line == line.rstrip() for line in path.read_text().splitlines()))

    def test_unified_steps_share_real_points_and_keep_undated_last(self):
        data = validate(self.data, self.root)
        original = copy.deepcopy(data)
        extra = copy.deepcopy(data['series'][0])
        extra['points'][0].update(label='Undated build', date=None)
        data['series'].append(extra)
        self.assertEqual(steps(data), [('Reference', '2026-12-27'),
            ('Improvement', '2026-12-27'), ('Undated build', None)])
        self.assertEqual(data['series'][0], original['series'][0])

    def test_unified_segments_do_not_join_unrelated_workloads(self):
        series = validate(self.data, self.root)['series'][0]
        axis = Mock()
        positions = {('Reference', '2026-12-27'): 2, ('Improvement', '2026-12-27'): 5}
        draw(axis, series, positions)
        self.assertEqual(axis.plot.call_args.args, ([2, 5], [2, 1]))
        self.assertEqual(STYLES['m5-short'][1], STYLES['m5-gemma-code'][1])
        self.assertEqual(STYLES['m5-short'][1], STYLES['m5-first-token'][1])
        self.assertEqual(len({STYLES[key][1] for key in
            ('m5-short', 'm5-dory-repair', 'intel-build')}), 3)
        self.assertEqual(STYLES['m5-dory-repair'][1], STYLES['intel-dory-repair'][1])

    def test_source_worker_joins_only_same_workload_and_keeps_model_colours(self):
        from benchmarks.performance_history import load
        data=load();series=next(s for s in data['series'] if s['id']=='m5-source-worker')
        axis=Mock();draw(axis,series)
        self.assertEqual(len(axis.plot.call_args_list),2)
        self.assertEqual(axis.plot.call_args_list[0].args[0],[0,1])
        self.assertEqual(axis.plot.call_args_list[1].args[0],[1,2])
        self.assertEqual(axis.plot.call_args_list[0].kwargs['color'],'#0072b2')
        self.assertEqual(axis.plot.call_args_list[1].kwargs['color'],'#8b5cf6')
        self.assertEqual(axis.scatter.call_args.kwargs['c'],['#0072b2','#0072b2','#8b5cf6'])
        self.assertEqual(series['status'],'component_only')
        bad=copy.deepcopy(series);bad['points'][2]['label']='Another model'
        with self.assertRaises(ValueError):draw(Mock(),bad)
