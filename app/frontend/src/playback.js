// Use only timestamps supplied by requestAnimationFrame. A callback can carry
// an earlier timestamp than performance.now() at the time it was scheduled.
export function advance(position, previous, now, speed, count) {
  const elapsed = previous == null ? 0 : Math.max(0, Math.min(100, now - previous))
  return Math.max(0, Math.min(count, position + elapsed * speed / 3400))
}

export function currentLeg(position, count) {
  if (count < 1) return null
  const value = Number.isFinite(position) ? Math.max(0, Math.min(count, position)) : 0
  const index = Math.min(count - 1, Math.floor(value))
  return {index, fraction: Math.min(1, (value - index) * 1.24)}
}
