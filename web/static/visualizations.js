/* Draw validated chart and diagram data locally. */
(() => {
  const ink = '#202845';
  const blue = '#5045a6';
  const grid = '#d7d9e8';
  const width = 900;

  function write(ctx, value, x, y, {size = 18, max = 210, align = 'center', bold = false} = {}) {
    ctx.fillStyle = ink;
    ctx.font = `${bold ? 700 : 500} ${size}px ${ctx.diagramFont || 'system-ui'}, sans-serif`;
    ctx.textAlign = align;
    ctx.textBaseline = 'middle';
    const words = String(value).split(/\s+/);
    const lines = [];
    let line = '';
    for (const word of words) {
      const next = line ? `${line} ${word}` : word;
      if (line && ctx.measureText(next).width > max) {
        lines.push(line);
        line = word;
      } else {
        line = next;
      }
    }
    lines.push(line);
    lines.forEach((text, i) => ctx.fillText(text, x, y + (i - (lines.length - 1) / 2) * size * 1.16, max));
  }

  function sketchOutline(ctx, points) {
    ctx.beginPath();
    points.forEach(([x, y], i) => {
      const px = x + 1.4 * Math.sin(i * 2.3);
      const py = y + 1.4 * Math.cos(i * 1.9);
      if (i) ctx.lineTo(px, py);
      else ctx.moveTo(px, py);
    });
    ctx.closePath();
    ctx.stroke();
  }

  function flow(ctx, spec) {
    const boxes = spec.rows.flatMap((row, level) => row.map((label, index) => {
      const span = (width - 72) / row.length;
      return {label, x: 36 + (index + 0.5) * span, y: 58 + 138 * level,
        w: Math.min(span - 18, 290), h: 78};
    }));
    ctx.strokeStyle = '#777c99';
    ctx.fillStyle = '#777c99';
    ctx.lineWidth = 2;
    for (const [from, to] of spec.edges) {
      const a = boxes[from], b = boxes[to];
      const sameRow = a.y === b.y;
      const direction = sameRow ? Math.sign(b.x - a.x) : Math.sign(b.y - a.y);
      const x1 = sameRow ? a.x + direction * a.w / 2 : a.x;
      const x2 = sameRow ? b.x - direction * b.w / 2 : b.x;
      const y1 = sameRow ? a.y + a.h / 2 : a.y + (direction > 0 ? a.h : 0);
      const y2 = sameRow ? b.y + b.h / 2 : b.y + (direction < 0 ? b.h : 0);
      const middle = (y1 + y2) / 2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      if (!sameRow) ctx.bezierCurveTo(x1, middle, x2, middle, x2, y2);
      else ctx.lineTo(x2, y2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(x2, y2);
      if (sameRow) {
        ctx.lineTo(x2 - direction * 11, y2 - 5);
        ctx.lineTo(x2 - direction * 11, y2 + 5);
      } else {
        ctx.lineTo(x2 - 5, y2 - direction * 11);
        ctx.lineTo(x2 + 5, y2 - direction * 11);
      }
      ctx.fill();
    }
    for (const {label, x, y, w, h} of boxes) {
      ctx.fillStyle = '#ece9ff';
      ctx.strokeStyle = blue;
      ctx.beginPath();
      ctx.roundRect(x - w / 2, y, w, h, 12);
      ctx.fill();
      ctx.save();
      ctx.globalAlpha = 0.32;
      ctx.translate(2, 1);
      ctx.stroke();
      ctx.restore();
      ctx.stroke();
      write(ctx, label, x, y + h / 2, {max: w - 24, bold: true});
    }
  }

  function venn(ctx, spec) {
    const three = spec.sets.length === 3;
    const centers = three ? [[360, 193], [540, 193], [450, 330]] : [[341, 230], [559, 230]];
    const colors = ['#715cea', '#159c9b', '#e8874a'];
    centers.forEach(([x, y], i) => {
      ctx.beginPath();
      ctx.arc(x, y, 155, 0, Math.PI * 2);
      ctx.fillStyle = colors[i] + '38';
      ctx.strokeStyle = colors[i];
      ctx.lineWidth = 3;
      ctx.fill();
      ctx.stroke();
      ctx.save();
      ctx.globalAlpha = 0.3;
      ctx.lineWidth = 1.2;
      const outline = Array.from({length: 72}, (_, step) => {
        const angle = step / 72 * Math.PI * 2;
        return [x + 157 * Math.cos(angle), y + 157 * Math.sin(angle)];
      });
      sketchOutline(ctx, outline);
      ctx.restore();
      const labels = three ? [[270, 32], [630, 32], [450, 504]] : [[250, 48], [650, 48]];
      write(ctx, spec.sets[i], ...labels[i], {bold: true, max: 180});
    });
    const regions = three
      ? {1:[302,148], 2:[598,148], 3:[450,129], 4:[450,400],
         5:[357,294], 6:[543,294], 7:[450,232]}
      : {1:[297,230], 2:[603,230], 3:[450,230]};
    for (const [region, label] of Object.entries(spec.regions)) {
      if (regions[region]) write(ctx, label, ...regions[region], {max: 86, size: 15});
    }
  }

  function chart(ctx, spec) {
    const {points, kind} = spec;
    const x0 = 112, x1 = 860, y0 = 312, y1 = 36;
    const values = points.map(point => point.y);
    let lo = Math.min(...values), hi = Math.max(...values);
    if (kind === 'bar') { lo = Math.min(0, lo); hi = Math.max(0, hi); }
    if (lo === hi) { lo -= 1; hi += 1; }
    const y = number => y0 - (number - lo) / (hi - lo) * (y0 - y1);
    const numeric = kind === 'scatter' || (kind === 'line' && points.every(point => typeof point.x === 'number'));
    const lowX = numeric ? Math.min(...points.map(point => point.x)) : 0;
    const highX = numeric ? Math.max(...points.map(point => point.x)) : points.length;
    const x = (point, i) => numeric
      ? x0 + 14 + (highX === lowX ? 0.5 : (point.x - lowX) / (highX - lowX)) * (x1 - x0 - 28)
      : x0 + (i + 0.5) * (x1 - x0) / points.length;
    const format = number => Number(number.toPrecision(5)).toString();
    for (let i = 0; i <= 4; i++) {
      const value = lo + i * (hi - lo) / 4;
      ctx.fillStyle = grid;
      ctx.fillRect(x0, y(value), x1 - x0, 1);
      write(ctx, format(value), x0 - 9, y(value), {size: 14, align: 'right', max: 85});
      if (numeric) {
        write(ctx, format(lowX + i * (highX - lowX) / 4), x0 + 14 + i * (x1 - x0 - 28) / 4,
          y0 + 20, {size: 14, max: 110});
      }
    }
    if (kind === 'line') {
      ctx.beginPath();
      const ordered = numeric ? [...points].sort((a, b) => a.x - b.x) : points;
      ordered.forEach((point, i) => {
        if (i) ctx.lineTo(x(point, i), y(point.y));
        else ctx.moveTo(x(point, i), y(point.y));
      });
      ctx.strokeStyle = blue;
      ctx.lineWidth = 3;
      ctx.stroke();
    }
    points.forEach((point, i) => {
      const px = x(point, i), py = y(point.y);
      ctx.fillStyle = blue;
      if (kind === 'bar') {
        const bar = Math.min(72, 0.65 * (x1 - x0) / points.length);
        ctx.fillRect(px - bar / 2, Math.min(py, y(0)), bar, Math.abs(py - y(0)));
        write(ctx, point.y, px, py + (point.y < 0 ? 13 : -13), {size: 14, max: bar + 6});
      } else {
        ctx.beginPath();
        ctx.arc(px, py, 5, 0, Math.PI * 2);
        ctx.fill();
      }
      if (!numeric) write(ctx, point.x, px, y0 + 27, {size: 14, max: (x1 - x0) / points.length - 7});
    });
    write(ctx, spec.x_label, (x0 + x1) / 2, 394, {bold: true, max: 700});
    ctx.save();
    ctx.translate(23, (y0 + y1) / 2);
    ctx.rotate(-Math.PI / 2);
    write(ctx, spec.y_label, 0, 0, {bold: true, max: 255});
    ctx.restore();
  }

  window.addGemmaVisualization = function (body, spec, options={}) {
    if (['bar','line'].includes(spec.kind) && window.GemmaChartViews)
      return window.GemmaChartViews.mount(body,spec,render,options);
    return render(body,spec);
  };
  function render(body, spec) {
    const figure = document.createElement('figure');
    figure.className = 'message-visualization';
    const caption = document.createElement('figcaption');
    caption.textContent = spec.title;
    const canvas = document.createElement('canvas');
    const height = spec.kind === 'flow' ? spec.rows.length * 138 + 20 : spec.kind === 'venn' ? 530 : 420;
    canvas.width = width * 2;
    canvas.height = height * 2;
    canvas.style.aspectRatio = `${width} / ${height}`;
    canvas.setAttribute('role', 'img');
    let details;
    if (spec.kind === 'flow') {
      const labels = spec.rows.flat();
      details = spec.edges.map(([a, b]) => `${labels[a]} to ${labels[b]}`);
    } else if (spec.kind === 'venn') {
      details = Object.entries(spec.regions).map(([region, label]) => {
        const sets = spec.sets.filter((_, i) => Number(region) & (1 << i));
        return `${sets.join(' and ')}${sets.length === 1 ? ' only' : ''}: ${label}`;
      });
    } else {
      details = [`${spec.x_label} vs ${spec.y_label}`, ...spec.points.map(point => `${point.x}: ${point.y}`)];
    }
    canvas.setAttribute('aria-label', `${spec.title}. ${details.join('; ')}`);
    const ctx = canvas.getContext('2d');
    ctx.scale(2, 2);
    if (spec.kind === 'flow' || spec.kind === 'venn') ctx.diagramFont = '"Chalkboard SE", system-ui';
    ctx.fillStyle = '#fbfaff';
    ctx.fillRect(0, 0, width, height);
    if (spec.kind === 'flow') flow(ctx, spec);
    else if (spec.kind === 'venn') venn(ctx, spec);
    else chart(ctx, spec);
    figure.append(caption, canvas);
    body.append(figure);
  };
})();
