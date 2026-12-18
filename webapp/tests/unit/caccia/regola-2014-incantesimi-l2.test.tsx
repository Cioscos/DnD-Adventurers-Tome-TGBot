import { describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { renderWithProviders } from '../utils/renderWithProviders'
import SpellAttackModal from '@/pages/spells/SpellAttackModal'
import { optionLabel } from '@/lib/spellChoice'
import type { SpellAttackResult } from '@/types'

vi.mock('react-i18next', async (orig) => ({
  ...(await orig<typeof import('react-i18next')>()), useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }),
}))

const fumble = {
  spell_name: 'Freccia Acida di Melf', to_hit_die: 1, dice: [1], mode: 'normal', to_hit_bonus: 6, to_hit_total: 7,
  is_critical: false, is_fumble: true, caster_class: null, character: {},
} as unknown as SpellAttackResult

describe('caccia: regola 2014 incantesimi di 2° livello', () => {
  // caccia: {"id": "CB-5023", "fonte": "2014 · Incantesimi · Ingrandire/Ridurre (scelta dell'effetto al lancio) · pag. 245", "zona": "regola:2014/incantesimi-G-L", "voce": "regola", "copre": ["carta:2014/spells.md#Ingrandire/Ridurre", "route:/char/:id/spells"]}
  it('la scelta di Ingrandire/Ridurre ha il suo nome, non lo slug', () => {
    const t = (k: string) => k
    expect([optionLabel(t, 'size', 'enlarge'), optionLabel(t, 'size', 'reduce')])
      .toEqual(['character.spells.effect_size.enlarge', 'character.spells.effect_size.reduce'])
  })

  // caccia: {"id": "CB-5024", "fonte": "2014 · Incantesimi · Freccia Acida di Melf (se manca, metà del danno iniziale) · pag. 237", "zona": "regola:2014/incantesimi-D-F", "voce": "regola", "copre": ["carta:2014/spells.md#Freccia Acida di Melf", "route:/char/:id/spells"]}
  it.each([[undefined, false], [true, true]])('con un 1 naturale «Tira danni» resta solo se mancando fa danno (%s)', (half, visibile) => {
    renderWithProviders(<SpellAttackModal result={{ ...fumble, half_on_miss: half }} canRollDamage onRollDamage={() => {}} onClose={() => {}} />)
    expect(screen.queryByText('character.spells.attack_roll_damage') !== null).toBe(visibile)
  })
})
