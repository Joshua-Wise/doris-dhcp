import { useLayoutEffect, useRef, useState } from 'react'
import { GoogleLogin } from '@react-oauth/google'
import { useTheme } from '@/layout/ThemeProvider'

// Google only draws its button between these widths, in px
const MIN_WIDTH = 200
const MAX_WIDTH = 400

// Google's sign-in button, as wide as its container and matched to the theme.
export default function GoogleSignInButton({ onSuccess, onError }) {
  const { resolvedTheme } = useTheme()
  const ref = useRef(null)
  const [width, setWidth] = useState(null)

  useLayoutEffect(() => {
    const el = ref.current
    const measure = () => setWidth(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.floor(el.clientWidth))))
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  return (
    // Google's iframe is a light-scheme page. Inside a dark-scheme one the
    // browser paints it an opaque white backdrop, so opt this box out.
    <div ref={ref} className="flex h-10 w-full justify-center" style={{ colorScheme: 'light' }}>
      {width && (
        <GoogleLogin
          onSuccess={onSuccess}
          onError={onError}
          theme={resolvedTheme === 'dark' ? 'filled_black' : 'outline'}
          size="large"
          width={width}
        />
      )}
    </div>
  )
}
