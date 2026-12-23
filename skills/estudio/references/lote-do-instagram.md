# O lote de vídeos do Instagram

Uma pasta por lote, com os vídeos e um `lote.toml`. O nome da pasta é o nome do lote e não se reaproveita. A chave tem o próprio guia:
[chave-do-instagram.md](chave-do-instagram.md).

```toml
jogo = "<SIGLA>"

[[peca]]
id = "castelo"                          # curto, um por peça
tipo = "reel"                           # reel ou story
video = "castelo.mp4"
legenda = """
O texto do post."""
hashtags = ["#pixelart", "#indiegame"]  # vão no fim da legenda
capa = 2.5                              # só no reel: o instante do vídeo que vira a capa, em segundos; sem o campo, o começo
ia = true                               # feita com IA: o Instagram mostra o aviso
sugestao = "quinta, 18h"                # opcional: só um lembrete na tela, nada o executa
```

**Só vídeo.** Ele vai direto do computador do dono. Foto, carrossel e imagem de capa a API da Meta só busca num endereço público: uma arte
parada vira um reel. Story não leva legenda nem capa.

## O caminho

1. **Conferir:** `bin/estudio instagram --lote <PASTA>`. Não fala com a Meta, e escreve a linha pronta de cada peça sem erro.
2. **O dono publica**, uma peça por vez, no terminal dele: `bin/estudio instagram --publicar <PASTA> --peca <id>`. O comando abre o vídeo e a
   capa, mostra a legenda e pede um código. Com o código, a peça sai na hora e o endereço do post aparece. Código errado: nada sai.
   Nenhuma sessão nem subagente roda isso: o gancho recusa.
3. **Ler os números:** `bin/estudio instagram --numeros [JOGO]`, só das peças que saíram por aqui.

**O "sim" não fica guardado.** Ele vale para o vídeo que o comando leu e mostrou, e acaba com o comando.

**Não sai duas vezes.** O mesmo vídeo com a mesma legenda é o mesmo post, mesmo com outro nome. Se a ordem foi dada e a Meta não confirmou, a
peça fica "em dúvida" e não sai de novo: o `--numeros` pergunta à Meta. Enquanto ela não responder, quem olha a conta é uma pessoa.

## O que a conferência recusa

| Tipo | Tamanho | Duração |
|---|---|---|
| reel | 300 MB | 3 s a 15 min |
| story | 100 MB | 3 a 60 s |

Os dois: MP4 ou MOV, H.264 ou HEVC, 23 a 60 quadros por segundo, largura até 1920, 25 Mbps, áudio AAC. Fora de 9:16, só um aviso.
Legenda com as hashtags: até 2200 letras, 30 hashtags e 20 menções.

Para o vídeo do ffmpeg passar, exporte com `-c:v libx264 -pix_fmt yuv420p -c:a aac -ar 48000 -movflags +faststart -use_editlist 0`.
