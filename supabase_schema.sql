-- Schema SQL para Supabase (PostgreSQL) - SaborExpress Delivery
-- Execute no SQL Editor do Supabase.

create extension if not exists "pgcrypto";

create table if not exists public.perfis (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references auth.users(id) on delete cascade,
    nome text not null,
    telefone text default '',
    endereco text default '',
    criado_em timestamptz not null default now()
);

create table if not exists public.categorias (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    nome text not null,
    descricao text default '',
    criado_em timestamptz not null default now()
);

create table if not exists public.produtos (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    categoria_id uuid not null references public.categorias(id) on delete restrict,
    nome text not null,
    descricao text default '',
    preco numeric(10, 2) not null,
    disponivel boolean not null default true,
    imagem_url text default '',
    criado_em timestamptz not null default now()
);

-- Migracao segura caso a tabela public.produtos ja exista sem imagem_url:
alter table public.produtos
    add column if not exists imagem_url text default '';

create table if not exists public.pedidos (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    perfil_id uuid references public.perfis(id) on delete set null,
    endereco_entrega text not null,
    observacoes text default '',
    status text not null default 'Recebido',
    total numeric(10, 2) not null,
    criado_em timestamptz not null default now()
);

create table if not exists public.itens_pedido (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    pedido_id uuid not null references public.pedidos(id) on delete cascade,
    produto_id uuid not null references public.produtos(id) on delete restrict,
    nome_produto text not null,
    quantidade integer not null,
    preco_unitario numeric(10, 2) not null
);

-- Indices para melhorar performance de consulta
create index if not exists idx_categorias_user on public.categorias(user_id);
create index if not exists idx_produtos_user on public.produtos(user_id);
create index if not exists idx_pedidos_user_criado on public.pedidos(user_id, criado_em desc);
create index if not exists idx_itens_pedido_pedido on public.itens_pedido(pedido_id);

-- Row Level Security (RLS)
alter table public.perfis enable row level security;
alter table public.categorias enable row level security;
alter table public.produtos enable row level security;
alter table public.pedidos enable row level security;
alter table public.itens_pedido enable row level security;

create policy "perfis_owner" on public.perfis
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "categorias_owner" on public.categorias
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "produtos_owner" on public.produtos
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "pedidos_owner" on public.pedidos
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "itens_pedido_owner" on public.itens_pedido
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
