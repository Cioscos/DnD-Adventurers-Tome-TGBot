import { describe, it, expect, vi, afterEach } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '../../utils/renderWithProviders'
import SpellHealingSheet from '@/pages/spells/SpellHealingSheet'
import { ApiError } from '@/api/client'
import type { Spell, RollHealingResult } from '@/types'

const { rollHealing, useSpell, sessionAllies } = vi.hoisted(() => ({ rollHealing: vi.fn(), useSpell: vi.fn(), sessionAllies: vi.fn() }))

vi.mock('@/api/client', async (orig) => ({ ...((await orig()) as object), api: { spells: { rollHealing, use: useSpell }, characters: { sessionAllies } } }))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }) }
})
vi.mock('framer-motion', async () => {
  const React = await import('react')
  const MOTION = new Set(['initial', 'animate', 'exit', 'transition', 'variants', 'whileTap', 'whileHover', 'drag', 'layout'])
  const make = (tag: string) => (props: Record<string, unknown>) => {
    const clean: Record<string, unknown> = {}
    for (const k in props) if (!MOTION.has(k)) clean[k] = props[k]
    return React.createElement(tag, clean)
  }
  return {
    m: new Proxy({}, { get: (_t: object, tag: string | symbol) => make(String(tag)) }),
    AnimatePresence: (p: { children?: unknown }) => p.children,
  }
})
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('@/dice/useDiceAnimation', () => ({ useDiceAnimation: () => ({ playAndCollect: () => Promise.resolve([]) }) }))
vi.mock('@/store/diceSettings', () => ({ useDiceSettings: (sel: (s: { animate3d: boolean }) => unknown) => sel({ animate3d: false }) }))
vi.mock('@/hooks/useReducedMotion', () => ({ useReducedMotion: () => true }))
vi.mock('@/components/ui/Sheet', async () => {
  const React = await import('react')
  return { default: (p: { open: boolean; children?: unknown }) => (p.open ? React.createElement('div', null, p.children) : null) }
})
vi.mock('@/components/ui/Button', async () => {
  const React = await import('react')
  return { default: (p: { onClick?: () => void; children?: unknown }) => React.createElement('button', { onClick: p.onClick }, p.children) }
})

const result = { total: 11, breakdown: '1d8=[5] +3 +3 = 11', maximized: false, healed: 0, self_healed: 4, modifier: 3, bonus: 3, rolls: [5], main_rolls: [5], casting_level: 1, main_kind: 'd8' } as RollHealingResult
const cure = { id: 3, name: 'Cura ferite', level: 1, srd_index: 'cure-wounds', is_healing: true } as Spell

afterEach(() => { rollHealing.mockReset(); useSpell.mockReset(); sessionAllies.mockReset() })

describe('SpellHealingSheet', () => {
  it('renders nothing without a spell', () => {
    const { container } = renderWithProviders(<SpellHealingSheet charId={7} spell={null} slotLevel={null} onClose={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('casts with the slot, asks the server for the healing and shows the total and the self healing', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollHealing.mockResolvedValue(result)
    renderWithProviders(<SpellHealingSheet charId={7} spell={cure} slotLevel={2} slotId={21} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(useSpell).toHaveBeenCalledWith(7, 3, expect.objectContaining({ slot_id: 21, slot_level: 2 })))
    await waitFor(() => expect(rollHealing).toHaveBeenCalledWith(7, 3, expect.objectContaining({ casting_level: 2, apply_to_self: true })))
    expect(await screen.findByText('11')).toBeInTheDocument()
    expect(screen.getByText('character.spells.roll_healing.self_healed')).toBeInTheDocument()
  })

  it('a heal of a later turn (Aura of Vitality) rolls without casting again', async () => {
    rollHealing.mockResolvedValue(result)
    const aura = { id: 3, name: 'Aura di Vitalità', level: 3, srd_index: 'aura-of-vitality', is_healing: true } as Spell
    renderWithProviders(<SpellHealingSheet charId={7} spell={aura} slotLevel={3} alreadyCast onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollHealing).toHaveBeenCalledWith(7, 3, expect.objectContaining({ casting_level: 3 })))
    expect(useSpell).not.toHaveBeenCalled()
  })

  it('heals an ally seated at the evening: one target, picking him turns the caster off (B8)', async () => {
    sessionAllies.mockResolvedValue([{ id: 9, name: 'Brann' }, { id: 10, name: 'Morto', dead: true }])
    useSpell.mockResolvedValue({ id: 7 })
    rollHealing.mockResolvedValue({ ...result, healed_allies: [{ id: 9, name: 'Brann', healed: 11 }] })
    renderWithProviders(<SpellHealingSheet charId={7} spell={cure} slotLevel={1} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('switch', { name: 'Brann' }))  // bersaglio unico: chi lancia si spegne da solo
    expect(screen.queryByRole('switch', { name: 'Morto' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollHealing).toHaveBeenCalledWith(7, 3, expect.objectContaining({ apply_to_self: false, target_character_ids: [9] })))
    expect(await screen.findByText('character.spells.roll_healing.healed_ally')).toBeInTheDocument()
  })

  it('heals the caster by default and shows the formula of the chosen slot before the roll (U22)', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollHealing.mockResolvedValue({ ...result, healed: 11 })
    renderWithProviders(<SpellHealingSheet charId={7} spell={{ ...cure, healing_preview: { 1: '1d8+5', 2: '2d8+6' } }} slotLevel={2} onClose={() => {}} />)
    expect(screen.getByRole('switch')).toBeChecked()
    expect(screen.getByTestId('healing-formula')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollHealing).toHaveBeenCalledWith(7, 3, expect.objectContaining({ apply_to_self: true })))
  })

  it('turning the caster off sends no self healing', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollHealing.mockResolvedValue(result)
    renderWithProviders(<SpellHealingSheet charId={7} spell={cure} slotLevel={1} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('switch'))
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollHealing).toHaveBeenCalledWith(7, 3, expect.objectContaining({ apply_to_self: false })))
  })
})

describe('SpellHealingSheet, lancio rifiutato dal server', () => {
  it('shows the rule text for turn_slot_used, not the generic connection error', async () => {
    const { toast } = await import('sonner')
    const spy = vi.spyOn(toast, 'error').mockImplementation(() => '')
    useSpell.mockRejectedValue(new ApiError(409, { code: 'turn_slot_used' }))
    renderWithProviders(<SpellHealingSheet charId={7} spell={cure} slotLevel={1} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(spy).toHaveBeenCalled())
    expect(spy.mock.calls[0][0]).not.toMatch(/connessione|connection/i)
    spy.mockRestore()
  })
})
