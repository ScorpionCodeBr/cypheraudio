# Manual do CypherAudio (VOX)

*Conhecimento que ninguém pode calar.*

Este manual leva você do nada até estar ouvindo, passo a passo, sem
pressupor conhecimento técnico. Este manual descreve o VOX atual, com rede e pacotes no aplicativo
instalado; se
o que você vê for diferente deste manual, o software está mais novo
que a página — avise o projeto para o manual acompanhar.

Você não precisa de conta. Não precisa estar online para ouvir. Nada
neste manual envia os seus dados para lugar nenhum.

## Comece aqui no Windows (sem terminal)

Se você só quer ouvir, não precisa de nada do resto deste manual:
baixe o instalador do VOX no site do projeto, siga o assistente
passo a passo em português e clique no ícone "VOX — Áudio" na
área de trabalho. O VOX abre na janela própria dele — nunca como
aba do navegador —, em português, só na sua máquina, já com a
prateleira inicial de 8 faixas livres pronta para ouvir sem
internet. Nenhum terminal, nenhuma conta, nenhum passo seu além
do clique. Um segundo clique no ícone traz a janela para a
frente, ou reabre ela se você tiver fechado.

As seções numeradas abaixo são o caminho avançado — rodar o VOX
a partir do código, criar obras, compartilhar pacotes e operar um
nó voluntário. Elas usam terminal e são opcionais: quem instalou
pelo instalador não precisa delas para ouvir.

## 1. Confira se o Python está presente

O VOX roda em Python 3.10 ou mais novo, e nada além disso — nenhum
pacote extra para instalar.

1. Abra um terminal: é o aplicativo onde você digita comandos. Para
   achar, procure por "terminal" na lista de aplicativos do seu
   sistema e abra o aplicativo com esse nome.
2. Digite isto e aperte Enter:

   ```sh
   python3 --version
   ```

3. Se aparecer algo como `Python 3.11.2`, deu certo: qualquer versão
   a partir de 3.10 serve, e você pode seguir para a seção 2. Use
   `python3` em todos os comandos abaixo.

Se aparecer um erro em vez da versão, tente o outro nome:

```sh
python --version
```

Se aparecer `Python 3.10` ou maior, deu certo também — só que na sua
máquina o nome é `python`. Use essa palavra no lugar de `python3` em
todos os comandos abaixo; o resto de cada comando continua igual.

Se os dois derem erro, o Python ainda não está instalado. Instale o
Python 3 pela fonte de software habitual do seu sistema (a loja de
aplicativos dele) e repita esta seção desde o passo 1.

## 2. Baixe o VOX

Baixe a pasta do VOX (o arquivo de lançamento ou uma cópia da pasta do
projeto) e descompacte num lugar que você consiga achar depois, como a
sua pasta pessoal ou os seus documentos. Você deve terminar com uma
pasta contendo, entre outras coisas, uma pasta `cypheraudio`, uma pasta
`web` e um arquivo `README.md`.

No terminal, entre nessa pasta. O zip de lançamento descompacta numa
pasta chamada `cypheraudio-vox-<versão>` (por exemplo
`cypheraudio-vox-1.0.0`); uma cópia da pasta do projeto pode se chamar
simplesmente `cypheraudio-vox`. Use o nome que você realmente vê —
por exemplo, se a pasta de lançamento está na sua pasta pessoal:

```sh
cd ~/cypheraudio-vox-<versão>
```

Todos os comandos abaixo são digitados de dentro dessa pasta.
**Atenção: as mensagens dos comandos saem só em inglês**, mesmo você
seguindo este manual em português; os comandos em si são idênticos nos
dois idiomas. Este manual usa um único conjunto de nomes de exemplo
do começo ao fim (`work-audio` para o áudio exportado,
`my-work.bundle.zip` para um pacote); o programa pode sugerir nomes
de demonstração (como `demo-audio` ou `demo.zip`) nas mensagens dele
— qualquer nome serve, desde que você use o mesmo nome no passo
seguinte.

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
    --root node-data --out-dir work-audio
```

Isso cria a pasta `work-audio` com um arquivo de áudio por capítulo
e a transcrição de cada capítulo. Os arquivos de capítulo sempre têm
dois dígitos com zero à esquerda — `chapter-01.wav`, `chapter-02.wav`
e assim por diante, nunca `chapter-1.wav` — então a transcrição
correspondente é `chapter-01.vtt`.
Cada byte é conferido contra o hash antes de ser escrito. No tocador,
use “Escolher áudio” e selecione um desses arquivos; se quiser a
transcrição sincronizada, selecione também o arquivo `.vtt` de mesmo
nome. Para ouvir um arquivo de áudio
de verdade, use o seletor de arquivos do tocador (áudio e, se quiser,
transcrição). Experimente
os controles: pausar e continuar, passar de capítulo, mudar a
velocidade da reprodução, marcar um marcador e ligar o temporizador
para dormir (ele conta só enquanto toca, pausa sozinho ao zerar e
guarda o seu lugar). No celular, bloqueie a tela enquanto toca: a obra
e o capítulo aparecem nela, e os botões da tela de bloqueio e do fone
tocam, pausam, voltam, avançam e passam de capítulo (na prateleira de
músicas, de faixa) sem desbloquear. Feche o tocador, abra
de novo e confira que ele lembra onde você parou — essa posição de
retomada é sua, guardada no seu aparelho, não num servidor.

### A prateleira de música

A pasta `site` traz uma prateleira de músicas de domínio público
pleno ou CC0 (Bach, Beethoven, Mozart, Vivaldi e outros), com fonte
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

**Teclado.** Você pode usar o VOX só pelo teclado: **Alt+P** leva
você ao botão de tocar/pausar de qualquer lugar da página, e Alt+P
de novo devolve você aonde estava (dentro de um campo de texto ele
não age — saia do campo primeiro). **Espaço** toca e pausa quando o
foco não está num botão nem num campo; **←/→** voltam 15 segundos e
avançam 30, com algo escolhido; **Escape** fecha capítulos e
transcrição. Os dois primeiros Tabs da página são atalhos para a
prateleira e para o tocador.

Feche a prateleira no meio de uma faixa e volte depois: "Continuar
ouvindo" aparece no topo com onde você parou e quanto falta, a mais
recente primeiro, e um toque retoma exatamente ali. A posição fica
só naquele aparelho e nunca é enviada para lugar nenhum; faixa que
você terminou (ou quase) não volta para a lista, e "Tirar da lista"
esquece qualquer entrada. No aplicativo instalado, as obras
ouvidas da rede são lembradas do mesmo jeito, capítulo incluído:
feche o VOX no capítulo 12 e "Continuar ouvindo" devolve você ao
capítulo 12, onde parou. Anterior/próximo andam pelos capítulos
daquela obra, e "Capítulos" no tocador abre a lista inteira — os
títulos quando a obra os tem, o capítulo em que você está marcado,
um toque para qualquer capítulo já completo e verificado neste
aparelho; o que ainda está a caminho diz isso, em vez de fingir. O
botão de tocar pausa e continua o que já está no tocador. Ao reabrir, o seu lugar válido mais recente já espera no tocador, pausado, com o nome e o segundo onde você parou — no aplicativo, o livro e o capítulo também — e um toque no play retoma dali. Nenhum áudio é baixado só por abrir a página: o arquivo só é pedido quando você toca, o que importa numa internet fraca ou pré-paga. Um link compartilhado vence sempre e abre a faixa dele; se o capítulo guardado ainda não está neste aparelho, ou o lugar já estava quase no fim, espera o próximo lugar válido, e sem nada guardado o tocador abre vazio como antes e o play começa a prateleira do início. O "Continuar ouvindo" continua com todos os lugares. Bloquear um curador ou uma obra também pode ser desfeito
na mesma seção da rede.

No aplicativo instalado, esses lugares moram no próprio VOX, não
no navegador: se ele abrir em outra porta, ou você trocar de
navegador ou de perfil neste aparelho, o "Continuar ouvindo" é o
mesmo, e os lugares guardados pelas versões anteriores são
trazidos sozinhos na primeira abertura. Nada disso sai do aparelho
— não entra na rede, em catálogo nem em pacote. No site público e
numa cópia em arquivo não há aplicativo para guardar, então os
lugares ficam naquele navegador, como antes: outro navegador ou
aparelho não os conhece. E, sendo honesto: o navegador pode apagar esses lugares se você limpar os dados do site, usar aba anônima ou se o aparelho apertar o espaço — no site não há cópia fora dali; no aplicativo instalado os lugares moram no VOX e não dependem disso. Se o capítulo em que você parou ainda não
está neste aparelho, a linha diz isso e o seu lugar fica guardado:
ouvir outro capítulo enquanto espera não apaga o capítulo 12, a
não ser que você mesmo escolha um capítulo. Quem usa este
aparelho vê essa mesma lista, então "Apagar todo o histórico"
apaga todos os lugares guardados num gesto só, depois de dizer
quantos são: as obras baixadas ficam, só os lugares somem, e uma
cópia velha do navegador não os traz de volta.

Voltando depois de dias: cada lugar do "Continuar ouvindo" diz
quando você parou ("hoje", "há 7 dias", a data), seis aparecem
primeiro e o botão com o total ("Mostrar todos os 10
lugares", por exemplo) abre a lista inteira. Na
rede do aplicativo instalado, "Chegaram por último" ordena cada
grupo pelo que este aparelho viu chegar mais recentemente (a
confiança continua na frente), e obra vista há até 14 dias leva o
selo de quando chegou. E as duas buscas se falam: um nome buscado
na prateleira que existe na rede ganha uma linha contando quantas
obras são, com um toque para vê-las já filtradas lá; se a busca da
rede não acha nada e a prateleira tem esse nome, ela aponta de
volta.

Para mostrar a alguém um momento exato, aperte "Copiar link" no
tocador com uma música da prateleira carregada: o endereço copiado
termina em `#faixa=<música>&t=<segundos>` e quem abrir encontra
aquela música pronta no tocador, pausada naquele segundo — a pessoa
aperta o play, a página nunca toca sozinha. O link inteiro está no
próprio endereço, então nenhum servidor participa e nada sobre você
é enviado. Duas bordas honestas: no aplicativo instalado o endereço
é só do seu aparelho, então o tocador avisa para copiar o link pelo
site do VOX quando ele for para outra pessoa; e uma obra da rede não
tem botão de copiar, porque o endereço local dela seria um link
morto para qualquer outra pessoa. Abrir um link não apaga o seu
lugar salvo naquela música, a menos que você toque ou arraste a
posição de verdade; um momento depois do fim deixa a música no
começo e diz isso; e um link para uma música que não está nesta
prateleira também diz.

No aplicativo instalado, a música brasileira abre a prateleira,
"Tocar a prateleira" começa com um toque, e a seção do próprio
aplicativo mostra a sua versão e o site oficial (prateleira
completa e atualizações) em vez de oferecer um download que você
já tem. Nessa seção também fica o "Sair do VOX": fechar a janela
só esconde o VOX, que continua rodando quietinho; sair fecha de
verdade, e o ícone do VOX abre de novo. Obra que você remove fica
removida — a sincronização seguinte nunca traz de volta — e num
celular estreito os controles secundários do tocador (velocidade,
temporizador, copiar link) ficam atrás de "Mais".

## 4. Adicione uma gravação sua

Você pode transformar um arquivo de áudio que você tem o direito de
compartilhar — a sua própria voz, uma aula que você gravou, uma
gravação de domínio público ou de licença aberta — numa obra do VOX:

```sh
python3 -m cypheraudio ingest minha-gravacao.wav --title "Minha aula" \
    --author "Seu nome" --license CC0 --out node-data
```

**Uma pasta, uma "obra atual" — leia isto antes de reutilizar o
`node-data`.** Dentro da pasta de um nó, o `manifest.json` é só um
ponteiro para a obra *atual*: cada `demo`, `ingest`, `bundle-import`
ou `fetch` na mesma pasta `--out`/`--root` troca esse ponteiro em
silêncio pela obra mais nova. Nada é apagado — cada obra mantém o seu
próprio manifesto em `manifests/<work-id>.json`, e os blocos dela
continuam no armazenamento — mas os comandos que leem
`node-data/manifest.json` (como `verify`, `bundle-export` e
`export-audio`) passam a agir sobre a obra mais nova, não sobre a
demonstração. Arquivos antigos de obras anteriores, como as
transcrições da demonstração em `node-data/transcripts/`, também
continuam no lugar, então uma busca de transcrição ali pode continuar
achando a demonstração antiga mesmo depois de você ingerir outra
coisa. Para não se confundir, use uma pasta separada por obra (por
exemplo `--out node-data-minha-aula`), ou conte com a troca do
ponteiro e aponte os comandos para `manifests/<work-id>.json` nas
obras mais antigas.

Troque `minha-gravacao.wav` pelo nome e pelo lugar do seu arquivo. O
VOX lê o áudio, guarda como um capítulo de blocos pequenos verificáveis, e
cria um manifesto que identifica a obra pelo hash dela. O comando
mostra a identidade da obra; quem receber o áudio depois pode conferir,
a partir dessa identidade, que os bytes são exatamente os que você
ingeriu.

**Com transcrição, se você tiver uma.** Acrescente `--transcript
minha-aula.vtt` (ou `minha-aula.srt`) ao mesmo comando (no aplicativo
instalado, o formulário de colocar áudio tem um campo de transcrição
opcional). WebVTT e SRT são bem-vindos — UTF-8 ou Windows-1252 (o que
os programas de legenda no Windows costumam salvar; ele é
normalizado para UTF-8 antes do hash, então as mesmas palavras são
a mesma obra dos dois jeitos), cada fala com os seus
tempos e o fim nunca antes do começo, no máximo 4 MB de texto para o
capítulo. De um .vtt em UTF-8 ficam os bytes exatos, a menos que um arquivo
longo se divida em partes, quando as palavras são cortadas com
elas (veja abaixo). Um .srt, o arquivo que
você geralmente tem de verdade, é convertido para WebVTT ao criar a
obra: índices errados ou ausentes, tags de formatação e posicionamento
são descartados, tempos nunca são adivinhados, e um tempo ao contrário
ou malformado, um texto comum ou texto danificado ou binário (salve
em UTF-8 antes) é recusado com palavras claras, antes de qualquer
coisa ser guardada, então um arquivo ruim nunca deixa uma obra pela
metade. Um bom nasce com a obra: o hash do WebVTT guardado entra no
manifesto e esses bytes replicam junto com o áudio, então quem baixar
a obra pode buscar no texto e pular para a fala, com a mesma prova de
hash do áudio. Dois limites honestos: a transcrição só entra na criação
— uma obra existente nunca muda de identidade, então dar transcrição a
ela é ingerir o áudio de novo com o texto, uma obra nova ao lado da
antiga — e o hash prova a transcrição guardada (de um .srt, a
convertida), nunca que o texto combina com o áudio. Só você sabe
disso.

**Compartilhe só o que você tem o direito de compartilhar.** Uma
gravação pode ser protegida por direitos autorais mesmo quando as
palavras lidas são de domínio público. Na dúvida, pergunte a quem fez a
gravação, ou grave a sua própria leitura.

## 5. Compartilhe uma obra entre computadores (pacotes)

A verdade primeiro, porque este manual já prometeu demais: hoje o
celular não faz nem abre pacote nenhum. Pacote só nasce e entra no
aplicativo instalado no computador (ou na linha de comando). Se você
receber um arquivo .zip do VOX por mensagem no celular, guarde o
arquivo e abra no VOX do computador, em "Importar um pacote" — não
descompacte. No celular, esta página toca a prateleira e baixa faixas;
uma porta de arquivo no navegador ainda não existe, e nada aqui promete
quando ela vem.

Um pacote (bundle) é um arquivo único contendo uma obra, feito para
viajar sem servidor — por cabo, cartão de memória, rede local ou
qualquer jeito de mover um arquivo para outro aparelho.

**No aplicativo instalado, sem comandos.** Uma obra que está inteira no
seu aparelho tem “Pacote para outro aparelho” no card, com o tamanho
dito antes do toque; o arquivo verificado baixa nesse aparelho, pronto
para você levar como quiser. No outro aparelho, “Importar um pacote de
outro aparelho” (na seção da rede VOX, que está lá com a rede ligada ou
desligada) recebe o arquivo — primeiro como prévia, sem guardar nem remover nada: a obra, o tamanho real (um zip pequeno pode virar centenas de MB, e é esse número que aparece), capítulos, transcrição, se você já tem a obra, e exatamente quais obras não fixadas sairiam para caber, ou que não cabe. Você toca “Importar” ou “Cancelar”; se a prateleira mudar entre a prévia e o toque, o VOX recusa e pede uma prévia nova, nunca remove mais do que foi dito. Ao importar, cada bloco do áudio, a transcrição e o
manifesto são conferidos antes de guardar qualquer coisa, então pacote
danificado ou adulterado não entra, obra que você já tem completa é
dita como já sua em vez de duplicada, cópia parcial é completada, e
transcrição que o pacote não trouxe é contada em voz alta. A espera é dita com honestidade: a barra
mostra só a porcentagem real do arquivo enviado ao VOX neste aparelho;
depois, conferindo e guardando não ganha número inventado, porque o
aplicativo não expõe essa fase. “Cancelar importação” durante o envio
descarta o pacote interrompido (salvo se ele já tinha chegado inteiro
no instante do toque); durante a conferência, só para de esperar — a
obra ainda pode entrar, e a lista se atualiza sozinha. A obra
aparece pronta para ouvir, em “De pacotes que você importou” (ou no
grupo onde um catálogo já a tinha), e um
botão “Ouvir agora” ao lado da palavra de sucesso toca a obra na hora
se você tocar nele — nada começa sem você pedir, duplicada que você
já tinha é oferecida do mesmo jeito, e se a obra sair do aparelho o
botão vai junto e a linha diz isso. Nenhuma
direção liga a rede nem anuncia nada, e o arquivo não leva o nome da
sua prateleira nem a sua chave. Um pacote leva uma obra, até cerca de
512 MB; obra maior nem ganha botão de pacote — o card diz os dois
tamanhos antes de qualquer toque, que ela continua ouvível aqui, e os
caminhos reais que restam: outro aparelho pode tentar baixá-la pela rede
do VOX, com os dois conectados, ou você pode colocar uma cópia menor, ou
o áudio em obras separadas menores. O VOX não fatia um pacote por você, e
não promete fatiar.
Obra inteira sem a transcrição opcional também faz pacote: o áudio vai
verificado e a falta é contada na tela, então a obra pode seguir de mão
em mão. Quando o manifesto provado por hash está no aparelho, é ele —
não a entrada de catálogo, que pode errar ou mentir — que diz título,
autor, licença, capítulos e tamanho no card, no tocador e no orçamento
do download automático.
O site público não tem backend, então essa porta só existe no
aplicativo instalado.

A mesma viagem por linha de comando, para uma pasta de nó:

Exporte uma obra como pacote:

```sh
python3 -m cypheraudio bundle-export node-data/manifest.json \
    --root node-data --out my-work.bundle.zip
```

Copie `my-work.bundle.zip` para o outro aparelho do jeito que você
preferir. Naquele aparelho, dentro da pasta do VOX dele:

```sh
python3 -m cypheraudio bundle-import my-work.bundle.zip --root node-data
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
    --root node-data --out-dir work-audio
```

Isso cria a pasta `work-audio` com um arquivo por capítulo (e a
transcrição `.vtt` de cada um, quando houver), conferindo cada byte
contra o hash antes de escrever. Abra o tocador (`web/index.html`),
use “Escolher áudio”, selecione um arquivo de `work-audio` e dê play.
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

### Busque uma obra de outro nó

No aparelho que vai receber, dentro da pasta do VOX dele, busque uma
obra de um nó que esteja servindo ela. Você precisa do endereço do nó
e da identidade da obra (`<work-id>`, o hash que o comando de ingestão
mostrou):

```sh
python3 -m cypheraudio fetch http://<node-address>:8765 <work-id> --root node-data
```

O `fetch` baixa o manifesto da obra, os blocos de áudio e as
transcrições dela, conferindo cada pedaço contra o hash antes de
aceitar; bytes errados ou alterados são recusados, não tocados. A
obra buscada vira a obra atual do `node-data` (o ponteiro
`manifest.json` explicado no passo 4). Depois verifique a obra e
transforme ela em arquivos de áudio tocáveis:

```sh
python3 -m cypheraudio verify node-data/manifest.json --root node-data
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

Depois de uma busca com sucesso, o nó de origem pode sair do ar: tudo
o que você precisa já está no seu aparelho, verificado por hash, e
ouvir não precisa de conexão.

Rodar um nó significa que outros aparelhos se conectam ao seu. Rode um
só numa rede onde isso é aceitável para você, e lembre que um nó revela
que o seu aparelho guarda as obras que ele serve. Se isso for uma
preocupação, não sirva; ouvir e compartilhar por pacotes funciona bem
sem isso. Veja [`security.md`](security.md) e
[`threat-model.md`](threat-model.md) para os detalhes honestos.

## 7. Ache um momento numa transcrição

Onde uma obra tem transcrição (um arquivo de texto WebVTT ou SRT com
tempos), você pode pesquisar as palavras e pular para aquele minuto.
Se você criou a demonstração no passo 3, a transcrição em português
dela já está no disco, e esta busca realmente encontra resultado nela
(atenção: se depois você ingeriu outra obra no mesmo `node-data`, o
arquivo de transcrição da demonstração continua lá, como o passo 4
explica — esta busca é na demonstração, não na sua obra nova):

```sh
python3 -m cypheraudio transcript-search node-data/transcripts/chapter-01.vtt "conhecimento"
```

Para a sua própria obra, pesquise no arquivo de transcrição dela, com
uma palavra que realmente é falada nela.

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
## 9. Planeje uma sincronização seletiva antes de baixar qualquer coisa

Um catálogo pode ter muito mais do que um celular barato consegue
guardar. Antes de baixar qualquer coisa, você pode perguntar quais
obras uma política sua replicaria — por idioma, por maior obra
individual e por um orçamento total de armazenamento:

```sh
python3 -m cypheraudio sync-plan catalog.json --language pt-BR --max-total-bytes 500000000
```

O comando não baixa nada. Ele mostra as obras que ele pegaria, cada
obra pulada com o motivo dela (outro idioma, acima do limite por
obra, acima do orçamento total) e uma linha `plan sha256:`: duas
pessoas com o mesmo catálogo e a mesma política recebem o mesmo
hash, então os planos podem ser comparados com exatidão. Um catálogo
cuja assinatura não confere é recusado, igual ao `catalog-search`;
um catálogo sem assinatura é rotulado como sem assinatura. O
`--order` escolhe `smallest_first` (o padrão), `fewest_chapters` ou
`work_id`.

## A rede no aplicativo instalado (opt-in)

Abra o VOX e use **"Rede e pacotes"** no topo, ou encontre
**"Rede VOX"** abaixo da prateleira. A rede fica desligada até você
apertar **"Conectar à rede"**; a linha acima do botão diz o essencial
e o texto logo abaixo explica o que conectar significa (sua prateleira e seu IP
ficam visíveis para pares, o catálogo sincroniza sozinho, seu áudio
é servido dentro de limites, sem conta). Conectado, os áudios
colocados por outras pessoas aparecem em "Novos na rede" — aperte
**Ouvir** ou **Baixar**; cada bloco é verificado por hash. Coloque
um áudio seu na prateleira com "Colocar um áudio na minha
prateleira". Siga um curador para receber as próximas obras dele
automaticamente; bloqueie curadores ou obras que você não quer. Se a
descoberta automática não alcançar alguém (roteador ou NAT de
operadora), adicione o endereço do par ou um ponto de encontro
compartilhado manualmente, na mesma seção. "Nome da minha
prateleira", também ali, deixa você dar um nome à prateleira em vez
de mostrar um código de chave: opcional, visto pelos pares no seu
catálogo assinado com a rede ligada, e só um rótulo — qualquer
pessoa pode escolher as mesmas palavras, a chave continua sendo a
identidade, e deixar vazio volta ao nome automático. Desenho
completo e limites honestos: [`network.pt-BR.md`](network.pt-BR.md).

Se você fechar o aplicativo no meio de um download, os blocos que
já chegaram ficam neste aparelho — e o seu pedido também. As obras
em que você tocou baixar são lembradas: uma baixa de cada vez, na
ordem em que você tocou, as outras mostram o lugar na fila, e uma
conexão que cai é tentada de novo sozinha depois de uma espera que
cresce (trinta segundos até seis horas), sempre retomando de onde
parou. Reabrir o aplicativo mostra a mesma fila. Com a rede
desligada nada disca: o pedido espera, e ligar a rede é o que
começa. Você pode pausar um pedido e continuar depois, cancelar de
vez, ou remover os blocos que já estão aqui para liberar espaço —
ele pergunta antes, nomeando os blocos, e blocos que outra obra usa
ficam. Se uma obra não couber mais, ela para e diz, sem despejar
nada novo sozinha; tocar de novo, depois de liberar espaço, é o
caminho. Blocos deixados por versões antigas, sem pedido lembrado,
nunca começam sozinhos: o card diz quantos você tem e oferece
"Continuar o download".

Nenhum pedido seu fica invisível. Se a obra que você pediu sair dos
catálogos que este aparelho conhece — uma edição nova do catálogo sem
ela, um curador que você bloqueou depois — o pedido aparece em
"Pedidos seus esperando", com o nome que a obra tinha quando você
pediu, o motivo dito em palavras simples, e os mesmos botões de
pausar, continuar e cancelar. Um pedido antigo sem nome guardado
também aparece, dizendo isso. Esperar não é promessa de chegada:
depende de alguém que guarda a obra estar na rede. O nome guardado
fica só neste aparelho; nunca sai em catálogo, pacote ou anúncio.

Mantenha a data e a hora do aparelho certas — no automático, se
você puder. Os anúncios são assinados e vivem pouco, então um
relógio errado por mais de uma hora, mais ou menos, recusa os outros
aparelhos e a rede pode parecer vazia. Quando vários aparelhos
assinados, por mais de um canal, são recusados só pela hora, o card
da rede diz que o seu relógio parece atrasado ou adiantado e o que
conferir; nada é aceito fora do prazo por causa desse aviso, e um
aparelho sozinho nunca o dispara. Com um canal só alcançável o
aviso pode nunca aparecer, então uma rede vazia ainda vale uma
olhada sua no relógio.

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
- **Sem revisão independente ainda.** O VOX v1.0 ainda não teve uma
  revisão externa independente de segurança. Não dependa dele onde
  uma falha colocaria você em perigo.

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
para criar os arquivos tocáveis em `work-audio` e selecione um deles
em “Escolher áudio”.

**A prateleira de música abre vazia ou com erro** — Você provavelmente
abriu `site/index.html` com dois cliques, e o navegador bloqueou a
lista de faixas. Sirva a pasta para a sua própria máquina como no
passo 3 (“A prateleira de música”) e abra `http://127.0.0.1:8000/`.

**A reprodução para ou um capítulo não começa** — O capítulo pode não
ter terminado de baixar; o VOX toca o que está presente e continua
buscando o resto quando há rede. Num link fraco, dê tempo, ou pegue a
obra como pacote de alguém por perto (passo 5). Rode o `verify`
(passo 8) para conferir se o áudio guardado está completo. Se o
tocador disser que este navegador não toca um formato nomeado (Ogg
Opus, por exemplo), o arquivo está inteiro e o limite é o navegador:
o VOX mediu o capítulo que está aqui, nunca aceitou a palavra do
manifesto nem de um par, e o botão de baixar no tocador entrega o
arquivo daquele capítulo para outro tocador — ou use outro navegador.
Capítulo em outro formato toca normalmente, e o seu lugar salvo fica
intocado.

**A importação recusa um pacote** — Algum bloco não bateu com o hash
dele: o arquivo foi danificado ou alterado no transporte. Pegue uma
cópia nova do pacote e importe de novo. Não tente forçar; a recusa é a
proteção funcionando.

**A ingestão rejeita meu arquivo** — O VOX lê áudio WAV, MP3, Ogg, FLAC, AAC,
M4A e WebM (Opus ou Vorbis, incluindo o arquivo de um gravador de
navegador, sem duração declarada), julgado pelo conteúdo, nunca pelo
nome. Um WebM só com vídeo, e Matroska (`.mka`/`.mkv`, que nenhum
tocador de navegador promete abrir), são recusados em vez de
guardados como obras que talvez nunca toquem. Um WebM com áudio
de verdade junto do vídeo — uma palestra gravada, por exemplo —
é aceito, como no M4A, e toca; saiba que o arquivo inteiro,
com o vídeo dentro, é o que ocupa o seu disco e o teto da
prateleira, então só o áudio viaja mais longe. Se a sua gravação está
em outro formato, converta para um desses antes.
Se o erro menciona direitos ou proveniência, é um lembrete para
compartilhar só o que você tem o direito de compartilhar (passo 4).

**Meu áudio longo entrou inteiro, não em partes** — A divisão é
oferecida, já marcada, para um arquivo que você mesmo coloca com
mais de 25 minutos — quem decide é a duração, então uma hora de
fala bem comprimida conta por mais leve que seja, até um piso de
2 MiB abaixo do qual o arquivo inteiro chega quase tão rápido
quanto uma primeira parte — e é MP3, AAC-ADTS, WAV ou Ogg
Vorbis/Opus, cortado sem
recodificar em partes de uns 10 minutos, cada uma tocável sozinha.
FLAC (inclusive dentro de Ogg), M4A e WebM ainda não dá para
dividir aqui; arquivo curto ou leve demais, ou que não dá para
cortar com segurança — um Ogg de fluxos encadeados ou misturados,
truncado, ou com relógio que mente — também entra inteiro, e o
formulário diz qual foi o caso. As partes de Ogg não levam tags nem
capa embutidas (a obra já diz título e autor, e um comentário do
tamanho de uma capa em cada parte pesaria num link fraco). A transcrição colocada
junto é cortada com as partes e reajustada ao relógio real de cada
uma: uma fala que cruza o corte fica nas duas partes, cortada ali,
parte sem palavras não declara transcrição, e palavras além do fim
do áudio ficam na última parte. Palavras, quem fala e tempos
sobrevivem ao corte; comentários, ajustes de legenda e formatação
não — desmarque a divisão para guardar o .vtt escolhido byte a
byte.
Desmarcar guarda o arquivo único original, byte a byte; dividido,
a obra guarda as partes, e nenhuma emenda é gapless — uma
fração de segundo pode borrar onde a parte começa (o Opus é exato
na duração; o Vorbis perde uns vinte milissegundos por emenda). Nada aqui precisa
de servidor, e ainda não existe rede viva de voluntários: as partes
ajudam quem baixa de um detentor de fato alcançável, limites de NAT
incluídos.

**Tudo funcionou, mas devagar** — Áudio é mais pesado que texto, e
aparelhos baratos e links fracos são exatamente para o que o VOX é
desenhado, então a lentidão deve ser suportável, não ausente: os
capítulos chegam um de cada vez, os downloads retomam em vez de
recomeçar, e a reprodução começa pelo que já está presente.

Se nada disso ajudar, anote o comando exato que você digitou e a
mensagem exata que viu, e relate os dois ao projeto. Um relato preciso
é o caminho mais rápido para uma correção — e, para um erro do manual,
para um manual melhor.
