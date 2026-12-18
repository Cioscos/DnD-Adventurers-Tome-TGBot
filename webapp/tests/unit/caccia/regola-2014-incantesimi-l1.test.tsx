import { describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { renderWithProviders } from '../utils/renderWithProviders'
import CompanionCard from '@/pages/extras/CompanionCard'
import type { Companion } from '@/types'

vi.mock('@/hooks/useD20Roll', () => ({ useD20Roll: () => vi.fn() }))
vi.mock('@/components/ui/RollButton', async () => {
  const React = await import('react')
  return { default: (p: { ariaLabel?: string }) => React.createElement('button', { 'aria-label': p.ariaLabel }) }
})

vi.mock('react-i18next', async (orig) => ({
  ...(await orig<typeof import('react-i18next')>()), useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }),
}))

const gufo = {
  id: 1, character_id: 7, kind: 'familiar', name: 'Gufo', srd_index: 'owl', max_hp: 1, current_hp: 1, temp_hp: 0, armor_class: 11,
  notes: null, is_active: false, created_at: '', down: false, feature_key: null,
  statblock: { actions: [{ name: 'Artigli', attack_bonus: 3, damage_dice: '1d1', damage_type: 'slashing' }] },
} as unknown as Companion

describe('caccia: regola 2014 incantesimi di 1° livello', () => {
  // caccia: {"id": "CB-5017", "fonte": "2014 · Incantesimi · Trova Famiglio (il famiglio non attacca; col Patto della Catena sì) · pag. 287, 115", "zona": "regola:2014/incantesimi-S-Z", "voce": "regola", "copre": ["carta:2014/spells.md#Trova Famiglio", "route:/char/:id/extras"]}
  it.each([[undefined, false], [true, true]])('il famiglio mostra «Attacca» solo col Patto della Catena (%s)', (familiarAttacks, visibile) => {
    renderWithProviders(<CompanionCard charId={7} comp={gufo} wildShapeUses={null} familiarAttacks={familiarAttacks} />)
    expect(screen.queryByLabelText('character.turn.attack Artigli') !== null).toBe(visibile)
  })
})
