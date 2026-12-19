# CypherAudio — VOX

**Conhecimento que ninguém pode calar.**
**Knowledge no one can silence.**

**O VOX é uma biblioteca de áudio que ninguém pode calar**:
audiolivros em domínio público e conhecimento falado replicados de
pessoa para pessoa, verificados por hash capítulo a capítulo,
tocáveis totalmente offline, sem conta e sem telemetria. Se uma cópia
some, as outras continuam falando.

**[▶ Ouvir agora / Baixar — site do projeto](https://scorpioncodebr.github.io/cypheraudio/)**
· [Instalador para Windows](https://scorpioncodebr.github.io/cypheraudio/#baixar)
· [Manual em português](docs/manual.pt-BR.md) · [Manual](docs/manual.md)
· [Como ajudar](#como-ajudar)

![Lista de faixas do VOX](docs/vox-track-list.png)

*Captura do aplicativo atual; a interface está sendo redesenhada e
pode mudar.*

**A rede, em linguagem simples:** o VOX funciona offline sozinho. Se
você escolher ligar "Conectar à rede" (desligado por padrão, nunca
ligado por uma atualização), a sua cópia começa a conversar com as
cópias de outras pessoas: os catálogos se espalham de pessoa para
pessoa, e uma obra que outra pessoa adicionou pode aparecer na sua
biblioteca e baixar — verificada pedaço a pedaço — de quem estiver
online com ela, mesmo depois que quem adicionou desligar. Ninguém é
dono da rede e não há servidor central para derrubar. Limites
honestos: uma rede viva de voluntários ainda não existe — o mecanismo
está construído e testado, mas hoje pode não haver mais ninguém
online; e algumas conexões domésticas (NAT) podem dificultar alcançar
um nó diretamente, e é para isso que existem pontos de encontro
substituíveis. Veja [`docs/network.pt-BR.md`](docs/network.pt-BR.md).

VOX é curto de propósito. *Vox* é "voz" em latim, e é o tipo de apelido
que as pessoas realmente falam em voz alta — três letras, uma sílaba,
nenhuma explicação necessária depois que você ouve uma vez. O VOX é o
projeto irmão da CypherLibrary, cujo apelido é LIV: **a LIV guarda os
livros, o VOX fala os livros.** A LIV protege o conhecimento escrito
para que ele não seja apagado; o VOX carrega o conhecimento falado para
que ele não seja calado — aulas, leituras, cursos e explicações que você
pode ouvir enquanto suas mãos e seus olhos estão ocupados com o resto
da vida.

> **Estado: denominador da v1.0 completo; endurecimento pós-1.0 em
> andamento.** As 20 fatias do denominador estão construídas,
> incluindo passe adversarial, aceitação de uso humano, clientes
> rigorosos ocultos e empacotamento de lançamento. Depois, uma
> verificação independente pós-aceitação achou falhas, e as
> correções estão em andamento — trate isto como software de
> denominador completo ainda sendo endurecido, não como software sem
> falhas. O denominador está listado abaixo e em
> [`docs/spec-v1.md`](docs/spec-v1.md). Não é um sistema auditado ou
> amplamente adotado: rede viva de voluntários e revisão externa
> independente são limites honestos pós-1.0.

## Por que o VOX existe

O acesso ao conhecimento não é igual. Onde a conexão é cara, o celular
é barato e tem pouco armazenamento, e ler texto longo numa tela pequena
é uma barreira, o áudio costuma ser o caminho que realmente funciona:
você aprende cozinhando, limpando, no transporte ou trabalhando. O VOX é
desenhado para essa realidade primeiro:

- **Celular barato primeiro.** Arquivos pequenos, orçamentos baixos de
  memória e armazenamento, telas simples. Alcance acima de recursos.
- **Offline de verdade.** As obras tocam sem nenhuma conexão; a
  sincronização acontece quando há rede, nunca como condição de uso.
- **Sem conta obrigatória.** Sem cadastro, sem telemetria, nada para
  registrar antes de você poder ouvir.
- **Pedaços pequenos e retomáveis.** O áudio se replica **por
  capítulo**, em blocos pequenos e verificáveis, para que um link fraco
  ou um download interrompido nunca signifique começar do zero.
- **Áudio em português é caminho de primeira classe**, não um remendo:
  ouvir na sua própria língua, enquanto faz outra coisa, é um caminho
  principal.
- **De computador para computador.** As obras podem passar de aparelho
  para aparelho em pacotes (bundles), sem depender de um servidor estar
  no ar — ou permitido. O celular ainda não faz nem abre pacote: um
  .zip que chega nele abre no VOX instalado no computador.

## Como funciona

- **Obras identificadas por hash.** Cada obra e cada capítulo é
  identificado por um hash SHA-256 do seu conteúdo (um manifesto em
  JSON canônico), não por onde ele está hospedado. Se os bytes mudam, a
  identidade muda, e você percebe.
- **Blocos verificáveis.** O áudio do capítulo é dividido em blocos
  pequenos (256 KiB por padrão), cada um com seu próprio hash e provas
  de Merkle, para que qualquer pedaço recebido de qualquer pessoa possa
  ser conferido antes de ser confiado.
- **Catálogos de curadores assinados.** Curadores publicam catálogos e
  coleções assinados com chaves Ed25519. Uma assinatura prova que o
  catálogo veio de quem detém aquela chave e não foi alterado — ela não
  prova que o conteúdo é verdadeiro, legal ou seguro; escolher em quais
  curadores confiar é decisão sua. Veja
  [`docs/security.md`](docs/security.md).
- **Nós voluntários.** Qualquer pessoa pode rodar um nó que serve
  manifestos e blocos. A busca é conferida por hash, então um nó não
  consegue trocar o áudio silenciosamente: bytes errados falham na
  verificação.
- **Malha com opt-in (aplicativo instalado).** "Conectar à rede" —
  desligado por padrão, nunca ligado por uma atualização — torna sua
  prateleira visível para outros nós e sincroniza catálogos
  automaticamente numa malha de propagação: a cada 5 minutos seu nó
  sincroniza com vários pares em rodízio e re-serve os catálogos de
  terceiros que aprende, então uma obra colocada por outra pessoa
  aparece no seu catálogo (e baixa, verificada por hash, de quem
  estiver online segurando os blocos) mesmo depois que ela desliga.
  A descoberta não tem dono: broadcast na rede de casa, bootstrap da
  rede distribuída pública, pontos de encontro substituíveis que
  qualquer pessoa pode rodar e reserva manual de par/diretório. Veja
  [`docs/network.pt-BR.md`](docs/network.pt-BR.md).
- **Pacotes, de computador para computador.** No aplicativo instalado, cada
  obra que está inteira no aparelho tem “Pacote para outro aparelho” no
  card, e “Importar um pacote” recebe um — por cabo, pen drive,
  mensagem ou qualquer transferência de arquivo. Escolher um arquivo só mostra uma prévia — obra, tamanho real, e quais obras não fixadas sairiam para caber — e você decide; uma prateleira que mudou recusa em vez de remover mais do que foi dito. Tudo é provado antes
  de guardar um byte (hashes, manifesto, transcrições, áudio de
  verdade, o teto de disco), duplicada é dita como duplicada, cópia
  parcial é completada, e nenhuma direção liga a rede nem anuncia
  nada; o arquivo não leva seu nome nem a sua chave. Um pacote, uma
  obra, até cerca de 512 MB — o teto do próprio formato, dito na
  interface; obra acima dele não ganha botão que só recusaria, o card
  diz os dois tamanhos e os caminhos reais que restam (a rede do VOX,
  uma cópia menor, ou obras separadas menores). Uma importação verificada oferece "Ouvir agora" ao
  lado da palavra de sucesso — o toque é seu, nada começa sem você
  pedir, duplicada também é oferecida, e obra retirada do aparelho
  leva o botão junto. A linha de comando faz o mesmo.
- **Detalhes antes de baixar.** Uma obra da rede que você ainda não
  tem ganha um botão "Detalhes": um toque busca só o manifesto dela —
  kilobytes, provado pelo código da própria obra, sem áudio — e o
  card mostra a descrição, os títulos dos capítulos, os tamanhos que
  o download vai cobrar de verdade, a transcrição declarada em X de
  N capítulos e a duração *declarada na própria obra* (uma
  aproximação que quem a criou congelou no código dela, recusada
  quando a física diz que ela não confere com o tamanho; a duração
  medida substitui essa quando o áudio chega). O toque tem orçamento
  (no máximo oito detentores, trinta segundos), nada é buscado sem
  ele (o toque mostra seu IP e a obra pedida aos detentores
  tentados, a mesma exposição de um download), prateleira cheia nunca apaga áudio para guardar detalhes, e
  precisa de alguém online guardando a obra — a mesma condição do
  download. O formato do catálogo não mudou, então instalações
  velhas continuam vendo todos os curadores.
- **Tocar enquanto baixa.** No aplicativo instalado, uma obra da rede
  começa a tocar assim que um capítulo inteiro está aqui, verificado
  por hash e áudio de verdade, enquanto o resto continua baixando; o
  card diz quais capítulos você já pode ouvir, e um capítulo ainda a
  caminho nunca toca pela metade. A espera nunca sequestra o
  tocador, porém: se você pôs outra coisa, pausou de propósito ou
  pediu outra obra no meio-tempo, o card avisa que o capítulo chegou
  e um toque ouve. Uma obra de capítulo único, por
  isso, espera esse capítulo — blocos verificados sozinhos não fazem
  uma duração nem um avanço honestos. Os downloads vão na ordem dos
  capítulos e retomam de onde pararam. Desde a 1.6.20, a
  transcrição de cada capítulo é buscada e verificada por hash no
  momento em que o áudio daquele capítulo fecha, para o capítulo
  que você já pode ouvir já ser pesquisável; palavras que ninguém
  serve ainda, ou que não cabem ao lado do áudio, são pedidas de
  novo no fechamento do download, nunca prometidas antes de
  provadas. Desde a 1.6.17, um arquivo
  único longo que você mesmo coloca (mais de 25 minutos; quem
  decide é a duração, até um piso de 2 MiB, então uma hora de fala
  em Opus conta) pode nascer em partes, oferecido já marcado no
  formulário: MP3, AAC-ADTS e WAV são cortados na fronteira de
  quadro ou de amostra, e Ogg Vorbis/Opus na fronteira de página,
  com o CRC de cada página conferido antes, tudo sem recodificar,
  em partes de uns 10
  minutos, cada uma tocável sozinha, para a primeira tocar enquanto
  o resto viaja. O preço vem na mesma frase: a obra guarda as
  partes, não o arquivo único original — desmarque para guardar o
  arquivo inteiro, byte a byte; as partes de Ogg não levam tags
  nem capa embutidas. FLAC, M4A e WebM ainda não dá para dividir
  aqui e entram inteiros, dito com clareza; o mesmo para arquivo
  curto ou leve demais para valer, ou que não dá para cortar com
  segurança (um Ogg encadeado, misturado ou truncado, por exemplo). Desde a 1.6.18, a transcrição colocada
  junto é cortada com
  as partes e reajustada ao relógio real de cada uma — uma fala que
  cruza o corte fica nas duas partes, cortada ali, para nenhuma
  parte começar no meio da frase sem as palavras; palavras, quem
  fala e tempos sobrevivem, comentários e formatação não, e
  desmarcar guarda o .vtt escolhido byte a byte. Nenhuma emenda é
  gapless (uma fração de segundo pode borrar onde a parte começa; o
  Opus fica exato na duração, o Vorbis perde uns vinte
  milissegundos por emenda),
  e os cards dizem "partes", nunca capítulos inventados. Ainda não
  existe rede viva de voluntários, e os limites de NAT seguem os
  declarados abaixo.
- **Prateleira da rede encontrável, e erros honestos.** As obras da
  rede têm busca própria, sem depender de acento (título, autor,
  curador), ao lado da busca da prateleira, e cada card diz quantos
  capítulos a obra tem e se uma transcrição provada está aqui; com
  o áudio já aqui, a duração é medida do próprio arquivo — exata
  para WAV, FLAC, Ogg, M4A e um WebM que declara o relógio dele,
  marcada como estimativa onde só dá para medir o bitrate ou o
  último bloco de um gravador, nunca a palavra do manifesto. A
  mesma sonda nomeia o formato provado de cada capítulo que está
  aqui (Ogg Opus não é Ogg Vorbis, MPEG Layer II não é MP3, M4A não
  ganha palavra de codec porque ALAC usa as mesmas caixas), então
  um navegador que não toca aquele formato é nomeado como o limite
  antes que uma fonte morta chame um capítulo inteiro de inválido —
  o capítulo mantém a transcrição e oferece o arquivo para baixar,
  e formato ainda não medido ou desconhecido é tentado como antes.
  Áudio WebM (Opus ou Vorbis) é julgado por uma caminhada EBML
  até blocos de áudio de verdade: arquivo só com vídeo ou mudo
  é recusado, e um WebM com áudio de verdade junto do vídeo é
  aceito e toca — o arquivo inteiro, com o vídeo dentro, é o
  que ocupa o disco e o teto. Quando um áudio não toca, o conselho segue a
  origem dele: a sua própria obra — talvez a única cópia — nunca é
  mandada baixar de novo, uma faixa da prateleira não é tratada como
  obra baixável, e baixar de novo a obra de outra pessoa só é
  oferecido se ainda houver quem a segure. A sua prateleira também
  pode ter um nome escolhido por você, em vez de um código de
  chave — opcional, assinado no seu catálogo para os pares verem, e
  só um rótulo: qualquer pessoa pode escolher as mesmas palavras, a
  chave continua sendo a identidade, e cards que dividem um nome
  dizem de qual chave são.
- **Capítulos, retomada, velocidade, marcadores.** O núcleo do tocador
  acompanha capítulos e marcadores, lembra a sua posição e oferece
  controle de velocidade e marcadores, para ouvir caber na vida real.
  Os dois tocadores também têm temporizador para dormir (5–60 minutos,
  contando só enquanto toca), que pausa sozinho, guarda o seu lugar e,
  desde a 1.6.19, mantém na tela a palavra que diz por que o som
  parou; lugares guardados com o relógio muito no futuro não expulsam
  os reais, e o foco do teclado sobrevive a tirar uma linha ou trocar
  de parte da transcrição.
  No celular, os dois também respondem aos controles da tela de
  bloqueio e do fone (obra e capítulo na tela, tocar/pausar, voltar e
  avançar, próximo e anterior), para o aparelho ficar no bolso
  enquanto as mãos trabalham. A prateleira de música (no site e no
  aplicativo instalado) também lembra onde você parou em cada faixa
  e oferece de volta em "Continuar ouvindo", a mais recente
  primeiro — guardado só naquele aparelho, nunca enviado para lugar
  nenhum, e faixa terminada nunca retoma nos créditos. Desde a
  1.4.0 a mesma memória cobre as obras da rede no aplicativo
  instalado — capítulo e posição dentro dele — e bloquear um
  curador ou uma obra é reversível pela própria tela, nunca uma
  porta de mão única.
- **Links para uma música e um momento.** "Copiar link" no tocador
  da prateleira copia um link que faz quem abrir cair naquela
  música, pausada naquele segundo (`#faixa=<id estável da
  faixa>&t=<segundos>`, tudo no hash do endereço — sem servidor,
  nada enviado para lugar nenhum, e reordenar a prateleira não
  faz um link antigo apontar para a música errada). Um link ainda
  não tocado nunca apaga o lugar salvo de quem recebeu, e um link
  para uma música que não está na prateleira diz isso em vez de
  tocar outra coisa.
- **Versão leve para internet fraca.** Os originais da prateleira
  pública rodam a uma mediana de 109 kbit/s (a pior faixa, 363), o
  que um pré-pago estrangulado ou um 3G fraco simplesmente não
  sustenta, então o site também carrega uma cópia Opus de 40 kbit/s
  de cada faixa que já não era leve assim — 28 de 30, cada uma presa
  por tamanho e SHA-256 no `site/shelf.json`, derivada só dos
  originais conferidos por hash pelo `tools/build_light_shelf.py`
  (só domínio público pleno ou CC0, a mesma regra). A prateleira
  inteira cai de 127,5 MB para 45,8 MB numa conexão fraca e toda
  faixa cabe num link de 50 kbit/s; o original continua sendo a
  versão de qualidade, e o aplicativo instalado, cujo áudio já está
  no aparelho, carrega só originais. A assinatura do curador em
  `data/` continua registrando só os originais — as cópias leves são
  derivações reproduzíveis, nunca apresentadas como assinadas.
- **Remoção fica, sair é de verdade, celular cabe.** Obra que você
  removeu nunca volta na sincronização seguinte, estado local
  corrompido vai para quarentena (e nunca liga a rede sozinho),
  par lento não segura a sincronização de refém, atualização nunca
  reabre a versão velha ainda na memória, "Sair do VOX" no
  aplicativo instalado sai mesmo, e o tocador cabe num celular de
  360px, com a música brasileira primeiro no aplicativo e busca
  que entende "choro" e "orquestra". Desde a 1.6.1, arquivo de
  capítulo no disco nunca é confiado só pelo tamanho: os bytes são
  provados contra o manifesto antes de tocar, bytes corrompidos são
  refeitos a partir de blocos verificados, e arrastar a posição não
  varre mais a prateleira inteira. Desde a 1.6.2, quando uma
  faixa termina a próxima começa do início (o seu toque e o
  "Continuar ouvindo" ainda retomam exatos), os downloads levam
  compositor e título em vez de um código, um erro de áudio aparece
  dentro do tocador, um catálogo aceito aparece inteiro em vez de
  cortado em 500 obras, adicionar o seu áudio respeita o teto de
  disco da prateleira antes de escrever, e uma remoção não fica
  pela metade. Desde a 1.6.3, um anúncio assinado velho não pode
  ser repetido por cima de um mais novo (endereço morto continua
  morto), capítulos aparecem só quando a obra tem capítulos de
  verdade — na prateleira e no tocador offline — e cada formulário
  de rede responde ao lado do botão dele, não a telas de distância.
  Desde a 1.6.4, uma consulta capturada do relay não pode ser
  repetida para roubar a fila de uma prateleira (nonce novo preso ao
  ponto de encontro, status assinado, a primeira resposta vence),
  cada card de rede responde ao lado dos botões dele, e adicionar
  áudio mostra a porcentagem real enviada, depois uma fase
  indeterminada honesta enquanto o aplicativo confere o arquivo.
  Desde a 1.6.10, o teto de disco de 2 GB da prateleira é uma conta
  única compartilhada: downloads, transcrições, manifestos, o áudio
  que você coloca, capítulos refeitos e o temporário do envio
  reservam o espaço antes de escrever, então coisas ao mesmo tempo
  nunca estouram o disco que o teto promete limitar, e um
  cancelamento devolve o espaço.
  O painel diz quanto dele você usa, os dois lados contados
  (blocos mais a cópia que toca); obras que chegam sozinhas de
  curadores que você segue não ficam fixadas, então as mais
  antigas abrem espaço primeiro, e a obra que você está ouvindo
  não sai para abrir espaço com o VOX aberto.
- **Transcrição pesquisável.** Onde existe transcrição (WebVTT ou SRT),
  você pode pesquisar o texto e pular direto para aquele minuto do
  áudio. Desde a 1.6.5 o aplicativo instalado também faz isso, para uma
  obra da rede que nasceu com transcrição e cujo texto verificado está
  no seu aparelho: busca sem se importar com acentos, toque num trecho
  para ouvi-lo. Desde a 1.6.7 um áudio seu também pode nascer com uma: o formulário
  de colocar áudio (e o `ingest --transcript`) aceita um arquivo
  WebVTT (.vtt) ou, desde a 1.6.8, SRT (.srt) opcional, conferido antes de qualquer
  coisa ser guardada. De um .vtt em UTF-8 ficam os bytes exatos (a menos que a obra
  se divida em partes, quando as palavras são cortadas com elas,
  acima); um .srt — o
  arquivo que você geralmente tem de verdade — é convertido para
  WebVTT ao criar a obra (índices, tags de formatação e posicionamento
  descartados, tempos nunca adivinhados), e o hash no manifesto prova
  a transcrição convertida guardada, replicando junto com o áudio.
  UTF-8, ou o Windows-1252 que os programas de legenda no Windows
  costumam salvar, normalizado para UTF-8 antes do hash, então as
  mesmas palavras são a mesma obra dos dois jeitos; texto danificado
  ou binário é recusado com palavras claras, nunca vira mojibake. A transcrição só entra na criação — uma obra existente
  nunca muda de identidade, então colocar o áudio de novo com o texto
  é uma obra nova — e nenhum hash prova que o texto combina com o
  áudio. As faixas da prateleira inicial não têm
  transcrição, então não prometem nenhuma.
- **Download que você pode parar.** Desde a 1.6.6, o card de uma obra
  baixando oferece Cancelar download: para entre os blocos
  verificados, não finge nada completo, guarda o que já foi
  verificado para um novo download continuar, e a sincronização
  automática não desfaz o seu cancelamento na mesma sessão.
  Desde a 1.6.7 colocar um áudio também pode parar, ao lado do progresso: um
  envio interrompido é jogado fora e nunca é adicionado, e se o
  arquivo já tinha sido enviado a página diz isso com clareza, em
  vez de prometer um desfazer que ela não consegue fazer.
- **Tocador web offline.** Uma página de tocador instalável, sem conta
  e com zero requisições externas: abra, escolha uma obra, ouça. Desde
  a 1.6.6, a página e o catálogo do site público também abrem sem
  internet depois da primeira visita — a música nunca é baixada
  escondido, então uma faixa não baixada continua precisando de
  internet ou do aplicativo instalado.

## Começo rápido

Você precisa do Python 3.10 ou mais novo. Não há outras dependências — o
núcleo usa só a biblioteca padrão.

```sh
python3 --version            # 3.10 ou mais novo
python3 -m cypheraudio demo --out node-data  # obra de demonstração sem direitos autorais
```

Depois abra `web/index.html` no seu navegador para tocar áudio no
tocador offline.

Adicione uma gravação sua (só áudio que você tem o direito de
compartilhar):

```sh
python3 -m cypheraudio ingest minha-gravacao.wav --title "Minha aula" \
    --author "Seu nome" --license CC0 --out node-data
```

Rode um nó voluntário para outras pessoas buscarem blocos verificados
de você (o `--host 0.0.0.0` é o que permite a outros aparelhos da sua
rede se conectarem; sem ele, o nó só responde no próprio aparelho):

```sh
python3 -m cypheraudio serve --root node-data --port 8765 --host 0.0.0.0
```

Em outro aparelho, busque uma obra desse nó — manifesto, blocos e
transcrições, tudo verificado por hash — e depois verifique e exporte
o áudio tocável; depois da busca, o nó de origem pode sair do ar:

```sh
python3 -m cypheraudio fetch http://<node-address>:8765 <work-id> --root node-data
python3 -m cypheraudio verify node-data/manifest.json --root node-data
python3 -m cypheraudio export-audio node-data/manifest.json \
    --root node-data --out-dir work-audio
```

Outros comandos cuidam de verificar obras, exportar e importar pacotes
e pesquisar transcrições; rode `python3 -m cypheraudio --help` para a
lista atual. Um guia passo a passo para leitores não técnicos está em
[`docs/manual.pt-BR.md`](docs/manual.pt-BR.md) (inglês:
[`docs/manual.md`](docs/manual.md)).

## Instalar sem terminal

**Windows:** baixe o instalador no site do projeto
(`CypherAudio-Setup-<versão>.exe`, com a impressão digital ao lado
do botão) e siga o assistente passo a passo em português — sem
precisar ser administrador e sem instalar Python. Ele deixa o
ícone "VOX — Áudio" na área de trabalho; um clique abre o VOX na
janela própria dele (nunca como aba do navegador), com uma
prateleira inicial de 8 faixas livres já pronta, tocando sem
internet e sem nenhum passo seu. **Linux/macOS:** baixe o zip de lançamento,
descompacte e clique duas vezes em `packaging/VOX-Linux-mac.sh`:
o VOX sobe só no seu computador e abre no navegador.
Sem Python nenhum, abra `packaging/VOX.html` — o tocador offline
completo em um arquivo único. Códigos de verificação, geração
reprodutível e limites honestos: [`docs/release.pt-BR.md`](docs/release.pt-BR.md).

## O denominador da v1.0

A v1.0 significa software completo, construível e testável sem adoção —
20 fatias, 5% cada, definidas em [`docs/spec-v1.md`](docs/spec-v1.md).
Estado honesto atual: as 20 fatias estão prontas (100% do
denominador), conferidas pela suíte de testes, pelo passe
adversarial, pela aceitação de uso humano (instalar do zero, segundo
nó, origem desligada), pelos clientes rigorosos ocultos nas três
personas e pelo empacotamento reprodutível. Uma verificação
independente pós-aceitação achou falhas depois de a v1.0 ser
declarada; corrigi-las é o endurecimento pós-1.0 em andamento, e
nenhuma afirmação além dessa evidência é feita aqui. Dias ruins e orçamentos de
acesso estão documentados em
[`docs/bad-days-and-access.md`](docs/bad-days-and-access.md).

| # | Fatia | Estado |
|---|-------|--------|
| 1 | Obras e capítulos identificados por hash (manifesto, JSON canônico, validação) | pronto |
| 2 | Blocos verificáveis (divisão, hashes, provas de Merkle, armazenamento de blocos) | pronto |
| 3 | Assinatura (Ed25519, biblioteca padrão pura, vetores RFC 8032) | pronto |
| 4 | Catálogo assinado e coleções de curadores | pronto |
| 5 | Protocolo de nó voluntário (servir/buscar, conferido por hash) | pronto |
| 6 | Sondagem de áudio (duração, taxa e canais de WAV/MP3/Ogg; planejamento de bitrate) | pronto |
| 7 | Agendador de tocar-enquanto-baixa e downloads retomáveis | pronto |
| 8 | Núcleo do tocador (capítulos/marcadores, retomada de posição, velocidade, marcadores pessoais) | pronto |
| 9 | Transcrição pesquisável com pulo para o minuto (WebVTT/SRT) | pronto |
| 10 | Pacotes de aparelho para aparelho (exportar/importar, totalmente verificados por hash) | pronto |
| 11 | Linha de comando (demo, ingest, serve, fetch, verify, bundle, busca em transcrição) | pronto |
| 12 | Tocador web offline instalável (sem conta, sem requisições externas) | pronto |
| 13 | Catálogo inicial de bens comuns com proveniência (nada com direitos autorais embutido) | pronto |
| 14 | Manuais (inglês e português) e pacote de revisão de segurança | pronto |
| 15 | Suíte de dias ruins (corrupção, nó offline, downloads parciais, pressão de armazenamento, desvio de relógio — emulado, rotulado como emulação) | pronto |
| 16 | Orçamentos de acessibilidade e aparelhos fracos verificados por testes | pronto |
| 17 | Passe adversarial e correções | pronto |
| 18 | Aceitação final de uso humano (instalar do zero só pelo manual, segundo nó, origem desligada, obra acessível e verificável por hash, estética visível) | pronto |
| 19 | Clientes rigorosos ocultos (três personas) e correções | pronto |
| 20 | Empacotamento de lançamento, site e verificação final | pronto |

## Limites honestos

- **Uma rede viva de voluntários é um fato social, não uma afirmação
  do software.** Desde a 1.1.0 o aplicativo instalado traz a malha
  com opt-in (anunciar, descobrir, sincronizar catálogos por
  propagação, baixar verificado, servir com tetos); se muitas
  pessoas vão ligá-la é adoção, e o catálogo pode convergir enquanto
  o áudio de uma obra ainda espera um detentor voltar. NAT de
  operadora pode tornar um nó não-discável sem um retransmissor de
  ponto de encontro; nenhum ponto de encontro vem configurado por
  padrão e nenhum é nosso. Veja
  [`docs/network.pt-BR.md`](docs/network.pt-BR.md).
- **A revisão externa independente é pós-1.0.** Até lá, trate a
  criptografia e o protocolo como não revisados por especialistas de
  fora. O pacote de revisão de segurança em
  [`docs/security.md`](docs/security.md) e o modelo de ameaças em
  [`docs/threat-model.md`](docs/threat-model.md) existem para tornar
  essa revisão possível — e para dizer com clareza o que não é
  protegido.
- **Áudio é mais pesado que texto.** É por isso que a replicação é por
  capítulo e os blocos são pequenos; mesmo assim, guardar e mover áudio
  custa mais que guardar e mover livros, e os orçamentos de celular
  barato moldam cada decisão de desenho aqui.
- **Direitos autorais de gravação exigem cuidado.** Uma gravação pode
  ser protegida mesmo quando o texto original é de domínio público. O
  VOX nunca embute áudio com direitos autorais; as gravações da
  prateleira embutida são domínio público pleno ou CC0, com
  proveniência registrada por obra. Ao ingerir ou compartilhar áudio, compartilhe só o que você tem
  o direito de compartilhar.
- **Sem afirmações sobre hardware físico.** O comportamento em
  celulares baratos reais, redes fracas reais e rádios reais de aparelho
  para aparelho é emulado e rotulado como emulação nos testes; não é
  comprovado em campo.

## Como ajudar

Você não precisa ser programador. Formas concretas de ajudar, da menor
para a maior:

- **Teste o instalador** num computador Windows de verdade e conte o
  que aconteceu (funcionou / falhou / confundiu), com a sua versão do
  Windows. Hoje esse é o relato mais útil de todos.
- **Rode um nó:** instale o VOX, ligue "Conectar à rede" e deixe rodando
  de vez em quando. Uma rede viva é feita de gente fazendo exatamente
  isso — hoje ela quase não existe, e cada nó conta.
- **Grave ou doe áudio** que seja **domínio público pleno ou CC0, e só**
  (nunca CC BY ou outras licenças): leia em voz alta um texto em
  domínio público, ou indique uma gravação cujo domínio público/CC0
  você consiga documentar. A proveniência importa — diga de onde veio
  e por que é livre. Uma gravação pode ser protegida mesmo quando o
  texto não é.
- **Traduza** o manual ou a interface, começando pelo par
  português/inglês, ou revise uma tradução buscando linguagem simples.
- **Melhore a ajuda:** se um passo do manual confundiu você, isso é um
  defeito do manual — abra uma issue dizendo onde você travou.
- **Código:** veja [`CONTRIBUTING.md`](CONTRIBUTING.md) e as
  [issues para começar](https://github.com/ScorpionCodeBr/cypheraudio/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## Documentação

- [`docs/manual.pt-BR.md`](docs/manual.pt-BR.md) — manual de instalação
  do zero (inglês: [`docs/manual.md`](docs/manual.md))
- [`docs/network.pt-BR.md`](docs/network.pt-BR.md) — a malha com
  opt-in: convergência por propagação, descoberta sem dono, política
  de confiança, limites honestos (inglês:
  [`docs/network.md`](docs/network.md))
- [`docs/spec-v1.md`](docs/spec-v1.md) — especificação e denominador da v1.0
- [`docs/security.md`](docs/security.md) — pacote de revisão de segurança
- [`docs/threat-model.md`](docs/threat-model.md) — adversários, mitigações,
  riscos residuais
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — como ajudar e rodar os testes
- [`SECURITY.md`](SECURITY.md) — como relatar um problema de segurança

## Licença

MIT. Veja [`LICENSE`](LICENSE).
