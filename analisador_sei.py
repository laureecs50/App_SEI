# analisador_sei.py
# Orquestrador Central de Análise Individualizada de Processos do SEI-RN
# Integração Heurística Determinística + IA Híbrida + Modelos de Sucesso
# Foco em SEAD-RN e SESAP-RN (Leis 14.133/2021 e 8.666/1993)

from pathlib import Path
import json
from typing import Optional, Dict, Any, List

from banco import (
    salvar_processo_completo,
    salvar_analise,
    salvar_tramitacao,
    obter_processo,
    ultima_analise,
)
from utils import (
    extrair_numero_processo,
    identificar_orgao,
    identificar_regime_legal,
    identificar_tipo_processo,
    identificar_categoria_objeto,
    identificar_modalidade_licitacao,
    identificar_fase_licitacao,
    extrair_ids_documento,
    extrair_contratos,
    extrair_aditivos,
    extrair_medicoes,
    extrair_empenhos,
    extrair_notas_fiscais,
    extrair_ordens_bancarias,
    extrair_valores,
    extrair_cnpjs,
    extrair_cpfs,
    extrair_datas,
    extrair_emails,
    extrair_telefones,
    extrair_empresa,
    gerar_checklist,
    agora,
)
from orientador import diagnosticar_e_orientar
from ia_local import resumir_processo


# ==============================================================================
# ANÁLISE HEURÍSTICA LOCAL (DETERMINÍSTICA - OFFLINE E IMEDIATA)
# ==============================================================================

def extrair_dados_locais(texto: str, numero: Optional[str] = None) -> Dict[str, Any]:
    """
    Executa extração completa de todos os dados do processo via regex e heurística.
    Rápido, 100% offline e à prova de falhas.
    """
    num_proc = numero or extrair_numero_processo(texto) or "SEM_NUMERO"
    orgao = identificar_orgao(texto)
    regime_info = identificar_regime_legal(texto)
    tipo = identificar_tipo_processo(texto)

    return {
        "numero": num_proc,
        "orgao": orgao,
        "regime_legal": regime_info,
        "tipo_processo": tipo,
        "categoria_objeto": identificar_categoria_objeto(texto),
        "modalidade_licitacao": identificar_modalidade_licitacao(texto),
        "fase_licitacao": identificar_fase_licitacao(texto),
        "ids_documentos": extrair_ids_documento(texto),
        "documentos_sei": [
            {"id_documento": documento_id, "nome": "Documento citado no texto; tipo não classificado"}
            for documento_id in extrair_ids_documento(texto)
        ],
        "contratos": extrair_contratos(texto),
        "aditivos": extrair_aditivos(texto),
        "medicoes": extrair_medicoes(texto),
        "empenhos": extrair_empenhos(texto),
        "notas_fiscais": extrair_notas_fiscais(texto),
        "ordens_bancarias": extrair_ordens_bancarias(texto),
        "valores": extrair_valores(texto),
        "empresa": extrair_empresa(texto),
        "cnpjs": extrair_cnpjs(texto),
        "cpfs": extrair_cpfs(texto),
        "datas": extrair_datas(texto),
        "emails": extrair_emails(texto),
        "telefones": extrair_telefones(texto),
        "checklist": gerar_checklist(tipo, regime_info.get("regime", "Não identificado")),
    }


# ==============================================================================
# ANÁLISE PRINCIPAL INTEGRADA
# ==============================================================================

def analisar(
    numero: Optional[str],
    texto: str,
    caminho_pdf: Optional[Path] = None,
    usar_ia: bool = True,
    origem: str = "MANUAL",
    documentos_sei: Optional[List[Dict[str, Any]]] = None,
    escopo_leitura: Optional[Dict[str, Any]] = None,
    permitir_ia_externa: bool = False,
    pesquisar_fontes_oficiais: bool = False,
    processos_relacionados_confirmados: Optional[List[str]] = None,
    documentos_modelo: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Analisa individualmente o processo SEI em tela ou recebido via PDF/Robô:
      1. Extrai todos os dados estruturais e metadados legais
      2. Executa IA se habilitada (ou heurística)
      3. Gera opções acertadas de próximas ações e minuta pronta
      4. Salva no banco de dados SQLite para consulta e histórico
    """
    texto_seguro = texto or ""
    num_proc = numero or extrair_numero_processo(texto_seguro) or "SEM_NUMERO"

    # 1. Extração Heurística Local
    local = extrair_dados_locais(texto_seguro, num_proc)
    if documentos_sei:
        local["documentos_sei"] = documentos_sei
        ids_documentos = {
            str(doc.get("id_documento"))
            for doc in documentos_sei
            if doc.get("id_documento")
        }
        ids_documentos.update(local.get("ids_documentos") or [])
        local["ids_documentos"] = sorted(ids_documentos)

    # 1.1 Consolidação Inteligente com Processos Relacionados / Apensos
    from processos_relacionados import consolidar_dados_com_relacionados
    local = consolidar_dados_com_relacionados(
        local,
        texto_seguro,
        processos_relacionados=processos_relacionados_confirmados,
    )

    # 2. Análise Semântica (IA Híbrida Ollama / Gemini)
    ia_resultado = {}
    if usar_ia and len(texto_seguro) > 150:
        try:
            ia_resultado = resumir_processo(
                texto_seguro,
                permitir_ia_externa=permitir_ia_externa,
                pesquisar_fontes_oficiais=pesquisar_fontes_oficiais,
                escopo_leitura=escopo_leitura,
                documentos_modelo=documentos_modelo,
            )
        except Exception as e:
            ia_resultado = {
                "resumo": f"[Diagnóstico gerado por regras locais - IA offline: {e}]",
                "tema": f"Processo de {local['tipo_processo']}",
                "urgencia": "MÉDIA",
                "proximos_passos": "Dar andamento na instrução processual",
            }
    else:
        ia_resultado = {
            "resumo": f"Processo de {local['tipo_processo']} autuado na {local['orgao']}.",
            "tema": f"Gestão de {local['tipo_processo']}",
            "urgencia": "MÉDIA",
            "proximos_passos": "Proceder com a conferência e despacho de tramitação",
        }

    categoria_objeto = local["categoria_objeto"]
    if categoria_objeto == "NÃO IDENTIFICADA":
        categoria_objeto = (
            ia_resultado.get("categoria_objeto") or categoria_objeto
        )
    tema_candidato = str(ia_resultado.get("tema") or "").strip()
    temas_genericos = {
        "processo administrativo sei-rn",
        f"processo de {local['tipo_processo']}".casefold(),
        f"gestão de {local['tipo_processo']}".casefold(),
        f"gestao de {local['tipo_processo']}".casefold(),
    }
    objeto_licitacao = (
        ia_resultado.get("objeto_licitacao")
        or (
            tema_candidato
            if tema_candidato.casefold() not in temas_genericos
            else "NÃO IDENTIFICADO"
        )
    )
    for campo, valor_local in (
        ("modalidade_licitacao", local["modalidade_licitacao"]),
        ("fase_licitacao", local["fase_licitacao"]),
    ):
        valor_ia = ia_resultado.get(campo)
        ia_resultado[campo] = (
            valor_local
            if valor_local not in {"NÃO IDENTIFICADA", "MÚLTIPLAS MENÇÕES — CONFIRMAR"}
            else valor_ia or valor_local
        )
    ia_resultado["categoria_objeto"] = categoria_objeto
    ia_resultado["objeto_licitacao"] = objeto_licitacao

    # Mescla órgão e tipo refinados
    orgao_final = local["orgao"]
    tipo_final = local["tipo_processo"]
    urgencia_final = (ia_resultado.get("urgencia") or "MÉDIA").upper()

    # Prepara payload consolidado para o orientador
    dados_para_orientador = {
        "numero": num_proc,
        "orgao": orgao_final,
        "regime_legal": local["regime_legal"],
        "tipo_processo": tipo_final,
        "urgencia": urgencia_final,
        "ids_documentos": local["ids_documentos"],
        "documentos_sei": local.get("documentos_sei", []),
        "contratos": local["contratos"],
        "medicoes": local["medicoes"],
        "empenhos": local["empenhos"],
        "notas_fiscais": local["notas_fiscais"],
        "valores": local["valores"],
        "empresa": local.get("empresa"),
        "cnpjs": local["cnpjs"],
        "processos_relacionados": local.get("processos_relacionados", []),
        "documentos_em_processos_relacionados": local.get("documentos_em_processos_relacionados", []),
        "tema": ia_resultado.get("tema") or local["tipo_processo"],
        "categoria_objeto": categoria_objeto,
        "objeto_licitacao": objeto_licitacao,
        "modalidade_licitacao": ia_resultado["modalidade_licitacao"],
        "fase_licitacao": ia_resultado["fase_licitacao"],
    }

    # 3. Orientação de Próximas Ações e Geração de Minuta Acertada
    orientacao = diagnosticar_e_orientar(dados_para_orientador)

    # 4. Persistência no Banco SQLite
    if usar_ia and len(texto_seguro) > 150:
        resumo_ia = str(ia_resultado.get("resumo", ""))
        modelo_ia_desc = (
            "Heurística local — IA indisponível"
            if resumo_ia.startswith((
                "[IA indisponível:",
                "[Diagnóstico gerado por regras locais - IA offline:",
            ))
            else "IA assistiva (provedor conforme configuração)"
        )
    else:
        modelo_ia_desc = "Heurística local"

    salvar_processo_completo(
        numero=num_proc,
        texto=texto_seguro,
        resumo=ia_resultado.get("resumo", orientacao["diagnostico"]),
        tema=ia_resultado.get("tema") or tipo_final,
        orgao=orgao_final,
        regime_legal=local["regime_legal"]["regime"],
        tipo_processo=tipo_final,
        categoria_objeto=categoria_objeto,
        objeto_licitacao=objeto_licitacao,
        modalidade_licitacao=ia_resultado["modalidade_licitacao"],
        fase_licitacao=ia_resultado["fase_licitacao"],
        urgencia=urgencia_final,
        caminho_pdf=str(caminho_pdf) if caminho_pdf else "",
        ids_documentos=", ".join(local["ids_documentos"]),
        contratos=", ".join(local["contratos"]),
        empenhos=", ".join(local["empenhos"]),
        notas_fiscais=", ".join(local["notas_fiscais"]),
        valores=", ".join(local["valores"]),
        origem=origem,
    )

    salvar_analise(
        numero_processo=num_proc,
        resumo=ia_resultado.get("resumo", orientacao["diagnostico"]),
        proximos_passos=orientacao["acao_recomendada"]["descricao"],
        erros_encontrados=ia_resultado.get("pendencias", ""),
        destino_sugerido=orientacao["unidade_destino"],
        tipo_documento_sei=orientacao["tipo_documento_sei"],
        assinatura_necessaria="Fiscal / Responsável",
        minuta_gerada=orientacao["minuta_padrao"],
        modelo_minuta_id=orientacao["acao_recomendada"]["modelo_id"],
        modelo_ia=modelo_ia_desc,
        orgao=orgao_final,
        regime_legal=local["regime_legal"]["regime"],
        tipo_processo=tipo_final,
    )

    # Registra tramitação inicial se informada
    salvar_tramitacao(
        numero_processo=num_proc,
        unidade=orientacao["unidade_destino"],
        tipo=orientacao["tipo_documento_sei"],
    )

    # Registra histórico de medição e pagamento se aplicável
    if local.get("medicoes"):
        import re
        from banco import salvar_medicao_completa
        from medicoes import pagamento_concluido
        medicoes_detectadas = local.get("medicoes", [])
        pagamento_confirmado = (
            pagamento_concluido(texto_seguro) if len(medicoes_detectadas) == 1 else False
        )
        for medicao in medicoes_detectadas:
            digitos = re.findall(r"\d+", str(medicao))
            if not digitos:
                continue
            uma_medicao = len(medicoes_detectadas) == 1
            salvar_medicao_completa(
                numero_processo=num_proc,
                contrato=(local["contratos"][0] if uma_medicao and local["contratos"] else ""),
                numero_medicao=int(digitos[0]),
                data_medicao=(local["datas"][0] if uma_medicao and local["datas"] else ""),
                valor_medicao=(local["valores"][0] if uma_medicao and local["valores"] else ""),
                empresa=(local.get("empresa") or "") if uma_medicao else "",
                cnpj=(local["cnpjs"][0] if uma_medicao and local["cnpjs"] else ""),
                nota_fiscal=(local["notas_fiscais"][0] if uma_medicao and local["notas_fiscais"] else ""),
                empenho=(local["empenhos"][0] if uma_medicao and local["empenhos"] else ""),
                ordem_bancaria=(local["ordens_bancarias"][0] if uma_medicao and local["ordens_bancarias"] else ""),
                status_pagamento=(
                    "PAGO" if pagamento_confirmado
                    else "AGUARDANDO CONFERÊNCIA" if uma_medicao
                    else "NÃO ASSOCIADO AUTOMATICAMENTE"
                ),
                documentos_sei=json.dumps(
                    local.get("documentos_sei", []),
                    ensure_ascii=False,
                ),
            )

    return {
        "numero": num_proc,
        "local": local,
        "ia": ia_resultado,
        "orientacao": orientacao,
        "minuta_gerada": orientacao["minuta_padrao"],
        "unidade_destino": orientacao["unidade_destino"],
        "tipo_documento_sei": orientacao["tipo_documento_sei"],
        "escopo_leitura": escopo_leitura or {
            "sem_falhas_detectadas": False,
            "observacao": "Escopo limitado ao texto fornecido; a completude da árvore e dos processos relacionados não foi verificada.",
        },
    }
