import { describe, expect, it } from 'vitest'
import { proficientTools, toolProficienciesNow } from '@/lib/tools'
import type { CharacterFull } from '@/types'

const chierico = (skill: string) => ({
  tool_proficiencies: { dice_set: true },
  active_states: [{ key: 'knowledge_of_the_ages', feature_key: 'cleric.knowledge_of_the_ages', rounds_left: 100, ends_on: ['manual'], data: { skill } }],
}) as unknown as CharacterFull

describe('caccia: regola 2014 chierico', () => {
  // caccia: {"id": "CB-4890", "fonte": "2014 · Chierico · Incanalare Divinità: Conoscenze Secolari · pag. 60", "zona": "regola:2014/cleric", "voce": "regola", "copre": ["carta:2014/classes/cleric.md#Incanalare Divinità: Conoscenze Secolari / Channel Divinity: Knowledge of the Ages (Conoscenza 2, pag. 60)"]}
  it('lo strumento scelto con Conoscenze Secolari compare fra gli strumenti da tirare finché dura', () => {
    expect(proficientTools(toolProficienciesNow(chierico('tool:thieves_tools'))).map((t) => t.tool.key).sort())
      .toEqual(['dice_set', 'thieves_tools'])
    expect(proficientTools(toolProficienciesNow(chierico('stealth'))).map((t) => t.tool.key)).toEqual(['dice_set'])
  })
})
