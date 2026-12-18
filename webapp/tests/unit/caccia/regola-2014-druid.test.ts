import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2014 druido', () => {
  // caccia: {"id": "CB-4959", "fonte": "2014 · Druido · Multiclasse: Druido · pag. 163 (requisito Saggezza 13)", "zona": "regola:2014/druid", "voce": "regola", "copre": ["carta:2014/classes/druid.md#Multiclasse: Druido / Multiclassing: Druid (Regole opzionali, pag. 163)"]}
  it('aggiungere il druido avvisa sotto Saggezza 13 e tace da 13 in su', () => {
    const con = (saggezza: number) => (a: AbilityKey) => (a === 'wisdom' ? saggezza : a === 'strength' ? 15 : 10)
    expect(multiclassWarnings('druid', ['fighter'], con(12))).toEqual([
      { classKey: 'druid', groups: [{ abilities: ['wisdom'], min: 13 }] },
    ])
    expect(multiclassWarnings('druid', ['fighter'], con(13))).toEqual([])
  })
})
