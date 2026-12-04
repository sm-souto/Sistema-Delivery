from typing import Callable
import flet as ft

from controllers.auth_controller import AuthController
from controllers.cart_controller import CartController
from controllers.order_controller import OrderController
from models.product_model import Category, Product, format_brl
from services.media_service import HERO_BANNER_IMAGE, resolve_product_image
from views.ui_helpers import flat_card, product_image, show_feedback


def build_home_view(
    page: ft.Page,
    auth_controller: AuthController,
    cart_controller: CartController,
    order_controller: OrderController,
    on_cart_changed: Callable[[], None],
    on_go_admin: Callable[[], None],
    on_auth_required: Callable[[], None],
) -> ft.Control:
    """Monta a tela principal do cardapio com fotos e filtragem instantanea em memoria."""
    if not auth_controller.is_authenticated():
        on_auth_required()
        return ft.Container()

    selected_category_id = "ALL"
    search_query = ""
    cached_categories: list[Category] = []
    cached_products: list[Product] = []

    search_field = ft.TextField(
        label="Buscar no cardápio",
        hint_text="Ex.: burger, pizza, suco...",
        prefix_icon=ft.Icons.SEARCH,
        col={"xs": 12, "md": 8},
    )
    category_dropdown = ft.Dropdown(
        label="Categoria",
        value="ALL",
        options=[ft.dropdown.Option(key="ALL", text="Todas as categorias")],
        col={"xs": 12, "md": 4},
    )
    chips_row = ft.Row(wrap=True, spacing=8)
    products_grid = ft.ResponsiveRow(spacing=12, run_spacing=12)
    status_container = ft.Container(visible=False)
    banner_subtitle = ft.Text(
        "Escolha seus itens favoritos com entrega rápida.",
        size=13,
        color=ft.Colors.WHITE,
    )

    def _build_category_chips() -> None:
        chips: list[ft.Control] = []
        all_items = [("ALL", "Todas")] + [(c.id, c.nome) for c in cached_categories]
        for cid, cname in all_items:
            is_selected = selected_category_id == cid

            def _make_chip_handler(target_id: str):
                def _on_chip_click(e) -> None:
                    nonlocal selected_category_id
                    selected_category_id = target_id
                    category_dropdown.value = target_id
                    _apply_filters(update_ui=True)

                return _on_chip_click

            chips.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                    border_radius=ft.BorderRadius.all(16),
                    bgcolor=ft.Colors.DEEP_ORANGE_600 if is_selected else ft.Colors.WHITE,
                    border=ft.Border.all(
                        1,
                        ft.Colors.DEEP_ORANGE_600 if is_selected else ft.Colors.GREY_300,
                    ),
                    on_click=_make_chip_handler(cid),
                    content=ft.Text(
                        cname,
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.WHITE if is_selected else ft.Colors.GREY_800,
                    ),
                )
            )
        chips_row.controls = chips

    def _apply_filters(update_ui: bool = True) -> None:
        nonlocal selected_category_id
        valid_ids = {"ALL"} | {c.id for c in cached_categories}
        if selected_category_id not in valid_ids:
            selected_category_id = "ALL"

        category_dropdown.value = selected_category_id
        _build_category_chips()

        term = search_query.strip().lower()
        filtered: list[Product] = []
        for prod in cached_products:
            if selected_category_id != "ALL" and prod.categoria_id != selected_category_id:
                continue
            if (
                term
                and term not in prod.nome.lower()
                and term not in prod.descricao.lower()
                and term not in prod.categoria_nome.lower()
            ):
                continue
            filtered.append(prod)

        avail_count = sum(1 for p in cached_products if p.disponivel)
        banner_subtitle.value = (
            f"{avail_count} itens disponíveis em {len(cached_categories)} categorias"
            if cached_products
            else "Monte ou carregue seu cardápio em segundos."
        )

        products_grid.controls.clear()

        if not cached_products:
            status_container.visible = True
            status_container.content = flat_card(
                padding=24,
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Icon(ft.Icons.RESTAURANT_MENU, size=48, color=ft.Colors.DEEP_ORANGE_500),
                        ft.Text(
                            "Seu cardápio ainda está vazio!",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            "Você pode carregar um cardápio de exemplo completo com fotos agora ou cadastrar manualmente em Gerenciar.",
                            text_align=ft.TextAlign.CENTER,
                            color=ft.Colors.GREY_700,
                        ),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER,
                            wrap=True,
                            spacing=10,
                            controls=[
                                ft.Button(
                                    content="Carregar Cardápio de Exemplo",
                                    icon=ft.Icons.AUTO_AWESOME,
                                    bgcolor=ft.Colors.DEEP_ORANGE_600,
                                    color=ft.Colors.WHITE,
                                    on_click=_handle_seed,
                                ),
                                ft.OutlinedButton(
                                    content="Gerenciar Cardápio",
                                    icon=ft.Icons.ADMIN_PANEL_SETTINGS,
                                    on_click=lambda e: on_go_admin(),
                                ),
                            ],
                        ),
                    ],
                ),
            )
        elif not filtered:
            status_container.visible = True
            status_container.content = ft.Container(
                padding=24,
                alignment=ft.Alignment.CENTER,
                content=ft.Text(
                    "Nenhum produto encontrado para este filtro.",
                    color=ft.Colors.GREY_600,
                    size=15,
                ),
            )
        else:
            status_container.visible = False
            for prod in filtered:
                qty_in_cart = cart_controller.get_item_quantity(prod.id)
                img_src = resolve_product_image(
                    prod.nome, prod.categoria_nome, prod.imagem_url
                )

                availability_badge = ft.Container(
                    content=ft.Text(
                        "Disponível" if prod.disponivel else "Indisponível",
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.GREEN_800 if prod.disponivel else ft.Colors.RED_800,
                    ),
                    bgcolor=ft.Colors.GREEN_50 if prod.disponivel else ft.Colors.RED_50,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                    border_radius=ft.BorderRadius.all(10),
                )

                cart_pill = ft.Container(
                    visible=qty_in_cart > 0,
                    bgcolor=ft.Colors.DEEP_ORANGE_600,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                    border_radius=ft.BorderRadius.all(10),
                    content=ft.Text(
                        f"{qty_in_cart} no carrinho",
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.WHITE,
                    ),
                )

                def _make_add_handler(item_prod: Product):
                    def _on_add(e) -> None:
                        if not auth_controller.is_authenticated():
                            on_auth_required()
                            return
                        ok, msg = cart_controller.add_item(item_prod, 1)
                        show_feedback(page, msg, is_error=not ok)
                        if ok:
                            on_cart_changed()
                            _apply_filters(update_ui=True)

                    return _on_add

                image_header = ft.Stack(
                    controls=[
                        product_image(
                            src=img_src,
                            height=150,
                            border_radius=ft.BorderRadius.only(top_left=12, top_right=12),
                        ),
                        ft.Container(
                            top=8,
                            left=8,
                            content=ft.Container(
                                content=ft.Text(
                                    prod.categoria_nome or "Geral",
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=ft.Colors.DEEP_ORANGE_800,
                                ),
                                bgcolor=ft.Colors.WHITE,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                border_radius=ft.BorderRadius.all(10),
                            ),
                        ),
                        ft.Container(top=8, right=8, content=availability_badge),
                        ft.Container(bottom=8, right=8, content=cart_pill),
                    ]
                )

                card_body = ft.Column(
                    spacing=0,
                    controls=[
                        image_header,
                        ft.Container(
                            padding=14,
                            content=ft.Column(
                                spacing=8,
                                controls=[
                                    ft.Text(
                                        prod.nome,
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                        max_lines=1,
                                    ),
                                    ft.Text(
                                        prod.descricao or "Sem descrição informada.",
                                        size=13,
                                        color=ft.Colors.GREY_700,
                                        max_lines=2,
                                    ),
                                    ft.Divider(height=8),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            ft.Text(
                                                format_brl(prod.preco),
                                                size=18,
                                                weight=ft.FontWeight.BOLD,
                                                color=ft.Colors.DEEP_ORANGE_700,
                                            ),
                                            ft.Button(
                                                content="Adicionar",
                                                icon=ft.Icons.ADD_SHOPPING_CART,
                                                bgcolor=ft.Colors.DEEP_ORANGE_600,
                                                color=ft.Colors.WHITE,
                                                disabled=not prod.disponivel,
                                                on_click=_make_add_handler(prod),
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        ),
                    ],
                )

                products_grid.controls.append(
                    flat_card(
                        content=card_body,
                        padding=0,
                        radius=12,
                        col={"xs": 12, "sm": 6, "md": 4},
                    )
                )

        if update_ui:
            page.update()

    def _fetch_data(force_refresh: bool = False, update_ui: bool = True) -> None:
        nonlocal cached_categories, cached_products
        if not auth_controller.is_authenticated():
            on_auth_required()
            return

        ok_cat, msg_cat, categories = order_controller.list_categories(force_refresh=force_refresh)
        ok_prod, msg_prod, products = order_controller.list_products(
            only_available=False,
            categories=categories if ok_cat else None,
            force_refresh=force_refresh,
        )

        if not ok_cat or not ok_prod:
            show_feedback(page, msg_prod or msg_cat or "Erro ao carregar cardápio.", is_error=True)

        cached_categories = categories if ok_cat else []
        cached_products = products if ok_prod else []

        opts = [ft.dropdown.Option(key="ALL", text="Todas as categorias")]
        for cat in cached_categories:
            opts.append(ft.dropdown.Option(key=cat.id, text=cat.nome))
        category_dropdown.options = opts

        if ok_prod and cart_controller.sync_with_products(cached_products):
            on_cart_changed()

        _apply_filters(update_ui=update_ui)

    def _handle_seed(e=None) -> None:
        if not auth_controller.is_authenticated():
            on_auth_required()
            return
        ok, msg = order_controller.seed_sample_menu()
        show_feedback(page, msg, is_error=not ok)
        _fetch_data(force_refresh=True, update_ui=True)

    def _on_search_change(e) -> None:
        nonlocal search_query
        search_query = e.control.value or ""
        _apply_filters(update_ui=True)

    def _on_cat_select(e) -> None:
        nonlocal selected_category_id
        selected_category_id = e.control.value or "ALL"
        _apply_filters(update_ui=True)

    search_field.on_change = _on_search_change
    category_dropdown.on_select = _on_cat_select

    _fetch_data(force_refresh=False, update_ui=False)

    hero_banner = ft.Container(
        border_radius=ft.BorderRadius.all(14),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        height=135,
        content=ft.Stack(
            controls=[
                product_image(
                    src=HERO_BANNER_IMAGE,
                    height=135,
                    cache_width=960,
                    cache_height=360,
                ),
                ft.Container(
                    height=135,
                    gradient=ft.LinearGradient(
                        begin=ft.Alignment.CENTER_LEFT,
                        end=ft.Alignment.CENTER_RIGHT,
                        colors=["#CC000000", "#55000000"],
                    ),
                    padding=ft.Padding.symmetric(horizontal=20, vertical=16),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                        controls=[
                            ft.Column(
                                spacing=4,
                                alignment=ft.MainAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        "Cardápio Delivery",
                                        size=22,
                                        weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.WHITE,
                                    ),
                                    banner_subtitle,
                                ],
                            ),
                            ft.Button(
                                content="Atualizar",
                                icon=ft.Icons.REFRESH,
                                bgcolor=ft.Colors.WHITE,
                                color=ft.Colors.DEEP_ORANGE_700,
                                on_click=lambda e: _fetch_data(force_refresh=True, update_ui=True),
                            ),
                        ],
                    ),
                ),
            ]
        ),
    )

    return ft.Column(
        spacing=14,
        controls=[
            hero_banner,
            ft.ResponsiveRow(
                spacing=12,
                run_spacing=10,
                controls=[search_field, category_dropdown],
            ),
            chips_row,
            status_container,
            products_grid,
        ],
    )
