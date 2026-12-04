#!/usr/bin/env bash
# Primeira execução: cria o ambiente virtual e instala as dependências.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo ">> Criando ambiente virtual e instalando dependências (só na primeira vez)..."
  python3 -m venv .venv || { echo "Instale o Python 3.10+ e tente de novo."; exit 1; }
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -r requirements.txt || exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo ">> Criei o arquivo .env. Abra-o, cole sua GEMINI_API_KEY e rode ./rodar.sh de novo."
  exit 0
fi
source .venv/bin/activate
streamlit run app.py
