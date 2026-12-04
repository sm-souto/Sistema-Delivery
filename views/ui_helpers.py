from datetime import datetime
from typing import Callable
import flet as ft


def show_feedback(page: ft.Page, message: str, is_error: bool = False) -> None:
    """Exibe uma notificacao amigavel ao usuario via SnackBar sem acumular dialogs."""
    dialogs_container = getattr(page, "_dialogs", None)
    if dialogs_container is not None:
        for dlg in list(getattr(dialogs_container, "controls", [])):
            if isinstance(dlg, ft.SnackBar) and getattr(dlg, "open", False):
                dlg.open = False

    snack = ft.SnackBar(
        content=ft.Text(message, color=ft.Colors.WHITE, weight=ft.FontWeight.W_500),
        bgcolor=ft.Colors.RED_700 if is_error else ft.Colors.GREEN_700,
        duration=3200,
    )
    page.show_dialog(snack)


def show_confirm_dialog(
    page: ft.Page,
    title: str,
    message: str,
    on_confirm: Callable[[], None],
    confirm_label: str = "Excluir",
    danger: bool = True,
) -> None:
    """Abre um dialogo de confirmacao antes de executar uma acao destrutiva."""

    def _close(e=None) -> None:
        page.pop_dialog()

    def _confirm(e=None) -> None:
        page.pop_dialog()
        on_confirm()

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(title, weight=ft.FontWeight.BOLD),
        content=ft.Text(message),
        actions=[
            ft.TextButton(content="Cancelar", on_click=_close),
            ft.Button(
                content=confirm_label,
                bgcolor=ft.Colors.RED_700 if danger else ft.Colors.DEEP_ORANGE_600,
                color=ft.Colors.WHITE,
                on_click=_confirm,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dialog)


_STATUS_STYLES: dict[str, tuple[str, str]] = {
    "Recebido": (ft.Colors.BLUE_50, ft.Colors.BLUE_800),
    "Em preparo": (ft.Colors.AMBER_50, ft.Colors.AMBER_900),
    "Saiu para entrega": (ft.Colors.DEEP_ORANGE_50, ft.Colors.DEEP_ORANGE_800),
    "Entregue": (ft.Colors.GREEN_50, ft.Colors.GREEN_800),
    "Cancelado": (ft.Colors.RED_50, ft.Colors.RED_800),
}

_PROGRESS_STEPS: tuple[str, ...] = (
    "Recebido",
    "Em preparo",
    "Saiu para entrega",
    "Entregue",
)


def status_badge(status: str) -> ft.Container:
    """Retorna um selo colorido para o status do pedido."""
    bg, fg = _STATUS_STYLES.get(status, (ft.Colors.GREY_200, ft.Colors.GREY_800))
    return ft.Container(
        content=ft.Text(status, size=12, weight=ft.FontWeight.W_600, color=fg),
        bgcolor=bg,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border_radius=ft.BorderRadius.all(12),
    )


def order_progress_bar(status: str) -> ft.Control:
    """Exibe uma barra visual leve com o andamento do pedido."""
    if status == "Cancelado":
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            bgcolor=ft.Colors.RED_50,
            border_radius=ft.BorderRadius.all(8),
            content=ft.Row(
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.CANCEL_OUTLINED, size=16, color=ft.Colors.RED_700),
                    ft.Text("Pedido cancelado", size=12, weight=ft.FontWeight.W_600, color=ft.Colors.RED_800),
                ],
            ),
        )

    current_idx = _PROGRESS_STEPS.index(status) if status in _PROGRESS_STEPS else 0
    progress_value = (current_idx + 1) / len(_PROGRESS_STEPS)

    step_labels = [
        ft.Text(
            label,
            size=11,
            weight=ft.FontWeight.BOLD if idx <= current_idx else ft.FontWeight.NORMAL,
            color=ft.Colors.DEEP_ORANGE_700 if idx <= current_idx else ft.Colors.GREY_500,
        )
        for idx, label in enumerate(_PROGRESS_STEPS)
    ]

    return ft.Column(
        spacing=4,
        controls=[
            ft.ProgressBar(
                value=progress_value,
                color=ft.Colors.GREEN_600 if status == "Entregue" else ft.Colors.DEEP_ORANGE_600,
                bgcolor=ft.Colors.GREY_200,
                border_radius=ft.BorderRadius.all(4),
                height=6,
            ),
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
                controls=step_labels,
            ),
        ],
    )


def flat_card(
    content: ft.Control,
    padding: int | ft.Padding = 16,
    radius: int = 12,
    bgcolor: str = ft.Colors.WHITE,
    col: dict | int | float | None = None,
    margin: int | ft.Margin | None = None,
) -> ft.Container:
    """Container leve sem sombras pesadas, otimizado para renderizacao rapida."""
    kwargs: dict[str, object] = {
        "content": content,
        "padding": padding,
        "bgcolor": bgcolor,
        "border": ft.Border.all(1, ft.Colors.GREY_200),
        "border_radius": ft.BorderRadius.all(radius),
    }
    if col is not None:
        kwargs["col"] = col
    if margin is not None:
        kwargs["margin"] = margin
    return ft.Container(**kwargs)


def product_image(
    src: str,
    height: int = 150,
    width: int | None = None,
    border_radius: ft.BorderRadius | int | float | None = None,
    cache_width: int = 480,
    cache_height: int = 320,
) -> ft.Image:
    """Cria componente de imagem otimizado com cache e fallback visual."""
    placeholder = ft.Container(
        height=height,
        width=width,
        bgcolor=ft.Colors.DEEP_ORANGE_50,
        alignment=ft.Alignment.CENTER,
        border_radius=border_radius,
        content=ft.Icon(ft.Icons.FASTFOOD, size=34, color=ft.Colors.DEEP_ORANGE_300),
    )
    return ft.Image(
        src=src,
        height=height,
        width=width,
        fit=ft.BoxFit.COVER,
        gapless_playback=True,
        cache_width=cache_width,
        cache_height=cache_height,
        border_radius=border_radius,
        error_content=placeholder,
    )


def format_timestamp(iso_str: str) -> str:
    """Formata timestamp ISO do banco para horario local (DD/MM/AAAA às HH:MM)."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%d/%m/%Y às %H:%M")
    except Exception:
        try:
            date_part, time_part = iso_str.split("T", 1)
            year, month, day = date_part.split("-")
            return f"{day}/{month}/{year} às {time_part[:5]}"
        except Exception:
            return iso_str[:16]
