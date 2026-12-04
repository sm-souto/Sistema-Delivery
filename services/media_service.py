import unicodedata

HERO_BANNER_IMAGE = "/images/hero_banner.jpg"
DEFAULT_PRODUCT_IMAGE = "/images/default_food.jpg"

GALLERY_IMAGES: list[tuple[str, str]] = [
    ("/images/burger_cheddar.jpg", "Burger Clássico Cheddar"),
    ("/images/combo_smash.jpg", "Combo Duplo Smash"),
    ("/images/batata_rustica.jpg", "Batata Rústica"),
    ("/images/pizza_calabresa.jpg", "Pizza Calabresa"),
    ("/images/pizza_margherita.jpg", "Pizza Margherita"),
    ("/images/refrigerante_lata.jpg", "Refrigerante Gelado"),
    ("/images/suco_laranja.jpg", "Suco Natural de Laranja"),
    ("/images/brownie_sorvete.jpg", "Brownie com Sorvete"),
    ("/images/default_food.jpg", "Prato Delivery Padrão"),
]


def _normalize_text(text: str) -> str:
    """Remove acentos e converte texto para minusculas para comparacao leve."""
    normalized = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


_KEYWORD_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("smash", "combo"), "/images/combo_smash.jpg"),
    (("burger", "hamburguer", "x-", "lanche", "cheddar", "bacon", "sanduiche"), "/images/burger_cheddar.jpg"),
    (("calabresa", "pepperoni", "portuguesa", "toscana"), "/images/pizza_calabresa.jpg"),
    (("margherita", "marguerita", "pizza", "mussarela", "mucarela", "quatro queijos"), "/images/pizza_margherita.jpg"),
    (("suco", "laranja", "limonada", "maracuja", "abacaxi"), "/images/suco_laranja.jpg"),
    (("refrigerante", "coca", "guarana", "pepsi", "fanta", "lata", "agua", "bebida", "soda", "cerveja"), "/images/refrigerante_lata.jpg"),
    (("brownie", "sorvete", "sobremesa", "doce", "pudim", "acai", "bolo", "torta", "chocolate"), "/images/brownie_sorvete.jpg"),
    (("batata", "frita", "porcao", "acompanhamento", "rustica", "aneis", "nuggets"), "/images/batata_rustica.jpg"),
)


def resolve_product_image(nome: str, categoria_nome: str = "", imagem_url: str = "") -> str:
    """Retorna a URL de foto configurada ou resolve automaticamente pelo nome/categoria."""
    custom = (imagem_url or "").strip()
    if custom and (
        custom.startswith("https://")
        or custom.startswith("http://")
        or (custom.startswith("/images/") and ".." not in custom)
    ):
        return custom

    nome_norm = _normalize_text(nome)
    cat_norm = _normalize_text(categoria_nome)
    for target in (nome_norm, cat_norm):
        if not target:
            continue
        for keywords, image_path in _KEYWORD_RULES:
            if any(kw in target for kw in keywords):
                return image_path

    return DEFAULT_PRODUCT_IMAGE
