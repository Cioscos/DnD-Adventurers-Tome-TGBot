import { describe, expect, it } from 'vitest'
import en from '@/locales/en.json'
import it_ from '@/locales/it.json'
import { rollsDamageAgain } from '@/lib/spellType'
import type { Spell } from '@/types'

const riga = (srd_index: string, is_healing: boolean): Spell => ({
  id: 1, name: srd_index, srd_index, level: 3, damage_dice: null, is_concentration: true, is_healing,
}) as unknown as Spell

describe('caccia: regola 2014 incantesimi L3', () => {
  // caccia: {"id": "CB-5030", "fonte": "2014 · Incantesimi · Aura di Vitalità (2d6 PF con un'azione bonus a ogni turno finché dura) · pag. 216", "zona": "regola:2014/incantesimi-A-C", "voce": "regola", "copre": ["carta:2014/spells.md#Aura di Vitalità", "route:/char/:id/turn", "route:/char/:id/spells"]}
  it("la cura dell'Aura di Vitalità si ritira nei turni dopo, le altre cure no", () => {
    expect(rollsDamageAgain(riga('aura-of-vitality', true))).toBe(true)
    expect(rollsDamageAgain(riga('cure-wounds', true))).toBe(false)
    for (const testi of [it_, en]) expect(testi.character.spells.roll_active_healing).toBeTruthy()
  })
})
