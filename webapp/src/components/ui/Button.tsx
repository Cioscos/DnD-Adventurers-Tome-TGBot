import React, { useEffect, useState, useRef } from 'react'
import { m } from 'framer-motion'
import { spring } from '@/styles/motion'
import { fireHaptic, type HapticKind } from '@/lib/haptics'
import Spinner from './Spinner'

export type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'arcane' | 'ghost'
export type ButtonSize = 'sm' | 'md' | 'lg'
export type { HapticKind } from '@/lib/haptics'

interface ButtonProps {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
  disabled?: boolean
  icon?: React.ReactNode
  iconPosition?: 'left' | 'right'
  fullWidth?: boolean
  haptic?: HapticKind
  children?: React.ReactNode
  onClick?: (e: React.MouseEvent<HTMLButtonElement>) => void
  className?: string
  type?: 'button' | 'submit'
  title?: string
  'aria-label'?: string
}

function variantClasses(variant: ButtonVariant): string {
  switch (variant) {
    case 'primary':
      return 'bg-dnd-gold text-dnd-ink hover:bg-dnd-gold-bright'
    case 'secondary':
      return 'bg-dnd-surface-raised text-dnd-text border border-dnd-gold-dim/30 hover:border-dnd-gold/70'
    case 'danger':
      return 'bg-dnd-crimson/10 text-dnd-crimson-bright border border-dnd-crimson/40 hover:bg-dnd-crimson/20 hover:border-dnd-crimson/60'
    case 'arcane':
      return 'bg-gradient-to-r from-dnd-arcane-deep to-dnd-arcane text-dnd-parchment border border-dnd-arcane-bright/40 shadow-halo-arcane'
    case 'ghost':
      return 'bg-transparent text-dnd-gold hover:text-dnd-gold-bright border border-transparent'
  }
}

function sizeClasses(size: ButtonSize): string {
  switch (size) {
    case 'sm':
      return 'min-h-11 px-3 py-2 text-xs'
    case 'lg':
      return 'min-h-[56px] px-5 py-3.5 text-base'
    case 'md':
    default:
      return 'min-h-[48px] px-4 py-3 text-sm'
  }
}

interface Ripple { id: number; x: number; y: number }

function ButtonInner({
  variant = 'primary',
  size = 'md',
  loading,
  disabled = false,
  icon,
  iconPosition = 'left',
  fullWidth = false,
  haptic: hapticKind = 'light',
  children,
  onClick,
  className = '',
  type = 'button',
  title,
  'aria-label': ariaLabel,
}: ButtonProps) {
  const isDisabled = disabled || !!loading
  // Doppio tocco: `loading` arriva solo al render successivo, qui il secondo tocco si ferma subito.
  const locked = useRef(false)
  useEffect(() => { if (!loading) locked.current = false }, [loading])
  const [ripples, setRipples] = useState<Ripple[]>([])
  const btnRef = useRef<HTMLButtonElement>(null)
  // il timer del ripple non deve scattare dopo lo smontaggio
  const rippleTimers = useRef<Set<ReturnType<typeof setTimeout>>>(new Set())
  useEffect(() => {
    const timers = rippleTimers.current
    return () => timers.forEach(clearTimeout)
  }, [])

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    if (isDisabled || locked.current) return
    if (loading !== undefined) {
      locked.current = true
      // due giri di timer: prima arriva il render con loading (TanStack notifica con setTimeout 0), poi si riapre
      setTimeout(() => setTimeout(() => { locked.current = false }))
    }
    // haptic
    fireHaptic(hapticKind)
    // ink-spread ripple on primary
    if (variant === 'primary' && btnRef.current) {
      const rect = btnRef.current.getBoundingClientRect()
      const x = e.clientX - rect.left
      const y = e.clientY - rect.top
      const id = Date.now() + Math.random()
      setRipples((r) => [...r, { id, x, y }])
      const timer = setTimeout(() => {
        rippleTimers.current.delete(timer)
        setRipples((r) => r.filter((rp) => rp.id !== id))
      }, 400)
      rippleTimers.current.add(timer)
    }
    onClick?.(e)
  }

  const base = 'relative overflow-hidden rounded-xl font-semibold flex items-center justify-center gap-2 transition-colors duration-150 disabled:opacity-40 disabled:pointer-events-none'
  const cls = `${base} ${sizeClasses(size)} ${variantClasses(variant)} ${fullWidth ? 'w-full' : ''} ${className}`

  return (
    <m.button
      ref={btnRef}
      type={type}
      onClick={handleClick}
      disabled={isDisabled}
      className={cls}
      title={title}
      aria-label={ariaLabel}
      whileTap={{ scale: 0.97 }}
      transition={spring.press}
    >
      {/* ink-spread ripples */}
      {ripples.map((r) => (
        <span
          key={r.id}
          className="absolute rounded-full bg-dnd-parchment/30 pointer-events-none"
          style={{
            left: r.x,
            top: r.y,
            width: 8,
            height: 8,
            marginLeft: -4,
            marginTop: -4,
            animation: 'ink-spread 320ms ease-out forwards',
          }}
        />
      ))}

      {loading ? (
        <>
          <Spinner />
          {children}
        </>
      ) : (
        <>
          {icon && iconPosition === 'left' && icon}
          {children}
          {icon && iconPosition === 'right' && icon}
        </>
      )}
    </m.button>
  )
}

const Button = React.memo(ButtonInner)
export default Button
