import { describe, expect, it, vi } from 'vitest'
import { fireEvent, screen } from '@testing-library/react'
import { renderWithProviders } from '../utils/renderWithProviders'
import SpellEffectAsk from '@/components/rules/SpellEffectAsk'
import { optionLabel } from '@/lib/spellChoice'
import type { SpellEffectInfo } from '@/types'
import itLocale from '@/locales/it.json'
import enLocale from '@/locales/en.json'

vi.mock('@/api/client', () => ({ api: { characters: { sessionAllies: vi.fn(async () => [{ id: 2, name: 'Eroe' }]) } } }))
vi.mock('react-i18next', async (orig) => ({
  ...(await orig<typeof import('react-i18next')>()), useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }),
}))

const label = { it: 'Caratteristica', en: 'Ability' }

describe('caccia: regola 2024 incantesimi di 2° livello', () => {
  // caccia: {"id": "CB-5080", "fonte": "2024 · Incantesimi · Potenziamento Caratteristica (un bersaglio in più per slot, ciascuno con la sua caratteristica) · pag. 268", "zona": "regola:2024/incantesimi-M-R", "voce": "regola", "copre": ["carta:2024/spells.md#Potenziamento caratteristica", "route:/char/:id/spells"]}
  it('con più bersagli ognuno sceglie la sua caratteristica, partendo da quella comune', async () => {
    const onConfirm = vi.fn()
    const enhance: SpellEffectInfo = { target_kind: 'allies', max_targets_by_slot: { '3': 2 }, choices: [
      { key: 'ability', label, options: ['strength', 'dexterity'], per_target: true }] }
    renderWithProviders(<SpellEffectAsk charId={1} title="Potenziamento" effect={enhance} slotLevel={3} onConfirm={onConfirm} onClose={vi.fn()} />)
    fireEvent.click(screen.getByText('common.abilities.strength'))
    fireEvent.click(screen.getByText('character.spells.effect_next'))
    fireEvent.click(await screen.findByText('Eroe'))
    fireEvent.click(screen.getByText('character.turn.removal_self'))
    fireEvent.click(screen.getByText('character.turn.ally_confirm'))
    const destrezze = await screen.findAllByText('common.abilities.dexterity')
    fireEvent.click(destrezze[0])  // la prima riga è il primo bersaglio scelto: l'Eroe
    fireEvent.click(screen.getByText('character.spells.effect_confirm'))
    expect(onConfirm).toHaveBeenCalledWith({ targets: [2, 1], choices: { ability: 'strength', 'ability@2': 'dexterity' } })
  })

  // caccia: {"id": "CB-5081", "fonte": "2024 · Incantesimi · Vigore Arcano (1 o 2 Dadi Vita, uno in più per slot oltre il 2°) · pag. 242; Alterare Se Stesso (opzione scelta al lancio) · pag. 239", "zona": "regola:2024/incantesimi-S-Z", "voce": "regola", "copre": ["carta:2024/spells.md#Vigore Arcano", "carta:2024/spells.md#Alterare Se Stesso", "route:/char/:id/spells"]}
  it('Vigore Arcano offre i Dadi Vita dello slot e Alterare Se Stesso ha i nomi delle opzioni', () => {
    const vigor: SpellEffectInfo = { target_kind: 'self', max_targets_by_slot: {}, choices: [
      { key: 'hit_dice', label, options: ['1', '2'], options_by_slot: { '2': ['1', '2'], '4': ['1', '2', '3', '4'] } }] }
    renderWithProviders(<SpellEffectAsk charId={1} title="Vigore Arcano" effect={vigor} slotLevel={4} onConfirm={vi.fn()} onClose={vi.fn()} />)
    expect(screen.getByText('4')).toBeInTheDocument()
    const t = (k: string) => k
    expect([optionLabel(t, 'form', 'natural_weapons'), optionLabel(t, 'natural_weapon', 'slashing')])
      .toEqual(['character.spells.effect_form.natural_weapons', 'character.inventory.damage_types.dmg_slashing'])
  })

  // caccia: {"id": "CB-5141", "fonte": "2024 · Incantesimi · Evocare Bestia (spirito Aria, Terra o Acqua scelto al lancio) · pag. 322; D-063", "zona": "regola:2024/incantesimi-S-Z", "voce": "regola", "copre": ["carta:2024/spells.md#Evocare Bestia", "route:/char/:id/spells"]}
  it('Evocare Bestia: le forme dello spirito hanno il nome in italiano e in inglese', () => {
    for (const loc of [itLocale, enLocale]) {
      const forms = loc.character.spells.effect_form as Record<string, string>
      expect(['air', 'land', 'water'].map((f) => forms[f])).not.toContain(undefined)
    }
    expect(optionLabel((k: string) => k, 'form', 'water')).toBe('character.spells.effect_form.water')
  })
})
