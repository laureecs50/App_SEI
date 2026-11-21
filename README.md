# 🧭 COADI-SPI-GAEB · Painel de Análise SEI-RN

Sistema de apoio à análise de processos do **SEI-RN**, com IA híbrida
(**Ollama** local → **Gemini** na nuvem), foco em **Lei 14.133/2021**,
contratos administrativos, obras públicas e fiscalização.

Interface **Streamlit** com visual branco + azul delicado, cards
artísticos e navegação clara.

---

## 📦 Estrutura do Projeto

├── app.py # Interface Streamlit (painel visual)
├── analisador_sei.py # Orquestrador central (regex + IA + banco)
├── banco.py # SQLite, schema e CRUD
├── ia_local.py # Ollama + Gemini (fallback)
├── robo_sei.py # Robô Selenium para o SEI-RN
├── utils.py # Regex, extrações, normalização
├── medicoes.py # Análise de medições de obra
├── contratos.py # Análise de contratos
├── empenhos.py # Análise de empenhos
├── pagamentos.py # Análise de pagamentos / OB
├── obras.py # Consolidação de obras
├── requirements.txt # Dependências
├── .gitignore # Arquivos ignorados (seguro)
├── .env.example # Modelo de variáveis de ambiente
├── dados/ # (auto) banco SQLite
├── pdfs_processos/ # (auto) PDFs baixados
└── templates/ # (auto) modelos .docx

---

## ⚙️ Requisitos

- **Python 3.10+**
- **Google Chrome** (para o Selenium)
- **Ollama** instalado e rodando (opcional, mas recomendado)
- **Chave Gemini** (opcional, fallback quando Ollama off)

---

## 🚀 Instalação

### 1. Clonar e criar ambiente

```bash
git clone <seu-repo> coadi-gaeb
cd coadi-gaeb

python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux/Mac
source .venv/bin/activate