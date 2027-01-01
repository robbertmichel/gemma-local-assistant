"""Render evidence-bound histories with isolated Matplotlib, not the app runtime."""

import argparse
from datetime import date
from pathlib import Path
import textwrap

from benchmarks.performance_history import ROOT, change, load

STYLES = {
    'm5-qwen-thinking': ('Qwen4 · M5 coding, thinking off → on trial', '#8b5cf6', '--'),
    'm5-short': ('Gemma 4 12B · M5 short replies', '#0072b2', '-'),
    'm5-gemma-code': ('Gemma 4 12B · M5 coding, Native → LiteRT', '#0072b2', '-.'),
    'm5-dory-repair': ('Dory 4B · M5 repairs, version 1 → 2', '#d55e00', '-'),
    'intel-build': ('Gemma 4 E2B · Intel, 32-token estimate', '#009e73', '--'),
    'm5-first-token': ('Gemma 4 12B · M5 first token (regression)', '#0072b2', ':'),
    'intel-dory-repair': ('Dory 4B · Intel repairs, version 1 → 2', '#d55e00', '--'),
}


def steps(data):
    """Share actual steps, never manufacture intermediate or combined timings."""
    keys = list(dict.fromkeys((p['label'], p['date'])
                for series in data['series'] for p in series['points']))
    return sorted(keys, key=lambda key: (key[1] is None, key[1] or ''))


def seconds(point):
    bounds = point.get('range_seconds')
    return f'{bounds[0]:.3f}–{bounds[1]:.3f}' if bounds else f'{point["seconds"]:.3f}'


def percent(series):
    points = series['points']
    if not points:
        return 'No qualified pair'
    first, last = points[0], points[-1]
    if first['seconds'] == 0:
        return 'No percentage: zero baseline'
    if first.get('range_seconds') and last.get('range_seconds'):
        old, new = first['range_seconds'], last['range_seconds']
        low, high = change(old[0], new[1]), change(old[1], new[0])
        return f'{low:.1f}–{high:.1f}% less time' if low >= 0 else f'{low:+.1f} to {high:+.1f}% time saved'
    value = change(first['seconds'], last['seconds'])
    return f'{abs(value):.1f}% '+('less time' if value >= 0 else 'longer')


def table(data):
    lines = ['| Computer / fixed workload | Baseline (s) | After step (s) | Change |',
             '| --- | ---: | ---: | --- |']
    for series in data['series']:
        points = series['points']
        lines.append('| '+series['machine']+' / '+series['title']+' | '+
            (seconds(points[0]) if points else '—')+' | '+
            (seconds(points[-1]) if points else '—')+' | '+percent(series)+' |')
    lines += ['', 'Each row is its own workload, not a cumulative speedup. Intel is a derived '
              '32-token component time; first-token wait is a separate component. Small has no '
              'qualified pair. Lower and upper range bounds are not confidence intervals.', '']
    for series in data['series']:
        lines += ['**'+series['machine']+' / '+series['title']+'** — '+series['definition']+'. '+series['caveat']]
        sources = list(dict.fromkeys(point['source']['path'] for point in series['points']))
        if not sources:
            sources = ['benchmarks/dory2-intel-summary.json' if series['id']=='intel-dory-repair'
                       else 'benchmarks/litert-small-summary.json']
        links = []
        for path in sources:
            target = path.removeprefix('benchmarks/') if path.startswith('benchmarks/') else '../'+path
            links.append('['+Path(path).name+']('+target+')')
        lines += ['Evidence: '+', '.join(links)+'.', '']
    return '\n'.join(lines)



def draw_source_worker(axis, series, xs):
    points=series['points']
    expected=['Native 16K source control','LiteRT 16K source control','Qwen 16K source worker']
    if [p['label'] for p in points]!=expected:
        raise ValueError('Source-worker steps changed; review model colours')
    colours=['#0072b2','#0072b2','#8b5cf6']
    names=['Gemma 12B · M5 source, Native → LiteRT','Qwen4 · M5 source, LiteRT → selected worker trial']
    for i,name in enumerate(names,1):
        section=dict(series,points=points[i-1:i+1])
        axis.plot(xs[i-1:i+1],[p['seconds'] for p in points[i-1:i+1]],
            color=colours[i],linestyle='-',linewidth=2.8,label=name+' · '+percent(section))
    axis.scatter(xs,[p['seconds'] for p in points],c=colours,s=49,zorder=3)
    for x,point,colour in zip(xs,points,colours):
        axis.annotate(seconds(point)+' s',(x,point['seconds']),xytext=(0,12),
            textcoords='offset points',ha='center',fontsize=11,color=colour)


def draw(axis, series, positions=None):
    points = series['points']
    if not points:
        return
    values = [point['seconds'] for point in points]
    name, color, style = STYLES.get(series['id'],
        (series['machine']+' · '+series['title'], '#666666', '-'))
    xs = (list(range(len(points))) if positions is None else
          [positions[(point['label'], point['date'])] for point in points])
    if series['id']=='m5-source-worker':
        draw_source_worker(axis,series,xs)
        return
    if all(point.get('range_seconds') for point in points):
        lower = [point['range_seconds'][0] for point in points]
        axis.fill_between(xs, lower, values, color=color, alpha=.2)
        axis.plot(xs, lower, color=color, linewidth=1)
    axis.plot(xs, values, color=color, linestyle=style, linewidth=2.8,
              marker='o', markersize=7, label=name+' · '+percent(series))
    # Component labels near zero otherwise overlap the short-answer labels.
    if series['metric'] == 'answer_seconds':
        for x, point in zip(xs, points):
            axis.annotate(seconds(point)+' s', (x, point['seconds']), xytext=(0, 12),
                          textcoords='offset points', ha='center', fontsize=11, color=color)


def normalize_svg(path):
    """Keep newline token separators while dropping generated trailing whitespace."""
    path = Path(path)
    path.write_text('\n'.join(line.rstrip() for line in path.read_text().splitlines())+'\n')


def render(data, output, preview=None):
    if not 1 <= len(data['series']) <= 9:
        raise ValueError('This figure needs one to nine histories; never silently omit series')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': 'gemma-history-unified-v1',
                         'font.family': 'DejaVu Sans', 'font.size': 11})
    fig, axis = plt.subplots(figsize=(18, 10.5))
    keys = steps(data)
    positions = {key: index for index, key in enumerate(keys)}
    for series in data['series']:
        draw(axis, series, positions)
    labels = [textwrap.fill(name, 19)+'\n'+
              (date.fromisoformat(when).strftime('%d %b %Y') if when else 'Date not recorded')
              for name, when in keys]
    axis.set_xticks(range(len(keys)), labels, fontsize=9)
    axis.set_xlim(-.4, max(len(keys)-.6, .4))
    values = [point['seconds'] for series in data['series'] for point in series['points']]
    axis.set_ylim(0, max(values, default=1)*1.2)
    axis.set_ylabel('Seconds per answer / checked task', fontsize=12)
    axis.set_xlabel('Measured implementation steps · undated Intel comparison shown last', labelpad=12)
    axis.grid(axis='y', alpha=.2)
    axis.spines[['top', 'right']].set_visible(False)
    if values:
        axis.legend(loc='upper center', bbox_to_anchor=(.5, -.28), ncol=2,
                    fontsize=9, frameon=False)
    fig.suptitle(data['title'], fontsize=22, y=.96)
    axis.set_title('Colour identifies the model family; each segment keeps its own fixed workload',
                   fontsize=11, color='#4b5563', pad=20)
    missing = [series['machine']+' · '+series['title']+': no qualified pair'
               for series in data['series'] if not series['points']]
    note = 'Same-task comparisons only; no cumulative speedup inferred. '
    note += 'Dashed green = 32-token estimate; dotted blue = first-token wait.\n'
    note += '; '.join(missing)
    fig.text(.5, .025, note, ha='center', va='bottom', fontsize=10, color='#4b5563')
    fig.subplots_adjust(left=.07, right=.97, top=.86, bottom=.35)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, metadata={'Date': None, 'Creator': 'Gemma benchmark history'})
    if output.suffix.lower() == '.svg':
        normalize_svg(output)
    if preview:
        fig.savefig(preview, dpi=100)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT/'benchmarks/performance-history-v1.json')
    parser.add_argument('--output', type=Path, default=ROOT/'docs/images/performance-history.svg')
    parser.add_argument('--table', type=Path, default=ROOT/'benchmarks/performance-history-table.md')
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args()
    data = load(args.data)
    render(data, args.output, args.preview)
    args.table.write_text('# Performance history data\n\n'+table(data))
    print('Rendered', len(data['series']), 'histories; absent measurements remain unqualified.')
