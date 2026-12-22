# THE OLD BURGER | FINANCIAL CONTROL

Sistema financeiro online (Streamlit + Supabase). Repositório privado: nunca envie
extratos, planilhas ou chaves para cá (o `.gitignore` bloqueia CSV e Excel).

## Banco de dados (Supabase > SQL Editor, nesta ordem)
1. `sql/001_fundacao.sql`
2. `sql/002_usuarios_e_testes.sql`
3. `sql/003_importacao.sql`

## Publicação (Streamlit Community Cloud)
- Arquivo principal: `app.py`
- Em *Secrets*, use o modelo de `.streamlit/secrets.toml.example`
  (somente URL do projeto e chave pública; jamais a chave secreta).

## Testes
`python -m unittest discover -s tests`
