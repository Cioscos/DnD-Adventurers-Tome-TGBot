import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2024 stregone', () => {
  // caccia: {"id": "CB-5002", "fonte": "2024 · Stregone · Multiclasse: Stregone · pag. 44 (requisito Carisma 13)", "zona": "regola:2024/sorcerer", "voce": "regola", "copre": ["carta:2024/classes/sorcerer.md#Multiclasse: Stregone / Multiclassing: Sorcerer (Multiclasse, pag. 44)"]}
  it('aggiungere o lasciare lo stregone avvisa se manca Carisma 13', () => {
    const con = (carisma: number) => (a: AbilityKey) => (a === 'charisma' ? carisma : a === 'intelligence' ? 15 : 10)
    const manca = [{ classKey: 'sorcerer', groups: [{ abilities: ['charisma'], min: 13 }] }]
    expect(multiclassWarnings('sorcerer', ['wizard'], con(12))).toEqual(manca)
    expect(multiclassWarnings('sorcerer', ['wizard'], con(13))).toEqual([])
    expect(multiclassWarnings('wizard', ['sorcerer'], con(12))).toEqual(manca) // vale anche per la classe già posseduta
  })
})
