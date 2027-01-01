"use strict";
/* VOX shelf player: play happens inside this page. No external requests
   beyond this site's own shelf.json and audio files.
   Navigation: category -> author card (alphabetical) -> that author's
   tracks only, with a clear way back. */
/* The official site, for the person inside the installed app: a plain
   link they may choose to open, never a request this page makes (the
   page still fetches only its own shelf.json and, installed, its own
   loopback API). */
const SITE_URL = "https://scorpioncodebr.github.io/cypheraudio/";
const STR = {
  pt: {
    skip: "Ir direto à prateleira",
    skipPlayer: "Ir direto ao tocador (Alt+P)",
    heroDownload: "Baixar o VOX · no celular",
    heroRede: "Rede e pacotes",
    badgeFree: "Domínio público e CC0",
    badgeNoAccount: "Sem conta",
    badgeHere: "Toca nesta página",
    badgeOffline: "Baixe e ouça sem internet",
    searchLabel: "Buscar na prateleira",
    searchPlaceholder: "Autor, obra, choro, orquestra…",
    catAll: "Tudo",
    categoriesLabel: "Categorias",
    searchResults: (n) => (n === 1 ? "1 música encontrada" : n + " músicas encontradas"),
    searchNone: "Nenhuma música com esse nome por aqui. Pode ser a categoria escolhida também — tente outro autor, ou volte à prateleira inteira com um toque.",
    clearSearch: "Limpar a busca",
    searchBridgeNet: (n) => (n === 1 ? "1 obra na rede com esse nome" : n + " obras na rede com esse nome") + " — ver na rede",
    searchBridgeShelf: (n) => (n === 1 ? "1 música na prateleira com esse nome" : n + " músicas na prateleira com esse nome") + " — ver na prateleira",
    showWholeShelf: "Ver a prateleira inteira",
    shelfEmpty: "A prateleira ainda está vazia neste aparelho. Quando houver músicas, elas aparecem aqui para ouvir com um toque.",
    back15: "Voltar 15 segundos",
    forward30: "Avançar 30 segundos",
    eyebrow: "Prateleira livre de música",
    slogan: "conhecimento que ninguém pode calar",
    lede: "Escolha um autor, aperte o play e ouça aqui mesmo, nesta página — sem baixar arquivo, sem abrir outro aplicativo, sem conta.",
    heroNote: "Cada gravação desta prateleira é domínio público pleno ou CC0 — sem direito de intérprete nem de orquestra —, com fonte e licença mostradas na própria faixa.",
    shelf: "Na prateleira",
    classical: "Música clássica",
    classicalNote: "Os grandes mestres, em gravações livres de qualquer direito.",
    brazilian: "Música brasileira antiga",
    brazilianNote: "Choro e maxixe nas gravações mecânicas do início do século XX.",
    authors: (n) => (n === 1 ? "1 autor" : n + " autores"),
    tracksWord: (n) => (n === 1 ? "1 música" : n + " músicas"),
    seeTracks: "Ver as músicas",
    back: "Voltar para os autores",
    howTitle: "Guardar e passar adiante, sem servidor",
    how1t: "Ouça aqui",
    how1: "O play toca dentro desta página, com pausa, progresso e velocidade no tocador abaixo. Se uma faixa da prateleira tiver capítulos, eles aparecem no card dela para você pular direto ao trecho.",
    chaptersLabel: "Capítulos",
    chapterN: (n) => "Capítulo " + n,
    partN: (n) => "Parte " + n,
    how2t: "Guarde no aparelho",
    how2: "Baixe a faixa que quiser guardar. O arquivo é seu, livre, e o código de verificação (hash) está em cada card.",
    how3t: "Passe de aparelho em aparelho",
    how3: "Com o VOX instalado, a rede (só se você quiser: vem desligada) liga aparelhos que têm o VOX — os de casa, os de amigos, um endereço que alguém lhe passe — sincronizando de nó em nó, sem servidor central. Sendo direto: ainda não há uma multidão ligada nela; hoje o valor é a prateleira, os pacotes e a sua própria biblioteca. E, também no aplicativo instalado, cada obra que você já tem vira um pacote verificado para levar a outro aparelho — pen drive, mensagem, sem internet — e quem recebe importa conferindo tudo antes de guardar.",
    choose: "Escolha o que você quer ouvir",
    speed: "Velocidade",
    download: "Baixar",
    qualityLabel: "Qualidade do som",
    qualityHigh: "Qualidade",
    qualityLight: "Leve (internet fraca)",
    qualityWhySlow: "Seu navegador acha que a conexão está fraca — é uma estimativa dele —, então comecei na versão leve. ",
    qualityWhySaveData: "Seu aparelho está no modo de economizar dados, então comecei na versão leve. ",
    qualityNoteLight: "A leve gasta bem menos internet; o som fica um pouco mais simples. Sem versão leve, a faixa toca no original — o card mostra o tamanho do arquivo que vai tocar.",
    qualityNoteQuality: "Você ouve o arquivo original, com o melhor som. Se a internet estiver fraca ou cara, a versão leve gasta bem menos.",
    qualityRemembered: " Sua escolha fica guardada neste aparelho.",
    qualityBadgeLight: "leve",
    qualityBadgeQuality: "qualidade",
    qualityBadgeOriginal: "original",
    nextHeldSaveData: "A faixa acabou e eu parei aqui: seu aparelho está no modo de economizar dados, e a próxima gastaria internet sem você pedir. Toque em “Próxima faixa” quando quiser continuar.",
    nextHeldSlow: "A faixa acabou e eu parei aqui: seu navegador acha que a conexão está fraca — é uma estimativa dele —, e a próxima gastaria internet sem você pedir. Toque em “Próxima faixa” quando quiser continuar.",
    downloadOriginal: "Baixar original",
    downloadLight: "Baixar leve",
    audioErrorLight: "Não consegui carregar a versão leve desta faixa. Não troquei sozinho para o arquivo original, que é bem maior, para não gastar a sua internet sem você pedir. Confira a conexão e toque em “Ouvir aqui” de novo, ou escolha “Qualidade” na prateleira se quiser o original.",
    listen: "Ouvir aqui",
    pause: "Pausar",
    play: "Tocar",
    count: (n, mins) => (n === 1 ? "1 música livre" : n + " músicas livres") + " · " + mins + " min no total",
    loadingAudio: "Carregando o áudio… numa conexão lenta, pode levar alguns segundos.",
    audioStalled: "A conexão está muito lenta ou caiu no meio, e o áudio não veio. Seu lugar está guardado: quando ela voltar, toque em pausar e depois em tocar, ou recarregue a página.",
    stallLightBtn: "Ouvir a versão leve desta faixa",
    offlineNote: "Você está sem internet agora: a prateleira abre, mas a música em si não vem. Uma faixa que você já baixou e o VOX instalado tocam sem internet.",
    loadError: "Não consegui carregar a prateleira agora. Confira a conexão e tente de novo — só a lista de músicas é buscada outra vez, a página não recarrega.",
    shelfRetry: "Tentar de novo",
    audioError: "Não consegui tocar este áudio: o arquivo pode estar inválido ou incompleto. Se outra pessoa da rede ainda tiver esta obra, remover deste aparelho e baixar de novo pode ajudar; ou escolha outra obra.",
    audioErrorShelf: "Não consegui tocar esta faixa: o arquivo pode estar inválido ou incompleto. Recarregue a página ou escolha outra faixa da prateleira.",
    audioErrorOffline: "Você está sem conexão (ou ela caiu no meio): a prateleira abre offline, mas a música em si precisa de conexão, de um arquivo que você tenha baixado ou do VOX instalado. O arquivo não está inválido — tente de novo quando a conexão voltar.",
    audioErrorOwn: "Não consegui tocar esta obra sua: o arquivo original pode estar inválido ou num formato que este tocador não abre (por exemplo, vídeo ou ALAC). Ela continua guardada neste aparelho — não remova esperando baixar de novo, porque pode ser a sua única cópia. Confira o original e, se for o caso, coloque uma versão em MP3, OGG, M4A comum ou WebM de áudio.",
    audioErrorUnknown: "Não consegui tocar este áudio: o arquivo pode estar inválido ou incompleto. A obra continua neste aparelho; escolha outra ou tente de novo depois.",
    audioTapToPlay: "Está pronto no tocador: o navegador só deixa começar com o seu toque. Toque no play para ouvir.",
    audioFormatUnsupported: (f) => "Este navegador não toca " + f + " — o arquivo está inteiro, é o navegador que não abre este formato. Baixe o arquivo para ouvir em outro tocador, ou use outro navegador.",
    license: "Licença da gravação",
    source: "fonte",
    hash: "verificação",
    prev: "Faixa anterior",
    next: "Próxima faixa",
    prevChapter: "Capítulo anterior (ou recomeçar este)",
    nextChapter: "Próximo capítulo",
    seek: "Posição no áudio",
    sleep: "Temporizador",
    sleepOff: "Desligado",
    sleepLabel: "Temporizador para dormir: pausa sozinho depois do tempo escolhido",
    sleepSet: "Temporizador ligado: vou pausar em ",
    sleepCancelled: "Temporizador desligado.",
    sleepLeft: "pausa em ",
    sleepPaused: (left) => "temporizador pausado · faltam " + left + " de escuta",
    sleepDone: "Temporizador: pausei para você descansar.",
    continueTitle: "Continuar ouvindo",
    continueNote: "Onde você parou, para retomar com um toque. Essa posição fica só neste aparelho — nada é enviado para lugar nenhum, mas quem usa este aparelho também vê esta lista.",
    continueAt: (pos, left) => "você parou em " + pos + (left ? " · faltam " + left : ""),
    continueResume: "Continuar",
    continueRemove: "Tirar da lista",
    continueShowAll: (n) => "Mostrar todos os " + n + " lugares",
    continueShowLess: "Mostrar menos",
    continueMissing: "ainda não está neste aparelho — o seu lugar fica guardado",
    continueClear: "Apagar todo o histórico",
    continueClearConfirm: (n) => "Apagar todo o histórico de escuta deste aparelho? " + (n === 1 ? "É 1 lugar guardado" : "São " + n + " lugares guardados") + ". As obras baixadas ficam; só os lugares somem, e não dá para desfazer. O que você ouvir daqui em diante volta a ser guardado.",
    playerLabel: "Tocador",
    whenToday: "hoje",
    whenYesterday: "ontem",
    whenDaysAgo: (n) => n === 1 ? "há 1 dia" : "há " + n + " dias",
    copyLink: "Copiar link",
    copyLinkLabel: "Copiar link desta música neste momento",
    linkCopied: (pos) => pos
      ? "Link copiado: quem abrir cai nesta música em " + pos + "."
      : "Link copiado: quem abrir cai nesta música.",
    linkLocalNote: " Atenção: este endereço é só deste aparelho; para mandar para outra pessoa, copie o link pelo site do VOX: " + SITE_URL + ".",
    linkManual: (url) => "Não consegui copiar sozinho. Copie este link: " + url,
    linkReady: (pos) => pos
      ? "Link aberto: aperte o play e a música começa em " + pos + "."
      : "Link aberto: aperte o play para ouvir.",
    linkBeyond: "O momento do link passava do fim da música, então deixei no começo. Aperte o play para ouvir.",
    linkBadMoment: "O momento do link não deu para entender, então deixei no começo. Aperte o play para ouvir.",
    linkUnknown: "Este link aponta para uma música que não está nesta prateleira. Escolha outra na prateleira.",
    downloadTitle: "Baixar o VOX para o seu computador",
    downloadWinT: "Para Windows",
    downloadWin: "Instalador passo a passo em português, sem precisar ser administrador e sem instalar nenhum outro programa. Ele deixa o ícone “VOX — Áudio” na sua área de trabalho e já vem com uma prateleira inicial de 8 faixas livres para ouvir sem internet. Um clique no ícone e o VOX abre na janela própria dele — sem virar aba do navegador —, já com a prateleira inicial pronta para ouvir. Funciona no Windows 10 e 11 de 64 bits. No Mac, no Linux e no celular, você ouve aqui mesmo, nesta página.",
    downloadWinBtn: "Baixar o VOX para Windows · 28 MB",
    downloadSmart: "O instalador ainda não tem assinatura digital paga, então dois avisos podem aparecer. Primeiro, o próprio navegador pode dizer que o arquivo não é baixado com frequência: escolha manter o download. Depois, o Windows SmartScreen pode mostrar um aviso azul na primeira vez: clique em “Mais informações” e depois em “Executar assim mesmo”. A impressão digital acima confere o arquivo byte a byte. Se você quiser verificar, abra o PowerShell, cole o comando abaixo e aperte Enter — ele supõe que o arquivo ficou na sua pasta Downloads; se você salvou em outro lugar, troque o caminho. O resultado tem que ser igual à impressão digital — maiúsculas e minúsculas tanto faz, o PowerShell mostra em maiúsculas. Se não for igual, não abra, baixe de novo.",
    downloadHowT: "Como funciona no seu computador",
    downloadSidecarBefore: "Quem confere por automação pode usar o ",
    downloadSidecarLink: "arquivo de conferência (.sha256)",
    downloadSidecarAfter: ". Ele mora no mesmo site do instalador: pega arquivo corrompido ou trocado no caminho, mas não prova quem fez o VOX — se o site fosse invadido, os dois poderiam ser trocados juntos.",
    downloadPhoneT: "No celular",
    downloadPhone: "Você ouve aqui mesmo, nesta página, sem conta e sem instalar nada. Se quiser o VOX junto dos seus aplicativos, abra o menu do navegador e escolha adicionar à tela inicial — as palavras mudam de navegador para navegador (pode ser “Adicionar à tela inicial” ou “Instalar aplicativo”), e nem todo navegador oferece isso.",
    downloadPhoneOffline: "Depois da primeira visita com internet, a página e o catálogo abrem sem internet neste navegador. A música em si não vem junto: ouvir uma faixa que você ainda não baixou precisa de internet. Já a faixa que você baixar é um arquivo seu, seu também sem internet. Com internet fraca, escolha “Leve” na prateleira: a mesma música, com bem menos dados. A rede VOX só existe no aplicativo instalado — e, sendo direto, ainda sem multidão: ela liga aparelhos que têm o VOX, como os de casa. Pacote também: se você receber um arquivo .zip do VOX por mensagem, o celular ainda não abre — guarde o arquivo e abra no VOX do computador, em “Importar um pacote”, sem descompactar.",
    redeShelfName: (id) => "Prateleira VOX " + id,
    redeShelfLocal: "Prateleira VOX local",
    redeCuratorFallback: (id) => "Curador " + id + "…",
    redeSearchPlaceholder: "Título, autor, curador, código da chave…",
    redeSortLabel: "Ordem das obras",
    redeSortAuthor: "Por autor",
    redeSortRecent: "Chegaram por último",
    redeHereOnly: "Só neste aparelho",
    redeAddLicenseOwn: "Minha obra, compartilho livremente",
    downloadHow: "O VOX instalado mora na sua máquina: o tocador abre só nela, sem conta e sem servidor de uma grande empresa no meio. Desinstalar um dia remove o programa e os atalhos, mas preserva os seus dados. A prateleira completa, com 30 faixas, continua aqui no site para ouvir e baixar faixa a faixa. Não há atualização automática: quando sair uma versão nova, baixe o instalador dela aqui e instale por cima — os seus dados ficam.",
    playShelf: "Tocar a prateleira",
    more: "Mais",
    less: "Menos",
    moreLabel: "Mais controles do tocador: velocidade, temporizador e copiar link",
    licensePublicDomain: "Domínio público",
    installedTitle: (v) => "Você já tem o VOX" + (v ? " " + v : ""),
    installedSiteT: "O site oficial",
    installedText: "Este é o VOX instalado no seu computador — não precisa baixar nada de novo. No site oficial fica a prateleira completa, com as 30 faixas para ouvir e baixar faixa a faixa, e é lá que sai cada atualização do VOX — com o tamanho e a impressão digital (SHA-256) exatos de cada instalador, para você conferir o arquivo antes de abrir.",
    installedSiteBtn: "Abrir o site oficial do VOX",
    installedHow: "O tocador abre só na sua máquina, sem conta e sem servidor de uma grande empresa no meio. A rede vem desligada e só liga quando você aperta o botão. Desinstalar um dia remove o programa e os atalhos, mas preserva os seus dados.",
    exitBtn: "Sair do VOX",
    exitDone: "O VOX foi fechado. Para abrir de novo, clique no ícone do VOX.",
    exitFail: "Não consegui fechar o VOX agora. Feche a janela e tente de novo pelo ícone.",
    chapterList: (parts) => parts ? "Partes" : "Capítulos",
    chapterListLabel: (parts) => (parts ? "Partes" : "Capítulos") + ": ir direto à que você quer ouvir",
    chapterListSub: (i, n, parts) => "Você está " + (parts ? "na parte " : "no capítulo ") + i + " de " + n + " · toque " + (parts ? "numa parte" : "num capítulo") + " para ouvir dali",
    chapterHere: "você está aqui",
    chapterMissing: "ainda não está neste aparelho",
    chapterRefusedHere: "este navegador não toca este formato; tocar aqui mostra o arquivo para baixar",
    chapterShowMore: (a, b, n, parts) => "Mostrar mais — você está vendo " + a + " a " + b + " de " + n + (parts ? " partes" : " capítulos"),
    chapterShowEarlier: (a, b, n, parts) => "Mostrar os anteriores — você está vendo " + a + " a " + b + " de " + n + (parts ? " partes" : " capítulos"),
    chapterTitlesBounded: (n) => "Os títulos vêm só dos primeiros " + n + "; o resto aparece pelo número.",
    transcript: "Transcrição",
    transcriptOpenLabel: "Transcrição: buscar uma palavra e pular ao trecho",
    transcriptClose: "Fechar",
    transcriptChaptersLabel: "Capítulos com transcrição neste aparelho",
    transcriptPartsLabel: "Partes com transcrição neste aparelho",
    transcriptSearchLabel: "Buscar na transcrição",
    transcriptSearchPlaceholder: "Uma palavra que você ouviu…",
    transcriptLoading: "Carregando a transcrição verificada deste aparelho…",
    transcriptError: "Não consegui carregar esta transcrição agora: ela pode não estar mais neste aparelho, ou o VOX local não respondeu. O áudio continua tocando.",
    transcriptBadFormat: "Esta transcrição veio num formato que não consegui ler, então não vou inventar os trechos. O áudio continua tocando.",
    transcriptRetry: "Tentar de novo",
    transcriptEmpty: "Esta transcrição não tem trechos com tempo.",
    transcriptNone: "Nenhum trecho com essas palavras neste capítulo. Tente outra palavra — acento não faz falta.",
    transcriptCues: (n) => (n === 1 ? "1 trecho" : n + " trechos") + " · toque num trecho para ouvir dali",
    transcriptFound: (n) => (n === 1 ? "1 trecho encontrado" : n + " trechos encontrados") + " · toque num trecho para ouvir dali",
    transcriptBounded: (shown, total) => "Mostrando os primeiros " + shown + " de " + total + " trechos — busque uma palavra para chegar ao resto.",
    transcriptWindow: (from, to, total) => "Mostrando os trechos " + from + "–" + to + " de " + total + " — a lista acompanha o que você está ouvindo; busque uma palavra para chegar a qualquer trecho.",
    transcriptPlayingOther: (i) => "você está ouvindo o capítulo " + i + "; tocar num trecho muda para este capítulo",
    transcriptPlayingOtherPart: (i) => "você está ouvindo a parte " + i + "; tocar num trecho muda para esta parte",
    transcriptBeyondEnd: (at, dur) => "Esse trecho está em " + at + ", depois do fim deste áudio (" + dur + "): não há áudio ali para tocar. A transcrição pode não combinar com este áudio — o VOX não inventa o pedaço que falta.",
    footFree: "grátis · sem conta · sem rastreamento",
    footSource: "Código-fonte",
    footLicense: "Licença MIT",
    footNote: "Por si só, esta página não chama nenhum outro servidor: os links acima só abrem, numa aba nova, se você escolher."
  },
  en: {
    skip: "Skip to the shelf",
    skipPlayer: "Skip to the player (Alt+P)",
    heroDownload: "Download VOX · on your phone",
    heroRede: "Network and bundles",
    badgeFree: "Public domain and CC0",
    badgeNoAccount: "No account",
    badgeHere: "Plays on this page",
    badgeOffline: "Download and listen offline",
    searchLabel: "Search the shelf",
    searchPlaceholder: "Composer, work, choro, orchestra…",
    catAll: "All",
    categoriesLabel: "Categories",
    searchResults: (n) => (n === 1 ? "1 track found" : n + " tracks found"),
    searchNone: "No track by that name here. The chosen category may be hiding it too — try another composer, or go back to the whole shelf with one tap.",
    clearSearch: "Clear the search",
    searchBridgeNet: (n) => (n === 1 ? "1 work on the network with that name" : n + " works on the network with that name") + " — see on the network",
    searchBridgeShelf: (n) => (n === 1 ? "1 track on the shelf with that name" : n + " tracks on the shelf with that name") + " — see on the shelf",
    showWholeShelf: "See the whole shelf",
    shelfEmpty: "The shelf is still empty on this device. When there are tracks, they will appear here to hear with one tap.",
    back15: "Back 15 seconds",
    forward30: "Forward 30 seconds",
    eyebrow: "A free music shelf",
    slogan: "knowledge no one can silence",
    lede: "Choose a composer, press play, and listen right here, on this page — no file to download, no other app to open, no account.",
    heroNote: "Every recording on this shelf is full public domain or CC0 — no performer or orchestra rights — with its source and license shown on the track itself.",
    shelf: "On the shelf",
    classical: "Classical music",
    classicalNote: "The great masters, in recordings free of any rights.",
    brazilian: "Early Brazilian music",
    brazilianNote: "Choro and maxixe in acoustic recordings from the early twentieth century.",
    authors: (n) => (n === 1 ? "1 composer" : n + " composers"),
    tracksWord: (n) => (n === 1 ? "1 track" : n + " tracks"),
    seeTracks: "See the tracks",
    back: "Back to the composers",
    howTitle: "Keep it and pass it on, with no server",
    how1t: "Listen here",
    how1: "Play happens inside this page, with pause, progress, and speed in the player below. If a shelf track has chapters, they appear on its own card so you can jump straight to the passage.",
    chaptersLabel: "Chapters",
    chapterN: (n) => "Chapter " + n,
    partN: (n) => "Part " + n,
    how2t: "Keep it on your device",
    how2: "Download any track you want to keep. The file is yours, free, and its verification code (hash) is on every card.",
    how3t: "Pass it device to device",
    how3: "With VOX installed, the network (only if you want: it starts off) connects devices that run VOX — the ones at home, a friend's, an address someone gives you — syncing node to node with no central server. To be direct: there is no crowd on it yet; today the value is the shelf, the bundles and your own library. And, also in the installed app, any work you already hold becomes a verified bundle to carry to another device — USB stick, message, no internet — and whoever receives it imports it with everything checked before anything is stored.",
    choose: "Choose what you want to hear",
    speed: "Speed",
    download: "Download",
    qualityLabel: "Sound quality",
    qualityHigh: "Quality",
    qualityLight: "Light (weak internet)",
    qualityWhySlow: "Your browser thinks the connection is weak -- that is its estimate -- so I started with the light version. ",
    qualityWhySaveData: "Your device is in data-saver mode, so I started with the light version. ",
    qualityNoteLight: "Light uses far less internet; the sound is a little simpler. With no light version, a track plays the original -- the card shows the size of the file that will play.",
    qualityNoteQuality: "You hear the original file, with the best sound. If the internet is weak or expensive, the light version uses far less.",
    qualityRemembered: " Your choice is kept on this device.",
    qualityBadgeLight: "light",
    qualityBadgeQuality: "quality",
    qualityBadgeOriginal: "original",
    nextHeldSaveData: "The track ended and I stopped here: your device is in data-saver mode, and the next one would spend internet without you asking. Tap “Next track” whenever you want to carry on.",
    nextHeldSlow: "The track ended and I stopped here: your browser thinks the connection is weak -- that is its estimate -- and the next one would spend internet without you asking. Tap “Next track” whenever you want to carry on.",
    downloadOriginal: "Download original",
    downloadLight: "Download light",
    audioErrorLight: "I could not load the light version of this track. I did not switch by myself to the original file, which is far larger, so as not to spend your internet without you asking. Check the connection and tap “Listen here” again, or choose “Quality” on the shelf if you want the original.",
    listen: "Listen here",
    pause: "Pause",
    play: "Play",
    count: (n, mins) => (n === 1 ? "1 free track" : n + " free tracks") + " · " + mins + " min in total",
    loadingAudio: "Loading the audio… on a slow connection this can take a few seconds.",
    audioStalled: "The connection is very slow or dropped midway, and the audio has not arrived. Your place is kept: when it comes back, tap pause and then play, or reload the page.",
    stallLightBtn: "Hear the light version of this track",
    offlineNote: "You are offline right now: the shelf opens, but the music itself does not arrive. A track you already downloaded and VOX installed play with no internet.",
    loadError: "I could not load the shelf right now. Check your connection and try again -- only the track list is fetched again, the page does not reload.",
    shelfRetry: "Try again",
    audioError: "I could not play this audio: the file may be invalid or incomplete. If someone on the network still holds this work, removing it from this device and downloading it again may help; or choose another work.",
    audioErrorShelf: "I could not play this track: the file may be invalid or incomplete. Reload the page or choose another track from the shelf.",
    audioErrorOffline: "You are offline (or the connection dropped): the shelf opens offline, but the music itself needs a connection, a file you downloaded, or VOX installed. The file is not invalid — try again when the connection is back.",
    audioErrorOwn: "I could not play this work of yours: the original file may be invalid or in a format this player cannot open (video or ALAC, for example). It stays stored on this device — do not remove it expecting to download it again, because it may be your only copy. Check the original and, if needed, add a version in MP3, OGG, ordinary M4A, or audio WebM.",
    audioErrorUnknown: "I could not play this audio: the file may be invalid or incomplete. The work stays on this device; choose another or try again later.",
    audioTapToPlay: "It is ready in the player: the browser only lets it start with your tap. Tap play to listen.",
    audioFormatUnsupported: (f) => "This browser does not play " + f + " — the file is whole; it is the browser that cannot open this format. Download the file to listen in another player, or use another browser.",
    license: "Recording license",
    source: "source",
    hash: "verification",
    prev: "Previous track",
    next: "Next track",
    prevChapter: "Previous chapter (or restart this one)",
    nextChapter: "Next chapter",
    seek: "Position in the audio",
    sleep: "Sleep timer",
    sleepOff: "Off",
    sleepLabel: "Sleep timer: pauses by itself after the time you choose",
    sleepSet: "Sleep timer on: I will pause in ",
    sleepCancelled: "Sleep timer off.",
    sleepLeft: "pauses in ",
    sleepPaused: (left) => "timer paused · " + left + " of listening left",
    sleepDone: "Sleep timer: I paused so you can rest.",
    continueTitle: "Continue listening",
    continueNote: "Where you left off, one tap to resume. That position stays on this device only — nothing is sent anywhere, but whoever uses this device sees this list too.",
    continueAt: (pos, left) => "you stopped at " + pos + (left ? " · " + left + " left" : ""),
    continueResume: "Resume",
    continueRemove: "Remove from list",
    continueShowAll: (n) => "Show all " + n + " places",
    continueShowLess: "Show less",
    continueMissing: "not on this device yet — your place stays saved",
    continueClear: "Clear the whole history",
    continueClearConfirm: (n) => "Clear the whole listening history on this device? " + (n === 1 ? "That is 1 saved place" : "That is " + n + " saved places") + ". Downloaded works stay; only the places go, and it cannot be undone. What you listen to from now on is saved again.",
    playerLabel: "Player",
    whenToday: "today",
    whenYesterday: "yesterday",
    whenDaysAgo: (n) => n === 1 ? "1 day ago" : n + " days ago",
    copyLink: "Copy link",
    copyLinkLabel: "Copy a link to this track at this moment",
    linkCopied: (pos) => pos
      ? "Link copied: whoever opens it lands on this track at " + pos + "."
      : "Link copied: whoever opens it lands on this track.",
    linkLocalNote: " Note: this address only works on this device; to send it to someone else, copy the link from the VOX site: " + SITE_URL + ".",
    linkManual: (url) => "I could not copy it by myself. Copy this link: " + url,
    linkReady: (pos) => pos
      ? "Link opened: press play and the track starts at " + pos + "."
      : "Link opened: press play to listen.",
    linkBeyond: "The moment in the link was past the end of the track, so I left it at the start. Press play to listen.",
    linkBadMoment: "The moment in the link could not be understood, so I left it at the start. Press play to listen.",
    linkUnknown: "This link points to a track that is not on this shelf. Choose another from the shelf.",
    downloadTitle: "Download VOX for your computer",
    downloadWinT: "For Windows",
    downloadWin: "A step-by-step installer in Portuguese, with no administrator rights and no other program to install. It leaves a “VOX — Áudio” icon on your desktop and carries a starter shelf of 8 free tracks to hear offline. One click on the icon and VOX opens in its own app window — never as a browser tab — with the starter shelf ready to hear. It runs on 64-bit Windows 10 and 11. On a Mac, on Linux and on a phone, you listen right here, on this page.",
    downloadWinBtn: "Download VOX for Windows · 28 MB",
    downloadSmart: "The installer has no paid digital signature yet, so two warnings may appear. First, the browser itself may say the file is not commonly downloaded: choose to keep the download. Then Windows SmartScreen may show a blue warning the first time: click “More info”, then “Run anyway”. The fingerprint above verifies the file byte for byte. To check it yourself, open PowerShell, paste the command below and press Enter — it assumes the file landed in your Downloads folder; if you saved it elsewhere, change the path. The result must match the fingerprint — upper or lower case makes no difference, PowerShell prints it in capitals. If it does not match, do not open it, download again.",
    downloadHowT: "How it works on your computer",
    downloadSidecarBefore: "If you check by automation, the same code is in the ",
    downloadSidecarLink: "checksum file (.sha256)",
    downloadSidecarAfter: ". It lives on the same site as the installer: it catches a file corrupted or swapped on the way, but it does not prove who made VOX — if the site itself were taken over, both could be swapped together.",
    downloadPhoneT: "On your phone",
    downloadPhone: "You listen right here, on this page, with no account and nothing to install. If you want VOX beside your apps, open the browser menu and choose to add it to the home screen — the words change from browser to browser (it may say “Add to home screen” or “Install app”), and not every browser offers it.",
    downloadPhoneOffline: "After the first visit with a connection, the page and the catalog open offline in this browser. The music itself does not come along: hearing a track you have not downloaded yet needs a connection. A track you download is a file of your own, yours offline too. On a weak connection, choose “Light” on the shelf: the same music, with far less data. The VOX network exists only in the installed app — and, to be direct, with no crowd yet: it connects devices that run VOX, like the ones at home. Bundles too: if a VOX .zip reaches you by message, the phone cannot open it yet — keep the file and open it in VOX on the computer, under “Import a bundle”, without unzipping.",
    redeShelfName: (id) => "VOX shelf " + id,
    redeShelfLocal: "local VOX shelf",
    redeCuratorFallback: (id) => "Curator " + id + "…",
    redeSearchPlaceholder: "Title, author, curator, key code…",
    redeSortLabel: "Order of the works",
    redeSortAuthor: "By author",
    redeSortRecent: "Most recent first",
    redeHereOnly: "Only on this device",
    redeAddLicenseOwn: "My own work, shared freely",
    downloadHow: "Installed VOX lives on your machine: the player opens only there, with no account and no big-company server in between. Uninstalling one day removes the program and shortcuts but preserves your data. The full 30-track shelf stays here on the site to hear and download track by track. There is no automatic update: when a new version comes out, download its installer here and install over the top — your data stays.",
    playShelf: "Play the shelf",
    more: "More",
    less: "Less",
    moreLabel: "More player controls: speed, sleep timer, and copy link",
    licensePublicDomain: "Public domain",
    installedTitle: (v) => "You already have VOX" + (v ? " " + v : ""),
    installedSiteT: "The official site",
    installedText: "This is VOX installed on your computer — there is nothing to download again. The official site holds the full shelf, all 30 tracks to hear and download track by track, and every VOX update comes out there — with each installer's exact size and SHA-256 fingerprint, so you can check the file before opening it.",
    installedSiteBtn: "Open the official VOX site",
    installedHow: "The player opens only on your machine, with no account and no big-company server in between. The network starts off and only turns on when you press the button. Uninstalling one day removes the program and shortcuts but preserves your data.",
    exitBtn: "Quit VOX",
    exitDone: "VOX has closed. To open it again, click the VOX icon.",
    exitFail: "I could not close VOX just now. Close the window and try again from the icon.",
    chapterList: (parts) => parts ? "Parts" : "Chapters",
    chapterListLabel: (parts) => (parts ? "Parts" : "Chapters") + ": go straight to the one you want to hear",
    chapterListSub: (i, n, parts) => "You are in " + (parts ? "part " : "chapter ") + i + " of " + n + " · tap a " + (parts ? "part" : "chapter") + " to hear it from there",
    chapterHere: "you are here",
    chapterMissing: "not on this device yet",
    chapterRefusedHere: "this browser cannot play this format; tapping here shows the file to download",
    chapterShowMore: (a, b, n, parts) => "Show more — you are seeing " + a + " to " + b + " of " + n + (parts ? " parts" : " chapters"),
    chapterShowEarlier: (a, b, n, parts) => "Show the earlier ones — you are seeing " + a + " to " + b + " of " + n + (parts ? " parts" : " chapters"),
    chapterTitlesBounded: (n) => "Titles come only for the first " + n + "; the rest show by number.",
    transcript: "Transcript",
    transcriptOpenLabel: "Transcript: search a word and jump to the passage",
    transcriptClose: "Close",
    transcriptChaptersLabel: "Chapters with a transcript on this device",
    transcriptPartsLabel: "Parts with a transcript on this device",
    transcriptSearchLabel: "Search the transcript",
    transcriptSearchPlaceholder: "A word you heard…",
    transcriptLoading: "Loading the verified transcript from this device…",
    transcriptError: "I could not load this transcript just now: it may no longer be on this device, or the local VOX did not answer. The audio keeps playing.",
    transcriptBadFormat: "This transcript arrived in a format I could not read, so I will not invent the passages. The audio keeps playing.",
    transcriptRetry: "Try again",
    transcriptEmpty: "This transcript has no timed passages.",
    transcriptNone: "No passage with those words in this chapter. Try another word — accents are not needed.",
    transcriptCues: (n) => (n === 1 ? "1 passage" : n + " passages") + " · tap a passage to hear it from there",
    transcriptFound: (n) => (n === 1 ? "1 passage found" : n + " passages found") + " · tap a passage to hear it from there",
    transcriptBounded: (shown, total) => "Showing the first " + shown + " of " + total + " passages — search a word to reach the rest.",
    transcriptWindow: (from, to, total) => "Showing passages " + from + "–" + to + " of " + total + " — the list follows what you are hearing; search a word to reach any passage.",
    transcriptPlayingOther: (i) => "you are hearing chapter " + i + "; tapping a passage switches to this chapter",
    transcriptPlayingOtherPart: (i) => "you are hearing part " + i + "; tapping a passage switches to this part",
    transcriptBeyondEnd: (at, dur) => "That passage is at " + at + ", past the end of this audio (" + dur + "): there is no audio there to play. The transcript may not match this audio — VOX does not invent the missing piece.",
    footFree: "free · no account · no tracking",
    footSource: "Source code",
    footLicense: "MIT license",
    footNote: "On its own, this page calls no other server: the links above open, in a new tab, only if you choose them."
  },
};
/* Cycle 84 (H5-55, remainder): the network words (the rede*
   keys) live in site/net.js, which merges them into STR when it
   loads -- only on the installed app's loopback page, so the
   public page no longer downloads or parses them. The few rede*
   keys above stay here on purpose: public-path code in this file
   reads them without net.js (licenseWord/curatorName on shelf
   cards, and applyLang/renderNetSort, which run on every page
   and touch the hidden network section's placeholder and sort
   chips). net.js does not repeat them: its merge adds every
   other rede* key around these. Every other rede* reader in
   this file sits behind netUi(), a live netPlay, or NET_LOCAL --
   states only net.js can create -- and applyLang's data-i18n
   pass already skips keys that are not strings here. */

/* The two shelf sections. Brazilian pioneers get their own section;
   everyone else on this shelf is classical. */
const BRAZILIAN = new Set(["Chiquinha Gonzaga", "Ernesto Nazareth"]);
const CATEGORIES = [
  { id: "classical", title: "classical", note: "classicalNote",
    match: (t) => !BRAZILIAN.has(t.composer) },
  { id: "brazilian", title: "brazilian", note: "brazilianNote",
    match: (t) => BRAZILIAN.has(t.composer) },
];

/* Installed app (loopback) or a local file copy, as opposed to the
   public site -- the same loopback test the network section and the
   share-link note use, plus file:. Installed, the page must never
   offer its own installer (a dead end: no download/ travels inside
   the install), the hero shrinks so the music comes first, and
   Brazilian music leads the shelf of a Portuguese-first product. */
const IS_LOCAL_PAGE = typeof window !== "undefined" && !!window.location
  && (window.location.protocol === "file:"
      || ["127.0.0.1", "localhost", "[::1]", "::1"]
        .includes(window.location.hostname));
/* Narrower: served by the installed app's own loopback server
   (not a file: copy), the only context with a process to quit. */
const IS_LOOPBACK_PAGE = typeof window !== "undefined" && !!window.location
  && (window.location.protocol === "http:" || window.location.protocol === "https:")
  && ["127.0.0.1", "localhost", "[::1]", "::1"].includes(window.location.hostname);
function categoryOrder() {
  if (!IS_LOCAL_PAGE) return CATEGORIES;
  return CATEGORIES.slice().sort((a, b) =>
    (a.id === "brazilian" ? 0 : 1) - (b.id === "brazilian" ? 0 : 1));
}

let lang = "pt"; /* Portuguese first; only the person's own tap changes it */
try { if (localStorage.getItem("vox:site-lang") === "en") lang = "en"; } catch (e) {}
function setLang(next) {
  lang = next;
  try { localStorage.setItem("vox:site-lang", next); } catch (e) {}
  applyLang();
}
let tracks = [];
let shelfSettled = false; /* shelf answered, or failed: heights are real */
let shelfFailed = false; /* the list did not arrive; a retry door is up */
let shelfLoading = false; /* one list fetch at a time, taps included */
let current = -1;
let queue = []; /* global track indexes, in the order next/prev walks */
let view = { type: "home" }; /* or { type: "author", composer } */
let query = ""; /* shelf search text (in memory only, never stored) */
let netQuery = ""; /* network search, same terms */
let netSortRecent = false; /* session only: author order, or newest
                              arrivals first inside each trust group */
let netOnlyHere = false; /* session only: the works list shows only
                            what is already on this device (cycle 108) */
let catFilter = "all"; /* "all" or a CATEGORIES id */
let audioErrorShown = false; /* the player's own error line is up */
let audioTapNeeded = false; /* ready, but the browser wants a tap */
let audioFormatRefused = null; /* format name this browser cannot play */
/* Bumped whenever what is -- or is not -- playing changes: a track
   or chapter started, a play, a pause by any hand, a link loaded,
   a work taken out of the player, a remote listen asked for. A
   download waited on may start by itself only while the generation
   it was asked in still stands, so a chapter landing minutes later
   never steals the player from other music, a deliberate pause or
   a newer request (reproduced: it did all three). */
let playbackGeneration = 0;
let chapterWaiting = null; /* chapter asked for before it arrived */
let audioLoading = false; /* asked to play, no sound yet: say so */
let audioLoadingTimer = null;
let audioWaiting = false; /* waiting for sound, grace period included */
let audioStalled = false; /* waiting so long the words must change */
let audioStallTimer = null;
let homeScrollY = null; /* where the shelf was, before an author */
const audio = document.getElementById("audio");
const $ = (id) => document.getElementById(id);

/* ---- The light version, on the public site only -----------------------
   A shelf track may carry a far smaller encoding beside the original
   ("light_file", with its own bytes and hash in the catalog). On a
   prepaid plan that is the difference between hearing a track and
   not, so the choice sits in the open above the shelf, never behind
   a menu: Qualidade, or Leve (internet fraca). The person's own tap
   is kept on this device and outranks everything; with no tap yet,
   a browser that reports a weak connection (its estimate, said as
   one) or data saver starts light, and anything else -- no API at
   all included -- starts with the original, as before. A default is
   never stored as if it were a choice. The installed app and a file
   copy have no control and always play the local original: the light
   files do not travel in the installer, and local bytes cost no
   internet anyway. Downloads never change behind anyone's back:
   the original stays the original, sized, with the light file
   offered beside it under its own name and size. The place, the
   continue list, links and chapters all key on the work, never the
   version, so switching mid-track swaps only the file, at the same
   second, playing or paused as it was. */
const QUALITY_KEY = "vox:shelf-quality:v1";
let shelfHasLight = false;  /* some track really carries a light file */
let loadedShelfLight = false; /* what the player holds, for errors */
let qualityReason = "default"; /* choice | slow | save-data | default */
/* The one reading of the connection both decisions share, taken
   when asked, never cached: data saver outranks any speed, a weak
   estimate is slow-2g/2g/3g, and no API, an unknown word or a
   connection that throws when read is no signal at all. */
function weakConnectionReason() {
  let c = null;
  try { c = typeof navigator !== "undefined" ? navigator.connection : null; }
  catch (e) {}
  if (c && c.saveData) return "save-data";
  if (c && ["slow-2g", "2g", "3g"].includes(c.effectiveType)) return "slow";
  return "";
}
/* A track that ends must not spend a prepaid plan by itself
   (H3-55): on the public site, under that same weak signal read
   live at the end -- it can arrive or leave mid-track -- the
   automatic next stops and the player says why; one tap on the
   existing next button, or the lock screen's, carries on. The
   decision, written down: a manual quality choice never re-arms
   the silent chain. Choosing Qualidade picks the file for a track
   you tap, not consent to an unattended queue, and Leve is
   smaller, not free -- so saveData always holds and a weak
   estimate holds too, simple and predictable, whatever the
   quality control says. A good connection or no signal changes
   nothing at all, and loopback or a file copy never holds: that
   audio is already on the device (network chapters included,
   which exist only there). */
let nextHeldReason = ""; /* "" | "save-data" | "slow": the line up now */
function autoAdvanceGuard() {
  return IS_LOCAL_PAGE ? "" : weakConnectionReason();
}
let shelfQuality = (() => {
  if (IS_LOCAL_PAGE) return "quality";
  let kept = null;
  try { kept = localStorage.getItem(QUALITY_KEY); } catch (e) {}
  if (kept === "light" || kept === "quality") {
    qualityReason = "choice";
    return kept;
  }
  /* Anything else in storage is no choice at all. */
  const weak = weakConnectionReason();
  if (weak) { qualityReason = weak; return "light"; }
  return "quality";
})();
function lightFile(t) {
  return !IS_LOCAL_PAGE && t && typeof t.light_file === "string"
    && t.light_file ? t.light_file : "";
}
function playsLight(t) { return shelfQuality === "light" && !!lightFile(t); }
function shelfFile(t) { return playsLight(t) ? t.light_file : t.file; }
/* Shelf gain_db: level between tracks, attenuation only (cycle 66). */
function shelfGainDb(t) {
  const g = t ? (playsLight(t) ? t.gain_db_light : t.gain_db) : null;
  return typeof g === "number" && isFinite(g) && g < 0 ? g : 0;
}
function applyShelfVolume(t) {
  try { audio.volume = Math.pow(10, shelfGainDb(t) / 20); } catch (e) {}
}
function honestBytes(n) {
  return typeof n === "number" && isFinite(n) && n > 0 ? n : 0;
}
function sizedWords(words, n) {
  return words + (honestBytes(n) ? " · " + fmtBytes(n) : "");
}
function renderQuality() {
  const box = $("qualityChoice");
  if (!box) return;
  /* No light file on the shelf, no control promising one. */
  box.hidden = IS_LOCAL_PAGE || !shelfHasLight;
  if (box.hidden) return;
  const d = STR[lang];
  setText($("qualityLabel"), d.qualityLabel);
  [["qualityHigh", "quality", d.qualityHigh],
   ["qualityLight", "light", d.qualityLight]].forEach(([id, mode, words]) => {
    const btn = $(id);
    if (!btn) return;
    setText(btn, words);
    btn.setAttribute("aria-pressed", String(shelfQuality === mode));
    if (btn.classList) btn.classList.toggle("is-active", shelfQuality === mode);
  });
  setText($("qualityNote"),
    (qualityReason === "slow" ? d.qualityWhySlow
      : qualityReason === "save-data" ? d.qualityWhySaveData : "")
    + (shelfQuality === "light" ? d.qualityNoteLight : d.qualityNoteQuality)
    + (qualityReason === "choice" ? d.qualityRemembered : ""));
}
function setQuality(next) {
  if (IS_LOCAL_PAGE || (next !== "light" && next !== "quality")) return;
  shelfQuality = next;
  qualityReason = "choice";   /* even the mode already on: it was tapped */
  try { localStorage.setItem(QUALITY_KEY, next); } catch (e) {}
  const t = !netPlay && current >= 0 ? tracks[current] : null;
  if (t && lightFile(t) && !audioFormatRefused && audio.src
      && playsLight(t) !== loadedShelfLight) {
    /* The track in the player changes file, nothing else: same
       second (a seek still waiting for metadata included), same
       speed, playing or paused as it was. An unplayed link stays
       unplayed, so the saved place is still untouchable. Reloading
       at the place does fetch the other encoding from there -- that
       is what the tap asked for, and waiting for the next track
       would leave a weak connection chewing the heavy file. */
    const dur = knownDuration();
    const pos = pendingStart !== null ? pendingStart
      : pendingFraction !== null && dur ? pendingFraction * dur
      : (audio.currentTime || 0);
    const wasPlaying = !audio.paused;
    recordPosition();
    clearAudioError();
    loadedShelfLight = playsLight(t);
    audio.src = shelfFile(t);
    applyShelfVolume(t);
    audio.playbackRate = Number($("speed").value);
    if (pos > 0) seekWhenReady(pos);
    else { pendingStart = null; pendingFraction = null; }
    if (wasPlaying) audio.play().catch(showAudioError);
  }
  renderQuality();
  renderShelf();   /* every card reprices what its tap will cost */
  updateNow();
}
if ($("qualityHigh")) {
  $("qualityHigh").addEventListener("click", () => setQuality("quality"));
}
if ($("qualityLight")) {
  $("qualityLight").addEventListener("click", () => setQuality("light"));
}

function fmt(s) {
  /* Hours once there are hours: a two-hour audiobook read "125:30"
     here while the offline player already said "2:05:30". Under an
     hour nothing changes, so shelf badges keep their short shape. */
  if (!isFinite(s) || s < 0) s = 0;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = Math.floor(s % 60);
  return (h ? h + ":" + String(m).padStart(2, "0") : m)
    + ":" + String(r).padStart(2, "0");
}
function fmtLong(s) {
  const mins = Math.round((s || 0) / 60);
  return mins + " min";
}
function title(t) { return lang === "pt" ? (t.title_pt || t.title_en) : (t.title_en || t.title_pt); }
function notes(t) { return lang === "pt" ? (t.notes_pt || "") : (t.notes_en || ""); }
function attribution(t) { return lang === "pt" ? (t.attribution_pt || "") : (t.attribution_en || ""); }
function performer(t) {
  return lang === "en" ? (t.performer_en || t.performer || "") : (t.performer || "");
}
/* Short author name for the card and for alphabetical order:
   "Ludwig van Beethoven" -> "Beethoven", "Chiquinha Gonzaga" -> "Gonzaga". */
function shortName(composer) {
  const parts = String(composer || "?").trim().split(/\s+/);
  return parts[parts.length - 1];
}
function initials(name) {
  return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}
/* The shelf data says "Public domain"; a Portuguese page must not
   show an English badge (nor an English page a Portuguese one from
   the network). CC0 and people's own license words pass through. */
function licenseWord(license) {
  const s = String(license || "");
  if (/^(public domain|domínio público)$/i.test(s.trim())) {
    return STR[lang].licensePublicDomain;
  }
  if (/^(minha obra, compartilho livremente|my own work, shared freely)$/i
      .test(s.trim())) return STR[lang].redeAddLicenseOwn;
  return s;
}
/* A node names its own shelf in Portuguese and signs that name
   into its catalog ("Prateleira VOX " + the first 8 hex of its
   key, or "local" before a key exists; a blocked curator whose
   catalog is gone falls back to "Curador " + 12 hex + an ellipsis
   -- both in network.py). That is our wording, not a person's, so
   an English page must not show it in Portuguese. Only those exact
   generated shapes are reworded: a name somebody chose -- even one
   starting with the same words -- passes through untouched. */
function curatorName(name) {
  const s = String(name == null ? "" : name);
  let m = s.match(/^Prateleira VOX ([0-9a-f]{8})$/);
  if (m) return STR[lang].redeShelfName(m[1]);
  if (s === "Prateleira VOX local") return STR[lang].redeShelfLocal;
  m = s.match(/^Curador ([0-9a-f]{12})…$/);
  if (m) return STR[lang].redeCuratorFallback(m[1]);
  return s;
}
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
/* A control heard alone must say what it acts on (cycle 52: 24 works
   were 24 buttons all named "Listen", and "Remove from this device"
   never said what). The visible words stay short; the accessible
   name carries the title, as the shelf's Listen already did. */
function named(words, what) {
  return ' aria-label="' + esc(words + ": " + what) + '"';
}
/* Rewriting identical text is still a mutation, and a live region
   mutated is a live region spoken: the 5-second poll read the whole
   network status aloud over the book, unchanged, forever (measured
   6 live mutations in 16 s standing still). Only a real change writes. */
function setText(el, text) {
  if (el && el.textContent !== text) el.textContent = text;
}

/* A downloaded track must be findable in a downloads folder months
   later: "Johann Sebastian Bach - Variações Goldberg, BWV 988 —
   Ária.ogg", never the shelf slug the file happens to carry. The
   title follows the page language; characters real filesystems
   refuse (a colon in a title is normal music metadata, and Windows
   rejects it) become spaces, trailing dots/spaces go, the name is
   capped well inside filesystem limits, and the file's own
   extension is kept exactly. */
function downloadName(t, light) {
  const found = String((t && (light ? t.light_file : t.file)) || "")
    .split(/[?#]/)[0]
    .match(/\.([A-Za-z0-9]{1,8})$/);
  const ext = found ? "." + found[1].toLowerCase() : "";
  let base = [t && t.composer, (t && (title(t) || t.id)) || ""]
    .filter(Boolean).join(" - ")
    .replace(/[\u0000-\u001f\u007f<>:"\/\\|?*]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^[\s.\-]+|[\s.]+$/g, "");
  if (base.length > 180) base = base.slice(0, 180).replace(/[\s.]+$/, "");
  /* The light file must not land on the original's name in a
     downloads folder: same work, said which encoding it is. */
  return (base || "VOX")
    + (light ? (lang === "pt" ? " (leve)" : " (light)") : "") + ext;
}

/* Authors of one category, alphabetical by short name, each with the
   global indexes of their tracks in shelf order. */
function authorsOf(cat) {
  const byComposer = new Map();
  tracks.forEach((t, i) => {
    if (!cat.match(t)) return;
    if (!byComposer.has(t.composer)) byComposer.set(t.composer, []);
    byComposer.get(t.composer).push(i);
  });
  return [...byComposer.entries()]
    .map(([composer, indexes]) => ({
      composer,
      indexes,
      seconds: indexes.reduce((a, i) => a + (tracks[i].duration_seconds || 0), 0),
    }))
    .sort((a, b) => shortName(a.composer).localeCompare(shortName(b.composer), "pt-BR"));
}

function applyLang() {
  const d = STR[lang];
  document.documentElement.lang = lang === "pt" ? "pt-BR" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (typeof d[k] === "string") el.textContent = d[k];
  });
  $("langPt").classList.toggle("is-active", lang === "pt");
  $("langEn").classList.toggle("is-active", lang === "en");
  $("langPt").setAttribute("aria-pressed", String(lang === "pt"));
  $("langEn").setAttribute("aria-pressed", String(lang === "en"));
  renderStepControls();
  $("backBtn").setAttribute("aria-label", d.back15);
  $("forwardBtn").setAttribute("aria-label", d.forward30);
  $("shelfSearch").setAttribute("placeholder", d.searchPlaceholder);
  if ($("redeSearch")) $("redeSearch").setAttribute("placeholder", d.redeSearchPlaceholder);
  $("categoryChips").setAttribute("aria-label", d.categoriesLabel);
  renderSearchClears();
  renderNetSort();
  $("seek").setAttribute("aria-label", d.seek);
  if ($("player")) $("player").setAttribute("aria-label", d.playerLabel);
  $("sleep").setAttribute("aria-label", d.sleepLabel);
  Array.prototype.forEach.call($("sleep").options || [], (opt) => {
    opt.textContent = opt.value === "0" ? d.sleepOff : opt.value + " min";
  });
  renderSleep();
  renderInstalled();
  renderMore();
  renderContinue();
  renderPlayerError();
  renderPlayerLoading();
  renderOfflineNote();
  renderShelfError();
  renderQuality();
  /* The network renders live in net.js, which the public page
     never loads: every call to them sits behind netUi(), which is
     true only on a loopback page after net.js has run. On the
     public page these are skipped, and the sections they paint
     stay exactly as the page was born (hidden, empty). */
  if (netUi()) {
    renderNetFormMsgs();
    renderNetUpload();
    renderBundlePreview();
    renderNetBundleProgress();
  }
  renderShelf();
  if (netUi()) renderNetwork();
  updateNow();
  if (netUi()) {
    renderTranscript(); /* the open sheet follows the page language */
    renderChapterList(true);
  }
  setPlayingUI(!audio.paused && (current >= 0 || !!netPlay));
  syncPlayerSpace();
}

/* ---- Installed app: you already have VOX ------------------------------
   The installer copies this very page, without download/. Offering
   "Baixar o VOX" inside the app was a 404 dead end with no site
   address anywhere and no version shown. Locally the section says
   what the person has and where the full shelf and the updates
   live; on the public site nothing changes. The installed page
   itself carries no installer size or SHA-256 at all: inside the
   .exe those numbers can never be exact (they exist only after it
   is built), so the payload builder swaps the download section
   for an honest one stamped data-vox-version, and the exact pins
   live only on the site. Only a raw repository file copy has no
   stamp (archives get the same generated section); there the version still comes from the installer link
   already on the page, whose pins name that file, not this copy. */
let pageVersion = null;
function installedVersion() {
  if (pageVersion !== null) return pageVersion;
  const section = $("baixar");
  const stamped = section && section.getAttribute
    ? (section.getAttribute("data-vox-version") || "") : "";
  if (/^[0-9][0-9A-Za-z.+-]*$/.test(stamped)) {
    pageVersion = stamped;
    return pageVersion;
  }
  const link = $("downloadExe");
  const href = link && link.getAttribute ? (link.getAttribute("href") || "") : "";
  const m = /Setup-([0-9][0-9A-Za-z.+-]*)\.exe/.exec(href);
  pageVersion = m ? m[1] : "";
  return pageVersion;
}
function renderInstalled() {
  if (!IS_LOCAL_PAGE) return;
  const d = STR[lang];
  const version = installedVersion();   /* before the section is replaced */
  const body = $("page");
  if (body && body.classList) body.classList.add("installed");
  $("appVersion").textContent = version;
  $("baixar").innerHTML =
    '<h2 id="downloadTitle">' + esc(d.installedTitle(version)) + "</h2>"
    + '<div class="how-grid"><article>'
    + "<h3>" + esc(d.installedSiteT) + "</h3>"
    + "<p>" + esc(d.installedText) + "</p>"
    + '<p class="download-action"><a class="btn-play" href="' + SITE_URL
    + '" target="_blank" rel="noopener">' + esc(d.installedSiteBtn) + "</a></p>"
    + '<p class="meta"><a href="' + SITE_URL + '" target="_blank" rel="noopener">'
    + SITE_URL + "</a></p>"
    + "</article><article>"
    + "<h3>" + esc(d.downloadHowT) + "</h3>"
    + "<p>" + esc(d.installedHow) + "</p>"
    /* A real exit, only where the local server exists: loopback
       http(s), never the public site and never a file: copy (there
       is no process to ask). Closing the window alone leaves VOX
       running quietly; this button is how a person actually
       quits, guarded server-side like every local mutation
       (loopback bind and Host, X-VOX header). */
    + (IS_LOOPBACK_PAGE
        ? '<p class="download-action"><button id="voxExitBtn" type="button" class="btn-ghost">'
          + esc(d.exitBtn) + '</button></p><p id="voxExitMsg" role="status" aria-live="polite"></p>'
        : "")
    + "</article></div>";
  const exitBtn = IS_LOOPBACK_PAGE ? $("voxExitBtn") : null;
  if (exitBtn) exitBtn.addEventListener("click", async () => {
    exitBtn.disabled = true;
    try {
      /* The place reaches the app before the app is asked to go. */
      recordPosition();
      await flushResumeMemory(true);
      const res = await fetch("/api/vox/sair",
        { method: "POST", headers: { "X-VOX": "1" } });
      if (!res.ok) throw new Error("sair " + res.status);
      if (audio && audio.pause) audio.pause();
      $("voxExitMsg").textContent = STR[lang].exitDone;
    } catch (e) {
      exitBtn.disabled = false;
      $("voxExitMsg").textContent = STR[lang].exitFail;
    }
  });
}

/* ---- Player space and the narrow-screen "Mais" ------------------------
   The fixed player changes height (narrow screen, Mais open, a share
   message); a guessed padding-bottom once hid the end of the page
   behind it, so the space is measured from the player itself. On a
   narrow screen the secondary controls (speed, sleep timer, copy
   link, download) live behind "Mais" instead of running off the
   edge of a 360px phone, as they measurably did. The sleep timer's
   countdown is the one exception: it sits in the player's centre,
   always visible while armed -- a timer you cannot see is a timer
   you think you never set. */
let playerOpen = false;
function renderMore() {
  const btn = $("moreBtn");
  if (!btn) return;
  btn.textContent = playerOpen ? STR[lang].less : STR[lang].more;
  btn.setAttribute("aria-expanded", String(playerOpen));
  btn.setAttribute("aria-label", STR[lang].moreLabel);
  const player = $("player");
  if (player && player.classList) player.classList.toggle("is-open", playerOpen);
}
function syncPlayerSpace() {
  const player = $("player");
  const body = $("page");
  if (!player || !body || !body.style || !player.offsetHeight) return;
  body.style.paddingBottom = (player.offsetHeight + 28) + "px";
  /* The same measured room for the keyboard: without it the browser
     scrolls a focused control into view under the fixed bar (31 of
     100 stops hidden at 400% zoom, cycle 52). */
  const root = document.documentElement;
  if (root && root.style) {
    root.style.scrollPaddingBottom = (player.offsetHeight + 28) + "px";
  }
  ["transcriptPanel", "chapterPanel"].forEach((id) => {
  const sheet = $(id);
  if (sheet && sheet.style) {
    sheet.style.bottom = (player.offsetHeight + 20) + "px";
    /* A short phone with a tall player must not cut the sheet's top
       off: it gets exactly the room above the player, and its list
       scrolls inside whatever that is. */
    if (typeof window !== "undefined" && window.innerHeight) {
      sheet.style.maxHeight = Math.min(560, Math.max(220,
        window.innerHeight - player.offsetHeight - 36)) + "px";
    }
  }
  });
}

/* Accent-insensitive matching so "nazare" finds "Nazareth" and
   "chiquinha" finds "Chiquinha Gonzaga" however the person types. */
function fold(s) {
  return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}
function categoryOf(t) {
  return CATEGORIES.find((c) => c.match(t)) || CATEGORIES[0];
}
function matchesQuery(t, raw) {
  const q = fold((raw === undefined ? query : raw).trim());
  if (!q) return true;
  /* People search the way they think -- "choro", "brasileira",
     "orquestra", "piano" -- not only by composer and title. So the
     haystack carries the notes and the category (title and note) in
     both languages, plus the plain Portuguese word for the English
     ensemble names the sources credit ("Czech National Symphony
     Orchestra" must answer to "orquestra"). */
  const cat = categoryOf(t);
  let hay = fold([t.composer, t.title_pt, t.title_en, t.performer,
                  t.performer_en, t.notes_pt, t.notes_en,
                  STR.pt[cat.title], STR.pt[cat.note],
                  STR.en[cat.title], STR.en[cat.note]].join(" "));
  if (hay.includes("orchestra")) hay += " orquestra";
  if (/\bband\b/.test(hay)) hay += " banda";
  if (hay.includes("strings")) hay += " cordas";
  return q.split(/\s+/).every((word) => hay.includes(word));
}

let searchSayToken = 0;
/* The count waits for a pause, like the other two searches: nine
   keystrokes were nine announcements, six of them the same words
   (cycle 52). The cards still answer at once; only the voice waits,
   and clearing speaks (silence) immediately. */
function saySearch(text) {
  const token = ++searchSayToken; /* newer words outrank the older */
  if (!text) { setText($("searchStatus"), ""); return; }
  window.setTimeout(() => {
    if (token === searchSayToken) setText($("searchStatus"), text);
  }, 150);
}
function renderShelf() {
  const d = STR[lang];
  const box = $("shelf");
  /* Playing a track redraws the shelf, and the focused button used
     to fall to BODY in the very moment the person wanted to pause
     (cycle 52). The network's own capture/restore, here too: the
     same control back, or that track's Listen. */
  const savedFocus = captureFocus(box);
  box.innerHTML = "";
  const totalMin = Math.round(tracks.reduce((a, t) => a + (t.duration_seconds || 0), 0) / 60);
  setText($("shelfCount"), tracks.length ? d.count(tracks.length, totalMin) : "");
  $("playShelfBtn").hidden = !tracks.length;
  if (!tracks.length) {
    saySearch("");
    box.innerHTML = '<div class="empty-state"><p class="empty-mark" aria-hidden="true">♪</p><p>'
      + esc(d.shelfEmpty) + "</p></div>";
    return;
  }
  if (query.trim()) renderSearch(box, d);
  else {
    saySearch("");
    if (view.type === "author") renderAuthor(box, d);
    else renderHome(box, d);
  }
  restoreFocus(box, savedFocus);
}

/* Search results: the matching tracks themselves, as cards, so one
   tap plays — no need to open the author first. */
function renderSearch(box, d) {
  const indexes = tracks
    .map((t, i) => (matchesQuery(t)
      && (catFilter === "all" || categoryOf(t).id === catFilter) ? i : -1))
    .filter((i) => i >= 0);
  saySearch(indexes.length ? d.searchResults(indexes.length) : "");
  if (!indexes.length) {
    /* A dead end with a door: "Bach" under the Brazilian chip said
       only "clear the search", and clearing it still hid Bach --
       the chip was half the cause, unnamed (reproduced). One tap
       here drops the words and the category together. */
    box.innerHTML = '<div class="empty-state"><p class="empty-mark" aria-hidden="true">♪</p><p>'
      + esc(d.searchNone) + '</p><p class="empty-action">'
      + '<button type="button" class="btn-play" data-whole-shelf="1">'
      + esc(d.showWholeShelf) + "</button></p></div>";
    box.querySelectorAll("[data-whole-shelf]").forEach((b) =>
      b.addEventListener("click", showWholeShelf));
    addNetBridge(box, d);
    return;
  }
  const list = document.createElement("div");
  list.className = "shelf";
  indexes.forEach((i) => list.appendChild(trackCard(tracks[i], i, d)));
  box.appendChild(list);
  wireTrackButtons(box);
  addNetBridge(box, d);
}
/* The two searches talk. A book that lives on the network, typed
   into the first box a returning person meets, used to answer
   "no track by that name here" and offer only clearing the words
   -- false in practice, with the other box screens below (hidden
   clients, cycle 51). Installed, once the local status has
   answered, the shelf result (the empty one above all) counts the
   network works the same words match, by the network search's own
   matching, without touching its query; one tap copies the words
   over, applies them by that search's own road and lands there.
   No status, or the public site, changes nothing at all. */
function scrollToSection(id) {
  const el = $(id);
  if (!el || typeof window === "undefined" || !window.scrollTo
      || !el.getBoundingClientRect) return;
  window.scrollTo({ top: Math.max(0,
    (window.scrollY || 0) + el.getBoundingClientRect().top - 12),
    behavior: "auto" });
}
let netBridgeToken = 0;
function addNetBridge(box, d) {
  /* The count waits for a pause, like the network search itself:
     folding two thousand haystacks measured ~90 ms, and the shelf
     box has no debounce of its own -- per keystroke that is jank
     on the cheap phone this player is for. A token, not a cleared
     timer: words typed since simply outrank the older count. */
  const token = ++netBridgeToken;
  if (!NET_LOCAL || !netStatus || !query.trim()) return;
  const words = query;
  window.setTimeout(() => {
    if (token !== netBridgeToken || query !== words || !netStatus) return;
    const b = netBridgeButton(d, words);
    if (b) box.appendChild(b);
  }, 150);
}
function netBridgeButton(d, words) {
  const n = (netStatus.works || [])
    .filter((w) => matchesNetQuery(w, words)).length;
  if (!n) return null;
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn-dl search-bridge";
  b.setAttribute("data-search-bridge", "rede");
  b.textContent = d.searchBridgeNet(n);
  b.addEventListener("click", () => {
    const field = $("redeSearch");
    if (field) field.value = words;
    applyNetQuery(words);
    renderSearchClears();
    scrollToSection("rede");
    if (field && field.focus) field.focus({ preventScroll: true });
  });
  return b;
}
/* And back: a network search that found nothing anywhere, when
   the shelf has that name, says so instead of a bare dead end.
   The category chip is dropped with the trip, or it could hide
   the very track the bridge counted. */
function goToShelfSearch() {
  query = netQuery;
  if ($("shelfSearch")) $("shelfSearch").value = query;
  catFilter = "all";
  document.querySelectorAll("#categoryChips .filter-chip").forEach((c) => {
    const active = c.getAttribute("data-cat") === "all";
    c.classList.toggle("is-active", active);
    c.setAttribute("aria-pressed", String(active));
  });
  renderSearchClears();
  renderShelf();
  scrollToSection("shelfSearch");
  const field = $("shelfSearch");
  if (field && field.focus) field.focus({ preventScroll: true });
}

function renderHome(box, d) {
  categoryOrder().forEach((cat) => {
    if (catFilter !== "all" && cat.id !== catFilter) return;
    const authors = authorsOf(cat);
    if (!authors.length) return;
    const section = document.createElement("section");
    section.className = "category";
    section.setAttribute("aria-label", d[cat.title]);
    const trackCount = authors.reduce((a, x) => a + x.indexes.length, 0);
    section.innerHTML =
      '<div class="category-head"><h3>' + esc(d[cat.title]) + "</h3>" +
      '<p class="category-meta">' + esc(d.authors(authors.length)) +
      " · " + esc(d.tracksWord(trackCount)) + "</p></div>" +
      '<p class="category-note">' + esc(d[cat.note]) + "</p>";
    const grid = document.createElement("div");
    grid.className = "author-grid";
    authors.forEach((a) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "author-card";
      card.setAttribute("data-author", a.composer);
      card.setAttribute("aria-label", a.composer + " — " + d.tracksWord(a.indexes.length));
      card.innerHTML =
        '<span class="author-monogram" aria-hidden="true">' + esc(initials(a.composer)) + "</span>" +
        '<span class="author-name">' + esc(shortName(a.composer)) + "</span>" +
        '<span class="author-full">' + esc(a.composer) + "</span>" +
        '<span class="author-meta">' + esc(d.tracksWord(a.indexes.length)) +
        " · " + fmtLong(a.seconds) + "</span>" +
        '<span class="author-go">' + esc(d.seeTracks) +
        ' <span aria-hidden="true">→</span></span>';
      grid.appendChild(card);
    });
    section.appendChild(grid);
    box.appendChild(section);
  });
  box.querySelectorAll("[data-author]").forEach((b) =>
    b.addEventListener("click", () => openAuthor(b.getAttribute("data-author"))));
}

function renderAuthor(box, d) {
  const cat = CATEGORIES.find((c) =>
    tracks.some((t) => t.composer === view.composer && c.match(t))) || CATEGORIES[0];
  const indexes = tracks
    .map((t, i) => (t.composer === view.composer ? i : -1))
    .filter((i) => i >= 0);
  const seconds = indexes.reduce((a, i) => a + (tracks[i].duration_seconds || 0), 0);

  const head = document.createElement("div");
  head.className = "author-head";
  head.innerHTML =
    '<button type="button" class="back-btn" data-back="1">' +
    '<span aria-hidden="true">←</span> ' + esc(d.back) + "</button>" +
    '<p class="author-crumb">' + esc(d[cat.title]) + "</p>" +
    '<h3 tabindex="-1" data-author-title="1">' + esc(view.composer) + "</h3>" +
    '<p class="category-meta">' + esc(d.tracksWord(indexes.length)) +
    " · " + fmtLong(seconds) + "</p>";
  box.appendChild(head);

  const list = document.createElement("div");
  list.className = "shelf";
  indexes.forEach((i) => list.appendChild(trackCard(tracks[i], i, d)));
  box.appendChild(list);

  box.querySelectorAll("[data-back]").forEach((b) =>
    b.addEventListener("click", goHome));
  wireTrackButtons(box);
}

/* Chapters a person can actually use, or none. Every track on the
   current shelf is one whole recording carrying a single marker at
   0:00 -- that is not chapters, and showing a chapters row (or
   promising chapters in the presentation text) would be a lie.
   Real chapters are at least two distinct starts inside the track,
   first one included: the old filter dropped the 0:00 chapter, so
   a chaptered work could never be restarted from its own card. */
function trackChapters(t) {
  const dur = Number(t.duration_seconds) || 0;
  const seen = new Set();
  const chapters = (Array.isArray(t.chapters) ? t.chapters : [])
    .filter((c) => {
      const at = Number(c && c.start_seconds);
      if (!isFinite(at) || at < 0 || (dur > 0 && at >= dur)) return false;
      if (seen.has(at)) return false;
      seen.add(at);
      return true;
    })
    .sort((a, b) => a.start_seconds - b.start_seconds);
  return chapters.length > 1 ? chapters : [];
}

function trackCard(t, i, d) {
  const card = document.createElement("article");
  card.className = "card" + (i === current && !audio.paused ? " is-playing" : "");
  card.id = "card-" + t.id;
  card.setAttribute("data-index", String(i));
  const chapters = trackChapters(t);
  const light = lightFile(t);
  const playBadge = light
    ? (playsLight(t) ? sizedWords(d.qualityBadgeLight, t.light_bytes)
                     : sizedWords(d.qualityBadgeQuality, t.bytes))
    : shelfQuality === "light" && shelfHasLight
      ? sizedWords(d.qualityBadgeOriginal, t.bytes)
      : (honestBytes(t.bytes) ? fmtBytes(t.bytes) : "");
  /* One discreet meta line: attribution, source, verification
     hash. The license already sits in the badge row above, so it
     is not repeated here. */
  const meta = [
    attribution(t) ? esc(attribution(t)) : "",
    t.source_page
      /* A new tab, always: in the installed app's own window (no
         address bar, no back button) a same-window link would
         expel the person from VOX and stop the music. */
      ? '<a href="' + esc(t.source_page) + '" target="_blank" rel="noopener"'
        + named(d.source, title(t)) + '>' + esc(d.source) + "</a>"
      : "",
    esc(d.hash) + ": " + esc((t.sha256 || "").slice(0, 16)) + "…",
  ].filter(Boolean).join(" · ");
  card.innerHTML =
    '<div class="card-top"><div class="cover" aria-hidden="true">' + esc(initials(t.composer)) + "</div>" +
    '<div class="card-head"><h4>' + esc(title(t)) + "</h4>" +
    '<p class="performer">' + esc(t.composer)
    + (performer(t) ? " · " + esc(performer(t)) : "") + "</p></div></div>" +
    '<p class="badge-row"><span class="badge badge-cat">' + esc(d[categoryOf(t).title]) + "</span>" +
    '<span class="badge">' + fmt(t.duration_seconds) + "</span>" +
    /* What the tap costs, before the tap: the installer said its
       size and a 9.6 MB track did not -- on a prepaid plan that is
       money. Only honest numbers from the catalog speak, and the
       number is always the file that will play in the mode chosen
       above: the light size when light will play (no size at all
       rather than the original's, if the catalog has none), and a
       track with no light version says "original" in light mode
       instead of quietly costing the heavy file. */
    (playBadge ? '<span class="badge">' + esc(playBadge) + "</span>" : "") +
    '<span class="badge">' + esc(licenseWord(t.license)) + "</span></p>" +
    (notes(t) ? '<p class="notes">' + esc(notes(t)) + "</p>" : "") +
    (chapters.length
      ? '<div class="chapters" role="group" aria-label="' + esc(d.chaptersLabel) + '">'
        + '<p class="chapters-label">' + esc(d.chaptersLabel) + "</p>"
        + chapters.map((c, n) =>
          '<button type="button" class="chip" data-chapter="' + i + ":" + c.start_seconds + '">' +
          esc((lang === "pt" ? c.title_pt || c.title_en : c.title_en || c.title_pt)
              || d.chapterN(n + 1))
          + " · " + fmt(c.start_seconds) + "</button>").join("") + "</div>"
      : "") +
    '<p class="meta">' + meta + "</p>" +
    '<div class="card-actions">' +
    '<button type="button" class="btn-play" data-play="' + i + '" aria-label="' + esc(d.listen) + ": " + esc(title(t)) + '">' +
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>' +
    "<span>" + esc(d.listen) + '</span><span class="eq" aria-hidden="true"><span></span><span></span><span></span><span></span></span></button>' +
    /* Both files, each under its own name and size, where a light
       version exists: the original is never silently swapped, and
       whoever keeps music on a cheap phone can keep the small one
       on purpose. The actions wrap, so 360px gets rows, not a
       sideways scroll. No light version, the old single button. */
    (light
      ? '<a class="btn-dl" href="' + esc(t.file) + '" download="'
        + esc(downloadName(t)) + '"' + named(d.downloadOriginal, title(t))
        + '>' + esc(sizedWords(d.downloadOriginal, t.bytes)) + "</a>"
        + '<a class="btn-dl" href="' + esc(light) + '" download="'
        + esc(downloadName(t, true)) + '"' + named(d.downloadLight, title(t))
        + '>' + esc(sizedWords(d.downloadLight, t.light_bytes)) + "</a>"
      : '<a class="btn-dl" href="' + esc(t.file) + '" download="'
        + esc(downloadName(t)) + '"' + named(d.download, title(t))
        + '>' + esc(d.download) + "</a>") + "</div>";
  return card;
}

function wireTrackButtons(box) {
  box.querySelectorAll("[data-play]").forEach((b) =>
    b.addEventListener("click", () => playTrack(Number(b.getAttribute("data-play")))));
  box.querySelectorAll("[data-chapter]").forEach((b) =>
    b.addEventListener("click", () => {
      const [i, s] = b.getAttribute("data-chapter").split(":");
      playTrack(Number(i), Number(s));
    }));
}

function scrollToShelf() {
  if (typeof window === "undefined" || !window.scrollTo) return;
  /* An author is the destination, not the shelf title above the
     search box and the chips: landing on the title put the author's
     own name at y=517 on a 360x740 phone, behind the fixed player
     that starts at y=520, and the first track wholly under it
     (measured in a real browser). The tools stay one scroll up;
     the author, the way back and the first tracks are the screen.
     Focus goes to the author's name too, so a keyboard or screen
     reader continues there instead of restarting at the top. */
  const author = view.type === "author" && !query.trim();
  const el = author ? $("shelf") : $("shelfTitle");
  if (!el || !el.getBoundingClientRect) return;
  window.scrollTo({ top: Math.max(0,
    window.scrollY + el.getBoundingClientRect().top - 12),
    behavior: "smooth" });
  if (author && document.querySelector) {
    const title = document.querySelector("[data-author-title]");
    if (title && title.focus) title.focus({ preventScroll: true });
  }
}
/* An author is a place, so it is a history entry. Without one,
   the phone back button -- the way back a phone person knows --
   left VOX altogether from an author page (reproduced in a real
   browser: author open, back, blank page), and the in-page back
   button dropped the shelf at the top, thousands of pixels from
   the author just visited. Same address, no hash touched, so a
   shared link keeps working exactly as before. */
function openAuthor(composer) {
  homeScrollY = typeof window !== "undefined" ? (window.scrollY || 0) : null;
  view = { type: "author", composer };
  try {
    window.history.pushState(
      { voxView: "author", composer, homeScrollY }, "");
  } catch (e) { /* file copies may refuse: the button still works */ }
  renderShelf();
  scrollToShelf();
}
function showHome() {
  view = { type: "home" };
  renderShelf();
  if (homeScrollY !== null && typeof window !== "undefined") {
    const y = homeScrollY;
    homeScrollY = null;
    window.scrollTo({ top: y, behavior: "instant" });
  } else scrollToShelf();
}
function goHome() {
  /* The button and the phone's back are one road, not two that
     drift apart: with our entry on top, going back is the move. */
  const state = typeof window !== "undefined" && window.history
    ? window.history.state : null;
  if (state && state.voxView === "author") { window.history.back(); return; }
  showHome();
}
function onVoxPopState(event) {
  const state = event && event.state;
  if (state && state.voxView === "author" && state.composer) {
    if (typeof state.homeScrollY === "number") {
      homeScrollY = state.homeScrollY;
    }
    view = { type: "author", composer: state.composer };
    renderShelf();
    scrollToShelf();
    return;
  }
  if (view.type === "author") showHome();
}

/* The step buttons must say -- and only offer -- what they will do.
   On a network work they walk chapters, yet they still announced
   "next track" and, on the last (or only) chapter, the next button
   stayed lit and silently did nothing when tapped. Previous stays
   available there because it really does something: it restarts
   the chapter being heard. */
function renderStepControls() {
  const d = STR[lang];
  const prev = $("prevBtn"), next = $("nextBtn");
  if (!prev || !next) return;
  /* Nothing chosen, nothing to step or seek in: those five controls
     sat lit and silently did nothing (reproduced). Play stays lit,
     because it really does start the shelf. */
  const empty = !netPlay && current < 0;
  /* Nothing chosen is a slim invitation, not a full dead console:
     the empty bar measured 193px on a 360px phone -- 30% of a
     640px screen, over the shelf a person came to browse -- five
     disabled controls and a seek bar to nowhere (real browser).
     Slim keeps the words, any message and the play that really
     starts the shelf; choosing anything brings the whole player
     back at once. */
  const bar = $("player");
  if (bar && bar.classList) bar.classList.toggle("is-empty", empty);
  if (empty && typeof playerOpen !== "undefined" && playerOpen) {
    playerOpen = false;
    if (typeof renderMore !== "undefined") renderMore();
  }
  ["backBtn", "forwardBtn", "seek"].forEach((id) => {
    const el = $(id);
    if (el) el.disabled = empty;
  });
  if (empty) {
    prev.setAttribute("aria-label", d.prev);
    next.setAttribute("aria-label", d.next);
    prev.disabled = true;
    next.disabled = true;
    return;
  }
  if (netPlay) {
    prev.setAttribute("aria-label", d.prevChapter);
    next.setAttribute("aria-label", d.nextChapter);
    prev.disabled = false;
    next.disabled = netPlay.chapter + 1 >= netPlay.chapters;
  } else {
    prev.setAttribute("aria-label", d.prev);
    next.setAttribute("aria-label", d.next);
    prev.disabled = false;
    next.disabled = false;
  }
}
function updateNow() {
  const d = STR[lang];
  renderStepControls();
  /* Transcript/chapter sheets belong to a network work and live in
     net.js: behind netUi() for the same reason as in applyLang.
     With no network work they only hid buttons the page already
     ships hidden, so skipping them changes nothing a person sees. */
  if (netUi()) { syncTranscript(false); syncChapterList(); }
  if (netPlay) {
    $("nowTitle").textContent = netPlay.title;
    $("nowSub").textContent = netPlay.author
      + (netPlay.chapters > 1
          ? " · " + (netPlay.split_parts ? d.redePart : d.redeChapter)(netPlay.chapter + 1, netPlay.chapters) : "");
    $("playerInitials").textContent = initials(netPlay.author);
    renderNetDownload();
    updateShareControl();
    updateMediaMetadata();
    return;
  }
  if (current < 0 || !tracks[current]) {
    /* Empty means empty. Removing the work being heard returned
       the words to "choose" but left the removed author's initials
       in the cover (and the work on the lock screen), a ghost of
       something no longer on the device. */
    $("nowTitle").textContent = d.choose;
    $("nowSub").textContent = "";
    $("playerInitials").textContent = "♪";
    $("downloadNow").hidden = true;
    updateShareControl();
    updateMediaMetadata();
    return;
  }
  const t = tracks[current];
  $("nowTitle").textContent = title(t);
  $("nowSub").textContent = t.composer + (performer(t) ? " · " + performer(t) : "");
  $("playerInitials").textContent = initials(t.composer);
  const dl = $("downloadNow");
  dl.href = t.file;   /* the player downloads the original, always */
  dl.setAttribute("download", downloadName(t));
  dl.textContent = lightFile(t)
    ? sizedWords(d.downloadOriginal, t.bytes) : d.download;
  dl.hidden = false;
  updateShareControl();
  updateMediaMetadata();
}

/* Lock-screen / headset controls (Media Session): on a cheap Android
   the phone stays in a pocket, so the system notification shows the
   track and composer and play/pause, seek and next/previous work
   without unlocking. Guarded throughout: a browser without Media
   Session simply keeps the in-page controls. */
function mediaSession() {
  try {
    return ("mediaSession" in navigator &&
            typeof MediaMetadata !== "undefined")
      ? navigator.mediaSession : null;
  } catch (e) { return null; }
}
function updateMediaMetadata() {
  const ms = mediaSession();
  if (!ms) return;
  const t = netPlay ? null : tracks[current];
  if (!netPlay && !t) {
    try { ms.metadata = null; ms.playbackState = "none"; } catch (e) {}
    return;
  }
  try {
    ms.metadata = new MediaMetadata({
      title: netPlay ? netPlay.title : title(t),
      artist: netPlay
        ? netPlay.author + (netPlay.chapters > 1
            ? " · " + (netPlay.split_parts ? STR[lang].redePart : STR[lang].redeChapter)(netPlay.chapter + 1, netPlay.chapters) : "")
        : t.composer + (performer(t) ? " · " + performer(t) : ""),
      album: "CypherAudio VOX",
      artwork: [{ src: "icon.svg", sizes: "any", type: "image/svg+xml" }],
    });
  } catch (e) {}
}
let mediaSecond = -1;
function updateMediaPosition(force) {
  const ms = mediaSession();
  if (!ms || typeof ms.setPositionState !== "function") return;
  if (!isFinite(audio.duration) || audio.duration <= 0) return;
  const second = Math.floor(audio.currentTime || 0);
  if (!force && second === mediaSecond) return;
  mediaSecond = second;
  try {
    ms.setPositionState({
      duration: audio.duration,
      playbackRate: audio.playbackRate || 1,
      position: Math.min(Math.max(audio.currentTime || 0, 0), audio.duration),
    });
  } catch (e) {}
}
function initMediaSession() {
  const ms = mediaSession();
  if (!ms || typeof ms.setActionHandler !== "function") return;
  const on = (action, handler) => {
    try { ms.setActionHandler(action, handler); } catch (e) {}
  };
  on("play", () => {
    if (audioFormatRefused) { renderPlayerError(); return; }
    if (placeUnloaded) startPlace();
    else if (netPlay || current >= 0) audio.play().catch(showAudioError);
    else if (tracks.length) playTrack(queue[0] != null ? queue[0] : 0);
  });
  on("pause", () => audio.pause());
  /* Stop keeps the place, like pause: zeroing first meant the
     asynchronous pause handler saved 0:00 and erased the very
     resume place this player exists to keep (reproduced). An
     audiobook stopped from a pocket resumes where it stopped. */
  on("stop", () => { recordPosition(); audio.pause(); });
  on("seekbackward", (details) =>
    skipBy(-((details && details.seekOffset) || 15)));
  on("seekforward", (details) =>
    skipBy((details && details.seekOffset) || 15));
  on("seekto", (details) => {
    if (details && isFinite(details.seekTime)) audio.currentTime = details.seekTime;
  });
  on("previoustrack", () => stepQueue(-1));
  on("nexttrack", () => stepQueue(1));
}

function setPlayingUI(playing) {
  /* Exactly one icon visible: the [hidden] rule in style.css wins over
     the button's own display, so play and pause never stack. */
  $("iconPlay").hidden = playing;
  $("iconPause").hidden = !playing;
  $("playBtn").setAttribute("aria-label", playing ? STR[lang].pause : STR[lang].play);
  document.querySelectorAll(".card").forEach((c) =>
    c.classList.toggle("is-playing",
      Number(c.getAttribute("data-index")) === current && playing));
  const ms = mediaSession();
  if (ms) {
    try { ms.playbackState = playing ? "playing" : "paused"; } catch (e) {}
  }
  updateMediaPosition(true);
}


/* Resume position + "Continue listening": closing the site or the
   installed app must not lose the listener's place -- listening
   happens around chores, on cheap phones, in short stretches.
   Positions are keyed by the track's verification hash (stable
   across shelf reordering, never an array index) and never leave
   this device. In the installed app they live in the app's own
   data directory (see initResumeMemory: browser storage is per
   origin, so a neighbouring launcher port made the whole memory
   look lost -- reproduced in a real browser, same profile); on
   the public site, a file copy, or an app too old to answer,
   localStorage on this device is the whole story, as before.
   Every storage access is guarded: unavailable, full or corrupt storage simply
   means no resume, never a broken player. */
const RESUME_KEY = "vox:shelf-resume:v1";
const RESUME_MIN_SECONDS = 5;   /* trivial starts are not saved */
const RESUME_END_SECONDS = 10;  /* this close to the end counts as finished */
const RESUME_MAX_ENTRIES = 100;
const RESUME_SHOWN = 6;
let continueShown = RESUME_SHOWN; /* session only: 6, or every place
                                     once the person asks (below) */
let pendingStart = null;        /* seek waiting for loadedmetadata */
let pendingBeyondEnd = null;    /* told, not clamped, when that seek
                                   lands past the real duration */
let lastResumeSave = 0;
let pendingFraction = null;     /* a seek dragged before metadata, when
                                   no duration is known yet to turn the
                                   bar's fraction into seconds */
let seekPreviewing = false;     /* cycle 75 (H3-58): the finger/key is
                                   still dragging the seek bar -- "input"
                                   only previews the place, "change"
                                   commits it, so a trembling hand does
                                   not make the audio jump on every
                                   tremor, save a place or clear the
                                   link hold before the person lets go */
let resumeCache = null;         /* the app's places, once it answered;
                                   null = browser storage is in charge */
let resumeGone = {};            /* tombstones: key -> taken out at (ms),
                                   so a stale browser copy on another
                                   port cannot resurrect a place */
let resumeKnown = null;         /* key -> JSON last stored, for the diff
                                   that sends one changed place, not all */
let resumeDirty = { set: {}, delete: {} };
let resumeTimer = null;
let resumeFlight = null;
let resumeDismissed = null;     /* key just taken out of "Continue
                                   listening" while it sits paused in
                                   the player; closing the app must not
                                   quietly put it back */
let placeUnloaded = false, netSettled = false;
let resumeSettled = !IS_LOOPBACK_PAGE;

function resumeStorage() {
  try { return localStorage; } catch (e) { return null; }
}
function trackKey(t) {
  const key = t && (t.sha256 || t.id || t.file);
  return key ? String(key) : "";
}
function loadResume(given) {
  /* No argument: the app's memory once it answered, else this
     browser's copy. An argument is a map to clean by these same
     rules -- what the app sent is not trusted more than storage. */
  if (given === undefined && typeof resumeCache !== "undefined"
      && resumeCache) return resumeCache;
  let data = given;
  if (data === undefined) {
    const store = resumeStorage();
    if (!store) return {};
    let raw;
    try { raw = store.getItem(RESUME_KEY); } catch (e) { return {}; }
    if (!raw) return {};
    /* A read cap, not only a write cap (hidden clients, cycle 44:
       5.14 MB / 60,000 hostile keys on a shared origin cost 1.4-2.4 s
       on every 5 s poll, and nothing self-healed while idle). A
       hundred legitimate places are well under 256 KiB, so more is
       corruption: drop it once instead of parsing it forever. */
    if (raw.length > 262144) {
      try { store.setItem(RESUME_KEY, "{}"); } catch (e) { /* blocked */ }
      return {};
    }
    try { data = JSON.parse(raw); } catch (e) { return {}; }
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) return {};
  const clean = {};
  Object.keys(data).forEach((key) => {
    const e = data[key];
    if (!key || key.length > 200 || !e || typeof e !== "object"
        || key === "__proto__" || key === "constructor"
        || key === "prototype") return;
    const pos = Number(e.pos), dur = Number(e.dur) || 0, at = Number(e.at);
    if (!isFinite(pos) || pos < 0 || pos > 86400) return;
    if (!isFinite(dur) || dur < 0 || dur > 86400) return;
    /* A phone whose clock ran far ahead and was corrected left
       entries dated years from now; sorting newest-first, a
       hundred of them evicted every real place forever
       (reproduced: 100 future rows, a real save, nothing real
       kept). A day of skew is a clock; more is corruption. */
    if (!isFinite(at) || at < 0 || at > Date.now() + 86400000) return;
    if (key.startsWith("net:")) {
      /* A network work: chapter + position inside it, plus the
         title/author so "Continue listening" can name it before
         the local network status answers. All local-only. */
      const chapter = Math.floor(Number(e.chapter));
      const chapters = Math.floor(Number(e.chapters));
      if (!/^[0-9a-f]{64}$/.test(key.slice(4))) return;
      if (!isFinite(chapter) || chapter < 0 || chapter > 9999) return;
      if (!isFinite(chapters) || chapters < 1 || chapters > 10000) return;
      if (chapter >= chapters) return;
      if (pos < RESUME_MIN_SECONDS && chapter === 0) return;
      clean[key] = { pos, dur, at, chapter, chapters,
        title: String(e.title || "").slice(0, 300),
        author: String(e.author || "").slice(0, 300) };
      return;
    }
    if (pos < RESUME_MIN_SECONDS) return;
    clean[key] = { pos, dur, at };
  });
  return clean;
}
function storeResume(map) {
  const keys = Object.keys(map)
    .sort((a, b) => map[b].at - map[a].at)
    .slice(0, RESUME_MAX_ENTRIES);
  const pruned = {};
  keys.forEach((k) => { pruned[k] = map[k]; });
  /* The diff first (it reads what was stored before), then the
     app's cache, then this browser's copy either way: on the
     public site it is the memory, in the app it is the mirror a
     crash or a silent backend falls back to, merged next open. */
  if (typeof resumeKnown !== "undefined" && resumeKnown
      && typeof noteResumeDiff === "function") noteResumeDiff(pruned);
  if (typeof resumeCache !== "undefined" && resumeCache) {
    resumeCache = pruned;
  }
  const store = resumeStorage();
  if (store) {
    try { store.setItem(RESUME_KEY, JSON.stringify(pruned)); }
    catch (e) { /* full or blocked: resume is a convenience, not a gate */ }
  }
}
/* ---- The memory is the app's, not the browser origin's --------------
   Installed, the places live in the app's data directory behind
   the same loopback gate as every mutation (Host, X-VOX -- the
   read too, so a random website can neither read nor write them),
   and never travel: not in the status, a catalog or any sync.
   Opening merges this browser's copy in -- the migration, and
   every later open the same way: per work the newest word wins, a
   tombstone at or after a place beats it, a tie keeps the app's,
   so the same copy sent again changes nothing. Listening sends
   only the place that changed, at most one write per ten seconds
   while it plays; pause, switching, hiding and closing flush at
   once. No answer (the public site never asks, an older app, a
   backend down) leaves browser storage in charge for the session
   -- the player never breaks and no place is erased for it. */
const RESUME_GONE_KEY = "vox:shelf-resume-gone:v1";
function resumeSnapshot(map) {
  const out = {};
  Object.keys(map).forEach((k) => { out[k] = JSON.stringify(map[k]); });
  return out;
}
function cleanResumeGone(data) {
  const clean = {};
  if (!data || typeof data !== "object" || Array.isArray(data)) return clean;
  Object.keys(data).slice(0, 1000).forEach((key) => {
    const at = Number(data[key]);
    if (key && key.length <= 200 && key !== "__proto__"
        && isFinite(at) && at >= 0 && at <= Date.now() + 172800000) {
      clean[key] = at;
    }
  });
  const keys = Object.keys(clean).sort((a, b) => clean[b] - clean[a]);
  keys.slice(200).forEach((k) => { delete clean[k]; });
  return clean;
}
function noteResumeDiff(pruned) {
  Object.keys(pruned).forEach((k) => {
    if (resumeKnown[k] !== JSON.stringify(pruned[k])) {
      resumeDirty.set[k] = pruned[k];
      delete resumeDirty.delete[k];
      delete resumeGone[k];
    }
  });
  Object.keys(resumeKnown).forEach((k) => {
    if (k in pruned) return;
    /* Taken out, finished or pushed past the cap: a tombstone
       just past the place itself, so a skewed clock's future
       stamp cannot outvote the person's own tap. */
    let was = 0;
    try { was = Number(JSON.parse(resumeKnown[k]).at) || 0; } catch (e) {}
    const stamp = Math.max(Date.now(), was + 1);
    resumeGone[k] = stamp;
    resumeDirty.delete[k] = stamp;
    delete resumeDirty.set[k];
  });
  resumeKnown = resumeSnapshot(pruned);
  resumeGone = cleanResumeGone(resumeGone);
  const store = resumeStorage();
  if (store) {
    try { store.setItem(RESUME_GONE_KEY, JSON.stringify(resumeGone)); }
    catch (e) { /* the app's copy still carries it */ }
  }
  if (resumeCache) scheduleResumeFlush();
}
function scheduleResumeFlush() {
  if (resumeTimer !== null) return; /* ten seconds from the first
                                       change, never pushed back */
  resumeTimer = setTimeout(() => {
    resumeTimer = null;
    flushResumeMemory();
  }, 10000);
}
function adoptResumeMemory(data) {
  resumeCache = loadResume(data.places);
  resumeGone = cleanResumeGone(data.gone);
  Object.keys(resumeGone).forEach((k) => { delete resumeCache[k]; });
  resumeKnown = resumeSnapshot(resumeCache);
  const store = resumeStorage();
  if (store) {
    try {
      store.setItem(RESUME_KEY, JSON.stringify(resumeCache));
      store.setItem(RESUME_GONE_KEY, JSON.stringify(resumeGone));
    } catch (e) { /* blocked storage: the app's memory still works */ }
  }
  if (typeof renderContinue === "function") renderContinue();
}
function resumeAsk(init) {
  return Promise.resolve()
    .then(() => fetch("/api/rede/memoria", init))
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
}
function flushResumeMemory(closing) {
  if (!resumeCache || resumeFlight
      || (!Object.keys(resumeDirty.set).length
          && !Object.keys(resumeDirty.delete).length)) {
    return resumeFlight || Promise.resolve();
  }
  if (resumeTimer !== null) { clearTimeout(resumeTimer); resumeTimer = null; }
  const sending = resumeDirty;
  resumeDirty = { set: {}, delete: {} };
  const body = JSON.stringify(sending);
  resumeFlight = resumeAsk({
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VOX": "1" },
    body,
    /* Closing the app must not drop the last place; browsers cap
       a keepalive body, and one changed place is far under it. */
    keepalive: !!closing && body.length < 60000,
  }).then((data) => {
    resumeFlight = null;
    if (Object.keys(resumeDirty.set).length
        || Object.keys(resumeDirty.delete).length) {
      flushResumeMemory(); /* listened on during the flight: newer */
      return;
    }
    if (data && data.places) adoptResumeMemory(data);
  }).catch(() => {
    resumeFlight = null;
    /* Nothing is lost for a silent backend: the changes wait in
       hand and in this browser's mirror, tried again in ten
       seconds and merged on the next open either way. */
    ["set", "delete"].forEach((kind) => {
      Object.keys(sending[kind]).forEach((k) => {
        if (!(k in resumeDirty.set) && !(k in resumeDirty.delete)) {
          resumeDirty[kind][k] = sending[kind][k];
        }
      });
    });
    scheduleResumeFlush();
  });
  return resumeFlight;
}
function initResumeMemory() {
  if (!IS_LOOPBACK_PAGE) return; /* site and file copy: as before */
  const store = resumeStorage();
  let gone = null;
  try { gone = store && JSON.parse(store.getItem(RESUME_GONE_KEY)); }
  catch (e) { gone = null; }
  resumeGone = cleanResumeGone(gone);
  resumeKnown = resumeSnapshot(loadResume());
  resumeAsk({ headers: { "X-VOX": "1" } })
    .then((data) => {
      if (!data || !data.places || typeof data.places !== "object") {
        throw new Error("no memory here");
      }
      const local = loadResume(); /* fresh: a save during the ask rides */
      if (!Object.keys(local).length && !Object.keys(resumeGone).length) {
        return data;
      }
      return resumeAsk({
        method: "POST",
        headers: { "Content-Type": "application/json", "X-VOX": "1" },
        body: JSON.stringify({ merge: { places: local, gone: resumeGone } }),
      });
    })
    .then((data) => {
      const pending = resumeDirty; /* listened during the merge */
      resumeDirty = { set: {}, delete: {} };
      adoptResumeMemory(data);
      Object.keys(pending.set).forEach((k) => {
        resumeCache[k] = pending.set[k]; delete resumeGone[k];
      });
      Object.keys(pending.delete).forEach((k) => {
        delete resumeCache[k]; resumeGone[k] = pending.delete[k];
      });
      resumeKnown = resumeSnapshot(resumeCache);
      resumeDirty = pending;
      flushResumeMemory();
      renderContinue();
    })
    .catch(() => { resumeDirty = { set: {}, delete: {} }; })
    .then(() => { resumeSettled = true; restorePlace(); });
}
function forgetResume(key) {
  if (!key) return;
  const map = loadResume();
  if (key in map) { delete map[key]; storeResume(map); }
}
function netResumeKey(workId) { return "net:" + workId; }
function saveNetPlace(chapter, pos, dur) {
  if (!netPlay || netPlay.placeHeld) return; /* see listenNetWork */
  const key = netResumeKey(netPlay.work_id);
  if (chapter === 0 && pos < RESUME_MIN_SECONDS) { forgetResume(key); return; }
  const map = loadResume();
  map[key] = { pos, dur: dur || 0, at: Date.now(), chapter,
    chapters: netPlay.chapters, title: netPlay.title, author: netPlay.author };
  storeResume(map);
  lastResumeSave = Date.now();
}
/* Save whatever is loaded -- shelf track or network work -- applying
   the trivial-start and finished rules. A network work saves its
   chapter too: pausing at the end of a middle chapter resumes at
   the next chapter, never nowhere, and only finishing the last
   chapter clears the place. A pending resume seek suppresses
   saving, so the 0:00 a fresh <audio> reports can never erase it. */
function recordPosition() {
  if (pendingStart !== null || pendingFraction !== null) return;
  /* "Tirar da lista" on the work paused in the player used to be
     undone by the very next save -- pagehide on closing the app put
     it straight back (reproduced in a real browser). The dismissal
     holds while it stays paused; pressing play is a new intent and
     clears it, so a place heard again is saved again. */
  const hereKey = netPlay ? netResumeKey(netPlay.work_id)
    : (current >= 0 && tracks[current] ? trackKey(tracks[current]) : "");
  if (resumeDismissed && resumeDismissed === hereKey) {
    if (audio.paused) return;
    resumeDismissed = null;
  }
  /* A deep link loaded paused and not yet played or seeked by the
     person must never overwrite (or erase) the saved resume place:
     pagehide, tab switches and stray pause events all land here. */
  if (unplayedLink && !netPlay) return;
  /* Audio this browser cannot play has no place to save, shelf
     track or network chapter: the clock still shows whatever
     sounded before it, and a ghost place would erase the real one. */
  if (audioFormatRefused) return;
  if (netPlay) {
    if (netPlay.finished || netPlay.placeHeld) return;
    /* finished stays finished; a held place stays held */
    const pos = audio.currentTime;
    if (!isFinite(pos)) return;
    const dur = isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
    if (dur > 0 && pos >= dur - RESUME_END_SECONDS) {
      if (netPlay.chapter + 1 < netPlay.chapters) {
        saveNetPlace(netPlay.chapter + 1, 0, 0);
      } else forgetResume(netResumeKey(netPlay.work_id));
      return;
    }
    saveNetPlace(netPlay.chapter, pos, dur);
    return;
  }
  if (current < 0 || !tracks[current]) return;
  const t = tracks[current];
  const key = trackKey(t);
  const pos = audio.currentTime;
  if (!key || !isFinite(pos)) return;
  const dur = isFinite(audio.duration) && audio.duration > 0
    ? audio.duration : (t.duration_seconds || 0);
  if (pos < RESUME_MIN_SECONDS || (dur > 0 && pos >= dur - RESUME_END_SECONDS)) {
    forgetResume(key);
    return;
  }
  const map = loadResume();
  map[key] = { pos, dur: dur || 0, at: Date.now() };
  storeResume(map);
  lastResumeSave = Date.now();
}
function savedPosition(t) {
  const entry = loadResume()[trackKey(t)];
  if (!entry) return null;
  const dur = t.duration_seconds || entry.dur || 0;
  if (dur > 0 && entry.pos >= dur - RESUME_END_SECONDS) {
    forgetResume(trackKey(t));
    return null;
  }
  return entry.pos;
}
/* Apply a starting seek once metadata exists. The latest intent
   wins: a chapter tap or a new track replaces any pending resume. */
function seekWhenReady(seconds, onBeyondEnd) {
  /* Most seeks clamp quietly -- a resume a second past a re-encoded
     end should just land near the end. A transcript passage is a
     promise about a place, so its caller passes onBeyondEnd: past
     the real duration nothing moves and the person is told, instead
     of the last second playing as if it were the passage. Returns
     false only when that refusal is already known. */
  pendingStart = seconds;
  pendingFraction = null;   /* the latest intent wins, either shape */
  pendingBeyondEnd = onBeyondEnd || null;
  let refused = false;
  const apply = () => {
    audio.removeEventListener("loadedmetadata", apply);
    if (pendingStart === null) return;
    const target = pendingStart;
    const beyond = pendingBeyondEnd;
    pendingStart = null;
    pendingBeyondEnd = null;
    const dur = isFinite(audio.duration) && audio.duration > 0
      ? audio.duration : 0;
    if (beyond && dur && target >= dur) { refused = true; beyond(dur); return; }
    try {
      audio.currentTime = dur
        ? Math.min(target, Math.max(0, dur - 1)) : target;
    } catch (e) {}
  };
  if (audio.readyState >= 1) apply();
  else audio.addEventListener("loadedmetadata", apply);
  return !refused;
}
/* Skipping and dragging before the metadata arrives -- the normal
   case on a slow connection, a deep link or a resume still loading.
   The bar and the +/- buttons used to read a <audio> that reported
   0:00 and no duration: dragging threw the pending place away and
   landed nowhere, and +30s/-15s were silently ignored, the pending
   seek then landing on the un-skipped second (all reproduced in a
   real browser in the pre-metadata state). Now the intent itself
   moves: a skip adjusts the place the person is looking at, and a
   drag becomes a pending seek -- in seconds when a duration is
   known (the shelf always knows), as a fraction applied on
   loadedmetadata when none is. */
function knownDuration() {
  if (isFinite(audio.duration) && audio.duration > 0) return audio.duration;
  const t = !netPlay && current >= 0 ? tracks[current] : null;
  return (t && t.duration_seconds) || 0;
}
function renderSeekAria(pos, dur) {
  /* The bar is 0-1000; a screen reader must hear the time, not
     "200". The offline player already said it this way. */
  $("seek").setAttribute("aria-valuetext",
    dur > 0 ? fmt(pos) + " / " + fmt(dur) : fmt(pos));
}
function skipBy(delta) {
  if (audioFormatRefused) { renderPlayerError(); return; }
  if (!netPlay && current < 0) return;   /* nothing loaded: no ghost */
  if (pendingFraction !== null) return;  /* no duration to skip within */
  clearLinkHold();
  if (netPlay && delta < 0) netPlay.finished = false;
  const dur = isFinite(audio.duration) && audio.duration > 0
    ? audio.duration : 0;
  const base = pendingStart !== null ? pendingStart : (audio.currentTime || 0);
  let target = Math.max(0, base + delta);
  if (dur) target = Math.min(dur, target);
  if (pendingStart !== null || audio.readyState < 1) seekWhenReady(target);
  else audio.currentTime = target;
  renderSeekAria(target, dur || knownDuration());
}
/* Cycle 75 (H3-58): preview a seek while the bar is being dragged.
   Only the words move -- the current-time text and the bar's spoken
   value follow the fraction over the known duration. The audio does
   NOT move, no place is recorded and the link hold is NOT cleared:
   all of that belongs to the commit on "change" (seekToFraction).
   With no known duration there is no honest time to show, so the
   preview says the fraction itself and leaves the clock alone; the
   commit then takes the existing pendingFraction path. */
function previewSeekFraction(fraction) {
  if (!isFinite(fraction)) return;
  fraction = Math.min(1, Math.max(0, fraction));
  seekPreviewing = true;
  const dur = knownDuration();
  if (dur > 0) {
    const pos = fraction * dur;
    $("curTime").textContent = fmt(pos);
    renderSeekAria(pos, dur);
  } else {
    $("seek").setAttribute("aria-valuetext",
      Math.round(fraction * 100) + "%");
  }
}
function seekToFraction(fraction) {
  if (audioFormatRefused) { renderPlayerError(); return; }
  if (!isFinite(fraction)) return;
  fraction = Math.min(1, Math.max(0, fraction));
  clearLinkHold();   /* the person's own seek wins over any resume */
  if (netPlay) netPlay.finished = false;
  const dur = isFinite(audio.duration) && audio.duration > 0
    ? audio.duration : 0;
  if (dur) {
    pendingStart = null; pendingFraction = null; pendingBeyondEnd = null;
    audio.currentTime = fraction * dur;
    renderSeekAria(audio.currentTime, dur);
  } else if (knownDuration()) {
    seekWhenReady(fraction * knownDuration());
    renderSeekAria(fraction * knownDuration(), knownDuration());
  } else {
    pendingStart = null; pendingBeyondEnd = null;
    pendingFraction = fraction;
  }
}
/* The 5-second poll used to rebuild every card and continue row
   even when nothing had changed, so keyboard and screen-reader
   focus fell to the body every few seconds (reproduced: a focused
   card button, one poll, activeElement BODY). Now an unchanged
   signature rebuilds nothing, and a real change -- a chapter that
   just arrived included -- puts focus back on the same work and
   action, or on that work's Listen button when the action itself
   is gone. Header words still update every poll. */
const FOCUS_ATTRS = ["data-net-listen", "data-net-download",
  "data-net-cancel", "data-net-pause", "data-net-pin", "data-net-remove", "data-net-block",
  "data-net-unblock", "data-net-bundle", "data-curator",
  "data-net-dismiss", "data-net-more", "data-net-unwait",
  "data-net-details", "data-net-chapters",
  "data-play", "data-chapter", "data-author", "data-back",
  "data-continue", "data-continue-remove", "data-continue-more"];
function captureFocus(box) {
  const a = document.activeElement;
  if (!a || typeof a.getAttribute !== "function") return null;
  if (box && typeof box.contains === "function" && !box.contains(a)) {
    return null;
  }
  /* A folded chapter list is focused through its <summary>; the
     name lives on the <details> around it. */
  for (const el of [a, a.parentElement]) {
    if (!el || typeof el.getAttribute !== "function") continue;
    for (const attr of FOCUS_ATTRS) {
      const value = el.getAttribute(attr);
      if (value != null) return { attr, value, acao: el.getAttribute("data-acao") };
    }
  }
  return null;
}
function restoreFocus(box, saved) {
  if (!saved || !box || typeof box.querySelectorAll !== "function") return;
  const find = (attr, value) => [...box.querySelectorAll("[" + attr + "]")]
    .find((el) => el.getAttribute(attr) === (value != null ? value : saved.value)
      && (attr !== "data-curator" || !saved.acao
          || el.getAttribute("data-acao") === saved.acao));
  /* A dismiss button names its message ("obra:<id>"), the Listen
     button the work alone: without stripping the prefix, closing a
     notice dropped focus to BODY (reproduced). */
  let el = find(saved.attr)
    || (saved.attr.startsWith("data-net-")
        ? find("data-net-listen",
               String(saved.value).replace(/^obra:/, "")) : null)
    /* A chapter chip gone (the card changed shape): that track's
       Listen, never the top of the page. */
    || (saved.attr === "data-chapter"
        ? find("data-play", String(saved.value).split(":")[0]) : null);
  if (el && saved.attr === "data-net-chapters"
      && typeof el.querySelector === "function") {
    el = el.querySelector("summary") || el;
  }
  if (el && typeof el.focus === "function") el.focus({ preventScroll: true });
}
/* Removing the focused row dropped keyboard/screen-reader focus
   to BODY, restarting the page from the top (reproduced). The
   next row takes it, or the shelf search when the list emptied. */
function focusAfterContinueRemove(list) {
  const next = (list && list.querySelector("[data-continue]"))
    || $("shelfSearch");
  if (next && typeof next.focus === "function") {
    next.focus({ preventScroll: true });
  }
}

/* Pausing from the middle of the page cost 117 Tabs in real Chromium
   (24 network works, cycle 52; 134 from the top of an empty page,
   worse with a full catalog), and the same road back. Alt+P -- P for
   pausar and player, one key in both languages, never a bare letter
   (WCAG 2.1.4, and screen-reader quick navigation owns bare keys) --
   alternates between where the person is and Play/Pause. The fixed
   bar is already on screen, so going never scrolls the page and the
   visual place stays; the bar itself scrolls inside since cycle 52,
   so only the bar is nudged when Play sits outside it at extreme
   zoom. Coming back reuses capture/restoreFocus: a poll may redraw
   the card while focus is in the player, and the same work's new
   button is the destination, the shelf search the honest floor,
   never BODY. Arriving by Tab with no place saved, Alt+P only lands
   on Play; it invents no jump away. */
let focusBeforePlayer = null;
function goToPlayer() {
  const player = $("player"), play = $("playBtn");
  if (!player || !play) return;
  const inside = (el) => !!(el && typeof player.contains === "function"
    && player.contains(el));
  const a = document.activeElement;
  if (inside(a) && focusBeforePlayer) {
    const back = focusBeforePlayer; focusBeforePlayer = null;
    if (back.el && back.el.isConnected !== false && !back.el.hidden
        && !back.el.disabled && typeof back.el.focus === "function") {
      back.el.focus(); /* no preventScroll: the card must reappear */
    }
    if (document.activeElement === a && back.saved) {
      restoreFocus(document, back.saved);
      /* restoreFocus holds still for redraws; a deliberate return
         shows the place (scroll-padding keeps the bar off it). */
      const el = document.activeElement;
      if (el && el !== a && typeof el.scrollIntoView === "function") {
        el.scrollIntoView({ block: "nearest" });
      }
    }
    if (document.activeElement === a
        || !document.activeElement
        || document.activeElement.tagName === "BODY") {
      $("shelfSearch").focus();
    }
    return;
  }
  if (a && a !== document.body && a.tagName !== "BODY" && !inside(a)) {
    focusBeforePlayer = { el: a, saved: captureFocus(document) };
  }
  play.focus({ preventScroll: true });
  if (typeof play.getBoundingClientRect === "function"
      && typeof player.getBoundingClientRect === "function") {
    const b = play.getBoundingClientRect(), p = player.getBoundingClientRect();
    if (b.top < p.top) player.scrollTop -= p.top - b.top;
    else if (b.bottom > p.bottom) player.scrollTop += b.bottom - p.bottom;
  }
}
let netRenderKey = "";
/* Cards drawn per network group this session (60 until the person
   asks for more). Measured in real Chromium at 360px, CPU 4x,
   synthetic works: one full legal catalog (2,000 works) took
   seconds to draw and seconds per search keystroke, and every
   5-second poll during a download repainted all of it -- a screen
   frozen for as long as the download lasted. The search still
   sees every work and "Show more" reaches the rest in pages of
   60, so the cap hides nothing without a road to it. A new search
   starts the pages over. */
let netCardCaps = {};
let continueRenderKey = "";
/* Continue measures the book, not the chapter it stopped in: part
   3 of 180 at 9 of 10 minutes read "1:00 left" with the bar at 90%.
   Complete measured chapter durations give the exact whole; without
   them the bar counts chapters and no hours are invented. One
   chapter (and every shelf track) keeps today's words exactly. */
function continueProgress(entry, dur, chapters, durations) {
  const pos = Math.max(0, Number(entry && entry.pos) || 0);
  if (!(chapters > 1)) {
    return { left: dur > pos ? dur - pos : null,
             pct: dur > 0 ? Math.min(100, Math.max(0,
               Math.round((pos / dur) * 100))) : 0 };
  }
  const ch = Math.min(chapters - 1,
    Math.max(0, Math.floor(Number(entry.chapter) || 0)));
  if (Array.isArray(durations) && durations.length === chapters
      && durations.every((n) => Number.isFinite(n) && n > 0)) {
    const total = durations.reduce((a, n) => a + n, 0);
    const heard = durations.slice(0, ch).reduce((a, n) => a + n, 0)
      + Math.min(pos, durations[ch]);
    return { left: total > heard ? total - heard : null,
             pct: Math.min(100, Math.max(0,
               Math.round((heard / total) * 100))) };
  }
  const inside = dur > 0 ? Math.min(1, pos / dur) : 0;
  return { left: null,
           pct: Math.min(100, Math.max(0,
             Math.round(((ch + inside) / chapters) * 100))) };
}
/* When, in short words a returning person can recognize a place
   or an arrival by: the same calendar-day arithmetic syncWhen
   keeps, without the hour. A stamp that is not a sane moment --
   0, 1970, a string, a clock far ahead -- says nothing at all,
   never a date nobody lived. A day of skew still reads "today",
   the same allowance the saved places already keep. */
function saneWhen(ms) {
  if (typeof ms !== "number" || !isFinite(ms)
      || ms < Date.UTC(2020, 0, 1) || ms > Date.now() + 86400000) {
    return null;
  }
  const at = new Date(ms), now = new Date();
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  return { at, ms,
           days: Math.max(0, Math.round((day(now) - day(at)) / 86400000)) };
}
function whenShort(ms) {
  const w = saneWhen(ms);
  if (!w) return "";
  const d = STR[lang];
  if (w.days === 0) return d.whenToday;
  if (w.days === 1) return d.whenYesterday;
  if (w.days <= 30) return d.whenDaysAgo(w.days);
  return w.at.toLocaleDateString(lang === "pt" ? "pt-BR" : "en");
}
/* When this device first saw a network work, seconds in the
   status since long before the interface read it (hidden clients,
   cycle 51: "12 new works" named none of them and evaporated on
   the next round). An older app sends no field and keeps today's
   card and order entire. */
function firstSeenWhen(w) {
  return w && typeof w.first_seen === "number"
    ? saneWhen(w.first_seen * 1000) : null;
}
function arrivedWords(w, d) {
  const seen = firstSeenWhen(w);
  /* A fortnight of news, then silence: a seal on everything is
     noise, and an old work is not pretending to be new. */
  if (!seen || seen.days > 14) return "";
  if (seen.days === 0) return d.redeArrivedToday;
  if (seen.days === 1) return d.redeArrivedYesterday;
  return d.redeArrivedDays(seen.days);
}
/* Newest arrivals first, inside the group the person is reading:
   trust still leads, so a stranger's novelty never jumps over
   the curators they follow. Absent or mangled stamps go last, and
   ties keep the server's own order (a stable sort), so an older
   app's list does not shuffle at all. */
function recentFirst(works) {
  return works.map((w) => [w, firstSeenWhen(w)])
    .sort((a, b) => a[1] && b[1] ? b[1].ms - a[1].ms
                    : a[1] ? -1 : b[1] ? 1 : 0)
    .map((x) => x[0]);
}
function renderContinue() {
  const wrap = $("continueWrap");
  const list = $("continueList");
  if (!wrap || !list) return;
  const d = STR[lang];
  const map = loadResume();
  /* A place this shelf still carries shrinks the public hero like
     the installed app's (cycle 58): orphans count for nothing,
     clearing history restores the page, a playing row away never
     re-expands it mid-listen. Local pages keep their own. */
  const body = $("page");
  if (body && body.classList) body.classList.toggle("returning",
    !IS_LOCAL_PAGE && tracks.some((t) => map[trackKey(t)]));
  const rows = tracks
    .map((t, i) => ({ t, i, entry: map[trackKey(t)] }))
    .filter((r) => r.entry
      && !(r.i === current && !audio.paused && !netPlay))
    .map((r) => ({
      entry: r.entry, key: trackKey(r.t), name: title(r.t),
      who: r.t.composer, dur: r.t.duration_seconds || r.entry.dur || 0,
      chapters: 1, durations: null,
      extra: "", open: () => playTrack(r.i, r.entry.pos),
    }));
  /* Network works, installed app only. Once the local status has
     answered, a work it no longer lists (blocked, removed) drops
     out instead of offering a tap that cannot play; before it
     answers, the saved title/author carry the row. */
  if (NET_LOCAL) {
    Object.keys(map).filter((k) => k.startsWith("net:")).forEach((key) => {
      const entry = map[key];
      const workId = key.slice(4);
      if (netPlay && netPlay.work_id === workId && !audio.paused) return;
      const work = netStatus ? netWorkById(workId) : null;
      if (netStatus && !work) return;
      const chapters = chaptersOf(work) || entry.chapters;
      /* The row promises a place; when the saved chapter is not
         on this device it must say so, and the tap must not
         destroy the place it named (hidden clients, cycle 51). */
      const here = work ? playableOf(work) : null;
      const missing = !!here && !here.includes(
        Math.min(entry.chapter, chapters - 1));
      rows.push({
        entry, key,
        name: (work && work.title) || entry.title || d.redeTitle,
        who: (work && work.author) || entry.author || "",
        dur: entry.dur || 0, chapters,
        durations: (work && work.chapter_durations) || null,
        extra: chapters > 1
          ? " · " + ((work && work.split_parts) ? d.redeResumePart : d.redeResumeChapter)(Math.min(entry.chapter, chapters - 1) + 1, chapters)
            + (missing ? " · " + d.continueMissing : "")
          : (missing ? " · " + d.continueMissing : ""),
        open: () => (work ? listenNetWork(workId)
                           : resumeNetEntry(workId, entry)),
      });
    });
  }
  rows.sort((a, b) => b.entry.at - a.entry.at);
  const shown = rows.slice(0, continueShown);
  shown.forEach((r) => {
    r.progress = continueProgress(r.entry, r.dur, r.chapters,
                                  r.durations);
  });
  /* The day rides the key too: "hoje" written before midnight
     must not survive it on a poll where nothing else moved. */
  const key = JSON.stringify([lang, !!netStatus, continueShown,
    rows.length, new Date().toDateString(), shown.map((r) => [
    r.key, r.name, r.who, r.dur, r.extra, r.entry.pos, r.entry.at,
    r.entry.chapter, r.progress.left, r.progress.pct])]);
  const clearBtn = $("continueClear");
  if (clearBtn) {
    clearBtn.hidden = !rows.length;
    setText(clearBtn, d.continueClear);
  }
  if (key === continueRenderKey) return;
  continueRenderKey = key;
  const savedFocus = captureFocus(list);
  list.innerHTML = "";
  wrap.hidden = !shown.length;
  shown.forEach((r) => {
    const { entry } = r;
    const left = r.progress.left ? fmt(r.progress.left) : "";
    const pct = r.progress.pct;
    const when = whenShort(entry.at);
    const row = document.createElement("div");
    row.className = "continue-row";
    const main = document.createElement("button");
    main.type = "button";
    main.className = "continue-main";
    main.setAttribute("data-continue", r.key);
    main.setAttribute("aria-label",
      d.continueResume + ": " + r.name + " — " + d.continueAt(fmt(entry.pos), left) + r.extra
      + (when ? " · " + when : ""));
    main.innerHTML =
      '<span class="cover" aria-hidden="true">' + esc(initials(r.who)) + "</span>"
      + '<span class="continue-text"><span class="continue-track">' + esc(r.name) + "</span>"
      + '<span class="continue-meta">' + esc(r.who) + " · "
      + esc(d.continueAt(fmt(entry.pos), left) + r.extra
            + (when ? " · " + when : ""))
      + "</span>"
      + '<span class="continue-bar" aria-hidden="true"><span style="width:' + pct + '%"></span></span></span>'
      + '<span class="continue-go"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>'
      + esc(d.continueResume) + "</span>";
    main.addEventListener("click", r.open);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "continue-remove";
    remove.setAttribute("data-continue-remove", r.key);
    remove.setAttribute("aria-label", d.continueRemove + ": " + r.name);
    remove.textContent = d.continueRemove;
    remove.addEventListener("click", () => {
      const hadFocus = document.activeElement === remove;
      resumeDismissed = r.key;
      forgetResume(r.key);
      renderContinue();
      if (hadFocus) focusAfterContinueRemove(list);
    });
    row.appendChild(main);
    row.appendChild(remove);
    list.appendChild(row);
  });
  /* A hundred places kept, six shown, and the only road to the
     seventh used to be taking the rows above it out (hidden
     clients, cycle 51). The true total, one tap to every place,
     one tap back -- born closed, so a cheap phone still meets
     six rows first. Session only, like the network pages. */
  if (rows.length > RESUME_SHOWN) {
    const open = continueShown > RESUME_SHOWN;
    const more = document.createElement("button");
    more.type = "button";
    more.className = "btn-dl continue-more";
    more.setAttribute("data-continue-more", "1");
    more.setAttribute("aria-expanded", String(open));
    more.textContent = open ? d.continueShowLess
                            : d.continueShowAll(rows.length);
    more.addEventListener("click", () => {
      continueShown = open ? RESUME_SHOWN : RESUME_MAX_ENTRIES;
      renderContinue();
    });
    list.appendChild(more);
  }
  restoreFocus(list, savedFocus);
}
/* One gesture for the shared device (cycle 52: twenty places cost
   21 taps, a hundred would cost 101). Storing the empty map is the
   memory's own road: every place it knew becomes a tombstone, so a
   stale browser copy on another port resurrects none of them, and
   on the public site the same write empties localStorage. The work
   paused in the player is dismissed too, or closing would quietly
   put its place back; hearing anything again saves again. */
if ($("continueClear")) $("continueClear").addEventListener("click", () => {
  const n = Object.keys(loadResume()).length;
  if (!n || (typeof window.confirm === "function"
      && !window.confirm(STR[lang].continueClearConfirm(n)))) return;
  const hadFocus = document.activeElement === $("continueClear");
  resumeDismissed = netPlay ? netResumeKey(netPlay.work_id)
    : current >= 0 && tracks[current] ? trackKey(tracks[current]) : null;
  storeResume({});
  flushResumeMemory();
  renderContinue();
  if (hadFocus) focusAfterContinueRemove($("continueList"));
});

/* Sleep timer: counts only while a track is playing, so pausing by
   hand freezes the countdown and resuming continues it. It keeps
   counting across the automatic next track; at zero it pauses.
   Session-only, never persisted across a reload. */
let sleepRemaining = null;
let sleepLastTick = 0;
let sleepTimerId = 0;
let sleepDoneShown = false;
function renderSleep() {
  /* Frozen is named frozen: the countdown only runs while audio
     plays, so "pausa em 5:00" over a hand pause promised a clock
     that was not moving. */
  const d = STR[lang];
  if (!audio.paused) sleepDoneShown = false; /* sound again: history */
  /* The done word is state, not a one-off write: pause() fires its
     event afterwards, and that handler's renderSleep erased the
     only explanation of why the music stopped (reproduced). */
  $("sleepLeft").textContent = sleepRemaining !== null
    ? (audio.paused || audioWaiting
         ? d.sleepPaused(fmt(Math.ceil(sleepRemaining)))
       : d.sleepLeft + fmt(Math.ceil(sleepRemaining)))
    : sleepDoneShown ? d.sleepDone : "";
}
function disarmSleep() {
  sleepRemaining = null;
  sleepDoneShown = false;
  if (sleepTimerId) window.clearInterval(sleepTimerId);
  sleepTimerId = 0;
  $("sleep").value = "0";
  renderSleep();
}
function sleepTick() {
  /* Monotonic, never the wall clock: a phone clock corrected an
     hour back turned 15 minutes into 4,500 s (cycle 44, executed). */
  const now = performance.now();
  /* Buffering silence is not listening: the countdown freezes
     while the audio is loading or stalled, exactly as it freezes
     on a hand pause (it used to burn through a stall and pause a
     person who had heard nothing). */
  if (!audio.paused && !audioWaiting && sleepRemaining !== null) {
    sleepRemaining -= (now - sleepLastTick) / 1000;
  }
  sleepLastTick = now;
  if (sleepRemaining !== null && sleepRemaining <= 0) {
    disarmSleep();
    sleepDoneShown = true;
    audio.pause();
    renderSleep();
    $("sleepMsg").textContent = STR[lang].sleepDone;
    return;
  }
  renderSleep();
}
function armSleep(minutes) {
  if (!isFinite(minutes) || minutes <= 0) {
    const wasArmed = sleepRemaining !== null;
    disarmSleep();
    if (wasArmed) $("sleepMsg").textContent = STR[lang].sleepCancelled;
    return;
  }
  sleepRemaining = minutes * 60;
  sleepLastTick = performance.now();
  if (!sleepTimerId) sleepTimerId = window.setInterval(sleepTick, 500);
  renderSleep();
  $("sleepMsg").textContent = STR[lang].sleepSet + fmt(sleepRemaining) + ".";
}


/* Shareable deep links to a shelf track and moment: the whole link
   lives in the URL hash (#faixa=<stable track id>&t=<seconds>), so
   it works on the public site, in the installed app and from a file,
   with no server and nothing sent anywhere. The track id is the
   stable shelf.json id, never an array index, so reordering the
   shelf cannot point an old link at the wrong music. A link is
   applied on the first load and when the person pastes a new one
   into the same tab (hashchange); plain anchors such as the skip
   link carry no "faixa" and are ignored, and the hash this code
   sets itself for the copy fallback never re-applies. Opening a
   link loads the track PAUSED at the moment -- browsers block
   autoplay, and the person presses play -- and until they actually
   play or seek, the saved resume position is untouchable
   (unplayedLink, checked in recordPosition). Hash content only
   ever reaches textContent, never innerHTML. */
let unplayedLink = false;
let shareState = null;   /* { kind, seconds, url, local } */
let ownHash = "";
let shareCopying = false; /* one clipboard write at a time */
function renderShareMsg() {
  const el = $("shareMsg");
  if (!el) return;
  const d = STR[lang];
  const st = shareState;
  if (!st) { el.textContent = ""; return; }
  const pos = st.seconds > 0 ? fmt(st.seconds) : "";
  el.textContent =
    st.kind === "copied" ? d.linkCopied(pos) + (st.local ? d.linkLocalNote : "")
    : st.kind === "manual" ? d.linkManual(st.url) + (st.local ? d.linkLocalNote : "")
    : st.kind === "ready" ? d.linkReady(pos)
    : st.kind === "beyond" ? d.linkBeyond
    : st.kind === "bad-moment" ? d.linkBadMoment
    : d.linkUnknown;
}
function updateShareControl() {
  const btn = $("shareBtn");
  if (!btn) return;
  btn.textContent = STR[lang].copyLink;
  btn.setAttribute("aria-label", STR[lang].copyLinkLabel);
  /* A network work lives on this device's loopback address: a URL
     for it would be a dead link for anyone else, so the control is
     omitted entirely while one is loaded, never offered broken. */
  btn.hidden = !!netPlay;
  btn.disabled = shareCopying
    || (!netPlay && (current < 0 || !tracks[current]));
  renderShareMsg();
}
function clearLinkHold() {
  unplayedLink = false;
  if (shareState && ["ready", "beyond", "bad-moment"].includes(shareState.kind)) {
    shareState = null;
    renderShareMsg();
  }
}
function shareBase() {
  if (typeof window === "undefined" || !window.location) return null;
  const loc = window.location;
  const href = String(loc.href || "");
  if (!href) return null;
  return { base: href.split("#")[0],
           local: loc.protocol === "file:" || NET_LOCAL };
}
function copyTrackLink() {
  /* A slow clipboard used to accept every tap, and a late answer
     could claim "copied" (or rewrite the address bar) over a track
     the person had already left. One write at a time, button held,
     and the answer only speaks if this track is still the player's. */
  if (shareCopying || netPlay || current < 0 || !tracks[current]) return;
  const t = tracks[current];
  const here = shareBase();
  if (!t.id || !here) return;
  /* A pending starting seek is the moment the person is looking at,
     even before metadata lets the <audio> report it. */
  let seconds = Math.floor(pendingStart !== null
    ? pendingStart : (audio.currentTime || 0));
  if (!isFinite(seconds) || seconds < 0) seconds = 0;
  const dur = isFinite(audio.duration) && audio.duration > 0
    ? audio.duration : (t.duration_seconds || 0);
  if (dur > 0 && seconds >= dur) seconds = Math.max(0, Math.floor(dur - 1));
  const hash = "#faixa=" + encodeURIComponent(t.id)
    + (seconds > 0 ? "&t=" + seconds : "");
  const url = here.base + hash;
  const stillHere = () => !netPlay && tracks[current]
    && tracks[current].id === t.id;
  const manual = () => {
    if (!stillHere()) return;
    /* Clipboard unavailable or denied: put the link in the address
       bar without navigating (replaceState fires no hashchange)
       and show it in full, selectable, for the installed app window
       that has no address bar to copy from. */
    ownHash = hash;
    try {
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", url);
      } else window.location.hash = hash;
    } catch (e) {}
    shareState = { kind: "manual", seconds, url, local: here.local };
    renderShareMsg();
  };
  let attempt = null;
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard
        && navigator.clipboard.writeText) {
      attempt = navigator.clipboard.writeText(url);
    }
  } catch (e) { attempt = null; }
  if (attempt && attempt.then) {
    shareCopying = true;
    $("shareBtn").disabled = true;
    attempt.then(() => {
      if (!stillHere()) return;
      shareState = { kind: "copied", seconds, url, local: here.local };
      renderShareMsg();
    }, manual).then(() => {
      shareCopying = false;
      updateShareControl();
    });
  } else manual();
}
function parseDeepLink(hash) {
  if (!hash || hash.length > 500 || !hash.startsWith("#")) return null;
  const params = {};
  for (const pair of hash.slice(1).split("&")) {
    const eq = pair.indexOf("=");
    if (eq < 0) continue;
    try {
      params[decodeURIComponent(pair.slice(0, eq))] =
        decodeURIComponent(pair.slice(eq + 1));
    } catch (e) { return { id: "", moment: null, badMoment: false }; }
  }
  if (!("faixa" in params)) return null;   /* a plain page anchor */
  let moment = null, badMoment = false;
  if ("t" in params) {
    if (/^\d+(\.\d+)?$/.test(params.t)) moment = Math.floor(Number(params.t));
    else badMoment = true;   /* negative, words, anything invented */
  }
  return { id: String(params.faixa || "").slice(0, 200), moment, badMoment };
}
function applyDeepLink() {
  if (typeof window === "undefined" || !window.location || !tracks.length) return;
  const hash = String(window.location.hash || "");
  if (hash && hash === ownHash) return;
  const link = parseDeepLink(hash);
  if (!link) return;
  const i = tracks.findIndex((t) => t.id === link.id);
  if (i < 0) {
    /* Never a silent wrong track: say so, keep the normal shelf and
       whatever was already playing. */
    shareState = { kind: "unknown", seconds: 0 };
    renderShareMsg();
    return;
  }
  const t = tracks[i];
  const dur = t.duration_seconds || 0;
  let seconds = 0, kind = "ready";
  if (link.badMoment) kind = "bad-moment";
  else if (link.moment !== null && dur > 0 && link.moment >= dur) kind = "beyond";
  else if (link.moment !== null) seconds = link.moment;
  playbackGeneration++; /* a link takes the player, paused or not */
  recordPosition();   /* keep the outgoing place (a no-op if unplayed) */
  netPlay = null;
  current = i;
  queue = tracks.map((_, j) => j);
  pendingStart = null; pendingFraction = null;
  unplayedLink = true;
  placeUnloaded = false;
  clearAudioError();
  const refused = shelfFormatRefused(t);
  if (refused) {
    audioFormatRefused = refused;
    loadedShelfLight = false;
    audio.pause();
    if (audio.removeAttribute) audio.removeAttribute("src");
  } else {
    loadedShelfLight = playsLight(t);
    audio.src = shelfFile(t);
    applyShelfVolume(t);
  }
  audio.playbackRate = Number($("speed").value);
  shareState = { kind, seconds };
  updateNow();
  renderShelf();
  if (seconds > 0) seekWhenReady(seconds);
  showPlace(seconds, dur);
  setPlayingUI(false);
  renderContinue();
  renderShareMsg();
  renderPlayerError();
}

/* The return in one tap (H1-57; cycle 58 tests carry the detail):
   the newest valid place waits paused, named, at its second, no
   src -- preload would spend a prepaid plan -- once shelf, app
   memory and status answered or failed, never over a link or a
   touched player; orphans, travelling/refused, nearly finished
   are skipped. Unplayed, the pending seek rewrites nothing. */
function showPlace(seconds, dur) {
  $("curTime").textContent = fmt(seconds);
  if (dur > 0) { $("totTime").textContent = fmt(dur);
    $("seek").value = String(Math.round((seconds / dur) * 1000)); }
  renderSeekAria(seconds, dur || 0);
}
function restorePlace() {
  if (playbackGeneration || netPlay || current >= 0 || !shelfSettled
      || !resumeSettled || (NET_LOCAL && !netSettled)
      || (typeof window !== "undefined"
          && parseDeepLink(String(window.location.hash || "")))) return;
  const map = loadResume(), rows = [];
  const done = (e, dur) => dur > 0 && e.pos >= dur - RESUME_END_SECONDS;
  tracks.forEach((t, i) => {
    const e = map[trackKey(t)], dur = e && (t.duration_seconds || e.dur || 0);
    if (e && !shelfFormatRefused(t) && !done(e, dur)) rows.push({ e, i, dur });
  });
  if (NET_LOCAL && netStatus) Object.keys(map).forEach((key) => {
    const e = map[key], w = key.startsWith("net:") && netWorkById(key.slice(4));
    if (!w) return;
    const chapters = chaptersOf(w) || e.chapters;
    const ch = Math.min(e.chapter, chapters - 1), here = playableOf(w);
    const dur = e.dur || Number((w.chapter_durations || [])[ch]) || 0;
    if ((here ? !here.includes(ch) : !w.local) || done(e, dur)
        || refusedFormat((w.chapter_formats || [])[ch])) return;
    rows.push({ e, w, ch, chapters, dur });
  });
  const r = rows.sort((a, b) => b.e.at - a.e.at)[0];
  if (!r) return;
  placeUnloaded = true;
  if (r.w) netPlay = { ...r.w, chapters: r.chapters, chapter: r.ch,
                       finished: false, placeHeld: false };
  else { current = r.i; queue = tracks.map((_, j) => j); }
  updateNow();
  if (r.e.pos > 0) seekWhenReady(r.e.pos);
  showPlace(r.e.pos, r.dur);
  setPlayingUI(false);
}
function startPlace() {
  if (!netPlay) { playTrack(current); return; }
  const pos = pendingStart, fraction = pendingFraction;
  if (playNetChapter(netPlay.chapter, pos || 0) && fraction !== null) {
    pendingFraction = fraction; }
}
/* Play inside this page: same <audio> element, no download, no new tab.
   The queue follows the author being browsed, so next/previous walk
   that author's tracks. */
function playTrack(i, startAt) {
  const t = tracks[i];
  if (!t) return;
  const held = placeUnloaded && !netPlay && i === current
    ? [pendingStart, pendingFraction] : null;
  placeUnloaded = false;
  playbackGeneration++;
  const refused = shelfFormatRefused(t);
  if (netPlay || i !== current) {
    recordPosition(); /* keep the outgoing place */
    flushResumeMemory();
  }
  netPlay = null;
  if (view.type === "author" && t.composer === view.composer) {
    queue = tracks.map((x, j) => (x.composer === view.composer ? j : -1)).filter((j) => j >= 0);
  } else if (!queue.includes(i)) {
    queue = tracks.map((_, j) => j);
  }
  const switched = i !== current || !!held;
  if (switched || (typeof startAt === "number" && isFinite(startAt))) {
    unplayedLink = false;
    shareState = null;
  }
  if (switched) {
    current = i;
    pendingStart = null; pendingFraction = null;
    clearAudioError();
    /* A format this browser cannot play still takes the player --
       title, cover and the download button, which is the remedy --
       but no dead src is loaded to be misreported as a broken
       file. */
    if (refused) {
      audioFormatRefused = refused; /* before the pause can save */
      loadedShelfLight = false;
      audio.pause();
      if (audio.removeAttribute) audio.removeAttribute("src");
    } else {
      loadedShelfLight = playsLight(t);
      audio.src = shelfFile(t);
      applyShelfVolume(t);
    }
    audio.playbackRate = Number($("speed").value);
    updateNow();
    renderShelf();
  }
  if (refused) {
    audioFormatRefused = refused;
    setAudioLoading(false);
    setPlayingUI(false);
    renderShareMsg();
    renderPlayerError();
    return;
  }
  /* Listen again on a track that failed really reloads its file --
     the same version the person chose, at the place it failed --
     instead of pressing play on a dead element. */
  let reloadAt = null;
  if (!switched && audioErrorShown) {
    reloadAt = audio.currentTime || 0;
    clearAudioError();
    loadedShelfLight = playsLight(t);
    audio.src = shelfFile(t);
    applyShelfVolume(t);
    audio.playbackRate = Number($("speed").value);
  }
  if (typeof startAt === "number" && isFinite(startAt) && startAt >= 0) {
    seekWhenReady(startAt); /* an explicit chapter tap always wins */
  } else if (held && held[0] !== null) seekWhenReady(held[0]);
  else if (held && held[1] !== null) pendingFraction = held[1];
  else if (reloadAt !== null && reloadAt > 0) {
    seekWhenReady(reloadAt);
  } else if (switched || reloadAt !== null) {
    const saved = savedPosition(t);
    if (saved !== null) seekWhenReady(saved);
  }
  renderShareMsg();
  audio.play().catch(showAudioError);
}

function stepQueue(delta) {
  if (netPlay) {
    /* Previous/next walk this work's chapters -- never dump the
       listener into the music shelf. Previous first restarts the
       chapter being heard, as every player people know does. */
    if (delta < 0 && audio.currentTime > 3) {
      audio.currentTime = 0;
      netPlay.placeHeld = false; /* chosen by hand */
      saveNetPlace(netPlay.chapter, 0, 0);
      return;
    }
    const target = netPlay.chapter + delta;
    if (target < 0 || target >= netPlay.chapters) return;
    if (playNetChapter(target, 0)) {
      netPlay.placeHeld = false; /* chosen by hand */
      saveNetPlace(target, 0, 0);
    }
    return;
  }
  if (!tracks.length) return;
  if (!queue.length) queue = tracks.map((_, j) => j);
  const pos = queue.indexOf(current);
  const next = pos < 0
    ? queue[0]
    : queue[(pos + delta + queue.length) % queue.length];
  playTrack(next);
}

$("playBtn").addEventListener("click", () => {
  if (audioFormatRefused) { renderPlayerError(); return; }
  if (netPlay && netPlay.finished) { playNetChapter(0, 0); return; }
  if (!netPlay && current < 0) { if (tracks.length) playTrack(queue[0] != null ? queue[0] : 0); return; }
  if (placeUnloaded) { startPlace(); return; }
  if (audio.paused) audio.play().catch(showAudioError);
  else audio.pause();
});
$("prevBtn").addEventListener("click", () => stepQueue(-1));
$("nextBtn").addEventListener("click", () => stepQueue(1));
$("backBtn").addEventListener("click", () => skipBy(-15));
$("forwardBtn").addEventListener("click", () => skipBy(30));
$("shareBtn").addEventListener("click", copyTrackLink);
$("moreBtn").addEventListener("click", () => {
  playerOpen = !playerOpen;
  renderMore();
  syncPlayerSpace();
});
/* Music on the first screen: one tap plays the shelf in the order
   the page shows it (Brazilian first, installed), instead of making
   a hurried person scroll, open an author, and only then hear a note. */
$("playShelfBtn").addEventListener("click", () => {
  if (!tracks.length) return;
  queue = categoryOrder().flatMap((cat) =>
    authorsOf(cat).flatMap((a) => a.indexes));
  if (queue.length) playTrack(queue[0]);
});
if (typeof window !== "undefined" && window.addEventListener) {
  window.addEventListener("resize", syncPlayerSpace);
}
if (typeof ResizeObserver !== "undefined" && $("player")) {
  new ResizeObserver(syncPlayerSpace).observe($("player"));
}
/* Every search carries its own way out. There was none: on a cheap
   phone the only exit was holding backspace over a long name, and
   the no-results text told the person to "clear the search" with no
   button anywhere that did it (reproduced). A 44px clear appears
   exactly when there are words, keeps the language, and hands focus
   back to the field. The fields live outside every list the poll
   rebuilds, so a 5-second refresh can neither steal the focus nor
   drop the words or the button. */
const SEARCH_FIELDS = [["shelfSearch", "shelfSearchClear"],
  ["redeSearch", "redeSearchClear"],
  ["transcriptSearch", "transcriptSearchClear"]];
function renderSearchClears() {
  SEARCH_FIELDS.forEach(([inputId, clearId]) => {
    const input = $(inputId), btn = $(clearId);
    if (!input || !btn) return;
    btn.hidden = !input.value;
    btn.setAttribute("aria-label", STR[lang].clearSearch);
  });
}
function clearSearch(inputId) {
  const input = $(inputId);
  if (!input) return;
  input.value = "";
  /* The field's own input handler is the one road: shelf, network
     and transcript each already know what empty means. */
  if (input.dispatchEvent && typeof Event !== "undefined") {
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }
  renderSearchClears();
  if (input.focus) input.focus();
}
function showWholeShelf() {
  query = "";
  if ($("shelfSearch")) $("shelfSearch").value = "";
  catFilter = "all";
  document.querySelectorAll("#categoryChips .filter-chip").forEach((c) => {
    const active = c.getAttribute("data-cat") === "all";
    c.classList.toggle("is-active", active);
    c.setAttribute("aria-pressed", String(active));
  });
  view = { type: "home" };
  homeScrollY = null;
  try {
    if (window.history.state && window.history.state.voxView) {
      window.history.replaceState(null, "");
    }
  } catch (e) {}
  renderSearchClears();
  renderShelf();
}
SEARCH_FIELDS.forEach(([inputId, clearId]) => {
  const btn = $(clearId);
  if (btn) {
    /* Cycle 86: net.js stamps the network field's clear the same
       way when it wires it (the #rede section is injected there,
       after this loop has run), so no button is ever bound twice. */
    if (btn.dataset) btn.dataset.voxClearWired = "1";
    btn.addEventListener("click", () => clearSearch(inputId));
  }
});
$("shelfSearch").addEventListener("input", (e) => {
  query = e.target.value;
  renderSearchClears();
  renderShelf();
});
/* Outside the list the poll rebuilds, so typing and focus survive it.
   Typing waits 150ms for a pause before drawing: every keystroke
   used to rebuild the whole network list, so fast typing on a
   cheap phone queued seconds of drawing nobody would read. The
   last keystroke is never lost -- the timer always draws the
   field as it stands when it fires -- and clearing the field
   answers at once. */
let netSearchTimer = null;
function applyNetQuery(value) {
  if (netQuery !== value) netCardCaps = {};
  netQuery = value;
  if (netUi()) renderNetwork();
}
/* The redeSearch input listener itself is wired in net.js
   (wireRedeSectionControls, cycle 86): the #rede section is
   injected as that script loads, so a binding attempted here --
   before net.js is even requested -- would find no field and
   the installed app's network search would never answer. The
   timer and applyNetQuery above stay here, shared state and a
   shared road, exactly as the shelf's own handlers use theirs. */
/* Author order, or what arrived last -- the question a person
   back after a week actually asks. Session only, outside the list
   the poll rebuilds, and hidden until a status really carries an
   arrival stamp, so an older app promises no order it cannot
   give. Words written here, like the sync button, so a language
   switch never leaves a chip behind. */
function renderNetSort() {
  const d = STR[lang];
  [["redeSortAuthor", false, d.redeSortAuthor],
   ["redeSortRecent", true, d.redeSortRecent]]
    .forEach(([id, recent, label]) => {
      const b = $(id);
      if (!b) return;
      b.textContent = label;
      b.classList.toggle("is-active", netSortRecent === recent);
      b.setAttribute("aria-pressed", String(netSortRecent === recent));
    });
  const row = $("redeSortRow");
  if (row) row.setAttribute("aria-label", d.redeSortLabel);
  /* The here-only chip is a filter, not an order: it keeps its own
     pressed state beside the two sort chips, painted here for the
     same reason they are (its binding lives in net.js). */
  const here = $("redeHereOnly");
  if (here) {
    here.textContent = d.redeHereOnly;
    here.classList.toggle("is-active", netOnlyHere);
    here.setAttribute("aria-pressed", String(netOnlyHere));
  }
}
/* Is any of this work already on this device? Its own works are,
   a work with a verified playable chapter is (that chapter's audio
   is here, hash-proven), and a partial download is (its held blocks
   are here). A catalog entry alone is not: nothing of it has
   arrived. Only what the status sends and only when sane -- an
   older app sends no playable/held fields, and then nothing extra
   counts as here, so the filter simply finds the local works. */
function netWorkHere(w) {
  if (!w) return false;
  if (w.local) return true;
  const playable = playableOf(w);
  if (playable && playable.length) return true;
  if (typeof partialHeldOf === "function") {
    if (partialHeldOf(w)) return true;
  }
  return false;
}
/* The sort chips' click bindings also live in net.js's
   wireRedeSectionControls (cycle 86), for the same reason as
   the search field's: the chips are born with the injected
   section. renderNetSort above only paints them, at call time,
   so it stays here and works before and after they exist. */
document.querySelectorAll("#categoryChips .filter-chip").forEach((chip) =>
  chip.addEventListener("click", () => {
    catFilter = chip.getAttribute("data-cat");
    document.querySelectorAll("#categoryChips .filter-chip").forEach((c) => {
      const active = c === chip;
      c.classList.toggle("is-active", active);
      c.setAttribute("aria-pressed", String(active));
    });
    view = { type: "home" };
    homeScrollY = null;
    try {
      if (window.history.state && window.history.state.voxView) {
        window.history.replaceState(null, "");
      }
    } catch (e) {}
    renderShelf();
  }));
/* The speed a person chose is how they listen -- an audiobook at
   1.5x reopened at 1x every time, while the offline player already
   kept it. This device only, only a speed the control really
   offers; corrupt or invented storage simply means 1x. */
const SPEED_KEY = "vox:speed:v1";
const SPEED_OPTIONS = [0.5, 0.75, 1, 1.25, 1.5, 2];
function restoreSpeed() {
  const store = resumeStorage();
  let saved = null;
  try { saved = store ? Number(store.getItem(SPEED_KEY)) : null; }
  catch (e) { saved = null; }
  if (!SPEED_OPTIONS.includes(saved)) return;
  $("speed").value = String(saved);
  audio.playbackRate = saved;
}
restoreSpeed();
$("speed").addEventListener("change", (e) => {
  const speed = Number(e.target.value);
  if (!SPEED_OPTIONS.includes(speed)) return;
  audio.playbackRate = speed;
  const store = resumeStorage();
  try { if (store) store.setItem(SPEED_KEY, String(speed)); }
  catch (e) { /* full or blocked: the speed still works this session */ }
});
$("sleep").addEventListener("change", (e) => armSleep(Number(e.target.value) || 0));
/* Cycle 75 (H3-58): dragging only previews; letting go commits.
   Keyboard arrows fire input+change together, so they still seek. */
$("seek").addEventListener("input", (e) =>
  previewSeekFraction(Number(e.target.value) / 1000));
$("seek").addEventListener("change", (e) => {
  seekPreviewing = false;
  seekToFraction(Number(e.target.value) / 1000);
});
audio.addEventListener("play", () => {
  playbackGeneration++;
  clearAudioError(); /* it plays: any older failure is history */
  clearLinkHold();   /* actually playing ends the link's protection */
  resumeDismissed = null;   /* and a dismissal: this place counts again */
  renderSleep();             /* the timer clock is running again */
  setPlayingUI(true);
  renderContinue();
});
audio.addEventListener("pause", () => {
  playbackGeneration++;
  /* Covers hand pause, lock-screen pause and the sleep timer alike. */
  recordPosition();
  flushResumeMemory();
  setAudioLoading(false);
  renderSleep();             /* frozen, and it says so at once */
  setPlayingUI(false);
  renderContinue();
});
/* The error lives in the player itself. It used to land in the
   shelf section at the top of the page while the player is fixed at
   the bottom, so scrolled down -- the normal case -- a broken file
   failed in silence, and the line never cleared or followed the
   language. State, not a one-off write: applyLang re-renders it. */
/* The advice follows where the audio came from. One text for all
   told the owner of a work that may be the only copy in existence
   to download it again -- removing it to try would destroy it --
   and told a shelf track, not a downloadable work at all, the
   same. Unknown trust (resumed before the status answered) never
   guesses a redownload. */
/* Silence must say why. On a slow connection a tapped track showed
   the pause icon and 0:00 for five seconds with no word at all
   (reproduced against a delayed server in a real browser), which
   reads as broken, not loading -- exactly on the cheap phones and
   weak connections this player is for. A short grace keeps a fast
   local start from flashing; sound, pause or error ends the line. */
/* The stalled words gain a door, not just advice (cycle 82): when
   the wait has already proven the connection cannot carry the
   original and this track has a light version the person is not
   already hearing, the light version is offered right beside the
   stalled line -- one tap, in the player, at the same second. The
   public page only: installed, the audio is already here and no
   light file travels with it. A refused format is not retried
   under a lighter name, and a network work has no shelf light
   version to offer. */
function stallLightOffered() {
  if (!audioStalled || netPlay || current < 0 || IS_LOCAL_PAGE
      || audioFormatRefused) return false;
  const t = tracks[current];
  return !!t && !!lightFile(t) && !playsLight(t);
}
function renderPlayerLoading() {
  const el = $("playerLoading");
  if (!el) return;
  el.textContent = audioLoading
    ? (audioStalled ? STR[lang].audioStalled : STR[lang].loadingAudio)
    : "";
  el.hidden = !audioLoading;
  const stallBtn = $("stallLightBtn");
  if (stallBtn) {
    if (typeof setText === "function") setText(stallBtn, STR[lang].stallLightBtn);
    else if (STR[lang].stallLightBtn) stallBtn.textContent = STR[lang].stallLightBtn;
    stallBtn.hidden = !(typeof stallLightOffered === "function"
                        && stallLightOffered());
  }
  syncPlayerSpace();
}
if ($("stallLightBtn")) {
  $("stallLightBtn").addEventListener("click", () => {
    audioStalled = false;
    setQuality("light");
    renderPlayerLoading();
  });
}
function setAudioLoading(wanted) {
  if (audioLoadingTimer !== null) {
    clearTimeout(audioLoadingTimer);
    audioLoadingTimer = null;
  }
  if (!wanted || audio.paused || (!netPlay && current < 0)) {
    audioWaiting = false;
    audioStalled = false;
    if (audioStallTimer !== null) {
      clearTimeout(audioStallTimer);
      audioStallTimer = null;
    }
    if (audioLoading) { audioLoading = false; renderPlayerLoading(); }
    return;
  }
  audioWaiting = true;
  /* "A few seconds" must not be the word forever: twelve seconds
     of unbroken waiting changes the line to the truth -- the
     connection is very slow or dropped, the place is kept, and
     the remedy is named. The src is never reloaded by itself:
     the position and the byte ranges are not bet on a guess.
     Sound, canplay, pause, error or a new track all end it
     through the branch above. */
  if (audioStallTimer === null && !audioStalled) {
    audioStallTimer = setTimeout(() => {
      audioStallTimer = null;
      if (!audioWaiting || audio.paused
          || (!netPlay && current < 0)) return;
      audioStalled = true;
      audioLoading = true;
      renderPlayerLoading();
    }, 12000);
  }
  if (audioLoading) return;
  audioLoadingTimer = setTimeout(() => {
    audioLoadingTimer = null;
    if (audio.paused || (!netPlay && current < 0)) return;
    audioLoading = true;
    renderPlayerLoading();
  }, 350);
}
/* Offline, said once, only where it can be true. The public shelf
   opens with no connection on purpose and every card still looks
   tappable, so the person found out track by track. Only the
   false side of navigator.onLine speaks -- true proves no
   internet (a router with no way out) -- and nothing is disabled:
   the tap stays the person's. Installed or a local file, the
   audio is already here and the line never shows. It stands
   before Continue and the shelf: truth before the promise. */
function renderOfflineNote() {
  const el = $("offlineNote");
  if (!el) return;
  const off = !IS_LOCAL_PAGE && typeof navigator !== "undefined"
    && navigator.onLine === false;
  el.textContent = off ? STR[lang].offlineNote : "";
  el.hidden = !off;
}

function audioErrorText() {
  const d = STR[lang];
  if (!netPlay) {
    /* A light file that did not arrive is named as one, and the
       heavy original is never fetched as a silent fallback: on the
       connection the light version exists for, that would spend
       the person's money without a tap. */
    if (typeof loadedShelfLight !== "undefined" && loadedShelfLight) return d.audioErrorLight;
    /* The public shelf opens offline on purpose and the music does
       not come along, so a dead connection must not accuse the
       file (cycle 44). Installed or file: the audio is local and
       the old word stands. Code 2 is the browser's network error. */
    const local = typeof IS_LOCAL_PAGE !== "undefined" && IS_LOCAL_PAGE;
    const code = typeof audio !== "undefined" && audio.error
      ? audio.error.code : 0;
    if (!local && (code === 2 || (typeof navigator !== "undefined"
        && navigator.onLine === false))) return d.audioErrorOffline;
    return d.audioErrorShelf;
  }
  if (netPlay.trust === "own") return d.audioErrorOwn;
  if (netPlay.trust === "followed" || netPlay.trust === "new") {
    return d.audioError;
  }
  return d.audioErrorUnknown;
}
/* A browser that cannot play a known format can be named as the
   limit instead of the file being called invalid -- which is what
   a dead src used to say. The shelf knows each track's codec; a
   network, own or bundle chapter is measured by the local app from
   the bytes it holds ("chapter_formats", null until held and
   measured, absent from an older app), never declared by the
   manifest, which names no codec, and never by a peer. Only a
   plain "" from canPlayType is a no; "maybe" is tried. The codec
   word is asked only where it was proven and browsers speak it
   (Ogg, WebM): M4A is a container that may hold AAC, ALAC or
   video, so it is asked as audio/mp4 with no codec promise, and a
   chapter whose format is unknown is tried exactly as before. */
const AUDIO_FORMATS = {
  "ogg-vorbis": ['audio/ogg; codecs="vorbis"', "Ogg Vorbis", ".ogg"],
  "ogg-opus": ['audio/ogg; codecs="opus"', "Ogg Opus", ".ogg"],
  "webm-vorbis": ['audio/webm; codecs="vorbis"', "WebM Vorbis", ".webm"],
  "webm-opus": ['audio/webm; codecs="opus"', "WebM Opus", ".webm"],
  "webm": ["audio/webm", "WebM", ".webm"],
  "mp3": ["audio/mpeg", "MP3", ".mp3"],
  "mp2": ["audio/mpeg", "MPEG Layer II", ".mp2"],
  "mp1": ["audio/mpeg", "MPEG Layer I", ".mp1"],
  "wav": ["audio/wav", "WAV", ".wav"],
  "flac": ["audio/flac", "FLAC", ".flac"],
  "aac": ["audio/aac", "AAC", ".aac"],
  "m4a": ["audio/mp4", "M4A/MP4", ".m4a"],
};
function formatEntry(name) {
  /* Status words are data: "__proto__" is not a format. */
  return typeof name === "string"
    && Object.prototype.hasOwnProperty.call(AUDIO_FORMATS, name)
    ? AUDIO_FORMATS[name] : null;
}
function refusedFormat(name) {
  const known = formatEntry(name);
  if (!known || typeof audio.canPlayType !== "function") return null;
  try {
    return audio.canPlayType(known[0]) === "" ? known : null;
  } catch (e) { return null; }
}
function shelfFormatRefused(t) {
  const known = refusedFormat(t && t.format);
  return known ? known[1] : null;
}
/* The remedy the refusal line names must be on screen: a network
   chapter normally offers no download in the player, so the one
   this browser cannot play offers its own verified file, under a
   readable name with the measured format's ending. */
function renderNetDownload() {
  const dl = $("downloadNow");
  const known = netPlay && audioFormatRefused
    ? formatEntry(Array.isArray(netPlay.chapter_formats)
        ? netPlay.chapter_formats[netPlay.chapter] : null) : null;
  if (!known) { dl.hidden = true; return; }
  dl.href = "/api/rede/audio/" + netPlay.work_id + "/" + netPlay.chapter;
  const named = netPlay.title + (netPlay.chapters > 1
    ? " - " + (netPlay.chapter + 1) : "");
  dl.setAttribute("download", downloadName({ file: "vox" + known[2],
    composer: netPlay.author, title_pt: named, title_en: named }));
  dl.textContent = STR[lang].download;   /* not a shelf original */
  dl.hidden = false;
}
function renderPlayerError() {
  const el = $("playerError");
  if (!el) return;
  const d = STR[lang];
  el.textContent = audioErrorShown ? audioErrorText()
    : audioFormatRefused ? d.audioFormatUnsupported(audioFormatRefused)
    : audioTapNeeded ? d.audioTapToPlay
    : chapterWaiting !== null && netPlay
      ? (netChapterPlayable(chapterWaiting)
          ? d.redeChapterArrived(chapterWaiting + 1, netPlay.chapters)
          : d.redeChapterWaiting(chapterWaiting + 1, netPlay.chapters))
      : nextHeldReason === "save-data" ? d.nextHeldSaveData
      : nextHeldReason === "slow" ? d.nextHeldSlow
      : "";
  el.hidden = !el.textContent;
  syncPlayerSpace(); /* the fixed bar just grew or shrank */
}
function clearAudioError() {
  if (!audioErrorShown && !audioTapNeeded && !audioFormatRefused
      && chapterWaiting === null && !nextHeldReason) return;
  audioErrorShown = false;
  audioTapNeeded = false;
  audioFormatRefused = null;
  chapterWaiting = null;
  nextHeldReason = ""; /* sound, or a new track: the stop is history */
  renderPlayerError();
}
/* Play-while-downloading, chapter by verified chapter. The backend
   names the chapters that are complete, hash-proven and real audio
   ("playable_chapters"); an older local app sends no field, and then
   nothing here promises or blocks anything new -- the old behaviour
   stands. A partial chapter is never played: verified blocks alone
   do not make an honest duration, seek or ending. */
/* The hash-proven manifest outranks a catalog entry that can lie:
   a lying count once hid 19 verified chapters from the player. */
function chaptersOf(work) {
  return (work && (work.manifest_chapter_count || work.chapter_count
    || work.chapters)) || 0;
}
function playableOf(work) {
  if (!work || !Array.isArray(work.playable_chapters)) return null;
  const n = chaptersOf(work);
  return [...new Set(work.playable_chapters.filter(
    (i) => Number.isInteger(i) && i >= 0 && (!n || i < n)))]
    .sort((a, b) => a - b);
}
function netChapterPlayable(chapter) {
  if (!netPlay || !Array.isArray(netPlay.playable_chapters)) return true;
  return playableOf(netPlay).includes(chapter);
}
function showAudioError(failure) {
  /* Switching tracks quickly rejects the pending play() with
     AbortError: the person changing their mind, not a broken file. */
  if (failure && failure.name === "AbortError") return;
  if (audioFormatRefused) { renderPlayerError(); return; }
  if (failure && failure.name === "NotAllowedError") {
    /* A play() long after the gesture -- a waited-on chapter
       landing minutes later -- may be refused by the browser.
       The audio is verified and loaded; calling it invalid was a
       lie, and the remedy is one tap, said plainly. */
    setAudioLoading(false);
    setPlayingUI(false);
    audioTapNeeded = true;
    renderPlayerError();
    return;
  }
  /* Invalid/incomplete audio must fail visibly, never in silence. */
  setAudioLoading(false);
  setPlayingUI(false);
  audioErrorShown = true;
  renderPlayerError();
  if (netPlay && typeof netMsg === "function") netMsg(audioErrorText());
}
audio.addEventListener("error", showAudioError);
audio.addEventListener("waiting", () => setAudioLoading(true));
audio.addEventListener("loadstart", () => setAudioLoading(true));
audio.addEventListener("playing", () => setAudioLoading(false));
audio.addEventListener("canplay", () => setAudioLoading(false));
audio.addEventListener("ended", () => {
  setAudioLoading(false);
  if (!netPlay && current >= 0 && tracks[current]) {
    forgetResume(trackKey(tracks[current])); /* finished: never resume at the credits */
    renderContinue();
  }
  if (netPlay) {
    if (netPlay.chapter + 1 < netPlay.chapters) {
      const next = netPlay.chapter + 1;
      /* The place moves on either way; if that chapter is still
         travelling, playNetChapter says so in the player and plays
         none of it, instead of a 404 dressed as broken audio. */
      saveNetPlace(next, 0, 0);
      if (!playNetChapter(next, 0)) setPlayingUI(false);
      return;
    }
    if (!netPlay.placeHeld) {
      forgetResume(netResumeKey(netPlay.work_id)); /* work finished */
    }
    /* The work stays in the player it is still shown in. Clearing
       it here left the title up with nothing behind it, so the
       next tap on Play -- replay, to any person -- silently
       started the first music of the shelf instead. Finished is
       a state: Play starts this work over, stepping back or
       seeking steps back into it, and no resume is resurrected. */
    netPlay.finished = true;
    renderStepControls();
    renderContinue();
    setPlayingUI(false);
    return;
  }
  const pos = queue.indexOf(current);
  /* From the beginning, always: a track that follows by itself must
     not land in the middle just because it had a saved place -- that
     sounds like half the music was skipped. The person's own taps
     (card, Continue listening) still resume exactly. */
  if (pos >= 0 && pos < queue.length - 1) {
    const held = autoAdvanceGuard();
    if (held) {
      /* Nothing is fetched, the place above is already cleared
         exactly as on any finish, and the queue, the sleep timer
         (frozen, and saying so) and the lock screen keep this
         track: the next button and nexttrack both walk the same
         queue from here in one tap. The last track never lands
         here -- nothing would have been spent, so no warning is
         invented for it. */
      nextHeldReason = held;
      setPlayingUI(false);
      renderSleep();
      renderPlayerError();
      return;
    }
    playTrack(queue[pos + 1], 0);
  } else setPlayingUI(false);
});
let clockShown = "";
audio.addEventListener("loadedmetadata", () => {
  clockShown = ""; /* a new file paints its own clock */
  if (pendingFraction !== null
      && isFinite(audio.duration) && audio.duration > 0) {
    const fraction = pendingFraction;
    pendingFraction = null;
    try { audio.currentTime = fraction * audio.duration; } catch (e) {}
  }
  $("totTime").textContent = fmt(audio.duration);
  renderSeekAria(audio.currentTime || 0, audio.duration || 0);
  updateMediaPosition(true);
});
audio.addEventListener("seeked", () => updateMediaPosition(true));
audio.addEventListener("ratechange", () => updateMediaPosition(true));
audio.addEventListener("timeupdate", () => {
  if (!netPlay && current < 0) return; /* no ghost clock */
  /* ~4 events a second, one visible second: a cheap phone pays
     for DOM writes nobody can see. Position, transcript and the
     saved place below keep every event. */
  const shown = fmt(audio.currentTime) + "/" + fmt(audio.duration);
  if (shown !== clockShown && !seekPreviewing) {
    /* Cycle 75 (H3-58): while a seek preview is up, the real position
       must not fight the finger -- neither the bar nor the clock is
       overwritten here; clockShown stays stale on purpose so the
       first timeupdate after the commit repaints from the new place. */
    clockShown = shown;
    $("curTime").textContent = fmt(audio.currentTime);
    if (isFinite(audio.duration) && audio.duration > 0) {
      $("seek").value = String(Math.round((audio.currentTime / audio.duration) * 1000));
      renderSeekAria(audio.currentTime, audio.duration);
      $("totTime").textContent = fmt(audio.duration);
    }
  }
  updateMediaPosition(false);
  if (netPlay) updateTranscriptActive(false);
  if (!audio.paused && Date.now() - lastResumeSave >= 5000) recordPosition();
});
/* Leaving the page or switching apps keeps the place too. */
if (typeof window !== "undefined" && window.addEventListener) {
  window.addEventListener("pagehide", () => {
    recordPosition();
    flushResumeMemory(true);
  });
  window.addEventListener("hashchange", applyDeepLink);
  window.addEventListener("popstate", onVoxPopState);
  window.addEventListener("offline", renderOfflineNote);
  window.addEventListener("online", renderOfflineNote);
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { recordPosition(); flushResumeMemory(); }
});
document.addEventListener("keydown", (e) => {
  /* A keyboard is a way to use every control, not only the player.
     Space used to be stolen from the focused button or link --
     pressing it on "Mais" started the music instead of opening
     "Mais" (reproduced) -- Ctrl+arrow sought, and a bare arrow
     scrolled the page and sought at once. The offline player
     already left buttons and links their Space. */
  if (e.altKey && !e.ctrlKey && !e.metaKey && e.code === "KeyP"
      && !e.repeat) {
    /* e.code is the physical key (same place on ABNT and US);
       !ctrlKey leaves AltGr alone; a held key must not flip back
       and forth. A text field is the person's (Alt+P types a
       character on some systems), so there the shortcut does not
       act -- Escape or Tab first, a stated limit. Buttons, SELECT,
       range and checkbox do act: a card button is exactly where
       the person leaves from. */
    const el0 = document.activeElement;
    const tag0 = el0 && el0.tagName ? el0.tagName : "";
    const typing = tag0 === "TEXTAREA" || !!(el0 && el0.isContentEditable)
      || (tag0 === "INPUT"
          && /^(text|search|url|email|password|number|tel|)$/
            .test(el0.type || ""));
    if (typing) return;
    e.preventDefault(); goToPlayer(); return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const el = document.activeElement;
  const tag = el && el.tagName ? el.tagName : "";
  if (/INPUT|SELECT|TEXTAREA/.test(tag) || (el && el.isContentEditable)) return;
  if (e.code === "Space" && tag !== "BUTTON" && tag !== "A") {
    e.preventDefault(); $("playBtn").click();
  } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft")
             && (netPlay || current >= 0)) {
    /* Nothing chosen, the arrows stay the page's: they were
       swallowed for a seek that did nothing (reproduced). */
    e.preventDefault(); skipBy(e.key === "ArrowRight" ? 30 : -15) /* the same jumps as the buttons */;
  }
});
/* The skip link is the sign that teaches Alt+P; without JavaScript
   its href still reaches the player. With it, no "#player" dirties
   the history or a shareable link. */
if ($("skipPlayer")) {
  $("skipPlayer").addEventListener("click", (e) => {
    e.preventDefault(); goToPlayer();
  });
}
$("langPt").addEventListener("click", () => setLang("pt"));
$("langEn").addEventListener("click", () => setLang("en"));

initMediaSession();
initResumeMemory();

/* The shelf list, bounded before it is believed. It comes from
   this site's own origin, so this is not a trust boundary -- it
   is a cheap phone's boundary: a giant or corrupted shelf.json
   used to render without any declared limit, and unbounded is
   not fast. At most 2,000 tracks (the shelf holds dozens),
   string fields cut at 2,000 characters, chapters at 500,
   numbers kept only when finite, and a track whose file is not
   a plain relative path of this site is dropped whole, never
   handed to the player as a scheme, a host or a step outside. */
function relativeShelfPath(value) {
  return typeof value === "string"
    && /^[A-Za-z0-9][A-Za-z0-9._\/-]*$/.test(value)
    && !value.split("/").includes("..");
}
function cleanShelfTracks(data) {
  const list = Array.isArray(data) ? data
    : (data && Array.isArray(data.tracks) ? data.tracks : []);
  const out = [];
  for (const raw of list.slice(0, 2000)) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) continue;
    const file = typeof raw.file === "string" ? raw.file : "";
    if (!relativeShelfPath(file)) continue;
    const track = {};
    for (const [key, value] of Object.entries(raw)) {
      if (typeof value === "string") track[key] = value.slice(0, 2000);
      else if (typeof value === "number" && Number.isFinite(value)) {
        track[key] = value;
      } else if (typeof value === "boolean") track[key] = value;
    }
    track.file = file;
    /* The light encoding answers to the same allowlist as the
       original. A light path that is a scheme, a host, a step
       outside -- or the original itself wearing a light label --
       costs only the light fields: the track, and its original,
       stay. A nonsense size or bitrate is dropped the same way,
       so no invented number ever prices a tap. */
    if (!relativeShelfPath(raw.light_file) || raw.light_file === file) {
      delete track.light_file;
      delete track.light_bytes;
      delete track.light_sha256;
      delete track.light_kbps;
    } else {
      track.light_file = raw.light_file;
      if (!honestBytes(track.light_bytes)) delete track.light_bytes;
      if (!honestBytes(track.light_kbps)) delete track.light_kbps;
    }
    track.chapters = (Array.isArray(raw.chapters) ? raw.chapters : [])
      .slice(0, 500)
      .filter((c) => c && typeof c === "object" && !Array.isArray(c))
      .map((c) => {
        const chapter = {};
        for (const [key, value] of Object.entries(c)) {
          if (typeof value === "string") chapter[key] = value.slice(0, 2000);
          else if (typeof value === "number" && Number.isFinite(value)) {
            chapter[key] = value;
          }
        }
        return chapter;
      });
    out.push(track);
  }
  return out;
}
function renderShelfError() {
  const err = $("shelfError");
  const retry = $("shelfRetry");
  if (err) {
    err.textContent = shelfFailed ? STR[lang].loadError : "";
    err.hidden = !shelfFailed;
  }
  if (retry) {
    retry.textContent = STR[lang].shelfRetry;
    retry.hidden = !shelfFailed;
    retry.disabled = shelfLoading;
  }
}
/* Only the list is fetched again. Reloading the whole page to
   retry one small JSON repays the HTML, the style and the script
   on the connection that just failed, and loses the person's
   place and session language for nothing. */
function loadShelf() {
  if (shelfLoading) return;
  shelfLoading = true;
  renderShelfError();
  fetch("shelf.json")
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((data) => {
      tracks = cleanShelfTracks(data);
      shelfHasLight = tracks.some((t) => !!lightFile(t));
      shelfFailed = false;
      shelfSettled = true;
      shelfLoading = false;
      applyLang();
      applyDeepLink();
      restorePlace();
      scrollToNetworkAnchor();
    })
    .catch(() => {
      shelfFailed = true;
      shelfSettled = true;
      shelfLoading = false;
      applyLang();
      restorePlace();
      scrollToNetworkAnchor();
    });
}
if ($("shelfRetry")) {
  $("shelfRetry").addEventListener("click", loadShelf);
}
loadShelf();


/* ---- Rede VOX: what stays in app.js, and the split script -------------
   Cycle 81 (H5-55): the network section proper -- the opt-in mesh
   panel, a network work's chapter list and its transcript -- lives
   in net.js, a separate classic script this file loads ONLY on a
   loopback page (the installed app). Measured at the split: the
   section was about 41% of this file, downloaded and parsed on
   every visit to the public site, where it can never run (the
   section stays hidden unless the local loopback API answers).
   What stays here is only what the public player itself touches:
   the shared state below (the player core reads netPlay/netStatus
   on every play, pause and resume), fmtBytes (the shelf's own
   cards print sizes with it) and the #rede anchor landing (the
   shelf load above calls it on every page). net.js shares this
   file's classic-script scope, so it reads and writes the same
   bindings; in return, every call from here into net.js sits
   behind a guard that can only be true after net.js has run:
   netUi() (loopback AND loaded), or a live netPlay -- a state
   only net.js code can create, since netStatus is only ever set
   by its status poll and every road into a network work starts
   there. On the public page none of those guards ever fires, so
   no public call ever reaches a symbol this file did not load. */
let netStatus = null;
let netPlay = null;
const NET_LOCAL = typeof window !== "undefined" && !!window.location
  && ["127.0.0.1", "localhost", "[::1]", "::1"]
    .includes(window.location.hostname);
let netLoaded = false; /* net.js flips this as its first act */
function netUi() { return NET_LOCAL && netLoaded; }
/* A shared #rede link: the section is born hidden, so the browser's
   own anchor jump lands nowhere and the person starts at the top
   with no explanation. Once the status reveals it -- and the shelf
   above has settled, or its tracks would push the section away a
   moment later -- land there, once. Only the exact #rede anchor:
   #faixa= deep links keep their own path. If the person has already
   scrolled, the page is theirs and nothing is stolen. */
let redeAnchorDone = false;
function scrollToNetworkAnchor() {
  if (redeAnchorDone || !shelfSettled) return;
  if (typeof window === "undefined" || !window.location
      || !window.scrollTo) return;
  if (String(window.location.hash || "") !== "#rede") return;
  const el = $("rede");
  if (!el || el.hidden || !el.getBoundingClientRect) return;
  redeAnchorDone = true;
  if ((window.scrollY || 0) > 4) return;   /* already reading: theirs */
  window.scrollTo({ top: Math.max(0,
    (window.scrollY || 0) + el.getBoundingClientRect().top - 12),
    behavior: "auto" });
}
function fmtBytes(n) {
  if (!n) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  /* "46,9 KB" in Portuguese, "46.9 KB" in English: the card
     printed a decimal point on a Portuguese page. */
  const size = i ? n.toFixed(1) : String(n);
  return (lang === "pt" ? size.replace(".", ",") : size) + " " + units[i];
}
/* The one road into net.js: a loopback page asks for it, the
   public site never does -- no <script> tag in index.html, no
   entry in the service worker's public shell (see site/sw.js).
   A stub or odd embedding without a head to hold the script
   simply never loads it, exactly like the public page. */
if (IS_LOOPBACK_PAGE && typeof document !== "undefined"
    && typeof document.createElement === "function") {
  const netScript = document.createElement("script");
  netScript.src = "net.js";
  const netHost = document.head || document.documentElement;
  if (netHost && netHost.appendChild) netHost.appendChild(netScript);
}
