from typing import Callable
import flet as ft

from controllers.auth_controller import AuthController
from services.media_service import HERO_BANNER_IMAGE
from views.ui_helpers import flat_card, product_image, show_feedback


def build_login_view(
    page: ft.Page,
    auth_controller: AuthController,
    on_login_success: Callable[[], None],
) -> ft.Control:
    """Monta a tela inicial de Login e Cadastro."""
    is_register_mode = False
    is_local_mode = auth_controller.mode == "local"

    feedback_text = ft.Text("", color=ft.Colors.RED_700, size=13, visible=False)

    nome_field = ft.TextField(
        label="Nome completo",
        prefix_icon=ft.Icons.PERSON,
        visible=False,
    )
    telefone_field = ft.TextField(
        label="Telefone (opcional)",
        prefix_icon=ft.Icons.PHONE,
        visible=False,
    )
    endereco_field = ft.TextField(
        label="Endereço padrão de entrega (opcional)",
        prefix_icon=ft.Icons.LOCATION_ON,
        visible=False,
    )
    email_field = ft.TextField(
        label="E-mail",
        prefix_icon=ft.Icons.EMAIL,
        keyboard_type=ft.KeyboardType.EMAIL,
    )
    password_field = ft.TextField(
        label="Senha",
        prefix_icon=ft.Icons.LOCK,
        password=True,
        can_reveal_password=True,
    )

    submit_btn = ft.Button(
        content="Entrar",
        icon=ft.Icons.LOGIN,
        bgcolor=ft.Colors.DEEP_ORANGE_600,
        color=ft.Colors.WHITE,
        height=46,
        expand=True,
    )

    active_tab_style = ft.ButtonStyle(
        bgcolor=ft.Colors.DEEP_ORANGE_600,
        color=ft.Colors.WHITE,
    )
    inactive_tab_style = ft.ButtonStyle(
        bgcolor=ft.Colors.GREY_200,
        color=ft.Colors.GREY_800,
    )

    login_tab_btn = ft.Button(
        content="Entrar",
        style=active_tab_style,
        expand=True,
    )
    register_tab_btn = ft.Button(
        content="Criar Conta",
        style=inactive_tab_style,
        expand=True,
    )

    def _set_feedback(msg: str, is_error: bool = True) -> None:
        feedback_text.value = msg
        feedback_text.color = ft.Colors.RED_700 if is_error else ft.Colors.GREEN_700
        feedback_text.visible = bool(msg)
        page.update()

    def _switch_mode(register: bool) -> None:
        nonlocal is_register_mode
        is_register_mode = register
        nome_field.visible = register
        telefone_field.visible = register
        endereco_field.visible = register
        feedback_text.visible = False

        if register:
            submit_btn.content = "Cadastrar e Entrar"
            submit_btn.icon = ft.Icons.PERSON_ADD
            login_tab_btn.style = inactive_tab_style
            register_tab_btn.style = active_tab_style
        else:
            submit_btn.content = "Entrar"
            submit_btn.icon = ft.Icons.LOGIN
            login_tab_btn.style = active_tab_style
            register_tab_btn.style = inactive_tab_style

        page.update()

    def _handle_submit(e=None) -> None:
        _set_feedback("")
        submit_btn.disabled = True
        page.update()
        navigated = False

        try:
            if is_register_mode:
                ok, msg = auth_controller.register(
                    nome=nome_field.value or "",
                    email=email_field.value or "",
                    password=password_field.value or "",
                    telefone=telefone_field.value or "",
                    endereco=endereco_field.value or "",
                )
                if ok and auth_controller.is_authenticated():
                    navigated = True
                    show_feedback(page, msg, is_error=False)
                    on_login_success()
                    return
                if ok:
                    _switch_mode(False)
                    _set_feedback(msg, is_error=False)
                else:
                    _set_feedback(msg, is_error=True)
            else:
                ok, msg = auth_controller.login(
                    email=email_field.value or "",
                    password=password_field.value or "",
                )
                if ok and auth_controller.is_authenticated():
                    navigated = True
                    show_feedback(page, msg, is_error=False)
                    on_login_success()
                    return
                _set_feedback(msg, is_error=True)
        except Exception:
            _set_feedback("Não foi possível concluir a operação no momento.", is_error=True)
        finally:
            if not navigated:
                submit_btn.disabled = False
                page.update()

    def _handle_demo_login(e=None) -> None:
        ok, msg = auth_controller.login_demo()
        if ok and auth_controller.is_authenticated():
            show_feedback(page, msg, is_error=False)
            on_login_success()
            return
        _set_feedback(msg, is_error=True)

    login_tab_btn.on_click = lambda e: _switch_mode(False)
    register_tab_btn.on_click = lambda e: _switch_mode(True)
    submit_btn.on_click = _handle_submit
    email_field.on_submit = _handle_submit
    password_field.on_submit = _handle_submit

    header_controls: list[ft.Control] = [
        ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Icon(ft.Icons.DELIVERY_DINING, size=30, color=ft.Colors.DEEP_ORANGE_600),
                ft.Text(
                    "SaborExpress Delivery",
                    size=22,
                    weight=ft.FontWeight.BOLD,
                    color=ft.Colors.GREY_900,
                ),
            ],
        ),
        ft.Text(
            "Faça login ou crie sua conta para pedir e gerenciar seu cardápio.",
            size=13,
            color=ft.Colors.GREY_800,
            text_align=ft.TextAlign.CENTER,
        ),
    ]

    if is_local_mode:
        header_controls.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                bgcolor=ft.Colors.AMBER_50,
                border=ft.Border.all(1, ft.Colors.AMBER_200),
                border_radius=ft.BorderRadius.all(12),
                content=ft.Text(
                    "Modo Local (Offline) • Banco SQLite integrado",
                    size=11,
                    weight=ft.FontWeight.W_600,
                    color=ft.Colors.AMBER_900,
                ),
            )
        )

    body_controls: list[ft.Control] = [
        *header_controls,
        ft.Row(spacing=10, controls=[login_tab_btn, register_tab_btn]),
        nome_field,
        email_field,
        password_field,
        telefone_field,
        endereco_field,
        feedback_text,
        ft.Row(controls=[submit_btn]),
    ]

    if is_local_mode:
        body_controls.append(
            ft.Row(
                controls=[
                    ft.OutlinedButton(
                        content="Entrar na Conta Demo (1 clique)",
                        icon=ft.Icons.FLASH_ON,
                        expand=True,
                        on_click=_handle_demo_login,
                    )
                ]
            )
        )

    card_content = ft.Column(
        spacing=0,
        controls=[
            product_image(
                src=HERO_BANNER_IMAGE,
                height=130,
                width=430,
                cache_width=640,
                cache_height=240,
                border_radius=ft.BorderRadius.only(top_left=16, top_right=16),
            ),
            ft.Container(
                padding=24,
                content=ft.Column(
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=body_controls,
                ),
            ),
        ],
    )

    card = flat_card(
        content=card_content,
        padding=0,
        radius=16,
    )
    card.width = 430

    return ft.Container(
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.symmetric(horizontal=16, vertical=28),
        content=card,
    )
