import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '../utils/renderWithProviders'
import SpellDamageSheet from '@/pages/spells/SpellDamageSheet'
import { useEffectPickStore } from '@/lib/rollOptions'
import type { Spell, RollDamageResult } from '@/types'

const { rollDamage, useSpell, askRollOptions, playAndCollect, flags } = vi.hoisted(() => ({
  rollDamage: vi.fn(), useSpell: vi.fn(), askRollOptions: vi.fn(), playAndCollect: vi.fn(), flags: { anim: false },
}))
vi.mock('@/lib/rollOptions', async (orig) => ({ ...((await orig()) as object), askRollOptions }))
vi.mock('@/api/client', () => ({
  api: { spells: { rollDamage, use: useSpell } },
  ApiError: class ApiError extends Error { constructor(public status: number, public detail: unknown) { super('x') } },
}))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string, o?: { dice?: string }) => (o?.dice ? `${k} ${o.dice}` : k), i18n: { language: 'it' } }) }
})
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('@/dice/useDiceAnimation', () => ({ useDiceAnimation: () => ({ playAndCollect: (g: unknown) => (flags.anim ? playAndCollect(g) : Promise.resolve([])) }) }))
vi.mock('@/store/diceSettings', () => ({ useDiceSettings: (sel: (s: { animate3d: boolean }) => unknown) => sel({ animate3d: flags.anim }) }))
vi.mock('@/hooks/useReducedMotion', () => ({ useReducedMotion: () => !flags.anim }))
vi.mock('@/components/ui/Button', async () => {
  const React = await import('react')
  return { default: (p: { onClick?: () => void; children?: unknown }) => React.createElement('button', { onClick: p.onClick }, p.children) }
})

const result = { total: 9, half_damage: 4, breakdown: '1d12 = 9', damage_type: 'necrotic' } as RollDamageResult
const toll = { id: 3, name: 'Rintocco di Morte', level: 0, attack_save: 'SAVE', is_concentration: false, damage_dice: '1d8', srd_index: 'toll-the-dead' } as Spell
const mockery = { id: 4, name: 'Derisione Malefica', level: 0, attack_save: 'SAVE', is_concentration: false, damage_dice: '1d6', srd_index: 'vicious-mockery' } as Spell

beforeEach(() => { askRollOptions.mockResolvedValue({ options: [], option_inputs: {} }); useEffectPickStore.setState({ picked: {} }); rollDamage.mockResolvedValue(result); useSpell.mockResolvedValue({ id: 7 }) })
afterEach(() => { rollDamage.mockReset(); useSpell.mockReset(); askRollOptions.mockReset(); playAndCollect.mockReset(); flags.anim = false })

describe('regola 2024 · trucchetti', () => {
  // caccia: {"id": "CB-5070", "fonte": "2024 · Incantesimi · Rintocco di Morte (d12 se il bersaglio ha perso PF) · pag. 334", "zona": "regola:2024/incantesimi-M-R", "voce": "regola", "copre": ["carta:2024/spells.md#Rintocco di Morte", "route:/char/:id/spells"]}
  it('CB-5070 Rintocco di Morte: il giocatore dice se il bersaglio è ferito e il tiro chiede il d12, illeso resta d8', async () => {
    flags.anim = true
    playAndCollect.mockResolvedValue([{ groupIndex: 0, value: 11 }])
    renderWithProviders(<SpellDamageSheet charId={7} spell={toll} slotLevel={null} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /target_wounded d12/ }))
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 3, expect.objectContaining({ target_wounded: true, main_rolls: [11] })))
    expect(playAndCollect.mock.calls[0][0][0]).toMatchObject({ kind: 'd12', count: 1 })
    cleanup()
    flags.anim = false
    rollDamage.mockClear()
    // illeso resta d8; gli altri trucchetti non chiedono nulla
    renderWithProviders(<SpellDamageSheet charId={7} spell={toll} slotLevel={null} onClose={() => {}} />)
    expect(screen.getByRole('button', { name: /target_unhurt d8/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 3, expect.objectContaining({ target_wounded: false })))
    cleanup()
    renderWithProviders(<SpellDamageSheet charId={7} spell={mockery} slotLevel={null} onClose={() => {}} />)
    expect(screen.queryByText('character.spells.roll_damage.wounded_question')).toBeNull()
  })
})
