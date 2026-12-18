import { describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { renderWithProviders } from '../utils/renderWithProviders'
import CompanionForm from '@/pages/extras/CompanionForm'
import { familiarWarning, monsterToStatblock } from '@/lib/companionRules'
import { loadCatalog, monsterCatalogKind, type MonsterEntry } from '@/lib/srd/catalog'

const picked = vi.hoisted(() => ({ kinds: [] as string[] }))
vi.mock('@/components/catalog/CatalogPicker', () => ({
  default: (p: { kind: string }) => { picked.kinds.push(p.kind); return null },
}))
vi.mock('react-i18next', async (orig) => ({
  ...((await orig()) as Record<string, unknown>),
  useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }),
}))

describe('caccia: regola 2024 druido, catalogo mostri 2024 (D-057)', () => {
  // caccia: {"id": "CB-5133", "fonte": "2024 · Druido · Forma Selvatica · pag. 80 (consigliate Ratto, Cavallo da Cavalcatura, Ragno, Lupo); tests/caccia/decisioni.md D-057", "zona": "regola:2024/druid", "voce": "edizioni", "copre": ["carta:2024/classes/druid.md#Forma Selvatica / Wild Shape (Druido 2, pag. 80)", "route:/char/:id/extras"]}
  it('un PG 2024 sceglie le forme dal catalogo SRD 5.2, con i numeri 2024 e i nomi in italiano', async () => {
    expect(monsterCatalogKind('2014')).toBe('monsters')
    expect(monsterCatalogKind('2024')).toBe('monsters-2024')
    const y24 = new Map((await loadCatalog('monsters-2024')).map((m) => [m.index, m]))
    for (const index of ['rat', 'riding-horse', 'spider', 'wolf']) {
      const m = y24.get(index) as MonsterEntry
      expect(m.type).toBe('beast')
      expect(m.challenge_rating).toBeLessThanOrEqual(0.25)
      expect(m.name.it).toBeTruthy()
    }
    const lupo = y24.get('wolf') as MonsterEntry
    expect([lupo.armor_class, lupo.actions[0].damage_dice]).toEqual([12, '1d6+2']) // 2014: CA 13, 2d4+2
  })

  // caccia: {"id": "CB-5134", "fonte": "2024 · Druido · Forma Selvatica · pag. 80; tests/caccia/decisioni.md D-057", "zona": "regola:2024/druid", "voce": "edizioni", "copre": ["carta:2024/classes/druid.md#Forma Selvatica / Wild Shape (Druido 2, pag. 80)", "route:/char/:id/extras"]}
  it('la scheda del compagno apre il catalogo dell\'edizione del personaggio', () => {
    for (const edition of ['2014', '2024']) {
      picked.kinds = []
      const { unmount } = renderWithProviders(
        <CompanionForm druidLevel={2} isMoon={false} edition={edition} onSubmit={vi.fn()} onClose={vi.fn()} />,
      )
      fireEvent.click(screen.getByText('character.extras.from_catalog'))
      expect(picked.kinds.at(-1)).toBe(edition === '2024' ? 'monsters-2024' : 'monsters')
      unmount()
    }
  })

  // caccia: {"id": "CB-5135", "fonte": "invariante: ogni mostro del catalogo 2024, aggiunto da «dal catalogo», diventa uno statblock che l'API accetta (azioni con bonus intero e dadi NdM, Dadi Vita NdM)", "zona": "regola:2024/druid", "voce": "contratto", "copre": ["route:/char/:id/extras"]}
  it('ogni mostro del catalogo 2024 produce uno statblock che il server non rifiuta', async () => {
    const DADI = /^(\d{1,3})d([1-9]\d{0,3})([+-]\d+)?$/i
    const rifiutati = (await loadCatalog('monsters-2024')).filter((m) => {
      const sb = monsterToStatblock(m, 'it')
      return (sb.actions ?? []).some((a) => (a.attack_bonus != null && !Number.isInteger(a.attack_bonus))
        || (a.damage_dice != null && !DADI.test(String(a.damage_dice).trim())))
        || (sb.hit_dice != null && !/^(\d{1,3})d(\d{1,3})([+-]\d+)?$/i.test(String(sb.hit_dice)))
    }).map((m) => m.index)
    expect(rifiutati).toEqual([])
  })

  // caccia: {"id": "CB-5136", "fonte": "2024 · Warlock · Patto della Catena · pag. 157 (Sfinge della Meraviglia, Serpente Velenoso); tests/caccia/decisioni.md D-059", "zona": "regola:2024/druid", "voce": "edizioni", "copre": ["carta:2024/classes/warlock.md#Patto della Catena / Pact of the Chain (Suppliche Occulte, pag. 157)", "route:/char/:id/extras"]}
  it('le forme speciali del Patto della Catena presenti solo nel catalogo 2024 non danno avviso', () => {
    for (const index of ['venomous-snake', 'sphinx-of-wonder']) {
      expect(familiarWarning({ index }, true, '2024')).toBeNull()
      expect(familiarWarning({ index }, false, '2024')).toBe('character.extras.warn.familiar_form')
    }
  })
})
