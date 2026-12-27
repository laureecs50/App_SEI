# orientador.py
# Motor de Orientação Processual e Ações Acertadas para o SEI-RN
# Especializado em SEAD-RN e SESAP-RN (Leis 14.133/2021 e 8.666/1993)

import re
import unicodedata
from collections import Counter
from typing import Dict, List, Any, Optional
from banco import (
    listar_casos_sucesso,
    listar_processos,
    obter_documentos_sei_cache,
    listar_tramitacoes,
)
from workflow_engine import proxima_unidade_sugerida, determinar_fluxo
from utils import extrair_unidades_administrativas
from modelos_sei import CATALOGO_MODELOS, gerar_minuta_customizada


UNIDADE_REFERENCIA = "COADI-SPI-GAEB"

_STOPWORDS_OBJETO = {
    "para", "com", "por", "das", "dos", "uma", "que", "seu", "sua", "nos",
    "nas", "entre", "sobre", "atraves", "relativo", "relativa", "referente",
    "servico", "servicos", "processo", "administrativo", "administrativa",
}


def _normalizar_texto_historico(texto: Any) -> str:
    sem_acentos = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acentos = "".join(
        caractere for caractere in sem_acentos
        if not unicodedata.combining(caractere)
    )
    return re.sub(r"[^a-z0-9]+", " ", sem_acentos.lower()).strip()


def _tokens_objeto(texto: Any) -> set:
    return {
        token
        for token in _normalizar_texto_historico(texto).split()
        if len(token) >= 3 and token not in _STOPWORDS_OBJETO
    }


def _similaridade_objeto(atual: Any, historico: Any) -> Optional[float]:
    tokens_atuais = _tokens_objeto(atual)
    tokens_historicos = _tokens_objeto(historico)
    if not tokens_atuais or not tokens_historicos:
        return None
    return len(tokens_atuais & tokens_historicos) / len(tokens_atuais | tokens_historicos)


def _orgao_historico(orgao: Any) -> str:
    normalizado = _normalizar_texto_historico(orgao)
    if "sesap" in normalizado:
        return "sesap"
    if "sead" in normalizado:
        return "sead"
    return normalizado


def caso_tramitou_pela_unidade(
    caso: Dict[str, Any],
    unidade: str = UNIDADE_REFERENCIA,
) -> bool:
    unidade_normalizada = _normalizar_texto_historico(unidade)
    unidade_registrada = _normalizar_texto_historico(
        caso.get("unidade_participante")
    )
    if unidade_registrada == unidade_normalizada:
        return True
    fluxo_normalizado = _normalizar_texto_historico(
        caso.get("fluxo_tramitacao")
    )
    return f" {unidade_normalizada} " in f" {fluxo_normalizado} "


def _regimes_historicos(regime: Any) -> set:
    normalizado = _normalizar_texto_historico(regime)
    regimes = set()
    if "8 666" in normalizado or "8666" in normalizado:
        regimes.add("8666")
    if "14 133" in normalizado or "14133" in normalizado:
        regimes.add("14133")
    return regimes


def _separar_etapas_historicas(fluxo: Any) -> List[str]:
    partes = re.split(r"\r?\n|->|→|;|\||\s>\s", str(fluxo or ""))
    etapas = []
    for parte in partes:
        etapa = re.sub(r"^\s*\d+\s*[.)º-]\s*", "", parte).strip(" \t-–")
        if etapa and etapa not in etapas:
            etapas.append(etapa)
    return etapas


def _pedido_por_etapa(destino: str, tipo: str, tema: str) -> Dict[str, str]:
    unidade = _normalizar_texto_historico(destino)
    tipo_normalizado = (tipo or "GERAL").upper()
    assunto = (tema or "").strip() or "o objeto e a providência descritos nos autos"
    referencia = (
        "Indicar no despacho os IDs SEI e documentos específicos que sustentam "
        "a solicitação; não pedir peça já existente nos autos."
    )

    if any(palavra in unidade for palavra in ("jurid", "pge", "procuradoria")):
        logica = "Submeter questão jurídica delimitada, quando a manifestação for exigida."
        pedido = (
            f"Solicita-se análise dos quesitos jurídicos pertinentes a {assunto}, "
            "com identificação do regime aplicável, dos fundamentos e das providências "
            "cabíveis, sem substituir a manifestação da unidade competente."
        )
    elif any(palavra in unidade for palavra in (
        "finance", "cofin", "sof", "scon", "fes", "orcamento", "liquidacao", "pagamento"
    )):
        logica = "Conferir a etapa orçamentária/financeira sem presumir liquidação ou pagamento."
        pedido = (
            "Solicita-se verificar, conforme a fase e as regras aplicáveis, a disponibilidade "
            "orçamentária, o saldo do empenho e/ou os requisitos da liquidação; informar "
            "pendências e documentos faltantes, sem declarar pagamento não comprovado."
        )
    elif any(palavra in unidade for palavra in (
        "compra", "compras", "licit", "cpl", "s gl", "sgl", "comat", "ccomp", "arp"
    )):
        logica = "Verificar a instrução e a etapa de contratação segundo o regime do processo."
        pedido = (
            f"Solicita-se avaliar a instrução de {assunto}, indicar as providências da etapa "
            "de contratação e apontar somente os documentos ou ajustes efetivamente "
            "necessários, conforme o regime e as normas vigentes."
        )
    elif any(palavra in unidade for palavra in (
        "gabinete", "ordenador", "secretario", "autoridade", "homologacao", "autorizacao"
    )):
        logica = "Submeter à autoridade competente para decisão, se a instrução e a alçada permitirem."
        pedido = (
            "Submetem-se os autos à apreciação da autoridade competente para decisão "
            "expressa sobre a providência solicitada, com indicação do fundamento e "
            "observância da alçada aplicável."
        )
    elif any(palavra in unidade for palavra in (
        "contrato", "copcon", "sgc", "gestor", "formalizacao"
    )):
        logica = "Conferir o instrumento contratual, a vigência e a providência administrativa."
        pedido = (
            f"Solicita-se conferir o contrato e a documentação relativa a {assunto}, "
            "informando a situação da vigência, a cláusula e o instrumento cabíveis, "
            "bem como eventuais pendências para a etapa seguinte."
        )
    elif any(palavra in unidade for palavra in (
        "fiscal", "engenharia", "seeng", "tecnica", "tecnico", "demandante", "spi"
    )):
        if tipo_normalizado in ("MEDICAO", "OBRA"):
            pedido = (
                f"Solicita-se manifestação técnica sobre {assunto}, com conferência do "
                "período, quantitativos, execução e valores apresentados; registrar "
                "divergências e os IDs SEI que comprovam cada conclusão."
            )
        else:
            pedido = (
                f"Solicita-se manifestação técnica sobre {assunto}, respondendo aos pontos "
                "pendentes, indicando a solução recomendada e os documentos-fonte "
                "pertinentes."
            )
        logica = "Validar tecnicamente os fatos e responder às pendências antes do encaminhamento."
    else:
        logica = "Pedir à unidade que atue dentro de sua competência e esclareça a próxima providência."
        pedido = (
            f"Solicita-se analisar {assunto} no âmbito da competência dessa unidade, "
            "informar a providência cabível e apontar, de forma específica, eventual "
            "documentação faltante e a unidade responsável pela etapa seguinte."
        )

    return {
        "logica": logica,
        "pedido": f"{pedido} {referencia}",
    }


def _lista_texto(valor: Any) -> List[str]:
    if isinstance(valor, str):
        return [item.strip() for item in valor.split(",") if item.strip()]
    if isinstance(valor, (list, tuple, set)):
        return [str(item).strip() for item in valor if str(item).strip()]
    return []


def _minuta_encaminhamento_etapa(
    dados_processo: Dict[str, Any],
    etapa: Dict[str, Any],
) -> str:
    numero = (
        dados_processo.get("numero")
        or dados_processo.get("numero_processo")
        or "[NÚMERO DO PROCESSO — CONFERIR]"
    )
    objeto = (
        dados_processo.get("tema")
        or dados_processo.get("objeto")
        or "[ASSUNTO — DESCREVER CONFORME DOCUMENTO DE ORIGEM]"
    )
    contratos = _lista_texto(dados_processo.get("contratos"))
    documentos = dados_processo.get("documentos_sei") or []
    referencias = []
    ids_documentos = set()
    if isinstance(documentos, list):
        for documento in documentos:
            if not isinstance(documento, dict):
                continue
            identificador_original = (
                documento.get("id_documento") or documento.get("id")
            )
            if not identificador_original:
                continue
            identificador = str(identificador_original)
            ids_documentos.add(identificador)
            titulo = (
                documento.get("nome")
                or documento.get("nome_documento")
                or documento.get("titulo")
                or "Documento sem título"
            )
            processo_documento = (
                documento.get("processo")
                or documento.get("numero_processo")
            )
            processo_documento_digitos = re.sub(r"\D", "", str(processo_documento or ""))
            numero_digitos = re.sub(r"\D", "", str(numero))
            processo_ref = (
                f" (processo {processo_documento})"
                if processo_documento
                and processo_documento_digitos
                and numero_digitos
                and processo_documento_digitos != numero_digitos
                else ""
            )
            referencias.append(
                f"- {titulo} — Doc. SEI nº {identificador}{processo_ref}"
            )
    for identificador in _lista_texto(dados_processo.get("ids_documentos")):
        if identificador not in ids_documentos:
            referencias.append(
                f"- ID SEI nº {identificador} (tipo e pertinência a conferir)"
            )
    referencias_texto = "\n".join(referencias) or (
        "- Nenhum ID identificado automaticamente; conferir a árvore do processo."
    )
    contratos_texto = ", ".join(contratos) or (
        "Não identificado automaticamente; conferir o instrumento nos autos."
    )
    regime = dados_processo.get("regime_legal") or "Não identificado automaticamente; conferir nos autos."
    if isinstance(regime, dict):
        regime = regime.get("regime") or "Não identificado automaticamente; conferir nos autos."
    relacionados = _lista_texto(dados_processo.get("processos_relacionados"))
    relacionados_texto = ", ".join(relacionados) or "Nenhum confirmado na leitura automática."
    destino = etapa["destino"]
    referencia_historica = etapa.get("referencia") or (
        "Nenhum precedente histórico comparável foi confirmado."
    )
    return (
        "RASCUNHO PARA REVISÃO — confirme os dados, a competência e o destinatário no SEI "
        "antes de assinar ou tramitar.\n\n"
        "DESPACHO DE ENCAMINHAMENTO\n"
        f"Processo SEI nº: {numero}\n"
        f"Unidade/setor de destino sugerido no SEI (confirmar competência): {destino}\n"
        "Responsável nominal: não identificado automaticamente; selecionar no cadastro vigente do SEI.\n"
        f"Assunto: {objeto}\n"
        f"Contrato(s): {contratos_texto}\n"
        f"Regime informado: {regime}\n"
        f"Processos relacionados confirmados: {relacionados_texto}\n"
        "Documentos/IDs localizados (conferir pertinência):\n"
        f"{referencias_texto}\n\n"
        f"À unidade destinatária — {destino},\n\n"
        f"Encaminham-se os autos para análise de {objeto} e para a seguinte providência:\n"
        f"{etapa['pedido']}\n\n"
        "Após manifestação, indicar as providências subsequentes e devolver os autos à unidade "
        "de origem, se cabível.\n\n"
        f"Referência da sequência: {referencia_historica}\n"
        "Usar o precedente somente como referência de fluxo e forma; não transportar fatos, "
        "valores, IDs, agentes ou conclusões de outro processo.\n\n"
        "[Local e data]\n"
        "[Nome, cargo/função e matrícula do responsável pela elaboração]"
    )


def _anexar_minutas_por_etapa(
    fluxo_historico: Dict[str, Any],
    dados_processo: Dict[str, Any],
) -> None:
    for etapa in fluxo_historico.get("etapas", []):
        etapa["responsavel_nominal"] = (
            "Não identificado automaticamente; selecionar no cadastro vigente do SEI."
        )
        etapa["minuta"] = _minuta_encaminhamento_etapa(dados_processo, etapa)


# ==============================================================================
# COLETA E PONTUAÇÃO DE CANDIDATOS A PRECEDENTE
# ==============================================================================

def _coletar_casos_sucesso(
    tipo_atual: str,
    orgao_atual: str,
    regimes_atuais: set,
    objeto: str,
    processos_avaliados: set,
) -> tuple:
    """
    Coleta casos de sucesso comparáveis ao processo atual.
    Retorna (candidatos, fluxos_provisorios).
    """
    candidatos: List[Dict[str, Any]] = []
    fluxos_provisorios: List[Dict[str, Any]] = []

    for caso in listar_casos_sucesso():
        numero_caso = str(caso.get("numero_processo") or "").strip()
        if numero_caso and numero_caso in processos_avaliados:
            continue
        if numero_caso:
            processos_avaliados.add(numero_caso)

        resultado = _normalizar_texto_historico(caso.get("resultado")).replace(" ", "")
        sucesso_confirmado = resultado in {"concluidocomexito", "concluidoexito"}
        referencia_concluida = resultado in {
            "concluidoreferencia",
            "concluido",
            "concluidosemclassificacao",
        }
        em_andamento = resultado in {"emandamento", "emcurso"}

        if sucesso_confirmado:
            situacao = "Concluído com êxito — referência confirmada pela unidade"
        elif referencia_concluida:
            situacao = "Concluído — referência histórica; resultado não classificado"
        elif em_andamento:
            situacao = "Em andamento — fluxo provisório"
        else:
            continue

        if not caso_tramitou_pela_unidade(caso):
            continue
        if _normalizar_texto_historico(caso.get("tipo_processo")).replace(" ", "") != tipo_atual:
            continue
        if _orgao_historico(caso.get("orgao")) != orgao_atual:
            continue

        regimes_caso = _regimes_historicos(caso.get("regime_legal"))
        if regimes_atuais and regimes_caso and not regimes_atuais.intersection(regimes_caso):
            continue

        objeto_historico = caso.get("objeto") or ""
        similaridade = _similaridade_objeto(objeto, objeto_historico)
        if similaridade is None or similaridade < 0.2:
            continue

        etapas = _separar_etapas_historicas(caso.get("fluxo_tramitacao"))
        if not etapas:
            continue

        pontuacao = 70
        if regimes_atuais and regimes_caso and regimes_atuais == regimes_caso:
            pontuacao += 20
        pontuacao += round(similaridade * 10)

        candidato = {
            "numero_processo": caso.get("numero_processo") or "Processo não identificado",
            "objeto": objeto_historico or "Objeto não informado",
            "tipo_processo": caso.get("tipo_processo") or tipo_atual,
            "regime_legal": caso.get("regime_legal") or "Não informado",
            "data_conclusao": caso.get("data_conclusao") or "",
            "data_registro": caso.get("data_registro") or "",
            "fluxo_tramitacao": caso.get("fluxo_tramitacao") or "",
            "etapas": etapas,
            "documentos_utilizados": caso.get("documentos_utilizados") or "",
            "similaridade": round(similaridade * 100),
            "_pontuacao": pontuacao,
            "situacao": situacao,
            "unidade_participante": caso.get("unidade_participante") or UNIDADE_REFERENCIA,
            "sucesso_confirmado": sucesso_confirmado,
        }
        if sucesso_confirmado or referencia_concluida:
            candidatos.append(candidato)
        else:
            fluxos_provisorios.append(candidato)

    return candidatos, fluxos_provisorios


def _coletar_processos_locais(
    tipo_atual: str,
    orgao_atual: str,
    objeto: str,
    processos_avaliados: set,
) -> List[Dict[str, Any]]:
    """
    Coleta processos já lidos no SEI (não marcados como casos de sucesso)
    que podem servir como referência documental.
    """
    candidatos: List[Dict[str, Any]] = []
    processos_locais = listar_processos(limite=1000)
    processos_avaliados_locais = set(processos_avaliados)

    for processo in processos_locais:
        numero_caso = str(processo.get("numero") or "").strip()
        if not numero_caso or numero_caso in processos_avaliados_locais:
            continue
        if _normalizar_texto_historico(processo.get("tipo_processo")).replace(" ", "") != tipo_atual:
            continue
        if _orgao_historico(processo.get("orgao")) != orgao_atual:
            continue

        objeto_historico = processo.get("tema") or processo.get("resumo") or ""
        similaridade = _similaridade_objeto(objeto, objeto_historico)
        if similaridade is None or similaridade < 0.2:
            continue

        documentos = obter_documentos_sei_cache(numero_processo=numero_caso, limite=50)
        nomes_documentos = [
            str(documento.get("nome_documento") or "").strip()
            for documento in documentos
            if str(documento.get("nome_documento") or "").strip()
        ]
        unidades_reais = []
        marcadores_despacho = ("despacho", "encaminh", "tramita", "à unidade", "ao setor", "remessa")
        for documento in documentos:
            nome_documento = str(documento.get("nome_documento") or "").lower()
            texto_documento = str(documento.get("texto") or "")
            if not texto_documento:
                continue
            if not any(marcador in nome_documento for marcador in ("despacho", "informação", "informacao")):
                if not any(marcador in texto_documento.lower() for marcador in marcadores_despacho):
                    continue
            frases = re.split(r"[.!;\n]", texto_documento, flags=re.IGNORECASE)
            for frase in frases:
                frase_lower = frase.casefold()
                if not any(marcador in frase_lower for marcador in (
                    "encaminh", "tramita", "à unidade", "ao setor", "remet", "submeter",
                )):
                    continue
                unidades_frase = extrair_unidades_administrativas(frase)
                for unidade in unidades_frase:
                    if unidade not in unidades_reais:
                        unidades_reais.append(unidade)

        tramitacoes = listar_tramitacoes(numero_caso)
        for tramitacao in tramitacoes:
            unidade_real = str(tramitacao.get("unidade") or "").strip()
            if unidade_real and unidade_real not in unidades_reais:
                unidades_reais.append(unidade_real)

        etapas = unidades_reais[:8] or nomes_documentos[:8] or [
            "Documento real do SEI não identificado",
        ]
        candidatos.append({
            "numero_processo": numero_caso,
            "objeto": objeto_historico or "Objeto não informado",
            "tipo_processo": processo.get("tipo_processo") or tipo_atual,
            "regime_legal": processo.get("regime_legal") or "Não informado",
            "data_conclusao": "",
            "data_registro": processo.get("data_coleta") or "",
            "fluxo_tramitacao": " -> ".join(etapas),
            "etapas": etapas,
            "documentos_utilizados": "; ".join(dict.fromkeys(nomes_documentos)),
            "unidades_tramitacao": unidades_reais,
            "similaridade": round(similaridade * 100),
            "_pontuacao": 60 + round(similaridade * 10),
            "situacao": "Processo real já lido no SEI — referência documental",
            "unidade_participante": UNIDADE_REFERENCIA,
            "sucesso_confirmado": False,
        })

    return candidatos


def _decidir_rota(
    candidatos: List[Dict[str, Any]],
    fluxos_provisorios: List[Dict[str, Any]],
    fluxo_base: List[str],
) -> tuple:
    """
    Decide a rota a seguir e devolve (etapas_fluxo, fonte, decisao_historico,
    casos_exibidos, rotas).

    - Se houver rota repetida (>=2 casos com mesma sequência) e ÚNICA líder:
      usa essa rota como fluxo.
    - Se houver 1 caso concluído: usa o fluxo dele.
    - Senão: usa o fluxo_base do aplicativo.
    """
    ordenar_casos = lambda caso: (
        caso["_pontuacao"],
        caso["data_conclusao"] or caso["data_registro"],
    )
    candidatos.sort(key=ordenar_casos, reverse=True)
    fluxos_provisorios.sort(key=ordenar_casos, reverse=True)

    rotas = Counter(
        tuple(_normalizar_texto_historico(etapa) for etapa in caso["etapas"])
        for caso in candidatos
    )
    fluxo_repetido = None
    rota_repetida = None
    if rotas:
        rota, ocorrencias = rotas.most_common(1)[0]
        rotas_lideres = [itens for itens, total in rotas.items() if total == ocorrencias]
        if ocorrencias >= 2 and len(rotas_lideres) == 1:
            rota_repetida = rota
            fluxo_repetido = next(
                caso["etapas"] for caso in candidatos
                if tuple(_normalizar_texto_historico(etapa) for etapa in caso["etapas"]) == rota
            )

    casos_exibidos = candidatos[:3]
    if rota_repetida:
        casos_exibidos = [
            caso for caso in candidatos
            if tuple(_normalizar_texto_historico(etapa) for etapa in caso["etapas"])
            == rota_repetida
        ][:3]

    if fluxo_repetido:
        etapas_fluxo = fluxo_repetido
        casos_da_rota = [
            caso for caso in candidatos
            if tuple(_normalizar_texto_historico(etapa) for etapa in caso["etapas"])
            == rota_repetida
        ]
        if all(caso["sucesso_confirmado"] for caso in casos_da_rota):
            qualificacao = "casos concluídos com êxito"
        else:
            qualificacao = "casos concluídos e confirmados como referências históricas"
        fonte = (
            f"Fluxo recorrente em {rotas[rota_repetida]} {qualificacao} que tramitaram "
            f"pela {UNIDADE_REFERENCIA}."
        )
        decisao_historico = "fluxo recorrente da unidade"
    elif len(candidatos) == 1:
        etapas_fluxo = candidatos[0]["etapas"]
        if candidatos[0]["sucesso_confirmado"]:
            descricao_caso = "caso real concluído com êxito"
        else:
            descricao_caso = "caso real concluído, com resultado não classificado"
        fonte = (
            f"Fluxo de um {descricao_caso} que tramitou pela {UNIDADE_REFERENCIA}. "
            "É uma referência histórica da unidade, não um padrão recorrente."
        )
        decisao_historico = "referência de caso real da unidade"
    else:
        etapas_fluxo = fluxo_base
        fonte = (
            "Fluxo de referência cadastrado no aplicativo; não há evidência suficiente "
            "para selecionar uma rota histórica única da unidade."
        )
        decisao_historico = "referência do aplicativo"
        if candidatos:
            fonte += " Os casos concluídos disponíveis são mostrados para comparação."
        else:
            fonte += (
                f" Nenhum caso concluído semelhante que tenha tramitado pela "
                f"{UNIDADE_REFERENCIA} foi encontrado."
            )

    if fluxos_provisorios:
        fonte += (
            f" Há {len(fluxos_provisorios)} processo(s) semelhante(s) em andamento que "
            f"tramitaram pela {UNIDADE_REFERENCIA}; seus fluxos são exibidos como "
            "referências provisórias e não definem a rota."
        )

    return etapas_fluxo, fonte, decisao_historico, casos_exibidos, rotas


def _montar_etapas_orientadas(
    etapas_fluxo: List[str],
    tipo: str,
    objeto: str,
    decisao_historico: str,
    casos_exibidos: List[Dict[str, Any]],
    fluxos_provisorios: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Monta a lista de etapas com ordem, lógica, pedido e referência."""
    numeros_precedentes = [caso["numero_processo"] for caso in casos_exibidos]
    etapas_orientadas = []
    for indice, destino in enumerate(etapas_fluxo, 1):
        pedido = _pedido_por_etapa(destino, tipo, objeto)
        if decisao_historico == "fluxo recorrente da unidade":
            referencia = "Rota repetida nos precedentes: " + ", ".join(numeros_precedentes)
        elif decisao_historico == "referência de caso real da unidade":
            referencia = (
                "Caso real da unidade usado como referência, sem recorrência: "
                + ", ".join(numeros_precedentes)
            )
        elif fluxos_provisorios:
            referencia = (
                "Fluxo de referência do aplicativo; os casos em andamento da unidade "
                "são apenas comparativos provisórios."
            )
        else:
            referencia = (
                "Fluxo cadastrado no aplicativo; confirmar a unidade e a competência no SEI."
            )
        etapas_orientadas.append({
            "ordem": indice,
            "destino": destino,
            "logica": pedido["logica"],
            "pedido": pedido["pedido"],
            "referencia": referencia,
        })
    return etapas_orientadas


def montar_fluxo_com_precedentes(
    tipo: str,
    orgao: str,
    regime: Any = "",
    objeto: str = "",
) -> Dict[str, Any]:
    """
    Compara somente casos explicitamente concluídos com êxito e fluxo registrado.
    Usa sub-funções (_coletar_casos_sucesso, _coletar_processos_locais,
    _decidir_rota, _montar_etapas_orientadas) para reduzir a complexidade
    e facilitar a manutenção.
    """
    fluxo_base = determinar_fluxo(tipo, orgao).get("etapas", [])
    tipo_atual = _normalizar_texto_historico(tipo).replace(" ", "")
    orgao_atual = _orgao_historico(orgao)
    regimes_atuais = _regimes_historicos(regime)

    if tipo_atual in ("", "geral") or orgao_atual not in ("sesap", "sead"):
        return {
            "fonte": (
                "Não há tipo de processo e órgão identificados com precisão suficiente "
                "para comparar precedentes; mantido o fluxo de referência do aplicativo."
            ),
            "decisao_historico": "referência do aplicativo",
            "etapas": [
                {
                    "ordem": indice,
                    "destino": destino,
                    **_pedido_por_etapa(destino, tipo, objeto),
                    "referencia": "Fluxo cadastrado no aplicativo; confirmar a unidade e a competência no SEI.",
                }
                for indice, destino in enumerate(fluxo_base, 1)
            ],
            "precedentes": [],
            "fluxos_provisorios": [],
        }

    processos_avaliados: set = set()
    candidatos, fluxos_provisorios = _coletar_casos_sucesso(
        tipo_atual, orgao_atual, regimes_atuais, objeto, processos_avaliados
    )

    if not candidatos:
        candidatos = _coletar_processos_locais(
            tipo_atual, orgao_atual, objeto, processos_avaliados
        )

    etapas_fluxo, fonte, decisao_historico, casos_exibidos, rotas = _decidir_rota(
        candidatos, fluxos_provisorios, fluxo_base
    )

    etapas_orientadas = _montar_etapas_orientadas(
        etapas_fluxo, tipo, objeto, decisao_historico, casos_exibidos, fluxos_provisorios
    )

    unidades_sugeridas = []
    for caso in casos_exibidos:
        unidades_sugeridas.extend(caso.get("unidades_tramitacao") or [])
    unidade_destino_sugerida = next((
        unidade for unidade in dict.fromkeys(unidades_sugeridas)
        if unidade
    ), "")

    return {
        "fonte": fonte,
        "decisao_historico": decisao_historico,
        "unidade_destino_sugerida": unidade_destino_sugerida,
        "etapas": etapas_orientadas,
        "precedentes": [
            {
                "numero_processo": caso["numero_processo"],
                "objeto": caso["objeto"],
                "tipo_processo": caso["tipo_processo"],
                "regime_legal": caso["regime_legal"],
                "data_conclusao": caso["data_conclusao"],
                "similaridade": caso["similaridade"],
                "fluxo_tramitacao": caso["fluxo_tramitacao"],
                "documentos_utilizados": caso["documentos_utilizados"],
                "situacao": caso["situacao"],
                "unidade_participante": caso["unidade_participante"],
            }
            for caso in casos_exibidos
        ],
        "fluxos_provisorios": [
            {
                "numero_processo": caso["numero_processo"],
                "objeto": caso["objeto"],
                "tipo_processo": caso["tipo_processo"],
                "regime_legal": caso["regime_legal"],
                "similaridade": caso["similaridade"],
                "fluxo_tramitacao": caso["fluxo_tramitacao"],
                "documentos_utilizados": caso["documentos_utilizados"],
                "situacao": caso["situacao"],
                "unidade_participante": caso["unidade_participante"],
            }
            for caso in fluxos_provisorios[:3]
        ],
    }


# ==============================================================================
# DIAGNÓSTICO E OPÇÕES DE PRÓXIMAS AÇÕES ACERTADAS
# ==============================================================================

def diagnosticar_e_orientar(dados_processo: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analisa individualmente o processo e retorna:
      - Diagnóstico executivo (órgão, regime, conformidade)
      - Lista de opções de próximas ações viáveis e acertadas (com recomendação primária)
      - Unidade de destino e tipo de documento para cada opção
      - Minuta padrão gerada para a ação recomendada
    """
    proc = dados_processo.get("processo") or dados_processo
    analise = dados_processo.get("analise") or {}

    tipo = proc.get("tipo_processo") or analise.get("tipo_processo") or "GERAL"
    tipo = tipo.upper()

    orgao = proc.get("orgao") or "Não identificado"
    regime = proc.get("regime_legal") or {}
    # CORREÇÃO: ternário mal formado (regime_str estava sendo avaliado como
    # "regime_str = (get(...) or '...' if isinstance(...) else ...)" — a
    # precedência do `if` fazia o `or` ser avaliado apenas no ramo True).
    # Agora é explícito.
    if isinstance(regime, dict):
        regime_str = regime.get("regime") or "Não identificado — confirmar no edital e no contrato"
    else:
        regime_str = str(regime or "Não identificado — confirmar no edital e no contrato")

    is_14133 = "14.133" in regime_str and "8.666" not in regime_str
    is_8666 = "8.666" in regime_str and "14.133" not in regime_str

    # Elementos extraídos
    empenhos = proc.get("empenhos") or []
    nfs = proc.get("notas_fiscais") or []
    medicoes = proc.get("medicoes") or []
    contratos = proc.get("contratos") or []
    valores = proc.get("valores") or []
    ids_doc = proc.get("ids_documentos") or []

    # Determinar unidade de destino padrão
    destino_padrao = proxima_unidade_sugerida(tipo, orgao)
    fluxo_historico = montar_fluxo_com_precedentes(
        tipo=tipo,
        orgao=orgao,
        regime=regime_str,
        objeto=proc.get("tema") or proc.get("objeto") or "",
    )
    _anexar_minutas_por_etapa(fluxo_historico, proc)

    # Gerar leque de opções acertadas conforme o tipo de processo
    opcoes = _gerar_opcoes_por_tipo(
        tipo=tipo,
        orgao=orgao,
        is_14133=is_14133,
        is_8666=is_8666,
        tem_nf=bool(nfs),
        tem_empenho=bool(empenhos),
        tem_medicao=bool(medicoes),
        destino_padrao=destino_padrao,
    )

    # Identifica a opção recomendada
    opcao_recomendada = dict(next((o for o in opcoes if o.get("recomendada")), opcoes[0]))
    unidade_destino_real = str(fluxo_historico.get("unidade_destino_sugerida") or "").strip()
    if unidade_destino_real:
        opcao_recomendada["unidade_destino"] = unidade_destino_real
        opcao_recomendada["descricao"] = (
            f"Tramitar conforme a sequência registrada em processos reais similares; "
            f"referência atual: {unidade_destino_real}. Conferir a unidade e a competência no cadastro vigente do SEI-RN."
        )

    # Gera a minuta da opção recomendada
    minuta_info = gerar_minuta_customizada(
        id_modelo=opcao_recomendada["modelo_id"],
        dados_processo=proc,
        campos_extras={
            "unidade_destino": opcao_recomendada["unidade_destino"],
        },
    )
    precedentes = fluxo_historico.get("precedentes") or []
    if precedentes:
        referencias_minuta = "\n".join(
            (
                f"- Processo SEI nº {caso['numero_processo']} "
                f"({caso.get('similaridade', 0)}% de similaridade; "
                f"{caso.get('situacao') or 'referência histórica'}): "
                f"{caso.get('fluxo_tramitacao') or 'fluxo não registrado'}"
            )
            for caso in precedentes
        )
    else:
        referencias_minuta = (
            "- Nenhum processo anterior comparável foi confirmado para fundamentar "
            "esta sequência. Não apresentar o fluxo cadastrado no aplicativo como "
            "precedente real."
        )
    minuta_info["texto_minuta"] += (
        "\n\nREFERÊNCIAS HISTÓRICAS PARA ADEQUAÇÃO\n"
        f"{referencias_minuta}\n"
        "Os processos acima servem apenas como referência de estrutura e tramitação. "
        "Não copiar fatos, valores, IDs, nomes, responsáveis ou conclusões; conferir "
        "cada informação nos autos atuais e no cadastro vigente do SEI."
    )

    # Diagnóstico textual sucinto
    diagnostico_texto = _construir_diagnostico_resumido(
        tipo=tipo,
        orgao=orgao,
        regime_str=regime_str,
        tem_nf=bool(nfs),
        tem_empenho=bool(empenhos),
        tem_contrato=bool(contratos),
        qtd_ids=len(ids_doc),
        processos_relacionados=proc.get("processos_relacionados"),
        docs_em_relacionados=proc.get("documentos_em_processos_relacionados"),
    )

    return {
        "orgao": orgao,
        "regime_legal": regime_str,
        "tipo_processo": tipo,
        "diagnostico": diagnostico_texto,
        "processos_relacionados": proc.get("processos_relacionados") or [],
        "documentos_em_processos_relacionados": proc.get("documentos_em_processos_relacionados") or [],
        "opcoes_acoes": opcoes,
        "acao_recomendada": opcao_recomendada,
        "minuta_padrao": minuta_info["texto_minuta"],
        "unidade_destino": opcao_recomendada["unidade_destino"],
        "tipo_documento_sei": opcao_recomendada["documento_sei"],
        "urgencia": opcao_recomendada["urgencia"],
        "fluxo_historico": fluxo_historico,
    }


# ==============================================================================
# MOTOR DE GERAÇÃO DE AÇÕES INTELIGENTES
# ==============================================================================

def _gerar_opcoes_por_tipo(
    tipo: str,
    orgao: str,
    is_14133: bool,
    is_8666: bool,
    tem_nf: bool,
    tem_empenho: bool,
    tem_medicao: bool,
    destino_padrao: str,
) -> List[Dict[str, Any]]:
    """
    Gera 2 a 4 opções concretas de próximas ações administrativas acertadas.
    CORREÇÃO: PAGAMENTO tem lógica própria (não compartilha com MEDICAO/OBRA).
    Antes a checagem era `if tipo in ("MEDICAO", "OBRA")` seguida de
    `elif tipo in ("PAGAMENTO", "EMPENHO")` — o que estava correto. Mas o
    ramo de EMPENHO era tratado como PAGAMENTO, o que pode não refletir o
    caso (empenho sem NF ainda está em fase de instrução, não de liquidação).
    """
    is_sesap = "SESAP" in orgao.upper()
    setor_fin = (
        "SESAP - FES / COFIN (confirmar unidade competente no SEI)"
        if is_sesap else "Unidade financeira competente (confirmar no SEI)"
    )
    setor_cont = (
        "SESAP - SGC / unidade gestora (confirmar no SEI)"
        if is_sesap else "Unidade gestora do contrato (confirmar no SEI)"
    )
    setor_jur = (
        "SESAP - ASJUR / unidade jurídica competente (se exigido; confirmar no SEI)"
        if is_sesap else "Unidade jurídica competente (se exigido; confirmar no SEI)"
    )

    regime_aditivo = (
        "regime e dispositivos aplicáveis, a confirmar no edital e contrato"
        if not (is_14133 or is_8666)
        else "Lei 14.133/2021" if is_14133 else "Lei 8.666/1993"
    )
    base_legal_aditivo = (
        "arts. 107/111 da Lei 14.133/2021, conforme objeto"
        if is_14133 else "art. 57 da Lei 8.666/1993" if is_8666
        else "[ARTIGOS A CONFERIR NO REGIME DO CONTRATO]"
    )
    base_legal_apostila = (
        "art. 136 da Lei 14.133/2021"
        if is_14133 else "art. 65, § 8º da Lei 8.666/1993" if is_8666
        else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"
    )

    if tipo in ("MEDICAO", "OBRA"):
        return [
            {
                "id": "acao_atestar_medicao",
                "titulo": "Opção A: Conferir a medição e a instrução (Recomendada)",
                "descricao": "A unidade deve conferir os documentos e o fiscal designado deve atestar somente o que foi efetivamente verificado. O sistema não confirma execução, regularidade nem aptidão para pagamento.",
                "modelo_id": "despacho_atesto_medicao",
                "unidade_destino": "SESAP - COADI / COAD / SPI / SEENG ou unidade demandante (confirmar competência e unidade no SEI)",
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": True,
            },
            {
                "id": "acao_notificar_inconsistencia",
                "titulo": "Opção B: Notificar Empresa / Solicitar Ajustes de Documentos",
                "descricao": "Se houver atraso de cronograma, CNDs vencidas ou divergência de valores na medição, notificar a contratada para regularização prévia.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA (Notificação SEI)",
                "documento_sei": "Notificação",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
            {
                "id": "acao_recebimento_definitivo",
                "titulo": "Opção C: Lavrar Termo de Recebimento Definitivo",
                "descricao": "Caso se trate da última medição e encerramento da obra/serviço, lavrar o termo oficial de recebimento.",
                "modelo_id": "termo_recebimento_definitivo",
                "unidade_destino": setor_cont,
                "documento_sei": "Termo de Recebimento",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("PAGAMENTO",):
        return [
            {
                "id": "acao_liquidar_fatura",
                "titulo": "Opção A: Conferir a instrução para eventual liquidação (Recomendada)",
                "descricao": f"Conferir recebimento/atesto, nota fiscal, empenho e demais documentos aplicáveis antes de propor providência à unidade financeira ({setor_fin}). A extração não comprova liquidação nem pagamento.",
                "modelo_id": "informacao_liquidacao_pagamento",
                "unidade_destino": setor_fin,
                "documento_sei": "Informação Técnica",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_solicitar_reforco_empenho",
                "titulo": "Opção B: Solicitar Emissão ou Reforço de Nota de Empenho",
                "descricao": "Caso o saldo do empenho atual seja insuficiente para cobrir o valor total da nota fiscal apresentada.",
                "modelo_id": "despacho_solicitacao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": False,
            },
            {
                "id": "acao_diligencia_fiscal",
                "titulo": "Opção C: Diligenciar Regularidade Fiscal (CNDs Pendentes)",
                "descricao": "Notificar a contratada caso conste certidão negativa de débitos vencida que impeça a liquidação.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA",
                "documento_sei": "Notificação",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("EMPENHO",):
        # CORREÇÃO: EMPENHO agora tem lógica própria (não é o mesmo que PAGAMENTO).
        # Empenho sem NF ainda está em instrução inicial; empenho com NF já está
        # pronto para liquidação.
        return [
            {
                "id": "acao_conferir_empenho",
                "titulo": (
                    "Opção A: Conferir o empenho e as notas fiscais (Recomendada)"
                    if tem_nf else
                    "Opção A: Conferir o empenho e verificar se a NF já foi anexada (Recomendada)"
                ),
                "descricao": (
                    "A NF já está nos autos — conferir dados do empenho, valor, saldo "
                    "e seguir para a instrução de liquidação."
                    if tem_nf else
                    "Ainda não há NF nos autos — verificar se a contratada já foi "
                    "notificada e se o empenho está adequado para a fase."
                ),
                "modelo_id": "informacao_liquidacao_pagamento" if tem_nf else "notificacao_emissao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Informação Técnica" if tem_nf else "Notificação",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_solicitar_reforco_empenho",
                "titulo": "Opção B: Solicitar Reforço de Empenho",
                "descricao": "Caso o valor empenhado seja insuficiente para cobrir a obrigação assumida.",
                "modelo_id": "despacho_solicitacao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": False,
            },
        ]

    elif tipo in ("APOSTILAMENTO",):
        return [
            {
                "id": "acao_formalizar_apostilamento",
                "titulo": "Opção A: Conferir o pedido de apostilamento (Recomendada)",
                "descricao": f"Conferir hipótese, cláusula, regime e cálculo antes de decidir o instrumento e eventual publicação ({base_legal_apostila}).",
                "modelo_id": "termo_apostilamento_reajuste",
                "unidade_destino": setor_cont,
                "documento_sei": "Termo de Apostilamento",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_solicitar_reforco_empenho_reajuste",
                "titulo": "Opção B: Solicitar Reforço de Empenho para Cobertura do Reajuste",
                "descricao": "Solicitar suplementação orçamentária para acobertar a diferença de valor resultante da variação do índice.",
                "modelo_id": "despacho_solicitacao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Despacho",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("ADITIVO", "CONTRATO"):
        return [
            {
                "id": "acao_instruir_aditivo",
                "titulo": "Opção A: Conferir a instrução do aditivo (Recomendada)",
                "descricao": f"Conferir pedido, contrato e documentos aplicáveis; submeter à unidade jurídica apenas quando exigido ({base_legal_aditivo}; regime a confirmar: {regime_aditivo}).",
                "modelo_id": "despacho_instrucao_aditivo",
                "unidade_destino": setor_jur,
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": True,
            },
            {
                "id": "acao_consulta_juridica",
                "titulo": "Opção B: Consulta Jurídica Prévia com Quesitos",
                "descricao": "Sanar dúvidas jurídicas específicas sobre reequilíbrio econômico-financeiro ou limite legal de alteração contratual.",
                "modelo_id": "despacho_consulta_pge",
                "unidade_destino": setor_jur,
                "documento_sei": "Despacho",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
            {
                "id": "acao_notificar_infracao",
                "titulo": "Opção C: Notificar Empresa por Descumprimento Contratual",
                "descricao": "Caso haja falhas na prestação dos serviços antes da renovação contratual, oportunizando prazo para defesa.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA",
                "documento_sei": "Notificação",
                "urgencia": "ALTA",
                "recomendada": False,
            },
        ]

    elif tipo in (
        "AQUISICAO_BENS",
        "MATERIAL_HOSPITALAR",
        "EQUIPAMENTO",
        "COMPRA",
        "LOCACAO",
        "SERVICO_TERCEIRIZADO",
        "DFD",
        "ETP",
        "TR",
        "ARP",
        "DISPENSA",
        "INEXIGIBILIDADE",
    ):
        return [
            {
                "id": "acao_conferir_instrucao_aquisicao",
                "titulo": "Opção A: Conferir a instrução da compra ou contratação (Recomendada)",
                "descricao": "Identificar necessidade, objeto, unidade demandante e documentos já existentes. Verificar no regime e nas normas locais quais peças se aplicam; não presumir obrigatoriedade, dispensa ou aprovação.",
                "modelo_id": "informacao_instrucao_aquisicao",
                "unidade_destino": destino_padrao,
                "documento_sei": "Informação",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_diligenciar_instrucao_aquisicao",
                "titulo": "Opção B: Solicitar complementação da instrução",
                "descricao": "Usar somente se a conferência identificar peça ou informação faltante; especificar item e documento-fonte sem criar pendência presumida.",
                "modelo_id": "informacao_instrucao_aquisicao",
                "unidade_destino": "SESAP - unidade demandante (identificar no processo)",
                "documento_sei": "Memorando / Comunicação Interna (confirmar tipo disponível)",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    else:
        return [
            {
                "id": "acao_encaminhamento_geral",
                "titulo": "Opção A: Registrar triagem e identificar a próxima unidade (Recomendada)",
                "descricao": f"Registrar documentos efetivamente conferidos, fontes e pendências; confirmar a competência e o destino no SEI ({destino_padrao}).",
                "modelo_id": "informacao_triagem",
                "unidade_destino": destino_padrao,
                "documento_sei": "Informação (confirmar tipo disponível na unidade)",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_liquidacao_geral",
                "titulo": "Opção B: Proceder à Liquidação e Pagamento",
                "descricao": "Verificar se há notas fiscais e empenhos aptos para quitação financeira no SIAFE-RN.",
                "modelo_id": "informacao_liquidacao_pagamento",
                "unidade_destino": setor_fin,
                "documento_sei": "Informação Técnica",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]


def _construir_diagnostico_resumido(
    tipo: str,
    orgao: str,
    regime_str: str,
    tem_nf: bool,
    tem_empenho: bool,
    tem_contrato: bool,
    qtd_ids: int,
    processos_relacionados: Optional[List[str]] = None,
    docs_em_relacionados: Optional[List[str]] = None,
) -> str:
    """Gera diagnóstico sucinto com raio-x do processo e consolidação de processos relacionados."""
    partes = [
        f"Processo vinculado à **{orgao}**, classificado como **{tipo}**, sob o regime da **{regime_str}**."
    ]
    status_doc = []
    if tem_contrato:
        status_doc.append("contrato identificado")
    if tem_empenho:
        status_doc.append("empenho localizado")
    if tem_nf:
        status_doc.append("nota fiscal presente")
    if qtd_ids > 0:
        status_doc.append(f"{qtd_ids} ID(s) de documentos SEI mapeados")

    if status_doc:
        partes.append(f"Elementos essenciais: {', '.join(status_doc)}.")
    else:
        partes.append("Processo em fase preliminar ou sem anexos financeiros identificados no texto.")

    if processos_relacionados:
        partes.append(f"🔗 **Processo(s) Relacionado(s) identificado(s):** {', '.join(processos_relacionados)}.")
    if docs_em_relacionados:
        partes.append(f"💡 **Documentos já contidos no(s) processo(s) vinculado(s) (não repetir pedidos):** {', '.join(docs_em_relacionados)}.")

    return " ".join(partes)


def calcular_alerta_visual(urgencia: str) -> Dict[str, str]:
    """Retorna cores e textos para badges na interface visual."""
    u = (urgencia or "").upper()
    if u == "ALTA":
        return {
            "cor_bg": "#fef2f2",
            "cor_texto": "#b91c1c",
            "cor_borda": "#fca5a5",
            "icone": "🔴",
            "texto": "ALTA URGÊNCIA (Tratar Hoje)",
        }
    elif u in ("MEDIA", "MÉDIA"):
        return {
            "cor_bg": "#fffbeb",
            "cor_texto": "#b45309",
            "cor_borda": "#fcd34d",
            "icone": "🟡",
            "texto": "MÉDIA (Tratar esta Semana)",
        }
    return {
        "cor_bg": "#f0fdf4",
        "cor_texto": "#15803d",
        "cor_borda": "#86efac",
        "icone": "🟢",
        "texto": "REGULAR (Prazo Normal)",
    }


# ==============================================================================
# CONSULTOR DE TRAMITAÇÃO SEI
# ==============================================================================

def avaliar_status_tramitacao(dados_processo: Dict[str, Any]) -> Dict[str, Any]:
    """Apresenta sinais de extração sem declarar o processo apto ou inapto para tramitar."""
    proc = dados_processo.get("processo") or dados_processo
    tipo = (proc.get("tipo_processo") or "GERAL").upper()
    orgao = proc.get("orgao") or "SESAP-RN"
    ids_documentos = proc.get("ids_documentos") or []
    if isinstance(ids_documentos, str):
        ids_documentos = [item.strip() for item in ids_documentos.split(",") if item.strip()]
    sinais = []
    for campo, rotulo in (
        ("contratos", "referência a contrato"),
        ("empenhos", "referência a empenho"),
        ("notas_fiscais", "referência a nota fiscal"),
        ("medicoes", "referência a medição"),
        ("ordens_bancarias", "referência a ordem bancária"),
    ):
        if proc.get(campo):
            sinais.append(rotulo)
    if ids_documentos:
        sinais.append(f"{len(ids_documentos)} ID(s) de documento citado(s)")
    destino = proxima_unidade_sugerida(tipo, orgao)
    return {
        "status_cor": "AMARELO",
        "titulo": "Conferência humana necessária",
        "unidade_destino": destino,
        "o_que_o_setor_vai_fazer": "Destino indicativo; confirmar competência e fluxo na árvore e no cadastro vigente do SEI.",
        "pode_tramitar": None,
        "motivo_espera": "A extração de termos e IDs não comprova validade, suficiência, recebimento, liquidação ou aprovação.",
        "documento_a_esperar": "Identificar pendências somente após conferir os documentos-fonte e os requisitos aplicáveis.",
        "documentos_identificados": sinais,
        "documentos_necessarios_na_remessa": [],
    }


def consultar_destino_documento(tipo_doc: str, orgao: str = "SESAP-RN") -> Dict[str, str]:
    """Sugere uma área de referência sem afirmar competência ou tramitação definitiva."""
    from utils import identificar_tipo_processo

    tipo_processo = identificar_tipo_processo(tipo_doc or "")
    destino = proxima_unidade_sugerida(tipo_processo, orgao or "SESAP-RN")
    return {
        "setor_destino": destino,
        "o_que_o_setor_vai_fazer": (
            "Sugestão de triagem. Confirme a unidade real, o tipo documental e a competência "
            "na árvore/cadastro do SEI-RN antes de tramitar."
        ),
    }