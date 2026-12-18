import { describe, expect, it } from 'vitest'
import races from '@/data/srd/races.json'
import { buildSpecies, languageChoices, raceChoicesMissing, type RaceEntry } from '@/lib/species'

const razza = (i: string) => (races as unknown as { items: RaceEntry[] }).items.find((r) => r.index === i)!

describe('regola:2014/razze (seconda parte)', () => {
  // caccia: {"id": "CB-5128", "fonte": "2014 · Razze · Umano e Elfo Alto: un linguaggio extra a scelta (pag. 21, 31); Umano variante: due punteggi +1, un'abilità (pag. 31)", "zona": "regola:2014/razze", "voce": "limiti", "copre": ["carta:2014/races.md#Umano / Human (pag. 31)", "carta:2014/races.md#Elfo Alto / High Elf (pag. 21)", "carta:2014/races.md#Tratti Umani Alternativi / Variant Human Traits (pag. 31)", "route:/"]}
  it('Avanti resta bloccato finché le scelte della carta non sono fatte', () => {
    const umano = razza('human')
    expect(languageChoices(umano, null)).toBe(1)
    expect(raceChoicesMissing({ race: umano, sub: null })).toBe(true)
    expect(raceChoicesMissing({ race: umano, sub: null, languages: ['elvish'] })).toBe(false)
    const elfo = razza('elf')
    const alto = elfo.subraces.find((s) => s.index === 'high-elf')!
    const boschi = elfo.subraces.find((s) => s.index === 'wood-elf')!
    expect(languageChoices(elfo, alto)).toBe(1)
    expect(languageChoices(elfo, boschi)).toBe(0)
    expect(raceChoicesMissing({ race: elfo, sub: alto })).toBe(true)
    expect(raceChoicesMissing({ race: elfo, sub: alto, languages: ['giant'] })).toBe(true) // manca il trucchetto (D-067)
    expect(raceChoicesMissing({ race: elfo, sub: alto, languages: ['giant'], cantrip: 'mage-hand' })).toBe(false)
    const variante = razza('variant-human')
    expect(raceChoicesMissing({ race: variante, sub: null, picks: ['str', 'dex'], skills: ['arcana'] })).toBe(true) // manca la lingua
    expect(raceChoicesMissing({ race: variante, sub: null, picks: ['str', 'dex'], skills: ['arcana'], languages: ['giant'] })).toBe(true) // manca il talento (D-067)
    expect(raceChoicesMissing({ race: variante, sub: null, picks: ['str', 'dex'], skills: ['arcana'], languages: ['giant'], feat: 'alert' })).toBe(false)
    expect(raceChoicesMissing({ race: variante, sub: null, picks: ['str'], skills: ['arcana'], languages: ['giant'] })).toBe(true)
  })

  // caccia: {"id": "CB-5129", "fonte": "2014 · Razze · Elfo dei Boschi (pag. 22), Elfo Oscuro (pag. 22), Halfling Tozzo (pag. 25), Nano delle Montagne (pag. 28), Gnomo delle Foreste (pag. 37), Dragonide (pag. 34): il wizard manda l'indice scelto e i valori della carta", "zona": "regola:2014/razze", "voce": "normale", "copre": ["carta:2014/races.md#Elfo dei Boschi / Wood Elf (pag. 22)", "carta:2014/races.md#Elfo Oscuro (Drow) / Dark Elf (Drow) (pag. 22)", "carta:2014/races.md#Halfling Tozzo / Stout Halfling (pag. 25)", "carta:2014/races.md#Nano delle Montagne / Mountain Dwarf (pag. 28)", "carta:2014/races.md#Gnomo delle Foreste / Forest Gnome (pag. 37)", "carta:2014/races.md#Discendenza Draconica / Draconic Ancestry - tabella (pag. 34)", "route:/"]}
  it.each([
    ['elf', 'wood-elf', 35, { dex: 2, wis: 1 }, [], 60, ['longsword', 'shortsword', 'shortbow', 'longbow']],
    ['elf', 'drow', 30, { dex: 2, cha: 1 }, [], 120, ['rapier', 'shortsword', 'hand_crossbow']],
    ['halfling', 'stout-halfling', 25, { dex: 2, con: 1 }, ['poison'], undefined, []],
    ['dwarf', 'mountain-dwarf', 25, { con: 2, str: 2 }, ['poison'], 60, ['battleaxe', 'handaxe', 'light_hammer', 'warhammer']],
    ['gnome', 'forest-gnome', 25, { int: 2, dex: 1 }, [], 60, []],
    ['dragonborn', 'dragonborn-red', 30, { str: 2, cha: 1 }, ['fire'], undefined, []],
    ['dragonborn', 'dragonborn-silver', 30, { str: 2, cha: 1 }, ['cold'], undefined, []],
  ])('%s / %s', (indice, sotto, velocita, aumenti, resistenze, buio, armi) => {
    const r = razza(indice)
    const p = buildSpecies(r, r.subraces.find((s) => s.index === sotto)!, 'it')
    expect(p.key).toBe(sotto)
    expect([p.speed_ft, p.ability_bonuses, p.resistances, p.weapons]).toEqual([velocita, aumenti, resistenze, armi])
    expect(p.senses.find((s) => s.type === 'darkvision')?.range_ft).toBe(buio)
  })
})
