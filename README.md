# Achadinhos automatizado

Um comando pega o próximo produto da lista, escreve o roteiro, monta o Reel (1080x1920, com narração e textos), atualiza a página "link na bio" e publica no Instagram. No GitHub Actions isso roda sozinho todo dia, de graça.

## O que você faz: nada no dia a dia
- **Produtos:** todo domingo o Claude pesquisa o que está em alta e adiciona 7 produtos em `produtos.csv`. O link da página é uma busca na Amazon.ca com a sua tag (`AMAZON_TAG`); a Amazon paga comissão sobre o que a pessoa comprar em 24 h.
- **Vídeos:** cada Reel é montado com vídeos de banco gratuitos do Pexels (uso comercial permitido), narração e textos. As cenas mostram a situação do dia a dia, não o produto exato, e a legenda avisa isso ("Stock footage, not the actual product"), para não enganar ninguém.
- **Opcional:** fotos ou clipes seus em `midia/<id>/` substituem o banco de vídeos e costumam vender mais. Um link direto da SiteStripe na coluna `link` substitui o link de busca.

## Rodar no seu PC (teste)
```bash
pip install -r requirements.txt      # precisa também do ffmpeg instalado
python achadinhos.py roteiro 001     # cria saida/001.json
python achadinhos.py video 001       # cria docs/videos/001.mp4
python achadinhos.py pagina          # cria docs/index.html
```
Sem `ANTHROPIC_API_KEY` o roteiro sai de um modelo pronto. Com a chave, o Claude escreve um roteiro novo para cada produto (custa centavos por vídeo). Para entrar sem chave: `ant auth login`.

## Deixar 100% automático (GitHub Actions)
1. Crie um repositório **público** chamado `achadinhos` e suba esta pasta (o GitHub Pages grátis só funciona em repositório público; os tokens ficam nos Secrets, nunca no código).
2. Em **Settings → Pages**, escolha *Source: GitHub Actions*.
3. Em **Settings → Secrets and variables → Actions** cadastre os Secrets `IG_USER_ID`, `IG_TOKEN`, `URL_PUBLICA` (ex.: `https://seu-usuario.github.io/achadinhos`), `PEXELS_API_KEY` (grátis em pexels.com/api) e `ANTHROPIC_API_KEY`. Em *Variables*, `AMAZON_TAG`, `IDIOMA` (`en` ou `pt`) e `NOME_CANAL`. A `ANTHROPIC_API_KEY` é necessária para a busca semanal de produtos (custa centavos por semana).
4. Pronto: todo dia às 18h (Toronto) ele posta o próximo produto `novo` que tenha mídia. O botão **Run workflow** posta na hora.

## Token do Instagram (uma vez)
1. Mude o Instagram para **conta profissional** (Criador ou Empresa).
2. Em developers.facebook.com crie um app do tipo *Business*, adicione o produto **Instagram** → *API setup with Instagram login*, e gere o token da sua conta com as permissões `instagram_business_basic` e `instagram_business_content_publish`. Como o app é só seu, deixe em modo de desenvolvimento e adicione a sua conta em *App roles → Instagram testers* (aceite o convite no app do Instagram). Assim não precisa de revisão da Meta.
3. O token dura 60 dias. Renove antes com:
   `curl "https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=SEU_TOKEN"` e atualize o Secret `IG_TOKEN`.

## TikTok e YouTube Shorts
A API do TikTok só publica em modo privado até o app passar por auditoria, e ferramentas "só para a minha conta" não são aprovadas. Então baixe o mesmo vídeo de `docs/videos/` e poste pelo celular (1 minuto). Faça o mesmo nos Shorts.

## Regras que não podem quebrar
- Toda legenda já sai com `#ad As an Amazon Associate I earn from qualifying purchases.`
- Não use fotos da Amazon editadas no vídeo (a política proíbe alterar o conteúdo deles).
- Não use vídeos de outros criadores nem do AliExpress: têm dono e dão strike de direitos autorais.
- Não escreva preço no vídeo (a Amazon só permite preço puxado pela API deles).
- O roteiro só diz benefícios reais, sem "mudou minha vida" nem promessa.
- Cadastre o perfil do Instagram e do TikTok como "site" na sua conta Associates.
