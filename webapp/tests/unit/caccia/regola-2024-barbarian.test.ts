import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2024 barbaro', () => {
  // caccia: {"id": "CB-4972", "fonte": "2024 · Barbaro · Multiclasse: Barbaro · pag. 51; Multiclassing · pag. 44 (requisito Forza 13)", "zona": "regola:2024/barbarian", "voce": "regola", "copre": ["carta:2024/classes/barbarian.md#Multiclasse: Barbaro / Multiclassing: Barbarian (Barbaro, pag. 51; Multiclassing, pag. 44)"]}
  it('aggiungere o lasciare il barbaro avvisa se manca Forza 13', () => {
    const con = (forza: number) => (a: AbilityKey) => (a === 'strength' ? forza : a === 'intelligence' ? 15 : 10)
    expect(multiclassWarnings('barbarian', ['wizard'], con(12))).toEqual([
      { classKey: 'barbarian', groups: [{ abilities: ['strength'], min: 13 }] },
    ])
    expect(multiclassWarnings('barbarian', ['wizard'], con(13))).toEqual([])
    // lasciare il barbaro: il requisito vale anche per la classe già posseduta
    expect(multiclassWarnings('wizard', ['barbarian'], con(12))).toEqual([
      { classKey: 'barbarian', groups: [{ abilities: ['strength'], min: 13 }] },
    ])
  })
})
