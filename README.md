# SaborExpress Delivery

![Banner SaborExpress Delivery](./assets/images/hero_banner.jpg)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Flet](https://img.shields.io/badge/Flet-Web%20%26%20Desktop-FF5722)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL%20%2B%20Auth-3ECF8E?logo=supabase&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Fallback%20Local-003B57?logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)

Aplicação web responsiva de **Delivery e Gestão de Cardápio** desenvolvida em **Python** com **Flet**, organizada no padrão arquitetural **MVC (Model-View-Controller)** e equipada com persistência híbrida: conecta-se ao **Supabase (Auth + PostgreSQL)** em produção ou opera automaticamente em **Modo Local (SQLite integrado)** quando executada sem variáveis de ambiente.

---

## Funcionalidades

- **Autenticação e Perfil de Usuário**
  - Cadastro e login integrados ao **Supabase Auth** ou ao banco **SQLite local** (com hash `PBKDF2-HMAC-SHA256` e *salt* individual).
  - Acesso rápido em 1 clique via **Conta Demo** no modo local, já populada com categorias, produtos e fotos.
  - Edição de nome, telefone e endereço padrão de entrega.

- **Cardápio Interativo**
  - Exibição de produtos em grade responsiva com fotos otimizadas, categoria, preço em BRL (`R$`) e selo de disponibilidade.
  - Busca textual e filtragem por chips/seletor de categorias executadas em memória para resposta imediata.
  - Carregamento automático de cardápio de exemplo com 1 clique quando vazio.

- **Carrinho e Finalização de Pedido**
  - Controle de quantidades, miniaturas dos itens, cálculo automático de subtotais e sincronização caso preços ou disponibilidade sejam alterados.
  - Seleção de forma de pagamento (`PIX`, `Cartão na entrega`, `Dinheiro`), endereço pré-preenchido e campo de observações.
  - Revalidação de disponibilidade e preços diretamente no banco no momento de fechar o pedido.

- **Acompanhamento em Tempo Real**
  - Histórico de pedidos com barra visual de progresso em 4 etapas: `Recebido` → `Em preparo` → `Saiu para entrega` → `Entregue` (além de `Cancelado`).
  - Atualização periódica em segundo plano (`RealtimeOrderWatcher`) com comparação de *snapshot* para evitar redesenhos desnecessários.
  - Cancelamento pelo cliente enquanto o pedido estiver em `Recebido` ou `Em preparo`.

- **Painel de Gerenciamento (Admin)**
  - Indicadores (KPIs) no topo: total de produtos, categorias, pedidos ativos e faturamento acumulado.
  - **CRUD completo** de Produtos (com seletor de fotos da galeria integrada ou URL personalizada), Categorias, Status de Pedidos e Perfil.

---

## Arquitetura do Projeto

O sistema separa responsabilidades em quatro camadas principais:

```text
Sistema-Delivery/
├── assets/
│   └── images/                  # Fotos otimizadas do banner e dos produtos
├── controllers/
│   ├── auth_controller.py       # Autenticação, sessão e perfil (Supabase / SQLite)
│   ├── cart_controller.py       # Estado, quantidades e sincronização do carrinho
│   └── order_controller.py      # CRUD de categorias, produtos, pedidos e cache TTL
├── models/
│   ├── order_model.py           # Entidades e validações de carrinho e pedidos
│   ├── product_model.py         # Entidades e validações de categorias e produtos
│   └── user_model.py            # Entidade e validações de usuário/perfil
├── services/
│   ├── local_db.py              # Banco SQLite local thread-safe e conta demo
│   ├── media_service.py         # Galeria e resolução automática de imagens
│   ├── realtime_service.py      # Monitoramento em segundo plano de pedidos
│   └── supabase_client.py       # Configuração e cliente isolado do Supabase
├── views/
│   ├── admin_view.py            # Painel administrativo (KPIs e CRUD)
│   ├── cart_view.py             # Tela de carrinho e checkout
│   ├── home_view.py             # Tela principal do cardápio e filtros
│   ├── login_view.py            # Tela de login, cadastro e acesso demo
│   ├── tracking_view.py         # Tela de acompanhamento de pedidos
│   └── ui_helpers.py            # Componentes visuais reutilizáveis e diálogos
├── Dockerfile                   # Imagem para execução containerizada
├── main.py                      # Ponto de entrada Flet, rotas de abas e servidor
└── requirements.txt             # Dependências Python
```

---

## Tecnologias Utilizadas

- **Linguagem:** Python 3.11+
- **Interface Gráfica / Web:** [Flet](https://flet.dev/) (Material 3)
- **Backend em Nuvem (opcional):** [Supabase](https://supabase.com/) (PostgreSQL + Supabase Auth + RLS)
- **Persistência Local (fallback automático):** SQLite (`sqlite3` nativo do Python)
- **Configuração e Deploy:** `python-dotenv` e `Docker`

---

## Como Executar Localmente

### 1. Clonar o repositório

```bash
git clone https://github.com/sm-souto/Sistema-Delivery.git
cd Sistema-Delivery
```

### 2. Criar ambiente virtual e instalar dependências

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Iniciar a aplicação

```bash
python main.py
```

O sistema abrirá automaticamente no navegador em `http://127.0.0.1:8080` (ou na próxima porta livre disponível).

> **Nota:** Se você não configurar um arquivo `.env`, o aplicativo iniciará automaticamente em **Modo Local (SQLite)**, salvando os dados em `data/delivery.db` e habilitando o botão **Entrar na Conta Demo (1 clique)**.

---

## Configuração com Supabase (Opcional)

Para utilizar o **Supabase** como backend em nuvem:

1. Crie um arquivo `.env` na raiz do projeto com suas credenciais públicas (`anon` / `publishable`):

```env
SUPABASE_URL=https://seu-projeto.supabase.co
SUPABASE_KEY=sua-chave-publica-anon
PORT=8080
```

2. No **SQL Editor** do Supabase, execute o script abaixo para criar as tabelas e políticas de segurança (**RLS**):

```sql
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
```

---

## Executando com Docker

```bash
docker build -t saborexpress-delivery .
docker run -p 8080:8080 --env-file .env saborexpress-delivery
```

Para rodar em container sem `.env` (modo SQLite local):

```bash
docker run -p 8080:8080 saborexpress-delivery
```

---

## Variáveis de Ambiente Suportadas

| Variável | Descrição | Padrão |
| :--- | :--- | :--- |
| `SUPABASE_URL` | URL do projeto no Supabase | *(vazio — usa SQLite local)* |
| `SUPABASE_KEY` | Chave pública (`anon`) do Supabase | *(vazio — usa SQLite local)* |
| `HOST` | Endereço de bind do servidor | `127.0.0.1` (`0.0.0.0` no Docker) |
| `PORT` | Porta HTTP da aplicação | `8080` (com busca automática se ocupada) |
| `FLET_VIEW` | Modo de exibição (`web_browser`, `app`, `hidden`, `headless`) | `web_browser` |
