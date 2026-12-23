# Card de arte: o modelo da Arte, pelo Codex

A parte artística do estúdio é de um modelo só dela, que o dono escolheu: `bin/estudio delegacao card-arte` diz qual, com o
esforço. O setor de Arte roda pelo **Codex CLI** com esse modelo. Todo card com a etiqueta
"Setor: Arte" passa por aqui: conceito e key art, pixel art e animação (PixelLab), 3D (Tripo), VFX, arte de UI.

## Quem faz o quê

| Papel | Quem | Faz |
|---|---|---|
| Arte | o modelo da Arte, pelo Codex (`bin/estudio delegacao card-arte` dá o modelo e o esforço) | gera e redesenha: conceito, sprites, animação, modelos, VFX, UI |
| Ponte | o worker do card (Tech Artist), com o `ponte_modelo` e o `ponte_esforco` da mesma linha | escreve o brief do asset, chama o modelo da Arte, roda o pipeline do jogo (paleta, manifesto, import), monta o pacote do crítico, integra |
| Crítico | subagente novo a cada rodada, no modelo de `bin/estudio delegacao critico` | julga as capturas. **Nunca o modelo da Arte** |

A ponte não desenha no lugar do modelo da Arte. Se o caminho dele falha (ferramenta fora, integração não ligada), o
card vai para "Bloqueado" com a causa. Trocar quem faz a arte é decisão dele.

## O que está conferido e o que é piloto

| Coisa | Estado |
|---|---|
| `codex exec -m <modelo> -s read-only --skip-git-repo-check "<prompt>" < /dev/null` | **conferido**: responde a um prompt de texto |
| stdin fechado (`< /dev/null`) | **conferido**: sem ele o Codex fica esperando entrada e não começa |
| Versão do Codex | **conferido**: uma versão velha não mostra o modelo novo. O modelo não aparece: veja a versão antes de tudo |
| Opções `-C <pasta>`, `-s workspace-write`, `-i <imagem>…`, `-o <arquivo>`, `--add-dir <pasta>` | existem na ajuda do `codex exec`; **não exercitadas** com o modelo da Arte |
| Esforço por `-c model_reasoning_effort="<esforço>"` | **conferido**: o cabeçalho da execução mostra o modelo e o esforço |
| Arte gerada de ponta a ponta pelo modelo da Arte | **piloto** (três peças) |
| PixelLab dentro do Codex | **piloto**: `codex mcp add pixellab --url https://api.pixellab.ai/mcp --bearer-token-env-var PIXELLAB_API_KEY`; a chave é dele e é ele quem a põe no ambiente |
| Tripo dentro do Codex | **piloto**: a chave é dele e fica num arquivo no computador dele; ninguém a lê nem imprime |
| ElevenLabs (voz) | futuro; não é deste roteiro |

Enquanto o piloto não passar, um card de arte que dependa do que é piloto começa por rodar o piloto daquela
peça, e relata o que funcionou e o que não funcionou como linhas para a base. Não finja que o caminho está
pronto.

## O caminho de um card de arte

1. **Brief do asset** (o contrato Design → Arte de `estudio/fluxo.md`). Vem do brief do card, com:
   - o que é a peça e onde aparece no jogo (a tela, a câmera, o tamanho em pixels na tela);
   - as referências aprovadas, pelo caminho (o conceito, os vizinhos com que ela tem de ler como um conjunto);
   - as regras de arte que valem, **coladas** da base e do `AGENTS.md` do jogo: perspectiva, paleta, tamanho,
     contorno, luz, o que já foi recusado;
   - o formato de saída: arquivos, nomes, tamanho, fundo transparente, quadros da animação;
   - o que não fazer.
   Entradas da base a consultar antes de escrever (o lookup as traz): `art-pixellab`, `art-codex-key-art`,
   `art-isometric-perspective`, `art-palette-build-pipeline`, `art-scenery-cohesion`, `art-living-scenes`,
   `art-ui-kit-fonts-icons`, `anim-characters-sprites`, `vfx-weapon-effects`. As linhas de `fails` entram no
   brief como "não fazer".
2. **Chame o modelo da Arte**, com o stdin fechado, na pasta de trabalho do card:

   ```bash
   codex exec -m <modelo> -c model_reasoning_effort="<esforço>" -s workspace-write -C "<pasta de trabalho do card>" \
     -i "<referência 1>" -i "<referência 2>" -o "<arquivo com a resposta final>" \
     "<brief do asset>" < /dev/null
   ```

   - O modelo e o esforço são os de `bin/estudio delegacao card-arte` (a linha "execução" traz o começo do
     comando pronto). Nas sessões da pasta do estúdio, o gancho `bin/estudio hook delegacao` recusa o `codex exec`
     que sai sem eles, e com ele quase todo comando que só cita essas palavras. Passa o que apenas procura, numa linha
     só, com os programas de leitura que a recusa lista e o texto entre aspas simples: `grep -rn '<texto>' skills | head`.
     Arquivo ou mensagem de commit com essas palavras se escreve pela ferramenta de escrever arquivo.
   - Rode em segundo plano se passar de 2 minutos, com uma espera só. Passou de 4: grave a retomada e devolva.
   - Uma chamada por peça. Guarde o prompt e a resposta na pasta do card: são a evidência da linha da base.
   - As saídas vão primeiro para a pasta de prévia do jogo (o `AGENTS.md` dele diz qual), nunca
     direto para a pasta de assets.
   - Uma geração que custa crédito além do que já está contratado é gasto novo: pergunta para ele.
3. **Pipeline do jogo:** a peça escolhida passa pelas ferramentas do jogo (paleta, recorte, manifesto, import),
   como qualquer asset. É aqui que ela vira "a peça no manifesto", o contrato Arte → Gameplay.
4. **Veja no jogo:** a peça é julgada na câmera do jogo, nas poses do brief, não no arquivo solto.
5. **Crítico cego** ([critico.md](critico.md)), com o conceito aprovado e os vizinhos como referência. Candidato
   com grave é refeito ou sai antes de qualquer página.
6. **Conserto:** o que o crítico apontou volta ao modelo da Arte como um novo brief do asset, com o defeito dito como o
   que se vê ("a sombra cai para a esquerda; nos vizinhos cai para a direita") e a referência que mostra o certo.
   Não mande o laudo do crítico inteiro nem a sua opinião.
7. Passou: integra como qualquer card (SKILL.md, passo 7).

## Peça para o painel do estúdio

O painel do estúdio também tem arte, e ela é deste roteiro: a Engenharia Interna pede,
a Arte desenha, a Engenharia Interna integra. O que muda em relação a um jogo:

- o brief do asset é o pedido da Engenharia Interna (a linha Engenharia Interna → Arte de `estudio/fluxo.md`): confira
  na entrada que ele traz tamanho, escala, estados, paleta, referências e caminho de entrega; faltou, devolva;
- não há manifesto nem pipeline de jogo: a peça vai para `estudio/tema/arte/`, num commit da sua branch no
  repositório do estúdio, com a origem em `estudio/tema/arte/origem.toml` (um bloco `[[peca]]` por arquivo, no mesmo commit);
- você não mexe em `estudio/tema/tema.js` nem na página: a integração da tela é da Engenharia Interna. A peça do
  painel é card do estúdio e não passa pelo crítico cego; o que a Engenharia Interna
  recusar na conferência volta para você como um novo brief do asset;
- arte de terceiros pode entrar no painel, com a origem anotada. Nos jogos, não.

## Regras

- Arte de terceiros é só para o **painel do estúdio** (uso pessoal). Num jogo ela passa pelas licenças do setor de
  Marketing e Redes Sociais e, na dúvida, é pergunta para ele.
- Nada de chave, token ou login na linha de comando, no prompt, no brief ou no card.
- Não mude a configuração do Codex nem ligue integração nova sem pedido dele.
- Toda tentativa que falhou vira linha de `fails` na base, com o que foi pedido e o que saiu.
