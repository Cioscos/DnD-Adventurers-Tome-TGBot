import { describe, expect, it } from 'vitest'
import { multiclassWarnings, type AbilityKey } from '@/data/multiclassPrereqs'

describe('caccia: regola 2014 monaco', () => {
  // caccia: {"id": "CB-4960", "fonte": "2014 · Monaco · Multiclasse: Monaco · pag. 163 (requisiti Destrezza 13 e Saggezza 13)", "zona": "regola:2014/monk", "voce": "regola", "copre": ["carta:2014/classes/monk.md#Multiclasse: Monaco / Multiclassing: Monk (Capitolo 6, pag. 163)"]}
  it('aggiungere o lasciare il monaco avvisa se manca Destrezza 13 o Saggezza 13', () => {
    const con = (des: number, sag: number) => (a: AbilityKey) =>
      a === 'dexterity' ? des : a === 'wisdom' ? sag : a === 'strength' ? 15 : 10
    expect(multiclassWarnings('monk', ['fighter'], con(13, 12))).toEqual([
      { classKey: 'monk', groups: [{ abilities: ['wisdom'], min: 13 }] },
    ])
    expect(multiclassWarnings('monk', ['fighter'], con(12, 13))).toEqual([
      { classKey: 'monk', groups: [{ abilities: ['dexterity'], min: 13 }] },
    ])
    expect(multiclassWarnings('monk', ['fighter'], con(13, 13))).toEqual([])
    // lasciare il monaco: il requisito vale anche per la classe già posseduta
    expect(multiclassWarnings('fighter', ['monk'], con(12, 13))).toEqual([
      { classKey: 'monk', groups: [{ abilities: ['dexterity'], min: 13 }] },
    ])
  })
})
