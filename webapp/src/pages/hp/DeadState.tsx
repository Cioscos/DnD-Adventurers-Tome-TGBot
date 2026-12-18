import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { GiSkullCrossedBones as Skull, GiHeartPlus as Heart } from 'react-icons/gi'
import Surface from '@/components/ui/Surface'
import Button from '@/components/ui/Button'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import FilterChip from '@/components/ui/FilterChip'

/** Come torna in vita: senza incantesimo (1 PF), Rianimare Morti (1 PF, -4 ai d20), Resurrezione (tutti i PF, -4 ai d20)
 *  o Resurrezione Pura (tutti i PF, nessuna penalità). */
export type ReviveSpell = 'raise-dead' | 'resurrection' | 'true-resurrection'
const REVIVE_WAYS: Array<ReviveSpell | null> = [null, 'raise-dead', 'resurrection', 'true-resurrection']

interface DeadStateProps {
  cause: 'death_saves' | 'massive_damage'
  onRevive: (spell: ReviveSpell | null) => void
  reviving: boolean
}

export default function DeadState({ cause, onRevive, reviving }: DeadStateProps) {
  const { t } = useTranslation()
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [spell, setSpell] = useState<ReviveSpell | null>(null)

  const causeKey = cause === 'death_saves'
    ? 'character.death_saves.cause_death_saves'
    : 'character.death_saves.cause_massive_damage'

  return (
    <Surface variant="ember" ornamented>
      <div className="flex flex-col items-center gap-4 text-center">
        <Skull size={56} className="text-dnd-crimson-bright" />
        <div className="flex flex-col gap-1">
          <h3 className="font-display font-black text-dnd-crimson-bright text-2xl uppercase tracking-[0.15em]">
            {t('character.death_saves.dead_title')}
          </h3>
          <p className="text-sm font-body text-dnd-text-muted">
            {t(causeKey)}
          </p>
        </div>
        <Button
          variant="primary"
          size="lg"
          fullWidth
          onClick={() => setConfirmOpen(true)}
          loading={reviving}
          icon={<Heart size={18} />}
          haptic="success"
        >
          {t('character.death_saves.revive')}
        </Button>
      </div>

      <ConfirmSheet
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={() => {
          setConfirmOpen(false)
          onRevive(spell)
        }}
        title={t('character.death_saves.revive_confirm_title')}
        body={
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap justify-center gap-2">
              {REVIVE_WAYS.map((way) => (
                <FilterChip
                  key={way ?? 'none'}
                  tone="arcane"
                  selected={spell === way}
                  onToggle={() => setSpell(way)}
                  label={t(`character.death_saves.revive_way.${way ?? 'none'}`)}
                />
              ))}
            </div>
            <p>{t(`character.death_saves.revive_way_body.${spell ?? 'none'}`)}</p>
          </div>
        }
        confirmLabel={t('character.death_saves.revive')}
        cancelLabel={t('common.cancel')}
        confirmVariant="primary"
        loading={reviving}
      />
    </Surface>
  )
}
