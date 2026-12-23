import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from 'wise-ui/components/ui/select'

export default function ScopeFilter({ value, onChange, scopeIds, scopeNames }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger aria-label="Scope" className="w-full sm:w-52">
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper">
        <SelectItem value="all">All Scopes</SelectItem>
        {scopeIds.map((id) => (
          <SelectItem key={id} value={id}>{scopeNames[id] || id}</SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
