import { createElement, Fragment } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { renderWithProviders } from '../utils/renderWithProviders'
import { useCastFlow } from '@/pages/spells/useCastFlow'
import en from '@/locales/en.json'
import it_ from '@/locales/it.json'
import type { CharacterFull, Spell } from '@/types'

vi.mock('@/api/client', async (orig) => ({
  ...(await orig<Record<string, unknown>>()),
  api: { spells: { attack: vi.fn(), use: vi.fn(), updateConcentration: vi.fn(), castCheck: vi.fn() }, characters: { sessionAllies: vi.fn(), turnState: vi.fn() } },
}))
vi.mock('sonner', () => ({ toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() } }))
vi.mock('react-i18next', async (orig) => ({
  ...(await orig<typeof import('react-i18next')>()), useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }),
}))
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('@/dice/useAnimatedRoll', () => ({ useAnimatedRoll: () => async () => undefined }))
vi.mock('@/hooks/useD20Roll', async (orig) => ({ ...(await orig<Record<string, unknown>>()), useD20Roll: () => async () => undefined }))

// Tocco del Vampiro come lo aggiunge il catalogo: 3d6 necrotici, concentrazione; acceso (lit) dopo il lancio
const tocco = (lit?: boolean) => ({
  id: 12, name: 'Tocco del Vampiro', level: 3, srd_index: 'vampiric-touch', attack_save: 'ATK', is_concentration: true, is_ritual: false,
  damage_dice: '3d6', damage_type: 'necrotic', higher_levels_dice: '1d6', is_prepared: true, ...(lit === undefined ? {} : { effect: { lit } }),
}) as unknown as Spell

function Banco({ spell }: { spell: Spell }) {
  const pg = { id: 7, rules_edition: '2014', spells: [spell], spell_slots: [], concentrating_spell_id: 12, settings: { concentration_level: 4 },
    spellcasting: { has_preparing_class: false, has_wizard: false, has_ritual_caster: false, casters: [] } } as unknown as CharacterFull
  const flow = useCastFlow(7, pg)
  return createElement(Fragment, null, flow.canRollActiveDamage(spell) ? 'danni-senza-attacco' : 'riattacca', flow.elements)
}

afterEach(() => { vi.clearAllMocks() })

describe('caccia: regola 2014 incantesimi L3 (seconda parte)', () => {
  // caccia: {"id": "CB-5032", "fonte": "2014 · Incantesimi · Tocco del Vampiro (ripetibile ogni turno con un'azione: un nuovo attacco in mischia; recuperi metà dei danni) · pag. 285; 2024 · Tocco Vampirico · pag. 337", "zona": "regola:2014/incantesimi-S-Z", "voce": "regola", "copre": ["carta:2014/spells.md#Tocco del Vampiro", "route:/char/:id/spells"]}
  it('nei turni dopo il Tocco del Vampiro riattacca con il tiro per colpire, non tira danni a vuoto, e mostra la cura', () => {
    renderWithProviders(createElement(Banco, { spell: tocco(true) }))
    expect(screen.getByText('riattacca')).toBeInTheDocument()
    for (const testi of [it_, en]) {
      expect(testi.character.spells.roll_damage.self_healed).toContain('{{n}}')
      expect(testi.character.roll_notes.spell.vampiric_touch).toBeTruthy()
    }
  })
})
