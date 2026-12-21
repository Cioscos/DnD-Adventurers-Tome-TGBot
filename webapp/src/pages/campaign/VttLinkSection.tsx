import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Copy, Link2, Unlink } from 'lucide-react'
import Button from '@/components/ui/Button'
import SectionDivider from '@/components/ui/SectionDivider'
import ConfirmSheet from '@/components/ui/ConfirmSheet'
import { api } from '@/api/client'
import { haptic } from '@/auth/telegram'
import { useToast } from '@/hooks/useToast'
import { notifyMutationError } from '@/lib/mutationError'
import { formatAbsolute } from '@/lib/relativeTime'

/** Solo per il master: collega la campagna al tavolo virtuale con un codice monouso di 10 minuti. */
export default function VttLinkSection({ campaignId }: { campaignId: number }) {
  const { t, i18n } = useTranslation()
  const qc = useQueryClient()
  const toast = useToast()
  const locale = i18n.language === 'en' ? 'en' : 'it'
  const [confirming, setConfirming] = useState(false)
  const key = ['vtt-link', campaignId]
  const { data } = useQuery({ queryKey: key, queryFn: () => api.campaigns.vttLink.status(campaignId) })
  const code = useMutation({
    mutationFn: () => api.campaigns.vttLink.newCode(campaignId),
    onSuccess: (s) => qc.setQueryData(key, s),
    onError: notifyMutationError,
  })
  const unlink = useMutation({
    mutationFn: () => api.campaigns.vttLink.unlink(campaignId),
    onSuccess: () => { setConfirming(false); qc.invalidateQueries({ queryKey: key }) },
    onError: (err) => { setConfirming(false); notifyMutationError(err) },
  })
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      haptic.light()
      toast.success(t('campaign.code_copied'), { duration: 1500 })
    } catch {
      haptic.error()
    }
  }
  if (!data) return null

  return (
    <>
      <SectionDivider>{t('campaign.vtt.title')}</SectionDivider>
      <div className="px-1 text-center">
        {data.linked ? (
          <>
            <p className="text-sm text-dnd-text">{t('campaign.vtt.linked_since', { date: formatAbsolute(data.linked_at!, locale) })}</p>
            <p className="mt-1 text-xs text-dnd-text-muted">
              {data.last_ok_at ? t('campaign.vtt.last_ok', { date: formatAbsolute(data.last_ok_at, locale) }) : t('campaign.vtt.never_sent')}
            </p>
            {data.last_error && <p className="mt-1 text-xs text-dnd-crimson-bright">{t('campaign.vtt.last_error', { error: data.last_error })}</p>}
            <div className="mt-3 flex justify-center">
              <Button variant="secondary" size="sm" icon={<Unlink size={14} />} onClick={() => setConfirming(true)}>
                {t('campaign.vtt.unlink')}
              </Button>
            </div>
          </>
        ) : data.code ? (
          <>
            <p className="font-display font-bold text-2xl text-dnd-gold-bright tracking-[0.2em] tabular-nums">{data.code}</p>
            <p className="mt-1 text-xs text-dnd-text-muted">
              {t('campaign.vtt.expires', { date: formatAbsolute(data.code_expires_at!, locale) })}
            </p>
            <p className="mt-2 text-sm text-dnd-text">{t('campaign.vtt.instructions')}</p>
            <div className="mt-3 flex flex-wrap justify-center gap-2">
              <Button variant="secondary" size="sm" icon={<Copy size={14} />} onClick={() => copy(data.code!)}>{t('common.copy')}</Button>
              <Button variant="secondary" size="sm" icon={<Link2 size={14} />} loading={code.isPending} onClick={() => code.mutate()}>
                {t('campaign.vtt.new_code')}
              </Button>
            </div>
          </>
        ) : (
          <Button variant="secondary" size="sm" icon={<Link2 size={14} />} loading={code.isPending} onClick={() => code.mutate()}>
            {t('campaign.vtt.link')}
          </Button>
        )}
      </div>
      <ConfirmSheet
        open={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={() => unlink.mutate()}
        loading={unlink.isPending}
        title={t('campaign.vtt.unlink_title')}
        body={t('campaign.vtt.unlink_body')}
        confirmLabel={t('campaign.vtt.unlink')}
      />
    </>
  )
}
