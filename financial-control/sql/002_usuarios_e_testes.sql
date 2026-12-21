-- =====================================================================
-- THE OLD BURGER | FINANCIAL CONTROL
-- Migração 002 — Primeiros usuários e testes de segurança
--
-- ANTES DE RODAR ESTE ARQUIVO:
--   1. Rode o 001_fundacao.sql com sucesso.
--   2. No painel do Supabase, em Authentication > Users, crie os DOIS
--      usuários (botão de adicionar usuário, criando com e-mail e senha
--      e deixando a opção de confirmar o e-mail automaticamente marcada).
--      Use senhas fortes e únicas. Não envie senhas ao Claude.
--   3. Nas configurações de Authentication, desative a opção que permite
--      novos usuários se cadastrarem sozinhos (Allow new users to sign up).
--
-- Rode cada BLOCO separadamente (selecione o bloco e clique em Run).
-- =====================================================================


-- ---------------------------------------------------------------------
-- BLOCO A — descubra o identificador (id) de cada usuário
-- ---------------------------------------------------------------------
select id, email, created_at
from auth.users
order by created_at;


-- ---------------------------------------------------------------------
-- BLOCO B — cadastre os perfis
-- Troque os textos entre aspas pelos ids do BLOCO A e pelos nomes.
-- ---------------------------------------------------------------------
insert into public.perfis (id, nome, papel) values
  ('COLE-AQUI-O-ID-DO-ADMINISTRADOR', 'Nome do administrador', 'administrador'),
  ('COLE-AQUI-O-ID-DO-OPERADOR',      'Nome do operador',      'operador');

-- Conferência: deve listar 2 linhas.
select id, nome, papel, ativo from public.perfis;


-- =====================================================================
-- TESTES DE SEGURANÇA (rode cada um separadamente)
-- O resultado esperado está escrito acima de cada teste.
-- =====================================================================

-- TESTE 1 — Visitante sem login não pode ler nada.
-- Esperado: ERRO "permission denied for table contas".
begin;
set local role anon;
select * from public.contas;
rollback;

-- TESTE 2 — O banco não permite apagar arquivos importados.
-- (Só faz sentido depois da primeira importação; por enquanto não há dados.)
-- Esperado: ERRO "Operação não permitida em arquivos_importados ...".
-- delete from public.arquivos_importados;

-- TESTE 3 — A auditoria não pode ser alterada.
-- Esperado: ERRO "Operação não permitida em auditoria ...".
update public.auditoria set acao = 'X';

-- TESTE 4 — Confirmar que há 4 contas cadastradas e o bucket é privado.
-- Esperado: 4 contas; public = false.
select count(*) as contas from public.contas;
select id, public, file_size_limit from storage.buckets where id = 'arquivos-originais';

-- TESTE 5 — A auditoria registrou os perfis criados.
-- Esperado: 2 linhas, acao = INSERT, tabela = perfis.
select quando, tabela, acao from public.auditoria order by id;
