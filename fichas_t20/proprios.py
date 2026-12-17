"""Poderes e traços raciais próprios de cada ficha: os que o jogador cria e o texto reescrito dos que vêm da planilha.

Só texto: não entram no recálculo (bônus numéricos continuam na seção Ajustes do editor) nem na
planilha baixada. Ficam numa coluna própria da ficha (`fichas.proprios`) e são aplicados aos dados
na hora de mostrar, então recalcular ou substituir a planilha não os apaga.

Formato guardado:
    {"poderes": [{"id", "nome", "fonte", "pre_requisitos", "regra", "ativo"}],
     "tracos":  [{"id", "nome", "texto"}],
     "edicoes": {"poder": {opção do catálogo: {"nome", "pre_requisitos", "regra"}},
                 "traco": {nome original do traço: {"nome", "texto"}}}}
Uma edição guarda só os campos que diferem do original; sem diferença nenhuma, ela some.
"""
import secrets

TIPOS = ("poder", "traco")
LISTA = {"poder": "poderes", "traco": "tracos"}
CRIADOS = {"poder": ("nome", "fonte", "pre_requisitos", "regra"), "traco": ("nome", "texto")}
EDITAVEIS = {"poder": ("nome", "pre_requisitos", "regra"), "traco": ("nome", "texto")}
LIMITES = {"nome": 120, "fonte": 120, "pre_requisitos": 500, "regra": 4000, "texto": 4000}
ROTULOS = {"nome": "Nome", "fonte": "Fonte", "pre_requisitos": "Pré-requisitos", "regra": "Regra",
           "texto": "Descrição"}
NOME = {"poder": "poder", "traco": "traço"}
MAXIMO = 100   # itens criados de cada tipo


class ErroProprio(ValueError):
    pass


def completar(p):
    """Garante todas as chaves (fichas sem nada próprio guardam {}). Muda e devolve o próprio dict."""
    p.setdefault("poderes", [])
    p.setdefault("tracos", [])
    edicoes = p.setdefault("edicoes", {})
    for tipo in TIPOS:
        edicoes.setdefault(tipo, {})
    return p


def _texto(v):
    """Como os textos da planilha chegam aos dados: sem espaços nas pontas e vazio = None."""
    if v is None:
        return None
    v = str(v).replace("\r\n", "\n").replace("\xad", "").strip()
    return v or None


def _ler(form, tipo, campos):
    item = {}
    for campo in campos:
        v = _texto(form.get(campo))
        if v and len(v) > LIMITES[campo]:
            raise ErroProprio(f"{ROTULOS[campo]}: use no máximo {LIMITES[campo]} caracteres.")
        item[campo] = v
    if not item["nome"]:
        raise ErroProprio(f"Dê um nome ao {NOME[tipo]}.")
    if tipo == "poder" and "fonte" in campos:
        item["ativo"] = (form.getlist("ativo") or ["0"])[-1] == "1"  # caixa de marcar manda "0" e depois "1"
    return item


def _criado(p, tipo, id):
    item = next((x for x in p[LISTA[tipo]] if x["id"] == id), None)
    if item is None:
        raise ErroProprio(f"Este {NOME[tipo]} não existe mais. Recarregue o editor.")
    return item


def originais(f, tipo):
    """O que veio da planilha e pode ter o texto reescrito: {opção: poder} ou {nome: traço}."""
    if tipo == "poder":
        itens, chave = f.get("poderes") or [], "opcao"
    else:
        itens, chave = (f.get("raca_detalhe") or {}).get("tracos") or [], "nome"
    encontrados = {}
    for x in itens:
        if x.get(chave):
            encontrados.setdefault(x[chave], x)  # poder repetido: o texto é o mesmo
    return encontrados


def executar(p, f, tipo, acao, form):
    """Aplica uma ação do editor em `p` (os próprios da ficha, mudados no lugar). Devolve a mensagem.

    `f` são os dados da ficha sem os próprios aplicados: dizem o que veio da planilha.
    """
    completar(p)
    nome = NOME[tipo].capitalize()
    if acao == "criar":
        lista = p[LISTA[tipo]]
        if len(lista) >= MAXIMO:
            raise ErroProprio(f"Limite de {MAXIMO} itens deste tipo por ficha.")
        lista.append({"id": secrets.token_hex(4), **_ler(form, tipo, CRIADOS[tipo])})
        return f"{nome} criado."
    if acao == "salvar":
        _criado(p, tipo, form.get("id")).update(_ler(form, tipo, CRIADOS[tipo]))
        return f"{nome} salvo."
    if acao == "excluir":
        item = _criado(p, tipo, form.get("id"))
        p[LISTA[tipo]].remove(item)
        return f"{nome} {item['nome']} apagado."
    chave = form.get("chave", "")
    if acao == "editar":
        original = originais(f, tipo).get(chave)
        if original is None:
            raise ErroProprio(f"Este {NOME[tipo]} não está mais na ficha. Recarregue o editor.")
        novo = _ler(form, tipo, EDITAVEIS[tipo])
        diferentes = {c: v for c, v in novo.items() if v != _texto(original.get(c))}
        if not diferentes:
            p["edicoes"][tipo].pop(chave, None)
            return "Texto igual ao original: nada a guardar."
        p["edicoes"][tipo][chave] = diferentes
        return f"Texto do {NOME[tipo]} salvo."
    if acao == "restaurar":
        if p["edicoes"][tipo].pop(chave, None) is None:
            raise ErroProprio("Não há edição para desfazer.")
        return "Texto original restaurado."
    raise ErroProprio("Ação inválida.")


def editaveis(f, p, tipo):
    """Itens da planilha para o editor: [{"chave", "original", "atual", "editado"}]."""
    edicoes = completar(p)["edicoes"][tipo]
    return [{"chave": chave, "original": x, "atual": {**x, **edicoes.get(chave, {})}, "editado": chave in edicoes}
            for chave, x in originais(f, tipo).items()]


def orfas(f, p):
    """Edições guardadas de poderes ou traços que a ficha não tem mais (trocou de raça, tirou o poder).

    Continuam guardadas e voltam a valer se o item voltar; o editor as lista para poder apagar.
    """
    edicoes = completar(p)["edicoes"]
    return [(tipo, chave) for tipo in TIPOS for chave in edicoes[tipo] if chave not in originais(f, tipo)]


def aplicar(f, p):
    """Dados da ficha com os textos reescritos e os itens criados. Devolve uma cópia rasa; `f` fica igual."""
    p = completar(dict(p or {}))
    ed = p["edicoes"]
    if not (p["poderes"] or p["tracos"] or ed["poder"] or ed["traco"]):
        return f
    poderes = [{**x, **ed["poder"][x["opcao"]], "editado": True} if x.get("opcao") in ed["poder"] else x
               for x in f.get("poderes") or []]
    poderes += [{"linha": None, "ativo": x.get("ativo", True), "opcao": x["nome"], "nome": x["nome"],
                 "livro": x.get("fonte"), "pagina": None, "nivel_minimo": None,
                 "pre_requisitos": x.get("pre_requisitos"), "regra": x.get("regra"), "aviso": None,
                 "aplicacao": None, "nivel_na_ficha": None, "proprio": True} for x in p["poderes"]]
    raca = dict(f.get("raca_detalhe") or {"nome": None, "escolhas": []})
    tracos = [{**t, **ed["traco"][t["nome"]], "editado": True} if t.get("nome") in ed["traco"] else t
              for t in raca.get("tracos") or []]
    tracos += [{"nome": t["nome"], "texto": t.get("texto"), "proprio": True} for t in p["tracos"]]
    return {**f, "poderes": poderes, "raca_detalhe": {**raca, "tracos": tracos}}
