import logging
import time

from controllers.auth_controller import AuthController
from controllers.cart_controller import CartController
from models.order_model import (
    Order,
    OrderItem,
    validate_order_data,
    validate_order_status,
)
from models.product_model import (
    Category,
    Product,
    validate_category_data,
    validate_image_url,
    validate_product_data,
)

logger = logging.getLogger(__name__)


def _is_missing_imagem_url_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "imagem_url" in msg and (
        "pgrst204" in msg or "42703" in msg or "column" in msg or "schema cache" in msg
    )


class OrderController:
    """Controller principal de Delivery: CRUD de categorias, produtos e pedidos."""

    def __init__(self, auth_controller: AuthController, cache_ttl_seconds: float = 20.0) -> None:
        self._auth = auth_controller
        self._cache_ttl = max(0.0, cache_ttl_seconds)
        self._supports_imagem_url = True
        self._cat_cache: dict[str, tuple[float, list[Category]]] = {}
        self._prod_cache: dict[str, tuple[float, list[Product]]] = {}

    def invalidate_cache(self) -> None:
        """Limpa o cache em memoria de categorias e produtos."""
        self._cat_cache.clear()
        self._prod_cache.clear()

    def _is_cache_valid(self, cached: tuple[float, list] | None) -> bool:
        if cached is None or self._cache_ttl <= 0:
            return False
        ts, _ = cached
        return (time.monotonic() - ts) < self._cache_ttl

    def list_categories(self, force_refresh: bool = False) -> tuple[bool, str, list[Category]]:
        """Lista todas as categorias do usuario autenticado (com cache curto)."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar.", []

        try:
            user_id = self._auth.require_auth()
            if not force_refresh:
                cached = self._cat_cache.get(user_id)
                if self._is_cache_valid(cached):
                    return True, "", list(cached[1])

            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                rows = self._auth.local_db.list_categories(user_id)
            else:
                assert self._auth.client is not None
                res = (
                    self._auth.client.table("categorias")
                    .select("*")
                    .eq("user_id", user_id)
                    .order("nome")
                    .execute()
                )
                rows = res.data or []

            categories = [Category.from_dict(row) for row in rows]
            self._cat_cache[user_id] = (time.monotonic(), list(categories))
            return True, "", categories
        except Exception as exc:
            logger.exception("Erro ao listar categorias: %s", exc)
            return False, "Não foi possível carregar as categorias no momento.", []

    def create_category(self, nome: str, descricao: str = "") -> tuple[bool, str]:
        """Cria uma nova categoria vinculada ao usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        ok, msg = validate_category_data(nome, descricao)
        if not ok:
            return False, msg

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.create_category(user_id, nome, descricao)
            else:
                assert self._auth.client is not None
                payload = {
                    "user_id": user_id,
                    "nome": nome.strip(),
                    "descricao": (descricao or "").strip(),
                }
                self._auth.client.table("categorias").insert(payload).execute()
            self.invalidate_cache()
            return True, "Categoria cadastrada com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao criar categoria: %s", exc)
            return False, "Não foi possível salvar a categoria no momento. Tente novamente."

    def update_category(self, category_id: str, nome: str, descricao: str = "") -> tuple[bool, str]:
        """Edita uma categoria existente do usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (category_id or "").strip():
            return False, "Categoria inválida."

        ok, msg = validate_category_data(nome, descricao)
        if not ok:
            return False, msg

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.update_category(user_id, category_id, nome, descricao)
            else:
                assert self._auth.client is not None
                payload = {
                    "nome": nome.strip(),
                    "descricao": (descricao or "").strip(),
                }
                self._auth.client.table("categorias").update(payload).eq("id", category_id).eq(
                    "user_id", user_id
                ).execute()
            self.invalidate_cache()
            return True, "Categoria atualizada com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao atualizar categoria: %s", exc)
            return False, "Não foi possível atualizar a categoria no momento."

    def delete_category(self, category_id: str) -> tuple[bool, str]:
        """Exclui uma categoria do usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (category_id or "").strip():
            return False, "Categoria inválida."

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.delete_category(user_id, category_id)
            else:
                assert self._auth.client is not None
                self._auth.client.table("categorias").delete().eq("id", category_id).eq(
                    "user_id", user_id
                ).execute()
            self.invalidate_cache()
            return True, "Categoria excluída com sucesso!"
        except Exception as exc:
            if "23503" in str(exc) or "foreign key" in str(exc).lower():
                return (
                    False,
                    "Não é possível excluir esta categoria pois existem produtos vinculados a ela.",
                )
            logger.exception("Erro ao excluir categoria: %s", exc)
            return False, "Não foi possível excluir a categoria no momento."

    def list_products(
        self,
        only_available: bool = False,
        categories: list[Category] | None = None,
        force_refresh: bool = False,
    ) -> tuple[bool, str, list[Product]]:
        """Lista os produtos do usuario autenticado com o nome da categoria."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar.", []

        try:
            user_id = self._auth.require_auth()
            if not force_refresh:
                cached = self._prod_cache.get(user_id)
                if self._is_cache_valid(cached):
                    cached_list = cached[1]
                    if only_available:
                        return True, "", [p for p in cached_list if p.disponivel]
                    return True, "", list(cached_list)

            if categories is not None:
                cat_map = {c.id: c.nome for c in categories}
            else:
                ok_cat, _, loaded_cats = self.list_categories(force_refresh=force_refresh)
                cat_map = {c.id: c.nome for c in loaded_cats} if ok_cat else {}

            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                rows = self._auth.local_db.list_products(user_id, only_available=False)
            else:
                assert self._auth.client is not None
                res = (
                    self._auth.client.table("produtos")
                    .select("*")
                    .eq("user_id", user_id)
                    .order("nome")
                    .execute()
                )
                rows = res.data or []

            products = [Product.from_dict(row, cat_map) for row in rows]
            self._prod_cache[user_id] = (time.monotonic(), list(products))

            if only_available:
                return True, "", [p for p in products if p.disponivel]
            return True, "", products
        except Exception as exc:
            logger.exception("Erro ao listar produtos: %s", exc)
            return False, "Não foi possível carregar o cardápio no momento.", []

    def create_product(
        self,
        nome: str,
        descricao: str,
        preco_texto: str,
        categoria_id: str,
        disponivel: bool = True,
        imagem_url: str = "",
    ) -> tuple[bool, str]:
        """Cadastra um novo produto vinculado a uma categoria e ao usuario."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        ok, msg, preco = validate_product_data(nome, descricao, preco_texto, categoria_id)
        if not ok or preco is None:
            return False, msg

        ok_img, img_result = validate_image_url(imagem_url)
        if not ok_img:
            return False, img_result

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.create_product(
                    user_id=user_id,
                    categoria_id=categoria_id,
                    nome=nome,
                    descricao=descricao,
                    preco=preco,
                    disponivel=disponivel,
                    imagem_url=img_result,
                )
            else:
                assert self._auth.client is not None
                payload: dict[str, object] = {
                    "user_id": user_id,
                    "categoria_id": categoria_id.strip(),
                    "nome": nome.strip(),
                    "descricao": (descricao or "").strip(),
                    "preco": preco,
                    "disponivel": bool(disponivel),
                }
                if self._supports_imagem_url and img_result:
                    payload["imagem_url"] = img_result
                try:
                    self._auth.client.table("produtos").insert(payload).execute()
                except Exception as exc:
                    if "imagem_url" in payload and _is_missing_imagem_url_error(exc):
                        self._supports_imagem_url = False
                        payload.pop("imagem_url", None)
                        self._auth.client.table("produtos").insert(payload).execute()
                    else:
                        raise

            self.invalidate_cache()
            return True, "Produto cadastrado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao criar produto: %s", exc)
            return False, "Não foi possível salvar o produto no momento. Tente novamente."

    def update_product(
        self,
        product_id: str,
        nome: str,
        descricao: str,
        preco_texto: str,
        categoria_id: str,
        disponivel: bool,
        imagem_url: str = "",
    ) -> tuple[bool, str]:
        """Atualiza um produto existente do usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (product_id or "").strip():
            return False, "Produto inválido."

        ok, msg, preco = validate_product_data(nome, descricao, preco_texto, categoria_id)
        if not ok or preco is None:
            return False, msg

        ok_img, img_result = validate_image_url(imagem_url)
        if not ok_img:
            return False, img_result

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.update_product(
                    user_id=user_id,
                    product_id=product_id,
                    categoria_id=categoria_id,
                    nome=nome,
                    descricao=descricao,
                    preco=preco,
                    disponivel=disponivel,
                    imagem_url=img_result,
                )
            else:
                assert self._auth.client is not None
                payload: dict[str, object] = {
                    "categoria_id": categoria_id.strip(),
                    "nome": nome.strip(),
                    "descricao": (descricao or "").strip(),
                    "preco": preco,
                    "disponivel": bool(disponivel),
                }
                if self._supports_imagem_url:
                    payload["imagem_url"] = img_result
                try:
                    self._auth.client.table("produtos").update(payload).eq("id", product_id).eq(
                        "user_id", user_id
                    ).execute()
                except Exception as exc:
                    if "imagem_url" in payload and _is_missing_imagem_url_error(exc):
                        self._supports_imagem_url = False
                        payload.pop("imagem_url", None)
                        self._auth.client.table("produtos").update(payload).eq("id", product_id).eq(
                            "user_id", user_id
                        ).execute()
                    else:
                        raise

            self.invalidate_cache()
            return True, "Produto atualizado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao atualizar produto: %s", exc)
            return False, "Não foi possível atualizar o produto no momento."

    def delete_product(self, product_id: str) -> tuple[bool, str]:
        """Exclui um produto do usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (product_id or "").strip():
            return False, "Produto inválido."

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.delete_product(user_id, product_id)
            else:
                assert self._auth.client is not None
                self._auth.client.table("produtos").delete().eq("id", product_id).eq(
                    "user_id", user_id
                ).execute()
            self.invalidate_cache()
            return True, "Produto excluído com sucesso!"
        except Exception as exc:
            if "23503" in str(exc) or "foreign key" in str(exc).lower():
                return (
                    False,
                    "Este produto já faz parte de pedidos anteriores. Marque-o como indisponível em vez de excluir.",
                )
            logger.exception("Erro ao excluir produto: %s", exc)
            return False, "Não foi possível excluir o produto no momento."

    def seed_sample_menu(self) -> tuple[bool, str]:
        """Popula categorias e produtos iniciais com fotos para testar rapidamente."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                created = self._auth.local_db.seed_sample_menu(user_id)
                if not created:
                    return False, "Você já possui categorias cadastradas no seu cardápio."
                self.invalidate_cache()
                return True, "Cardápio de exemplo carregado com sucesso!"

            assert self._auth.client is not None
            existing_cats = (
                self._auth.client.table("categorias")
                .select("id")
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
            if existing_cats.data:
                return False, "Você já possui categorias cadastradas no seu cardápio."

            sample_categories = [
                {"user_id": user_id, "nome": "Lanches Artesanais", "descricao": "Hambúrgueres e combos na brasa"},
                {"user_id": user_id, "nome": "Pizzas", "descricao": "Massa artesanal assada no forno"},
                {"user_id": user_id, "nome": "Bebidas", "descricao": "Refrigerantes, sucos e águas"},
                {"user_id": user_id, "nome": "Sobremesas", "descricao": "Doces artesanais para fechar o pedido"},
            ]
            cat_res = self._auth.client.table("categorias").insert(sample_categories).execute()
            cats = {row["nome"]: row["id"] for row in (cat_res.data or [])}

            sample_products = [
                {
                    "user_id": user_id,
                    "categoria_id": cats["Lanches Artesanais"],
                    "nome": "Burger Clássico Cheddar",
                    "descricao": "Pão brioche, blend 160g, cheddar cremoso e bacon crocante.",
                    "preco": 32.90,
                    "disponivel": True,
                    "imagem_url": "/images/burger_cheddar.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Lanches Artesanais"],
                    "nome": "Combo Duplo Smash",
                    "descricao": "Dois hambúrgueres smash 100g, queijo prato e batata rústica.",
                    "preco": 44.50,
                    "disponivel": True,
                    "imagem_url": "/images/combo_smash.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Lanches Artesanais"],
                    "nome": "Porção de Batata Rústica",
                    "descricao": "Batatas rústicas crocantes com alecrim, páprica e molho da casa.",
                    "preco": 22.90,
                    "disponivel": True,
                    "imagem_url": "/images/batata_rustica.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Pizzas"],
                    "nome": "Pizza Calabresa Especial",
                    "descricao": "Molho de tomate italiano, muçarela, calabresa fatiada e cebola roxa.",
                    "preco": 54.00,
                    "disponivel": True,
                    "imagem_url": "/images/pizza_calabresa.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Pizzas"],
                    "nome": "Pizza Margherita",
                    "descricao": "Muçarela de búfala, tomate cereja e manjericão fresco.",
                    "preco": 49.90,
                    "disponivel": True,
                    "imagem_url": "/images/pizza_margherita.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Bebidas"],
                    "nome": "Refrigerante Lata 350ml",
                    "descricao": "Super gelado, escolha o sabor nas observações.",
                    "preco": 7.50,
                    "disponivel": True,
                    "imagem_url": "/images/refrigerante_lata.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Bebidas"],
                    "nome": "Suco Natural de Laranja 500ml",
                    "descricao": "Espremido na hora, sem adição de açúcar.",
                    "preco": 12.00,
                    "disponivel": True,
                    "imagem_url": "/images/suco_laranja.jpg",
                },
                {
                    "user_id": user_id,
                    "categoria_id": cats["Sobremesas"],
                    "nome": "Brownie com Sorvete",
                    "descricao": "Brownie de chocolate meio amargo quentinho com sorvete de creme.",
                    "preco": 19.90,
                    "disponivel": True,
                    "imagem_url": "/images/brownie_sorvete.jpg",
                },
            ]

            try:
                if not self._supports_imagem_url:
                    for item in sample_products:
                        item.pop("imagem_url", None)
                self._auth.client.table("produtos").insert(sample_products).execute()
            except Exception as exc:
                if _is_missing_imagem_url_error(exc):
                    self._supports_imagem_url = False
                    for item in sample_products:
                        item.pop("imagem_url", None)
                    self._auth.client.table("produtos").insert(sample_products).execute()
                else:
                    raise

            self.invalidate_cache()
            return True, "Cardápio de exemplo carregado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao popular cardapio de exemplo: %s", exc)
            return False, "Não foi possível carregar o cardápio de exemplo no momento."

    def create_order_from_cart(
        self,
        cart_controller: CartController,
        endereco_entrega: str,
        observacoes: str = "",
    ) -> tuple[bool, str]:
        """Cria um pedido e seus itens a partir do carrinho, validando precos no banco."""
        if not self._auth.is_authenticated():
            return False, "Faça login para finalizar seu pedido."

        cart_items = cart_controller.get_items()
        if not cart_items:
            return False, "Seu carrinho está vazio."

        ok, msg = validate_order_data(endereco_entrega, observacoes)
        if not ok:
            return False, msg

        try:
            user_id = self._auth.require_auth()
            cart_ids = [item.product.id for item in cart_items]

            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                rows = self._auth.local_db.list_products(user_id, product_ids=cart_ids)
            else:
                assert self._auth.client is not None
                prod_res = (
                    self._auth.client.table("produtos")
                    .select("id,nome,preco,disponivel")
                    .eq("user_id", user_id)
                    .in_("id", cart_ids)
                    .execute()
                )
                rows = prod_res.data or []

            produto_map = {str(r["id"]): Product.from_dict(r) for r in rows}
            verified_items: list[dict] = []
            total = 0.0

            for item in cart_items:
                db_prod = produto_map.get(item.product.id)
                if db_prod is None or not db_prod.disponivel:
                    return (
                        False,
                        f"O produto '{item.product.nome}' não está mais disponível.",
                    )
                if item.quantidade <= 0 or item.quantidade > 100:
                    return False, "Quantidade inválida no carrinho."
                subtotal = round(db_prod.preco * item.quantidade, 2)
                total = round(total + subtotal, 2)
                verified_items.append(
                    {
                        "user_id": user_id,
                        "produto_id": db_prod.id,
                        "nome_produto": db_prod.nome,
                        "quantidade": item.quantidade,
                        "preco_unitario": db_prod.preco,
                    }
                )

            if total <= 0:
                return False, "Não foi possível calcular o total do pedido."

            perfil_id = (
                self._auth.usuario_atual.id
                if self._auth.usuario_atual and self._auth.usuario_atual.id
                else None
            )

            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.create_order(
                    user_id=user_id,
                    perfil_id=perfil_id,
                    endereco_entrega=endereco_entrega,
                    observacoes=observacoes,
                    total=total,
                    items=verified_items,
                )
                cart_controller.clear()
                return True, "Pedido realizado com sucesso!"

            assert self._auth.client is not None
            order_payload = {
                "user_id": user_id,
                "perfil_id": perfil_id,
                "endereco_entrega": endereco_entrega.strip(),
                "observacoes": (observacoes or "").strip(),
                "status": "Recebido",
                "total": total,
            }
            order_res = self._auth.client.table("pedidos").insert(order_payload).execute()
            order_rows = order_res.data or []
            if not order_rows:
                return False, "Não foi possível registrar o pedido no momento."

            pedido_id = str(order_rows[0]["id"])
            for row in verified_items:
                row["pedido_id"] = pedido_id

            try:
                self._auth.client.table("itens_pedido").insert(verified_items).execute()
            except Exception as exc:
                logger.exception("Erro ao salvar itens do pedido: %s", exc)
                try:
                    self._auth.client.table("pedidos").delete().eq("id", pedido_id).eq(
                        "user_id", user_id
                    ).execute()
                except Exception:
                    pass
                return False, "Não foi possível salvar os itens do pedido. Tente novamente."

            cart_controller.clear()
            return True, "Pedido realizado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao finalizar pedido: %s", exc)
            return False, "Não foi possível finalizar o pedido no momento. Tente novamente."

    def list_orders(self, limit: int = 50) -> tuple[bool, str, list[Order]]:
        """Lista os pedidos mais recentes do usuario autenticado com seus respectivos itens."""
        if not self._auth.is_authenticated():
            return False, "Faça login para visualizar seus pedidos.", []

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                orders_data, items_data = self._auth.local_db.list_orders(user_id, limit=limit)
            else:
                assert self._auth.client is not None
                orders_res = (
                    self._auth.client.table("pedidos")
                    .select("*")
                    .eq("user_id", user_id)
                    .order("criado_em", desc=True)
                    .limit(max(1, limit))
                    .execute()
                )
                orders_data = orders_res.data or []
                if not orders_data:
                    return True, "", []

                order_ids = [str(row["id"]) for row in orders_data]
                items_res = (
                    self._auth.client.table("itens_pedido")
                    .select("*")
                    .eq("user_id", user_id)
                    .in_("pedido_id", order_ids)
                    .execute()
                )
                items_data = items_res.data or []

            if not orders_data:
                return True, "", []

            items_by_order: dict[str, list[OrderItem]] = {}
            for row in items_data:
                item = OrderItem.from_dict(row)
                items_by_order.setdefault(item.pedido_id, []).append(item)

            orders = [
                Order.from_dict(row, itens=items_by_order.get(str(row.get("id", "")), []))
                for row in orders_data
            ]
            return True, "", orders
        except Exception as exc:
            logger.exception("Erro ao listar pedidos: %s", exc)
            return False, "Não foi possível carregar seus pedidos no momento.", []

    def update_order_status(self, order_id: str, new_status: str) -> tuple[bool, str]:
        """Atualiza o status de um pedido do usuario autenticado."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (order_id or "").strip():
            return False, "Pedido inválido."

        ok, msg = validate_order_status(new_status)
        if not ok:
            return False, msg

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.update_order_status(user_id, order_id, new_status)
            else:
                assert self._auth.client is not None
                self._auth.client.table("pedidos").update({"status": new_status.strip()}).eq(
                    "id", order_id
                ).eq("user_id", user_id).execute()
            return True, f"Status atualizado para '{new_status.strip()}'."
        except Exception as exc:
            logger.exception("Erro ao atualizar status do pedido: %s", exc)
            return False, "Não foi possível atualizar o status do pedido no momento."

    def delete_order(self, order_id: str) -> tuple[bool, str]:
        """Exclui um pedido do usuario autenticado (itens removidos em cascata)."""
        if not self._auth.is_authenticated():
            return False, "Faça login para continuar."

        if not (order_id or "").strip():
            return False, "Pedido inválido."

        try:
            user_id = self._auth.require_auth()
            if self._auth.mode == "local":
                assert self._auth.local_db is not None
                self._auth.local_db.delete_order(user_id, order_id)
            else:
                assert self._auth.client is not None
                self._auth.client.table("pedidos").delete().eq("id", order_id).eq(
                    "user_id", user_id
                ).execute()
            return True, "Pedido excluído com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao excluir pedido: %s", exc)
            return False, "Não foi possível excluir o pedido no momento."
