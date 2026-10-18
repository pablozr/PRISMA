#!/usr/bin/env python3
"""
Gera o banner do README em duas variantes (clara e escura).

Uso:  python3 .github/assets/gen_banner.py     # escreve .github/assets/banner-*.svg

A imagem é o próprio nome do projeto: um prisma que recebe um feixe único,
os dados do SIE, e o decompõe em um espectro, um feixe por público atendido.
SVG servido por <img> no GitHub não carrega webfonts, então só pilhas de
fontes do sistema.
"""
import os

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 420

SERIF = "'Iowan Old Style','Palatino Linotype',Palatino,'Book Antiqua',Georgia,'Times New Roman',serif"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"

THEMES = {
    "light": dict(
        bg="#f7f4ed", ink="#1c2433", muted="#5a6472", faint="#8d96a2", border="#e2dccf",
        accent="#b4532f", glass=("#1c2433", .07, .02),
        spectrum=["#c0583a", "#cf9433", "#6f9150", "#35808f", "#5b5d9e"],
    ),
    "dark": dict(
        bg="#0e141d", ink="#ece6d9", muted="#9aa3ad", faint="#5f6b78", border="#263140",
        accent="#e07a55", glass=("#ece6d9", .09, .02),
        spectrum=["#e07a55", "#e5b25a", "#9bbb76", "#5fb0c0", "#8f92da"],
    ),
}

AUDIENCES = ["catálogo público", "comunidade acadêmica", "professores e técnicos",
             "administração", "histórico de sincronização"]


def banner(t):
    apex, left, right = (800, 108), (706, 302), (894, 302)
    hit_in, hit_out = (762.4, 185.6), (842.3, 195.3)
    beam_ys = [118, 172, 226, 280, 334]
    beams, labels = [], []
    for y, color, label in zip(beam_ys, t["spectrum"], AUDIENCES):
        beams.append(f'<line x1="{hit_out[0]}" y1="{hit_out[1]}" x2="1060" y2="{y}" '
                     f'stroke="{color}" stroke-width="2" stroke-linecap="round"/>')
        labels.append(f'<text x="1074" y="{y + 4.5}" font-family="{SANS}" '
                      f'font-size="13" fill="{t["muted"]}">{label}</text>')
    gc, ga, gb = t["glass"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none">
<defs>
  <linearGradient id="glass" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{gc}" stop-opacity="{ga}"/>
    <stop offset="1" stop-color="{gc}" stop-opacity="{gb}"/>
  </linearGradient>
  <linearGradient id="beam-in" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['ink']}" stop-opacity="0"/>
    <stop offset=".35" stop-color="{t['ink']}" stop-opacity=".85"/>
    <stop offset="1" stop-color="{t['ink']}"/>
  </linearGradient>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>

<text x="64" y="78" font-family="{SANS}" font-size="12.5" letter-spacing="2.6" fill="{t['muted']}">UNIVERSIDADE FEDERAL DO ESTADO DO RIO DE JANEIRO · UNIRIO</text>
<rect x="64" y="96" width="56" height="2" fill="{t['accent']}"/>
<text x="58" y="212" font-family="{SERIF}" font-size="118" letter-spacing="9" fill="{t['ink']}">PRISMA</text>
<text x="64" y="256" font-family="{SERIF}" font-style="italic" font-size="21" fill="{t['ink']}">Plataforma de Referência e Integração de</text>
<text x="64" y="284" font-family="{SERIF}" font-style="italic" font-size="21" fill="{t['ink']}">Saberes e Mediação Acadêmica</text>
<text x="64" y="332" font-family="{SANS}" font-size="15.5" fill="{t['muted']}">Catálogo público de projetos acadêmicos, sincronizado com o SIE.</text>
<line x1="64" y1="360" x2="640" y2="360" stroke="{t['border']}"/>
<text x="64" y="384" font-family="{MONO}" font-size="12" letter-spacing=".6" fill="{t['faint']}">API · FastAPI · PostgreSQL · Redis · Google OAuth</text>

<line x1="606" y1="{hit_in[1] + 40}" x2="{hit_in[0]}" y2="{hit_in[1]}" stroke="url(#beam-in)" stroke-width="2.4" stroke-linecap="round"/>
<text x="626" y="{hit_in[1] + 22}" font-family="{MONO}" font-size="12" letter-spacing="1.5" fill="{t['muted']}">SIE</text>
{''.join(beams)}
<polygon points="{apex[0]},{apex[1]} {left[0]},{left[1]} {right[0]},{right[1]}" fill="url(#glass)" stroke="{t['ink']}" stroke-width="1.6" stroke-linejoin="round"/>
<line x1="{hit_in[0]}" y1="{hit_in[1]}" x2="{hit_out[0]}" y2="{hit_out[1]}" stroke="{t['ink']}" stroke-opacity=".55" stroke-width="1.6"/>
{''.join(labels)}
</svg>
'''


def main():
    for mode, t in THEMES.items():
        with open(os.path.join(OUT, f"banner-{mode}.svg"), "w", encoding="utf-8") as f:
            f.write(banner(t))
    print("banner written to", OUT)


if __name__ == "__main__":
    main()
