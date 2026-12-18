import { describe, expect, it } from 'vitest'
import { optionLabel } from '@/lib/spellChoice'
import itLocale from '@/locales/it.json'
import enLocale from '@/locales/en.json'
import monsters from '@/data/srd/monsters-2024.json'

describe('caccia: regola 2024 incantesimi di 9° livello', () => {
  // caccia: {"id": "CB-5154", "fonte": "2024 · Incantesimi · Metamorfosi Suprema (creatura scelta al lancio dal catalogo SRD 5.2, non Costrutto né Non Morto, con il suo GS) · pag. 315-316; D-065", "zona": "regola:2024/incantesimi-M-R", "voce": "regola", "copre": ["carta:2024/spells.md#Metamorfosi Suprema", "route:/char/:id/spells"]}
  it('Metamorfosi Suprema: ogni creatura del catalogo ha il nome con il GS in italiano e in inglese', () => {
    const forms = monsters.items.filter((m) => m.type !== 'construct' && !m.type.includes('undead')).map((m) => m.index)
    expect(forms.length).toBeGreaterThan(300)
    for (const loc of [itLocale, enLocale]) {
      const names = (loc.character.spells as Record<string, unknown>).effect_beast as Record<string, string>
      expect(forms.filter((f) => !names[f])).toEqual([])
    }
    expect(enLocale.character.spells.effect_beast['adult-red-dragon']).toBe('Adult Red Dragon · CR 17')
    expect(optionLabel((k: string) => k, 'creature', 'adult-red-dragon')).toBe('character.spells.effect_beast.adult-red-dragon')
  })
})
