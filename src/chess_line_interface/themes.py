"""Coordinated palettes for the terminal interface and every board renderer."""

from __future__ import annotations

from dataclasses import dataclass

from textual.theme import Theme


@dataclass(frozen=True, kw_only=True)
class ColorTheme:
    id: str
    label: str
    description: str
    dark: bool
    background: str
    surface: str
    panel: str
    foreground: str
    muted: str
    accent: str
    on_accent: str
    border: str
    button: str
    button_hover: str
    error: str
    light_square: str
    dark_square: str
    last_light: str
    last_dark: str
    selected_square: str
    cursor_square: str
    check_square: str
    target: str
    frame: str
    inlay: str
    paper: str
    paper_line: str
    ink: str
    flat: bool = False  # Plain squares and pieces instead of wood grain and carving.

    def as_textual_theme(self) -> Theme:
        return Theme(
            name=self.id,
            primary=self.accent,
            secondary=self.border,
            accent=self.accent,
            warning=self.accent,
            error=self.error,
            success=self.dark_square,
            foreground=self.foreground,
            background=self.background,
            surface=self.surface,
            panel=self.panel,
            dark=self.dark,
            variables={
                "cli-muted": self.muted,
                "cli-on-accent": self.on_accent,
                "cli-border": self.border,
                "cli-button": self.button,
                "cli-button-hover": self.button_hover,
                "foreground-muted": self.muted,
                "border": self.accent,
                "border-blurred": self.border,
                "text-error": self.error,
                "button-color-foreground": self.on_accent,
                "button-focus-text-style": "bold",
                "block-cursor-background": self.accent,
                "block-cursor-foreground": self.on_accent,
                "block-cursor-text-style": "bold",
                "block-cursor-blurred-background": self.button_hover,
                "block-cursor-blurred-foreground": self.foreground,
                "block-cursor-blurred-text-style": "none",
                "input-cursor-background": self.accent,
                "input-cursor-foreground": self.on_accent,
                "input-selection-background": self.button_hover,
                "input-selection-foreground": self.foreground,
                "footer-background": self.background,
                "footer-key-foreground": self.accent,
                "footer-description-foreground": self.muted,
                "footer-item-background": self.background,
                "footer-item-foreground": self.foreground,
            },
        )


THEMES = (
    ColorTheme(
        id="walnut",
        label="Walnut",
        description="A maple and walnut board, brass details, and a paper score sheet.",
        dark=True,
        background="#19110D",
        surface="#241812",
        panel="#2A1C14",
        foreground="#F1E3CC",
        muted="#B0967A",
        accent="#E9B75E",
        on_accent="#2A1A0E",
        border="#5A3D28",
        button="#3A281C",
        button_hover="#573C29",
        error="#F0917C",
        light_square="#DDB980",
        dark_square="#7C4A2B",
        last_light="#E8BE5C",
        last_dark="#B07E35",
        selected_square="#EFC459",
        cursor_square="#F6E3B4",
        check_square="#CB4A33",
        target="#FAE096",
        frame="#4B2A1A",
        inlay="#DDB26C",
        paper="#EFE2C6",
        paper_line="#E3D3B1",
        ink="#2A1D12",
    ),
    ColorTheme(
        id="forest",
        label="Forest",
        description="A green-stained board with golden accents.",
        dark=True,
        background="#101B15",
        surface="#17251D",
        panel="#19291F",
        foreground="#E5EBDD",
        muted="#9AAE9F",
        accent="#E6B967",
        on_accent="#17271C",
        border="#52735B",
        button="#22362A",
        button_hover="#334E3B",
        error="#F0A28D",
        light_square="#E1D7BC",
        dark_square="#7F9B85",
        last_light="#D5C87F",
        last_dark="#A9AF63",
        selected_square="#E6B967",
        cursor_square="#AAC7BA",
        check_square="#D78674",
        target="#526D58",
        frame="#2B4433",
        inlay="#D9B56C",
        paper="#EFE8D2",
        paper_line="#E2DABF",
        ink="#1F2A20",
    ),
    ColorTheme(
        id="midnight",
        label="Midnight",
        description="A blue-stained board, deep navy panels, and icy highlights.",
        dark=True,
        background="#101927",
        surface="#18263A",
        panel="#1B2B40",
        foreground="#E2EAF4",
        muted="#9CAFC6",
        accent="#83BFF0",
        on_accent="#142334",
        border="#48617A",
        button="#263D56",
        button_hover="#375875",
        error="#F0A08B",
        light_square="#DDE7F1",
        dark_square="#7F9EBB",
        last_light="#CCDFB1",
        last_dark="#A2B88F",
        selected_square="#F0C477",
        cursor_square="#B1D8DC",
        check_square="#DA8F87",
        target="#3E596E",
        frame="#22364F",
        inlay="#9CC6EA",
        paper="#E9EEF4",
        paper_line="#D8E1EB",
        ink="#1A2736",
    ),
    ColorTheme(
        id="plum",
        label="Plum",
        description="A lavender board, dark violet panels, and lilac accents.",
        dark=True,
        background="#1C1526",
        surface="#292037",
        panel="#30263F",
        foreground="#ECE3F3",
        muted="#B7A5C7",
        accent="#D3A7ED",
        on_accent="#281C35",
        border="#715786",
        button="#42334F",
        button_hover="#594069",
        error="#F1A0AC",
        light_square="#E9E0EF",
        dark_square="#A38BAF",
        last_light="#D8DA9B",
        last_dark="#B6B878",
        selected_square="#E9C47E",
        cursor_square="#A7CFD0",
        check_square="#DC8C9C",
        target="#654774",
        frame="#432E57",
        inlay="#CFA9E6",
        paper="#F0E8F4",
        paper_line="#E2D6EA",
        ink="#2B1D38",
    ),
    ColorTheme(
        id="parchment",
        label="Parchment",
        description="A light cream interface with brown text and a pale oak board.",
        dark=False,
        background="#F3EBDD",
        surface="#E5D7BF",
        panel="#EDE2CD",
        foreground="#352B24",
        muted="#716151",
        accent="#865B25",
        on_accent="#FFF9ED",
        border="#B8A487",
        button="#DDCBAA",
        button_hover="#CDB894",
        error="#A33732",
        light_square="#FAECD2",
        dark_square="#BA9969",
        last_light="#F5D981",
        last_dark="#D3B358",
        selected_square="#EAB958",
        cursor_square="#BCCDBB",
        check_square="#DF9581",
        target="#614625",
        frame="#A97C48",
        inlay="#FFF1D0",
        paper="#FFFAEE",
        paper_line="#F1E6CF",
        ink="#352B24",
    ),
    ColorTheme(
        id="high-contrast",
        label="High Contrast",
        description="Flat gray squares and plain pieces, with yellow highlights.",
        dark=True,
        background="#0B0B0B",
        surface="#151515",
        panel="#1D1D1D",
        foreground="#FFFFFF",
        muted="#C7C7C7",
        accent="#FFDA4A",
        on_accent="#0B0B0B",
        border="#A7A7A7",
        button="#333333",
        button_hover="#505050",
        error="#FF9CA1",
        light_square="#F3F3F3",
        dark_square="#929292",
        last_light="#D4ECB0",
        last_dark="#ACC987",
        selected_square="#FFDA4A",
        cursor_square="#85D9F0",
        check_square="#EE929C",
        target="#2A2A2A",
        frame="#262626",
        inlay="#FFFFFF",
        paper="#151515",
        paper_line="#2A2A2A",
        ink="#FFFFFF",
        flat=True,
    ),
)

DEFAULT_THEME = THEMES[0]
THEMES_BY_ID = {theme.id: theme for theme in THEMES}


def get_color_theme(name: str) -> ColorTheme:
    identifier = name.strip().lower().replace(" ", "-")
    try:
        return THEMES_BY_ID[identifier]
    except KeyError:
        raise ValueError(f"Unknown theme '{name}'. Press F7 or use /theme to choose one.") from None
