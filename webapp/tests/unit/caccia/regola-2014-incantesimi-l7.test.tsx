import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type React from 'react'
import DeadState from '@/pages/hp/DeadState'

vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }) }
})
vi.mock('@/auth/telegram', () => ({ haptic: new Proxy({}, { get: () => () => {} }) }))
vi.mock('@/components/ui/ConfirmSheet', async () => {
  const R = await import('react')
  return {
    default: (p: { open: boolean; onConfirm: () => void; body?: React.ReactNode }) =>
      p.open ? R.createElement('div', null, p.body, R.createElement('button', { onClick: p.onConfirm }, 'cs-confirm')) : null,
  }
})

describe('caccia: regola 2014 incantesimi L7', () => {
  // caccia: {"id": "CB-5051", "fonte": "2014 · Incantesimi · Resurrezione · pag. 270", "zona": "regola:2014/incantesimi-M-R", "voce": "regola", "copre": ["carta:2014/spells.md#Resurrezione", "route:/char/:id/hp"]}
  it('dalla scheda del morto si sceglie Resurrezione e la rianimazione la manda al server', async () => {
    const onRevive = vi.fn()
    render(<DeadState cause="death_saves" onRevive={onRevive} reviving={false} />)
    await userEvent.click(screen.getByRole('button', { name: 'character.death_saves.revive' }))
    expect(screen.getByText('character.death_saves.revive_way_body.none')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'character.death_saves.revive_way.resurrection' }))
    expect(screen.getByText('character.death_saves.revive_way_body.resurrection')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'cs-confirm' }))
    expect(onRevive).toHaveBeenCalledWith('resurrection')
  })
})
