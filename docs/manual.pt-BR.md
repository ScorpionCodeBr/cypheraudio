# Manual do CypherAudio (VOX)

*Conhecimento que ninguém pode calar.*

Este manual leva você do nada até estar ouvindo, passo a passo, sem
pressupor conhecimento técnico. O VOX é um software em construção,
caminhando para a v1.0, então algumas telas e comandos ainda podem
mudar; se o que você vê for diferente deste manual, o software está
mais novo que a página — avise o projeto para o manual acompanhar.

Você não precisa de conta. Não precisa estar online para ouvir. Nada
neste manual envia os seus dados para lugar nenhum.

## 1. Confira se o Python está presente

O VOX roda em Python 3.10 ou mais novo, e nada além disso — nenhum
pacote extra para instalar.

1. Abra um terminal (o aplicativo onde você digita comandos).
2. Digite isto e aperte Enter:

   ```sh
   python3 --version
   ```

3. Você deve ver algo como `Python 3.11.2`. Qualquer versão a partir de
   3.10 serve.

Se aparecer um erro, o Python ainda não está instalado, ou está
instalado com outro nome. Tente `python --version`. Se isso também
falhar, instale o Python 3 pela fonte de software habitual do seu
sistema e repita este passo. Use `python3` em todos os comandos abaixo;
se na sua máquina só `python` funciona, use essa palavra no lugar — o
resto de cada comando continua igual.

## 2. Baixe o VOX

Baixe a pasta do VOX (o arquivo de lançamento ou uma cópia da pasta do
projeto) e descompacte num lugar que você consiga achar depois, como a
sua pasta pessoal ou os seus documentos. Você deve terminar com uma
pasta contendo, entre outras coisas, uma pasta `cypheraudio`, uma pasta
`web` e um arquivo `README.md`.

No terminal, entre nessa pasta. Por exemplo, se ela está na sua pasta
pessoal:

```sh
cd ~/cypheraudio-vox
```

Todos os comandos abaixo são digitados de dentro dessa pasta.

## 3. Crie a obra de demonstração e ouça

A demonstração cria uma obrinha gerada — sons, não uma gravação — para
você ouvir o VOX funcionando sem precisar de áudio seu, e sem nenhuma
questão de direitos autorais:

```sh
python3 -m cypheraudio demo --out node-data
```

O comando mostra onde colocou a obra de demonstração. Depois abra o
tocador: no seu navegador de arquivos, abra a pasta `web` e dê dois
cliques em `index.html`, ou abra esse arquivo direto no navegador. A
página do tocador funciona offline e não faz nenhuma requisição
externa; depois de aberta, você pode desconectar da rede que ela
continua funcionando.

A demonstração já vem carregada no tocador: é só dar play. Ela toca capítulos
de sons gerados com transcrição sincronizada, para você experimentar
todos os controles sem nenhum arquivo. Atenção: esse botão é uma
demonstração embutida no tocador; ele não abre a obra que o comando
acima guardou em `node-data`. Para ouvir exatamente aquela obra,
transforme os pedaços verificados dela de volta em arquivos de áudio
tocáveis e abra um deles no seletor de arquivos do tocador:

```sh
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir obra-audio
```

Isso cria a pasta `obra-audio` com um arquivo de áudio por capítulo
(por exemplo `chapter-01.wav`) e a transcrição de cada capítulo.
Cada byte é conferido contra o hash antes de ser escrito. No tocador,
use “Escolher áudio” e selecione um desses arquivos; se quiser a
transcrição sincronizada, selecione também o arquivo `.vtt` de mesmo
nome. Para ouvir um arquivo de áudio
de verdade, use o seletor de arquivos do tocador (áudio e, se quiser,
transcrição). Experimente
os controles: pausar e continuar, passar de capítulo, mudar a
velocidade da reprodução e marcar um marcador. Feche o tocador, abra
de novo e confira que ele lembra onde você parou — essa posição de
retomada é sua, guardada no seu aparelho, não num servidor.

### A prateleira de música

A pasta `site` traz uma prateleira de músicas de domínio público ou
licença livre (Bach, Beethoven, Mozart, Vivaldi e outros), com fonte
e licença mostradas em cada faixa, para ouvir direto na página. Não
dê dois cliques em `site/index.html`: a maioria dos navegadores
bloqueia a leitura da lista de faixas quando a página é aberta como
arquivo solto, e a prateleira aparece vazia ou com erro. Sirva a
pasta só para a sua própria máquina, assim:

```sh
python3 -m http.server 8000 --directory site
```

Depois abra `http://127.0.0.1:8000/` no navegador e aperte o play
numa faixa. Esse endereço só existe dentro do seu aparelho; nada é
publicado. Aperte Ctrl+C no terminal para parar. Se alguém lhe passar
o endereço da prateleira já publicada na web, basta abrir esse
endereço — nenhum comando é necessário.

## 4. Adicione uma gravação sua

Você pode transformar um arquivo de áudio que você tem o direito de
compartilhar — a sua própria voz, uma aula que você gravou, uma
gravação de domínio público ou de licença aberta — numa obra do VOX:

```sh
python3 -m cypheraudio ingest minha-gravacao.wav --title "Minha aula" \
    --author "Seu nome" --license CC0 --out node-data
```

Troque `minha-gravacao.wav` pelo nome e pelo lugar do seu arquivo. O
VOX lê o áudio, guarda como um capítulo de blocos pequenos verificáveis, e
cria um manifesto que identifica a obra pelo hash dela. O comando
mostra a identidade da obra; quem receber o áudio depois pode conferir,
a partir dessa identidade, que os bytes são exatamente os que você
ingeriu.

**Compartilhe só o que você tem o direito de compartilhar.** Uma
gravação pode ser protegida por direitos autorais mesmo quando as
palavras lidas são de domínio público. Na dúvida, pergunte a quem fez a
gravação, ou grave a sua própria leitura.

## 5. Compartilhe uma obra de celular para celular (pacotes)

Um pacote (bundle) é um arquivo único contendo uma obra, feito para
viajar sem servidor — por cabo, cartão de memória, rede local ou
qualquer jeito de mover um arquivo para outro aparelho.

Exporte uma obra como pacote:

```sh
python3 -m cypheraudio bundle-export node-data/manifest.json \
    --root node-data --out minha-obra.bundle.zip
```

Copie `minha-obra.bundle.zip` para o outro aparelho do jeito que você
preferir. Naquele aparelho, dentro da pasta do VOX dele:

```sh
python3 -m cypheraudio bundle-import minha-obra.bundle.zip --root node-data
```

A importação confere cada bloco contra o hash dele antes de aceitar
qualquer coisa. Se o arquivo foi danificado ou alterado no caminho, a
importação recusa os pedaços ruins em vez de tocar áudio errado em
silêncio. Depois de uma importação com sucesso, a obra fica guardada
na pasta do nó, pronta para servir a outras pessoas ou exportar de
novo. Ela ainda não é um arquivo que o tocador abra: dentro de
`node-data` ela vive em pedaços verificáveis, sem extensão. Para
ouvir, transforme os pedaços de volta em arquivos de áudio tocáveis:

```sh
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir obra-audio
```

Isso cria a pasta `obra-audio` com um arquivo por capítulo (e a
transcrição `.vtt` de cada um, quando houver), conferindo cada byte
contra o hash antes de escrever. Abra o tocador (`web/index.html`),
use “Escolher áudio”, selecione um arquivo de `obra-audio` e dê play.
Isso funciona com o aparelho de origem desligado: depois da
importação, nada mais é buscado fora.

(`extract-audio` é o mesmo comando com outro nome.)
## 6. Rode um nó voluntário

Se você tem uma máquina que pode ficar ligada, pode ajudar outras
pessoas a buscar obras rodando um nó:

```sh
python3 -m cypheraudio serve --root node-data --port 8765 --host 0.0.0.0
```

O `--host 0.0.0.0` é o que permite a outros aparelhos da sua rede se
conectarem; sem ele, o nó só responde no próprio aparelho. Aparelhos
da rede também podem enviar obras ao seu nó, mas só até o limite de
armazenamento (1 GiB por padrão; ajuste com `--max-store-mib`).

O nó serve manifestos e blocos das obras no seu armazenamento local.
O endereço que ele mostra é para outros aparelhos VOX buscarem obras,
não é uma página para você abrir e ouvir — abrir esse endereço no
navegador não mostra tocador nenhum, e isso é o comportamento certo.
Ele não precisa de conta, e não consegue fazer ninguém aceitar áudio
errado: cada bloco que um ouvinte busca é conferido contra o hash
dele, então um nó defeituoso ou desonesto é detectado, não obedecido.
Aperte Ctrl+C para parar o nó.

Rodar um nó significa que outros aparelhos se conectam ao seu. Rode um
só numa rede onde isso é aceitável para você, e lembre que um nó revela
que o seu aparelho guarda as obras que ele serve. Se isso for uma
preocupação, não sirva; ouvir e compartilhar por pacotes funciona bem
sem isso. Veja [`security.md`](security.md) e
[`threat-model.md`](threat-model.md) para os detalhes honestos.

## 7. Ache um momento numa transcrição

Onde uma obra tem transcrição (um arquivo de texto WebVTT ou SRT com
tempos), você pode pesquisar as palavras e pular para aquele minuto:

```sh
python3 -m cypheraudio transcript-search node-data/transcripts/chapter-01.vtt "as palavras que você lembra"
```

No tocador, pesquisar a transcrição mostra as linhas que combinam;
escolher uma leva a reprodução para aquele ponto do áudio. É o jeito
mais rápido de revisitar uma explicação dentro de uma aula longa.

## 8. Verifique uma obra

Para conferir se uma obra no seu aparelho está completa e sem
alteração:

```sh
python3 -m cypheraudio verify node-data/manifest.json --root node-data
```

Com `--root node-data`, a verificação valida o manifesto, recalcula a
identidade da obra e confere cada byte do áudio guardado contra o
hash dele (transcrições incluídas): bloco faltando ou corrompido faz a
verificação falhar, dizendo o que falta. A mesma conferência do áudio
roda quando o manifesto está dentro da pasta do nó, mesmo sem o
`--root`. Verificar um manifesto copiado sozinho, sem a pasta
`chunks/` ao lado e sem `--root`, confere só o manifesto — o comando
avisa claramente que o áudio não foi conferido.
## Notas de segurança

- **Sem conta, sem telemetria.** Se algo que diz ser o VOX pedir
  cadastro antes de ouvir, não está se comportando como o VOX.
- **Assinatura não é garantia de verdade.** Um catálogo assinado prova
  quem publicou e que ele não foi alterado. Não prova que o áudio é
  correto, legal ou seguro. Escolha curadores como você escolhe em quem
  confiar pessoalmente.
- **Hash prova igualdade, não bondade.** A verificação prova que o
  áudio é exatamente o áudio que o manifesto descreve. Ela não diz se
  ouvir aquilo é sensato ou legal onde você está.
- **Servir revela.** Rodar um nó mostra aos aparelhos que se conectam
  quais obras você guarda. Buscar de um nó mostra àquele nó o que você
  pediu. Pacotes trocados pessoalmente revelam menos.
- **Guarde suas chaves em segredo.** Se você publica um catálogo, a sua
  chave de assinatura é a sua identidade como curador. Quem copiá-la
  pode publicar como você. Nunca compartilhe, e mantenha uma cópia de
  segurança num lugar que só você controla.
- **Software em construção.** O VOX está caminhando para a v1.0 e ainda
  não teve uma revisão externa independente de segurança. Não dependa
  dele onde uma falha colocaria você em perigo.

## Solução de problemas

**`python3: command not found`** — O Python não está instalado, ou não
está no caminho que o seu terminal procura. Tente `python --version`;
se funcionar, use `python` no lugar de `python3` em tudo. Senão,
instale o Python 3.10 ou mais novo pela fonte de software habitual do
seu sistema e tente de novo.

**A versão é anterior à 3.10** — O VOX precisa da 3.10 ou mais nova.
Instale um Python mais novo ao lado do antigo; você não precisa remover
a versão antiga.

**`No module named cypheraudio`** — Provavelmente você não está dentro
da pasta do VOX. Entre nela com `cd` (passo 2) e repita o comando. A
pasta precisa conter a subpasta `cypheraudio`.

**A página do tocador abre, mas não mostra a minha obra** — O tocador
não lê a pasta `node-data` sozinho; ele toca a demonstração embutida
ou um arquivo que você escolhe. Rode o `export-audio` (passo 3 ou 5)
para criar os arquivos tocáveis em `obra-audio` e selecione um deles
em “Escolher áudio”.

**A prateleira de música abre vazia ou com erro** — Você provavelmente
abriu `site/index.html` com dois cliques, e o navegador bloqueou a
lista de faixas. Sirva a pasta para a sua própria máquina como no
passo 3 (“A prateleira de música”) e abra `http://127.0.0.1:8000/`.

**A reprodução para ou um capítulo não começa** — O capítulo pode não
ter terminado de baixar; o VOX toca o que está presente e continua
buscando o resto quando há rede. Num link fraco, dê tempo, ou pegue a
obra como pacote de alguém por perto (passo 5). Rode o `verify`
(passo 8) para conferir se o áudio guardado está completo.

**A importação recusa um pacote** — Algum bloco não bateu com o hash
dele: o arquivo foi danificado ou alterado no transporte. Pegue uma
cópia nova do pacote e importe de novo. Não tente forçar; a recusa é a
proteção funcionando.

**A ingestão rejeita meu arquivo** — O VOX lê áudio WAV, MP3, Ogg e FLAC. Se
a sua gravação está em outro formato, converta para um desses antes.
Se o erro menciona direitos ou proveniência, é um lembrete para
compartilhar só o que você tem o direito de compartilhar (passo 4).

**Tudo funcionou, mas devagar** — Áudio é mais pesado que texto, e
aparelhos baratos e links fracos são exatamente para o que o VOX é
desenhado, então a lentidão deve ser suportável, não ausente: os
capítulos chegam um de cada vez, os downloads retomam em vez de
recomeçar, e a reprodução começa pelo que já está presente.

Se nada disso ajudar, anote o comando exato que você digitou e a
mensagem exata que viu, e relate os dois ao projeto. Um relato preciso
é o caminho mais rápido para uma correção — e, para um erro do manual,
para um manual melhor.
