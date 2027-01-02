# Empacotamento de lançamento do VOX

*Conhecimento que ninguém pode calar.* English: [`release.md`](release.md).

## Para quem não é técnico (sem terminal)

1. **Windows:** baixe o `CypherAudio-Setup-<versão>.exe` no site do
   projeto (a impressão digital fica ao lado do botão) e siga o
   assistente passo a passo em português. Sem ser administrador, sem
   instalar Python, sem conta: tudo o que o VOX precisa vem dentro do
   instalador, incluindo uma prateleira inicial de 8 faixas de
   domínio público pleno ou CC0. Ele deixa o ícone "VOX — Áudio" na
   área de trabalho e no menu Iniciar; um clique abre o VOX na
   janela própria dele — título "VOX — Áudio", sem barra de
   endereço, sem abas, nunca uma aba do navegador —, só neste
   computador, sem janela preta e sem nenhum passo de terminal:
   a prateleira inicial já vem semeada e aparece pronta para
   ouvir na primeira execução. Instalar uma
   versão nova por cima preserva seus dados, e desinstalar remove o
   programa e os atalhos, mas preserva sua pasta de dados
   (`%LOCALAPPDATA%\CypherAudio`). O instalador não tem assinatura
   paga, então o SmartScreen pode avisar na primeira vez ("Mais
   informações" → "Executar assim mesmo"); a impressão digital
   impressa confere os bytes exatos.
2. **Linux/macOS:** baixe o arquivo de lançamento
   (`cypheraudio-vox-<versão>.zip`), descompacte e clique duas vezes
   ou execute `packaging/VOX-Linux-mac.sh`.
3. **Sem Python nenhum:** abra `packaging/VOX.html` em qualquer
   navegador. É o tocador offline completo em um arquivo único — sons
   de demonstração, seus próprios áudios, capítulos, velocidade,
   marcadores, transcrições — com zero requisições externas.
4. Fechar a janela do VOX no Windows deixa o tocador rodando
   quietinho, e o próximo clique no ícone reabre a janela (ou traz
   ela para a frente, se já estiver aberta). Para sair de verdade,
   aperte "Sair do VOX" na seção do aplicativo instalado: o VOX
   fecha mesmo, e o ícone abre de novo. Instalar uma atualização
   ou desinstalar também fecha o VOX aberto antes, então nenhuma
   versão velha fica viva na memória. No Linux/macOS, feche a
   janela do lançador (ou aperte Ctrl+C nela).

O arquivo pequeno não carrega os ~122 MB de áudio da prateleira de
música; a prateleira toca no site do projeto, e o arquivo `-full`
(`--with-audio`, abaixo) carrega todas as faixas para ouvir totalmente
offline. Cada gravação da prateleira é domínio público pleno ou CC0,
com fonte e licença mostradas no próprio card.

## Por que a janela do VOX no Windows é o Edge em modo aplicativo

Um aplicativo instalado tem que abrir na janela própria dele — se
ele te jogasse no navegador, você não precisaria do aplicativo.
No Windows, o lançador abre `msedge.exe --app=<endereço-do-tocador>`:
uma janela própria com o título "VOX — Áudio", sem barra de
endereço, sem abas e sem favoritos, e com uma pasta de perfil
própria (`--user-data-dir`) dentro da pasta de dados do VOX
(`%LOCALAPPDATA%\CypherAudio`), sem compartilhar perfil, cookies
nem histórico com a sua navegação do dia a dia. Um segundo clique
no ícone traz essa janela para a frente, ou reabre ela se você
tiver fechado. O Edge já vem com o Windows 10/11 e é procurado nos
caminhos padrão de instalação; só quando não há Edge nenhum o
lançador abre o navegador padrão como reserva — e essa reserva é
registrada no `vox.log` da pasta de dados, nunca em silêncio.

As alternativas, e por que perderam:

- **WebView2** embutiria o tocador numa casca nativa, mas pede o
  runtime do WebView2 como componente extra: ou um download
  durante a instalação (quebrando o instalador totalmente
  offline), ou dezenas de megabytes a mais dentro dele, além de
  código nativo de ligação para manter. O modo aplicativo do
  Edge reaproveita o motor que já está na máquina.
- **tkinter** (interface gráfica nativa do Python) não vem no
  Python embeddable que o instalador embute; usá-lo significaria
  embutir outro Python, maior, e reescrever o tocador como uma
  segunda interface para manter em sincronia com o tocador web.
- **O navegador padrão** é o que isto substituiu: barra de
  endereço, abas e favoritos em volta do tocador, misturado com
  a sua navegação do dia a dia. Ele resta só como a reserva
  registrada acima.

Limite honesto: quem desenha a janela continua sendo o motor do
Edge, então é uma janela de aplicativo, não um programa nativo
compilado à parte; o que você ganha é exatamente o comportamento
de janela própria, sem a moldura do navegador, com o tocador em
si inalterado.

## Conferindo o download

O `SHA256SUMS.txt` vai junto dos arquivos. No Linux/macOS:
`sha256sum -c SHA256SUMS.txt`. No PowerShell do Windows:
`Get-FileHash cypheraudio-vox-<versão>.zip`. O código tem que bater
exatamente com a linha do `SHA256SUMS.txt`; se não bater, não execute —
baixe de novo. Cada arquivo também contém `RELEASE-MANIFEST.json` com
o SHA-256 de cada arquivo dentro dele.

O aplicativo instalado (e a página da prateleira dentro de um arquivo
de lançamento) nunca mostra o tamanho nem o SHA-256 do próprio
instalador: dentro do .exe esses números nunca poderiam estar certos,
porque só existem depois que ele fica pronto. Ele mostra a versão
instalada e aponta o site oficial, onde os bytes exatos e a impressão
digital de cada instalador ficam ao lado do download, para você
conferir antes de abrir; quem monta o pacote recusa uma página cuja
seção de download não consiga trocar exatamente uma vez, então número
velho não embarca de novo.

## Gerando o lançamento (reprodutível)

Só biblioteca padrão, sem rede:

```sh
python3 packaging/build_release.py              # dist/*.zip, *.tar.gz, VOX.html, SHA256SUMS.txt
python3 packaging/build_release.py --with-audio # arquivos -full com site/audio
node packaging/verify_site.mjs                 # harness do play na página (emulação com DOM falso)
```

A geração é determinística — entradas ordenadas, datas, permissões e
donos fixos — então gerar duas vezes da mesma árvore produz arquivos
idênticos byte a byte, com o mesmo SHA-256. Qualquer pessoa pode
regenerar e comparar com os códigos publicados.

O arquivo é uma lista de permissão (código, `web/`, páginas do site,
documentos, empacotamento, testes, ferramentas, README/LICENSE). Ele
nunca contém `.git`, caches, `node-data/`, segredos ou dados pessoais.

## Disciplina de versionamento

Cada lançamento publicado sobe a versão sucessivamente, do jeito
que programadores fazem (versionamento semântico): patch para
correção (1.1.0 -> 1.1.1 -> ...), minor para funcionalidade,
major para quebra. Software diferente nunca é republicado com o
mesmo número de versão nem o mesmo nome de arquivo. A versão
1.1.1 é o lançamento de correções de segurança e redesenho
premium sobre a rede opt-in da 1.1.0; os bytes do instalador
1.1.0 anunciados durante o desenvolvimento nunca foram o
download publicado. A versão 1.2.0 é a identidade visual moderna:
branco limpo e ameixa quase-preto, latão só como acento fino,
tipografia sem serifa contemporânea — nada de creme, bege ou papel
envelhecido (direção do dono, 2026-12-17). A versão 1.3.0 traz a
retomada para a prateleira de música: o site e o aplicativo
instalado lembram onde você parou em cada faixa (só neste aparelho,
pelo hash de verificação da faixa) e oferecem de volta em
"Continuar ouvindo", a mais recente primeiro, um toque para retomar,
dispensável, faixa terminada limpa. A versão 1.4.0 estende essa memória
às obras da rede no aplicativo instalado (capítulo + posição, só
neste aparelho), corrige o tocador em volta delas (tocar retoma a
obra em vez de começar a prateleira, anterior/próximo andam pelos
capítulos, troca de idioma e tela de bloqueio mantêm o nome da
obra, o idioma escolhido fica) e torna o bloqueio reversível:
curadores e obras bloqueados continuam listados, nomeados, com
botão de desbloquear. A versão 1.5.0 traz links compartilháveis
para uma música da prateleira e um momento: "Copiar link" no
tocador, o link inteiro no hash do endereço
(`#faixa=<id estável da faixa>&t=<segundos>`, sem servidor), abrir
um link carrega a música pausada naquele segundo sem tocar no
lugar salvo de quem recebeu até a pessoa tocar ou arrastar a
posição, link inválido ou depois do fim diz isso com clareza, e
obra da rede não ganha botão de copiar em vez de um link local
morto. A versão 1.6.0 é um endurecimento técnico vindo de uma
auditoria completa: a rede respeita remoções para sempre (obra
inicial ou baixada automaticamente que você removeu nunca
ressuscita, e faixa conhecida é reconhecida sem reler o áudio),
leituras trabalham em retratos com trava, par que goteja dados
bate num prazo em vez de segurar a sincronização, ligar e
desligar a rede sobrevive a disco cheio, e estado local
corrompido vai para quarentena e é limpo — nunca liga a rede
sozinho. No Windows, instalador e desinstalador fecham só o VOX
de dentro da pasta de instalação, o lançador prova aplicativo e
versão antes de reusar um processo aberto (atualização nunca
reabre código velho), "Sair do VOX" no aplicativo é uma saída de
verdade e protegida, páginas de erro são em português, e um
cabeçalho Range abusivo recebe resposta limpa. O tocador cabe num
celular de 360px (controles secundários atrás de "Mais"), o
aplicativo instalado mostra a versão dele e o site oficial em vez
de uma oferta de download morta, a música brasileira abre a
prateleira dele, um toque toca a prateleira, link externo nunca
expulsa você da janela do aplicativo, e a busca entende "choro",
"brasileira" e "orquestra". A versão 1.6.1 é uma correção do
áudio de capítulo materializado: arquivo de capítulo existente não
é mais confiado só pelo tamanho — o primeiro acesso no processo
prova os bytes contra os hashes dos blocos do manifesto (uma
impressão digital registrada na materialização só substitui quando
falta um bloco local), bytes que falham são refeitos a partir de
blocos verificados ou recusados, nunca servidos, e os pedidos
seguintes custam um stat. Pedidos Range paralelos durante uma
reconstrução dividem uma trava por obra, nomes temporários únicos e
renomeação atômica em vez de quebrar na renomeação do outro, o
arquivo é medido pelo handle aberto, cabeçalho Range abusivo no
caminho da rede recebe um 400 limpo, a varredura de disco da
prateleira só roda quando bytes vão ser escritos (mediana medida de
482,27 ms por pedido com 4.000 arquivos antes, 0,27 ms em cache
depois), e tocar um capítulo mexe só naquele capítulo. Sem mudança
de interface, sem áudio novo, rede ainda desligada por padrão.
A versão 1.6.2 é uma correção vinda de clientes ocultos rigorosos:
quando uma faixa termina, a próxima começa do início em vez de
cair no meio salvo dela (o seu toque no cartão e o "Continuar
ouvindo" ainda retomam exatos), os downloads do cartão e do
tocador levam compositor e título no idioma da página, limpos para
sistemas de arquivos reais, e o aviso de erro de áudio mora no
tocador fixo, some quando algo toca e acompanha o idioma. Por trás,
um catálogo assinado aceito aparece inteiro (os limites antiabuso
continuam na ingestão), adicionar o seu áudio confere hash e valida
antes de escrever e reserva blocos mais a cópia tocável contra o
teto real da prateleira — recusando em português simples e sem
guardar nada quando não cabe — e a remoção divide a trava por obra
e grava a sua decisão antes de apagar bytes, então não fica pela
metade. Sem áudio novo; a rede opcional continua desligada por
padrão, ainda não existe rede viva de voluntários, e os limites de
NAT estão declarados nos documentos da rede.
A versão 1.6.3 é uma correção vinda de clientes ocultos rigorosos:
por identidade, uma marca do anúncio mais novo já aceito recusa um
anúncio assinado estritamente mais velho antes de qualquer mudança,
no nó e no ponto de encontro, então repetir um anúncio velho não
ressuscita um endereço morto (o formato na rede não muda; dentro do
mesmo segundo, o último vence, como declarado). Capítulos aparecem
só quando existem: o texto da prateleira é condicional e diz o
lugar certo, uma obra com capítulos de verdade mostra todos no card
dela, o primeiro incluído, e o tocador offline não mostra um falso
"capítulo 1 de 1" nem botões mortos para um arquivo inteiro. Cada
formulário de rede (adicionar áudio, par, ponto de encontro,
diretório) responde ao lado do botão dele, como estado que a
consulta de status nunca sobrescreve. Sem áudio novo; a rede
opcional continua desligada por padrão, ainda não existe rede viva
de voluntários, e os limites de NAT estão declarados nos documentos
da rede.
A versão 1.6.4 é uma correção vinda de clientes ocultos rigorosos:
as provas do relay são de uso único — um nó atual assina um nonce
aleatório novo e o nome da execução do próprio ponto de encontro em
cada consulta, o ponto gasta o nonce no primeiro uso e recusa provas
antigas de uma identidade depois que ela consultou com nonce ali, o
status da resposta é assinado e a primeira resposta vence, então uma
consulta capturada não rouba mais a fila de uma prateleira (lados
antigos continuam repetíveis dentro da janela, como declarado nos
documentos da rede). Cada card de rede e ação de curador responde ao
lado dos botões dele, como estado que a consulta de status nunca
apaga, com aviso fechável quando a ação tira o card; adicionar áudio
mostra a porcentagem real enviada pelo navegador, depois uma barra
indeterminada enquanto o aplicativo local confere e guarda o arquivo
— nada é inventado. Sem áudio novo; a rede opcional continua
desligada por padrão, ainda não existe rede viva de voluntários, e os
limites de NAT estão declarados nos documentos da rede.
A versão 1.6.5 leva a transcrição verificada ao aplicativo instalado:
as transcrições já replicavam como pedaços verificados por hash, mas
nada local conseguia alcançá-las. O status agora nomeia, por obra, os
capítulos cuja transcrição declarada está neste aparelho e provada
contra o hash do manifesto, um endereço local serve o WebVTT exato só
depois de reverificar (um 404 honesto em português nos outros casos),
e o tocador mostra um controle Transcrição para uma obra assim —
trechos com tempo, busca sem se importar com acentos no capítulo
inteiro, toque num trecho para ouvir dali, o trecho ouvido marcado,
as palavras nunca viram marcação. Só uma obra da rede que nasceu com
transcrição pode mostrar uma; as faixas da prateleira inicial não têm
nenhuma e não prometem nenhuma. Sem áudio novo; a rede opcional
continua desligada por padrão, ainda não existe rede viva de
voluntários, e os limites de NAT estão declarados nos documentos da
rede.

A versão 1.6.6 deixa você cancelar um download da rede e dá ao site
público uma casca offline honesta. Enquanto uma obra baixa, o card dela
oferece Cancelar download no lugar de Baixar: o download para entre os
blocos verificados (um pedido já em andamento termina ou expira, e o
card diz isso), nada é fixado nem fingido completo, os blocos
verificados que você já tem ficam guardados, então baixar de novo
continua de onde parou, e a sincronização automática não desfaz o seu
cancelamento em silêncio na mesma sessão. No celular, depois da primeira
visita, a página e o catálogo do site abrem sem internet, e você pode
guardar o VOX na tela inicial. A música não é baixada escondido: ouvir
uma faixa que você ainda não baixou continua precisando de internet, ou
do VOX instalado, que já vem com a prateleira inicial. Faixa baixada é
arquivo seu e sempre tocou offline. Com internet, você sempre recebe a
versão atual do site — a cópia guardada só entra quando a rede não
responde, e o instalador e o áudio nunca vêm dessa cópia. O aplicativo
instalado não registra service worker nenhum. Sem áudio novo; a rede
opcional continua desligada por padrão, ainda não existe rede viva de
voluntários, e os limites de NAT estão declarados nos documentos da
rede.

A versão 1.6.7 deixa um áudio seu nascer com a transcrição dele e
deixa você cancelar um envio com honestidade. O formulário de
colocar áudio (e o `ingest --transcript`) aceita um arquivo WebVTT
(.vtt) opcional, conferido antes de qualquer coisa ser guardada —
UTF-8, WebVTT de verdade, pelo menos uma fala, tamanho de um
capítulo — com o hash no manifesto e os bytes exatos replicando
junto com o áudio, então a busca e o toque para ouvir funcionam na
sua obra igual a uma obra baixada. A transcrição só entra na
criação: uma obra existente nunca muda de identidade, então colocar
o áudio de novo com o texto é uma obra nova, e o hash prova os bytes
escolhidos, nunca que o texto combina com o áudio. O progresso do
envio agora oferece Cancelar envio ao lado dele: enquanto o arquivo
ainda está sendo enviado, um envio interrompido é jogado fora e
nunca é adicionado (nomeando a única corrida que um toque não
consegue descartar); quando o arquivo já foi enviado e o aplicativo
está conferindo, a página diz com clareza que o áudio ainda pode
entrar, em vez de prometer um desfazer que ela não consegue fazer. A
transcrição vai no mesmo envio único, então cancelar para tudo do
mesmo jeito. Um catálogo que esta prateleira já tem não é mais
reverificado e reescrito a cada rodada de sincronização — pulado só
pelo hash do catálogo guardado inteiro, então um byte mudado ainda
passa pela conferência de assinatura completa. Sem áudio novo; a
rede opcional continua desligada por padrão, ainda não existe rede
voluntária viva, e os limites de NAT estão declarados nos documentos
da rede.

A versão 1.6.8 recebe o arquivo de transcrição que você
geralmente tem de verdade: SRT (.srt), no formulário de colocar
áudio e no `ingest --transcript`, ao lado do WebVTT da 1.6.7. De um
.vtt continuam ficando os bytes exatos, então nenhuma obra existente
e nenhuma identidade que um .vtt teria produzido muda. Um .srt é
convertido para WebVTT de forma determinística ao criar a obra,
antes de existir qualquer hash: linhas de índice, tags de
formatação e posicionamento descartados, falas ordenadas, marcação
falada escapada de volta para palavras, tempos lidos exatamente
como estão escritos e nunca adivinhados — um tempo malformado ou com
o fim antes do começo é recusado com palavras claras e nada é
guardado. O hash no manifesto prova, portanto, a transcrição
convertida guardada, que replica junto com o áudio e pode ser
verificada por qualquer pessoa — nunca que o texto combina com o
áudio. Só UTF-8, os mesmos limites de tamanho e de fala nas duas
entradas, e o formulário confere o arquivo antes de enviar um byte
do áudio. Sem áudio novo; a rede opcional continua desligada por
padrão, ainda não existe rede voluntária viva, e os limites de NAT
estão declarados nos documentos da rede.

A versão 1.6.9 toca enquanto baixa, capítulo verificado por
capítulo verificado: no aplicativo instalado, uma obra da rede
começa assim que um capítulo inteiro está aqui, verificado pelo hash
e áudio de verdade, o card diz quais capítulos você já pode ouvir, e
um capítulo ainda viajando nunca toca pela metade — uma obra de um
capítulo só espera esse capítulo, dito com clareza. Junto vão quatro
falhas que clientes rigorosos acharam na 1.6.8: um título ou autor
sem espaços não estica mais a página para fora de um celular barato;
a atualização de cinco segundos não reconstrói nada quando nada
mudou e devolve o foco do teclado e do leitor de tela para a mesma
obra e ação quando algo mudou, inclusive um capítulo que acabou de
chegar; colocar um áudio seu não presume mais domínio público, e as
escolhas de licença falam os dois idiomas com as palavras guardadas
fixas; e uma transcrição WebVTT cujos minutos passam de 99 sem horas
(125:30.000, um audiolivro de mais de duas horas) é aceita pelo
aplicativo como o navegador já aceitava, com todos os outros limites
de tempo iguais. O aplicativo instalado também volta a dizer a
própria versão certa. Sem áudio novo; a rede opcional continua
desligada por padrão, ainda não existe rede voluntária viva, e os
limites de NAT estão declarados nos documentos da rede.

A versão 1.6.10 guarda o teto de disco de 2 GB da prateleira da
rede numa conta única compartilhada. Antes, quem escrevia media o
disco sozinho e depois escrevia, então um download, um áudio
colocado por você e um capítulo refeito que caberiam sozinhos
podiam estourar o teto juntos; manifesto baixado nunca era cobrado,
e o temporário do envio (até um gigabyte) ficava fora do teto.
Agora quem escreve — blocos de áudio e de transcrição de um
download, manifesto baixado, o áudio que você coloca e a
prateleira inicial, a cópia que toca de um capítulo refeito e o
temporário do envio enquanto ele existe — reserva o espaço de
forma atômica antes de escrever, contra os bytes no disco mais
todas as reservas em voo. Cancelamento, recusa ou falha devolve o
espaço, os bytes do temporário viram o espaço da cópia que toca
(para a prateleira nunca segurar o áudio três vezes ao mesmo
tempo), downloads não fixados continuam abrindo espaço primeiro, e
uma recusa diz isso com palavras claras em português. Catálogos,
estado e provas ao lado dos capítulos continuam metadados com
tetos próprios, fora deste, e a conta vale dentro do programa
aberto: um segundo processo na mesma pasta de dados fica fora
dela. Sem áudio novo; a rede opcional continua desligada por
padrão, ainda não existe rede voluntária viva, e os limites de NAT
estão declarados nos documentos da rede.

A versão 1.6.11 é um conserto de interface vindo da revisão de
clientes ocultos rigorosos, sem mudança no Python de produção. Um
trecho de transcrição que diz estar depois do fim do áudio agora diz
isso nos dois idiomas — onde o trecho diz estar e onde o áudio acaba
—, em vez de parar em silêncio no último segundo; o relógio do
tocador ganha horas (2:05:30, não 125:30); colocar um áudio com
sucesso limpa o formulário e volta à licença segura padrão, enquanto
uma recusa ou um cancelamento mantém todas as suas escolhas, e
escolher um arquivo sugere o nome dele como título sem apagar o que
você digitou; e o portão de WebVTT do navegador espelha o aplicativo
exatamente. Quando um áudio não toca, o conselho agora segue a
origem dele: a sua própria obra, talvez a única cópia, nunca é
mandada baixar de novo, uma faixa da prateleira não é tratada como
obra baixável, e baixar de novo a obra de outra pessoa só é oferecido
se ainda houver quem a segure. As obras da rede ganham busca própria,
sem depender de acento e que a atualização de cinco segundos não
interrompe, e cada card diz quantos capítulos a obra tem e se há
transcrição provada só quando o estado local manda isso; ele ainda
não manda a duração de uma obra da rede, então nenhuma é inventada.
Sem áudio novo; a rede opcional continua desligada por padrão, ainda
não existe rede voluntária viva, e os limites de NAT estão declarados
nos documentos da rede.

A versão 1.6.12 deixa capítulos MP3 de verdade passarem pelos
portões de áudio: a cabeça não é o arquivo. A sonda exigia que a
cadeia de quadros do MP3 terminasse exatamente onde terminavam os
bytes que ela recebia, e todo portão entrega só uma cabeça — então
um capítulo acima de 1 MB era recusado quando você o colocava, um
MP3 da rede acima de 64 KB provava a impressão digital e mesmo
assim era recusado ou nunca prometido como tocável, e uma etiqueta
ID3v2 com capa maior que a cabeça recusava de um segundo jeito.
Agora uma janela é julgada como janela, com rigor dentro dela: a
cadeia precisa consumi-la inteira, pelo menos dois quadros
completos, terminando só numa fronteira de quadro, dentro de um
quadro validado que cabe no arquivo de verdade, ou dentro de um
cabeçalho possível da mesma transmissão; um resto não visto
pequeno demais para o próximo cabeçalho é truncamento provado e é
recusado. Os portões pulam a etiqueta ID3v2 pelo deslocamento, em
vez de aumentar a janela, e atrás de uma etiqueta só MP3 passa,
porque o arquivo é servido como MP3. Uma duração que a janela não
pode saber não é inventada: ela guarda a taxa de bits que mediu,
então uma fala de 32 kbit/s não nasce mais quatro vezes mais
curta, e WAV e FLAC medem contra o total de verdade. A sonda
rigorosa do arquivo inteiro não mudou. Limites honestos: uma
janela de sanidade nunca prova a cauda (quem prova os bytes é a
impressão digital), o reconhecimento de M4A/AAC continua raso, e
um bloco de dados WAV atrás de metadados enormes, depois da
janela, é recusado. Sem áudio novo; a rede opcional continua
desligada por padrão, ainda não existe rede voluntária viva, e os
limites de NAT estão declarados nos documentos da rede.

A versão 1.6.13 sonda AAC e M4A de verdade e mostra um relógio
medido no cartão da rede. Um `ftyp` pelado ou dois bytes de
sincronia ADTS bastavam para lixo, uma foto HEIC ou um arquivo com
DRM nascer obra catalogada que nunca toca, enquanto um M4A ou AAC
de verdade ficava sem duração medida. Agora o AAC precisa andar a
cadeia de quadros ADTS como o MP3 (janela cortada só dentro de um
quadro validado ou do cabeçalho possível dele, taxa de bits
medida), e o M4A as caixas ISO-BMFF dele: `ftyp` coerente, marcas
que não são áudio recusadas, cada caixa cabendo no arquivo de
verdade, uma cabeça precisando de `mdat` ou `moov` à vista porque
o `moov` de um gravador fica no fim, duração do `mvhd` quando ele
está na mão. Os atalhos rasos dos portões acabaram, e a linha de
comando e os manuais param de dizer que AAC/M4A não são lidos. O
estado também mede o áudio que está de fato aqui — nunca o tamanho
declarado no manifesto —, uma vez por capítulo, com cache, poucos
capítulos novos por consulta para uma prateleira grande nunca
congelar a primeira resposta: exato das contagens de amostras ou do
`mvhd`, estimado e marcado com ≈ para MP3, Ogg ou AAC mais longo,
desconhecido continua desconhecido (só no catálogo, parcial,
corrompido ou um `moov` depois da janela), e o cartão mostra o
relógio, horas quando há horas, nenhum selo para um desconhecido.
Limites honestos: sanidade de contêiner e de cadeia nunca é
promessa de decodificação, uma marca de vídeo ou ALAC pode passar
no nível da cabeça, e uma janela de sanidade nunca prova a cauda
(quem prova os bytes é a impressão digital). Sem áudio novo; a rede
opcional continua desligada por padrão, ainda não existe rede
voluntária viva, e os limites de NAT estão declarados nos
documentos da rede.

A versão 1.6.14 lê o relógio exato no fim do arquivo e faz o
tocador guardar o trabalho dele. Um Ogg longo (Vorbis ou Opus) não
usa mais duração estimada: as páginas finais são lidas por posição
como uma cadeia com CRC conferido, do mesmo fluxo, terminando
exatamente no fim do arquivo, com o pre-skip do Opus subtraído, e o
M4A de um gravador, com o `moov` por último, finalmente ganha o
relógio exato do `mvhd` com poucas leituras pequenas e limitadas,
sem carregar a mídia. Toda dúvida — fluxo encadeado, cauda cortada,
lixo colado, granule ou `mvhd` absurdo, enxurrada de caixas —
mantém a estimativa honesta ou nenhum relógio, então MP3 e AAC
continuam com o ≈ deles e uma duração exata nunca tem. AAC atrás de
uma etiqueta ID3 foi investigado e ficou fora com prova: o
codificador comum não escreve uma em ADTS, e nenhum navegador aqui
prova que o resultado colado toca. No tocador, uma obra da rede que
terminou agora é um estado de fim de verdade — o Play não começa
mais a primeira faixa da prateleira em silêncio —, remover ou
bloquear a obra que está tocando para o som e a retomada dela, os
botões de passo nomeiam capítulos e desligam com honestidade nas
pontas, e AAC pode ser escolhido nos dois seletores de arquivo.
Limites honestos: sanidade de contêiner e de cadeia nunca é
promessa de decodificação, e uma janela de sanidade nunca prova o
meio de um arquivo (quem prova os bytes é a impressão digital).
Sem áudio novo; a rede opcional continua desligada por padrão,
ainda não existe rede voluntária viva, e os limites de NAT estão
declarados nos documentos da rede.

A versão 1.6.15 lê uma transcrição em Windows-1252 pelas palavras
dela e esvazia o tocador vazio. Os programas de legenda no Windows
costumam salvar português em Windows-1252/Latin-1: UTF-8 válido
continua vencendo sempre (um .vtt em UTF-8 byte a byte), só texto
Windows-1252 plausível entra como alternativa, normalizado para
UTF-8 antes de qualquer impressão digital, então as mesmas palavras
nas duas codificações são a mesma obra; binário, UTF-16, UTF-8
danificado ou cortado são recusados com palavras claras, nunca
viram mojibake, na pré-checagem do formulário, no aplicativo e na
linha de comando — o formulário envia os bytes originais e o
aplicativo continua sendo o portão. A impressão digital prova a
transcrição guardada, nunca que o texto combina com o áudio. No
tocador, remover a obra que você está ouvindo agora também limpa as
iniciais da capa, o link de download e a tela de bloqueio, a barra
de busca cabe num dedo (48px), um capítulo só não usa selo de
capítulos, e um nome de prateleira gerado é dito como curadoria no
seu idioma, um nome escolhido nunca é tocado. Limites honestos:
UTF-16 continua recusado com instrução, e um arquivo cujo único
caractere acentuado é o danificado é lido como o texto Windows-1252
que aqueles bytes também honestamente são. Sem áudio novo; a rede
opcional continua desligada por padrão, ainda não existe rede
voluntária viva, e os limites de NAT estão declarados nos
documentos da rede.

A versão 1.6.16 lê áudio WebM e para de perder o seu lugar para
uma conexão lenta. WebM (Opus ou Vorbis, incluindo o arquivo de um
gravador de navegador, sem duração declarada) é julgado por uma
caminhada EBML limitada até blocos de áudio de verdade, nunca pelo
nome: arquivo só com vídeo, mudo, forjado ou cortado é recusado com
palavras claras, um relógio declarado precisa responder aos
blocos, e Matroska continua fora, documentado. Um WebM com áudio
de verdade junto do vídeo — uma palestra gravada — é aceito, como
no M4A, e toca; o arquivo inteiro, com o vídeo dentro, é o que
ocupa o seu disco e o teto da prateleira, então só o áudio viaja
mais longe. Os dois seletores oferecem .webm e o conselho de
formatos diz o nome dele. No tocador, um avanço feito em conexão
lenta não é mais jogado fora, tirar da lista de "continuar
ouvindo" fica tirado, foco do teclado e Escape se comportam, a
velocidade que você escolheu é lembrada, toques repetidos numa
obra remota fazem uma espera só, o parar da tela de bloqueio
pausa no lugar em vez de apagar a sua retomada, o temporizador
pausado diz a verdade, uma área de transferência lenta escreve uma
vez e nunca fala de uma faixa que você deixou, e o campo que falta
recebe o foco. Limites honestos: sanidade de contêiner e de blocos
nunca é promessa de decodificação, os quadros não são decodificados
aqui, e uma obra longa de capítulo único ainda espera inteira. Sem
áudio novo; a rede opcional continua desligada por padrão, ainda
não existe rede voluntária viva, e os limites de NAT estão
declarados nos documentos da rede.

A versão 1.6.17 deixa um arquivo longo nascer em partes e mantém o
celular dentro do VOX. Um arquivo único que você mesmo coloca, com
mais de 25 minutos e mais de 16 MiB, é oferecido já marcado no
formulário para ser dividido sem recodificar — MP3, AAC-ADTS e WAV
cortados na fronteira de quadro ou de amostra em partes de uns 10
minutos, cada uma tocável sozinha, um cabeçalho Xing novo por parte
de MP3 — para quem baixar ouvir a primeira parte enquanto o resto
chega. O preço vem na mesma frase: a obra guarda as partes, não o
arquivo único original; desmarque para guardar o arquivo inteiro,
byte a byte. Ogg, FLAC, M4A e WebM ainda não dá para dividir aqui,
arquivo com transcrição entra inteiro por enquanto, e curto, leve
ou inseguro de cortar é dito com clareza ao lado da palavra de
sucesso, no seu idioma. A emenda de MP3 não é gapless, e os cards
dizem partes, nunca capítulos inventados. No celular barato, o
voltar agora fica dentro do VOX (a página de um autor é uma entrada
de histórico e o lugar da prateleira é restaurado), uma conexão
lenta diz que está carregando o áudio em vez de ficar muda, o inglês
não é cortado a 360px e os controles mortos do tocador vazio ficam
desabilitados. Sem áudio novo; a rede opcional continua desligada
por padrão, ainda não existe rede viva de voluntários, e os limites
de NAT estão declarados nos documentos da rede. Instalador sem
assinatura, SmartScreen explicado no site; Windows não foi executado
aqui.


A versão 1.6.18 corta as palavras junto com as partes e devolve a
tela ao celular barato. A transcrição colocada junto de um arquivo
longo não o mantém mais inteiro: cada parte nasce com as palavras
dela no relógio real da parte, uma fala que cruza o corte fica em
todas as partes em que é falada, cortada ali, para nenhuma parte
começar no meio da frase sem as palavras. Palavras, quem fala e
tempos sobrevivem; comentários e formatação não, e o formulário diz
isso embaixo da caixa marcada — desmarque para guardar áudio e
transcrição inteiros, byte a byte. Palavras que não dá para cortar
com segurança mantêm a obra inteira, dito com clareza, e o resultado
diz quantas partes levam palavras, pela contagem do próprio
programa. O painel da transcrição diz parte numa obra dividida,
nunca capítulo inventado. No celular barato o tocador vazio vira um
convite fino em vez de um terço da tela, toda busca tem botão de
limpar e o beco sem saída tem porta de volta para a prateleira
inteira, abrir um autor coloca o autor na tela com o foco, deitado o
tocador tocando ocupa uns um terço da altura, e um título longo de
continuar ouvindo não alarga mais a página. Nenhum áudio novo; a
rede opt-in continua desligada por padrão, ainda não existe rede
viva de voluntários, e os limites de NAT estão declarados na
documentação da rede. Instalador sem assinatura, SmartScreen
explicado no site; Windows não rodou aqui.

A versão 1.6.19 aguenta o uso longo e um relógio errado. Lugares
guardados enquanto o relógio do celular estava muito no futuro não
expulsam mais todos os lugares reais depois que o relógio é
corrigido; um dia de diferença ainda é relógio, mais que isso é
tratado como corrupção. O estado da rede local é perguntado um pedido
de cada vez, para uma resposta lenta não pintar obras velhas por cima
das novas, e tela escondida no bolso não deve consulta nenhuma — ela
atualiza quando volta. Quando o temporizador para dormir para o som,
a palavra que explica o porquê fica na tela até o som voltar. Tirar
uma linha focada de continuar ouvindo ou trocar de parte da
transcrição mantém o foco do teclado e do leitor de tela no lugar,
em vez de recomeçar a página, a faixa tocando é anunciada com
educação, e as setas continuam da página até algo ser escolhido. No
tocador offline o relógio segue o dedo durante o arrasto, e atalhos
do navegador com Ctrl, Meta ou Alt nunca são engolidos. Nenhum áudio
novo e nenhuma mudança de backend nesta versão; a rede opt-in
continua desligada por padrão, ainda não existe rede viva de
voluntários, e os limites de NAT estão declarados na documentação da
rede. Instalador sem assinatura, SmartScreen explicado no site;
Windows não rodou aqui.

A versão 1.6.20 traz as palavras de cada capítulo junto com ele. A
transcrição de um capítulo só era pedida depois do último byte de
áudio da obra inteira, então um capítulo já tocando não podia ser
pesquisado; agora ela é buscada e verificada por hash no momento em
que o áudio daquele capítulo fecha — baixado agora, já guardado numa
retomada, ou compartilhado com outro capítulo — e o botão da
transcrição aparece sozinho enquanto o resto viaja. As palavras
nunca roubam o espaço da prateleira que o áudio reservou: uma que
não cabe, ou que ninguém serve ainda, é pedida de novo no
fechamento do download, e nunca é prometida antes de provada contra
o hash do manifesto. Cancelar não escreve nada depois da sua
escolha e guarda o capítulo pronto com as palavras dele, e uma
transcrição corrompida é curada em vez de confiada pelo nome para
sempre. Um custo honesto: uma transcrição que ninguém serve pode
pagar os tempos de espera dos pares antes do áudio do capítulo
seguinte, como um bloco de áudio faltando já podia. Nenhum áudio
novo; a rede opt-in continua desligada por padrão, ainda não existe
rede viva de voluntários, e os limites de NAT estão declarados na
documentação da rede. Instalador sem assinatura, SmartScreen
explicado no site; Windows não rodou aqui.

A versão 1.6.21 faz uma tentativa de download lembrar das fontes
dela. Antes, um "não guardo essas palavras" rápido podia rebaixar o
aparelho que tinha acabado de servir o áudio verificado, e o
capítulo seguinte pagava primeiro os aparelhos pendurados; um
ponto de encontro que estava servindo tudo continuava depois de
todos os tempos de espera diretos, bloco após bloco; e uma
transcrição que ninguém serve repagava cada aparelho pendurado uma
vez por capítulo e de novo no fechamento. Agora, quem serviu bytes
verificados por hash nesta tentativa é pedido primeiro, depois os
novos, e por último quem falhou devagar — as palavras opcionais
pulam os lentos, mas o áudio obrigatório nunca pula, porque uma
fonte lenta pode ser a única que guarda a obra. Recusa rápida não
esfria ninguém. No fechamento, a lentidão é esquecida uma vez: um
aparelho que ligou durante um download longo continua contando, e
cada fonte pendurada é repaga no máximo uma vez nessa varredura.
Limites honestos: a primeira falha pendurada de cada fonte ainda
custa o tempo de espera inteiro, e um aparelho vivo numa conexão
muito lenta pode ficar esfriado para as palavras até o fechamento.
Sem áudio novo; a rede continua desligada por padrão, ainda não há
rede viva de voluntários, e os limites de NAT estão declarados nos
documentos da rede. Instalador sem assinatura, SmartScreen
explicado no site; o Windows não foi executado aqui.

A versão 1.6.22 faz o aplicativo instalado nunca mais mostrar o
tamanho nem o SHA-256 do próprio instalador. Dentro do .exe esses
números nunca poderiam estar certos — só existem depois que ele fica
pronto —, então a página da 1.6.21 publicada carregava, medido, os
bytes e a impressão digital da versão anterior sob o nome novo,
mostrados até o script rodar e para sempre se ele nunca rodasse, ao
lado de um link de download que não viaja dentro do pacote. Agora
quem monta o pacote troca essa seção por uma honesta de aplicativo
instalado: a versão que está sendo construída, carimbada na página,
mais o site oficial, o único lugar onde os números exatos podem
viver; uma página que não dê para trocar exatamente uma vez recusa a
build. A página da prateleira dentro do arquivo de lançamento recebe
a mesma seção gerada. O site público mantém os bytes exatos e a
impressão digital de cada instalador e agora diz como você confere
com o Get-FileHash antes de abrir o arquivo. O teto de pacote dá um
passo documentado de 32 KiB (788.912 bytes medidos, 212 de folga
antes desta fatia; nenhum corte de qualidade para caber). Limites
honestos: conferir a impressão digital ainda exige o PowerShell, o
arquivo .sha256 ao lado não tem link na página, e uma cópia crua dos
arquivos do repositório ainda carrega a seção do site até o script
rodar. Sem áudio novo; a rede opcional continua desligada por
padrão, ainda não existe rede viva de voluntários, e os limites de
NAT estão declarados nos documentos da rede. Instalador sem
assinatura, SmartScreen explicado no site; o Windows não foi rodado
aqui.

A versão 1.6.23 deixa você dar um nome à sua prateleira. Até agora
toda prateleira mostrava só o código automático da chave
("Prateleira VOX" mais oito dígitos), então quem seguia várias
prateleiras não tinha nada humano para distingui-las. A seção da rede
agora tem um nome opcional — até 64 caracteres visíveis, nas mesmas
regras de exibição do catálogo, para nenhum caractere invisível ou de
controle disfarçar o que as outras pessoas leem, e os formatos do
nome automático não podem ser escolhidos à mão, porque pareceriam a
prateleira de outra chave. O nome viaja só no seu catálogo assinado
(os anúncios não carregam nome, então pares antigos ficam intactos),
vazio volta ao nome automático, e escolher um nome com a rede
desligada não toca em rede nenhuma. Nome é rótulo, nunca identidade:
a interface diz isso em português e inglês — os pares o veem, ele
não prova nada, qualquer pessoa pode escolher as mesmas palavras —,
a lista de curadores sempre mostra o código da chave ao lado do
nome, cards cujo nome de curador é compartilhado por outra chave
dizem de qual chave são, e seguir e bloquear continuam pela chave.
Um nome estragado à mão na configuração nunca é assinado, e um disco
que recusa guardar recusa a mudança inteira. Limites honestos: quem
já tinha um catálogo antigo pode ver o nome velho até sincronizar de
novo, e um nome ainda pode imitar as palavras que outra pessoa
escolheu — o código da chave é a conferência. Sem áudio novo; a rede
opcional continua desligada por padrão, ainda não existe rede viva
de voluntários, e os limites de NAT estão declarados nos documentos
da rede. Instalador sem assinatura, SmartScreen explicado no site;
o Windows não foi rodado aqui.

A versão 1.6.24 faz um livro longo em Ogg nascer em partes também, e
faz todo card da rede dizer de que chave ele é. Ogg Vorbis e Opus
agora cortam nas fronteiras de página, sem recodificar: cada página é
percorrida e conferida por CRC, o corte só cai onde nenhum pacote
continua, os cabeçalhos são refeitos com um comentário mínimo, e
fluxo encadeado, multiplexado, truncado ou mentiroso entra inteiro. O
preço, declarado na tela e nos manuais: as partes não carregam tags
nem capa embutidas, e nenhuma emenda é sem costura — Opus medido
exato na contagem de amostras, Vorbis com cerca de vinte
milissegundos faltando por emenda. O teste de clientes ocultos da
1.6.23 publicada também reproduziu um cliente malicioso assinando o
nome automático de outra chave e aparecendo sem chave nenhuma; agora
um formato automático que não é o da chave que assinou aparece como
o nome automático daquela chave, um nome remoto longo é cortado para
a tela (o catálogo assinado re-servido aos pares nunca é reescrito),
todo card carrega o código da chave, gêmeos invisíveis contam como
as mesmas palavras, e o Enter salva o nome da prateleira, o par e o
ponto de encontro. Limites honestos: as palavras que outra pessoa
escolheu ainda podem ser imitadas — o código da chave é a
conferência; FLAC, M4A e WebM ainda entram inteiros. Sem áudio novo;
a rede opcional continua desligada por padrão, ainda não existe rede
viva de voluntários, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; o Windows
não foi rodado aqui.

A versão 1.6.25 diz a verdade para o celular. A seção de baixar só
oferecia Windows, então quem chegava de um celular barato — justo a
pessoa para quem o VOX é desenhado — concluía que o VOX era programa
de computador, enquanto a página instalável e a casca offline já
existiam. Agora um card "No celular" diz, em português e inglês, que
você ouve ali mesmo sem conta, que o menu do navegador pode adicionar
o VOX à tela inicial (as palavras mudam de navegador para navegador,
e nem todo navegador oferece isso — nenhum convite de instalação nem
sistema de celular específico é prometido), que depois da primeira
visita com internet a página e o catálogo abrem sem internet naquele
navegador, que a música em si não vem junto, que a faixa baixada é um
arquivo seu, seu também sem internet, e que a rede VOX só existe no
aplicativo instalado. O card mora só na página pública: dentro do
aplicativo instalado a seção de baixar inteira é substituída, então
ele nunca mente nem deixa link morto lá. A mesma rodada corrigiu as
coisas pequenas que os clientes ocultos tinham enfileirado: a caixa
do nome da prateleira não corta mais a digitação em silêncio num
limite contado diferente do de verdade (a recusa clara agora fala),
os tamanhos imprimem vírgula em português e ponto em inglês, a busca
da rede acha uma obra pelo código da chave impresso no card dela, um
link compartilhado para a seção da rede pousa nela em vez de no topo
(sem nunca roubar uma página já rolada), a conferência da impressão
digital é um comando que você copia inteiro, e o arquivo de
conferência está linkado com o limite honesto dele: mora no mesmo
site, então pega corrupção no caminho, mas não prova quem fez o VOX.
Sem áudio novo; a rede opcional continua desligada por padrão, ainda
não existe rede voluntária viva, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; o Windows
não foi executado aqui.

A versão 1.6.26 dá uma porta ao card do celular e as partes à fala.
Os cards de download e do celular ficavam a umas nove telas de
celular de distância, sem nenhum link, então a primeira tela agora
traz um link visível até eles — só na página pública, por construção:
o aplicativo instalado, que não tem card do celular para prometer,
nunca o mostra. Dividir um arquivo longo em partes agora é decidido
pela duração (mais de 25 minutos contados), com só um piso baixo de
2 MiB: a linha antiga de peso, de 16 MiB, mudou, porque ela punia
justamente o caso central — uma hora de fala bem comprimida em Opus
tem uns 10 MiB e entrava inteira, então uma conexão fraca esperava
tudo antes do primeiro segundo, enquanto um MP3 gordo da mesma hora
fatiava. O formulário lê o relógio do próprio arquivo escolhido,
então uma música de três minutos nunca vê a caixa; um relógio que o
navegador não lê, ou que nunca responde, mostra a escolha e deixa as
amostras contadas do backend decidirem. Obras que já estão numa
prateleira não são recortadas: isto vale quando o áudio é colocado.
Uma recusa de nome de prateleira agora fala a sua língua (códigos
estáveis ao lado das palavras em português, então uma interface
antiga mantém exatamente o que mostrava), e o nome automático de
outra chave disfarçado com espaços duplos, juntadores, seletores ou
letras de largura inteira é pego só por detecção dobrada — o catálogo
assinado nunca é reescrito e nome escolhido continua escolhido. Sem
áudio novo; a rede opcional continua desligada por padrão, ainda não
existe rede viva de voluntários, e os limites de NAT estão
declarados. Instalador sem assinatura, SmartScreen explicado no
site; o Windows não foi rodado aqui.

A versão 1.6.27 dá aos pacotes de aparelho para aparelho uma porta
no aplicativo instalado. Até agora a promessa viajava sem entrada: o
formato de pacote verificado existia, mas só uma linha de comando
fazia ou abria um. Agora qualquer obra inteira neste aparelho vira,
do card dela mesma, um arquivo verificado só, com o tamanho dito
antes do toque, sem catálogo, sem chave e sem nome de prateleira —
leve por pen drive, mensagem ou cabo, sem internet e sem conta.
Quem recebe importa no VOX dele, que confere tudo antes de guardar
qualquer byte: hashes, manifesto, transcrições, um catálogo
assinado que venha junto (conferido e depois deixado de fora),
cabeças de áudio reais e o teto de disco da prateleira. Pacote
danificado, adulterado, truncado, com caminho que escapa, grande
demais ou que não é áudio recusa em palavras simples com código ao
lado da ação, em português e inglês, sem guardar nada; duplicada é
dita como duplicada, cópia parcial ou corrompida é completada,
transcrição faltando é contada em voz alta, e a obra entra fixada no
grupo honesto dela, nunca como curadoria sua. Nenhuma das duas
direções liga a rede nem anuncia nada, e a página pública não mostra
formulário nenhum — ela nomeia o aplicativo instalado, que é onde a
porta está. O teto do formato também fecha um furo medido: um zip de
1.962 bytes repetindo um bloco mil vezes reivindicava um capítulo de
um gigabyte e passava num teto que só somava as entradas do zip, e a
exportação não conferia total nenhum; agora as duas direções limitam
as entradas declaradas e a obra por referência de bloco. Limites,
ditos na interface: um pacote leva uma obra, até cerca de 512 MB, e
a importação ainda não tem barra de progresso nem cancelamento. Sem
áudio novo; a rede opcional continua desligada por padrão, ainda não
existe rede viva de voluntários, e os limites de NAT estão
declarados. Instalador sem assinatura, SmartScreen explicado no
site; o Windows não foi rodado aqui.

A versão 1.6.28 impede que um download esperado sequestre o
tocador. Tocar em Ouvir numa obra remota entregava o tocador ao
capítulo que chegasse minutos depois, cortando outra música,
desfazendo uma pausa de propósito e deixando o último de vários
downloads vencer. Agora o capítulo só começa sozinho se nada foi
tocado, pausado, carregado de um link ou pedido desde o toque, e
nada está soando; senão o card avisa que chegou e foi verificado,
sem interromper você, e um toque em Ouvir ouve — em português e
inglês, reformulado ao trocar o idioma. Um navegador que recusa
esse play tardio não chama mais áudio verificado por hash de
inválido: a obra fica carregada e pausada e o tocador diz que um
toque começa, e avançar para um capítulo ainda a caminho diz isso,
não a linha velha do toque. E a prateleira, que sabe o codec Ogg de
cada faixa antes do toque (Vorbis ou Opus), pergunta ao navegador
antes: só um não claro recusa, "talvez" é tentado, o navegador é
nomeado como o limite com o botão de baixar à mão, links
compartilhados e tela de bloqueio incluídos, sem posição fantasma
guardada. Limite, declarado: obras da rede, suas e de pacotes não
trazem formato no status local, então nada é adivinhado ali e os
erros de mídia delas mantêm as palavras por origem. Nenhum áudio
novo; a rede opt-in segue desligada por padrão, ainda não existe
rede viva de voluntários, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; o
Windows não foi executado aqui.

A versão 1.6.29 mostra o que uma obra da rede é antes do áudio. Um
toque em Detalhes busca só o manifesto da obra — no máximo oito
detentores e oito relays, trinta segundos de parede, 1 MiB no
máximo —, provado contra o código da própria obra: descrição,
títulos dos capítulos, os tamanhos que o download vai cobrar em vez
da palavra de uma entrada de catálogo, transcrição declarada em X
de N, e a duração declarada na própria obra, recusada quando a
física diz que ela não pode conferir com o tamanho e trocada pela
medida quando o áudio chega. Nenhum campo do catálogo mudou, então
instalações antigas mantêm todos os curadores; prateleira cheia
nunca apaga áudio por curiosidade (só nesta sessão, dito na tela, e
com teto); desligado, bloqueada, ninguém servindo e respostas que
falham no hash respondem ao lado do card, em português e inglês.
Nada é buscado sem o toque. A primeira tela do aplicativo instalado
agora leva a "Rede e pacotes", a rede vazia diz o estado verdadeiro
em vez de mandar quem já conectou conectar, uma linha de
consentimento mora acima do botão, e um arquivo solto na janela não
navega o aplicativo para longe. Limites, declarados: duração
declarada é declaração, não medida; resolver nomes é relógio do
sistema operacional, então um resolvedor travado pode passar da
parede do toque pelo prazo dele. Nenhum áudio novo; a rede opt-in
segue desligada por padrão, ainda não existe rede viva de
voluntários, e os limites de NAT estão declarados. Instalador sem
assinatura, SmartScreen explicado no site; o Windows não foi
executado aqui.

A versão 1.6.30 diz o que cada capítulo guardado prova dos próprios
bytes: o codec onde a sondagem lê um (Vorbis/Opus em Ogg e WebM, a
camada MPEG — Layer II não é MP3 —, WAV, FLAC, AAC), só o contêiner
no M4A, nada até estar aqui e medido. O tocador pergunta ao navegador
só sobre isso; capítulo recusado nomeia o navegador como o limite em
português e inglês, mantém título, transcrição e download real do
arquivo, e não mexe no lugar salvo. Importação de pacote verificada
oferece "Ouvir agora" ao lado da palavra de sucesso, duplicada
também. E o manifesto provado por hash agora vence onde você age —
título, autor, licença, capítulos e tamanho no card, no tocador e no
orçamento do download automático, que debita o tamanho que chegou de
verdade, não uma entrada de catálogo que pode mentir —, enquanto obra
inteira sem a transcrição opcional volta a fazer pacote, com a falta
contada em voz alta, para a cadeia de mão em mão não quebrar no
segundo salto. Nenhum áudio novo; a rede opt-in continua desligada
por padrão, ainda não existe rede viva de voluntários, e os limites
de NAT estão declarados. Instalador sem assinatura, SmartScreen
explicado no site; o Windows não foi executado aqui.

A versão 1.6.31 trata rapidez de resposta como qualidade, medida.
Cada caminho principal e cada dado de terceiro foram cronometrados,
e o defeito era a marcação de transcrição: uma fala repetindo uma
abertura sem fecho -- dentro de todos os tetos de tamanho -- fazia os
padrões de voz, tag e override revarrerem a fala a partir de cada
repetição. Medido numa máquina de build carregada: 80.000 "<" numa
fala levavam mais de 10 s no aplicativo e mais de 20 s no tocador,
20.002 bytes de tags de voz encalhadas mais de 8 s, e no teto de
4 MiB da transcrição isso são horas -- uma transcrição armada numa
obra baixada congelaria o aplicativo que só tentou conferi-la, e o
tocador que só tentou mostrá-la. As varreduras são lineares agora, no
aplicativo, no tocador, no tocador offline (cuja versão de cache
andou junto com a correção) e nas conferências de proveniência do
acervo inicial: a mesma fala de 4 MiB fecha em cerca de um décimo de
segundo, com a mesma voz, as mesmas palavras e os mesmos vereditos,
provado contra os padrões originais como oráculo independente em
dezenas de milhares de textos adversariais. Limites honestos,
registrados em vez de vestidos de rápido: a sonda de áudio ainda não
tem teto de tamanho próprio (linear, ilimitada), a lista da rede
ainda não tem teto de cards (2.000 obras sintéticas mediram cerca de
6 s para desenhar com CPU limitada a 4x -- ninguém encontra isso
hoje, porque ainda não existe rede viva de voluntários, e é a próxima
fila), a busca de transcrição no backend refaz a dobra a cada
consulta, e sincronizar com um par real e a vazão de Range HTTP não
foram cronometrados nesta rodada. Nenhum áudio novo; a rede opt-in
segue desligada por padrão, e os limites de NAT são declarados.
Instalador sem assinatura, SmartScreen explicado no site; o Windows
não foi executado aqui.

A versão 1.6.32 mantém a rapidez medida onde a rede cresce. Os cards
da rede não tinham teto: um catálogo legal cheio (2.000 obras
sintéticas, Chromium real a 360 px, CPU 4x) levava cerca de 2,9 s
para desenhar e segundos por tecla da busca, cada atualização
durante um download repintava tudo, campos nos tetos do backend
ficavam inteiros no card, e 200 títulos de capítulo ocupavam 23
telas de celular. Agora os cards desenham em páginas de 60 por grupo
com um Mostrar mais que diz quanto está na tela, totais verdadeiros
nos títulos e a busca vendo todas as obras; a chave de repintura
guarda o fato de haver par e a forma do download, e o número de
blocos se atualiza no lugar; digitar espera 150 ms de pausa; campos
de estranhos recolhem no card com o texto inteiro ainda na página;
listas longas de capítulos recolhem atrás da contagem; páginas de
transcrição são 250 com o total verdadeiro dito. Medido no mesmo
arreio carregado: 2.000 obras 2.871->157 ms, tecla 8.067->17 ms, 500
obras de campos máximos 30.780->114 ms. JSON profundo é entrada
inválida, não quebra: um datagrama de rede local de colchetes
aninhados podia matar a descoberta da sessão e um arquivo de estado
fundo podia impedir o aplicativo de abrir; cada porta JSON de
terceiro agora recusa aninhamento hostil de forma limpa. A sonda de
áudio tem tetos: acima dos 512 MB de um capítulo, pelo nome, e WAV
acima de 4.096 chunks de topo recusado (o não visto não é confiado),
então 500.000 chunks vazios custam milissegundos. A dobra de
transcrição está cerca de 1,8x com o mesmo resultado provado contra
a original. Limites honestos: as obras são sintéticas e rotuladas --
ainda não existe rede viva de voluntários; transcrições muito
grandes do tocador offline e a lista de curadores ainda não têm teto
de página; sincronizar com par real não foi cronometrado. Nenhum
áudio novo; a rede opt-in segue desligada por padrão, e os limites
de NAT estão declarados. Instalador sem assinatura, SmartScreen
explicado no site; o Windows não foi executado aqui.

A versão 1.6.33 diz os limites e as esperas em voz alta. O tocador
offline desenhava a transcrição inteira de uma vez: 5.000 trechos
sintéticos em Chromium headless a 360 px, CPU 4x (celular barato
rotulado) levavam 1.757 ms e cerca de 1.009 telas de celular, segundos
por tecla. Agora ele desenha 250 trechos, o teto do tocador da
prateleira, com o total verdadeiro dito e a busca vendo todos os
trechos (132 ms; o último trecho ainda achado pela palavra rara);
digitar ganha a mesma pausa de 150 ms. Obra local acima do teto de
pacote que o próprio aplicativo manda não ganha botão que só recusaria
depois do toque: o card diz os dois tamanhos, que a obra continua
ouvível, e os caminhos reais que restam, sem prometer pacote fatiado;
backend antigo ou sem sentido mantém o card antigo. Importar um pacote
era uma frase parada, e só conferir 64 MiB mediu 1,0-2,0 s em máquina
carregada: a barra agora numera só os bytes reais enviados, conferir e
guardar fica indeterminado porque o aplicativo não expõe essa fase, e
cancelar tem palavras por fase — corpo interrompido descartado, pacote
já enviado ainda pode entrar. Download ainda sem total diz que está
procurando quem guarda a obra, não 0/0. Limites honestos: ainda não há
rede viva de voluntários, então a fase de procura e catálogos grandes
são sintéticos e rotulados; um pacote ainda fica inteiro na memória sob
o teto declarado de 512 MB; a lista de curadores ainda não tem teto de
página; sincronização com par real não foi cronometrada. Nenhum áudio
novo; a rede opt-in continua desligada por padrão, e os limites de NAT
estão declarados. Instalador sem assinatura, SmartScreen explicado no
site; Windows não foi executado aqui.

A versão 1.6.34 deixa você parar de esperar e guarda a chegada. A
única porta de saída de uma espera de Ouvir remoto era cancelar o
próprio download: "Parar de esperar" agora aposenta só a espera — o
loop de sondagem por token, o pedido lembrado descartado, o download
e o tocador intocados, o foco de volta no Ouvir. O pedido fica
lembrado só neste aparelho, com teto de 20, armazenamento corrompido
ou hostil descartado linha a linha, então fechar a página no meio da
espera não apaga mais o pedido: a obra que chega vira um aviso
nomeado e fechável que fica de pé por sondagens, troca de idioma e
recarregar a página, nunca som sem um toque seu, e obra removida, que
deixou de ser ouvível ou cujo download falhou ou foi cancelado leva o
pedido junto. As linhas de curadores e de obras bloqueadas ganham por
fim o teto dos cards: 2.000 curadores sintéticos em Chromium headless
a 360 px, CPU 4x (celular barato rotulado) levavam 2.186 ms e uma
página de uns 293.000 px por repintura, 372 ms agora em páginas de 60
com os totais verdadeiros, o último curador achado pela busca em
113 ms porque a busca agora vê todos os curadores e obras bloqueadas,
sem estouro a 360 px. Limites honestos: ainda não há rede viva de
voluntários, então esperas, chegadas e listas grandes são simulações
rotuladas; o pedido lembrado mora só no armazenamento deste
navegador, com teto de 20, e uma busca que acha só um curador ainda
pode mostrar a linha de nenhuma obra acima das linhas; sincronização
com par real não foi cronometrada. Nenhum áudio novo; a rede opt-in
continua desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; Windows
não foi executado aqui.

A versão 1.6.35 faz a busca da rede dizer a verdade e põe a obra
importada onde a palavra aponta. A busca vê obras, curadores e obras
bloqueadas desde que as linhas ganharam teto, mas só as obras falavam:
uma busca que achava só um curador anunciava nenhuma obra da rede com
esse nome por cima da linha que tinha achado, a contagem nunca
mencionava curadores nem obras bloqueadas, e com zero obras a caixa
ficava escondida mesmo havendo linhas para buscar. As palavras de
nada-encontrado agora ficam só quando nada foi encontrado em lugar
nenhum, a contagem nomeia cada lista que existe, zeros incluídos, e a
caixa aparece para qualquer linha buscável. Um pacote importado sob
uma busca ativa, ou depois da página de 60, ficava escondido sob
"pronta para ouvir na lista acima": o sucesso agora limpa a busca e
abre o grupo da obra o bastante para contê-la, e um arquivo recusado
por grande demais limpa o campo, então escolher de novo responde de
novo. Exportar para de recomprimir áudio já comprimido — 26.214.400
bytes sintéticos incompressíveis (rotulado, máquina carregada, melhor
de três) levaram 3.262 ms comprimidos e 187 ms armazenados, o arquivo
armazenado não maior, o texto continua comprimido, e o importador
anterior leu o pacote novo idêntico em conteúdo; WAV sem compressão
agora vira pacote do tamanho do WAV, como a interface já prometia.
Limites honestos: ainda não há rede viva de voluntários, então listas
grandes são simulações rotuladas; uma importação ainda não tem prévia
nem consentimento — um pacotinho pode materializar centenas de
megabytes dentro dos tetos declarados, e obras não fixadas removidas
para caber ainda não são nomeadas — e remover outra obra durante uma
importação ainda pode terminá-la com uma palavra falsa de falta de
espaço; as duas são fatias nomeadas, não corrigidas aqui. Nenhum áudio
novo; a rede opt-in continua desligada por padrão, e os limites de NAT
estão declarados. Instalador sem assinatura, SmartScreen explicado no
site; Windows não foi executado aqui.

A versão 1.6.36 faz um pacote perguntar antes de pousar. Escolher o
arquivo só mostra uma prévia: estrutura, tetos e tamanhos provados
pelos cabeçalhos antes de descompactar qualquer coisa — a obra medida
por referência, então um zip pequeno repetindo um bloco aparece no
tamanho que materializaria (um pacote sintético rotulado de 1.866
bytes virando 394 MB foi pré-visualizado em cerca de 0,6-0,8 s numa
máquina carregada, sem descompactar nada; um pacote normal de 26 MB,
em cerca de 0,1 s) — capítulos, transcrição, duplicada ou parcial
(a duplicada é re-conferida por hash, então uma cópia corrompida do
mesmo tamanho nunca é "já completa"), o espaço pedido, e exatamente
quais obras não fixadas sairiam para caber, ou que não cabe. Nada é
guardado nem podado, e a prévia honestamente não promete os hashes
dos blocos nem o áudio, que a importação continua provando. Um token
de consentimento da sessão liga o SHA-256 do arquivo aos despejos
nomeados: a importação despeja um subconjunto deles ou recusa inteira
se a prateleira mudou ou o arquivo foi trocado, e uma interface
antiga em cache, sem prévia, só guarda o que cabe sem despejar
ninguém. A prateleira pública offline agora nomeia a conexão em vez
de acusar o arquivo, a retomada hostil ganha teto de leitura e se
autocura (3,1 MB / 60.000 chaves sintéticas: 282-501 ms por poll para
menos de 1 ms), e o temporizador é monotônico, então um relógio
corrigido não o estica. Limites honestos: ainda não há rede viva de
voluntários, então listas grandes e prateleiras cheias são sintéticas
rotuladas; o arquivo do pacote viaja duas vezes em loopback (prévia,
depois importação), o temporário fica fora da conta da prateleira sob
o teto do arquivo e é sempre apagado, uma corrida estreita ainda pode
terminar uma importação consentida com uma palavra de sem-espaço
depois dos despejos consentidos, remover outra obra durante uma
importação ainda pode render um sem-espaço falso, uma obra longa
ainda não tem lista de capítulos tocável, e o site público continua
servindo a 1.6.34 enquanto o espelho espera uma decisão — esta versão
está na branch main. Sem áudio novo; a rede opcional continua
desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; o Windows
não foi rodado aqui.

A versão 1.6.37 dá à obra longa uma porta para os capítulos, no
tocador. Uma folha como a da transcrição lista os títulos pela rota
de detalhes que já existia — só quando o manifesto está provado
neste aparelho, então abrir a lista não liga para ninguém —, números
quando não há títulos, o capítulo ouvido marcado, botão só para o
capítulo que o backend nomeou completo e provado por hash, linha
simples e honesta para o que ainda viaja, sessenta linhas numa
janela ao redor da escuta com os totais verdadeiros, títulos hostis
só por textContent e limitados, e o foco do teclado guardado quando
um capítulo pousa no meio do download. O toque não grava lugar salvo
por conta própria. Remover agora pergunta quando a cópia pode ser a
única aqui (um pacote, ou um catálogo que envelheceu) e nomeia o
pacote, não um catálogo em que a obra não está; bloquear não apaga
mais o lugar salvo. O formulário de colocar áudio mantém autor e
licença para o próximo arquivo e diz com clareza que título e autor
ficam como estão. A seta direita pula os 30 segundos do botão, e a
borda dos campos passa de 3:1 nos dois temas. Limites honestos:
ainda não existe rede viva de voluntários, então listas grandes são
sintéticas, rotuladas; o espaço em disco continua invisível, o
download automático continua nascendo fixado e um download continua
reservando os blocos antes da cópia que toca — a próxima fatia
nomeada, não escondida aqui; recuperar o lugar anterior a um passo
acidental é fatia própria; o site público continua servindo a 1.6.34
enquanto o espelho espera uma decisão — esta versão está no branch
main. Sem áudio novo; a rede opt-in continua desligada por padrão, e
os limites de NAT estão declarados. Instalador sem assinatura, com o
SmartScreen explicado em português simples no site; o Windows não
foi rodado aqui.

A versão 1.6.38 põe o disco à vista, e obra automática não trava mais
a prateleira. O status carrega os números do próprio teto — blocos e
manifestos guardados mais as cópias que tocam, o espaço reservado
para o que está chegando nomeado à parte, e o limite — do total em
cache da conta compartilhada, nunca varrendo o disco a cada
consulta, e o painel da rede diz quanto você usa, nos dois idiomas;
aplicativo antigo não diz nada. Obra que chega sozinha de curador que
você segue nasce não fixada: fixar continua sendo gesto seu, quem já
estava fixada continua, e obra que você removeu ou cancelou é
reperguntada na porta do download. A obra de que o tocador pediu um
capítulo por último nunca sai para abrir espaço com o programa
aberto, reperguntada sob as travas para o toque no meio da poda
vencer, sem fixação fingida no seu nome — e capítulo que não tocou
devolve esse abrigo. Manuais e READMEs param de prometer pacote de
celular para celular: o celular ainda não faz nem abre pacote, e o
cartão do celular diz onde o .zip que chega por mensagem abre. O
card da prateleira mostra o tamanho da faixa ao lado da duração,
antes de o toque custar qualquer coisa num plano pré-pago. A caixa
de diretório recusa em palavras arquivo acima de 3 MiB antes de
ler, e limpa o campo em todo caminho. Limites honestos: ainda não
existe rede viva de voluntários, então chegadas de curador são
sintéticas, rotuladas; obras automáticas fixadas por versões antigas
seguem fixadas até você desafixar; o abrigo cobre só a última obra
pedida, neste processo; despejo fora da prévia de pacote continua
silencioso; um download continua reservando os blocos antes da cópia
que toca e pode falhar depois de baixar tudo — a próxima fatia
nomeada; ainda não existe porta de arquivo no navegador do celular;
o site público continua servindo a 1.6.34 enquanto o espelho espera
uma decisão — esta versão está no branch main, e o instalador dela
ainda não é o download do site. Sem áudio novo; a rede opt-in
continua desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, com o SmartScreen explicado em português
simples no site; o Windows não foi rodado aqui, e o reteste do autor
no Windows 11 é a prova final.

A versão 1.6.39 nunca deixa um download falhar depois de baixar
tudo, e uma rede ruim diz a verdade a tempo. Uma reserva só, antes
do primeiro bloco, guarda agora os blocos que faltam e a cópia que
toca juntos: obra que não cabe inteira — mesmo depois das obras não
fixadas que podem sair — é recusada com zero bytes baixados, sem
despejar ninguém, com os dois tamanhos nomeados em português e
inglês; o capítulo que chega cedo toca dentro do espaço que o
próprio download guarda; as transcrições continuam pedindo o
espaço delas, então palavra nunca é o motivo de o áudio falhar; e
manifesto cujo tamanho mente é nomeado tamanho mentiroso, não mais
vestido de prateleira cheia. Nomes duplicados de pacote hostil são
contados numa passagem linear só, com recusa limitada e as mesmas
rejeições. No site público e no tocador offline, a rede continua
sendo perguntada primeiro, mas tem três segundos quando já existe
cópia guardada: conexão pendurada abre a cópia da última visita em
vez de página em branco, a busca nunca é abortada, então resposta
atrasada ainda atualiza a cópia, erro transitório de gateway serve
a cópia enquanto arquivo tirado continua tirado, a primeira visita
espera inteira, e gravar o cache não segura mais a página. Sem
internet é dito uma vez na prateleira pública, só quando o
navegador prova, sem nada desabilitado. Doze segundos de espera sem
interrupção trocam "alguns segundos" pela verdade — a conexão está
muito lenta ou caiu, seu lugar está guardado, o remédio nomeado — o
áudio nunca se recarrega sozinho, e o temporizador para dormir
congela no silêncio do carregamento. Limites honestos: ainda não
existe rede viva de voluntários, então os pares são sintéticos,
rotulados; o teto da prateleira conta blocos mais a cópia que toca,
então obra acima de cerca de 1 GB agora é recusada na porta, em vez
de depois do download; obra grande de um par só ainda pode bater no
teto de pedidos daquele par e parar com uma frase que culpa a
ausência — achado neste ciclo, nomeado, e a próxima fatia, não
escondido aqui; conexão lenta demais para fechar um bloco continua
sem progresso; sincronizar ainda pode demorar sem uma palavra na
tela; o prazo é de cabeçalhos, corpo gotejante depois disso é do
navegador; o site público continua servindo a 1.6.34 enquanto o
espelho espera uma decisão — esta versão está no branch main, e o
instalador dela ainda não é o download do site. Sem áudio novo; a
rede opt-in continua desligada por padrão, e os limites de NAT
estão declarados. Instalador sem assinatura, com o SmartScreen
explicado em português simples no site; o Windows não foi rodado
aqui, e o reteste do autor no Windows 11 é a prova final.

A versão 1.6.40 nunca chama aparelho ocupado de ninguém, e
sincronizar deixa de ser silêncio. Nosso próprio teto antiabuso é
de 240 pedidos por minuto, então obra acima de cerca de 60 MiB de
um par só sempre batia num pedido de pausa — e o card dizia que
nenhum aparelho estava servindo, sobre um aparelho ligado e
servindo. Agora 429 e 503 (nunca prateleira desligada) querem dizer
"ocupado, espere": o cliente espera de forma cancelável, o
Retry-After do próprio servidor quando é uma contagem simples e sã
de segundos e um recuo que dobra nos outros casos, toda espera
presa entre 1 e 90 segundos, no máximo oito esperas e oito minutos
por bloco, e então pede à mesma fonte só o que falta. Fonte livre
nunca fica atrás de fonte ocupada, palavra opcional nunca espera,
download automático espera uma vez por bloco para não fazer a
rodada de sincronização de refém, e o fim, se o aparelho continuar
ocupado, diz isso em português e inglês, com o que já chegou
guardado. Os servidores nomeiam a própria pausa; o teto em si nunca
afrouxa. Sincronizar está à vista: o botão diz que está
sincronizando e a linha diz que uma rodada pode levar minutos numa
rede lenta, a última rodada carrega a data quando não foi hoje e
diz com clareza quando nenhum aparelho respondeu — um carimbo
sozinho lia como sucesso atrás de NAT fechado — e aparelho que
nunca sincronizou não finge mais trabalho. Um status que nunca
responde não congela mais o poll de uma aba para sempre (prazo
folgado de 15 segundos), e soluço transitório mantém a última tela
com a idade nomeada, em vez de acusar a instalação.
Limites honestos: ainda não existe rede viva de voluntários, então
os pares são sintéticos ou loopback, rotulados; a rodada de
sincronização ainda não tem orçamento de parede e o download
automático ainda mora dentro da trava dela — agora visível, ainda
não limitado, e a próxima fatia; relógio errado do aparelho ainda
esvazia a rede sem uma palavra; a intenção de um download ainda não
sobrevive a fechar o aplicativo; conexão lenta demais para fechar
um bloco continua sem progresso e ainda culpa a ausência; o status
de prateleira cheia mediu cerca de 0,2 segundo por poll aqui, e o
cache dele precisa de prova de equivalência antes de existir; o
celular ainda não abre pacote nem arquivo local; o site público
continua servindo a 1.6.34 enquanto o espelho espera uma decisão —
esta versão está no branch main, e o instalador dela ainda não é o
download do site. Sem áudio novo; a rede opt-in continua desligada
por padrão, e os limites de NAT estão declarados. Instalador sem
assinatura, com o SmartScreen explicado em português simples no
site; o Windows não foi rodado aqui, e o reteste do autor no
Windows 11 é a prova final.

A versão 1.6.41 termina a sincronização pelo relógio e para de
punir o livro grande. Uma rodada de conversa entre aparelhos tem
orçamento de parede de três minutos (a descoberta com teto
primeiro, um aparelho no máximo metade da rodada, prazos encolhidos
para caber); quem o relógio cortou mantém a vez gasta, mas não
ganha falha, e quem nunca foi alcançado é o primeiro da próxima.
O áudio de quem você segue viaja depois do carimbo, fora da trava
da sincronização e com a trava própria, e o relógio periódico abre
rodadas em vez de esperar dentro de uma: uma sessão não começa obra
nova depois da parede dela, obra sem progresso verificado por três
minutos é adiada e o cartão diz isso nas duas línguas (blocos
verificados e a pausa de quem está ocupado renovam a parede), e
obra que falhou espera, dobrando, antes de o caminho automático
pedir de novo. Download que você pediu não tem nenhuma dessas
paredes. As contas de espaço antes de um download ou da prévia de
um pacote liam a identidade da obra por capítulo e extensão,
refazendo a impressão digital do manifesto inteiro a cada vez: um
livro sintético de 180 partes pagava minutos antes de uma palavra,
agora cerca de dois décimos de segundo sob carga, os mesmos
números com a identidade lida exatamente uma vez. Os botões de
capítulo da transcrição rolam na caixa própria com teto e o botão
ativo à vista, e o "Continuar ouvindo" mede o livro, não o
capítulo: durações medidas completas dão o todo exato; sem elas, a
barra conta capítulos e não inventa horas.
Limites honestos: ainda não existe rede viva de voluntários, então
os pares são sintéticos ou locais, rotulados; relógio errado do
aparelho ainda esvazia a rede sem uma palavra; a intenção de um
download ainda não sobrevive a fechar o aplicativo; conexão lenta
demais para fechar um bloco ainda não avança; a transcrição ainda
mostra as primeiras 250 falas sem busca, então acompanhar um
capítulo longo além delas é a próxima fatia; livro acima de uns
512 MB ainda não tem estrada de pacote para outro aparelho; as
durações ainda são remedidas a cada abertura; o celular ainda não
abre pacote nem arquivo local; o site público ainda serve a 1.6.34
enquanto o espelho dele espera uma decisão — esta versão está no
ramo principal, e o instalador dela ainda não é o download do site.
Sem áudio novo; a rede opcional continua desligada por padrão, e os
limites de NAT estão declarados. Instalador sem assinatura,
SmartScreen explicado no site; o Windows não foi rodado aqui, e o
reteste do autor no Windows 11 é a prova final.

A versão 1.6.42 nomeia o relógio errado e mantém visível o trabalho
de uma conexão ruim. Um relógio errado por mais de uma hora, mais ou
menos, esvaziava a rede em silêncio: todo anúncio honesto recusado,
nenhuma palavra em lugar nenhum. A janela de aceitação não se move —
recusa continua recusa —, mas um anúncio válido em tudo menos na
hora, conferido pelo validador real no momento dele, vira evidência,
e pelo menos três identidades assinadas distintas, por pelo menos
dois canais distintos, concordando mais ou menos num momento só,
ganham uma frase simples no card da rede, atrasado ou adiantado, com
o que conferir. Um aparelho sozinho fabricando identidades nunca
acusa, arquivo de diretório nunca é evidência, a evidência decai num
relógio monotônico e é rejulgada a cada status, então relógio
corrigido para de ser acusado, direções em conflito não dizem nada,
e as conferências de assinatura das recusas têm orçamento por canal
e no total. Fechar o aplicativo no meio de um download não apaga
mais o download: o card diz quantos blocos de quantos já estão aqui,
com a porcentagem, o botão vira "Continuar o download", e esses
blocos podem ser removidos no mesmo card, com confirmação nomeando
os blocos — blocos que outra obra usa ficam. Parciais abandonados
podiam travar a prateleira inteira sem porta nenhuma; agora há uma.
Os capítulos tocáveis leem-se em faixas ("1 a 179") em vez de uma
parede de números, e toda contagem de blocos leva porcentagem com
piso, nunca 100 antes de inteiro, nunca estimativa inventada.
Limites honestos: ainda não existe rede viva de voluntários, então
os pares são sintéticos ou de loopback, rotulados; a intenção do
download em si ainda não persiste — nada retoma sozinho depois de
fechar, uma queda passageira ainda encerra o download manual,
downloads simultâneos não têm fila, e uma conexão lenta demais para
fechar um bloco (uns 35 kbit/s para os nossos blocos, bem mais para
os maiores de terceiro) continua sem progresso e culpando a
ausência; essa fatia está desenhada, não entregue. Com um canal só
alcançável, o aviso de relógio pode nunca aparecer. A transcrição
ainda mostra as primeiras 250 falas sem busca; livro acima de uns
512 MB continua sem estrada de pacote; o celular ainda não abre
pacote nem arquivo local; o site público continua servindo a 1.6.34
enquanto o espelho espera uma decisão — esta versão está no branch
main, e o instalador dela ainda não é o download do site. Sem áudio
novo; a rede opt-in continua desligada por padrão, e os limites de
NAT estão declarados. Instalador sem assinatura, com o SmartScreen
explicado em português simples no site; o Windows não foi rodado
aqui, e o reteste do autor no Windows 11 é a prova final.

A versão 1.6.43 lembra um pedido de download e recebe de volta quem
retorna depois de uma semana. Pedir para baixar uma obra agora é uma
intenção lembrada, guardada neste aparelho: fechar o aplicativo não
apaga o pedido, e pedir com a rede desligada também fica lembrado,
não recusado. Um download roda de cada vez e o resto espera numa
fila, para a conexão ruim não derrubar todos juntos. Uma queda
passageira tenta de novo sozinha, com espera guardada que começa em
30 segundos e dobra até 6 horas, e progresso verificado zera essa
espera. Pausar não é cancelar, cancelar sempre vence, parcial velho
nunca ressuscita sozinho, e o lado automático nunca baixa obra
pedida ou pausada, nem despeja sem consentimento. Com a rede
desligada nada disca — inclusive transcrições e a troca entre
fontes, corrigido na revisão. O card diz, em português e em inglês,
se a obra está na fila, se a rede está desligada, quando vem a
próxima tentativa, se está pausado, sem espaço ou parado. Voltar
depois de uma semana ganhou as portas: o Continuar ouvindo mostra a
lista inteira a pedido ("mostrar todos os N"), com o quando em cada
linha — hoje, ontem, há N dias; a ordem "Chegaram por último", com
selo de chegada por até 14 dias, contados de quando este aparelho
viu a obra pela primeira vez; e uma ponte entre as duas buscas, a da
prateleira e a da rede.
Limites honestos: ainda não existe rede viva de voluntários, então
os pares são sintéticos ou de loopback, rotulados; pedido cuja obra
some do catálogo ainda não tem card próprio. O site público continua
servindo a 1.6.34 enquanto o espelho espera a decisão do autor —
esta versão está no branch main, e o instalador 1.6.43 dela ainda
não está exposto como download ao vivo do site. Sem áudio novo; a
rede opt-in continua desligada por padrão, e os limites de NAT estão
declarados. Instalador sem assinatura, com o SmartScreen explicado
em português simples no site; o Windows não foi rodado aqui, e o
reteste do autor no Windows 11 é a prova final.

A versão 1.6.44 guarda a memória da pessoa no aplicativo, não na
origem do navegador. No aplicativo instalado, os lugares de escuta
moram na pasta de dados do próprio VOX, atrás do mesmo portão local
de toda mudança: abrir em outra porta, ou trocar de navegador ou de
perfil no mesmo aparelho, não faz mais o "Continuar ouvindo" sumir,
e os lugares guardados pelas versões anteriores são trazidos
sozinhos na primeira abertura — a palavra mais nova por obra,
lápides para o que foi removido, sem efeito ao repetir. Nada disso
sai do aparelho: não entra na rede, em catálogo nem em pacote. No
site público não há aplicativo, então os lugares ficam naquele
navegador, como antes. A linha cujo capítulo salvo ainda não está
aqui diz isso e segura o lugar até a pessoa escolher um capítulo.
A revisão cética corrigiu furos reais antes de publicar: números
hostis e substitutos inválidos num arquivo editado à mão podiam
parar o serviço ou envenenar toda resposta, uma aba velha podia
vencer a escuta mais nova, duas aberturas dividindo a pasta de dados
podiam apagar os lugares uma da outra, escrita malformada respondia
sucesso largando o lugar, e disco que recusa vazava um caminho
local. Acessibilidade, dos clientes ocultos: os botões carregam o
título da obra no rótulo, o foco sobrevive às repinturas em vez de
cair no corpo da página, as regiões vivas falam só quando algo muda
(endereços saíram delas), "Apagar todo o histórico" apaga todos os
lugares num gesto só num aparelho compartilhado, e a barra do
tocador é uma região nomeada que nunca fica mais alta que a tela.
Uma recusa do portão (403) agora drena antes uma parte limitada do
corpo não lido, para a recusa em palavras simples chegar a quem
pediu, em vez de um cano quebrado. Limites honestos: ainda não
existe rede viva de voluntários, então os pares são sintéticos ou
de loopback, rotulados; as lápides têm teto de 200, então uma cópia
muito velha pode ressuscitar uma remoção muito velha; velocidade e
idioma seguem no navegador; chegar ao tocador pelo teclado ainda
leva muitos Tabs (um atalho está desenhado, não publicado); pedido
cuja obra some do catálogo ainda não tem card próprio. Sem áudio
novo; a rede opt-in continua desligada por padrão, e os limites de
NAT estão declarados. Instalador sem assinatura, com o SmartScreen
explicado em português simples no site; o Windows não foi rodado
aqui, e o reteste do autor no Windows 11 é a prova final.

A versão 1.6.45 põe o tocador a um atalho de distância, dá um card
a todo pedido de download e para de cobrar duas vezes do celular
barato. O ciclo 52 mediu 117 Tabs do card tocando até o Pausar num
Chromium real, e a mesma estrada de volta: Alt+P agora alterna
entre onde a pessoa está e o Tocar/Pausar — campos de texto,
AltGr, tecla segurada e letras soltas intactos, card redesenhado
pela atualização encontrado de novo, nunca o corpo da página —, um
segundo link de salto ensina o atalho sem sujar o endereço, o
tocador ganha um título escondido e o link antigo da prateleira
para de derrubar o foco. Pedido de download cuja obra saiu dos
catálogos conhecidos (edição nova sem ela, catálogo despejado,
curador bloqueado depois, pedido antigo) não tinha card: sem
pausar, sem cancelar, mas contando no teto e tentando de novo. O
aplicativo agora guarda um retrato limitado e saneado da fonte,
tirado no toque — manifesto provado primeiro, depois a entrada do
catálogo, nunca inventado, nunca aceito do cliente, nunca saindo
deste aparelho — e o estado carrega os pedidos esperando com um
motivo fechado, uma passagem de catálogo só pelos ids que faltam,
para a tela mostrá-los com as portas reais de pausar, continuar e
cancelar nos dois idiomas; aplicativo antigo volta à tela de
antes. Clientes ocultos num celular barato mediram a primeira
visita nos bytes publicados: a instalação do trabalhador offline
forçava recarregar a casca inteira que a página acabara de baixar
(~272 KiB gzip onde ~130 bastavam), lista da prateleira que
falhava exigia recarregar a página inteira, e a lista não tinha
limite declarado. A instalação agora reusa o cache HTTP do
navegador (a rede primeiro continua substituindo tudo na próxima
visita com internet; mesmo nome de cache, sem conta de despejo), o
erro carrega uma porta "Tentar de novo" que busca só a lista, e a
lista é limitada antes de ser acreditada. Limites honestos: ainda
não existe rede viva de voluntários, então os pares são sintéticos
ou de loopback, rotulados; a música da prateleira em si continua
pesada para conexão fraca (uma versão leve está desenhada, não
publicada); o Alt+P ser livre em todo navegador é expectativa
fundamentada, não medição. Sem áudio novo; a rede opt-in continua
desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, com o SmartScreen explicado em
português simples no site; o Windows não foi rodado aqui, e o
reteste do autor no Windows 11 é a prova final.

A versão 1.6.46 dá a prateleira também a quem tem internet fraca,
e faz a primeira visita dizer a verdade. Vinte e oito das trinta
faixas agora carregam uma versão leve em Opus a uns 40 kbit/s ao
lado da original (43.985.324 bytes de arquivos leves; a prateleira
que a pessoa de fato ouve cai de 127.519.373 para 45.763.289
bytes, 35,9%, e as 30 faixas se sustentam a 50 kbit/s por
aritmética sobre os bytes reais, sintético e rotulado). As duas
gravações brasileiras já eram de 36-38 kbit/s, então uma versão
leve seria maior; elas simplesmente tocam. O catálogo assinado
continua prendendo só as originais; as leves são presas pelo
próprio SHA-256 na lista do site e nunca são ditas assinadas, e o
construtor é reprodutível e recusa original divergente. A escolha
fica à vista, acima da prateleira — Qualidade, ou Leve (internet
fraca): navegador que relata conexão fraca ou economia de dados
começa leve, dito como estimativa dele; o toque da própria pessoa
fica guardado no aparelho e vence tudo; o selo precifica o arquivo
que vai tocar; os dois downloads mantêm nome e tamanho próprios;
trocar no meio da faixa troca só o arquivo, no mesmo segundo;
arquivo leve que não chega é nomeado, nunca trocado em silêncio
pelo original pesado; áudio, leve ou não, nunca entra no cache da
casca offline. O aplicativo instalado e a cópia em arquivo não têm
o controle e sempre tocam o original local: as leves não viajam
no instalador nem no pacote Python. Clientes ocultos na primeira
visita acharam a página vendendo uma rede povoada que não existe;
agora ela diz que a rede liga aparelhos que têm o VOX, ainda sem
multidão, nomeia o requisito Windows 10/11 de 64 bits e a resposta
para Mac/Linux/celular, avisa do aviso do navegador antes do
SmartScreen, nota as maiúsculas do hash, diz que a atualização é
manual e instalada por cima, e link compartilhado carrega título e
descrição. O orçamento da casca offline foi pago em bytes, não
dispensado: 523.927 de 524.288. Limites honestos: ainda não existe
rede viva de voluntários; navegador com Vorbis mas sem Opus recebe
o erro honesto, não uma troca silenciosa; música a 40 kbit/s é uma
troca real de qualidade, escolhida à vista. A rede opt-in continua
desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, com o SmartScreen explicado em
português simples no site; o Windows não foi rodado aqui, e o
reteste do autor no Windows 11 é a prova final.

A versão 1.6.47 impede a próxima faixa de gastar um plano pré-pago
e põe a confiança ao alcance. Só no site público — nunca numa cópia
local ou em arquivo —, uma faixa que termina com a economia de
dados ligada ou com a estimativa slow-2g/2g/3g do navegador, lida
ao vivo no fim da faixa, não começa mais a próxima sem um gesto seu:
nada é baixado, a linha do próprio tocador diz o porquê em português
ou inglês e nomeia o botão de próxima faixa, e um toque anda pela
mesma fila. Escolher a qualidade na mão nunca reativa a corrente
silenciosa, porque escolher o arquivo de uma faixa que você tocou
não é consentir com uma fila sem ninguém olhando. A casca offline
para de guardar o ícone de instalação de 512 pixels que a página
nunca mostra (o manifesto continua declarando; instalar é um ato
online), então a casca fica em 518.724 bytes brutos de 524.288 mesmo
com os acréscimos desta versão. Um rodapé pequeno agora diz com
clareza que o VOX é grátis, sem conta e sem rastreamento, e liga o
código-fonte, o manual no seu idioma e a licença MIT — links exatos
e nomeados que você pode escolher abrir, nunca um pedido que a
página faz; o aplicativo instalado também mantém o rodapé. O manual
também para de prometer uma retomada que o tocador não faz, e nomeia
com honestidade que o navegador pode apagar os lugares guardados do
site. Limites honestos: ainda não existe rede viva de voluntários; a
estimativa de conexão é do navegador, não medida aqui num celular ou
plano real; todo o áudio é domínio público integral ou CC0. A rede
opt-in continua desligada por padrão, e os limites de NAT estão
declarados. Instalador sem assinatura, com o SmartScreen explicado
em português simples no site; o Windows não foi rodado aqui, e o
reteste do autor no Windows 11 é a prova final.

A versão 1.6.48 deixa o lugar esperando por você, e para de vender
a página a quem já ouve. Abrir o site ou o aplicativo instalado
agora encontra o lugar salvo válido mais recente — uma faixa da
prateleira, ou no aplicativo um livro da rede e capítulo que estão
de verdade neste computador — pausado no tocador, nomeado, no
segundo dele, sem pedir nenhum arquivo de áudio até um toque
retomar; um link compartilhado sempre vence, nada salvo fica
exatamente como antes, e órfãos, capítulos viajando ou recusados e
o quase terminado são pulados. No site público, quem tem um lugar
salvo válido ganha o topo compacto do aplicativo instalado (medido
em 360px: Continuar de 871 para 436px, a primeira linha na primeira
tela), e a única linha honesta de offline agora fica antes do
Continuar, não depois da promessa dele. Ouvido e olho ganham as
correções baratas também: velocidade 0,5×, foco pálido dentro do
tocador escuro, o rótulo Tocar/Pausar como único estado que o leitor
de tela ouve, e um relógio que só escreve quando o segundo visível
muda. A casca offline tem 523.109 bytes crus de 524.288. Limites
honestos: ainda não há rede viva de voluntários; os volumes ainda
diferem entre gravações (medido, nomeado, fatia própria — não
nivelado aqui); nenhum leitor de tela, celular ou sol reais foram
observados; todo áudio é domínio público pleno ou CC0. A rede
opt-in continua desligada por padrão, e os limites de NAT estão
declarados. Instalador sem assinatura, SmartScreen explicado no
site; o Windows não foi executado aqui, e o reteste do autor no
Windows 11 é a prova final.

A versão 1.6.49 faz toda recusa do servidor do tocador ser
legível. A porta /api/rede já drenava o corpo não lido antes de
recusar (ciclo 54), mas as recusas do próprio servidor do
tocador -- um Host que não é deste aparelho, a porta de saída
sem o cabeçalho, um caminho POST desconhecido -- respondiam e
fechavam com o corpo sem ler, então o TCP derrubava a conexão
enquanto quem chamava ainda enviava, e a pessoa via um cano
quebrado em vez da recusa em palavras simples. Era a falha que
voltava no CI do GitHub no teste da porta dos pacotes (rodadas
de 2026-12-19 e 2026-12-24, sempre esse teste): quem envia
rápido no aparelho local termina antes da queda, uma máquina
carregada não. Reproduzido de forma determinística com um corpo
lento de 2 MB; as três recusas agora drenam primeiro uma parte
limitada do corpo (8 MiB, o mesmo teto da porta da API), com
testes de regressão que falham no código antigo. Este ciclo
também verifica o trabalho que chegou de outra frente (PRs
#7-#11, já mergeados): o CI do GitHub daquela cabeça está
verde, `cypheraudio --version` responde, e a nova construção
reprodutível do .pyz roda e reconstrói byte a byte. Um oráculo
de teste foi corrigido, não o produto: o ffprobe 9.x estima a
duração de ADTS cru pelo bitrate do primeiro quadro (um arquivo
de 65 s "media" 123 s), então as partes fatiadas agora são
julgadas pelas amostras decodificadas, que provam exatamente
20,016 s por parte. Limites honestos: ainda não há rede viva de
voluntários; o módulo declarativo de política de sincronização
do PR #8 é biblioteca, ainda não ligado ao aplicativo; todo o
áudio é domínio público pleno ou CC0. A rede opt-in continua
desligada por padrão, e os limites de NAT estão declarados.
Instalador sem assinatura, SmartScreen explicado no site; o
Windows não foi executado aqui, e o reteste do autor no
Windows 11 é a prova final.

A versão 1.6.50 nivela o volume entre as faixas da prateleira.
As 30 gravações cobrem 19,8 dB de volume medido (−32,44 a
−12,61 LUFS, mediana −20,87), e os clientes ocultos do ciclo 58
mediram um salto de +16,0 dB no avanço automático: a faixa
seguinte começava com um estrondo que assustava. Cada faixa
agora carrega um ganho medido no registro da prateleira
(gain_db, e gain_db_light para a cópia leve), gerado por
tools/build_shelf_gains.py a partir dos bytes exatos fixados e
conferido contra uma segunda medição independente com zero
divergências: só atenuação, até um alvo comum de −21 LUFS,
aplicada pelo volume do próprio elemento do tocador — nunca
acima de 1, então nada é amplificado, nada distorce, e os
arquivos de áudio nunca são alterados (a faixa baixada soa
exatamente como foi gravada). A faixa mais alta (Grieg) desce
8,4 dB; o pior salto para cima cai de 19,8 dB para 11,4 dB, a
distância da gravação mais baixa até o alvo, que nenhum esquema
só de atenuação consegue remover. Obras da rede não têm ganho
medido e sempre tocam em volume cheio. A casca offline tem
524.163 bytes brutos de 524.288 (o ganho é omitido quando é
zero, e por isso cabe no orçamento). Limites honestos: ainda
não há rede viva de voluntários; o módulo declarativo de
política de sincronização do PR #8 é uma biblioteca, ainda não
ligado ao aplicativo; todo o áudio é domínio público pleno ou
CC0. A rede com opt-in segue desligada por padrão, e os limites
de NAT são declarados. Instalador sem assinatura, SmartScreen
explicado no site; o Windows não foi executado aqui, e o reteste
do autor no Windows 11 é a prova final.

## Versão 1.1.0: rede com opt-in

O instalador agora carrega a malha com opt-in
(`cypheraudio/network.py` + `cypheraudio/rendezvous.py`): desligada
por padrão, ligada só pelo usuário no aplicativo, sincronização de
catálogos por propagação a cada 5 minutos com até 8 pares por
rodada, descoberta sem dono, downloads verificados, servir com
tetos. O firewall do Windows pode perguntar na primeira conexão
(permita em redes privadas). Desenho e limites:
[`network.pt-BR.md`](network.pt-BR.md).

## Limites honestos

- O instalador Windows e o lançador sem janela são verificados pela
  suíte de testes, executando o conteúdo exato localmente como
  usuário e compilando o assistente com NSIS; eles não rodaram em um
  Windows físico neste ambiente (emulação, rotulada como tal). Gerar
  o instalador pede NSIS (`makensis`, 3.x):
  `python3 scripts/build_windows_installer.py`. O motor embutido é o
  Python 3.12.10 amd64 embeddable oficial, fixado por SHA-256.
- O tocador de arquivo único não usa service worker, então não se
  instala como aplicativo; a pasta `web/` servida localmente, sim.
- Sem assinatura de instalador: os códigos provam que os bytes batem
  com o lançamento publicado, não quem publicou.

A versão 1.6.51 dá uma superfície real à política de sincronização
seletiva: o novo comando `sync-plan`. Até agora,
`cypheraudio.sync_policy` era uma biblioteca que só os próprios
testes importavam. `sync-plan catalog.json --language pt-BR
--max-total-bytes 500000000` mostra quais obras a política
replicaria, cada obra pulada com o motivo dela (outro idioma, acima
do limite por obra, acima do orçamento total) e uma linha
`plan sha256:`, para duas prateleiras com o mesmo catálogo e a mesma
política compararem os planos com exatidão. Ele não baixa nada. Um
catálogo cuja assinatura não confere é recusado, igual ao
`catalog-search`; um catálogo sem assinatura é rotulado como sem
assinatura. Medido: planejar sobre 200.000 entradas sintéticas leva
cerca de 1,1 s nesta máquina (linear), e um catálogo JSON
profundamente aninhado é recusado em milissegundos pela guarda que o
carregador já tinha. O manual (EN e pt-BR) documenta o comando como
passo 9.

A versão 1.6.52 faz a política de sincronização seletiva mandar no
que o VOX baixa sozinho. A política do `sync-plan` da 1.6.51 agora é
uma configuração do próprio aplicativo: no painel da rede você
escolhe os idiomas que quer, o tamanho da maior obra e o total por
rodada automática (nos MB do próprio aplicativo) e a ordem de
download. Os downloads automáticos dos curadores que você segue
obedecem a ela — uma obra em outro idioma, acima do limite por obra
ou além do orçamento da rodada é pulada com o motivo guardado, e a
rodada continua. Um download manual nunca é a política que recusa:
tocar em Ouvir é sempre você quem manda. Uma prateleira que nunca
escolheu política mantém exatamente o comportamento que tinha,
porque a política padrão deixa a lista de candidatas intocada. A
configuração fica guardada com a configuração da rede, é recusada
com palavras codificadas no seu idioma quando um valor não é são, e
é desfeita por inteiro se o disco a recusar. Orçamentos, medidos: o
degrau do código-fonte do pacote é 992 KiB (990.889 bytes de código)
e o da casca offline é 528 KiB (534.344 bytes), um degrau
documentado de cada, sem corte de qualidade para caber.

A versão 1.6.53 deixa arrastar a barra de posição seguro para uma
mão que treme. Enquanto o dedo ou a tecla ainda arrasta, a barra só
mostra uma prévia do lugar: o relógio e a posição falada acompanham
o arrasto, mas o áudio não pula, nenhum lugar é guardado e o lugar
de um link compartilhado não é apagado. Soltar é o que busca — um
pulo só, para o lugar que você escolheu. As setas do teclado
continuam como antes, porque elas mostram a prévia e confirmam no
mesmo gesto. Nada mais muda: mesmos arquivos, mesma prateleira,
mesma rede.

A versão 1.6.54 mantém o temporizador à vista. No celular, os
controles secundários do tocador (velocidade, temporizador, copiar
link, baixar) ficam atrás do "Mais", e a contagem do temporizador
morava lá também: você ligava o temporizador, fechava o "Mais" e a
contagem -- e depois a frase "pausei para você descansar" --
sumia, como se nenhum temporizador estivesse ligado. Agora a
contagem fica no centro do tocador, sempre visível enquanto um
temporizador está armado ou acabou de pausar, e não ocupa espaço
nenhum quando nenhum temporizador está rodando. A escolha do
tempo continua atrás do "Mais", com os outros controles
secundários. Nada mais muda: mesmos arquivos, mesma prateleira,
mesma rede.

A versão 1.6.55 mantém a transcrição junto dos seus ouvidos. Os
dois tocadores (a folha de transcrição da rede no aplicativo
instalado e o tocador offline de arquivo único) desenhavam só os
primeiros 250 trechos de um capítulo: num capítulo longo, o
trecho sendo ouvido depois desse ponto nunca era mostrado nem
marcado, embora a busca ainda o encontrasse. Sem busca digitada,
a lista agora desenha uma janela de 250 trechos ao redor do
trecho sendo ouvido e o acompanha -- a janela só se move quando
a escuta sai dela, e a linha de estado diz exatamente quais
trechos estão na tela ("Mostrando os trechos 541–790 de 900 — a
lista acompanha o que você está ouvindo; busque uma palavra para
chegar a qualquer trecho"). A busca não muda: continua vendo
todos os trechos e desenhando os primeiros 250 que casam. Nada
mais muda: mesmos arquivos, mesma prateleira, mesma rede.

A versão 1.6.56 deixa as recusas do painel da rede falarem a sua
língua. Vinte e seis recusas que chegam aos formulários e cartões
-- adicionar áudio (arquivo vazio ou ilegível, arquivo que mudou
enquanto era lido ou guardado, título/autor/licença faltando,
transcrição vazia, grande demais, que não é texto, malformada ou
sem nenhuma fala, envio interrompido ou sem espaço), seguir ou
bloquear (conferências de curador, obra e ação), sincronizar com
a rede desligada e arquivos de diretório que não são JSON --
chegavam só com as palavras em português, então a interface em
inglês mostrava um português que ela não conseguia reformular.
Cada uma agora carrega um código estável ao lado das mesmas
palavras em português, e a interface a reformula na língua da
pessoa, reformulando de novo quando a língua muda. Uma interface
antiga, ou uma recusa sem código, mostra exatamente as palavras
de antes. Nada mais muda: mesmos arquivos, mesma prateleira,
mesma rede.

A versão 1.6.57 termina o trabalho que a 1.6.56 começou: as recusas
que ainda chegavam só com palavras em português agora também têm
códigos estáveis, e a interface as reformula na língua da pessoa.
Isso cobre o download que não encontra ninguém servindo a obra
(com o catálogo já aqui, ou com parte da obra já guardada), o
download que falha por outro motivo, o download que não consegue
ser guardado no disco, a obra que já está baixando, a prateleira
sem espaço reservado e sem espaço para a cópia que toca, a obra
que este aparelho não conhece, ainda não baixou por completo, ou
cujo tamanho anunciado não confere com os blocos ou com o áudio, e
a porta da rede já usada por outro programa (a mensagem nomeia a
porta). Duas recusas são a exceção honesta: as de endereço de par
ou de ponto de encontro digitado errado mantêm na interface as
palavras em português do próprio backend, porque as frases delas
nomeiam endereços de exemplo e a regra de zero endereços externos
da página fixa cada endereço absoluto que a página pode conter --
os exemplos ficam inteiros e exatos em vez de a regra se dobrar.
Uma interface antiga, ou uma recusa sem código, mostra exatamente
as palavras de antes. Nada mais muda: mesmos arquivos, mesma
prateleira, mesma rede.

A versão 1.6.60: quando a música trava, a versão leve é
oferecida ali mesmo, no tocador. A estimativa do próprio
navegador pode chamar de "4g" uma conexão fraca e estrangulada,
e aí uma faixa podia começar no arquivo original — a mediana da
prateleira é de cerca de 109 kbit/s — numa conexão que não
aguenta, e quando o som não chegava depois de doze segundos
seguidos de espera o tocador só dizia que a conexão estava
lenta e nomeava um remédio que era começar de novo. Agora,
nesse exato momento, se a faixa que está tocando tem versão
leve e não é ela que está tocando, aparece um botão ao lado
daquelas palavras: "Ouvir a versão leve desta faixa". Um toque
troca só o arquivo, no mesmo segundo, tocando ou esperando como
estava — o lugar, a velocidade e a posição guardada não se
mexem. A oferta nunca aparece no aplicativo instalado (o áudio
dele já está no aparelho), numa faixa sem versão leve, ou
quando a leve já é a que está tocando, e nada troca sozinho: o
toque continua sendo da pessoa. Nada mais muda: mesmos
arquivos, mesma prateleira, mesma rede.

A versão 1.6.59: a página pública não baixa mais o script de rede
do aplicativo instalado. O script da página agora são dois
arquivos: a prateleira e o tocador que todo mundo usa, e um
segundo arquivo com a rede opcional inteira — o painel da rede, os
downloads, os pacotes, as listas de capítulos e as transcrições
das obras da rede —, que só a página do próprio aplicativo
instalado carrega. Uma visita ao site público agora transfere
164.145 bytes a menos (45.555 a menos depois da compressão, cerca
de 37% menos script) antes do primeiro som, que é justamente a
visita no celular barato e na conexão fraca para a qual este
projeto existe. O aplicativo instalado não muda em nada para usar:
ele carrega o segundo arquivo da própria pasta, e a prateleira
inicial, a rede e os lugares guardados funcionam exatamente como
antes. Nada mais muda: mesmos arquivos, mesma prateleira, mesma
rede.

A versão 1.6.58: um download em andamento agora diz quanto tempo
falta, medido, nunca chutado. Enquanto uma obra da rede baixa, o
cartão mantém a contagem de blocos verificados de sempre e, depois
que este aparelho viu o download andar por pelo menos dez
segundos, acrescenta, no ritmo de agora, cerca de quantos minutos
faltam. O ritmo é medido só neste aparelho, pelo próprio andar do
download, e nunca é guardado. Se o download parar, a estimativa
sai sozinha — um número de um ritmo que parou seria mentira — e
também sai enquanto o aparelho que serve pediu uma pausa,
enquanto o download está sendo cancelado, e quando faltaria
menos de cerca de um minuto, ou mais de cerca de seis horas:
nesses lugares, a contagem simples de blocos é a frase honesta.
Nada mais muda: mesmos arquivos, mesma prateleira, mesma rede.

A versão 1.6.61: uma recusa grande demais para aceitar agora é
uma recusa que quem chamou consegue ler de verdade. Quando um
pedido chegava com o corpo maior que o teto pequeno do lugar que
guarda os seus lugares de escuta (ou que o teto geral dos outros
formulários do painel local), o aplicativo respondia "pedido
inválido" sem ler um byte sequer e fechava a conexão — enquanto
quem chamou ainda estava enviando. Quem enviava devagar, ou de
uma máquina mais ocupada, nunca via a recusa em palavras simples:
a conexão quebrava no meio do envio, e o pedido parecia uma
falha, não um "não". Agora o aplicativo primeiro lê o corpo que
não vai usar, com limite e sob uma espera total curta — um corpo
que ainda está chegando é lido, um tamanho declarado que ninguém
está enviando de verdade para a espera no prazo — e só então
responde, com as mesmas palavras simples de antes. Os tetos em
si não mudam, e um corpo que cabe é tratado exatamente como era.
Nada mais muda: mesmos arquivos, mesma prateleira, mesma rede.

A versão 1.6.62: a página pública não baixa mais as palavras da
rede que ela nunca mostra. Os dois dicionários da seção de rede —
uns 78 mil bytes de texto em português e inglês sobre conectar,
sincronizar e baixar de outras prateleiras — viajavam dentro do
script principal, então o celular de cada visitante baixava e
lia tudo isso antes de a primeira faixa poder tocar, mesmo a
página pública não tendo seção de rede nenhuma. Essas palavras
agora moram no próprio script da rede, que só o aplicativo
instalado carrega, e entram no dicionário do tocador no momento
em que esse script chega — o aplicativo instalado lê exatamente
as mesmas palavras de antes, conferidas chave por chave contra
a versão anterior. Um conjunto pequeno de palavras de rede que a
própria prateleira pode falar (o nome de um curador, as palavras
da sua própria obra) continua no script principal, para nada na
página pública encontrar uma palavra faltando. O script da
página pública ficou uns 80 mil bytes mais leve — cerca de um
quinto a menos para uma primeira visita numa conexão lenta
carregar antes de a música começar. Nada mais muda: mesmos
arquivos, mesma prateleira, mesma rede.

A versão 1.6.63: o catálogo não espera mais pelo script. Numa
primeira visita, o catálogo da prateleira era o último elo de uma
cadeia estritamente em série: a página, depois o estilo, depois o
script inteiro do tocador — baixar e ler — e só então o arquivo
pequeno do catálogo que diz o que dá para tocar, então numa
conexão fraca a prateleira em si chegava segundos depois de todo
o resto. Agora a página pede o catálogo ao mesmo tempo que o
script, em paralelo, e o tocador aproveita essa resposta
antecipada quando fica pronto, em vez de pedir duas vezes; o
catálogo continua conferido do mesmo jeito antes de qualquer
faixa aparecer, e nada é baixado duas vezes. Nas conexões mais
lentas, isso tira cerca de um segundo da espera para a prateleira
aparecer; a espera entre o seu toque e o primeiro som não muda,
porque a música em si continua só começando quando você pede.
Nada mais muda: mesmos arquivos, mesma prateleira, mesma rede.

A versão 1.6.64: a página pública não carrega mais o painel da
rede. A seção "Rede" inteira da página — o botão de conectar, os
painéis de pares e curadores, os formulários de colocar áudio e
de pacotes — só aparece dentro do aplicativo instalado, mas todo
visitante do site público baixava os cerca de 13.600 bytes dessa
marcação antes da música, em conexões em que cada kilobyte conta.
Essa marcação agora viaja dentro do script da rede, que só o
aplicativo instalado carrega, e o aplicativo monta a seção
exatamente no mesmo lugar, com os mesmos botões e as mesmas
palavras, no momento em que esse script chega. A página pública
ficou cerca de 13.600 bytes mais leve (cerca de 3.400 bytes a
menos comprimida); o aplicativo instalado funciona exatamente
como antes, e a rede continua desligada por padrão. O manual da
prateleira também diz agora, sem rodeio, o que significam os três
segundos da cópia offline: três segundos para a rede COMEÇAR a
responder — se a resposta começa e depois vem devagar, a página
espera a rede, não a cópia guardada. Nada mais muda: mesmos
arquivos, mesma prateleira, mesma rede.

A versão 1.6.65: os controles locais de segurança param de
taxar cada catálogo novo, e um arquivo de segurança corrompido
não trava mais o nó. Dois defeitos da camada antispam foram
corrigidos. Primeiro, o livro de admissões regravava o arquivo
inteiro no disco, com gravação forçada, para cada obra que um
catálogo admitia: um catálogo novo de 750 obras pagava cerca
de 29 segundos disso nesta máquina, e a conta crescia com o
livro. As admissões continuam contadas exatamente como antes,
na memória, e o arquivo agora é gravado no máximo uma vez a
cada dois segundos ou a cada 64 admissões, e mais uma vez
quando um catálogo termina de chegar; as mesmas 750 admissões
agora levam cerca de 0,16 segundo. Limite honesto: uma queda
de energia pode perder a última janela de admissões ainda não
gravada — a cota é dissuasão, não contabilidade. Segundo, um
arquivo local de lista de banidos ou de filtro truncado ou
danificado fazia o aplicativo inteiro não abrir. O arquivo
danificado agora é guardado ao lado como cópia ".corrupt"
para inspeção e o controle começa vazio, então o aplicativo
abre e você pode banir ou filtrar de novo. Nada mais muda:
mesma prateleira, mesma rede, desligada por padrão, e os
controles de segurança continuam puramente locais — seu nó,
suas listas.

A versão 1.6.66: as durações que o VOX mediu dos seus capítulos
não evaporam mais quando o aplicativo fecha. Até agora, a
duração e o formato medidos de cada capítulo viviam só na
memória: a cada reinício, a prateleira era medida de novo,
poucos capítulos por atualização, e um livro longo (180
capítulos) levava uns dois minutos de atualizações para voltar
a mostrar as durações e o "você já tem X de Y" — relendo um
áudio que o nó já tinha provado. As medições agora ficam
guardadas neste aparelho, com uma chave que é o hash das
próprias partes verificadas do capítulo: uma duração guardada
só pode descrever aqueles bytes exatos, nunca a palavra de um
manifesto e nunca outro áudio. Um arquivo de medições
danificado ou grande demais é guardado ao lado e as medições
simplesmente acontecem de novo — ele nunca impede o aplicativo
de abrir. Limite honesto: uma queda de energia pode perder as
últimas medições ainda não gravadas; elas são medidas de novo
na próxima abertura, e nada mais depende delas. Nada mais
muda: mesma prateleira, mesma rede, desligada por padrão.

A versão 1.6.67: a lista da rede agora pode mostrar só o que
já está neste aparelho. Ao lado dos botões de ordem há um novo
filtro, "Só neste aparelho": um toque e cada grupo de confiança
fica só com as suas obras, as obras com um capítulo já aqui e
verificado, e os downloads parciais cujos blocos já estão
aqui — as obras que você consegue ouvir de verdade sem esperar
ninguém. Uma obra conhecida só pelo catálogo não conta como
"aqui": nada dela chegou. Os títulos e as contagens dos grupos
dizem os totais do filtro, com honestidade, e se nada da lista
estiver aqui ainda, a página diz isso e nomeia o filtro para
desligar. O filtro vale só para esta sessão e é puramente
local: não pergunta nada a ninguém, e desligar traz a lista
inteira de volta. Nada mais muda: mesma prateleira, mesma
rede, desligada por padrão.

A versão 1.6.68: nenhuma mudança visível para quem usa. A
versão 1.6.67 acrescentou duas palavras do dicionário para o
filtro "Só neste aparelho", e a linha de base congelada
palavra por palavra que a suíte de testes guarda (do ciclo
que separou as palavras da rede do script da página pública)
não foi estendida para carregá-las, então a integração
contínua do próprio projeto ficou vermelha em três testes,
embora nenhuma palavra tivesse sido perdida ou alterada —
uma diferença completa provou exatamente duas palavras
acrescentadas por língua e nada mais. A linha de base agora
carrega as duas palavras com os valores da 1.6.67, e o
conjunto de reserva nomeia explicitamente a palavra do
rótulo do filtro. Nada mais muda: mesma prateleira, mesma
rede, desligada por padrão.
