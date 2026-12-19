import { describe, it, expect, vi, afterEach } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '../../utils/renderWithProviders'
import LoreEditorSheet from '@/pages/campaign/LoreEditorSheet'
import type { LoreRead } from '@/types'

const { create, update, list } = vi.hoisted(() => ({ create: vi.fn(), update: vi.fn(), list: vi.fn() }))

vi.mock('@/api/client', () => ({
  api: { lore: { create, update, list } },
  ApiError: class ApiError extends Error { constructor(public status: number, public detail: unknown) { super('x') } },
}))
vi.mock('@/hooks/useToast', () => ({ useToast: () => ({ error: vi.fn() }) }))
vi.mock('react-i18next', async (orig) => {
  const actual = (await orig()) as Record<string, unknown>
  return { ...actual, useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'it' } }) }
})
vi.mock('@/components/ui/Sheet', () => ({
  default: ({ open, children }: { open: boolean; children: React.ReactNode }) => (open ? <div>{children}</div> : null),
}))

afterEach(() => { create.mockReset(); update.mockReset(); list.mockReset(); list.mockResolvedValue([]) })
list.mockResolvedValue([])

const stored: LoreRead = {
  id: 4, title: 'La torre', body: 'Testo', tags: ['luoghi'], has_image: true, has_audio: false,
  revealed: false, revealed_at: null, created_at: '2026-11-01T09:00:00', updated_at: '2026-11-01T09:00:00',
  kind: 'lore', parent_id: null, quest_number: null, quest_status: null, quest_reward: null,
  checklist_public: false, links: [], steps: null, map_id: null,
}
const fileInput = () => document.querySelector('input[type=file][accept^="image"]') as HTMLInputElement

describe('LoreEditorSheet FormData', () => {
  it('crea: titolo, testo, tag JSON e immagine', async () => {
    create.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={null} onClose={() => {}} />)
    await userEvent.type(screen.getAllByRole('textbox')[0], 'Nuova')
    await userEvent.type(screen.getAllByRole('textbox')[1], 'Corpo')
    const img = new File(['x'], 'a.png', { type: 'image/png' })
    await userEvent.upload(fileInput(), img)
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(create).toHaveBeenCalled())
    const [cid, fd] = create.mock.calls[0] as [number, FormData]
    expect(cid).toBe(1)
    expect(fd.get('title')).toBe('Nuova')
    expect(fd.get('body')).toBe('Corpo')
    expect(fd.get('tags')).toBe('[]')
    expect((fd.get('image') as File).name).toBe('a.png')
    expect(fd.has('remove_image')).toBe(false)
  })

  it('modifica: Rimuovi su immagine salvata invia remove_image', async () => {
    update.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={stored} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'campaign.lore.remove_file' }))
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    const [, id, fd] = update.mock.calls[0] as [number, number, FormData]
    expect(id).toBe(4)
    expect(fd.get('remove_image')).toBe('true')
    expect(fd.has('image')).toBe(false)
  })

  it('Rimuovi su un file appena scelto toglie solo la scelta, senza flag', async () => {
    update.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={stored} onClose={() => {}} />)
    await userEvent.upload(fileInput(), new File(['x'], 'b.png', { type: 'image/png' }))
    await userEvent.click(screen.getByRole('button', { name: 'campaign.lore.remove_file' }))
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    const fd = update.mock.calls[0][2] as FormData
    expect(fd.has('image')).toBe(false)
    expect(fd.has('remove_image')).toBe(false)
  })

  it('quest: placeholder col numero, Salva solo con la descrizione', async () => {
    list.mockResolvedValue([{ ...stored, id: 9, kind: 'quest', quest_number: 2 }])
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={null} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('radio', { name: 'campaign.compendium.kind.quest' }))
    await screen.findByPlaceholderText('Quest #3')
    const save = screen.getByRole('button', { name: 'common.save' }) as HTMLButtonElement
    expect(save.disabled).toBe(true)
    await userEvent.type(screen.getAllByRole('textbox')[1], 'Uccidi il drago')
    expect(save.disabled).toBe(false)
  })

  it('npc: mostra "Si trova in"; quest no', async () => {
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={null} onClose={() => {}} />)
    expect(screen.queryByText('campaign.compendium.located_in')).toBeNull()
    await userEvent.click(screen.getByRole('radio', { name: 'campaign.compendium.kind.npc' }))
    expect(screen.getByText('campaign.compendium.located_in')).toBeTruthy()
  })

  it('modifica: cambio tipo avvisa; invia sempre title, body, parent_id e kind (vuoti = svuota)', async () => {
    update.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={{ ...stored, kind: 'npc', parent_id: 7 }} onClose={() => {}} />)
    expect(screen.queryByText('campaign.compendium.kind_change_warning')).toBeNull()
    await userEvent.click(screen.getByRole('radio', { name: 'campaign.compendium.kind.loot' }))
    expect(screen.getByText('campaign.compendium.kind_change_warning')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    const fd = update.mock.calls[0][2] as FormData
    expect(fd.get('kind')).toBe('loot')
    expect(fd.get('title')).toBe('La torre')
    expect(fd.get('body')).toBe('Testo')
    expect(fd.get('parent_id')).toBe('7')
  })

  it('modifica: togliere il luogo invia parent_id vuoto', async () => {
    list.mockResolvedValue([{ ...stored, id: 7, title: 'Regno', kind: 'place' }])
    update.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={{ ...stored, kind: 'npc', parent_id: 7 }} onClose={() => {}} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Regno' }))
    await userEvent.click(screen.getByRole('radio', { name: 'campaign.compendium.nowhere' }))
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    expect((update.mock.calls[0][2] as FormData).get('parent_id')).toBe('')
  })

  it('modifica: svuotare la ricompensa invia quest_reward vuoto', async () => {
    update.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={{ ...stored, kind: 'quest', quest_reward: 'Oro' }} onClose={() => {}} />)
    await userEvent.clear(screen.getByDisplayValue('Oro'))
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(update).toHaveBeenCalled())
    expect((update.mock.calls[0][2] as FormData).get('quest_reward')).toBe('')
  })

  it('crea: parent_id e quest_reward vuoti sono omessi', async () => {
    create.mockResolvedValue(stored)
    renderWithProviders(<LoreEditorSheet open campaignId={1} lore={null} onClose={() => {}} />)
    await userEvent.click(screen.getByRole('radio', { name: 'campaign.compendium.kind.quest' }))
    await userEvent.type(screen.getAllByRole('textbox')[1], 'Uccidi il drago')
    await userEvent.click(screen.getByRole('button', { name: 'common.save' }))
    await waitFor(() => expect(create).toHaveBeenCalled())
    const fd = create.mock.calls[0][1] as FormData
    expect(fd.has('parent_id')).toBe(false)
    expect(fd.has('quest_reward')).toBe(false)
  })
})
