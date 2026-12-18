import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient } from '@tanstack/react-query'
import { renderWithProviders } from '../../utils/renderWithProviders'
import SpellDamageSheet from '@/pages/spells/SpellDamageSheet'
import { useEffectPickStore } from '@/lib/rollOptions'
import type { Spell, RollDamageResult } from '@/types'

const { rollDamage, useSpell, updateConc, askRollOptions, playAndCollect, flags } = vi.hoisted(() => ({
  rollDamage: vi.fn(), useSpell: vi.fn(), updateConc: vi.fn(), askRollOptions: vi.fn(), playAndCollect: vi.fn(), flags: { anim: false },
}))
vi.mock('@/lib/rollOptions', async (orig) => ({ ...((await orig()) as object), askRollOptions }))

vi.mock('@/api/client', () => ({
  api: { spells: { rollDamage, use: useSpell, updateConcentration: updateConc } },
  ApiError: class ApiError extends Error { constructor(public status: number, public detail: unknown) { super('x') } },
}))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string, o?: { dice?: string }) => (o?.dice ? `${k} ${o.dice}` : k), i18n: { language: 'it' } }) }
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
vi.mock('@/dice/useDiceAnimation', () => ({ useDiceAnimation: () => ({ playAndCollect: (g: unknown) => (flags.anim ? playAndCollect(g) : Promise.resolve([])) }) }))
vi.mock('@/store/diceSettings', () => ({ useDiceSettings: (sel: (s: { animate3d: boolean }) => unknown) => sel({ animate3d: flags.anim }) }))
vi.mock('@/hooks/useReducedMotion', () => ({ useReducedMotion: () => !flags.anim }))
vi.mock('@/components/ui/Sheet', async () => {
  const React = await import('react')
  return { default: (p: { open: boolean; children?: unknown }) => (p.open ? React.createElement('div', null, p.children) : null) }
})
vi.mock('@/components/ui/Button', async () => {
  const React = await import('react')
  return { default: (p: { onClick?: () => void; children?: unknown }) => React.createElement('button', { onClick: p.onClick }, p.children) }
})

const result: RollDamageResult = { total: 14, half_damage: 7, breakdown: '2d6+2 = 14', damage_type: 'fire' } as RollDamageResult
const cantrip = { id: 1, name: 'Mano Magica', level: 0, attack_save: 'ATK', is_concentration: false, damage_dice: '1d8' } as Spell
const leveled = { id: 2, name: 'Palla di Fuoco', level: 3, attack_save: 'DEX', is_concentration: false, damage_dice: '8d6' } as Spell

beforeEach(() => { askRollOptions.mockResolvedValue({ options: [], option_inputs: {} }); useEffectPickStore.setState({ picked: {} }) })
afterEach(() => { rollDamage.mockReset(); useSpell.mockReset(); updateConc.mockReset(); askRollOptions.mockReset(); playAndCollect.mockReset(); flags.anim = false })

describe('SpellDamageSheet', () => {
  it('renders nothing without a spell', () => {
    const { container } = renderWithProviders(<SpellDamageSheet charId={7} spell={null} slotLevel={null} onClose={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('a cantrip roll posts to rollDamage and shows the total (no slot consumed)', async () => {
    rollDamage.mockResolvedValue(result)
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={null} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 1, expect.objectContaining({ casting_level: 0, is_critical: false })))
    expect(useSpell).toHaveBeenCalledTimes(1)  // il lancio passa dal server: conferme e opzioni, nessuno slot
    expect(useSpell.mock.calls[0][2].slot_id).toBeUndefined()
    expect(await screen.findByText('14')).toBeInTheDocument()
  })

  it('shows the HP the caster regains from the damage (Vampiric Touch)', async () => {
    rollDamage.mockResolvedValue({ ...result, self_healed: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={null} slotAlreadyConsumed onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByTestId('self-healed')).toHaveTextContent('character.spells.roll_damage.self_healed')
  })

  it('a leveled spell consumes the slot (api.spells.use) on the first roll', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollDamage.mockResolvedValue(result)
    const concentrating = { ...leveled, is_concentration: true }
    renderWithProviders(<SpellDamageSheet charId={7} spell={concentrating} slotLevel={3} slotId={21} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(useSpell).toHaveBeenCalledWith(7, 2, expect.objectContaining({ slot_id: 21, slot_level: 3 })))
    await waitFor(() => expect(rollDamage).toHaveBeenCalled())
    expect(updateConc).not.toHaveBeenCalled()  // il contatore dei round resta quello del lancio
  })

  it('shows the save DC before and after the roll (U15)', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollDamage.mockResolvedValue(result)
    renderWithProviders(<SpellDamageSheet charId={7} spell={{ ...leveled, save_dc: 15 }} slotLevel={3} onClose={() => {}} />)
    expect(screen.getByTestId('spell-save-dc')).toHaveTextContent('DEX')
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText(/DEX · character\.spells\.save_dc/)).toBeInTheDocument()
  })

  it('lists each Magic Missile dart (1d4+1) so the player can split them among targets (U17)', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollDamage.mockResolvedValue({ ...result, main_rolls: [3, 1, 4], total: 11 })
    const missile = { id: 5, name: 'Dardo incantato', level: 1, srd_index: 'magic-missile', attack_save: null, damage_dice: '3d4+3' } as unknown as Spell
    renderWithProviders(<SpellDamageSheet charId={7} spell={missile} slotLevel={1} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByTestId('magic-missile-darts')).toBeInTheDocument()
  })

  it('asks for the damage options at the level the spell is cast at, not at its base level (Overchannel is for 1st-5th)', async () => {
    useSpell.mockResolvedValue({ id: 7 })
    rollDamage.mockResolvedValue(result)
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={6} slotId={21} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(askRollOptions).toHaveBeenCalledWith(7, expect.objectContaining({ roll: 'spell_damage', spell_id: 2, casting_level: 6 }), 'before', { cancellable: true }))
  })


  it('shows the damage type chosen at the cast before the roll and sends it with the options and the roll', async () => {
    useEffectPickStore.setState({ picked: { 2: { choices: { damage_type: 'cold' } } } })
    rollDamage.mockResolvedValue(result)
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotAlreadyConsumed onClose={() => {}} />)
    expect(screen.getByText(/character.spells.roll_damage.chosen_type/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 2, expect.objectContaining({ damage_type: 'cold' })))
    expect(askRollOptions).toHaveBeenCalledWith(7, expect.objectContaining({ roll: 'spell_damage', damage_type: 'cold' }), 'before', { cancellable: true })
  })

  it('a rejected cast shows and sends no type, and leaves the pick out of the store', async () => {
    useEffectPickStore.setState({ picked: { 2: { choices: { damage_type: 'cold' } } } })
    useSpell.mockRejectedValue(new Error('409'))
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} onClose={() => {}} />)
    expect(screen.queryByText(/chosen_type/)).toBeNull()  // non ancora confermato dal server
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(useSpell).toHaveBeenCalled())
    await waitFor(() => expect(useEffectPickStore.getState().picked[2]).toBeUndefined())
    expect(rollDamage).not.toHaveBeenCalled()
    expect(screen.queryByText(/chosen_type/)).toBeNull()
  })

  it('closes the sheet when the cast is refused, so a retry starts again from the choices (point 85)', async () => {
    const onClose = vi.fn()
    useSpell.mockRejectedValue(new Error('409'))
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} onClose={onClose} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(onClose).toHaveBeenCalled())
  })

  it('keeps the sheet open when the cast went through and only the damage roll failed', async () => {
    const onClose = vi.fn()
    useSpell.mockResolvedValue({ id: 7 })
    rollDamage.mockRejectedValue(new Error('500'))
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} onClose={onClose} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalled())
    expect(onClose).not.toHaveBeenCalled()
  })

  it('sends no damage type and shows no chosen type when the cast chose none', async () => {
    rollDamage.mockResolvedValue(result)
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotAlreadyConsumed onClose={() => {}} />)
    expect(screen.queryByText(/chosen_type/)).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalled())
    expect(rollDamage.mock.calls[0][2]).not.toHaveProperty('damage_type')
    expect(askRollOptions.mock.calls[0][1]).not.toHaveProperty('damage_type')
  })

  it('shows the second damage part before the roll, and the dice typed by hand do not replace it', async () => {
    rollDamage.mockResolvedValue(result)
    useSpell.mockResolvedValue({ id: 7 })
    const strike = { ...leveled, damage_dice: '4d6', extra_damage_dice: '4d6', extra_damage_type: 'radiant' } as Spell
    renderWithProviders(<SpellDamageSheet charId={7} spell={strike} slotLevel={5} onClose={() => {}} />)
    expect(screen.getByText(/character.spells.roll_damage.second_part/)).toBeInTheDocument()
    // il mock di framer-motion rimonta l'Input a ogni render: si scrive con un solo evento
    fireEvent.change(screen.getByPlaceholderText('character.spells.roll_damage.extra_dice_placeholder'), { target: { value: '1d4' } })
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 2, expect.objectContaining({ extra_dice: '1d4' })))
  })

  it('lets the player choose the type of a second part that has two (radiant or necrotic)', async () => {
    rollDamage.mockResolvedValue(result)
    useSpell.mockResolvedValue({ id: 7 })
    const wave = { ...leveled, damage_dice: '5d6', damage_type: 'thunder', extra_damage_dice: '5d6', extra_damage_type: 'radiant|necrotic' } as Spell
    renderWithProviders(<SpellDamageSheet charId={7} spell={wave} slotLevel={5} onClose={() => {}} />)
    await userEvent.click(screen.getByText('character.inventory.damage_types.dmg_necrotic'))
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 2, expect.objectContaining({ extra_damage_type: 'necrotic' })))
  })

  it('counts the 3D dice from the upcast type the server saved, even when the pick store is empty (Flame Strike, radiant)', async () => {
    flags.anim = true
    playAndCollect.mockResolvedValue([])
    rollDamage.mockResolvedValue(result)
    const strike = { ...leveled, damage_dice: '4d6', higher_levels_dice: '1d6', extra_damage_dice: '4d6', extra_damage_type: 'radiant' } as Spell
    useSpell.mockResolvedValue({ id: 7, spells: [{ ...strike, effect: { cast_upcast_type: 'radiant' } }] })
    renderWithProviders(<SpellDamageSheet charId={7} spell={strike} slotLevel={4} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(playAndCollect).toHaveBeenCalledWith([{ kind: 'd6', count: 4 }, { kind: 'd6', count: 5 }]))
  })

  it('rolls Witch Bolt 2024 on a later turn as 1d12 and tells the server (2024 p.343)', async () => {
    flags.anim = true
    playAndCollect.mockResolvedValue([])
    rollDamage.mockResolvedValue(result)
    const bolt = { ...leveled, level: 1, srd_index: 'witch-bolt', attack_save: 'ATK', damage_dice: '2d12', higher_levels_dice: '1d12' } as Spell
    renderWithProviders(<SpellDamageSheet charId={7} spell={bolt} slotLevel={1} slotAlreadyConsumed laterTurn onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(playAndCollect).toHaveBeenCalledWith([{ kind: 'd12', count: 1 }]))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 2, expect.objectContaining({ later_turn: true })))
  })

  it('leaves the extra dice out of the main roll when their type is not the main one and there is no second part (Hunger of Hadar 2024, acid)', async () => {
    flags.anim = true
    playAndCollect.mockResolvedValue([])
    rollDamage.mockResolvedValue(result)
    const hadar = { ...leveled, damage_dice: '2d6', damage_type: 'cold', higher_levels_dice: '1d6' } as Spell
    useSpell.mockResolvedValue({ id: 7, spells: [{ ...hadar, effect: { cast_upcast_type: 'acid' } }] })
    renderWithProviders(<SpellDamageSheet charId={7} spell={hadar} slotLevel={4} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(playAndCollect).toHaveBeenCalledWith([{ kind: 'd6', count: 2 }]))
  })

  it.each([
    ['Flame Blade 2014 at slot 6: +1d6 every two slots', { level: 2, srd_index: 'flame-blade', damage_dice: '3d6', higher_levels_dice: '1d6' }, 6, '2d6'],
    ['Sleep 2014 at slot 3 on a row without higher_levels_dice: +2d8 per slot', { level: 1, srd_index: 'sleep', damage_dice: '5d8' }, 3, '4d8'],
    ['Hail of Thorns 2014 at slot 9: at most 6d10', { level: 1, srd_index: 'hail-of-thorns', damage_dice: '1d10', higher_levels_dice: '1d10' }, 9, '5d10'],
  ])('tells the extra dice the roll already includes as the server counts them (%s)', (_name, row, slot, dice) => {
    renderWithProviders(<SpellDamageSheet charId={7} spell={{ ...leveled, ...row } as Spell} slotLevel={slot} onClose={() => {}} />)
    expect(screen.getByText(`character.spells.upcast_auto ${dice}`)).toBeInTheDocument()
  })

  it('says the extra dice of a type the roll does not carry go by hand (Hunger of Hadar 2024, acid), and stay included when a part of that type takes them', () => {
    useEffectPickStore.setState({ picked: { 2: { choices: { upcast_type: 'acid' } } } })
    const hadar = { ...leveled, damage_dice: '2d6', damage_type: 'cold', higher_levels_dice: '1d6' } as Spell
    const { unmount } = renderWithProviders(<SpellDamageSheet charId={7} spell={hadar} slotLevel={4} onClose={() => {}} />)
    expect(screen.getByText('character.spells.upcast_manual 1d6')).toBeInTheDocument()
    expect(screen.queryByText(/upcast_auto/)).toBeNull()
    unmount()
    useEffectPickStore.setState({ picked: { 2: { choices: { upcast_type: 'radiant' } } } })
    const strike = { ...leveled, damage_dice: '4d6', damage_type: 'fire', higher_levels_dice: '1d6', extra_damage_dice: '4d6', extra_damage_type: 'radiant' } as Spell
    renderWithProviders(<SpellDamageSheet charId={7} spell={strike} slotLevel={4} onClose={() => {}} />)
    expect(screen.getByText('character.spells.upcast_auto 1d6')).toBeInTheDocument()
    expect(screen.queryByText(/upcast_manual/)).toBeNull()
  })

  it('names each group of dice by its damage type in the result', async () => {
    rollDamage.mockResolvedValue({ ...result, parts: [
      { label: 'main', type: 'fire', kind: 'd6', rolls: [1, 2] }, { label: 'second', type: 'radiant', kind: 'd6', rolls: [3, 4] }] })
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={5} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText(/dmg_radiant/)).toBeInTheDocument()
    expect(screen.getByText(/dmg_fire/)).toBeInTheDocument()
  })

  it('says the dice cannot be rolled, in plain words, when the spell is cast but its damage is not computable', async () => {
    useSpell.mockResolvedValue({ id: 7, damage_unrollable: true })
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotId={21} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText('character.spells.roll_damage.unrollable')).toBeInTheDocument()
    expect(rollDamage).not.toHaveBeenCalled()
  })

  it('says it too when the server refuses the dice after an attack roll', async () => {
    const { ApiError } = await import('@/api/client')
    rollDamage.mockRejectedValue(new ApiError(422, { code: 'bad_damage_dice' }))
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotAlreadyConsumed onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText('character.spells.roll_damage.unrollable')).toBeInTheDocument()
  })

  it('shows what the damage did to the caster, written by the server in the option result (Overchannel)', async () => {
    rollDamage.mockResolvedValue({ ...result, option_result: {
      keys: ['wizard.overchannel'], extra_rolls: [], extra_total: 0, bonus: 0, multiplier: 1, spent: [], targets: [],
      effects: [{ it: 'Subisci 24 danni necrotici', en: 'You take 24 necrotic damage' }] } })
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={null} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText('Subisci 24 danni necrotici')).toBeInTheDocument()
  })

  it('a save spell shows the half-damage cell in the result', async () => {
    rollDamage.mockResolvedValue(result)
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} onClose={() => {}} />)
    useSpell.mockResolvedValue({ id: 7 })
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText('character.spells.roll_damage.half_damage')).toBeInTheDocument()
    expect(screen.getByText('7')).toBeInTheDocument()
  })

  it('a save spell that does nothing on a passed save (Sacred Flame) hides the half-damage cell', async () => {
    rollDamage.mockResolvedValue({ ...result, save_halves: false })
    useSpell.mockResolvedValue({ id: 7 })
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    expect(await screen.findByText('character.spells.roll_damage.damage')).toBeInTheDocument()
    expect(screen.queryByText('character.spells.roll_damage.half_damage')).not.toBeInTheDocument()
  })

  it('does not consume the slot again after the attack roll', async () => {
    rollDamage.mockResolvedValue(result)
    const ray = { ...leveled, attack_save: 'ATK', is_concentration: true }
    renderWithProviders(<SpellDamageSheet charId={7} spell={ray} slotLevel={3} slotAlreadyConsumed onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 2, expect.objectContaining({ casting_level: 3 })))
    expect(useSpell).not.toHaveBeenCalled()
    expect(updateConc).not.toHaveBeenCalled()
  })

  it('rolls a critical after a natural 20 and says so, with no manual switch', async () => {
    rollDamage.mockResolvedValue(result)
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={0} slotAlreadyConsumed initialCritical onClose={() => {}} />)
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
    expect(screen.getByText('character.spells.roll_damage.critical')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(rollDamage).toHaveBeenCalledWith(7, 1, expect.objectContaining({ is_critical: true })))
  })

  it('never offers a critical without the attack roll', () => {
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={0} onClose={() => {}} />)
    expect(screen.queryByRole('switch')).not.toBeInTheDocument()
    expect(screen.queryByText('character.spells.roll_damage.critical')).not.toBeInTheDocument()
  })

  it('rolls the 3D dice of one ray when the spell has a ray per attack roll (Eldritch Blast, D-037)', async () => {
    flags.anim = true
    playAndCollect.mockResolvedValue([])
    rollDamage.mockResolvedValue(result)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
    client.setQueryData(['character', 7], { id: 7, classes: [{ level: 11 }], spells: [] })
    renderWithProviders(<SpellDamageSheet charId={7} spell={{ ...cantrip, damage_dice: '1d10', rays: 3 }} slotLevel={0} slotAlreadyConsumed initialCritical onClose={() => {}} />, { client })
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(playAndCollect).toHaveBeenCalledWith([{ kind: 'd10', count: 2 }]))  // 1d10, raddoppiato dal critico
  })

  it('goes back to the slot step before rolling', async () => {
    const onBack = vi.fn()
    renderWithProviders(<SpellDamageSheet charId={7} spell={cantrip} slotLevel={0} onClose={() => {}} onBack={onBack} />)
    await userEvent.click(screen.getByRole('button', { name: 'common.back' }))
    expect(onBack).toHaveBeenCalledTimes(1)
  })

  // 97: il secondo tiro è un nuovo lancio: serve uno slot dello stesso livello, altrimenti si avvisa senza lanciare
  it('a new roll with no slot left of that level warns instead of casting again', async () => {
    const empty = { id: 7, spell_slots: [{ id: 21, level: 3, available: 0 }] }
    useSpell.mockResolvedValue(empty)
    rollDamage.mockResolvedValue(result)
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    qc.setQueryData(['character', 7], empty)
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotId={21} onClose={() => {}} />, { client: qc })
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'character.spells.roll_damage.reroll' }))
    expect(screen.getByText('character.spells.roll_damage.no_slots_warning_title')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /roll_button/ })).not.toBeInTheDocument()  // resta sul risultato
    expect(useSpell).toHaveBeenCalledTimes(1)
  })

  it('a new roll with a slot left goes back to the form and casts again', async () => {
    const withSlot = { id: 7, spell_slots: [{ id: 21, level: 3, available: 1 }] }  // il lancio riscrive la scheda: il server dice quanti slot restano
    useSpell.mockResolvedValue(withSlot)
    rollDamage.mockResolvedValue(result)
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    qc.setQueryData(['character', 7], withSlot)
    renderWithProviders(<SpellDamageSheet charId={7} spell={leveled} slotLevel={3} slotId={21} onClose={() => {}} />, { client: qc })
    await userEvent.click(screen.getByRole('button', { name: /roll_button/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'character.spells.roll_damage.reroll' }))
    await userEvent.click(await screen.findByRole('button', { name: /roll_button/ }))
    await waitFor(() => expect(useSpell).toHaveBeenCalledTimes(2))
  })
})
