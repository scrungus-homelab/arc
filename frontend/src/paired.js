export function paired(evidence) {
  const batches = evidence?.profile === 'batched-measurement' && Array.isArray(evidence.batches)
  const reports = batches
    ? evidence.batches.flatMap((b) =>
        Array.isArray(b?.evidence?.measurements)
          ? b.evidence.measurements.map((m) => ({ ...m, profile: 'GPU batch ' + b.part }))
          : [],
      )
    : Array.isArray(evidence?.measurements)
      ? evidence.measurements
      : [evidence]
  const rows = []
  function pairs(a, b, path, seed, label, depth = 0) {
    if (depth > 8 || rows.length >= 1000) return
    if (Number.isFinite(a) && Number.isFinite(b)) {
      rows.push([label, seed ?? 'Unspecified', path || 'Value', a, b, b - a])
      return
    }
    if (!a || !b || typeof a !== 'object' || typeof b !== 'object') return
    if (Array.isArray(a) && Array.isArray(b)) {
      const id = (v) => v?.seed ?? v?.config?.seed
      const keyed = new Map(b.map((v) => [id(v), v]))
      if (keyed.size !== b.length || new Set(a.map(id)).size !== a.length) return
      for (const v of a)
        if (id(v) != null && keyed.has(id(v)))
          pairs(v, keyed.get(id(v)), path, id(v), label, depth + 1)
      return
    }
    for (const k of Object.keys(a))
      if (!['config', 'seed'].includes(k) && Object.hasOwn(b, k))
        pairs(a[k], b[k], path ? path + '.' + k : k, seed, label, depth + 1)
  }
  reports.forEach((r, i) => {
    if (!r || typeof r !== 'object') return
    const label = [i + 1, r.profile ?? evidence.profile ?? 'Unspecified', r.evaluator]
      .filter(Boolean)
      .join(' · ')
    pairs(r.baseline ?? r.incumbent ?? r.before, r.candidate ?? r.after, '', r.seed, label)
  })
  return rows
}
