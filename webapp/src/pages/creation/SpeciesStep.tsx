import { uiLang } from '@/lib/lang'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BookOpen } from 'lucide-react'
import Button from '@/components/ui/Button'
import Input from '@/components/ui/Input'
import Pressable from '@/components/ui/Pressable'
import CatalogPicker from '@/components/catalog/CatalogPicker'
import FeatChoiceList from '@/components/character/FeatChoiceList'
import { featsFor } from '@/lib/feats'
import { toolLabel } from '@/lib/tools'
import { loadCatalog, localized, type Lang, type SpellEntry } from '@/lib/srd/catalog'
import SpeciesChoices from '@/components/character/SpeciesChoices'
import { DWARF_TOOLS, LANGUAGE_KEYS, languageChoices, languageName, needsCantrip, needsFeat, needsTool, raceBonuses, SKILL_KEYS, type RaceEntry, type Species2024Entry, type SpeciesChoice } from '@/lib/species'
import { formatLength, useUnitSettings } from '@/store/unitSettings'

export interface Species24State { entry: Species2024Entry | null; options: Record<string, string> }

interface Props {
  choice: SpeciesChoice
  onChoice: (c: SpeciesChoice) => void
  /** Free-text species (used only when no catalogue race is picked). */
  freeText: string
  onFreeText: (v: string) => void
  /** 2024: catalogo species-2024 con le sue scelte al posto di razza/sottorazza. */
  edition?: '2014' | '2024'
  species24?: Species24State
  onSpecies24?: (s: Species24State) => void
  /** Abilità già date da classe e background: non sceglibili come abilità della specie. */
  takenSkills?: string[]
  /** Lingue (nomi) già conosciute: non sceglibili come lingua della razza. */
  takenLanguages?: string[]
  /** Talento d'Origine non ripetibile del background: non sceglibile per Versatile. */
  takenFeats?: string[]
}

const ABBR: Record<string, string> = {
  str: 'strength', dex: 'dexterity', con: 'constitution', int: 'intelligence', wis: 'wisdom', cha: 'charisma',
}

/** Tratti di lignaggio/eredità/stirpe (chiave `<scelta>_..._<opzione>`) di opzioni non scelte: nascosti. */
function visibleTraits(e: Species2024Entry, options: Record<string, string>) {
  return e.traits.filter((tr) => !e.choices.some((c) => c.options.some((o) =>
    o.key !== options[c.key] && tr.key.startsWith(`${c.key}_`) && tr.key.endsWith(`_${o.key}`))))
}

/** Velocità della specie: speed_ft è la base della scheda, il +5 di Goliath ed Elfo dei boschi (PHB 2024 pag. 192, 190)
 *  è un modificatore del motore (core/rules/catalog/species_2024.py), qui ripetuto per mostrarlo prima della creazione. */
function speciesSpeed(e: Species2024Entry, options: Record<string, string>): number {
  return e.speed_ft + (e.key === '2024_goliath' || (e.key === '2024_elf' && options.lineage === 'wood') ? 5 : 0)
}

/** Scelte della razza 2014: `max` opzioni, quelle in `taken` non si possono prendere. */
function RacePicks({ title, options, value, max, taken = [], label, onChange }: {
  title: string; options: string[]; value: string[]; max: number; taken?: string[]; label: (key: string) => string; onChange: (value: string[]) => void
}) {
  if (max === 0) return null
  return (
    <div role="group" aria-label={title}>
      <p className="mb-1.5 text-xs font-cinzel uppercase tracking-widest text-dnd-gold-dim tabular-nums">{title}</p>
      <div className="flex flex-wrap gap-2">
        {options.map((k) => (
          <Pressable
            key={k}
            aria-pressed={value.includes(k)}
            disabled={!value.includes(k) && (value.length >= max || taken.includes(k))}
            onClick={() => onChange(value.includes(k) ? value.filter((p) => p !== k) : [...value, k])}
            className={`min-h-[44px] px-3 rounded-xl border text-sm font-body font-semibold
              ${value.includes(k) ? '!border-dnd-gold bg-dnd-gold/20 text-dnd-gold-bright' : 'border-dnd-border text-dnd-text'} disabled:opacity-40`}
          >
            {label(k)}
          </Pressable>
        ))}
      </div>
    </div>
  )
}

export default function SpeciesStep({ choice, onChoice, freeText, onFreeText, edition = '2014', species24, onSpecies24, takenSkills, takenLanguages = [], takenFeats }: Props) {
  const { t, i18n } = useTranslation()
  const lang: Lang = uiLang(i18n.language)
  const unit = useUnitSettings((s) => s.system)
  const [picking, setPicking] = useState(false)
  const { race, sub, picks = [], skills = [], languages = [] } = choice
  const [cantrips, setCantrips] = useState<SpellEntry[]>([])
  const wantsCantrip = edition === '2014' && needsCantrip(sub)
  useEffect(() => {
    if (wantsCantrip && cantrips.length === 0) void loadCatalog('spells').then((all) => setCantrips(all.filter((s) => s.level === 0 && s.classes?.includes('wizard'))))
  }, [wantsCantrip, cantrips.length])
  const e24 = edition === '2024' ? species24?.entry ?? null : null
  const bonuses = raceBonuses(race, sub, picks)

  return (
    <div className="space-y-3">
      <p className="text-xs text-dnd-text-faint font-body italic text-center">{t('character.create.species_hint')}</p>
      <Button variant="secondary" fullWidth icon={<BookOpen size={16} />} onClick={() => setPicking(true)}>
        {e24 ? localized(e24.name, lang).text : race && edition === '2014' ? localized(race.name, lang).text : t('character.create.species_pick')}
      </Button>

      {e24 && species24 && onSpecies24 && (
        <>
          <SpeciesChoices species={e24} value={species24.options} onChange={(options) => onSpecies24({ entry: e24, options })} takenSkills={takenSkills} takenFeats={takenFeats} />
          <div className="rounded-xl border border-dnd-border bg-dnd-surface p-3 text-sm font-body space-y-1">
            <p className="tabular-nums">
              {t('character.create.species_speed')}: {formatLength(speciesSpeed(e24, species24.options), unit)}
            </p>
            <p className="text-dnd-text-muted">
              {visibleTraits(e24, species24.options).map((tr) => tr.name[lang]).join(', ')}
            </p>
            <Pressable
              onClick={() => onSpecies24({ entry: null, options: {} })}
              className="min-h-[44px] text-xs text-dnd-gold-dim underline underline-offset-2"
            >
              {t('character.create.species_clear')}
            </Pressable>
          </div>
        </>
      )}

      {edition === '2014' && race && race.subraces.length > 0 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label={t('character.create.subrace')}>
          {[null, ...race.subraces].map((s) => (
            <Pressable
              key={s?.index ?? 'none'}
              onClick={() => onChoice({ ...choice, sub: s, ...(languageChoices(race, s) === languages.length ? {} : { languages: [] }) })}
              className={`min-h-[44px] px-3 rounded-xl border text-sm font-body font-semibold
                ${sub !== undefined && (sub?.index ?? null) === (s?.index ?? null)
                  ? '!border-dnd-gold bg-dnd-gold/20 text-dnd-gold-bright' : 'border-dnd-border text-dnd-text'}`}
            >
              {s ? localized(s.name, lang).text : t('character.create.subrace_other')}
            </Pressable>
          ))}
        </div>
      )}

      {edition === '2014' && race && (
        <>
          <RacePicks title={t('character.create.ability_choices', { n: picks.length, max: race.ability_choices })} value={picks} max={race.ability_choices ?? 0}
            options={Object.keys(ABBR).filter((k) => !(k in race.ability_bonuses))} label={(k) => `${t(`common.abilities.${ABBR[k]}`)} +1`}
            onChange={(v) => onChoice({ ...choice, picks: v })} />
          <RacePicks title={t('character.create.skill_choices', { n: skills.length, max: race.skill_choices })} value={skills} max={race.skill_choices ?? 0}
            options={SKILL_KEYS} taken={takenSkills} label={(k) => t(`character.skills.${k}`)} onChange={(v) => onChoice({ ...choice, skills: v })} />
          {needsTool(race, sub) && (
            <RacePicks title={t('character.create.tool_choice')} value={choice.tool ? [choice.tool] : []} max={1} options={DWARF_TOOLS}
              label={(k) => toolLabel(k, lang)} onChange={(v) => onChoice({ ...choice, tool: v[0] })} />
          )}
          {wantsCantrip && (
            <RacePicks title={t('character.create.cantrip_choice')} value={choice.cantrip ? [choice.cantrip] : []} max={1} options={cantrips.map((s) => s.index)}
              label={(k) => localized(cantrips.find((s) => s.index === k)!.name, lang).text} onChange={(v) => onChoice({ ...choice, cantrip: v[0] })} />
          )}
          {needsFeat(race) && (
            <div role="group" aria-label={t('character.create.feat_choice')}>
              <p className="mb-1.5 text-xs font-cinzel uppercase tracking-widest text-dnd-gold-dim">{t('character.create.feat_choice')}</p>
              <FeatChoiceList items={featsFor(null, '2014', 'manual', lang)} value={choice.feat ?? ''} ability={choice.featAbility ?? ''}
                onPick={(feat) => onChoice({ ...choice, feat, featAbility: undefined })} onAbility={(featAbility) => onChoice({ ...choice, featAbility: featAbility || undefined })} />
            </div>
          )}
          <RacePicks title={t('character.create.language_choices', { n: languages.length, max: languageChoices(race, sub) })} value={languages} max={languageChoices(race, sub)}
            options={LANGUAGE_KEYS.filter((k) => !race.languages.includes(k))} taken={LANGUAGE_KEYS.filter((k) => takenLanguages.includes(languageName(k, lang)))}
            label={(k) => languageName(k, lang)} onChange={(v) => onChoice({ ...choice, languages: v })} />
        </>
      )}

      {edition === '2014' && race && (
        <div className="rounded-xl border border-dnd-border bg-dnd-surface p-3 text-sm font-body space-y-1">
          <p className="tabular-nums">
            {t('character.create.species_speed')}: {formatLength(sub?.speed_ft ?? race.speed_ft, unit)}
          </p>
          {Object.keys(bonuses).length > 0 && (
            <p>{Object.entries(bonuses).map(([k, v]) => `${t(`common.abilities.${ABBR[k] ?? k}`)} +${v}`).join(' · ')}</p>
          )}
          {[...race.senses, ...(sub?.senses ?? [])].map((s) => (
            <p key={s.type} className="tabular-nums">
              {t(`character.create.sense_${s.type}`)} {formatLength(s.range_ft, unit)}
            </p>
          ))}
          <p className="text-dnd-text-muted">
            {[...race.traits, ...(sub?.traits ?? [])].map((tr) => localized(tr.name, lang).text).join(', ')}
          </p>
          <Pressable
            onClick={() => onChoice({ race: null, sub: null })}
            className="min-h-[44px] text-xs text-dnd-gold-dim underline underline-offset-2"
          >
            {t('character.create.species_clear')}
          </Pressable>
        </div>
      )}

      {!(edition === '2024' ? e24 : race) && (
        <Input
          label={t('character.create.species_free')}
          value={freeText}
          onChange={onFreeText}
          placeholder={t('character.identity.placeholder_race')}
        />
      )}

      {picking && edition === '2014' && (
        <CatalogPicker
          kind="races"
          onClose={() => setPicking(false)}
          onPick={(e) => { onChoice({ race: e as unknown as RaceEntry, sub: undefined }); setPicking(false) }}
        />
      )}
      {picking && edition === '2024' && (
        <CatalogPicker
          kind="species-2024"
          onClose={() => setPicking(false)}
          onPick={(e) => { onSpecies24?.({ entry: e, options: {} }); setPicking(false) }}
        />
      )}
    </div>
  )
}
