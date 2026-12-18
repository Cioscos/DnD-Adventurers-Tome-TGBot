"""Controlli della zona regola:2014/razze (seconda parte): sottorazze mancanti e tratti con effetto sui tiri (pag. 17-43).

Come ``test_cb_regola_2014_razze.py``: il corpo di creazione è quello del wizard (``_specie``, che ora manda anche l'indice
della razza o sottorazza, ``key``), da cui il server ricava i tratti del motore (``core/rules/catalog/species_2014.py``).
"""
import json
from pathlib import Path

import pytest

from tests.caccia.test_cb_regola_2014_razze import _RAZZE, _crea, _scheda, _specie

_ROOT = Path(__file__).resolve().parents[2]


_s = _specie


async def _pg(client, indice, sotto=None, livello=1, classe="fighter", **punteggi) -> int:
    pg = await _crea(client, species=_s(indice, sotto), ability_scores={a: 10 for a in ("strength", "dexterity", "constitution",
                     "intelligence", "wisdom", "charisma")} | punteggi, initial_class={"class_name": classe, "level": livello})
    return pg["id"]


async def _arma(client, cid, nome="Spadone", tipo="melee", dado="1d12", equip="main_hand", **meta) -> int:
    meta = {"damage_dice": dado, "weapon_type": tipo, "properties": [], **meta}
    r = await client.post(f"/characters/{cid}/items", json={"name": nome, "item_type": "weapon", "item_metadata": meta})
    assert r.status_code == 201, r.text
    wid = max(i["id"] for i in r.json()["items"] if i["name"] == nome)
    r = await client.patch(f"/characters/{cid}/items/{wid}", json={"is_equipped": True, "equipment_slot": equip})
    assert r.status_code == 200, r.text
    return wid


async def _attacca(client, cid, wid, die, **corpo) -> dict:
    r = await client.post(f"/characters/{cid}/items/{wid}/attack", json={"die": die, "confirm_extra_attack": True, **corpo})
    assert r.status_code == 200, r.text
    return r.json()


async def _opzioni(client, cid, tiro, **query) -> list[str]:
    r = await client.get(f"/characters/{cid}/roll-options", params={"roll": tiro, **query})
    assert r.status_code == 200, r.text
    return [o["key"] for o in r.json()]


async def _riga(client, cid, chiave) -> dict | None:
    return next((a for a in (await _scheda(client, cid))["abilities"] if a["feature_key"] == chiave), None)


async def _incantesimi(client, cid) -> dict[str, dict]:
    return {s["srd_index"]: s for s in (await client.get(f"/characters/{cid}/spells")).json() if s.get("srd_index")}


# ---------------------------------------------------------------------------
# Sottorazze che mancavano dal catalogo
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-5114", fonte="2014 · Razze · Elfo dei Boschi, Elfo Oscuro (pag. 22), Halfling Tozzo (pag. 25), Nano delle Montagne (pag. 28), Gnomo delle Foreste (pag. 37): la sottorazza è nel catalogo con i suoi valori",
                    zona="regola:2014/razze", voce="normale",
                    copre=["carta:2014/races.md#Elfo dei Boschi / Wood Elf (pag. 22)", "carta:2014/races.md#Elfo Oscuro (Drow) / Dark Elf (Drow) (pag. 22)",
                           "carta:2014/races.md#Halfling Tozzo / Stout Halfling (pag. 25)", "carta:2014/races.md#Nano delle Montagne / Mountain Dwarf (pag. 28)",
                           "carta:2014/races.md#Gnomo delle Foreste / Forest Gnome (pag. 37)", "POST /characters", "GET /characters/{char_id}"])
@pytest.mark.parametrize("indice,sotto,punteggi,velocita,buio", [
    ("elf", "wood-elf", {"dex": 2, "wis": 1}, 35, 60), ("elf", "drow", {"dex": 2, "cha": 1}, 30, 120),
    ("halfling", "stout-halfling", {"dex": 2, "con": 1}, 25, None), ("dwarf", "mountain-dwarf", {"con": 2, "str": 2}, 25, 60),
    ("gnome", "forest-gnome", {"int": 2, "dex": 1}, 25, 60)])
async def test_le_sottorazze_aggiunte_hanno_aumenti_velocita_e_scurovisione_del_manuale(client, indice, sotto, punteggi, velocita, buio):
    specie = _s(indice, sotto)
    assert (specie["ability_bonuses"], specie["speed_ft"]) == (punteggi, velocita)
    pg = await _crea(client, species=specie, ability_scores={a: 10 for a in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")})
    assert {s["name"][:3]: s["value"] - 10 for s in pg["ability_scores"] if s["value"] != 10} == punteggi
    assert pg["speed"] == velocita
    assert next((s["range_ft"] for s in (pg["settings"] or {}).get("senses") or [] if s["type"] == "darkvision"), None) == buio


@pytest.mark.caccia(id="CB-5115", fonte="2014 · Razze · Elfo dei Boschi/Oscuro: armi elfiche e drow (pag. 21-22); Halfling Tozzo: resistenza al veleno (pag. 25); Nano delle Montagne: armature leggere e medie (pag. 28)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Elfo dei Boschi / Wood Elf (pag. 22)", "carta:2014/races.md#Elfo Oscuro (Drow) / Dark Elf (Drow) (pag. 22)",
                           "carta:2014/races.md#Halfling Tozzo / Stout Halfling (pag. 25)", "carta:2014/races.md#Nano delle Montagne / Mountain Dwarf (pag. 28)",
                           "POST /characters", "GET /characters/{char_id}"])
async def test_le_competenze_e_le_resistenze_fisse_delle_nuove_sottorazze_arrivano_sulla_scheda(client):
    mago = {"classe": "wizard"}  # nessuna competenza di classe nelle armi o armature che il test guarda
    boschi = await _scheda(client, await _pg(client, "elf", "wood-elf", **mago))
    drow = await _scheda(client, await _pg(client, "elf", "drow", **mago))
    tozzo = await _scheda(client, await _pg(client, "halfling", "stout-halfling", **mago))
    montagne = await _scheda(client, await _pg(client, "dwarf", "mountain-dwarf", **mago))
    armi = lambda c: {w.lower() for w in c["general_proficiencies"]["weapons"]}  # noqa: E731
    assert {"spada lunga", "spada corta", "arco corto", "arco lungo"} <= armi(boschi)
    assert {"stocco", "spada corta", "balestra a mano"} <= armi(drow) and "spada lunga" not in armi(drow)
    assert tozzo["computed"]["resistances"] == ["poison"] and tozzo["settings"]["roll_notes"]["save.constitution"]
    assert {"armature leggere", "armature medie"} <= {a.lower() for a in montagne["general_proficiencies"]["armor"]}
    assert not {a.lower() for a in boschi["general_proficiencies"]["armor"]} & {"armature medie"}


@pytest.mark.caccia(id="CB-5116", fonte="2014 · Razze · Dragonide, Discendenza Draconica: resistenza e arma a soffio per colore del drago (pag. 34)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Discendenza Draconica / Draconic Ancestry - tabella (pag. 34)", "carta:2014/races.md#Dragonide / Dragonborn (pag. 34)",
                           "POST /characters", "GET /characters/{char_id}"])
@pytest.mark.parametrize("colore,tipo", [("silver", "cold"), ("white", "cold"), ("blue", "lightning"), ("bronze", "lightning"), ("black", "acid"),
                                         ("gold", "fire"), ("brass", "fire"), ("copper", "acid"), ("red", "fire"), ("green", "poison")])
async def test_il_dragonide_ha_la_resistenza_del_colore_scelto(client, colore, tipo):
    scheda = await _scheda(client, await _pg(client, "dragonborn", f"dragonborn-{colore}"))
    assert scheda["computed"]["resistances"] == [tipo]
    assert scheda["race"].lower().endswith(("argento", "bianco", "blu", "bronzo", "nero", "oro", "ottone", "rame", "rosso", "verde"))


@pytest.mark.caccia(id="CB-5117", fonte="2014 · Razze · Dragonide, Arma a Soffio: 2d6 che sale a 3d6, 4d6, 5d6 ai livelli 6, 11, 16; CD 8 + Cos + competenza; una volta per riposo breve o lungo (pag. 34)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Dragonide / Dragonborn (pag. 34)", "carta:2014/races.md#Discendenza Draconica / Draconic Ancestry - tabella (pag. 34)",
                           "POST /characters", "POST /characters/{char_id}/features/{feature_key}/use", "POST /characters/{char_id}/rest"])
@pytest.mark.parametrize("livello,dadi", [(1, 2), (5, 2), (6, 3), (11, 4), (16, 5)])
async def test_arma_a_soffio_2014_scala_col_livello_e_torna_con_il_riposo_breve(client, livello, dadi):
    cid = await _pg(client, "dragonborn", "dragonborn-blue", livello, constitution=14)  # Cos 14 +0 di razza: +2
    chiave = "species.2014_dragonborn_breath_weapon"
    riga = await _riga(client, cid, chiave)
    assert (riga["max_uses"], riga["restoration_type"], riga["action_type"]) == (1, "short_rest", "action")
    r = await client.post(f"/characters/{cid}/features/{chiave}/use", json={})
    assert r.status_code == 200, r.text
    assert len(r.json()["rolls"]) == dadi and all(1 <= x <= 6 for x in r.json()["rolls"])
    testo = r.json()["message"]["it"]
    pb = 2 + (livello - 1) // 4
    assert f"CD {8 + 2 + pb}" in testo and "linea" in testo and "Destrezza" in testo and "lightning" in testo  # drago blu: linea, TS Des
    assert (await client.post(f"/characters/{cid}/features/{chiave}/use", json={})).status_code == 409  # un solo uso
    assert (await client.post(f"/characters/{cid}/rest", json={"rest_type": "short"})).status_code == 200
    assert (await _riga(client, cid, chiave))["uses"] == 1


@pytest.mark.caccia(id="CB-5118", fonte="2014 · Razze · Dragonide, arma a soffio dei draghi d'oro e d'argento: cono di 4,5 m e TS (pag. 34)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Discendenza Draconica / Draconic Ancestry - tabella (pag. 34)", "POST /characters/{char_id}/features/{feature_key}/use"])
@pytest.mark.parametrize("colore,forma,tiro", [("gold", "cono", "Destrezza"), ("silver", "cono", "Costituzione"), ("copper", "linea", "Destrezza"), ("green", "cono", "Costituzione")])
async def test_forma_e_tiro_salvezza_dell_arma_a_soffio_seguono_il_colore(client, colore, forma, tiro):
    cid = await _pg(client, "dragonborn", f"dragonborn-{colore}")
    r = await client.post(f"/characters/{cid}/features/species.2014_dragonborn_breath_weapon/use", json={})
    assert r.status_code == 200, r.text
    assert forma in r.json()["message"]["it"] and f"TS {tiro}" in r.json()["message"]["it"]


# ---------------------------------------------------------------------------
# Mezzorco e Halfling
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-5119", fonte="2014 · Razze · Mezzorco, Attacchi Selvaggi: un dado di danno dell'arma in più al critico con un'arma da mischia (pag. 41)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Mezzorco / Half-Orc (pag. 41)", "POST /characters", "POST /characters/{char_id}/items/{item_id}/attack"])
async def test_attacchi_selvaggi_del_mezzorco_aggiungono_un_dado_solo_al_critico_in_mischia(client):
    orco = await _pg(client, "half-orc", strength=16)
    umano = await _pg(client, "human", strength=16)
    spada = {c: await _arma(client, c) for c in (orco, umano)}
    assert len((await _attacca(client, orco, spada[orco], 20))["damage_rolls"]) == 3  # 2d12 del critico e uno in più
    assert len((await _attacca(client, umano, spada[umano], 20))["damage_rolls"]) == 2
    assert len((await _attacca(client, orco, spada[orco], 10))["damage_rolls"]) == 1  # senza critico nessun dado in più
    arco = await _arma(client, orco, "Arco", "ranged", "1d8")
    assert len((await _attacca(client, orco, arco, 20))["damage_rolls"]) == 2  # a distanza no
    ascia = await _arma(client, orco, "Accetta", "melee", "1d6", properties=["thrown"])
    assert len((await _attacca(client, orco, ascia, 20, attack_mode="thrown"))["damage_rolls"]) == 2  # lanciata è un attacco a distanza


@pytest.mark.caccia(id="CB-5120", fonte="2014 · Razze · Mezzorco, Tenacia Implacabile: a 0 PF senza morire sul colpo resta a 1 PF, una volta per riposo lungo (pag. 41)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Mezzorco / Half-Orc (pag. 41)", "POST /characters", "PATCH /characters/{char_id}/hp", "POST /characters/{char_id}/rest"])
async def test_tenacia_implacabile_del_mezzorco_tiene_a_un_pf_una_volta_per_riposo_lungo(client):
    cid = await _pg(client, "half-orc")
    chiave = "species.2014_half_orc_relentless_endurance"
    assert ((r := await _riga(client, cid, chiave))["max_uses"], r["restoration_type"]) == (1, "long_rest")
    pf = (await _scheda(client, cid))["current_hit_points"]
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": pf, "options": [chiave]})
    assert r.status_code == 200, r.text
    assert (await _scheda(client, cid))["current_hit_points"] == 1 and (await _riga(client, cid, chiave))["uses"] == 0
    r = await client.patch(f"/characters/{cid}/hp", json={"op": "damage", "value": 5, "options": [chiave]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "option_unavailable"  # un solo uso


@pytest.mark.caccia(id="CB-5121", fonte="2014 · Razze · Halfling, Fortunato: con un 1 naturale a un attacco, una prova o un TS ritira il d20 e usa il nuovo risultato (pag. 25)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Halfling / Halfling - tratti base (pag. 25)", "POST /characters",
                           "POST /characters/{char_id}/saving_throws/{ability}/roll", "POST /characters/{char_id}/last-roll/options"])
@pytest.mark.parametrize("sotto", [None, "lightfoot-halfling", "stout-halfling"])
async def test_fortunato_del_halfling_offre_il_ritiro_solo_dopo_un_1_naturale(client, sotto):
    cid = await _pg(client, "halfling", sotto)
    chiave = "species.2014_halfling_lucky"
    r = await client.post(f"/characters/{cid}/saving_throws/wisdom/roll", json={"die": 1})
    assert r.status_code == 200, r.text
    primo = r.json()
    assert chiave in await _opzioni(client, cid, "save", ability="wisdom")
    r = await client.post(f"/characters/{cid}/last-roll/options", json={"options": [chiave], "dice": [15]})
    assert r.status_code == 200, r.text
    assert r.json()["die"] == 15 and r.json()["total"] == primo["total"] + 14
    assert (await client.post(f"/characters/{cid}/last-roll/options", json={"options": [chiave], "dice": [1]})).status_code == 409
    assert (await client.post(f"/characters/{cid}/saving_throws/wisdom/roll", json={"die": 2})).status_code == 200
    assert chiave not in await _opzioni(client, cid, "save", ability="wisdom")


@pytest.mark.caccia(id="CB-5122", fonte="2014 · Razze · Fortunato è dell'Halfling (pag. 25) e non di un'altra razza; il 2024 ha la sua specie (pag. 193)",
                    zona="regola:2014/razze", voce="edizioni",
                    copre=["carta:2014/races.md#Halfling / Halfling - tratti base (pag. 25)", "POST /characters", "GET /characters/{char_id}/roll-options"])
async def test_i_tratti_del_motore_2014_non_valgono_per_altre_razze_ne_per_un_pg_2024(client):
    umano = await _pg(client, "human")
    assert await _riga(client, umano, "species.2014_halfling_lucky") is None
    await client.post(f"/characters/{umano}/saving_throws/wisdom/roll", json={"die": 1})
    assert "species.2014_halfling_lucky" not in await _opzioni(client, umano, "save", ability="wisdom")
    orco = await _pg(client, "half-orc")
    r = await client.patch(f"/characters/{orco}", json={"rules_edition": "2024"})
    assert r.status_code == 200, r.text
    assert await _riga(client, orco, "species.2014_half_orc_relentless_endurance") is None  # il 2024 ha le sue specie


# ---------------------------------------------------------------------------
# Incantesimi di razza
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-5123", fonte="2014 · Razze · Tiefling, Eredità Infernale: taumaturgia, dal 3° intimorire infernale, dal 5° oscurità, una volta per riposo lungo (pag. 43)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Tiefling / Tiefling (pag. 43)", "POST /characters", "GET /characters/{char_id}/spells"])
@pytest.mark.parametrize("livello,attesi", [(1, {"thaumaturgy"}), (2, {"thaumaturgy"}), (3, {"thaumaturgy", "hellish-rebuke"}),
                                            (5, {"thaumaturgy", "hellish-rebuke", "darkness"})])
async def test_eredita_infernale_del_tiefling_da_gli_incantesimi_per_livello(client, livello, attesi):
    cid = await _pg(client, "tiefling", None, livello, charisma=16)
    incantesimi = await _incantesimi(client, cid)
    assert set(incantesimi) == attesi
    assert all(s["always_prepared"] for s in incantesimi.values())
    if livello >= 3:
        assert incantesimi["hellish-rebuke"]["pact_cast"]["uses_left"] == 1
        assert incantesimi["hellish-rebuke"]["save_dc"] == 8 + 4 + (2 if livello < 5 else 3)  # Carisma 16 + 2 di razza = 18: +4
    if livello >= 5:
        r = await client.post(f"/characters/{cid}/spells/{incantesimi['darkness']['id']}/use", json={"free_cast": True})
        assert r.status_code == 200, r.text
        assert (await _incantesimi(client, cid))["darkness"]["pact_cast"]["uses_left"] == 0


@pytest.mark.caccia(id="CB-5124", fonte="2014 · Razze · Elfo Oscuro, Magia Drow: luci danzanti, dal 3° fuoco fatato, dal 5° oscurità, con Carisma (pag. 22); Gnomo delle Foreste: illusione minore con Intelligenza (pag. 37)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Elfo Oscuro (Drow) / Dark Elf (Drow) (pag. 22)", "carta:2014/races.md#Gnomo delle Foreste / Forest Gnome (pag. 37)",
                           "POST /characters", "GET /characters/{char_id}/spells"])
async def test_incantesimi_di_razza_di_drow_e_gnomo_delle_foreste(client):
    drow = await _pg(client, "elf", "drow", 5, charisma=16)
    assert set(await _incantesimi(client, drow)) == {"dancing-lights", "faerie-fire", "darkness"}
    basso = await _pg(client, "elf", "drow", 2)
    assert set(await _incantesimi(client, basso)) == {"dancing-lights"}
    gnomo = await _pg(client, "gnome", "forest-gnome", 1)
    assert set(await _incantesimi(client, gnomo)) == {"minor-illusion"}
    roccia = await _pg(client, "gnome", "rock-gnome", 1)
    assert await _incantesimi(client, roccia) == {}


@pytest.mark.caccia(id="CB-5125", fonte="2014 · Razze · Elfo Oscuro, Sensibilità alla Luce del Sole: svantaggio ai tiri per colpire e a Percezione alla luce piena (pag. 22)",
                    zona="regola:2014/razze", voce="regola",
                    copre=["carta:2014/races.md#Elfo Oscuro (Drow) / Dark Elf (Drow) (pag. 22)", "POST /characters", "GET /characters/{char_id}/roll-options"])
async def test_sensibilita_alla_luce_solare_del_drow_offre_lo_svantaggio_su_attacchi_e_percezione(client):
    chiave = "species.2014_drow_sunlight_sensitivity"
    drow = await _pg(client, "elf", "drow")
    assert chiave in await _opzioni(client, drow, "attack")
    assert chiave in await _opzioni(client, drow, "skill", skill="perception")
    assert chiave not in await _opzioni(client, drow, "skill", skill="stealth")
    assert chiave not in await _opzioni(client, await _pg(client, "elf", "high-elf"), "attack")


# ---------------------------------------------------------------------------
# Scelte della creazione e persistenza
# ---------------------------------------------------------------------------

@pytest.mark.caccia(id="CB-5126", fonte="2014 · Razze · Umano e Elfo Alto: un linguaggio extra a scelta (pag. 21, 31); Umano variante: due punteggi +1, un'abilità, un talento (pag. 31)",
                    zona="regola:2014/razze", voce="limiti",
                    copre=["carta:2014/races.md#Umano / Human (pag. 31)", "carta:2014/races.md#Elfo Alto / High Elf (pag. 21)",
                           "carta:2014/races.md#Tratti Umani Alternativi / Variant Human Traits (pag. 31)"])
def test_il_catalogo_chiede_le_scelte_di_linguaggio_abilita_e_punteggi_della_carta():
    razze = {r["index"]: r for r in _RAZZE}
    assert razze["human"]["language_choices"] == 1 and razze["human"]["ability_bonuses"] == {k: 1 for k in ("str", "dex", "con", "int", "wis", "cha")}
    alto = next(s for s in razze["elf"]["subraces"] if s["index"] == "high-elf")
    assert alto["language_choices"] == 1
    variante = razze["variant-human"]
    assert (variante["ability_bonuses"], variante["ability_choices"], variante["skill_choices"], variante["language_choices"]) == ({}, 2, 1, 1)
    assert not any("language_choices" in s for r in _RAZZE for s in r["subraces"] if s["index"] != "high-elf")


@pytest.mark.caccia(id="CB-5127", fonte="2014 · Razze · Mezzorco (pag. 41): i tratti del motore restano dopo esportazione, importazione e duplicazione",
                    zona="regola:2014/razze", voce="persistenza",
                    copre=["carta:2014/races.md#Mezzorco / Half-Orc (pag. 41)", "POST /characters", "GET /characters/{char_id}/export",
                           "POST /characters/import", "POST /characters/{char_id}/duplicate"])
async def test_i_tratti_del_motore_della_razza_2014_sopravvivono_a_export_import_e_duplica(client):
    cid = await _pg(client, "half-orc", strength=16)
    dati = (await client.get(f"/characters/{cid}/export")).json()
    nuovo = (await client.post("/characters/import", json=dati)).json()
    dup = (await client.post(f"/characters/{cid}/duplicate")).json()
    for copia in (nuovo, dup):
        assert await _riga(client, copia["id"], "species.2014_half_orc_relentless_endurance") is not None
        spada = await _arma(client, copia["id"])
        assert len((await _attacca(client, copia["id"], spada, 20))["damage_rolls"]) == 3
