import { cn } from 'cn'

// The app's icon: a Lucide component on an accent tile, or an image (its URL)
// shown as is. Decorative, so always put the app name next to it.
export default function BrandMark({ icon: Icon, className, iconClassName }) {
  if (!Icon) return null
  if (typeof Icon === 'string') {
    return <img src={Icon} alt="" className={cn('shrink-0 object-contain', className)} />
  }
  return (
    <span className={cn('flex shrink-0 items-center justify-center bg-primary text-primary-foreground', className)}>
      <Icon className={iconClassName} aria-hidden="true" />
    </span>
  )
}
