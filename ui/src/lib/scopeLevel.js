const WARNING_PCT = 75

export function scopeLevel(scope) {
  if (scope?.State !== 'Active') return 'inactive'
  return (scope.statistics?.PercentageInUse ?? 0) >= WARNING_PCT ? 'warning' : 'normal'
}
