"""Render evidence-bound histories with isolated Matplotlib, not the app runtime."""

import argparse
from datetime import date
from pathlib import Path
import textwrap

from benchmarks.performance_history import ROOT, change, load


def seconds(point):
    bounds = point.get('range_seconds')
    return f'{bounds[0]:.3f}–{bounds[1]:.3f}' if bounds else f'{point["seconds"]:.3f}'


def percent(series):
    points = series['points']
    if not points:
        return 'Unmeasured'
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
            sources = ['benchmarks/litert-small-summary.json']
        links = []
        for path in sources:
            target = path.removeprefix('benchmarks/') if path.startswith('benchmarks/') else '../'+path
            links.append('['+Path(path).name+']('+target+')')
        lines += ['Evidence: '+', '.join(links)+'.', '']
    return '\n'.join(lines)


def draw(axis, series):
    axis.set_title(series['machine']+' · '+series['title'], fontsize=14, fontweight='bold', pad=38)
    axis.text(.5, 1.035, textwrap.fill(series['definition'], 53), transform=axis.transAxes,
              ha='center', va='bottom', fontsize=10, color='#4b5563')
    points = series['points']
    if not points:
        axis.set_axis_off()
        axis.text(.5, .52, 'No qualified history yet', transform=axis.transAxes,
                  ha='center', va='center', fontsize=17, color='#52525b')
        axis.text(.5, .27, textwrap.fill(series['missing_reason'], 43), transform=axis.transAxes,
                  ha='center', va='center', fontsize=11, color='#52525b')
        return
    values = [point['seconds'] for point in points]
    color = '#b44532' if values[-1] > values[0] else '#147d64'
    xs = list(range(len(points)))
    if all(point.get('range_seconds') for point in points):
        lower = [point['range_seconds'][0] for point in points]
        axis.fill_between(xs, lower, values, color=color, alpha=.2)
        axis.plot(xs, lower, color=color, linewidth=1)
    axis.plot(xs, values, color=color, linewidth=2.8, marker='o', markersize=7)
    for x, point in zip(xs, points):
        axis.annotate(seconds(point)+' s', (x, point['seconds']), xytext=(0, 12),
                      textcoords='offset points', ha='center', fontsize=12, fontweight='bold')
    ticks = []
    for point in points:
        text = textwrap.fill(point['label'], 22)
        if point['date']:
            text += '\n'+date.fromisoformat(point['date']).strftime('%d %b %Y')
        ticks.append(text)
    axis.set_xticks(xs, ticks, fontsize=10)
    axis.set_xlim(-.35, len(points)-.65)
    axis.set_ylim(0, max(values)*1.48 if max(values) else 1)
    axis.set_ylabel({'answer_seconds': 'Seconds per answer / checked task',
                     'first_token_seconds': 'Seconds until first token',
                     'fixed_token_seconds': 'Seconds for 32 generated tokens'}[series['metric']], fontsize=10)
    axis.set_xlabel('Implementation step · '+percent(series), fontsize=10, labelpad=9, color=color)
    axis.grid(axis='y', alpha=.2)
    axis.spines[['top', 'right']].set_visible(False)


def normalize_svg(path):
    """Keep newline token separators while dropping generated trailing whitespace."""
    path = Path(path)
    path.write_text('\n'.join(line.rstrip() for line in path.read_text().splitlines())+'\n')


def render(data, output, preview=None):
    if not 1 <= len(data['series']) <= 6:
        raise ValueError('This figure needs one to six panels; never silently omit series')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'svg.fonttype': 'none', 'svg.hashsalt': 'gemma-history-v1',
                         'font.family': 'DejaVu Sans', 'font.size': 11})
    fig, axes = plt.subplots(2, 3, figsize=(18, 10.5), layout='constrained')
    for axis, series in zip(axes.flat, data['series']):
        draw(axis, series)
    for axis in list(axes.flat)[len(data['series']):]:
        axis.set_axis_off()
    fig.suptitle(data['title']+'\nSame workload before and after each change', fontsize=21)
    fig.get_layout_engine().set(hspace=.14, wspace=.06)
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
    if len(data['series']) > 6:
        raise ValueError('This figure has six panels; expand the layout before adding more')
    render(data, args.output, args.preview)
    args.table.write_text('# Performance history data\n\n'+table(data))
    print('Rendered', len(data['series']), 'histories; absent measurements remain unqualified.')
