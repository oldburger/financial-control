-- =====================================================================
-- THE OLD BURGER | FINANCIAL CONTROL
-- Migração 003 — Importação atômica e lista de nomes de usuários
--
-- Rode no SQL Editor do Supabase, uma única vez, depois do 001 e 002.
-- =====================================================================

begin;

-- Grava o arquivo e todas as suas linhas em uma única transação:
-- ou entra tudo, ou nada entra. As regras de acesso (RLS) continuam
-- valendo para quem chama a função.
create or replace function public.importar_arquivo(p_arquivo jsonb, p_linhas jsonb)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_id uuid := (p_arquivo ->> 'id')::uuid;
begin
  insert into public.arquivos_importados (
    id, fonte, conta_id, nome_original, hash_sha256, tamanho_bytes,
    storage_path, layout_assinatura, periodo_inicio, periodo_fim,
    qtd_lidas, qtd_importadas, qtd_ignoradas, qtd_erros,
    status, importado_por, observacao
  ) values (
    v_id,
    p_arquivo ->> 'fonte',
    nullif(p_arquivo ->> 'conta_id', '')::uuid,
    p_arquivo ->> 'nome_original',
    p_arquivo ->> 'hash_sha256',
    (p_arquivo ->> 'tamanho_bytes')::bigint,
    p_arquivo ->> 'storage_path',
    p_arquivo ->> 'layout_assinatura',
    nullif(p_arquivo ->> 'periodo_inicio', '')::date,
    nullif(p_arquivo ->> 'periodo_fim', '')::date,
    (p_arquivo ->> 'qtd_lidas')::integer,
    (p_arquivo ->> 'qtd_importadas')::integer,
    (p_arquivo ->> 'qtd_ignoradas')::integer,
    (p_arquivo ->> 'qtd_erros')::integer,
    'confirmada',
    auth.uid(),
    nullif(p_arquivo ->> 'observacao', '')
  );

  insert into public.linhas_importadas (arquivo_id, fonte, numero_linha, chave_registro, dados)
  select v_id,
         p_arquivo ->> 'fonte',
         (l ->> 'numero_linha')::integer,
         l ->> 'chave_registro',
         l -> 'dados'
  from jsonb_array_elements(p_linhas) as l;

  return v_id;
end;
$$;

revoke execute on function public.importar_arquivo(jsonb, jsonb) from public, anon;
grant  execute on function public.importar_arquivo(jsonb, jsonb) to authenticated;

-- Nomes dos usuários ativos (o operador não enxerga a tabela de perfis
-- inteira, mas precisa ver quem fez cada importação).
create or replace function public.nomes_usuarios()
returns table (id uuid, nome text)
language sql stable security definer
set search_path = ''
as $$
  select p.id, p.nome
  from public.perfis p
  where public.papel_atual() is not null
$$;

revoke execute on function public.nomes_usuarios() from public, anon;
grant  execute on function public.nomes_usuarios() to authenticated;

commit;
