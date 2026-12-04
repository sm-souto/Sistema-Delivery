import os
import socket
from pathlib import Path
import flet as ft

from controllers.auth_controller import AuthController
from controllers.cart_controller import CartController
from controllers.order_controller import OrderController
from services.realtime_service import RealtimeOrderWatcher
from views.admin_view import build_admin_view
from views.cart_view import build_cart_view
from views.home_view import build_home_view
from views.login_view import build_login_view
from views.tracking_view import build_tracking_view
from views.ui_helpers import show_feedback

_ASSETS_DIR = str(Path(__file__).resolve().parent / "assets")


def main(page: ft.Page) -> None:
    """Ponto de entrada da aplicacao Flet em arquitetura MVC."""
    page.title = "SaborExpress Delivery"
    page.bgcolor = ft.Colors.GREY_100
    page.padding = 0
    # Forca o tema claro: no modo escuro do Windows os textos sem cor definida
    # ficavam claros (quase invisiveis) sobre os cards brancos.
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(
        color_scheme_seed=ft.Colors.DEEP_ORANGE,
        use_material3=True,
    )

    try:
        auth_controller = AuthController()
    except ValueError:
        page.add(
            ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=24,
                content=ft.Text(
                    "Configuração do servidor incompleta. Verifique as variáveis de ambiente.",
                    color=ft.Colors.RED_700,
                    size=16,
                    weight=ft.FontWeight.BOLD,
                ),
            )
        )
        return

    cart_controller = CartController(auth_controller)
    order_controller = OrderController(auth_controller)
    realtime_watcher = RealtimeOrderWatcher(interval_seconds=12)

    page.on_disconnect = lambda e: realtime_watcher.stop()
    page.on_close = lambda e: realtime_watcher.stop()

    current_tab = 0
    body_container = ft.Container(
        padding=ft.Padding.symmetric(horizontal=16, vertical=16),
    )

    cart_badge_text = ft.Text("0", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE)
    user_label = ft.Text("", size=13, color=ft.Colors.WHITE)

    def _update_header_state(update_page: bool = True) -> None:
        if auth_controller.is_authenticated() and auth_controller.usuario_atual:
            user_label.value = f"Olá, {auth_controller.usuario_atual.nome}"
        else:
            user_label.value = ""
        cart_badge_text.value = str(cart_controller.get_total_count())
        if update_page:
            page.update()

    def _handle_logout(e=None) -> None:
        realtime_watcher.stop()
        order_controller.invalidate_cache()
        cart_controller.clear()
        auth_controller.logout()
        abrir_tela_login()
        show_feedback(page, "Você saiu da sua conta com segurança.")

    def _on_products_changed(products) -> None:
        if cart_controller.sync_with_products(products):
            _update_header_state(update_page=False)

    def abrir_tela_login() -> None:
        """Exibe a tela inicial de Login/Cadastro limpando qualquer controle interno."""
        realtime_watcher.stop()
        page.appbar = None
        page.navigation_bar = None
        page.controls.clear()
        page.scroll = ft.ScrollMode.AUTO
        page.add(
            build_login_view(
                page=page,
                auth_controller=auth_controller,
                on_login_success=lambda: abrir_tela_principal(0),
            )
        )
        page.update()

    def _render_tab(index: int) -> None:
        nonlocal current_tab
        if not auth_controller.is_authenticated():
            abrir_tela_login()
            return

        current_tab = index
        if page.navigation_bar is not None:
            page.navigation_bar.selected_index = index

        realtime_watcher.stop()

        if index == 0:
            body_container.content = build_home_view(
                page=page,
                auth_controller=auth_controller,
                cart_controller=cart_controller,
                order_controller=order_controller,
                on_cart_changed=lambda: _update_header_state(update_page=True),
                on_go_admin=lambda: _render_tab(3),
                on_auth_required=abrir_tela_login,
            )
        elif index == 1:
            body_container.content = build_cart_view(
                page=page,
                auth_controller=auth_controller,
                cart_controller=cart_controller,
                order_controller=order_controller,
                on_cart_changed=lambda: _update_header_state(update_page=True),
                on_order_created=lambda: _render_tab(2),
                on_go_menu=lambda: _render_tab(0),
                on_auth_required=abrir_tela_login,
            )
        elif index == 2:
            tracking_view, refresh_cb = build_tracking_view(
                page=page,
                auth_controller=auth_controller,
                order_controller=order_controller,
                on_auth_required=abrir_tela_login,
            )
            body_container.content = tracking_view
            realtime_watcher.start(
                on_tick=refresh_cb,
                is_active=lambda: auth_controller.is_authenticated() and current_tab == 2,
            )
        else:
            body_container.content = build_admin_view(
                page=page,
                auth_controller=auth_controller,
                order_controller=order_controller,
                on_auth_required=abrir_tela_login,
                on_profile_updated=lambda: _update_header_state(update_page=True),
                on_products_changed=_on_products_changed,
            )

        _update_header_state(update_page=True)

    def abrir_tela_principal(tab_index: int = 0) -> None:
        """Verifica sessao autenticada antes de montar a navegacao principal."""
        if not auth_controller.is_authenticated():
            abrir_tela_login()
            return

        page.controls.clear()
        page.scroll = ft.ScrollMode.AUTO

        title_controls: list[ft.Control] = [
            ft.Icon(ft.Icons.DELIVERY_DINING, color=ft.Colors.WHITE),
            ft.Text("SaborExpress", color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
        ]
        if auth_controller.mode == "local":
            title_controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    bgcolor=ft.Colors.DEEP_ORANGE_800,
                    border_radius=ft.BorderRadius.all(10),
                    content=ft.Text(
                        "Local",
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.WHITE,
                    ),
                )
            )

        page.appbar = ft.AppBar(
            title=ft.Row(spacing=8, controls=title_controls),
            bgcolor=ft.Colors.DEEP_ORANGE_600,
            actions=[
                ft.Container(
                    padding=ft.Padding.only(right=8),
                    alignment=ft.Alignment.CENTER,
                    content=user_label,
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                    margin=ft.Margin.only(right=6),
                    bgcolor=ft.Colors.DEEP_ORANGE_800,
                    border_radius=ft.BorderRadius.all(14),
                    on_click=lambda e: _render_tab(1),
                    content=ft.Row(
                        spacing=4,
                        controls=[
                            ft.Icon(ft.Icons.SHOPPING_CART, size=16, color=ft.Colors.WHITE),
                            cart_badge_text,
                        ],
                    ),
                ),
                ft.IconButton(
                    icon=ft.Icons.LOGOUT,
                    icon_color=ft.Colors.WHITE,
                    tooltip="Sair",
                    on_click=_handle_logout,
                ),
            ],
        )

        page.navigation_bar = ft.NavigationBar(
            selected_index=tab_index,
            on_change=lambda e: _render_tab(e.control.selected_index),
            destinations=[
                ft.NavigationBarDestination(
                    icon=ft.Icons.RESTAURANT_MENU,
                    label="Cardápio",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.SHOPPING_CART,
                    label="Carrinho",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.LOCAL_SHIPPING,
                    label="Pedidos",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.ADMIN_PANEL_SETTINGS,
                    label="Gerenciar",
                ),
            ],
        )

        page.add(
            ft.ResponsiveRow(
                alignment=ft.MainAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        col={"xs": 12, "lg": 11, "xl": 10},
                        content=body_container,
                    )
                ],
            )
        )
        _render_tab(tab_index)

    abrir_tela_login()


def _resolve_port(default_port: int = 8080) -> int:
    env_port = os.environ.get("PORT", "").strip()
    if env_port:
        return int(env_port)
    for candidate in range(default_port, default_port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", candidate)) != 0:
                return candidate
    return default_port


def _resolve_view() -> ft.AppView | None:
    raw = os.environ.get("FLET_VIEW", "web_browser").strip().lower()
    mapping: dict[str, ft.AppView | None] = {
        "hidden": ft.AppView.FLET_APP_HIDDEN,
        "app": ft.AppView.FLET_APP,
        "web_browser": ft.AppView.WEB_BROWSER,
        "headless": None,
        "none": None,
    }
    return mapping.get(raw, ft.AppView.WEB_BROWSER)


def _resolve_host() -> str:
    env_host = os.environ.get("HOST", "").strip()
    return env_host or "127.0.0.1"


if __name__ == "__main__":
    host = _resolve_host()
    porta = _resolve_port(8080)
    ft.run(
        main,
        view=_resolve_view(),
        host=host,
        port=porta,
        assets_dir=_ASSETS_DIR,
    )
