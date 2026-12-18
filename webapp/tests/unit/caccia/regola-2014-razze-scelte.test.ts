import { describe, expect, it } from 'vitest'
import races from '@/data/srd/races.json'
import { buildSpecies, raceChoicesMissing, type RaceEntry } from '@/lib/species'

const razza = (i: string) => (races as unknown as { items: RaceEntry[] }).items.find((r) => r.index === i)!

describe('regola:2014/razze (scelte D-067)', () => {
  // caccia: {"id": "CB-5159", "fonte": "2014 · Razze · Nano (pag. 28), Elfo alto (pag. 21), Tratti Umani Alternativi (pag. 31): strumento, trucchetto e talento si scelgono nel passo della razza e viaggiano al server", "zona": "regola:2014/razze", "voce": "regola", "copre": ["carta:2014/races.md#Nano / Dwarf (pag. 26-28)", "carta:2014/races.md#Tratti Umani Alternativi / Variant Human Traits (pag. 31)", "route:/"]}
  it('Avanti resta bloccato senza le tre scelte e il corpo le manda', () => {
    const nano = razza('dwarf')
    const colline = nano.subraces.find((s) => s.index === 'hill-dwarf')!
    expect(raceChoicesMissing({ race: nano, sub: colline })).toBe(true)
    expect(raceChoicesMissing({ race: nano, sub: colline, tool: 'thieves_tools' })).toBe(true) // non è uno dei tre
    expect(raceChoicesMissing({ race: nano, sub: colline, tool: 'smiths_tools' })).toBe(false)
    expect(buildSpecies(nano, colline, 'it', { tool: 'smiths_tools' }).tool_choice).toBe('smiths_tools')
    const alto = razza('elf').subraces.find((s) => s.index === 'high-elf')!
    expect(buildSpecies(razza('elf'), alto, 'it', { languages: ['giant'], cantrip: 'mage-hand' }).cantrip).toBe('mage-hand')
    const variante = razza('variant-human')
    const base = { race: variante, sub: null, picks: ['str', 'dex'], skills: ['arcana'], languages: ['giant'] }
    expect(raceChoicesMissing({ ...base, feat: 'actor' })).toBe(true) // Attore dà +1 a Car: serve la caratteristica
    expect(raceChoicesMissing({ ...base, feat: 'actor', featAbility: 'charisma' })).toBe(false)
    expect(buildSpecies(variante, null, 'it', { ...base, feat: 'alert' }).feat).toBe('alert')
  })
})
