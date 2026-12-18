import { describe, expect, it } from 'vitest'
import { optionLabel } from '@/lib/spellChoice'
import itLocale from '@/locales/it.json'
import enLocale from '@/locales/en.json'
import monsters from '@/data/srd/monsters-2024.json'

describe('caccia: regola 2024 incantesimi di 4° livello', () => {
  // caccia: {"id": "CB-5147", "fonte": "2024 · Incantesimi · Insetto Gigante (centopiedi, ragno o vespa scelto al lancio) · pag. 279; D-064", "zona": "regola:2024/incantesimi-G-L", "voce": "regola", "copre": ["carta:2024/spells.md#Insetto gigante", "route:/char/:id/spells"]}
  it('Insetto Gigante: le forme e il nome hanno il testo in italiano e in inglese', () => {
    for (const loc of [itLocale, enLocale]) {
      const forms = loc.character.spells.effect_form as Record<string, string>
      expect(['centipede', 'spider', 'wasp'].map((f) => forms[f])).not.toContain(undefined)
      expect((loc.character.roll_notes.spell as Record<string, string>).giant_insect).toBeTruthy()
    }
    expect(optionLabel((k: string) => k, 'form', 'spider')).toBe('character.spells.effect_form.spider')
  })

  // caccia: {"id": "CB-5149", "fonte": "2024 · Incantesimi · Metamorfosi (Bestia scelta al lancio dal catalogo SRD 5.2, con il suo GS) · pag. 306; D-065", "zona": "regola:2024/incantesimi-M-R", "voce": "regola", "copre": ["carta:2024/spells.md#Metamorfosi", "route:/char/:id/spells"]}
  it('Metamorfosi: ogni Bestia del catalogo ha il nome con il GS in italiano e in inglese', () => {
    const beasts = monsters.items.filter((m) => m.type === 'beast').map((m) => m.index)
    expect(beasts.length).toBeGreaterThan(50)
    for (const loc of [itLocale, enLocale]) {
      const names = (loc.character.spells as Record<string, unknown>).effect_beast as Record<string, string>
      expect(beasts.filter((b) => !names[b])).toEqual([])
    }
    expect(itLocale.character.spells.effect_beast['brown-bear']).toBe('Orso bruno · GS 1')
    expect(optionLabel((k: string) => k, 'beast', 'brown-bear')).toBe('character.spells.effect_beast.brown-bear')
  })
})
