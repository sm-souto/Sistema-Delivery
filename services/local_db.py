import hashlib
import hmac
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

_DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "delivery.db"

DEMO_EMAIL = "demo@saborexpress.com"
DEMO_PASSWORD = "123456"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"{salt_hex}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    candidate = _hash_password(password, salt_hex).split("$", 1)[1]
    return hmac.compare_digest(candidate, expected_hex)


class LocalDatabase:
    """Banco SQLite leve em disco para uso sem dependencias externas ou modo offline."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path else _DEFAULT_DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios_locais (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                criado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS perfis (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE,
                nome TEXT NOT NULL,
                telefone TEXT DEFAULT '',
                endereco TEXT DEFAULT '',
                criado_em TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES usuarios_locais(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS categorias (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                nome TEXT NOT NULL,
                descricao TEXT DEFAULT '',
                criado_em TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES usuarios_locais(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS produtos (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                categoria_id TEXT NOT NULL,
                nome TEXT NOT NULL,
                descricao TEXT DEFAULT '',
                preco REAL NOT NULL,
                disponivel INTEGER NOT NULL DEFAULT 1,
                imagem_url TEXT DEFAULT '',
                criado_em TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES usuarios_locais(id) ON DELETE CASCADE,
                FOREIGN KEY (categoria_id) REFERENCES categorias(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS pedidos (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                perfil_id TEXT,
                endereco_entrega TEXT NOT NULL,
                observacoes TEXT DEFAULT '',
                status TEXT NOT NULL,
                total REAL NOT NULL,
                criado_em TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES usuarios_locais(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS itens_pedido (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                pedido_id TEXT NOT NULL,
                produto_id TEXT NOT NULL,
                nome_produto TEXT NOT NULL,
                quantidade INTEGER NOT NULL,
                preco_unitario REAL NOT NULL,
                FOREIGN KEY (pedido_id) REFERENCES pedidos(id) ON DELETE CASCADE,
                FOREIGN KEY (produto_id) REFERENCES produtos(id) ON DELETE RESTRICT
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def register_user(
        self,
        email: str,
        password: str,
        nome: str,
        telefone: str = "",
        endereco: str = "",
    ) -> dict:
        clean_email = email.strip().lower()
        now = _utc_now_iso()
        user_id = str(uuid.uuid4())
        perfil_id = str(uuid.uuid4())
        pwd_hash = _hash_password(password)

        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM usuarios_locais WHERE email = ?", (clean_email,)
            ).fetchone()
            if existing:
                raise ValueError("E-mail já cadastrado.")

            self._conn.execute(
                "INSERT INTO usuarios_locais (id, email, password_hash, criado_em) VALUES (?, ?, ?, ?)",
                (user_id, clean_email, pwd_hash, now),
            )
            self._conn.execute(
                "INSERT INTO perfis (id, user_id, nome, telefone, endereco, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
                (perfil_id, user_id, nome.strip(), telefone.strip(), endereco.strip(), now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM perfis WHERE user_id = ?", (user_id,)).fetchone()
            return {"user_id": user_id, "email": clean_email, "perfil": dict(row)}

    def authenticate_user(self, email: str, password: str) -> dict | None:
        clean_email = email.strip().lower()
        with self._lock:
            user = self._conn.execute(
                "SELECT * FROM usuarios_locais WHERE email = ?", (clean_email,)
            ).fetchone()
            if not user or not _verify_password(password, user["password_hash"]):
                return None

            perfil = self._conn.execute(
                "SELECT * FROM perfis WHERE user_id = ?", (user["id"],)
            ).fetchone()
            if not perfil:
                perfil_id = str(uuid.uuid4())
                now = _utc_now_iso()
                nome = (clean_email.split("@")[0] or "Cliente")[:80]
                if len(nome) < 2:
                    nome = "Cliente"
                self._conn.execute(
                    "INSERT INTO perfis (id, user_id, nome, telefone, endereco, criado_em) VALUES (?, ?, ?, '', '', ?)",
                    (perfil_id, user["id"], nome, now),
                )
                self._conn.commit()
                perfil = self._conn.execute(
                    "SELECT * FROM perfis WHERE user_id = ?", (user["id"],)
                ).fetchone()

            return {"user_id": user["id"], "email": user["email"], "perfil": dict(perfil)}

    def ensure_demo_account(self) -> dict:
        """Garante a existencia da conta demo com perfil e cardapio de exemplo com fotos."""
        with self._lock:
            auth_data = self.authenticate_user(DEMO_EMAIL, DEMO_PASSWORD)
            if not auth_data:
                auth_data = self.register_user(
                    email=DEMO_EMAIL,
                    password=DEMO_PASSWORD,
                    nome="Cliente Demo",
                    telefone="(11) 99999-0000",
                    endereco="Av. Paulista, 1000 - Bela Vista, São Paulo",
                )
            user_id = auth_data["user_id"]
            has_cats = self._conn.execute(
                "SELECT id FROM categorias WHERE user_id = ? LIMIT 1", (user_id,)
            ).fetchone()
            if not has_cats:
                self.seed_sample_menu(user_id)
            return auth_data

    def update_profile(self, user_id: str, nome: str, telefone: str, endereco: str) -> dict | None:
        with self._lock:
            self._conn.execute(
                "UPDATE perfis SET nome = ?, telefone = ?, endereco = ? WHERE user_id = ?",
                (nome.strip(), telefone.strip(), endereco.strip(), user_id),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM perfis WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    # ---- Categorias ----

    def list_categories(self, user_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM categorias WHERE user_id = ? ORDER BY nome COLLATE NOCASE ASC",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_category(self, user_id: str, nome: str, descricao: str = "") -> dict:
        cat_id = str(uuid.uuid4())
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                "INSERT INTO categorias (id, user_id, nome, descricao, criado_em) VALUES (?, ?, ?, ?, ?)",
                (cat_id, user_id, nome.strip(), descricao.strip(), now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM categorias WHERE id = ?", (cat_id,)).fetchone()
            return dict(row)

    def update_category(self, user_id: str, category_id: str, nome: str, descricao: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE categorias SET nome = ?, descricao = ? WHERE id = ? AND user_id = ?",
                (nome.strip(), descricao.strip(), category_id, user_id),
            )
            self._conn.commit()

    def delete_category(self, user_id: str, category_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM categorias WHERE id = ? AND user_id = ?",
                (category_id, user_id),
            )
            self._conn.commit()

    # ---- Produtos ----

    def list_products(
        self,
        user_id: str,
        only_available: bool = False,
        product_ids: list[str] | None = None,
    ) -> list[dict]:
        with self._lock:
            sql = "SELECT * FROM produtos WHERE user_id = ?"
            params: list[object] = [user_id]
            if only_available:
                sql += " AND disponivel = 1"
            if product_ids is not None:
                if not product_ids:
                    return []
                placeholders = ",".join("?" for _ in product_ids)
                sql += f" AND id IN ({placeholders})"
                params.extend(product_ids)
            sql += " ORDER BY nome COLLATE NOCASE ASC"
            rows = self._conn.execute(sql, params).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["disponivel"] = bool(d.get("disponivel", 1))
                result.append(d)
            return result

    def create_product(
        self,
        user_id: str,
        categoria_id: str,
        nome: str,
        descricao: str,
        preco: float,
        disponivel: bool = True,
        imagem_url: str = "",
    ) -> dict:
        prod_id = str(uuid.uuid4())
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO produtos (id, user_id, categoria_id, nome, descricao, preco, disponivel, imagem_url, criado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prod_id,
                    user_id,
                    categoria_id.strip(),
                    nome.strip(),
                    descricao.strip(),
                    float(preco),
                    1 if disponivel else 0,
                    imagem_url.strip(),
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM produtos WHERE id = ?", (prod_id,)).fetchone()
            data = dict(row)
            data["disponivel"] = bool(data["disponivel"])
            return data

    def update_product(
        self,
        user_id: str,
        product_id: str,
        categoria_id: str,
        nome: str,
        descricao: str,
        preco: float,
        disponivel: bool,
        imagem_url: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE produtos
                SET categoria_id = ?, nome = ?, descricao = ?, preco = ?, disponivel = ?, imagem_url = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    categoria_id.strip(),
                    nome.strip(),
                    descricao.strip(),
                    float(preco),
                    1 if disponivel else 0,
                    imagem_url.strip(),
                    product_id,
                    user_id,
                ),
            )
            self._conn.commit()

    def delete_product(self, user_id: str, product_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM produtos WHERE id = ? AND user_id = ?",
                (product_id, user_id),
            )
            self._conn.commit()

    def seed_sample_menu(self, user_id: str) -> bool:
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM categorias WHERE user_id = ? LIMIT 1", (user_id,)
            ).fetchone()
            if existing:
                return False

            now = _utc_now_iso()
            cat_defs = [
                ("Lanches Artesanais", "Hambúrgueres e combos na brasa"),
                ("Pizzas", "Massa artesanal assada no forno"),
                ("Bebidas", "Refrigerantes, sucos e águas"),
                ("Sobremesas", "Doces artesanais para fechar o pedido"),
            ]
            cat_ids: dict[str, str] = {}
            for cname, cdesc in cat_defs:
                cid = str(uuid.uuid4())
                cat_ids[cname] = cid
                self._conn.execute(
                    "INSERT INTO categorias (id, user_id, nome, descricao, criado_em) VALUES (?, ?, ?, ?, ?)",
                    (cid, user_id, cname, cdesc, now),
                )

            sample_products = [
                (
                    cat_ids["Lanches Artesanais"],
                    "Burger Clássico Cheddar",
                    "Pão brioche, blend 160g, cheddar cremoso e bacon crocante.",
                    32.90,
                    "/images/burger_cheddar.jpg",
                ),
                (
                    cat_ids["Lanches Artesanais"],
                    "Combo Duplo Smash",
                    "Dois hambúrgueres smash 100g, queijo prato e batata rústica.",
                    44.50,
                    "/images/combo_smash.jpg",
                ),
                (
                    cat_ids["Lanches Artesanais"],
                    "Porção de Batata Rústica",
                    "Batatas rústicas crocantes com alecrim, páprica e molho da casa.",
                    22.90,
                    "/images/batata_rustica.jpg",
                ),
                (
                    cat_ids["Pizzas"],
                    "Pizza Calabresa Especial",
                    "Molho de tomate italiano, muçarela, calabresa fatiada e cebola roxa.",
                    54.00,
                    "/images/pizza_calabresa.jpg",
                ),
                (
                    cat_ids["Pizzas"],
                    "Pizza Margherita",
                    "Muçarela de búfala, tomate cereja e manjericão fresco.",
                    49.90,
                    "/images/pizza_margherita.jpg",
                ),
                (
                    cat_ids["Bebidas"],
                    "Refrigerante Lata 350ml",
                    "Super gelado, escolha o sabor nas observações.",
                    7.50,
                    "/images/refrigerante_lata.jpg",
                ),
                (
                    cat_ids["Bebidas"],
                    "Suco Natural de Laranja 500ml",
                    "Espremido na hora, sem adição de açúcar.",
                    12.00,
                    "/images/suco_laranja.jpg",
                ),
                (
                    cat_ids["Sobremesas"],
                    "Brownie com Sorvete",
                    "Brownie de chocolate meio amargo quentinho com sorvete de creme.",
                    19.90,
                    "/images/brownie_sorvete.jpg",
                ),
            ]
            for cid, pnome, pdesc, ppreco, pimg in sample_products:
                self._conn.execute(
                    """
                    INSERT INTO produtos (id, user_id, categoria_id, nome, descricao, preco, disponivel, imagem_url, criado_em)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (str(uuid.uuid4()), user_id, cid, pnome, pdesc, ppreco, pimg, now),
                )

            self._conn.commit()
            return True

    # ---- Pedidos ----

    def create_order(
        self,
        user_id: str,
        perfil_id: str | None,
        endereco_entrega: str,
        observacoes: str,
        total: float,
        items: list[dict],
    ) -> dict:
        pedido_id = str(uuid.uuid4())
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO pedidos (id, user_id, perfil_id, endereco_entrega, observacoes, status, total, criado_em)
                VALUES (?, ?, ?, ?, ?, 'Recebido', ?, ?)
                """,
                (pedido_id, user_id, perfil_id, endereco_entrega.strip(), observacoes.strip(), total, now),
            )
            for item in items:
                self._conn.execute(
                    """
                    INSERT INTO itens_pedido (id, user_id, pedido_id, produto_id, nome_produto, quantidade, preco_unitario)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        user_id,
                        pedido_id,
                        item["produto_id"],
                        item["nome_produto"],
                        int(item["quantidade"]),
                        float(item["preco_unitario"]),
                    ),
                )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
            return dict(row)

    def list_orders(self, user_id: str, limit: int = 50) -> tuple[list[dict], list[dict]]:
        with self._lock:
            orders = self._conn.execute(
                "SELECT * FROM pedidos WHERE user_id = ? ORDER BY criado_em DESC LIMIT ?",
                (user_id, max(1, limit)),
            ).fetchall()
            orders_list = [dict(o) for o in orders]
            if not orders_list:
                return [], []

            order_ids = [o["id"] for o in orders_list]
            placeholders = ",".join("?" for _ in order_ids)
            items = self._conn.execute(
                f"SELECT * FROM itens_pedido WHERE user_id = ? AND pedido_id IN ({placeholders})",
                [user_id, *order_ids],
            ).fetchall()
            return orders_list, [dict(it) for it in items]

    def update_order_status(self, user_id: str, order_id: str, new_status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE pedidos SET status = ? WHERE id = ? AND user_id = ?",
                (new_status.strip(), order_id, user_id),
            )
            self._conn.commit()

    def delete_order(self, user_id: str, order_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM pedidos WHERE id = ? AND user_id = ?",
                (order_id, user_id),
            )
            self._conn.commit()
