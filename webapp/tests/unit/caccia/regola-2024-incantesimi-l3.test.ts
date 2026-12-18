import { describe, expect, it } from 'vitest'
import { optionLabel } from '@/lib/spellChoice'
import itLocale from '@/locales/it.json'
import enLocale from '@/locales/en.json'

describe('caccia: regola 2024 incantesimi di 3° livello', () => {
  // caccia: {"id": "CB-5143", "fonte": "2024 · Incantesimi · Evocare Fey (spirito Furioso, Gioioso o Burlone scelto al lancio) · pag. 326; D-063", "zona": "regola:2024/incantesimi-A-C", "voce": "regola", "copre": ["carta:2024/spells.md#Evocare Fey", "route:/char/:id/spells"]}
  it('Evocare Fey: gli umori dello spirito e il nome hanno il testo in italiano e in inglese', () => {
    for (const loc of [itLocale, enLocale]) {
      const forms = loc.character.spells.effect_form as Record<string, string>
      expect(['fuming', 'mirthful', 'tricksy'].map((f) => forms[f])).not.toContain(undefined)
      expect((loc.character.roll_notes.spell as Record<string, string>).summon_fey).toBeTruthy()
    }
    expect(optionLabel((k: string) => k, 'form', 'tricksy')).toBe('character.spells.effect_form.tricksy')
  })

  // caccia: {"id": "CB-5145", "fonte": "2024 · Incantesimi · Evocare Non Morto (spirito Spettrale, Putrido o Scheletrico scelto al lancio) · pag. 328; D-068", "zona": "regola:2024/incantesimi-S-Z", "voce": "regola", "copre": ["carta:2024/spells.md#Evocare Non Morto", "route:/char/:id/spells"]}
  it('Evocare Non Morto: le forme dello spirito e il nome hanno il testo in italiano e in inglese', () => {
    for (const loc of [itLocale, enLocale]) {
      const forms = loc.character.spells.effect_form as Record<string, string>
      expect(['ghostly', 'putrid', 'skeletal'].map((f) => forms[f])).not.toContain(undefined)
      expect((loc.character.roll_notes.spell as Record<string, string>).summon_undead).toBeTruthy()
    }
    expect(optionLabel((k: string) => k, 'form', 'skeletal')).toBe('character.spells.effect_form.skeletal')
  })
})
