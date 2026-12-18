import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2014 ladro', () => {
  // caccia: {"id": "CB-4963", "fonte": "2014 · Ladro · Multiclasse: Ladro · pag. 163 (requisito Destrezza 13)", "zona": "regola:2014/rogue", "voce": "regola", "copre": ["carta:2014/classes/rogue.md#Multiclasse: Ladro / Multiclassing: Rogue (Manuale del Giocatore, pag. 163)"]}
  it('aggiungere o lasciare il ladro avvisa se manca Destrezza 13', () => {
    const con = (des: number) => (a: AbilityKey) =>
      a === 'dexterity' ? des : a === 'strength' ? 15 : 10
    expect(multiclassWarnings('rogue', ['fighter'], con(12))).toEqual([
      { classKey: 'rogue', groups: [{ abilities: ['dexterity'], min: 13 }] },
    ])
    expect(multiclassWarnings('rogue', ['fighter'], con(13))).toEqual([])
    // lasciare il ladro: il requisito vale anche per la classe già posseduta
    expect(multiclassWarnings('fighter', ['rogue'], con(12))).toEqual([
      { classKey: 'rogue', groups: [{ abilities: ['dexterity'], min: 13 }] },
    ])
  })
})
