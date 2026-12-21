-- =====================================================================
-- THE OLD BURGER | FINANCIAL CONTROL
-- Migração 001 — Fundação: perfis, contas, arquivos importados,
-- linhas originais, auditoria, segurança (RLS) e bucket privado.
--
-- COMO USAR: cole o arquivo inteiro no SQL Editor do Supabase e
-- clique em Run. Execute uma única vez.
-- Se aparecer erro, copie a mensagem completa e envie ao Claude.
-- Nada aqui apaga dados existentes; o projeto deve estar vazio.
-- =====================================================================

begin;

-- ---------------------------------------------------------------------
-- 1. PERFIS (um por usuário do Supabase Auth)
-- ---------------------------------------------------------------------
create table public.perfis (
  id        uuid primary key references auth.users (id) on delete restrict,
  nome      text not null,
  papel     text not null check (papel in ('administrador', 'operador')),
  ativo     boolean not null default true,
  criado_em timestamptz not null default now()
);

-- Funções de apoio às regras de acesso. SECURITY DEFINER evita
-- recursão nas políticas da própria tabela de perfis.
create function public.papel_atual()
returns text
language sql stable security definer
set search_path = ''
as $$
  select p.papel from public.perfis p where p.id = auth.uid() and p.ativo
$$;

create function public.eh_admin()
returns boolean
language sql stable security definer
set search_path = ''
as $$
  select coalesce((select p.papel = 'administrador'
                   from public.perfis p
                   where p.id = auth.uid() and p.ativo), false)
$$;

-- ---------------------------------------------------------------------
-- 2. CONTAS (onde o dinheiro passa)
-- ---------------------------------------------------------------------
create table public.contas (
  id        uuid primary key default gen_random_uuid(),
  nome      text not null unique,
  tipo      text not null check (tipo in
              ('banco_principal', 'mercado_pago', 'brendi', 'conta_passagem')),
  criada_em timestamptz not null default now()
);

insert into public.contas (nome, tipo) values
  ('Conta principal (CNPJ)',           'banco_principal'),
  ('Mercado Pago',                     'mercado_pago'),
  ('Saldo Brendi',                     'brendi'),
  ('Conta pessoal (passagem do iFood)', 'conta_passagem');

-- ---------------------------------------------------------------------
-- 3. ARQUIVOS IMPORTADOS (um registro por importação)
-- ---------------------------------------------------------------------
create table public.arquivos_importados (
  id                uuid primary key default gen_random_uuid(),
  fonte             text not null check (fonte in (
                      'brendi_pedidos', 'ifood_pedidos', 'food99_pedidos',
                      'mercado_pago', 'extrato_banco', 'brendi_extrato',
                      'extrato_conta_passagem')),
  conta_id          uuid references public.contas (id),
  nome_original     text not null,
  hash_sha256       text not null,
  tamanho_bytes     bigint not null check (tamanho_bytes >= 0),
  storage_path      text not null,
  layout_assinatura text,            -- identifica o conjunto de colunas do arquivo
  periodo_inicio    date,
  periodo_fim       date,
  qtd_lidas         integer not null default 0,
  qtd_importadas    integer not null default 0,
  qtd_ignoradas     integer not null default 0,
  qtd_erros         integer not null default 0,
  status            text not null default 'confirmada'
                      check (status in ('confirmada', 'erro', 'estornada')),
  importado_por     uuid not null references public.perfis (id),
  importado_em      timestamptz not null default now(),
  estornado_por     uuid references public.perfis (id),
  estornado_em      timestamptz,
  motivo_estorno    text,
  observacao        text
);

-- O mesmo arquivo (mesmo conteúdo) não pode ser confirmado duas vezes.
create unique index arquivos_hash_unico
  on public.arquivos_importados (fonte, hash_sha256)
  where status = 'confirmada';

-- ---------------------------------------------------------------------
-- 4. LINHAS ORIGINAIS (cada linha do arquivo, preservada)
-- ---------------------------------------------------------------------
create table public.linhas_importadas (
  id             bigint generated always as identity primary key,
  arquivo_id     uuid not null references public.arquivos_importados (id),
  fonte          text not null,
  numero_linha   integer not null,
  chave_registro text not null,       -- identidade da linha, para barrar duplicidade
  dados          jsonb not null,      -- linha original, sem alterações
  ativa          boolean not null default true,
  unique (arquivo_id, numero_linha)
);

-- Uma mesma linha não entra duas vezes, mesmo vinda de arquivos diferentes
-- (por exemplo, extratos com períodos que se sobrepõem).
create unique index linhas_chave_unica
  on public.linhas_importadas (fonte, chave_registro)
  where ativa;

create index linhas_por_arquivo on public.linhas_importadas (arquivo_id);

-- ---------------------------------------------------------------------
-- 5. AUDITORIA (somente inclusão)
-- ---------------------------------------------------------------------
create table public.auditoria (
  id         bigint generated always as identity primary key,
  quando     timestamptz not null default now(),
  usuario_id uuid,
  tabela     text not null,
  registro   text,
  acao       text not null,
  antes      jsonb,
  depois     jsonb
);

create function public.registrar_auditoria()
returns trigger
language plpgsql security definer
set search_path = ''
as $$
declare
  reg text;
begin
  if tg_op = 'DELETE' then
    reg := to_jsonb(old) ->> 'id';
  else
    reg := to_jsonb(new) ->> 'id';
  end if;

  insert into public.auditoria (usuario_id, tabela, registro, acao, antes, depois)
  values (
    auth.uid(), tg_table_name, reg, tg_op,
    case when tg_op in ('UPDATE', 'DELETE') then to_jsonb(old) end,
    case when tg_op in ('INSERT', 'UPDATE') then to_jsonb(new) end
  );

  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end;
$$;

create trigger auditar_perfis
  after insert or update or delete on public.perfis
  for each row execute function public.registrar_auditoria();

create trigger auditar_contas
  after insert or update or delete on public.contas
  for each row execute function public.registrar_auditoria();

create trigger auditar_arquivos
  after insert or update or delete on public.arquivos_importados
  for each row execute function public.registrar_auditoria();

-- ---------------------------------------------------------------------
-- 6. PROTEÇÕES: nada financeiro é apagado; histórico não é reescrito
-- ---------------------------------------------------------------------
create function public.bloquear_alteracao()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  raise exception
    'Operação não permitida em %: registros não podem ser apagados nem reescritos (use estorno lógico).',
    tg_table_name;
end;
$$;

create trigger auditoria_imutavel
  before update or delete on public.auditoria
  for each row execute function public.bloquear_alteracao();

create trigger arquivos_sem_exclusao
  before delete on public.arquivos_importados
  for each row execute function public.bloquear_alteracao();

create trigger linhas_sem_exclusao
  before delete on public.linhas_importadas
  for each row execute function public.bloquear_alteracao();

create trigger perfis_sem_exclusao
  before delete on public.perfis
  for each row execute function public.bloquear_alteracao();

create trigger contas_sem_exclusao
  before delete on public.contas
  for each row execute function public.bloquear_alteracao();

-- Em um arquivo importado só mudam os campos do estorno lógico.
create function public.proteger_arquivo()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if (old.fonte, old.conta_id, old.nome_original, old.hash_sha256,
      old.tamanho_bytes, old.storage_path, old.layout_assinatura,
      old.qtd_lidas, old.qtd_importadas, old.qtd_ignoradas, old.qtd_erros,
      old.importado_por, old.importado_em)
     is distinct from
     (new.fonte, new.conta_id, new.nome_original, new.hash_sha256,
      new.tamanho_bytes, new.storage_path, new.layout_assinatura,
      new.qtd_lidas, new.qtd_importadas, new.qtd_ignoradas, new.qtd_erros,
      new.importado_por, new.importado_em) then
    raise exception 'Dados originais de uma importação não podem ser alterados.';
  end if;
  return new;
end;
$$;

create trigger arquivos_campos_protegidos
  before update on public.arquivos_importados
  for each row execute function public.proteger_arquivo();

-- Em uma linha importada só muda o indicador "ativa" (estorno lógico).
create function public.proteger_linha()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if (old.arquivo_id, old.fonte, old.numero_linha, old.chave_registro, old.dados)
     is distinct from
     (new.arquivo_id, new.fonte, new.numero_linha, new.chave_registro, new.dados) then
    raise exception 'A linha original importada não pode ser alterada.';
  end if;
  return new;
end;
$$;

create trigger linhas_campos_protegidos
  before update on public.linhas_importadas
  for each row execute function public.proteger_linha();

-- ---------------------------------------------------------------------
-- 7. PERMISSÕES E RLS (acesso negado por padrão)
-- ---------------------------------------------------------------------
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;

revoke all on all tables    in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;

revoke execute on function public.papel_atual()        from public, anon;
revoke execute on function public.eh_admin()           from public, anon;
revoke execute on function public.registrar_auditoria() from public, anon, authenticated;
revoke execute on function public.bloquear_alteracao()  from public, anon, authenticated;
revoke execute on function public.proteger_arquivo()    from public, anon, authenticated;
revoke execute on function public.proteger_linha()      from public, anon, authenticated;

grant execute on function public.papel_atual() to authenticated;
grant execute on function public.eh_admin()    to authenticated;

grant select, insert, update on public.perfis              to authenticated;
grant select, insert, update on public.contas              to authenticated;
grant select, insert, update on public.arquivos_importados to authenticated;
grant select, insert, update on public.linhas_importadas   to authenticated;
grant select                 on public.auditoria           to authenticated;
-- Nenhum DELETE é concedido a ninguém.

alter table public.perfis              enable row level security;
alter table public.contas              enable row level security;
alter table public.arquivos_importados enable row level security;
alter table public.linhas_importadas   enable row level security;
alter table public.auditoria           enable row level security;

-- Perfis: cada um vê o próprio; o administrador vê e gerencia todos.
create policy perfis_leitura on public.perfis
  for select to authenticated
  using (id = auth.uid() or public.eh_admin());

create policy perfis_criacao on public.perfis
  for insert to authenticated
  with check (public.eh_admin());

create policy perfis_edicao on public.perfis
  for update to authenticated
  using (public.eh_admin()) with check (public.eh_admin());

-- Contas: leitura para ambos; só o administrador cadastra e altera.
create policy contas_leitura on public.contas
  for select to authenticated
  using (public.papel_atual() is not null);

create policy contas_criacao on public.contas
  for insert to authenticated
  with check (public.eh_admin());

create policy contas_edicao on public.contas
  for update to authenticated
  using (public.eh_admin()) with check (public.eh_admin());

-- Arquivos importados: ambos leem e importam; só o administrador estorna.
create policy arquivos_leitura on public.arquivos_importados
  for select to authenticated
  using (public.papel_atual() is not null);

create policy arquivos_importacao on public.arquivos_importados
  for insert to authenticated
  with check (public.papel_atual() is not null and importado_por = auth.uid());

create policy arquivos_estorno on public.arquivos_importados
  for update to authenticated
  using (public.eh_admin()) with check (public.eh_admin());

-- Linhas importadas: mesma lógica.
create policy linhas_leitura on public.linhas_importadas
  for select to authenticated
  using (public.papel_atual() is not null);

create policy linhas_importacao on public.linhas_importadas
  for insert to authenticated
  with check (public.papel_atual() is not null);

create policy linhas_estorno on public.linhas_importadas
  for update to authenticated
  using (public.eh_admin()) with check (public.eh_admin());

-- Auditoria: somente o administrador consulta. Ninguém grava direto.
create policy auditoria_leitura on public.auditoria
  for select to authenticated
  using (public.eh_admin());

-- ---------------------------------------------------------------------
-- 8. ARMAZENAMENTO PRIVADO DOS ARQUIVOS ORIGINAIS
-- ---------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit)
values ('arquivos-originais', 'arquivos-originais', false, 10485760)
on conflict (id) do nothing;

-- Ler e enviar: somente usuários ativos. Sem edição nem exclusão.
create policy originais_leitura on storage.objects
  for select to authenticated
  using (bucket_id = 'arquivos-originais' and public.papel_atual() is not null);

create policy originais_envio on storage.objects
  for insert to authenticated
  with check (bucket_id = 'arquivos-originais' and public.papel_atual() is not null);

commit;
