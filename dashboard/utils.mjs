export function formatSigned(value, decimals = 2) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  const n = Object.is(value, -0) ? 0 : value;
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n).toFixed(decimals)}`;
}
export function clampIndex(index, length) {
  if (!Number.isFinite(index) || !Number.isFinite(length) || length <= 0) return 0;
  return Math.max(0, Math.min(Math.floor(length) - 1, Math.floor(index)));
}
export function computeDomain(values, padRatio = .12) {
  const finite = values.filter(v => typeof v === 'number' && Number.isFinite(v));
  if (!finite.length) return [0, 1];
  const min = Math.min(...finite), max = Math.max(...finite);
  const span = max - min || Math.max(Math.abs(min) * .02, 1);
  const pad = span * Math.max(0, Number.isFinite(padRatio) ? padRatio : .12);
  return min === max ? [min - span / 2 - pad, max + span / 2 + pad] : [min - pad, max + pad];
}
export function makeLinePath(values, width, height, domain = computeDomain(values)) {
  if (!values.length || !(width > 0) || !(height > 0)) return '';
  const [min, max] = domain;
  if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return '';
  let path = '', open = false;
  values.forEach((v, i) => {
    if (typeof v !== 'number' || !Number.isFinite(v)) { open = false; return; }
    const x = values.length > 1 ? i / (values.length - 1) * width : 0;
    const y = height - (v - min) / (max - min) * height;
    path += `${open ? 'L' : 'M'}${x.toFixed(3)},${y.toFixed(3)}`;
    open = true;
  });
  return path;
}
export function replayMetrics(frame) {
  return {pnl: frame.pnl, inventory: frame.pos, fills: frame.fillCount, filledLots: frame.filledLots,
          fees: frame.feesTicks, buyExposure: frame.buyExposure, sellExposure: frame.sellExposure};
}
