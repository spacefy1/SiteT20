"""Poderes e traços raciais próprios: criar, reescrever o texto, restaurar, permissões e convivência com o recálculo."""
import pytest
from werkzeug.datastructures import MultiDict

import db
import motor
import proprios

CSRF = {"csrf": "t"}
ATAQUE = "Ataque Poderoso [JdA]"


def _url(id):
    return f"/ficha/{id}/proprios"


def _habilidades(pagina):
    return pagina.split('id="habilidades"')[1].split("</section>")[0]


@pytest.fixture
def ficha_com_poder(ficha_da_ana):
    from test_motor import PODERES
    db.atualizar_ficha(ficha_da_ana, lambda e: {**e, **PODERES}, motor.calcular)
    return ficha_da_ana


@pytest.fixture
def sem_recalculo(monkeypatch):
    def proibido(*_, **__):
        raise AssertionError("Poderes e traços próprios não deveriam recalcular a planilha")
    monkeypatch.setattr(motor, "calcular", proibido)


# ---- regras (sem banco)
def _f():
    return {"poderes": [{"linha": 5, "opcao": ATAQUE, "nome": "Ataque Poderoso", "pre_requisitos": "For 1.",
                         "regra": "Regra original.", "ativo": True}],
            "raca_detalhe": {"nome": "Anão", "escolhas": [], "tracos": [{"nome": "Duro como Pedra", "texto": "Original."}]}}


def test_criar_exige_nome_e_respeita_limites():
    p = {}
    with pytest.raises(proprios.ErroProprio, match="Dê um nome ao poder"):
        proprios.executar(p, _f(), "poder", "criar", MultiDict({"nome": "  "}))
    with pytest.raises(proprios.ErroProprio, match="Regra: use no máximo 4000"):
        proprios.executar(p, _f(), "poder", "criar", MultiDict({"nome": "X", "regra": "a" * 4001}))
    proprios.executar(p, _f(), "traco", "criar", MultiDict({"nome": " Asas ", "texto": "Voa.\r\nRápido."}))
    assert p["tracos"][0]["nome"] == "Asas" and p["tracos"][0]["texto"] == "Voa.\nRápido."


def test_edicao_guarda_so_o_que_difere_e_some_quando_volta_ao_original():
    p, f = {}, _f()
    form = MultiDict({"chave": ATAQUE, "nome": "Ataque Poderoso", "pre_requisitos": "For 1.", "regra": "Nova regra."})
    proprios.executar(p, f, "poder", "editar", form)
    assert p["edicoes"]["poder"] == {ATAQUE: {"regra": "Nova regra."}}
    form["regra"] = "Regra original."
    assert "nada a guardar" in proprios.executar(p, f, "poder", "editar", form)
    assert p["edicoes"]["poder"] == {}
    with pytest.raises(proprios.ErroProprio, match="não está mais na ficha"):
        proprios.executar(p, f, "poder", "editar", MultiDict({"chave": "Outro [JdA]", "nome": "x"}))


def test_aplicar_mescla_sem_mudar_os_dados_originais():
    f = _f()
    p = {"poderes": [{"id": "a", "nome": "Golpe da Casa", "fonte": "Mestre", "regra": "Bate.", "ativo": False}],
         "tracos": [{"id": "b", "nome": "Asas", "texto": "Voa."}],
         "edicoes": {"poder": {ATAQUE: {"nome": "Ataque Brutal"}}, "traco": {"Duro como Pedra": {"texto": "Novo."}}}}
    g = proprios.aplicar(f, p)
    assert [x["nome"] for x in g["poderes"]] == ["Ataque Brutal", "Golpe da Casa"]
    assert g["poderes"][0]["editado"] and g["poderes"][0]["regra"] == "Regra original."
    criado = g["poderes"][1]
    assert (criado["proprio"], criado["livro"], criado["ativo"], criado["linha"]) == (True, "Mestre", False, None)
    assert [(t["nome"], t["texto"]) for t in g["raca_detalhe"]["tracos"]] == [("Duro como Pedra", "Novo."), ("Asas", "Voa.")]
    assert f == _f()                       # os dados do recálculo ficam intactos
    assert proprios.aplicar(f, {}) is f    # nada próprio: nem copia


def test_orfas_sao_edicoes_de_itens_que_sairam_da_ficha():
    p = {"edicoes": {"poder": {ATAQUE: {"regra": "x"}, "Sumiu [JdA]": {"regra": "y"}}, "traco": {"Asas": {"texto": "z"}}}}
    assert proprios.orfas(_f(), p) == [("poder", "Sumiu [JdA]"), ("traco", "Asas")]


# ---- site
def test_criar_editar_e_apagar_poder_proprio(entrar, ficha_da_ana, sem_recalculo):
    c = entrar("ana")
    r = c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "criar", "nome": "Golpe da Casa",
                                         "fonte": "Mestre", "pre_requisitos": "Luta treinada",
                                         "regra": "Uma vez por cena,\nsoma +2 no dano.", "ativo": ["0", "1"]})
    assert r.status_code == 303 and r.headers["Location"].endswith(f"/ficha/{ficha_da_ana}/editar#secao-proprios")
    item = db.proprios(ficha_da_ana)["poderes"][0]
    assert (item["nome"], item["ativo"]) == ("Golpe da Casa", True)

    habilidades = _habilidades(c.get(f"/ficha/{ficha_da_ana}").get_data(as_text=True))
    assert '<article class="poder proprio">' in habilidades
    assert "<strong>Golpe da Casa</strong> <span class=\"selo\">Próprio</span>" in habilidades
    assert "<b>Pré-requisitos:</b> Luta treinada" in habilidades and "Mestre" in habilidades
    assert "None" not in habilidades

    editor = c.get(f"/ficha/{ficha_da_ana}/editar").get_data(as_text=True)
    assert 'id="secao-proprios"' in editor and 'value="Golpe da Casa"' in editor

    c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "salvar", "id": item["id"],
                                     "nome": "Golpe da Casa", "regra": "Outra.", "ativo": "0"})
    assert db.proprios(ficha_da_ana)["poderes"][0] == {**item, "fonte": None, "pre_requisitos": None,
                                                       "regra": "Outra.", "ativo": False}
    assert '<article class="poder inativo proprio">' in c.get(f"/ficha/{ficha_da_ana}").get_data(as_text=True)

    r = c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "excluir", "id": item["id"]},
               follow_redirects=True)
    assert db.proprios(ficha_da_ana)["poderes"] == []
    assert "Poder Golpe da Casa apagado." in r.get_data(as_text=True)


def test_traco_proprio_aparece_mesmo_sem_raca(entrar, banco):
    entradas = {"PJ!B3": "Sem Raça"}
    ficha = db.salvar(motor.calcular(entradas), db.usuario(login="ana")["id"], entradas)
    c = entrar("ana")
    assert 'id="habilidades"' not in c.get(f"/ficha/{ficha}").get_data(as_text=True)
    c.post(_url(ficha), data={**CSRF, "tipo": "traco", "acao": "criar", "nome": "Asas", "texto": "Voa 9m."})
    habilidades = _habilidades(c.get(f"/ficha/{ficha}").get_data(as_text=True))
    assert '<article class="poder traco proprio">' in habilidades and "Voa 9m." in habilidades
    assert "raca-cab" not in habilidades


def test_reescrever_poder_e_traco_e_restaurar(entrar, ficha_com_poder):
    c = entrar("ana")
    c.post(_url(ficha_com_poder), data={**CSRF, "tipo": "poder", "acao": "editar", "chave": ATAQUE,
                                        "nome": "Ataque Brutal", "pre_requisitos": "For 1.", "regra": "Texto da mesa."})
    c.post(_url(ficha_com_poder), data={**CSRF, "tipo": "traco", "acao": "editar", "chave": "Duro como Pedra",
                                        "nome": "Duro como Pedra", "texto": "Versão da mesa."})
    assert db.proprios(ficha_com_poder)["edicoes"] == {
        "poder": {ATAQUE: {"nome": "Ataque Brutal", "regra": "Texto da mesa."}},
        "traco": {"Duro como Pedra": {"texto": "Versão da mesa."}}}

    habilidades = _habilidades(c.get(f"/ficha/{ficha_com_poder}").get_data(as_text=True))
    assert "<strong>Ataque Brutal</strong> <span class=\"selo\">Texto editado</span>" in habilidades
    assert "Texto da mesa." in habilidades and "Sempre que faz um ataque corpo a corpo" not in habilidades
    assert "Versão da mesa." in habilidades

    # Recalcular pelo editor mantém o texto reescrito; os dados guardados continuam os da planilha
    c.post(f"/ficha/{ficha_com_poder}/editar", data={**CSRF, "PJ!G36": "1"})
    f, _ = db.obter(ficha_com_poder)
    assert f["poderes"][0]["nome"] == "Ataque Poderoso"
    assert "Ataque Brutal" in c.get(f"/ficha/{ficha_com_poder}").get_data(as_text=True)
    assert c.get(f"/ficha/{ficha_com_poder}.json").get_json()["poderes"][0]["nome"] == "Ataque Brutal"

    editor = c.get(f"/ficha/{ficha_com_poder}/editar").get_data(as_text=True)
    assert "Restaurar o texto original" in editor and "<summary>Texto original</summary>" in editor

    c.post(_url(ficha_com_poder), data={**CSRF, "tipo": "poder", "acao": "restaurar", "chave": ATAQUE})
    assert db.proprios(ficha_com_poder)["edicoes"]["poder"] == {}
    assert "Sempre que faz um ataque corpo a corpo" in c.get(f"/ficha/{ficha_com_poder}").get_data(as_text=True)


def test_trocar_de_raca_deixa_a_edicao_orfa(entrar, ficha_da_ana):
    c = entrar("ana")
    c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "traco", "acao": "editar", "chave": "Duro como Pedra",
                                     "nome": "Duro como Pedra", "texto": "Versão da mesa."})
    c.post(f"/ficha/{ficha_da_ana}/editar", data={**CSRF, "PJ!S2": "Elfo"})
    editor = c.get(f"/ficha/{ficha_da_ana}/editar").get_data(as_text=True)
    assert "Edições guardadas sem item na ficha" in editor and "Traço: Duro como Pedra" in editor
    assert "Versão da mesa." not in c.get(f"/ficha/{ficha_da_ana}").get_data(as_text=True)
    c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "traco", "acao": "restaurar", "chave": "Duro como Pedra"})
    assert db.proprios(ficha_da_ana)["edicoes"]["traco"] == {}


def test_erros_nao_gravam(entrar, ficha_da_ana):
    c = entrar("ana")
    r = c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "criar", "nome": ""}, follow_redirects=True)
    assert "Dê um nome ao poder." in r.get_data(as_text=True)
    r = c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "editar", "chave": "Não existe", "nome": "x"},
               follow_redirects=True)
    assert "não está mais na ficha" in r.get_data(as_text=True)
    assert c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "magia", "acao": "criar"}).status_code == 400
    assert c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "apagar-tudo"}).status_code == 400
    assert c.post(_url(ficha_da_ana), data={"tipo": "poder", "acao": "criar", "nome": "X"}).status_code == 400  # sem csrf
    assert db.proprios(ficha_da_ana) == {}


def test_permissoes(entrar, ficha_da_ana):
    dados = {**CSRF, "tipo": "poder", "acao": "criar", "nome": "Intruso"}
    assert entrar("bruno").post(_url(ficha_da_ana), data=dados).status_code == 404
    assert db.proprios(ficha_da_ana) == {}
    assert entrar("mestre").post(_url(ficha_da_ana), data={**dados, "nome": "Dádiva do mestre"}).status_code == 303
    assert db.proprios(ficha_da_ana)["poderes"][0]["nome"] == "Dádiva do mestre"


def test_excluir_ficha_leva_os_proprios(entrar, ficha_da_ana):
    c = entrar("ana")
    c.post(_url(ficha_da_ana), data={**CSRF, "tipo": "poder", "acao": "criar", "nome": "X"})
    c.post(f"/ficha/{ficha_da_ana}/excluir", data={**CSRF, "nome": "Kael"})
    assert db.obter(ficha_da_ana) == (None, None)
