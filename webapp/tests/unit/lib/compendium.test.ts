import { describe, expect, it } from 'vitest'
import { nextQuestNumber, placeTree } from '@/lib/compendium'
import type { LoreRead } from '@/types'

const e = (id: number, title: string, parent_id: number | null, quest_number: number | null = null) =>
  ({ id, title, kind: 'place', parent_id, quest_number }) as LoreRead

describe('placeTree', () => {
  it('nests places, sorts siblings by title and roots orphans', () => {
    const tree = placeTree([
      e(1, 'Continente', null),
      e(2, 'Regione', 1),
      e(4, 'Zeta', 2),
      e(3, 'Alfa', 2),
      e(5, 'Orfano', 99),
    ])
    expect(tree.map((n) => n.entry.id)).toEqual([1, 5])
    expect(tree[0].children[0].children.map((n) => n.entry.id)).toEqual([3, 4])
  })
})

describe('nextQuestNumber', () => {
  it('starts at 1 and follows the max', () => {
    expect(nextQuestNumber([])).toBe(1)
    expect(nextQuestNumber([e(1, 'a', null, 2), e(2, 'b', null, 5), e(3, 'c', null)])).toBe(6)
  })
})
