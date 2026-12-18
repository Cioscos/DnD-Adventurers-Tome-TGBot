import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2024 guerriero', () => {
  // caccia: {"id": "CB-4981", "fonte": "2024 · Guerriero · Multiclasse: Guerriero · pag. 44 (requisito Forza o Destrezza 13)", "zona": "regola:2024/fighter", "voce": "regola", "copre": ["carta:2024/classes/fighter.md#Multiclasse: Guerriero / Multiclassing: Fighter (Regole del multiclasse, pag. 44)"]}
  it('aggiungere o lasciare il guerriero avvisa solo se mancano sia Forza 13 sia Destrezza 13', () => {
    const con = (forza: number, destrezza: number) => (a: AbilityKey) =>
      (a === 'strength' ? forza : a === 'dexterity' ? destrezza : a === 'intelligence' ? 15 : 10)
    const manca = [{ classKey: 'fighter', groups: [{ abilities: ['strength', 'dexterity'], min: 13 }] }]
    expect(multiclassWarnings('fighter', ['wizard'], con(12, 12))).toEqual(manca)
    expect(multiclassWarnings('fighter', ['wizard'], con(13, 8))).toEqual([])
    expect(multiclassWarnings('fighter', ['wizard'], con(8, 13))).toEqual([])
    expect(multiclassWarnings('wizard', ['fighter'], con(12, 12))).toEqual(manca) // vale anche per la classe già posseduta
  })
})
