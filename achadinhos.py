#!/usr/bin/env python3
"""Achadinhos: do produto ao Reel publicado, com um comando.

  python achadinhos.py roteiro  <id>   # escreve roteiro + legenda (Claude ou modelo pronto)
  python achadinhos.py video    <id>   # monta o video 1080x1920 com narracao e textos
  python achadinhos.py pagina          # gera a pagina "link na bio" (docs/index.html)
  python achadinhos.py postar   <id>   # publica o Reel no Instagram (Graph API)
  python achadinhos.py proximo         # pega o proximo produto 'novo' e faz tudo acima
  python achadinhos.py buscar [n]      # Claude pesquisa n produtos em alta e adiciona ao CSV

Os produtos ficam em produtos.csv; fotos/clipes de cada produto em midia/<id>/.
"""
import asyncio, csv, datetime, html, json, os, shutil, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent
CSV = RAIZ / "produtos.csv"
W, H = 1080, 1920
IDIOMA = os.getenv("IDIOMA", "en")  # en = publico canadense; pt = publico brasileiro
VOZ = os.getenv("VOZ", "en-CA-ClaraNeural" if IDIOMA == "en" else "pt-BR-FranciscaNeural")
AVISO = {  # aviso obrigatorio do Amazon Associates + FTC/Competition Bureau
    "en": "#ad As an Amazon Associate I earn from qualifying purchases.",
    "pt": "#publi Como Associado da Amazon, ganho com compras qualificadas.",
}[IDIOMA]
CAMPOS = ["id", "nome", "busca", "link", "categoria", "beneficios", "status", "postado_em"]
TAG = os.getenv("AMAZON_TAG", "")  # sua tag de afiliado, ex.: lucas0a-20


def link_de(p):
    """Link direto do produto, se voce colou um; senao a busca na Amazon.ca com a sua tag
    (a Amazon paga comissao sobre o que a pessoa comprar em 24 h depois do clique)."""
    if p.get("link"):
        return p["link"]
    from urllib.parse import quote_plus
    return f"https://www.amazon.ca/s?k={quote_plus(p['busca'])}" + (f"&tag={TAG}" if TAG else "")


def env(nome):
    v = os.getenv(nome)
    if not v:
        sys.exit(f"Falta a variavel {nome} (veja .env.example)")
    return v


# ---------- produtos ----------
def ler():
    with open(CSV, newline="", encoding="utf-8") as f:
        return [{c: (l.get(c) or "") for c in CAMPOS} for l in csv.DictReader(f)]


def salvar(linhas):
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, lineterminator="\n")
        w.writeheader()
        w.writerows(linhas)


def produto(pid):
    for p in ler():
        if p["id"] == str(pid):
            return p
    sys.exit(f"Produto {pid} nao esta em produtos.csv")


# ---------- 1. roteiro ----------
def roteiro(p):
    destino = RAIZ / "saida" / f"{p['id']}.json"
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_PROFILE"):
        r = roteiro_claude(p)
    else:
        r = roteiro_modelo(p)
    stock = "" if (RAIZ / "midia" / p["id"]).exists() else ("🎥 Stock footage, not the actual product.\n" if IDIOMA == "en" else "🎥 Imagens ilustrativas, nao do produto.\n")
    r["legenda"] = f"{r['legenda']}\n\n🔗 Link in bio → #{p['id']}\n{stock}{AVISO}\n{' '.join(r['hashtags'])}"
    destino.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"roteiro -> {destino}")
    return r


def roteiro_claude(p):
    from pydantic import BaseModel
    import anthropic

    class Roteiro(BaseModel):
        gancho: str          # 1a frase na tela, max 7 palavras
        cenas: list[str]     # 3 a 5 frases curtas na tela (max 8 palavras cada)
        narracao: str        # texto falado, 35-60 palavras
        legenda: str         # legenda do post, sem hashtags, sem link
        hashtags: list[str]  # 5 a 8 hashtags
        visuais: list[str]   # 1 termo de busca de video de banco (ingles) por tela: gancho + cenas

    lingua = "English (Canadian audience)" if IDIOMA == "en" else "Brazilian Portuguese"
    pedido = f"""Write a short-form video script (Instagram Reels/TikTok, 15-25 s) for a "cool finds" account.
Language: {lingua}. Product: {p['nome']}. Category: {p['categoria']}. Real benefits: {p['beneficios']}.
Rules: first line must stop the scroll (problem or surprise). Only claim the benefits given, no invented
specs, no prices, no "best ever"/medical claims. End by telling viewers the link is in the bio, item #{p['id']}.
Casual, friendly, honest tone: say what it does, not that it "changes your life". Hashtags start with #.
The video uses free stock footage, NOT footage of this exact product. So "visuais" must be one English
stock-video search term per on-screen line (gancho first, then each cena), showing the everyday situation
or problem (e.g. "scraping ice car windshield", "dark closet"), never a branded product. The script must
not say "look at this" or imply the footage shows the product."""
    cliente = anthropic.Anthropic()
    resp = cliente.beta.messages.parse(
        model=os.getenv("MODELO", "claude-opus-5-5"),
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # se o modelo recusar, a API tenta outro sozinha
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": pedido}],
        output_format=Roteiro,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        print("Claude nao gerou o roteiro; usando o modelo pronto.")
        return roteiro_modelo(p)
    return resp.parsed_output.model_dump()


def roteiro_modelo(p):
    """Sem chave de API: roteiro de modelo fixo a partir dos beneficios do CSV."""
    b = [x.strip() for x in p["beneficios"].split(";") if x.strip()][:4]
    if IDIOMA == "en":
        return {"gancho": f"A {p['nome']}? Here's what it does", "cenas": b + [f"Link in bio · #{p['id']}"],
                "narracao": f"Quick find: a {p['nome']}. " + ". ".join(b) + f". It's item number {p['id']}, link in my bio.",
                "legenda": f"{p['nome']} 👀 Would you get one?", "hashtags": ["#amazonfinds", "#amazonca", "#canadafinds", "#musthaves", "#tiktokmademebuyit"],
                "visuais": [p["categoria"] + " lifestyle"] * (len(b) + 2)}
    return {"gancho": f"{p['nome']}: o que ele faz", "cenas": b + [f"Link na bio · #{p['id']}"],
            "narracao": f"Achadinho do dia: {p['nome']}. " + ". ".join(b) + f". E o item {p['id']}, link na bio.",
            "legenda": f"{p['nome']} 👀 Voce compraria?", "hashtags": ["#achadinhos", "#achadinhosamazon", "#brasileirosnocanada", "#comprinhas"],
            "visuais": [p["categoria"] + " lifestyle"] * (len(b) + 2)}


# ---------- 2. video ----------
def fonte(tam):
    for f in ["/usr/share/fonts/opentype/inter/Inter-Black.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]:
        if Path(f).exists():
            return ImageFont.truetype(f, tam)
    return ImageFont.load_default(tam)


def cartela(texto, destino, topo=False):
    """PNG transparente 1080x1920 com o texto numa caixa branca arredondada."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = fonte(78)
    linhas = textwrap.wrap(texto, 18)
    alt = 96 * len(linhas)
    y0 = 260 if topo else H - 520 - alt
    d.rounded_rectangle((70, y0 - 40, W - 70, y0 + alt + 30), 36, fill=(255, 255, 255, 235))
    for i, l in enumerate(linhas):
        d.text((W / 2, y0 + i * 96 + 48), l, font=f, fill=(20, 20, 20), anchor="mm")
    img.save(destino)


def duracao(arq):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arq)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def narrar(texto, destino):
    """Voz gratis do edge-tts. Sem internet/voz: devolve None e o video sai so com texto."""
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(texto, VOZ, rate="+8%").save(str(destino)))
        return destino if duracao(destino) > 0 else None
    except Exception as e:
        print(f"Sem narracao ({e.__class__.__name__}); video vai sem voz.")
        return None


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def baixar_stock(termos, pasta):
    """Um clipe vertical gratis do Pexels por tela (licenca permite uso comercial, sem pagar)."""
    import requests
    cab = {"Authorization": env("PEXELS_API_KEY")}
    clipes, usados = [], set()
    for i, termo in enumerate(termos):
        r = requests.get("https://api.pexels.com/videos/search", headers=cab, timeout=30,
                         params={"query": termo, "orientation": "portrait", "size": "medium", "per_page": 8})
        r.raise_for_status()
        for v in r.json().get("videos", []):
            arqs = [f for f in v["video_files"] if f.get("height") and f["height"] >= 1280 and f["width"] < f["height"]]
            if v["id"] in usados or not arqs:
                continue
            usados.add(v["id"])
            f = min(arqs, key=lambda f: f["height"])  # menor que ainda e HD: baixa mais rapido
            destino = pasta / f"stock{i}.mp4"
            destino.write_bytes(requests.get(f["link"], timeout=120).content)
            clipes.append(destino)
            break
    return clipes


def midias_de(p, r, tmp):
    """Fotos/clipes seus em midia/<id>/ tem prioridade; senao, banco de videos gratis."""
    pasta = RAIZ / "midia" / p["id"]
    proprias = sorted(x for x in pasta.glob("*") if x.suffix.lower() in
                      {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"}) if pasta.exists() else []
    if proprias:
        return proprias
    if os.getenv("PEXELS_API_KEY"):
        return baixar_stock(r.get("visuais") or [p["busca"] or p["nome"]], tmp)
    return []


def video(p, r=None):
    r = r or json.loads((RAIZ / "saida" / f"{p['id']}.json").read_text(encoding="utf-8"))
    textos = [r["gancho"]] + r["cenas"]
    tmp = Path(tempfile.mkdtemp())
    midias = midias_de(p, r, tmp)
    if not midias:
        sys.exit(f"Sem imagens para #{p['id']}: defina PEXELS_API_KEY ou coloque fotos em midia/{p['id']}/")
    audio = narrar(r["narracao"], tmp / "voz.mp3")
    total = max(duracao(audio) + 0.8 if audio else 0, 2.6 * len(textos))
    seg = total / len(textos)
    partes = []
    for i, txt in enumerate(textos):
        m = midias[i % len(midias)]
        cartela(txt[:1].upper() + txt[1:], tmp / f"t{i}.png", topo=(i == 0))
        saida = tmp / f"p{i}.mp4"
        cobrir = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
        if m.suffix.lower() in {".mp4", ".mov"}:
            entrada = ["-stream_loop", "-1", "-i", m]
            base = f"[0:v]{cobrir},setsar=1,fps=30"
        else:  # foto: zoom lento (Ken Burns)
            entrada = ["-i", m]  # zoompan gera os quadros a partir de 1 foto
            z = "zoom+0.0009" if i % 2 == 0 else "if(eq(on,0),1.12,zoom-0.0009)"
            base = (f"[0:v]scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
                    f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={int(seg*30)+1}:s={W}x{H}:fps=30,setsar=1")
        ff(*entrada, "-i", tmp / f"t{i}.png", "-filter_complex", f"{base}[b];[b][1:v]overlay=0:0,format=yuv420p",
           "-t", f"{seg:.2f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", saida)
        partes.append(saida)
    (tmp / "lista.txt").write_text("".join(f"file '{x}'\n" for x in partes))
    destino = RAIZ / "docs" / "videos" / f"{p['id']}.mp4"
    som = ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "128k"] if audio else []
    ff("-f", "concat", "-safe", "0", "-i", tmp / "lista.txt", *som, "-c:v", "copy", "-movflags", "+faststart",
       "-t", f"{total:.2f}", destino)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"video -> {destino} ({total:.1f}s)")
    return destino


# ---------- 3. pagina link na bio ----------
def pagina():
    itens = [p for p in ler() if p["status"] == "postado"][::-1]
    cards = "\n".join(
        f'<a class="item" href="{html.escape(link_de(p))}" rel="nofollow sponsored">'
        f'<b>#{html.escape(p["id"])}</b> {html.escape(p["nome"])}</a>' for p in itens)
    titulo = os.getenv("NOME_CANAL", "My Finds")
    (RAIZ / "docs" / "index.html").write_text(f"""<!DOCTYPE html><html lang="{IDIOMA}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(titulo)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:520px;margin:0 auto;padding:20px;background:#fafafa}}
h1{{text-align:center}}input{{width:100%;padding:12px;font-size:16px;border:1px solid #ccc;border-radius:10px;box-sizing:border-box}}
.item{{display:block;background:#fff;margin:10px 0;padding:16px;border-radius:12px;text-decoration:none;color:#111;box-shadow:0 1px 3px #0002}}
small{{display:block;color:#666;text-align:center;margin-top:24px}}</style></head><body>
<h1>{html.escape(titulo)}</h1>
<input id="q" placeholder="{'Search # or name' if IDIOMA == 'en' else 'Busque o # ou nome'}" oninput="for(const a of document.querySelectorAll('.item'))a.style.display=a.textContent.toLowerCase().includes(this.value.toLowerCase().replace('#',''))?'':'none'">
{cards}
<small>{html.escape(AVISO.replace('#ad ', '').replace('#publi ', ''))}<br>Videos: stock footage from Pexels.</small>
</body></html>""", encoding="utf-8")
    print(f"pagina -> docs/index.html ({len(itens)} produtos)")


# ---------- 4. postar no Instagram ----------
def postar(p, r=None):
    import requests
    r = r or json.loads((RAIZ / "saida" / f"{p['id']}.json").read_text(encoding="utf-8"))
    ig, token = env("IG_USER_ID"), env("IG_TOKEN")
    url_video = f"{env('URL_PUBLICA').rstrip('/')}/videos/{p['id']}.mp4"
    api = f"https://graph.instagram.com/{os.getenv('GRAPH_VERSAO', 'v25.0')}"
    cab = {"Authorization": f"Bearer {token}"}
    c = requests.post(f"{api}/{ig}/media", headers=cab, timeout=60,
                      json={"media_type": "REELS", "video_url": url_video, "caption": r["legenda"], "share_to_feed": True})
    c.raise_for_status()
    cid = c.json()["id"]
    for _ in range(10):  # a Meta pede checar 1x/min, por ate ~5-10 min
        time.sleep(30)
        st = requests.get(f"{api}/{cid}", params={"fields": "status_code"}, headers=cab, timeout=30).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram recusou o video: {st}")
    pub = requests.post(f"{api}/{ig}/media_publish", headers=cab, json={"creation_id": cid}, timeout=60)
    pub.raise_for_status()
    print(f"publicado no Instagram: {pub.json()['id']}")


def marcar_postado(pid):
    linhas = ler()
    for p in linhas:
        if p["id"] == pid:
            p["status"], p["postado_em"] = "postado", datetime.date.today().isoformat()
    salvar(linhas)


# ---------- 5. buscar produtos ----------
def buscar(n=7):
    """Claude pesquisa na web o que esta em alta e adiciona n produtos novos ao CSV."""
    import re, anthropic
    linhas = ler()
    ja = ", ".join(p["nome"] for p in linhas) or "none"
    pedido = f"""You pick products for a "cool Amazon finds" short-video account aimed at Canada.
Today is {datetime.date.today()}. Search the web for products trending NOW on TikTok/Instagram and in
Amazon best-seller roundups, plus what is seasonal in Canada this month. Pick {n} products that are:
generic (sold by many brands on amazon.ca), under CAD 50, easy to show working in a 15 s phone video,
and not in this list: {ja}. Avoid: medical/supplement claims, weapons, adult items, branded knock-offs.
When done, answer with ONLY a JSON array, each item:
{{"nome": short English product name, "busca": amazon.ca search words (3-6 words),
 "categoria": one word, "beneficios": 3-4 short real benefits separated by ";"}}"""
    cliente = anthropic.Anthropic()
    msgs = [{"role": "user", "content": pedido}]
    extra = {}
    for _ in range(6):  # pause_turn: a busca na web pede para continuar; reenvia a resposta como esta
        resp = cliente.messages.create(
            model=os.getenv("MODELO", "claude-opus-5-5"), max_tokens=16000,
            output_config={"effort": "medium"},
            tools=[{"type": "web_search_20260318", "name": "web_search", "max_uses": 8,
                    "user_location": {"type": "approximate", "country": "CA"}}],
            messages=msgs, **extra)
        if getattr(resp, "container", None):
            extra = {"container": resp.container.id}
        if resp.stop_reason != "pause_turn":
            break
        msgs.append({"role": "assistant", "content": resp.content})
    texto = "".join(b.text for b in resp.content if b.type == "text")
    achado = re.search(r"\[.*\]", texto, re.S)
    if resp.stop_reason == "refusal" or not achado:
        sys.exit(f"Nao veio a lista de produtos ({resp.stop_reason}).")
    novos = json.loads(achado.group(0))
    prox = max([int(p["id"]) for p in linhas if p["id"].isdigit()] or [0]) + 1
    for i, x in enumerate(novos[:n]):
        linhas.append({"id": f"{prox + i:03d}", "nome": x["nome"], "busca": x["busca"], "link": "",
                       "categoria": x.get("categoria", ""), "beneficios": x["beneficios"],
                       "status": "novo", "postado_em": ""})
        print(f"+ #{prox + i:03d} {x['nome']}")
    salvar(linhas)


# ---------- comandos ----------
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    if cmd == "roteiro":
        roteiro(produto(arg))
    elif cmd == "video":
        video(produto(arg))
    elif cmd == "buscar":
        buscar(int(arg or 7))
    elif cmd == "pagina":
        pagina()
    elif cmd == "postar":
        p = produto(arg)
        marcar_postado(p["id"]); pagina()  # a pagina precisa ter o produto antes de o post ir ao ar
        postar(p)
    elif cmd == "proximo":
        stock = bool(os.getenv("PEXELS_API_KEY"))
        fila = [p for p in ler() if p["status"] == "novo" and (stock or (RAIZ / "midia" / p["id"]).exists())]
        if not fila:
            sys.exit("Nenhum produto 'novo' na fila. Rode 'buscar' ou adicione em produtos.csv.")
        p = fila[0]
        if os.getenv("GITHUB_OUTPUT"):  # o workflow usa o id no passo de postar
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"id={p['id']}\n")
        r = roteiro(p)
        video(p, r)
        marcar_postado(p["id"]); pagina()
        if os.getenv("SO_PREPARAR") != "1":
            postar(p, r)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
