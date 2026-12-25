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
    badgeFree: "Domínio público e CC0", badgeNoAccount: "Sem conta",
    badgeHere: "Toca nesta página", badgeOffline: "Baixe e ouça sem internet",
    searchLabel: "Buscar na prateleira",
    searchPlaceholder: "Autor, obra, choro, orquestra…",
    catAll: "Tudo", categoriesLabel: "Categorias",
    searchResults: (n) => (n === 1 ? "1 música encontrada" : n + " músicas encontradas"),
    searchNone: "Nenhuma música com esse nome por aqui. Pode ser a categoria escolhida também — tente outro autor, ou volte à prateleira inteira com um toque.",
    clearSearch: "Limpar a busca",
    searchBridgeNet: (n) => (n === 1 ? "1 obra na rede com esse nome" : n + " obras na rede com esse nome") + " — ver na rede",
    searchBridgeShelf: (n) => (n === 1 ? "1 música na prateleira com esse nome" : n + " músicas na prateleira com esse nome") + " — ver na prateleira",
    showWholeShelf: "Ver a prateleira inteira",
    shelfEmpty: "A prateleira ainda está vazia neste aparelho. Quando houver músicas, elas aparecem aqui para ouvir com um toque.",
    back15: "Voltar 15 segundos", forward30: "Avançar 30 segundos",
    redeEyebrow: "Opcional · vem desligada",
    redeStateOff: "Rede desligada", redeStateOn: "Rede conectada",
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
    chaptersLabel: "Capítulos", chapterN: (n) => "Capítulo " + n, partN: (n) => "Parte " + n,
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
    qualityBadgeLight: "leve", qualityBadgeQuality: "qualidade",
    qualityBadgeOriginal: "original",
    nextHeldSaveData: "A faixa acabou e eu parei aqui: seu aparelho está no modo de economizar dados, e a próxima gastaria internet sem você pedir. Toque em “Próxima faixa” quando quiser continuar.",
    nextHeldSlow: "A faixa acabou e eu parei aqui: seu navegador acha que a conexão está fraca — é uma estimativa dele —, e a próxima gastaria internet sem você pedir. Toque em “Próxima faixa” quando quiser continuar.",
    downloadOriginal: "Baixar original", downloadLight: "Baixar leve",
    audioErrorLight: "Não consegui carregar a versão leve desta faixa. Não troquei sozinho para o arquivo original, que é bem maior, para não gastar a sua internet sem você pedir. Confira a conexão e toque em “Ouvir aqui” de novo, ou escolha “Qualidade” na prateleira se quiser o original.",
    listen: "Ouvir aqui",
    pause: "Pausar",
    play: "Tocar",
    count: (n, mins) => (n === 1 ? "1 música livre" : n + " músicas livres") + " · " + mins + " min no total",
    loadingAudio: "Carregando o áudio… numa conexão lenta, pode levar alguns segundos.",
    audioStalled: "A conexão está muito lenta ou caiu no meio, e o áudio não veio. Seu lugar está guardado: quando ela voltar, toque em pausar e depois em tocar, ou recarregue a página.",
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
    sleep: "Temporizador", sleepOff: "Desligado",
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
    whenToday: "hoje", whenYesterday: "ontem",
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
    redeTitle: "Rede VOX: áudios de outras prateleiras",
    redeExplain: "Ao conectar, sua prateleira fica visível para outros nós da rede, seu endereço de internet (IP) fica visível para os pares e pontos de encontro, o catálogo sincroniza sozinho e os áudios colocados por outras pessoas aparecem aqui para ouvir e baixar. Seu VOX também serve os seus áudios para os outros, dentro de limites de disco e de banda. Sem conta. Dado pessoal, nenhum — a menos que você mesmo escreva um no nome opcional da prateleira, abaixo. A rede vem desligada: só liga quando você aperta o botão, e desligar para de anunciar, servir e sincronizar.",
    redeLimit: "A rede se atualiza continuamente enquanto houver nós ligados e alcançáveis: o catálogo viaja de nó em nó, mesmo que quem colocou o áudio já tenha desligado. O áudio em si baixa de quem estiver online segurando os blocos; se ninguém estiver, a obra fica no catálogo esperando um detentor voltar. Na primeira vez, o Windows pode perguntar se permite a conexão do VOX: permita em redes privadas.",
    redeConsent: "Ao conectar, sua prateleira e seu endereço de internet (IP) ficam visíveis para os pares — detalhes logo abaixo. A rede vem desligada.",
    redeConnect: "Conectar à rede", redeDisconnect: "Desconectar da rede",
    redeSyncNow: "Sincronizar agora", redeSyncing: "Sincronizando…",
    redeSyncingNote: " · sincronizando agora (pode levar minutos numa rede lenta; o que já chegou já está na lista)",
    redeSyncNever: " · ainda não sincronizou neste aparelho",
    redeClockBehind: " O relógio deste aparelho parece atrasado: vários aparelhos da rede estão sendo recusados só pela data e pela hora, e por isso a rede pode parecer vazia. Confira a data e a hora nas configurações do aparelho — deixe no automático, se você puder — e sincronize de novo. O VOX não aceitou nada fora do prazo por causa deste aviso.",
    redeClockAhead: " O relógio deste aparelho parece adiantado: vários aparelhos da rede estão sendo recusados só pela data e pela hora, e por isso a rede pode parecer vazia. Confira a data e a hora nas configurações do aparelho — deixe no automático, se você puder — e sincronize de novo. O VOX não aceitou nada fora do prazo por causa deste aviso.",
    redeSyncLast: (when) => " · última sincronização " + when,
    redeSyncNone: (when) => " · última rodada " + when + ", mas nenhum aparelho respondeu",
    redeAt: (t) => "às " + t, redeYesterdayAt: (t) => "ontem às " + t,
    redeOnDateAt: (d, t) => "em " + d + " às " + t,
    redeStale: "O aplicativo local não respondeu agora; continuo tentando sozinho — o que você vê pode estar alguns segundos velho.",
    redeOff: "Rede desligada. Nada é anunciado, servido ou sincronizado.",
    redeUnavailable: "A rede do VOX não está disponível nesta instalação: o tocador local não respondeu à parte da rede. Feche e abra o VOX pelo lançador dele (no Linux/macOS, VOX-Linux-mac.sh); se continuar assim, esta cópia está incompleta ou antiga. A prateleira local continua funcionando.",
    redeOn: (peers, last, news) => "Conectado à rede · " + (peers === 1 ? "1 par conhecido online" : peers + " pares conhecidos online") + last + (news ? " · " + (news === 1 ? "1 obra nova" : news + " obras novas") + " da rede na última sincronização" : ""),
    redeSeeding: "Preparando sua prateleira inicial para servir…",
    redeDisk: (used, limit, held) => "Espaço da prateleira neste aparelho: você usa " + used + " de " + limit + (held ? " (mais " + held + " reservados para o que está chegando)" : "") + ". A conta inclui os blocos guardados e a cópia que toca, por isso uma obra pode ocupar cerca do dobro do áudio. Obras que baixam sozinhas de curadores que você segue não ficam fixadas: se faltar espaço, as mais antigas podem sair primeiro — fixe as que você quer guardar. Com o VOX aberto, a obra que você está ouvindo não sai para abrir espaço.",
    redeOwn: "Na minha prateleira", redeFollowed: "De curadores que você segue",
    redeNew: "Novos na rede (aguardando sua confiança)",
    redeNewNote: "Curadores novos aparecem aqui primeiro: nada baixa sozinho deles. Ouça, baixe se quiser e, se confiar, siga o curador para as próximas obras chegarem direto.",
    redeLocal: "neste aparelho", redeAvailable: "disponível na rede",
    redeListen: "Ouvir", redeDownloadWork: "Baixar", redeDownloading: (d, t) => t > 0 ? "Baixando blocos verificados: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" : "Procurando quem guarda esta obra… pode levar um pouco se ninguém estiver ligado.",
    redeEta: (m) => " · no ritmo de agora, falta cerca de " + m,
    redePlayableNow: (text, count, n, busy) => "Já dá para ouvir " + (count === 1 ? "o capítulo " : "os capítulos ") + text + " de " + n + " — " + (busy ? "o resto continua baixando enquanto você ouve." : "o resto ainda não baixou por completo."),
    redeChapterWaiting: (i, n) => "O capítulo " + i + " de " + n + " ainda não baixou por completo e verificado, então não toquei nada dele. Você pode continuar daqui quando ele chegar.",
    redeChapterArrived: (i, n) => "O capítulo " + i + " de " + n + " já chegou e foi verificado: ele já pode tocar.",
    redeCancelDownload: "Cancelar download",
    redeCancelling: "Cancelando o download… pode levar um instante até o bloco em andamento parar.",
    redeDownloadErrNoSpace: (n, f) => "Esta obra não cabe na prateleira da rede agora: ela precisa de " + fmtBytes(n) + " livres, contando os blocos e a cópia que toca, e há " + fmtBytes(f) + " livres (o limite é de 2 GB). Nada foi baixado. Remova obras baixadas que você não quer guardar e tente de novo.",
    redeSourceWaiting: (d, t) => "O aparelho que tem esta obra pediu uma pausa curta, para não sobrecarregar a conexão dele — continuo sozinho quando ele liberar, sem você fazer nada." + (t > 0 ? " Blocos verificados: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + "." : "") + " Você pode cancelar quando quiser.",
    redeDownloadErrBusy: "O aparelho que tem esta obra pediu para esperar um pouco e continuou ocupado, então parei por agora. O que já baixou ficou guardado; tente de novo mais tarde e continua de onde parou.",
    redeDownloadErrNoSourceCatalog: "Nenhum aparelho ligado está servindo esta obra agora. O catálogo dela já chegou até você; o áudio baixa quando alguém que o guarda estiver online. Tente de novo mais tarde ou peça para a pessoa ligar o VOX dela.",
    redeDownloadErrNoSourcePartial: "Nenhum aparelho ligado está servindo esta obra agora. O que já baixou ficou guardado e a próxima tentativa continua de onde parou.",
    redeDownloadErrFailed: "Não consegui baixar esta obra agora. O que já baixou ficou guardado; tente de novo mais tarde.",
    redeDownloadErrDisk: "Não consegui guardar esta obra neste aparelho. Confira se há espaço livre no disco e tente de novo; o que já baixou ficou guardado.",
    redeDownloadErrAlready: "Esta obra já está baixando; aguarde terminar.",
    redeDownloadCancelled: (d, t) => t ? "Download cancelado. Os blocos já verificados (" + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + ") ficaram guardados: baixe de novo quando você quiser e ele continua de onde parou." : "Download cancelado. Você pode baixar de novo quando quiser.",
    redeDownloadDeferred: (d, t) => "Quem guarda esta obra não respondeu a tempo, então parei por agora para a sincronização não ficar presa nela. " + (t ? "Os blocos já verificados (" + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + ") ficaram guardados e " : "") + "eu tento de novo sozinho mais tarde — você também pode baixar agora, se quiser.",
    redePartialHeld: (x, y) => "Você já tem " + x + " de " + y + " blocos (" + Math.max(0, Math.floor(100 * x / y)) + "%) neste aparelho — nada se perdeu. Continue o download quando quiser, ou remova esses blocos para liberar espaço.",
    redeResumeDownload: "Continuar o download",
    redeIntentQueue: (n) => "Na fila para baixar" + (n ? " (posição " + n + ")" : "") + " — baixo uma obra de cada vez, para a conexão ruim não derrubar todas. Pode fechar o VOX: eu lembro.",
    redeIntentNetworkOff: "Você pediu esta obra; ela baixa quando você ligar a rede. Pode fechar o VOX: eu lembro.",
    redeIntentRetry: (when) => "Quem guarda não respondeu agora. Tento de novo sozinho " + (when || "mais tarde") + " — o que já baixou está guardado. Pode fechar o VOX.",
    redeIntentPaused: "Download pausado por você. Os blocos já baixados ficam; continue quando quiser.",
    redeIntentNoSpace: "Sem espaço na prateleira para esta obra agora, então parei sem apagar nada seu. Remova obras ou blocos parciais que você não quer guardar e toque em Continuar.",
    redeIntentWanted: "Você pediu esta obra e eu lembro disso, mesmo se você fechar o VOX.",
    redeIntentStopped: "Parei de tentar esta obra: o que chegou não passou na conferência, ou ela está bloqueada aqui. Nada foi aceito sem prova. Você pode tentar de novo ou cancelar o pedido.",
    redeIntentHeld: (x, y) => " Já aqui: " + x + " de " + y + " blocos (" + Math.max(0, Math.floor(100 * x / y)) + "%).",
    redeIntentAt: (t) => "às " + t,
    redeIntentOn: (date, t) => "em " + date + ", às " + t,
    redeIntentDate: (day, month) => day + "/" + month,
    redeIntentSoon: "já já",
    redePauseDownload: "Pausar", redeContinueDownload: "Continuar",
    redeWaiting: "Pedidos seus esperando",
    redeWaitingNotInCatalogs: "Você pediu esta obra, mas ela não está mais nos catálogos que este aparelho conhece. Eu guardo o seu pedido e tento de novo quando alguém que a guarda aparecer — sem promessa de quando, porque isso depende de quem estiver na rede.",
    redeWaitingCuratorBlocked: "Você bloqueou o curador desta obra, então ela saiu da lista e este pedido não vai baixar. Cancele o pedido, ou desbloqueie o curador se mudou de ideia.",
    redeWaitingUnknown: "Este aparelho guarda um pedido antigo sem o nome da obra. Você pode deixar esperando ou cancelar.",
    redeWaitingSavedName: "Nome como estava no catálogo quando você pediu.",
    redeWaitingUnblockCurator: "Desbloquear o curador",
    redeWaitingWord: (n) => n + (n === 1 ? " pedido esperando" : " pedidos esperando"),
    redeShowMoreWaiting: (shown, total) => "Mostrar mais — você está vendo " + shown + " de " + total + " pedidos esperando",
    redeRange: (a, b) => a + " a " + b,
    redeRangesMore: (n) => "e mais " + n,
    redeRemovePartialConfirm: (t, x, y) => "Remover o que já baixou de “" + t + "”? Isso apaga os " + x + " de " + y + " blocos guardados neste aparelho (blocos que outra obra usa ficam) e libera o espaço. Para ouvir depois, você baixaria de novo do começo.",
    redePin: "Fixar (guardar e servir)", redeUnpin: "Desfixar",
    redeRemove: "Remover deste aparelho", redeBlockWork: "Bloquear obra",
    redeCurators: "Curadores", redeFollow: "Seguir", redeBlock: "Bloquear",
    redeUnfollow: "Deixar de seguir", redeTrustBlocked: "bloqueado",
    redeBlockedWorks: "Obras bloqueadas",
    redeBlockedNote: "Bloquear não é para sempre: desfazer aqui devolve a obra ou o curador ao catálogo na próxima sincronização.",
    redeResumeChapter: (i, n) => "capítulo " + i + " de " + n,
    redeUnblock: "Desbloquear", redeTrustOwn: "você", redeTrustFollowed: "seguido",
    redeTrustNew: "novo", redeWorksWord: (n) => n + (n === 1 ? " obra" : " obras"),
    redeChaptersWord: (n) => n + (n === 1 ? " capítulo" : " capítulos"),
    redePartsWord: (n) => n + (n === 1 ? " parte" : " partes"),
    redePart: (i, n) => "Parte " + i + " de " + n,
    redeResumePart: (i, n) => "parte " + i + " de " + n,
    redePlayableNowParts: (text, count, n, busy) => "Já dá para ouvir " + (count === 1 ? "a parte " : "as partes ") + text + " de " + n + " — " + (busy ? "o resto continua baixando enquanto você ouve." : "o resto ainda não baixou por completo."),
    redeWithTranscript: "com transcrição",
    redeCuratedBy: (n) => "Curadoria de " + n,
    redeShelfName: (id) => "Prateleira VOX " + id,
    redeShelfLocal: "Prateleira VOX local",
    redeCuratorFallback: (id) => "Curador " + id + "…",
    redeDuration: "Duração medida do áudio que você tem aqui",
    redeDurationApprox: "Duração aproximada, medida do áudio que você tem aqui",
    redeDetails: "Detalhes", redeDetailsBusy: "Buscando detalhes…",
    redeDeclaredDuration: "Duração declarada na própria obra, conferida pelo código dela; a medida do áudio vem quando ele chegar",
    redeDeclaredTranscript: (x, n, parts) => "Transcrição declarada em " + x + " de " + n + (parts ? (n === 1 ? " parte" : " partes") : (n === 1 ? " capítulo" : " capítulos")) + " — baixa junto com a obra, se quem a guarda servir as palavras também.",
    redeDeclaredMismatch: "A duração declarada desta obra não confere com o tamanho dela, então o VOX não repete esse número.",
    redeChapterTranscript: "transcrição declarada",
    redeDetailsMore: (n) => "… e mais " + n + (n === 1 ? " capítulo." : " capítulos."),
    redeDetailsSession: "Detalhes só nesta sessão: a prateleira da rede está cheia, e nada seu foi apagado para caber isto.",
    redeDetailsErrOff: "A rede está desligada. Ligue “Conectar à rede” para buscar os detalhes desta obra.",
    redeDetailsErrUnavailable: "Ninguém que guarda esta obra respondeu agora — o download também esperaria. Tente de novo mais tarde ou peça para a pessoa ligar o VOX dela.",
    redeDetailsErrRefused: "Quem respondeu mandou detalhes que não conferem com o código desta obra, então nada foi guardado. Tente de novo mais tarde.",
    redeDetailsErrBlocked: "Esta obra está bloqueada por você.",
    redeDetailsErrBusy: "Os detalhes desta obra já estão sendo buscados; aguarde um instante.",
    redeSearchLabel: "Buscar na rede",
    redeSearchPlaceholder: "Título, autor, curador, código da chave…",
    redeSearchFound: (parts) => "A busca achou: " + parts.join(" · "),
    redeBlockedWord: (n) => n + (n === 1 ? " obra bloqueada" : " obras bloqueadas"),
    redeSearchNone: "Nada na rede com esse nome por aqui. Limpe a busca para ver tudo.",
    redeSortLabel: "Ordem das obras", redeSortAuthor: "Por autor",
    redeSortRecent: "Chegaram por último",
    redeArrivedToday: "chegou hoje", redeArrivedYesterday: "chegou ontem",
    redeArrivedDays: (n) => n === 1 ? "chegou há 1 dia" : "chegou há " + n + " dias",
    redeShowMore: (shown, total) => "Mostrar mais — você está vendo " + shown + " de " + total + " obras",
    redeCuratorsWord: (n) => n + (n === 1 ? " curador" : " curadores"),
    redeShowMoreCurators: (shown, total) => "Mostrar mais — você está vendo " + shown + " de " + total + " curadores",
    redeShowMoreBlocked: (shown, total) => "Mostrar mais — você está vendo " + shown + " de " + total + " obras bloqueadas",
    redeChapterTitles: (n, parts) => (parts ? "Partes" : "Capítulos") + " (" + n + ")",
    redeAddTitle: "Colocar um áudio na minha prateleira",
    redeAddText: "Escolha um áudio seu, livre para compartilhar. Ele entra na sua prateleira e, com a rede ligada, aparece no catálogo das outras pessoas.",
    redeAddFile: "Arquivo de áudio", redeAddWorkTitle: "Título", redeAddAuthor: "Autor",
    redeAddLicense: "Licença", redeAddLicenseOwn: "Minha obra, compartilho livremente",
    redeAddBtn: "Colocar na minha prateleira",
    redeAddDone: "Áudio colocado na sua prateleira. Com a rede ligada, ele aparece para as outras pessoas na próxima sincronização.",
    redeAddMissing: "Escolha o arquivo e preencha título e autor.",
    redeAddTranscript: "Transcrição (.vtt ou .srt, opcional)",
    redeAddTranscriptNote: "A transcrição só entra junto, na criação: uma obra que já está na prateleira não muda — para dar transcrição a ela, coloque o áudio de novo com a transcrição, e nasce uma obra nova. De um .vtt em UTF-8 o VOX guarda os bytes exatos; um arquivo em Windows-1252 ele guarda como UTF-8 das mesmas palavras; um .srt ele converte para WebVTT ao criar a obra, e o hash prova a transcrição convertida guardada, verificável por quem baixar — nunca que o texto combina com o áudio. Só você sabe se o texto combina com o áudio.",
    redeAddDoneTranscript: "Áudio e transcrição colocados na sua prateleira. Ao ouvir, você pode abrir a transcrição, buscar uma palavra e pular para a fala. Com a rede ligada, os dois aparecem para as outras pessoas na próxima sincronização.",
    redeAddDoneTranscriptSrt: "Áudio colocado na sua prateleira, com o .srt convertido para WebVTT na criação — é a transcrição convertida que o hash prova. Ao ouvir, você pode abrir a transcrição, buscar uma palavra e pular para a fala.",
    redeAddTranscriptInvalid: "Esse arquivo não é uma transcrição válida: aceito WebVTT (.vtt começando com WEBVTT) ou SRT (.srt), em UTF-8 ou Windows-1252, com os tempos e o texto de cada fala e o fim nunca antes do começo. Um texto comum, sem tempos, não serve aqui. Nada foi enviado: corrija, escolha outra transcrição ou retire-a — o áudio escolhido continua aqui.",
    redeAddTranscriptLarge: "A transcrição é grande demais para um capítulo (o limite é de 4 MB de texto, dias de fala). Nada foi enviado: escolha uma transcrição menor ou retire a transcrição — o áudio escolhido continua aqui.",
    redeAddSplit: "Dividir em partes (áudios com mais de 25 minutos) para começar a ouvir antes de baixar tudo (recomendado). A obra guarda as partes, não o arquivo único original; desmarque para guardar o arquivo inteiro, byte a byte.",
    redeAddSplitTranscript: "Não deu para dividir esta transcrição com segurança; a obra entrou inteira.",
    redeAddSplitTranscriptNote: "A transcrição é cortada junto, cada parte com as palavras dela no relógio da parte; palavras, quem fala e tempos sobrevivem, comentários e formatação não. Desmarque para guardar áudio e transcrição inteiros, byte a byte.",
    redeSplitTranscriptDone: (n) => n === 1 ? "A transcrição foi cortada junto e ficou em 1 parte." : "A transcrição foi cortada junto, em " + n + " partes.",
    redeSplitDone: (n) => "Dividido em " + n + " partes: quem baixar começa a ouvir a primeira enquanto o resto chega.",
    redeSplitUnsupported: "Este formato (FLAC, M4A ou WebM) ainda não dá para dividir aqui; entrou inteiro, e quem baixar espera o download todo para ouvir.",
    redeSplitUnsafe: "Não deu para dividir este arquivo com segurança; entrou inteiro.",
    redeSplitTooShort: "Curto ou leve demais para valer a divisão; entrou inteiro.",
    redeManualTitle: "Encontrar alguém manualmente",
    redeManualText: "A descoberta automática já procura pares na sua rede de casa e na rede distribuída pública. Se quiser, adicione o endereço de um par ou de um ponto de encontro que alguém te passou, ou importe um arquivo de diretório.",
    redePeerLabel: "Endereço de um par", redePeerBtn: "Adicionar par",
    redePointLabel: "Ponto de encontro (opcional, substituível)",
    redePointBtn: "Adicionar ponto de encontro",
    redeDirLabel: "Arquivo de diretório", redeDirExport: "Exportar meu diretório",
    redeDirDone: (a, c) => "Diretório importado: " + (a === 1 ? "1 anúncio" : a + " anúncios") + ", " + (c === 1 ? "1 catálogo" : c + " catálogos") + ".",
    redeDirQueued: "Importando o diretório em segundo plano; as obras aparecem aqui em instantes.",
    redeDirTooLarge: (n, cap) => "Esse arquivo tem " + fmtBytes(n) + ", e um diretório do VOX leva até " + fmtBytes(cap) + " — nada foi enviado. Confira se você escolheu o arquivo de diretório certo (um .json pequeno, exportado de um VOX); pacote de obra é na caixa de pacotes, áudio é na caixa de adicionar.",
    redePeerDone: "Par adicionado e guardado. Com a rede ligada, a sincronização já começou; desligada, ele espera você conectar.",
    redePointDone: "Ponto de encontro adicionado e guardado. Com a rede ligada, a sincronização já começou; desligada, ele espera você conectar.",
    redeShelfTitle: "Nome da minha prateleira",
    redeShelfText: "Se quiser, dê um nome à sua prateleira — por exemplo, “Aulas de história”. Sem nome escolhido, ela aparece com o código da sua chave.",
    redeShelfLabel: "Nome (opcional, até 64 caracteres)", redeShelfBtn: "Salvar nome",
    redeShelfNote: "Com a rede ligada, esse nome vai no seu catálogo assinado e as outras pessoas o veem ao sincronizar — escreva só o que você quer mostrar. O nome não prova quem você é: qualquer pessoa pode escolher as mesmas palavras, sem conta e sem registro. Quem identifica a prateleira é a chave, e é por ela que seguir e bloquear funcionam. Deixe vazio e salve para voltar ao nome automático.",
    redeShelfDone: (n) => "A prateleira agora se chama “" + n + "”. Com a rede ligada, as outras pessoas veem o nome quando sincronizarem com o seu catálogo; desligada, ele espera você conectar. Quem já tinha um catálogo antigo pode ver o nome velho até sincronizar de novo.",
    redeShelfCleared: "Nome escolhido apagado: a prateleira voltou ao nome automático, com o código da chave. Quem já tinha o catálogo antigo pode ver o nome velho até sincronizar de novo.",
    redeShelfErrNotText: "O nome da prateleira precisa ser um texto. Nada foi mudado.",
    redeShelfErrTooLong: (n) => "Esse nome é longo demais: o limite é de " + (n || 64) + " caracteres, para caber no card de qualquer celular. Nada foi mudado.",
    redeShelfErrInvisible: "Esse nome tem caracteres invisíveis ou de controle, que podem disfarçar o que as outras pessoas leem. Escreva o nome só com letras, números e sinais visíveis. Nada foi mudado.",
    redeShelfErrGenerated: "Esse é o formato do nome automático de uma prateleira (o código da chave), então ele não pode ser escolhido à mão — pareceria a prateleira de outra chave. Escolha um nome seu. Nada foi mudado.",
    redeShelfErrDisk: "Não consegui guardar o nome no disco (talvez ele esteja cheio). O nome de antes continua valendo; tente de novo.",
    redeSyncPolTitle: "O que baixar sozinho",
    redeSyncPolText: "Isto vale só para o download automático de curadores que você segue; o que você pede pelo nome baixa sempre, e a política fica guardada só neste aparelho.",
    redeSyncPolLangLabel: "Idiomas aceitos (separados por vírgula; vazio = todos)",
    redeSyncPolMaxWorkLabel: "Tamanho máximo por obra, em MB (vazio = sem teto)",
    redeSyncPolMaxTotalLabel: "Total máximo por rodada automática, em MB (vazio = sem teto)",
    redeSyncPolOrderLabel: "Ordem de baixar",
    redeSyncPolOrderSmallest: "Menor primeiro",
    redeSyncPolOrderFewest: "Menos capítulos primeiro",
    redeSyncPolOrderId: "Pelo código da obra",
    redeSyncPolBtn: "Salvar política",
    redeSyncPolDone: "Política guardada neste aparelho. Ela passa a valer na próxima rodada automática de download dos curadores que você segue; o que você pedir pelo nome continua baixando sempre.",
    redeSyncPolErrInvalid: "Confira os tamanhos: escreva só números de zero para cima (por exemplo 50 ou 12,5), sem letras. Nada foi enviado e nada mudou.",
    redeSyncPolErrNotObject: "A política precisa ser uma lista de escolhas. Nada foi mudado.",
    redeSyncPolErrLanguage: "Um dos idiomas escritos não é um código de idioma que o VOX entende. Confira a lista, separada por vírgulas. Nada foi mudado.",
    redeSyncPolErrLimit: "Um dos limites não é um tamanho válido: use zero ou mais, ou deixe vazio para não ter teto. Nada foi mudado.",
    redeSyncPolErrOrder: "Essa ordem de baixar não existe. Escolha uma das três ordens da lista. Nada foi mudado.",
    redeSyncPolErrDisk: "Não consegui guardar a política no disco (talvez ele esteja cheio). A política de antes continua valendo; tente de novo.",
    redeErrInvalidRequest: "Pedido inválido. Nada foi mudado.",
    redeErrWorkInvalid: "Obra inválida.",
    redeErrCuratorInvalid: "Curador inválido.",
    redeErrActionUnknown: "Ação desconhecida.",
    redeErrAudioEmpty: "O arquivo de áudio está vazio.",
    redeErrAudioNotAudio: "Esse arquivo não parece um áudio válido (formatos aceitos: MP3, OGG, WAV, FLAC, M4A, AAC ou WebM). Confira se você escolheu o arquivo certo e tente de novo.",
    redeErrAudioChangedReading: "O arquivo mudou enquanto era lido; tente de novo.",
    redeErrAudioChangedStoring: "O arquivo mudou enquanto era guardado; nada foi guardado. Tente de novo.",
    redeErrManifestFields: "Os dados desse áudio não são válidos: título, autor ou licença longos demais ou com caracteres que não dá para guardar. Encurte e tente de novo.",
    redeErrAddNoSpace: "Não há espaço reservado para este áudio na prateleira da rede (o limite é de 2 GB, contando os blocos e a cópia que toca). Nada foi guardado. Remova obras baixadas que você não quer guardar e tente de novo.",
    redeErrMissingFields: "Preencha título, autor e licença do áudio.",
    redeErrTranscriptEmpty: "A transcrição escolhida está vazia. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    redeErrTranscriptTooLarge: "A transcrição é grande demais para um capítulo (o limite é de 4 MB de texto, dias de fala). Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    redeErrTranscriptNotText: "Não consegui ler a transcrição como texto: aceito UTF-8 e o Windows-1252 que os programas de legenda costumam salvar, mas esse arquivo não é nenhum dos dois (pode estar danificado, ou nem ser texto). Salve o .vtt ou .srt em UTF-8 e tente de novo. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    redeErrTranscriptMalformed: "Esse arquivo não é uma transcrição válida: aceito WebVTT (.vtt, começando com WEBVTT) ou SRT (.srt, com os tempos de cada fala, o fim nunca antes do começo). Um texto comum, sem tempos, não serve aqui. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    redeErrTranscriptNoCues: "A transcrição não tem nenhuma fala com texto dentro dela. Nada foi guardado: corrija a transcrição ou retire-a e tente de novo — o áudio escolhido continua o mesmo.",
    redeErrUploadTranscriptSize: "O tamanho declarado da transcrição não é um número válido; nada foi guardado. Tente de novo.",
    redeErrUploadTranscriptTooLarge: "A transcrição é grande demais para um capítulo (o limite é de 4 MB de texto, dias de fala). Nada foi guardado.",
    redeErrUploadTranscriptNoAudio: "A transcrição declarada não deixa áudio nenhum no envio; nada foi guardado. Tente de novo.",
    redeErrUploadSize: "O arquivo de áudio é grande demais ou está vazio.",
    redeErrUploadTranscriptInterrupted: "O envio da transcrição foi interrompido; nada foi guardado. Tente de novo.",
    redeErrUploadNoSpace: "Não há espaço reservado para receber este áudio na prateleira da rede (o limite é de 2 GB). Nada foi guardado. Remova obras baixadas que você não quer guardar e tente de novo.",
    redeErrUploadInterrupted: "O envio do áudio foi interrompido; tente de novo.",
    redeErrNetworkOffSync: "A rede está desligada. Ligue “Conectar à rede” para sincronizar.",
    redeErrDirectoryNotJson: "Esse arquivo de diretório não é um JSON válido.",
    redeErrDirectoryInvalid: "Arquivo de diretório inválido.",
    redeErrManifestNoSpace: "Não há espaço reservado para esta obra na prateleira da rede (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    redeErrReserveNoSpace: "Não há espaço reservado para esta obra na prateleira da rede (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    redeErrWorkRefusedHere: "Obra recusada neste aparelho.",
    redeErrWorkAskedHere: "Obra pedida neste aparelho.",
    redeErrWorkUnknown: "Obra desconhecida neste aparelho.",
    redeErrPlayableNoSpace: "Não há espaço na prateleira da rede para a cópia que toca desta obra (o limite é de 2 GB). Remova obras baixadas que você não quer guardar e tente de novo.",
    redeErrWorkNotComplete: "Esta obra ainda não baixou por completo.",
    redeErrWorkSizeMismatch: "O tamanho anunciado desta obra não confere com os blocos dela; ele foi recusado.",
    redeErrAudioSizeMismatch: "O áudio baixado não confere com o tamanho anunciado; ele foi recusado.",
    redeErrNodePortBusy: (p) => "Não consegui abrir a porta da rede (" + p + "). Outro programa pode estar usando as portas vizinhas; feche-o e tente de novo.",
    redeBundleGroup: "De pacotes que você importou",
    redeBundleBtn: (n) => "Pacote para outro aparelho · ≈ " + fmtBytes(n),
    redeBundleTooLargeCard: (n, cap) => "Sem pacote para esta obra: ela tem " + fmtBytes(n) + ", e um pacote leva até " + fmtBytes(cap) + ". Ela continua ouvível aqui. Outro aparelho pode tentar baixá-la pela rede do VOX, com os dois conectados, ou você pode colocar uma cópia menor, ou o áudio em obras separadas menores.",
    redeBundleMaking: "Preparando o pacote verificado… em obra grande, pode levar um pouco.",
    redeBundleDone: (n, m) => "Pacote pronto (" + fmtBytes(n) + ")" + (m ? ", sem a transcrição de " + (m === 1 ? "1 capítulo" : m + " capítulos") + " (ela não está neste aparelho; o áudio vai inteiro e verificado)" : "") + ", baixado neste aparelho. Leve o arquivo como você quiser — pen drive, mensagem, cabo — e, no outro VOX, use “Importar um pacote”. Sem internet, sem conta, e a rede continua como estava; o pacote não leva seu nome nem a sua chave.",
    redeBundleTitle: "Importar um pacote de outro aparelho",
    redeBundleText: "Alguém passou um pacote do VOX (.zip) para você? Escolha o arquivo: primeiro você vê uma prévia — obra, tamanho real e o que sairia para caber — e decide; ao importar, o VOX confere cada bloco do áudio, a transcrição e o manifesto antes de guardar qualquer coisa — pacote danificado ou adulterado não entra. Funciona sem internet, não liga a rede e não anuncia nada. Um pacote leva uma obra, até cerca de 512 MB. Para fazer um, use “Pacote para outro aparelho” no card de uma obra que já está aqui.",
    redeBundleFile: "Arquivo do pacote (.zip)",
    redeBundleListen: "Ouvir agora",
    redeBundleGone: "A obra desse pacote não está mais neste aparelho, então não há o que tocar. Importe o pacote de novo se você ainda tiver o arquivo.",
    redeBundleSending: (p, n) => "Enviando o pacote (" + fmtBytes(n) + ") para o VOX neste aparelho: " + p + "%",
    redeBundleSendingPlain: (n) => "Enviando o pacote (" + fmtBytes(n) + ") para o VOX neste aparelho…",
    redeBundleChecking: "Pacote enviado. O VOX está conferindo e guardando — nada entra antes de tudo conferir. Em pacote grande, pode levar um pouco.",
    redeBundleCancel: "Cancelar importação",
    redeBundleCancelling: "Cancelando a importação…",
    redeBundleCancelledSending: "Importação cancelada. Um pacote interrompido no envio é descartado e não entra; ele só entraria se já tivesse chegado inteiro no instante do toque, então confira a lista antes de importar de novo.",
    redeBundleCancelledChecking: "Você parou de esperar, mas o pacote já tinha sido enviado: o VOX pode terminar de conferir e a obra entrar neste aparelho, ou o pacote ser recusado na conferência; confira a lista — ela se atualiza sozinha — antes de importar de novo.",
    redeBundleImported: (t, n) => "“" + t + "” entrou neste aparelho, verificada e pronta para ouvir na lista acima. A rede continua como estava." + (n ? " Só a transcrição de " + (n === 1 ? "1 capítulo" : n + " capítulos") + " não veio no pacote." : ""),
    redeBundleCompleted: (t, n) => "“" + t + "” ficou completa e verificada neste aparelho, pronta para ouvir na lista acima." + (n ? " Só a transcrição de " + (n === 1 ? "1 capítulo" : n + " capítulos") + " não veio no pacote." : ""),
    redeBundleAlready: (t, n) => "Você já tinha “" + t + "” completa e verificada aqui; nada foi duplicado." + (n ? " A transcrição de " + (n === 1 ? "1 capítulo" : n + " capítulos") + " continua faltando: ela não veio no pacote." : ""),
    redeBundleSendFail: "Não consegui falar com o VOX neste aparelho. Tente de novo.",
    redeBundleErrInvalid: "Esse arquivo não passou na conferência de pacote do VOX: ele pode estar danificado, adulterado, incompleto ou nem ser um pacote do VOX. Nada foi guardado.",
    redeBundleErrTooLarge: "Grande demais para um pacote: um pacote do VOX leva até cerca de 512 MB por obra. Nada foi mudado.",
    redeBundleErrBlocked: "Esta obra está bloqueada por você neste aparelho. Desbloqueie primeiro, se quiser mesmo ficar com ela.",
    redeBundleErrNoSpace: "Não há espaço reservado para esta obra na prateleira da rede (o limite é de 2 GB, contando os blocos e a cópia que toca). Nada foi guardado. Remova obras baixadas que você não quer guardar e tente de novo.",
    redeBundleErrNotAudio: "O áudio dentro do pacote não parece um áudio válido, então nada foi guardado.",
    redeBundleErrIncomplete: "Não deu para fazer o pacote desta obra: ela não está completa e verificada neste aparelho (falta áudio, ou algo não conferiu), ou não cabe no formato de pacote. Nenhum arquivo foi criado.",
    redeBundleErrUnknown: "Obra desconhecida neste aparelho.",
    redeBundleErrBusy: "Esta obra está baixando agora. Aguarde terminar e tente de novo.",
    redeBundleErrDisk: "Não consegui guardar isso neste aparelho. Confira se há espaço livre no disco e tente de novo.",
    redeBundleErrChanged: "A prateleira mudou desde a prévia (ou o arquivo não é o mesmo), então nada foi guardado nem removido. Escolha o pacote de novo para ver uma prévia nova antes de importar.",
    redeBundleErrNeedsPreview: "Esta obra só cabe se obras que você não fixou saírem, e o VOX não remove nada sem você ver os nomes antes. Nada foi guardado nem removido. Recarregue a página (ou atualize o aplicativo), escolha o pacote de novo e decida na prévia.",
    redeBundlePreviewing: "Lendo a prévia do pacote — nada é guardado ainda…",
    redeBundlePreviewOld: "O VOX neste aparelho é antigo e não sabe mostrar a prévia do pacote, então nada foi importado às cegas. Atualize o aplicativo e escolha o pacote de novo.",
    redeBundlePreviewCancelled: "Prévia cancelada. Nada foi guardado nem removido.",
    redeBundleImport: "Importar",
    redeBundlePreviewCancel: "Cancelar",
    redeBundlePreviewLines: (p) => {
      const lines = ["“" + p.title + "”" + (p.author ? " — " + p.author : ""),
        (p.chapters === 1 ? "1 capítulo" : p.chapters + " capítulos")
          + " · a obra tem " + fmtBytes(p.total_size_bytes)
          + " (o arquivo do pacote tem " + fmtBytes(p.file_bytes) + ")"
          + (p.state === "already" ? "."
            : " e vai ocupar " + fmtBytes(p.needed_bytes)
              + " neste aparelho, contando os blocos e a cópia que toca.")];
      lines.push(p.transcripts
        ? "Transcrição no pacote: " + p.transcripts
          + (p.transcripts === 1 ? " capítulo." : " capítulos.")
          + (p.missing_transcripts ? " Faltando: " + p.missing_transcripts + "." : "")
        : p.missing_transcripts
          ? "Sem transcrição no pacote (" + p.missing_transcripts + " capítulo(s) declaram uma)."
          : "Sem transcrição declarada.");
      if (p.state === "already") lines.push("Você já tem esta obra completa aqui; importar de novo não duplica nada.");
      else if (p.state === "partial") lines.push("Uma parte desta obra já está aqui; o pacote completaria o que falta.");
      if (!p.fits) lines.push("Não cabe na prateleira da rede (limite de 2 GB), nem removendo as obras que você não fixou. Remova obras baixadas que você não quer guardar e tente de novo — nada foi guardado nem removido.");
      else if (p.evictions.length) lines.push("Para caber, estas obras que você não fixou sairiam deste aparelho: "
        + p.evictions.map((e) => "“" + (e.title || "obra sem título") + "”").join(", ")
        + ". Nenhuma outra sai: se a prateleira mudar, o VOX recusa e pede uma prévia nova.");
      else if (p.state !== "already") lines.push("Cabe sem remover nenhuma obra.");
      lines.push("Já conferido: a estrutura, os tamanhos e o manifesto do pacote. Ao importar, o VOX ainda confere cada bloco do áudio e se é áudio de verdade — se algo não conferir, nada entra.");
      return lines;
    },
    redeCuratorKey: (id) => "chave " + id,
    redeEmpty: "Nenhuma obra da rede ainda. Conecte-se e aguarde a sincronização — ou adicione um par manualmente. Sem rede, pacotes de outro aparelho também entram, abaixo.",
    redeEmptyNoPeers: "Conectado, mas nenhum par respondeu por enquanto — a rede pode estar vazia neste momento, e isso não é defeito do seu VOX. Ele funciona inteiro sem ela: ouça a prateleira, coloque um áudio seu ou importe um pacote de outro aparelho, abaixo. Quando alguém estiver online, as obras aparecem aqui sozinhas.",
    redeEmptyNoWorks: "Conectado e sincronizando, mas nenhuma obra da rede chegou ainda. A rede pode estar vazia por enquanto — o VOX funciona inteiro sem ela, e pacotes viajam sem rede, abaixo.",
    redeChapter: (i, n) => "Capítulo " + i + " de " + n,
    downloadHow: "O VOX instalado mora na sua máquina: o tocador abre só nela, sem conta e sem servidor de uma grande empresa no meio. Desinstalar um dia remove o programa e os atalhos, mas preserva os seus dados. A prateleira completa, com 30 faixas, continua aqui no site para ouvir e baixar faixa a faixa. Não há atualização automática: quando sair uma versão nova, baixe o instalador dela aqui e instale por cima — os seus dados ficam.",
    playShelf: "Tocar a prateleira",
    more: "Mais", less: "Menos",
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
    redeRemoveOwnConfirm: (t) => "Remover “" + t + "” deste aparelho? É uma obra sua: ela sai da sua prateleira e você deixa de servi-la na rede.",
    redePinned: "Fixada neste aparelho: ela fica guardada e o seu VOX serve os blocos para a rede.",
    redeUnpinned: "Desfixada. Ela continua neste aparelho, mas pode ser apagada se faltar espaço.",
    redeDownloadAsked: "Download pedido. O andamento aparece aqui no card.",
    redeDownloadHere: "Já está neste aparelho, pronta para ouvir.",
    redeListenWaiting: "Baixando para tocar: assim que um capítulo inteiro estiver verificado, sem esperar a obra toda, o play começa — se você não tiver posto outra coisa; senão eu aviso aqui, sem interromper você.",
    redeListenArrived: (t) => (t ? "“" + t + "”" : "A obra que você esperava") + " já chegou e foi verificada, e eu não interrompi o seu tocador. Toque em Ouvir para ouvir.",
    redeStopWaiting: "Parar de esperar",
    redeListenGaveUp: "Você parou de esperar: ela não vai tocar sozinha quando chegar, e o download não foi cancelado — ele continua por conta própria.",
    redeRemoved: (t) => "“" + t + "” saiu deste aparelho. Ela continua no catálogo, para baixar de novo se você quiser.",
    redeRemovedOwn: (t) => "“" + t + "” saiu da sua prateleira e você deixou de servi-la na rede.",
    redeRemoveLocalConfirm: (t) => "Remover “" + t + "” deste aparelho? Ela não está em catálogo nenhum aqui — pode ser a única cópia neste aparelho. Para ela voltar, você precisaria do pacote original ou de quem ainda a tenha.",
    redeRemovedLocal: (t) => "“" + t + "” saiu deste aparelho. Ela não estava em catálogo nenhum aqui: o pacote original, ou quem ainda a tenha, é o caminho de volta.",
    redeAddCheckNote: "Confira título e autor antes de colocar: eles ficam como estão na obra — corrigir depois é remover e colocar de novo, e nasce uma obra nova. Depois de um envio certo, autor e licença ficam preenchidos para o próximo arquivo; confira se servem para ele.",
    redeBlockedDone: (t) => "“" + t + "” foi bloqueada e saiu do catálogo. Para desfazer, use Desbloquear aqui.",
    redeUnblockedDone: (t) => "“" + t + "” foi desbloqueada e volta ao catálogo.",
    redeFollowedDone: (n) => "Você agora segue “" + n + "”: as próximas obras chegam direto.",
    redeUnfollowedDone: (n) => "Você deixou de seguir “" + n + "”. O que já está neste aparelho continua aqui.",
    redeCuratorBlockedDone: (n) => "As obras de “" + n + "” saem do seu catálogo. Para desfazer, use Desbloquear.",
    redeCuratorUnblockedDone: (n) => "“" + n + "” voltou: as obras aparecem de novo no catálogo.",
    redeDismiss: "Fechar aviso",
    redeAddSending: (p) => "Enviando o arquivo para o VOX neste aparelho: " + p + "%",
    redeAddSendingPlain: "Enviando o arquivo para o VOX neste aparelho…",
    redeAddSaving: "Arquivo enviado. O VOX está conferindo e guardando o áudio — em arquivo grande, pode levar um pouco.",
    redeAddSendFail: "Não consegui enviar o arquivo ao VOX neste aparelho. Tente de novo.",
    redeAddCancel: "Cancelar envio",
    redeAddCancelling: "Cancelando o envio…",
    redeAddCancelledSending: "Envio cancelado. Um envio interrompido não entra na sua prateleira; ele só entraria se o arquivo já tivesse chegado inteiro no instante do toque, então confira a lista antes de enviar de novo.",
    redeAddCancelledSaving: "Você parou de esperar, mas o arquivo já tinha sido enviado: o VOX pode terminar de conferir e colocar o áudio na sua prateleira, ou recusá-lo na conferência; confira a lista — ela se atualiza sozinha — antes de enviar de novo.",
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
    transcriptChaptersLabel: "Capítulos com transcrição neste aparelho", transcriptPartsLabel: "Partes com transcrição neste aparelho",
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
    footSource: "Código-fonte", footLicense: "Licença MIT",
    footNote: "Por si só, esta página não chama nenhum outro servidor: os links acima só abrem, numa aba nova, se você escolher.",
  },
  en: {
    skip: "Skip to the shelf",
    skipPlayer: "Skip to the player (Alt+P)",
    heroDownload: "Download VOX · on your phone",
    heroRede: "Network and bundles",
    badgeFree: "Public domain and CC0", badgeNoAccount: "No account",
    badgeHere: "Plays on this page", badgeOffline: "Download and listen offline",
    searchLabel: "Search the shelf",
    searchPlaceholder: "Composer, work, choro, orchestra…",
    catAll: "All", categoriesLabel: "Categories",
    searchResults: (n) => (n === 1 ? "1 track found" : n + " tracks found"),
    searchNone: "No track by that name here. The chosen category may be hiding it too — try another composer, or go back to the whole shelf with one tap.",
    clearSearch: "Clear the search",
    searchBridgeNet: (n) => (n === 1 ? "1 work on the network with that name" : n + " works on the network with that name") + " — see on the network",
    searchBridgeShelf: (n) => (n === 1 ? "1 track on the shelf with that name" : n + " tracks on the shelf with that name") + " — see on the shelf",
    showWholeShelf: "See the whole shelf",
    shelfEmpty: "The shelf is still empty on this device. When there are tracks, they will appear here to hear with one tap.",
    back15: "Back 15 seconds", forward30: "Forward 30 seconds",
    redeEyebrow: "Optional · starts off",
    redeStateOff: "Network off", redeStateOn: "Network connected",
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
    chaptersLabel: "Chapters", chapterN: (n) => "Chapter " + n, partN: (n) => "Part " + n,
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
    qualityBadgeLight: "light", qualityBadgeQuality: "quality",
    qualityBadgeOriginal: "original",
    nextHeldSaveData: "The track ended and I stopped here: your device is in data-saver mode, and the next one would spend internet without you asking. Tap “Next track” whenever you want to carry on.",
    nextHeldSlow: "The track ended and I stopped here: your browser thinks the connection is weak -- that is its estimate -- and the next one would spend internet without you asking. Tap “Next track” whenever you want to carry on.",
    downloadOriginal: "Download original", downloadLight: "Download light",
    audioErrorLight: "I could not load the light version of this track. I did not switch by myself to the original file, which is far larger, so as not to spend your internet without you asking. Check the connection and tap “Listen here” again, or choose “Quality” on the shelf if you want the original.",
    listen: "Listen here",
    pause: "Pause",
    play: "Play",
    count: (n, mins) => (n === 1 ? "1 free track" : n + " free tracks") + " · " + mins + " min in total",
    loadingAudio: "Loading the audio… on a slow connection this can take a few seconds.",
    audioStalled: "The connection is very slow or dropped midway, and the audio has not arrived. Your place is kept: when it comes back, tap pause and then play, or reload the page.",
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
    sleep: "Sleep timer", sleepOff: "Off",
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
    whenToday: "today", whenYesterday: "yesterday",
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
    redeTitle: "VOX network: audio from other shelves",
    redeExplain: "When you connect, your shelf becomes visible to other nodes, your internet address (IP) becomes visible to peers and meeting points, the catalog syncs by itself, and audio other people added appears here to listen and download. Your VOX also serves your audio to others, within disk and bandwidth limits. No account. No personal data either — unless you write some yourself into the optional shelf name below. The network starts off: it only turns on when you press the button, and turning it off stops announcing, serving, and syncing.",
    redeLimit: "The network keeps updating while nodes are on and reachable: the catalog travels node to node, even after whoever added the audio switched off. The audio itself downloads from whoever is online holding the blocks; if nobody is, the work stays in the catalog waiting for a holder to return. The first time, Windows may ask whether to allow VOX connections: allow on private networks.",
    redeConsent: "When you connect, your shelf and your internet address (IP) become visible to peers — details just below. The network starts off.",
    redeConnect: "Connect to the network", redeDisconnect: "Disconnect from the network",
    redeSyncNow: "Sync now", redeSyncing: "Syncing…",
    redeSyncingNote: " · syncing now (it can take minutes on a slow network; what already arrived is already in the list)",
    redeSyncNever: " · has not synced on this device yet",
    redeClockBehind: " This device's clock looks behind: several network devices are being refused only because of the date and time, which can make the network look empty. Check the date and time in the device settings — leave them on automatic if you can — and sync again. VOX accepted nothing out of date because of this note.",
    redeClockAhead: " This device's clock looks ahead: several network devices are being refused only because of the date and time, which can make the network look empty. Check the date and time in the device settings — leave them on automatic if you can — and sync again. VOX accepted nothing out of date because of this note.",
    redeSyncLast: (when) => " · last sync " + when,
    redeSyncNone: (when) => " · last round " + when + ", but no device answered",
    redeAt: (t) => "at " + t, redeYesterdayAt: (t) => "yesterday at " + t,
    redeOnDateAt: (d, t) => "on " + d + " at " + t,
    redeStale: "The local app did not answer just now; I keep trying by myself — what you see may be a few seconds old.",
    redeOff: "Network off. Nothing is announced, served, or synced.",
    redeUnavailable: "The VOX network is not available in this install: the local player did not answer the network part. Close VOX and reopen it through its launcher (on Linux/macOS, VOX-Linux-mac.sh); if it stays this way, this copy is incomplete or old. The local shelf keeps working.",
    redeOn: (peers, last, news) => "Connected · " + (peers === 1 ? "1 known peer online" : peers + " known peers online") + last + (news ? " · " + (news === 1 ? "1 new work" : news + " new works") + " from the network at last sync" : ""),
    redeSeeding: "Preparing your starter shelf to serve…",
    redeDisk: (used, limit, held) => "Shelf space on this device: you use " + used + " of " + limit + (held ? " (plus " + held + " reserved for what is arriving)" : "") + ". The count includes the stored blocks and the copy that plays, so a work can take about twice its audio. Works that download by themselves from curators you follow are not pinned: if space runs short, the oldest can leave first — pin the ones you want to keep. While VOX is open, the work you are listening to never leaves to make room.",
    redeOwn: "On my shelf", redeFollowed: "From curators you follow",
    redeNew: "New on the network (waiting for your trust)",
    redeNewNote: "New curators appear here first: nothing downloads from them by itself. Listen, download if you like, and follow the curator if you trust them.",
    redeLocal: "on this device", redeAvailable: "available on the network",
    redeListen: "Listen", redeDownloadWork: "Download", redeDownloading: (d, t) => t > 0 ? "Downloading verified blocks: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" : "Looking for whoever holds this work… it can take a while if nobody is on.",
    redeEta: (m) => " · at the current pace, about " + m + " left",
    redePlayableNow: (text, count, n, busy) => "You can already hear " + (count === 1 ? "chapter " : "chapters ") + text + " of " + n + " — " + (busy ? "the rest keeps downloading while you listen." : "the rest has not downloaded in full yet."),
    redeChapterWaiting: (i, n) => "Chapter " + i + " of " + n + " has not downloaded complete and verified yet, so I played none of it. You can carry on from here when it arrives.",
    redeChapterArrived: (i, n) => "Chapter " + i + " of " + n + " has arrived and been verified: it can play now.",
    redeCancelDownload: "Cancel download",
    redeCancelling: "Canceling the download… it can take a moment for the block in flight to stop.",
    redeDownloadErrNoSpace: (n, f) => "This work does not fit on the network shelf right now: it needs " + fmtBytes(n) + " free, counting the blocks and the copy that plays, and " + fmtBytes(f) + " are free (the limit is 2 GB). Nothing was downloaded. Remove downloaded works you do not want to keep and try again.",
    redeSourceWaiting: (d, t) => "The device that has this work asked for a short pause, so its connection is not overloaded — I will carry on by myself when it frees up, with nothing for you to do." + (t > 0 ? " Verified blocks: " + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + "." : "") + " You can cancel whenever you like.",
    redeDownloadErrBusy: "The device that has this work asked us to wait a little and stayed busy, so I stopped for now. What already downloaded stays stored; try again later and it resumes where it stopped.",
    redeDownloadErrNoSourceCatalog: "No device that is on is serving this work right now. Its catalog already reached you; the audio downloads when someone who keeps it is online. Try again later or ask the person to turn on their VOX.",
    redeDownloadErrNoSourcePartial: "No device that is on is serving this work right now. What already downloaded stays stored and the next try continues where it stopped.",
    redeDownloadErrFailed: "I could not download this work right now. What already downloaded stays stored; try again later.",
    redeDownloadErrDisk: "I could not save this work on this device. Check there is free space on the disk and try again; what already downloaded stays stored.",
    redeDownloadErrAlready: "This work is already downloading; wait for it to finish.",
    redeDownloadCancelled: (d, t) => t ? "Download canceled. The blocks already verified (" + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + ") stay stored: download again whenever you like and it resumes where it stopped." : "Download canceled. You can download again whenever you like.",
    redeDownloadDeferred: (d, t) => "Whoever holds this work did not answer in time, so I stopped for now rather than let sync stay stuck on it. " + (t ? "The blocks already verified (" + d + "/" + t + " · " + (d >= t ? 100 : Math.max(0, Math.floor(100 * d / t))) + "%" + ") stay stored, and " : "") + "I will try again by myself later — you can also download now, if you like.",
    redePartialHeld: (x, y) => "You already have " + x + " of " + y + " blocks (" + Math.max(0, Math.floor(100 * x / y)) + "%) on this device — nothing was lost. Continue the download whenever you like, or remove those blocks to free space.",
    redeResumeDownload: "Continue the download",
    redeIntentQueue: (n) => "In line to download" + (n ? " (position " + n + ")" : "") + " — I download one work at a time, so a bad connection does not bring them all down. You can close VOX: I will remember.",
    redeIntentNetworkOff: "You asked for this work; it downloads when you switch the network on. You can close VOX: I will remember.",
    redeIntentRetry: (when) => "Whoever holds it did not answer just now. I will try again by myself " + (when || "later") + " — what already downloaded is stored. You can close VOX.",
    redeIntentPaused: "Download paused by you. The blocks already downloaded stay; continue whenever you like.",
    redeIntentNoSpace: "No room on the shelf for this work right now, so I stopped without deleting anything of yours. Remove works or partial blocks you do not want to keep, then tap Continue.",
    redeIntentWanted: "You asked for this work and I remember it, even if you close VOX.",
    redeIntentStopped: "I stopped trying this work: what arrived did not pass verification, or it is blocked here. Nothing was accepted without proof. You can try again or cancel the ask.",
    redeIntentHeld: (x, y) => " Already here: " + x + " of " + y + " blocks (" + Math.max(0, Math.floor(100 * x / y)) + "%).",
    redeIntentAt: (t) => "at " + t,
    redeIntentOn: (date, t) => "on " + date + ", at " + t,
    redeIntentDate: (day, month) => month + "/" + day,
    redeIntentSoon: "shortly",
    redePauseDownload: "Pause", redeContinueDownload: "Continue",
    redeWaiting: "Your waiting asks",
    redeWaitingNotInCatalogs: "You asked for this work, but it is no longer in the catalogs this device knows. I keep your ask and try again when someone who holds it shows up — no promise of when, because that depends on who is on the network.",
    redeWaitingCuratorBlocked: "You blocked this work's curator, so it left the list and this ask will not download. Cancel the ask, or unblock the curator if you changed your mind.",
    redeWaitingUnknown: "This device holds an old ask without the work's name. You can leave it waiting or cancel it.",
    redeWaitingSavedName: "Name as the catalog had it when you asked.",
    redeWaitingUnblockCurator: "Unblock the curator",
    redeWaitingWord: (n) => n + (n === 1 ? " waiting ask" : " waiting asks"),
    redeShowMoreWaiting: (shown, total) => "Show more — you are seeing " + shown + " of " + total + " waiting asks",
    redeRange: (a, b) => a + " to " + b,
    redeRangesMore: (n) => "and " + n + " more",
    redeRemovePartialConfirm: (t, x, y) => "Remove what already downloaded of “" + t + "”? This deletes the " + x + " of " + y + " blocks stored on this device (blocks another work uses stay) and frees the space. To listen later, you would download again from the start.",
    redePin: "Pin (keep and serve)", redeUnpin: "Unpin",
    redeRemove: "Remove from this device", redeBlockWork: "Block work",
    redeCurators: "Curators", redeFollow: "Follow", redeBlock: "Block",
    redeUnfollow: "Unfollow", redeTrustBlocked: "blocked",
    redeBlockedWorks: "Blocked works",
    redeBlockedNote: "Blocking is not forever: undoing it here returns the work or curator to the catalog at the next sync.",
    redeResumeChapter: (i, n) => "chapter " + i + " of " + n,
    redeUnblock: "Unblock", redeTrustOwn: "you", redeTrustFollowed: "followed",
    redeTrustNew: "new", redeWorksWord: (n) => n + (n === 1 ? " work" : " works"),
    redeChaptersWord: (n) => n + (n === 1 ? " chapter" : " chapters"),
    redePartsWord: (n) => n + (n === 1 ? " part" : " parts"),
    redePart: (i, n) => "Part " + i + " of " + n,
    redeResumePart: (i, n) => "part " + i + " of " + n,
    redePlayableNowParts: (text, count, n, busy) => "You can already hear " + (count === 1 ? "part " : "parts ") + text + " of " + n + " — " + (busy ? "the rest keeps downloading while you listen." : "the rest has not downloaded in full yet."),
    redeWithTranscript: "with transcript",
    redeCuratedBy: (n) => "Curated by " + n,
    redeShelfName: (id) => "VOX shelf " + id,
    redeShelfLocal: "local VOX shelf",
    redeCuratorFallback: (id) => "Curator " + id + "…",
    redeDuration: "Duration measured from the audio you hold here",
    redeDurationApprox: "Approximate duration, measured from the audio you hold here",
    redeDetails: "Details", redeDetailsBusy: "Fetching details…",
    redeDeclaredDuration: "Duration declared in the work itself, checked against its code; the measured one comes with the audio",
    redeDeclaredTranscript: (x, n, parts) => "Transcript declared in " + x + " of " + n + (parts ? (n === 1 ? " part" : " parts") : (n === 1 ? " chapter" : " chapters")) + " — it downloads with the work, if whoever holds it serves the words too.",
    redeDeclaredMismatch: "This work's declared duration does not match its size, so VOX does not repeat that number.",
    redeChapterTranscript: "transcript declared",
    redeDetailsMore: (n) => "… and " + n + (n === 1 ? " more chapter." : " more chapters."),
    redeDetailsSession: "Details for this session only: the network shelf is full, and nothing of yours was deleted to fit this.",
    redeDetailsErrOff: "The network is off. Switch on “Connect to the network” to fetch this work's details.",
    redeDetailsErrUnavailable: "Nobody holding this work answered just now — the download would wait too. Try again later, or ask the person to switch their VOX on.",
    redeDetailsErrRefused: "Whoever answered sent details that do not match this work's code, so nothing was kept. Try again later.",
    redeDetailsErrBlocked: "You have blocked this work.",
    redeDetailsErrBusy: "This work's details are already being fetched; wait a moment.",
    redeSearchLabel: "Search the network",
    redeSearchPlaceholder: "Title, author, curator, key code…",
    redeSearchFound: (parts) => "The search found: " + parts.join(" · "),
    redeBlockedWord: (n) => n + (n === 1 ? " blocked work" : " blocked works"),
    redeSearchNone: "Nothing on the network by that name here. Clear the search to see everything.",
    redeSortLabel: "Order of the works", redeSortAuthor: "By author",
    redeSortRecent: "Most recent first",
    redeArrivedToday: "arrived today", redeArrivedYesterday: "arrived yesterday",
    redeArrivedDays: (n) => n === 1 ? "arrived 1 day ago" : "arrived " + n + " days ago",
    redeShowMore: (shown, total) => "Show more — you are seeing " + shown + " of " + total + " works",
    redeCuratorsWord: (n) => n + (n === 1 ? " curator" : " curators"),
    redeShowMoreCurators: (shown, total) => "Show more — you are seeing " + shown + " of " + total + " curators",
    redeShowMoreBlocked: (shown, total) => "Show more — you are seeing " + shown + " of " + total + " blocked works",
    redeChapterTitles: (n, parts) => (parts ? "Parts" : "Chapters") + " (" + n + ")",
    redeAddTitle: "Put audio on my shelf",
    redeAddText: "Pick audio of yours that is free to share. It joins your shelf and, with the network on, appears in other people's catalogs.",
    redeAddFile: "Audio file", redeAddWorkTitle: "Title", redeAddAuthor: "Author",
    redeAddLicense: "License", redeAddLicenseOwn: "My own work, shared freely",
    redeAddBtn: "Put it on my shelf",
    redeAddDone: "Audio added to your shelf. With the network on, it appears for other people at the next sync.",
    redeAddMissing: "Choose the file and fill in title and author.",
    redeAddTranscript: "Transcript (.vtt or .srt, optional)",
    redeAddTranscriptNote: "A transcript only joins at creation: a work already on the shelf never changes — to give it a transcript, add the audio again with the transcript and a new work is born. From a UTF-8 .vtt VOX keeps its exact bytes; a Windows-1252 file it stores as the UTF-8 of the same words; an .srt it converts to WebVTT as the work is created, and the hash proves the converted transcript stored, verifiable by whoever downloads it — never that the text matches the audio. Only you know whether the text matches the audio.",
    redeAddDoneTranscript: "Audio and transcript added to your shelf. While listening, you can open the transcript, search a word and jump to the passage. With the network on, both appear for other people at the next sync.",
    redeAddDoneTranscriptSrt: "Audio added to your shelf, with the .srt converted to WebVTT at creation — the converted transcript is what the hash proves. While listening, you can open the transcript, search a word and jump to the passage.",
    redeAddTranscriptInvalid: "That file is not a valid transcript: WebVTT (.vtt starting with WEBVTT) or SRT (.srt) will do, in UTF-8 or Windows-1252, with each line's times and words and no end before its start. Plain text, with no times, will not. Nothing was sent: fix it, choose another transcript, or remove it — the audio you chose is still here.",
    redeAddTranscriptLarge: "The transcript is too large for one chapter (the limit is 4 MB of text, days of speech). Nothing was sent: choose a smaller transcript or remove the transcript — the audio you chose is still here.",
    redeAddSplit: "Split it into parts (audio over 25 minutes) so listening can start before the whole download lands (recommended). The work keeps the parts, not the single original file; untick to keep the whole file, byte for byte.",
    redeAddSplitTranscript: "This transcript could not be split safely; the work went in whole.",
    redeAddSplitTranscriptNote: "The transcript is cut along, each part with its own words on that part's clock; words, speaker and times survive, comments and formatting do not. Untick to keep audio and transcript whole, byte for byte.",
    redeSplitTranscriptDone: (n) => n === 1 ? "The transcript was cut along and landed in 1 part." : "The transcript was cut along, into " + n + " parts.",
    redeSplitDone: (n) => "Split into " + n + " parts: whoever downloads it starts hearing the first while the rest arrives.",
    redeSplitUnsupported: "This format (FLAC, M4A or WebM) cannot be split here yet; it went in whole, and whoever downloads it waits for the full download to listen.",
    redeSplitUnsafe: "This file could not be split safely; it went in whole.",
    redeSplitTooShort: "Too short or too light to be worth splitting; it went in whole.",
    redeManualTitle: "Find someone manually",
    redeManualText: "Automatic discovery already looks for peers on your home network and on the public distributed network. If you like, add a peer or meeting-point address someone gave you, or import a directory file.",
    redePeerLabel: "Peer address", redePeerBtn: "Add peer",
    redePointLabel: "Meeting point (optional, replaceable)",
    redePointBtn: "Add meeting point",
    redeDirLabel: "Directory file", redeDirExport: "Export my directory",
    redeDirDone: (a, c) => "Directory imported: " + (a === 1 ? "1 announcement" : a + " announcements") + ", " + (c === 1 ? "1 catalog" : c + " catalogs") + ".",
    redeDirQueued: "Importing the directory in the background; works will appear here shortly.",
    redeDirTooLarge: (n, cap) => "That file is " + fmtBytes(n) + ", and a VOX directory carries up to " + fmtBytes(cap) + " — nothing was sent. Check that you picked the right directory file (a small .json, exported from a VOX); a work bundle goes in the bundle box, audio in the add box.",
    redePeerDone: "Peer added and kept. With the network on, sync has already started; off, it waits until you connect.",
    redePointDone: "Meeting point added and kept. With the network on, sync has already started; off, it waits until you connect.",
    redeShelfTitle: "My shelf's name",
    redeShelfText: "If you like, name your shelf — “History lessons”, say. With no name chosen, it shows with your key's code.",
    redeShelfLabel: "Name (optional, up to 64 characters)", redeShelfBtn: "Save name",
    redeShelfNote: "With the network on, this name rides your signed catalog and other people see it when they sync — write only what you want to show. The name proves nothing about who you are: anyone may choose the same words, with no account and no registry. The key is what identifies the shelf, and following and blocking work by it. Leave it empty and save to return to the automatic name.",
    redeShelfDone: (n) => "The shelf is now called “" + n + "”. With the network on, other people see the name when they sync with your catalog; off, it waits until you connect. Whoever already held an older catalog may see the old name until they sync again.",
    redeShelfCleared: "Chosen name erased: the shelf is back to its automatic name, with the key's code. Whoever already held the older catalog may see the old name until they sync again.",
    redeShelfErrNotText: "The shelf name needs to be text. Nothing was changed.",
    redeShelfErrTooLong: (n) => "That name is too long: the limit is " + (n || 64) + " characters, so it fits on any phone's card. Nothing was changed.",
    redeShelfErrInvisible: "That name has invisible or control characters, which can disguise what other people read. Write the name only with visible letters, numbers and signs. Nothing was changed.",
    redeShelfErrGenerated: "That is the shape of a shelf's automatic name (the key's code), so it cannot be chosen by hand — it would look like another key's shelf. Choose a name of your own. Nothing was changed.",
    redeShelfErrDisk: "I could not save the name to disk (it may be full). The name from before still stands; please try again.",
    redeSyncPolTitle: "What to fetch on its own",
    redeSyncPolText: "This applies only to the automatic downloading of curators you follow; what you ask for by name always downloads, and the policy stays on this device only.",
    redeSyncPolLangLabel: "Accepted languages (comma-separated; empty = all)",
    redeSyncPolMaxWorkLabel: "Largest work, in MB (empty = no limit)",
    redeSyncPolMaxTotalLabel: "Most per automatic round, in MB (empty = no limit)",
    redeSyncPolOrderLabel: "Download order",
    redeSyncPolOrderSmallest: "Smallest first",
    redeSyncPolOrderFewest: "Fewest chapters first",
    redeSyncPolOrderId: "By the work's code",
    redeSyncPolBtn: "Save policy",
    redeSyncPolDone: "Policy saved on this device. It takes effect at the next automatic download round for the curators you follow; what you ask for by name still always downloads.",
    redeSyncPolErrInvalid: "Check the sizes: write only numbers from zero up (for example 50 or 12.5), no letters. Nothing was sent and nothing changed.",
    redeSyncPolErrNotObject: "The policy needs to be a set of choices. Nothing was changed.",
    redeSyncPolErrLanguage: "One of the languages written is not a language code VOX understands. Check the comma-separated list. Nothing was changed.",
    redeSyncPolErrLimit: "One of the limits is not a valid size: use zero or more, or leave it empty for no limit. Nothing was changed.",
    redeSyncPolErrOrder: "That download order does not exist. Pick one of the three orders in the list. Nothing was changed.",
    redeSyncPolErrDisk: "I could not save the policy to disk (it may be full). The policy from before still stands; please try again.",
    redeErrInvalidRequest: "Invalid request. Nothing was changed.",
    redeErrWorkInvalid: "Invalid work.",
    redeErrCuratorInvalid: "Invalid curator.",
    redeErrActionUnknown: "Unknown action.",
    redeErrAudioEmpty: "The audio file is empty.",
    redeErrAudioNotAudio: "This file does not look like valid audio (accepted formats: MP3, OGG, WAV, FLAC, M4A, AAC or WebM). Check that you chose the right file and try again.",
    redeErrAudioChangedReading: "The file changed while it was being read; try again.",
    redeErrAudioChangedStoring: "The file changed while it was being saved; nothing was saved. Try again.",
    redeErrManifestFields: "This audio's details are not valid: title, author or license too long or with characters that cannot be stored. Shorten them and try again.",
    redeErrAddNoSpace: "There is no room reserved for this audio on the network shelf (the limit is 2 GB, counting the blocks and the copy that plays). Nothing was saved. Remove downloaded works you do not want to keep and try again.",
    redeErrMissingFields: "Fill in the audio's title, author and license.",
    redeErrTranscriptEmpty: "The chosen transcript is empty. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same.",
    redeErrTranscriptTooLarge: "The transcript is too large for one chapter (the limit is 4 MB of text, days of speech). Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same.",
    redeErrTranscriptNotText: "I could not read the transcript as text: I accept UTF-8 and the Windows-1252 that subtitle programs usually save, but this file is neither (it may be damaged, or not text at all). Save the .vtt or .srt in UTF-8 and try again. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same.",
    redeErrTranscriptMalformed: "This file is not a valid transcript: I accept WebVTT (.vtt, starting with WEBVTT) or SRT (.srt, with the times of each line, the end never before the start). Plain text, without times, does not work here. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same.",
    redeErrTranscriptNoCues: "The transcript has no line with any text in it. Nothing was saved: fix the transcript or remove it and try again — the chosen audio stays the same.",
    redeErrUploadTranscriptSize: "The declared transcript size is not a valid number; nothing was saved. Try again.",
    redeErrUploadTranscriptTooLarge: "The transcript is too large for one chapter (the limit is 4 MB of text, days of speech). Nothing was saved.",
    redeErrUploadTranscriptNoAudio: "The declared transcript leaves no audio in the upload; nothing was saved. Try again.",
    redeErrUploadSize: "The audio file is too large or is empty.",
    redeErrUploadTranscriptInterrupted: "The transcript upload was interrupted; nothing was saved. Try again.",
    redeErrUploadNoSpace: "There is no room reserved to receive this audio on the network shelf (the limit is 2 GB). Nothing was saved. Remove downloaded works you do not want to keep and try again.",
    redeErrUploadInterrupted: "The audio upload was interrupted; try again.",
    redeErrNetworkOffSync: "The network is off. Turn on “Connect to the network” to sync.",
    redeErrDirectoryNotJson: "This directory file is not valid JSON.",
    redeErrDirectoryInvalid: "Invalid directory file.",
    redeErrManifestNoSpace: "There is no room reserved for this work on the network shelf (the limit is 2 GB). Remove downloaded works you do not want to keep and try again.",
    redeErrReserveNoSpace: "There is no room reserved for this work on the network shelf (the limit is 2 GB). Remove downloaded works you do not want to keep and try again.",
    redeErrWorkRefusedHere: "Work refused on this device.",
    redeErrWorkAskedHere: "Work already asked for on this device.",
    redeErrWorkUnknown: "Unknown work on this device.",
    redeErrPlayableNoSpace: "There is no room on the network shelf for the copy of this work that plays (the limit is 2 GB). Remove downloaded works you do not want to keep and try again.",
    redeErrWorkNotComplete: "This work has not finished downloading yet.",
    redeErrWorkSizeMismatch: "This work's announced size does not match its blocks; it was refused.",
    redeErrAudioSizeMismatch: "The downloaded audio does not match the announced size; it was refused.",
    redeErrNodePortBusy: (p) => "I could not open the network port (" + p + "). Another program may be using the neighbouring ports; close it and try again.",
    redeBundleGroup: "From bundles you imported",
    redeBundleBtn: (n) => "Bundle for another device · ≈ " + fmtBytes(n),
    redeBundleTooLargeCard: (n, cap) => "No bundle for this work: it is " + fmtBytes(n) + ", and one bundle carries up to " + fmtBytes(cap) + ". It stays listenable here. Another device can try downloading it over the VOX network, with both connected, or you can add a smaller copy, or the audio as separate smaller works.",
    redeBundleMaking: "Preparing the verified bundle… a large work can take a little while.",
    redeBundleDone: (n, m) => "Bundle ready (" + fmtBytes(n) + ")" + (m ? ", without the transcript of " + (m === 1 ? "1 chapter" : m + " chapters") + " (it is not on this device; the audio travels whole and verified)" : "") + ", downloaded on this device. Carry the file however you like — USB stick, message, cable — and, in the other VOX, use “Import a bundle”. No internet, no account, and the network stays as it was; the bundle carries neither your name nor your key.",
    redeBundleTitle: "Import a bundle from another device",
    redeBundleText: "Did someone hand you a VOX bundle (.zip)? Choose the file: first you see a preview — the work, its real size, and what would leave to make room — and decide; on import, VOX checks every audio block, the transcript, and the manifest before storing anything — a damaged or tampered bundle does not get in. It works offline, does not switch the network on, and announces nothing. One bundle carries one work, up to about 512 MB. To make one, use “Bundle for another device” on the card of a work already here.",
    redeBundleFile: "Bundle file (.zip)",
    redeBundleListen: "Listen now",
    redeBundleGone: "That bundle's work is no longer on this device, so there is nothing to play. Import the bundle again if you still have the file.",
    redeBundleSending: (p, n) => "Sending the bundle (" + fmtBytes(n) + ") to VOX on this device: " + p + "%",
    redeBundleSendingPlain: (n) => "Sending the bundle (" + fmtBytes(n) + ") to VOX on this device…",
    redeBundleChecking: "Bundle sent. VOX is checking and storing it — nothing gets in before everything checks out. A large bundle can take a little while.",
    redeBundleCancel: "Cancel import",
    redeBundleCancelling: "Canceling the import…",
    redeBundleCancelledSending: "Import canceled. A bundle interrupted while sending is thrown away and does not get in; it would only get in if it had already arrived whole at the instant you tapped, so check the list before importing again.",
    redeBundleCancelledChecking: "You stopped waiting, but the bundle had already been sent: VOX may finish checking it and the work may land on this device, or the bundle may be refused in the check; check the list — it updates by itself — before importing again.",
    redeBundleImported: (t, n) => "“" + t + "” is on this device now, verified and ready to hear in the list above. The network stays as it was." + (n ? " Only the transcript of " + (n === 1 ? "1 chapter" : n + " chapters") + " did not come in the bundle." : ""),
    redeBundleCompleted: (t, n) => "“" + t + "” is complete and verified on this device now, ready to hear in the list above." + (n ? " Only the transcript of " + (n === 1 ? "1 chapter" : n + " chapters") + " did not come in the bundle." : ""),
    redeBundleAlready: (t, n) => "You already had “" + t + "” complete and verified here; nothing was duplicated." + (n ? " The transcript of " + (n === 1 ? "1 chapter" : n + " chapters") + " is still missing: it did not come in the bundle." : ""),
    redeBundleSendFail: "I could not talk to VOX on this device. Please try again.",
    redeBundleErrInvalid: "That file did not pass the VOX bundle check: it may be damaged, tampered with, incomplete, or not a VOX bundle at all. Nothing was stored.",
    redeBundleErrTooLarge: "Too large for a bundle: a VOX bundle carries up to about 512 MB per work. Nothing was changed.",
    redeBundleErrBlocked: "This work is blocked by you on this device. Unblock it first if you really want to keep it.",
    redeBundleErrNoSpace: "There is no room reserved for this work on the network shelf (the limit is 2 GB, counting the blocks and the playable copy). Nothing was stored. Remove downloaded works you do not want to keep and try again.",
    redeBundleErrNotAudio: "The audio inside the bundle does not look like valid audio, so nothing was stored.",
    redeBundleErrIncomplete: "I could not make this work's bundle: it is not complete and verified on this device (audio is missing, or something did not check out), or it does not fit the bundle format. No file was created.",
    redeBundleErrUnknown: "Work unknown on this device.",
    redeBundleErrBusy: "This work is downloading right now. Wait for it to finish and try again.",
    redeBundleErrDisk: "I could not store that on this device. Check there is free disk space and try again.",
    redeBundleErrChanged: "The shelf changed since the preview (or the file is not the same), so nothing was stored or removed. Choose the bundle again to see a fresh preview before importing.",
    redeBundleErrNeedsPreview: "This work only fits if works you did not pin leave, and VOX removes nothing without showing you the names first. Nothing was stored or removed. Reload the page (or update the app), choose the bundle again, and decide in the preview.",
    redeBundlePreviewing: "Reading the bundle preview — nothing is stored yet…",
    redeBundlePreviewOld: "VOX on this device is older and cannot show a bundle preview, so nothing was imported blind. Update the app and choose the bundle again.",
    redeBundlePreviewCancelled: "Preview canceled. Nothing was stored or removed.",
    redeBundleImport: "Import",
    redeBundlePreviewCancel: "Cancel",
    redeBundlePreviewLines: (p) => {
      const lines = ["“" + p.title + "”" + (p.author ? " — " + p.author : ""),
        (p.chapters === 1 ? "1 chapter" : p.chapters + " chapters")
          + " · the work is " + fmtBytes(p.total_size_bytes)
          + " (the bundle file is " + fmtBytes(p.file_bytes) + ")"
          + (p.state === "already" ? "."
            : " and will take " + fmtBytes(p.needed_bytes)
              + " on this device, counting the blocks and the playable copy.")];
      lines.push(p.transcripts
        ? "Transcript in the bundle: " + p.transcripts
          + (p.transcripts === 1 ? " chapter." : " chapters.")
          + (p.missing_transcripts ? " Missing: " + p.missing_transcripts + "." : "")
        : p.missing_transcripts
          ? "No transcript in the bundle (" + p.missing_transcripts + " chapter(s) declare one)."
          : "No transcript declared.");
      if (p.state === "already") lines.push("You already have this work complete here; importing again duplicates nothing.");
      else if (p.state === "partial") lines.push("Part of this work is already here; the bundle would complete what is missing.");
      if (!p.fits) lines.push("It does not fit the network shelf (2 GB limit), even removing the works you did not pin. Remove downloaded works you do not want to keep and try again — nothing was stored or removed.");
      else if (p.evictions.length) lines.push("To make room, these works you did not pin would leave this device: "
        + p.evictions.map((e) => "“" + (e.title || "untitled work") + "”").join(", ")
        + ". No other work leaves: if the shelf changes, VOX refuses and asks for a fresh preview.");
      else if (p.state !== "already") lines.push("It fits without removing any work.");
      lines.push("Already checked: the bundle's structure, sizes, and manifest. On import, VOX still checks every audio block and that it is real audio — if anything fails, nothing gets in.");
      return lines;
    },
    redeCuratorKey: (id) => "key " + id,
    redeEmpty: "No network works yet. Connect and wait for sync — or add a peer manually. With no network, bundles from another device also come in, below.",
    redeEmptyNoPeers: "Connected, but no peer has answered yet — the network may simply be empty right now, and that is not a fault in your VOX. It works in full without it: hear the shelf, add audio of your own, or import a bundle from another device, below. When someone is online, works appear here by themselves.",
    redeEmptyNoWorks: "Connected and syncing, but no network work has arrived yet. The network may be empty for now — VOX works in full without it, and bundles travel with no network, below.",
    redeChapter: (i, n) => "Chapter " + i + " of " + n,
    downloadHow: "Installed VOX lives on your machine: the player opens only there, with no account and no big-company server in between. Uninstalling one day removes the program and shortcuts but preserves your data. The full 30-track shelf stays here on the site to hear and download track by track. There is no automatic update: when a new version comes out, download its installer here and install over the top — your data stays.",
    playShelf: "Play the shelf",
    more: "More", less: "Less",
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
    redeRemoveOwnConfirm: (t) => "Remove “" + t + "” from this device? It is your own work: it leaves your shelf and you stop serving it on the network.",
    redePinned: "Pinned on this device: it stays stored and your VOX serves its blocks to the network.",
    redeUnpinned: "Unpinned. It stays on this device, but may be erased if space runs short.",
    redeDownloadAsked: "Download requested. Progress shows here on the card.",
    redeDownloadHere: "Already on this device, ready to hear.",
    redeListenWaiting: "Downloading to play: as soon as one whole chapter is verified, without waiting for the whole work, playback starts — if you have not put something else on; otherwise I say so here, without interrupting you.",
    redeListenArrived: (t) => (t ? "“" + t + "”" : "The work you were waiting for") + " has arrived and been verified, and I did not interrupt your player. Tap Listen to hear it.",
    redeStopWaiting: "Stop waiting",
    redeListenGaveUp: "You stopped waiting: it will not start by itself when it arrives, and the download was not canceled — it keeps going on its own.",
    redeRemoved: (t) => "“" + t + "” left this device. It stays in the catalog, to download again if you like.",
    redeRemovedOwn: (t) => "“" + t + "” left your shelf and you stopped serving it on the network.",
    redeRemoveLocalConfirm: (t) => "Remove “" + t + "” from this device? It is in no catalog here — it may be the only copy on this device. To bring it back you would need the original bundle, or someone who still has it.",
    redeRemovedLocal: (t) => "“" + t + "” left this device. It was in no catalog here: the original bundle, or someone who still has it, is the way back.",
    redeAddCheckNote: "Check the title and author before adding: they stay exactly as they are in the work — fixing them later means removing it and adding it again, and a new work is born. After a successful upload the author and license stay filled in for the next file; check they fit it.",
    redeBlockedDone: (t) => "“" + t + "” was blocked and left the catalog. To undo it, use Unblock here.",
    redeUnblockedDone: (t) => "“" + t + "” was unblocked and returns to the catalog.",
    redeFollowedDone: (n) => "You now follow “" + n + "”: the next works arrive directly.",
    redeUnfollowedDone: (n) => "You stopped following “" + n + "”. What is already on this device stays here.",
    redeCuratorBlockedDone: (n) => "Works by “" + n + "” leave your catalog. To undo it, use Unblock.",
    redeCuratorUnblockedDone: (n) => "“" + n + "” is back: the works appear in the catalog again.",
    redeDismiss: "Dismiss",
    redeAddSending: (p) => "Sending the file to VOX on this device: " + p + "%",
    redeAddSendingPlain: "Sending the file to VOX on this device…",
    redeAddSaving: "File sent. VOX is checking and storing the audio — a large file can take a little while.",
    redeAddSendFail: "I could not send the file to VOX on this device. Try again.",
    redeAddCancel: "Cancel upload",
    redeAddCancelling: "Canceling the upload…",
    redeAddCancelledSending: "Upload canceled. An interrupted upload does not join your shelf; it would only join if the file had already arrived whole at the instant you tapped, so check the list before sending again.",
    redeAddCancelledSaving: "You stopped waiting, but the file had already been sent: VOX may finish checking it and put the audio on your shelf, or refuse it in the check; check the list — it updates by itself — before sending again.",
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
    transcriptChaptersLabel: "Chapters with a transcript on this device", transcriptPartsLabel: "Parts with a transcript on this device",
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
    footSource: "Source code", footLicense: "MIT license",
    footNote: "On its own, this page calls no other server: the links above open, in a new tab, only if you choose them.",
  },
};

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
  renderNetFormMsgs();
  renderNetUpload();
  renderBundlePreview();
  renderNetBundleProgress();
  renderShelf();
  renderNetwork();
  updateNow();
  renderTranscript(); /* the open sheet follows the page language */
  renderChapterList(true);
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
  syncTranscript(false);
  syncChapterList();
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
  if (btn) btn.addEventListener("click", () => clearSearch(inputId));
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
  renderNetwork();
}
if ($("redeSearch")) $("redeSearch").addEventListener("input", (e) => {
  renderSearchClears();
  clearTimeout(netSearchTimer);
  const apply = () => applyNetQuery(e.target.value);
  if (!e.target.value) apply();
  else netSearchTimer = setTimeout(apply, 150);
});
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
}
[["redeSortAuthor", false], ["redeSortRecent", true]]
  .forEach(([id, recent]) => {
    const b = $(id);
    if (b) b.addEventListener("click", () => {
      if (netSortRecent === recent) return;
      netSortRecent = recent;
      renderNetSort();
      renderNetwork();
    });
  });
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
function renderPlayerLoading() {
  const el = $("playerLoading");
  if (!el) return;
  el.textContent = audioLoading
    ? (audioStalled ? STR[lang].audioStalled : STR[lang].loadingAudio)
    : "";
  el.hidden = !audioLoading;
  syncPlayerSpace();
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
  updateTranscriptActive(false);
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

/* ---- Rede VOX (opt-in mesh) -------------------------------------------
   Only in the installed app: the section stays hidden unless the local
   loopback API answers, so the public site never shows it and never
   probes for it. Off by default; the button is the opt-in. */
let netStatus = null;
let netPlay = null;
const NET_LOCAL = typeof window !== "undefined" && !!window.location
  && ["127.0.0.1", "localhost", "[::1]", "::1"]
    .includes(window.location.hostname);

function netMsg(text) { const el = $("redeMsg"); if (el) el.textContent = text || ""; }
/* A form answers beside itself. Every network word used to land in
   the panel at the top of the section, so a person at the add-audio
   or manual-peer form, screens below on a phone, tapped a button
   and met silence -- and the 5-second poll then overwrote even that
   with any general sync error. Form messages are state keyed by
   form: the poll never touches them (no flicker, no vanishing), and
   a language switch re-renders ours and any backend refusal that
   carries a known code; the rest keep the backend's own words.
   The top panel keeps only what belongs to the whole network (connect, sync, the poll's last error). */
const NET_FORM_MSGS = { add: "redeAddMsg", peer: "redePeerMsg",
                        point: "redePointMsg", dir: "redeDirMsg",
                        shelf: "redeShelfMsg", bundle: "redeBundleMsg",
                        syncpol: "redeSyncPolMsg" };
/* Typed but not yet saved: the 5-second poll must never erase a
   name being written, so it only fills the field while untouched. */
let netShelfNameDirty = false;
/* Keys whose display name another key also wears: a name is words
   anyone may pick, so a card whose curator name is shared says
   which key it is. Kept on the status the card already reads. */
function sharedCuratorKeys(curators) {
  const byName = Object.create(null); /* a peer may be __proto__ */
  (curators || []).forEach((c) => {
    if (!c.public_key || !c.name) return;
    /* Invisible twins count as the same words: joiners and
       variation selectors vanish, a no-break space is a space. */
    const key = fold(curatorName(c.name))
      .replace(/[\u200c\u200d\ufe0e\ufe0f]/g, "")
      .replace(/\u00a0/g, " ").trim();
    (byName[key] = byName[key] || []).push(c.public_key);
  });
  const shared = new Set();
  Object.values(byName).forEach((keys) => {
    if (keys.length > 1) keys.forEach((k) => shared.add(k));
  });
  return shared;
}
function renderShelfNameForm(st) {
  const box = $("redeShelfBox");
  if (!box) return;
  /* An older local app sends no shelf_name: no form it cannot save. */
  box.hidden = !("shelf_name" in st);
  if (box.hidden) return;
  const input = $("redeShelfNameInput");
  if (!input) return;
  const generated = "Prateleira VOX "
    + (st.public_key ? String(st.public_key).slice(0, 8) : "local");
  input.placeholder = curatorName(generated);
  if (!netShelfNameDirty) input.value = st.shelf_name || "";
}
/* The sync policy form (cycle 74): what the automatic round may
   fetch from followed curators. MB on screen is the app's own MB:
   fmtBytes divides by 1024, so the form converts with 1024*1024
   too -- the number a person types is the number the cards print.
   Typed but not yet saved: the 5-second poll fills the fields only
   while untouched, exactly like the shelf name above. */
let netSyncPolDirty = false;
const SYNC_POL_MB = 1024 * 1024;
const SYNC_POL_ORDERS = ["smallest_first", "fewest_chapters", "work_id"];
function syncPolBytesToMbText(bytes) {
  if (bytes == null) return "";
  const n = Number(bytes);
  if (!Number.isFinite(n) || n < 0) return "";
  const mb = n / SYNC_POL_MB;
  if (Number.isInteger(mb)) return String(mb);
  /* At most one decimal place, like fmtBytes: never invent
     precision the stored bytes do not have. */
  return String(Math.round(mb * 10) / 10);
}
function syncPolMbFieldToBytes(raw) {
  const text = String(raw == null ? "" : raw).trim().replace(",", ".");
  if (!text) return { ok: true, value: null };
  if (!/^\d+(\.\d+)?$/.test(text)) return { ok: false, value: null };
  const mb = Number(text);
  if (!Number.isFinite(mb) || mb < 0) return { ok: false, value: null };
  const bytes = Math.round(mb * SYNC_POL_MB);
  if (!Number.isSafeInteger(bytes)) return { ok: false, value: null };
  return { ok: true, value: bytes };
}
function syncPolLanguagesFromText(raw) {
  const seen = new Set(); const out = [];
  String(raw == null ? "" : raw).split(",").forEach((part) => {
    const word = part.trim().toLowerCase();
    if (word && !seen.has(word)) { seen.add(word); out.push(word); }
  });
  return out;
}
function fillSyncPolicyForm(pol) {
  const p = pol || {};
  const langInput = $("redeSyncPolLangInput");
  if (langInput) langInput.value = Array.isArray(p.languages)
    ? p.languages.join(", ") : "";
  const workInput = $("redeSyncPolMaxWorkInput");
  if (workInput) workInput.value = syncPolBytesToMbText(p.max_work_bytes);
  const totalInput = $("redeSyncPolMaxTotalInput");
  if (totalInput) totalInput.value = syncPolBytesToMbText(p.max_total_bytes);
  const orderInput = $("redeSyncPolOrderInput");
  if (orderInput) orderInput.value = SYNC_POL_ORDERS.includes(p.order)
    ? p.order : "smallest_first";
}
function renderSyncPolicyForm(st) {
  const box = $("redeSyncPolBox");
  if (!box) return;
  /* An older local app sends no sync_policy: no form it cannot save. */
  box.hidden = !("sync_policy" in st);
  if (box.hidden) return;
  if (!netSyncPolDirty) fillSyncPolicyForm(st.sync_policy);
}
function buildSyncPolicyFromForm() {
  const work = syncPolMbFieldToBytes(
    ($("redeSyncPolMaxWorkInput") || {}).value);
  const total = syncPolMbFieldToBytes(
    ($("redeSyncPolMaxTotalInput") || {}).value);
  if (!work.ok || !total.ok) return null;
  const orderEl = $("redeSyncPolOrderInput");
  const order = orderEl && SYNC_POL_ORDERS.includes(orderEl.value)
    ? orderEl.value : "smallest_first";
  return {
    languages: syncPolLanguagesFromText(
      ($("redeSyncPolLangInput") || {}).value),
    max_work_bytes: work.value,
    max_total_bytes: total.value,
    order,
  };
}
function saveSyncPolicy() {
  const policy = buildSyncPolicyFromForm();
  if (!policy) {
    /* A bad size is refused here, beside the form: nothing is sent. */
    netFormMsg("syncpol", "redeSyncPolErrInvalid");
    return Promise.resolve(false);
  }
  const btn = $("redeSyncPolBtn");
  if (btn) btn.disabled = true;
  return netApi("/api/rede/politica-sync", { politica: policy })
    .then((data) => {
      netSyncPolDirty = false;
      /* What the backend truly kept, normalized -- never the raw
         typing dressed as the result. */
      if (data && data.sync_policy) fillSyncPolicyForm(data.sync_policy);
      netFormMsg("syncpol", "redeSyncPolDone");
      if (typeof netRefresh === "function") return netRefresh()
        .then(() => true);
      return true;
    })
    .catch((e) => { netFormError("syncpol", e); return false; })
    .then((done) => { if (btn) btn.disabled = false; return done; });
}
const netFormState = {};
/* What the backend truly did about splitting, said in the person's
   language beside the success word. whole_by_choice is silence (the
   person unticked it, or never saw the box); an unknown reason is
   silence too, never a guess. Kept as raw state so a language
   switch rewords it. */
function splitReasonText(split) {
  if (!split || !split.requested) return "";
  const d = STR[lang];
  const n = Math.floor(Number(split.parts));
  if (split.reason === "split" && n >= 2 && n <= 10000) {
    /* transcript_parts is the backend's own count of parts born
       carrying words; only a sane integer is ever said aloud. */
    const t = split.transcript_parts;
    return d.redeSplitDone(n) + (Number.isInteger(t) && t >= 1 && t <= n
      ? " " + d.redeSplitTranscriptDone(t) : "");
  }
  if (split.reason === "unsupported_format") return d.redeSplitUnsupported;
  if (split.reason === "unsafe") return d.redeSplitUnsafe;
  if (split.reason === "too_short" || split.reason === "too_small") return d.redeSplitTooShort;
  if (split.reason === "transcript_attached") return d.redeAddSplitTranscript;
  return "";
}
function netMsgText(msg) {
  if (!msg) return "";
  if (msg.text != null) return msg.text;
  const value = STR[lang][msg.key];
  /* Args stay raw in state, so a language switch rewords a
     generated curator name too; curatorName only touches the
     exact shapes our own backend generates. */
  const base = typeof value === "function"
    ? value(...(msg.args || []).map(
        (a) => typeof a === "string" ? curatorName(a) : a))
    : (value || "");
  const extra = splitReasonText(msg.split);
  return extra ? base + " " + extra : base;
}
function renderNetFormMsgs() {
  Object.keys(NET_FORM_MSGS).forEach((form) => {
    const el = $(NET_FORM_MSGS[form]);
    if (el) el.textContent = netMsgText(netFormState[form]);
  });
  renderBundleListen();
}
/* "Listen now", beside the import that just landed: the success
   word used to send the person hunting the list above for a work
   the app had just verified. The button is the person's own tap,
   so it plays even over other music -- that is what tapping it
   means -- and it is offered only while the status still holds
   the work here and playable. A work removed or blocked since
   takes the button away and says so, never a tap into nothing;
   a duplicate already here is offered the same, since hearing it
   was the point either way. */
let netBundleImported = null; /* {work_id, seen} */
function renderBundleListen() {
  const btn = $("redeBundleListen");
  if (!btn) return;
  btn.textContent = STR[lang].redeBundleListen;
  const got = netBundleImported;
  const work = got && netStatus ? netWorkById(got.work_id) : null;
  if (work) got.seen = true;
  if (got && got.seen && !work) {
    netBundleImported = null;
    btn.hidden = true;
    netFormMsg("bundle", "redeBundleGone");
    return;
  }
  btn.hidden = !(work && (work.local
    || (playableOf(work) || []).length));
}
/* A card answers beside its own buttons too. Card and curator
   actions (download, listen, pin, remove, block, follow) used to
   send every refusal to the panel at the top of the section and
   confirm no success at all, so a person screens below on a phone
   tapped "Baixar" and met silence -- and the 5-second poll, which
   rebuilds every card, overwrote even the top panel with any
   general sync error. Messages are state keyed by the work or
   curator they belong to, re-rendered with the card on every poll:
   nothing vanishes before it is read, a new action on the same
   card replaces the old word, and a language switch re-renders
   ours (and coded backend refusals) while other backend errors
   keep the backend's own words. When
   the action itself removes the card (your own work removed, a
   work unblocked), the word stays as a closeable notice where the
   cards were, never back at the top. */
const netCardState = {};
/* Remote listens already waiting, by work: a double tap sent two
   download requests and ran two poll loops, so playback started
   twice (reproduced). One wait per work, freed on every ending. */
const netListenWaiting = new Set();
/* Which tap owns each live wait (its playback generation): giving
   up, or asking again, retires the old poll loop for real instead
   of letting it land minutes later and speak for a dead wait. */
const netListenWaitTokens = {};
/* The ask itself, remembered on this device only. Closing the page
   mid-wait used to forget the person ever asked, and the arrival
   word lived only in memory, so a reload lost both (reproduced).
   One small row per waited work -- id, when, waiting or arrived,
   never a title the status cannot say fresher -- capped, every
   access guarded like the resume places: corrupt, hostile or full
   storage means no memory, never a broken page. A remembered wait
   can only ever become a notice: the gesture is gone, so nothing
   sounds without a new tap. */
const NET_WAITS_KEY = "vox:net-waits:v1";
const NET_WAITS_MAX = 20;
let netWaitsCache = null;
function loadNetWaits() {
  if (netWaitsCache) return netWaitsCache;
  netWaitsCache = {};
  const store = resumeStorage();
  let raw;
  try { raw = store && store.getItem(NET_WAITS_KEY); } catch (e) { return netWaitsCache; }
  if (!raw || raw.length > 16384) return netWaitsCache;
  let data;
  try { data = JSON.parse(raw); } catch (e) { return netWaitsCache; }
  if (!data || typeof data !== "object" || Array.isArray(data)) return netWaitsCache;
  Object.keys(data).forEach((id) => {
    const e = data[id];
    if (!/^[0-9a-f]{64}$/.test(id) || !e || typeof e !== "object") return;
    const at = Number(e.at);
    if (!isFinite(at) || at < 0 || at > Date.now() + 86400000) return;
    if (e.state !== "waiting" && e.state !== "arrived") return;
    netWaitsCache[id] = { at, state: e.state };
  });
  const ids = Object.keys(netWaitsCache)
    .sort((a, b) => netWaitsCache[b].at - netWaitsCache[a].at);
  ids.slice(NET_WAITS_MAX).forEach((id) => { delete netWaitsCache[id]; });
  return netWaitsCache;
}
function storeNetWaits() {
  const store = resumeStorage();
  if (!store) return;
  try { store.setItem(NET_WAITS_KEY, JSON.stringify(loadNetWaits())); }
  catch (e) { /* full or blocked: a convenience, not a gate */ }
}
function rememberNetWait(workId, state) {
  if (!/^[0-9a-f]{64}$/.test(String(workId))) return;
  const waits = loadNetWaits();
  waits[workId] = { at: Date.now(), state };
  const ids = Object.keys(waits).sort((a, b) => waits[b].at - waits[a].at);
  ids.slice(NET_WAITS_MAX).forEach((id) => { delete waits[id]; });
  storeNetWaits();
}
function forgetNetWait(workId) {
  const waits = loadNetWaits();
  if (waits[workId]) { delete waits[workId]; storeNetWaits(); }
}
/* Remembered asks against the backend's own truth, every render.
   A live wait belongs to its poll loop; the rest: arrived and
   still here keeps its notice standing (the card's own word, if
   one is up, speaks first and the notice waits in storage), a
   work gone, no longer playable, or whose download failed or was
   canceled takes the ask with it -- a removed work never
   resurrects a notice. */
function reconcileNetWaits(st) {
  if (!Array.isArray(st.works)) return; /* no truth, no verdict */
  const waits = loadNetWaits();
  let changed = false;
  Object.keys(waits).forEach((id) => {
    if (netListenWaiting.has(id)) return;
    const w = (st.works || []).find((x) => x.work_id === id);
    const dl = (st.downloads || {})[id];
    const asked = (st.download_intents || {})[id];
    const here = !!w && (w.local || (playableOf(w) || []).length > 0);
    if (!w || (waits[id].state === "arrived" && !here)
        /* An error under a still-wanted ask is only this try: the
           retry is already named on the card, and the arrival
           notice stays owed to whoever tapped Listen. */
        || (!here && dl && (dl.error || dl.cancelled)
            && !(asked && asked.state === "wanted"))) {
      delete waits[id];
      changed = true;
      const msg = netCardState["obra:" + id];
      if (msg && msg.key === "redeListenArrived") {
        delete netCardState["obra:" + id];
      }
      return;
    }
    if (here) {
      if (waits[id].state !== "arrived") {
        waits[id].state = "arrived";
        changed = true;
      }
      if (!netCardState["obra:" + id]) {
        netCardMsg("obra:" + id, "redeListenArrived", [w.title]);
      }
    }
  });
  if (changed) storeNetWaits();
}
/* Bundles being built, by work: one at a time per card, held across
   the poll like a remote listen, freed on every ending. */
const netBundleBusy = new Set();
/* Manifest details fetched this session, by work: the chapter
   titles a poll would be too heavy to carry. The declared badges
   ride the status itself once the manifest is here, so a reload
   keeps the answer and one tap (offline, from disk) the titles. */
const netDetailsCache = {};
const netDetailsBusy = new Set();
function netCardMsg(id, key, args) { netCardState[id] = { key, args }; }
function netCardError(id, err) {
  netCardState[id] = { ...netErrorState(err), error: true };
}
function netCardMsgHtml(id) {
  const msg = netCardState[id];
  if (!msg) return "";
  return '<p class="rede-card-msg' + (msg.error ? " is-error" : "")
    + '" role="' + (msg.error ? "alert" : "status") + '">'
    + esc(netMsgText(msg))
    /* The arrival notice stands until the person closes it -- so
       it carries the close, on its own card and not only when the
       card is gone. Other card words still yield to the next act. */
    + (msg.key === "redeListenArrived"
        ? '<button type="button" class="btn-dl" data-net-dismiss="'
          + esc(id) + '">' + esc(STR[lang].redeDismiss) + "</button>"
        : "")
    + "</p>";
}
/* Notices for messages whose card or row is gone this render. */
function renderNetNotices(shown) {
  const box = $("redeAvisos");
  if (!box) return;
  const orphans = Object.keys(netCardState)
    .filter((id) => !shown.has(id));
  box.innerHTML = orphans.map((id) =>
    '<p class="rede-notice' + (netCardState[id].error ? " is-error" : "")
    + '" role="' + (netCardState[id].error ? "alert" : "status") + '">'
    + "<span>" + esc(netMsgText(netCardState[id])) + "</span>"
    + '<button type="button" class="btn-dl" data-net-dismiss="'
    + esc(id) + '">' + esc(STR[lang].redeDismiss) + "</button></p>"
  ).join("");
}
function netFormMsg(form, key, args, split) {
  netFormState[form] = { key, args, split };
  renderNetFormMsgs();
}
/* Stable refusal codes the backend may send beside its Portuguese
   words. A known code becomes keyed state, so it speaks the
   person's language and a language switch rewords it like our own
   messages; an unknown code, or an older local app that sends
   none, keeps the backend's own words exactly as before. */
const NET_ERROR_KEYS = {
  shelf_name_not_text: "redeShelfErrNotText",
  shelf_name_too_long: "redeShelfErrTooLong",
  shelf_name_invisible: "redeShelfErrInvisible",
  shelf_name_generated: "redeShelfErrGenerated",
  shelf_name_disk: "redeShelfErrDisk",
  sync_policy_not_object: "redeSyncPolErrNotObject",
  sync_policy_language: "redeSyncPolErrLanguage",
  sync_policy_limit: "redeSyncPolErrLimit",
  sync_policy_order: "redeSyncPolErrOrder",
  sync_policy_disk: "redeSyncPolErrDisk",
  invalid_request: "redeErrInvalidRequest",
  bundle_invalid: "redeBundleErrInvalid",
  bundle_too_large: "redeBundleErrTooLarge",
  bundle_blocked: "redeBundleErrBlocked",
  bundle_no_space: "redeBundleErrNoSpace",
  bundle_not_audio: "redeBundleErrNotAudio",
  bundle_incomplete: "redeBundleErrIncomplete",
  bundle_unknown: "redeBundleErrUnknown",
  bundle_busy: "redeBundleErrBusy",
  bundle_disk: "redeBundleErrDisk",
  bundle_changed: "redeBundleErrChanged",
  bundle_needs_preview: "redeBundleErrNeedsPreview",
  details_off: "redeDetailsErrOff",
  details_unavailable: "redeDetailsErrUnavailable",
  details_refused: "redeDetailsErrRefused",
  details_blocked: "redeDetailsErrBlocked",
  details_busy: "redeDetailsErrBusy",
  download_no_space: "redeDownloadErrNoSpace",
  download_source_busy: "redeDownloadErrBusy",
  work_invalid: "redeErrWorkInvalid",
  curator_invalid: "redeErrCuratorInvalid",
  action_unknown: "redeErrActionUnknown",
  audio_empty: "redeErrAudioEmpty",
  audio_not_audio: "redeErrAudioNotAudio",
  audio_changed_reading: "redeErrAudioChangedReading",
  audio_changed_storing: "redeErrAudioChangedStoring",
  manifest_fields_invalid: "redeErrManifestFields",
  add_no_space: "redeErrAddNoSpace",
  missing_fields: "redeErrMissingFields",
  transcript_empty: "redeErrTranscriptEmpty",
  transcript_too_large: "redeErrTranscriptTooLarge",
  transcript_not_text: "redeErrTranscriptNotText",
  transcript_malformed: "redeErrTranscriptMalformed",
  transcript_no_cues: "redeErrTranscriptNoCues",
  upload_transcript_size_invalid: "redeErrUploadTranscriptSize",
  upload_transcript_too_large: "redeErrUploadTranscriptTooLarge",
  upload_transcript_no_audio: "redeErrUploadTranscriptNoAudio",
  upload_size_invalid: "redeErrUploadSize",
  upload_transcript_interrupted: "redeErrUploadTranscriptInterrupted",
  upload_no_space: "redeErrUploadNoSpace",
  upload_interrupted: "redeErrUploadInterrupted",
  network_off_sync: "redeErrNetworkOffSync",
  directory_not_json: "redeErrDirectoryNotJson",
  directory_invalid: "redeErrDirectoryInvalid",
  manifest_no_space: "redeErrManifestNoSpace",
  reserve_no_space: "redeErrReserveNoSpace",
  download_no_source_catalog: "redeDownloadErrNoSourceCatalog",
  download_no_source_partial: "redeDownloadErrNoSourcePartial",
  download_failed: "redeDownloadErrFailed",
  download_disk: "redeDownloadErrDisk",
  download_busy: "redeDownloadErrAlready",
  work_refused_here: "redeErrWorkRefusedHere",
  work_asked_here: "redeErrWorkAskedHere",
  work_unknown: "redeErrWorkUnknown",
  playable_no_space: "redeErrPlayableNoSpace",
  work_not_complete: "redeErrWorkNotComplete",
  work_size_mismatch: "redeErrWorkSizeMismatch",
  audio_size_mismatch: "redeErrAudioSizeMismatch",
  node_port_busy: "redeErrNodePortBusy",
  /* address_invalid and rendezvous_invalid are coded by the
     backend but deliberately NOT registered here (cycle 79):
     their sentences name example addresses, and the shell's
     zero-external gate pins every absolute URL the shell may
     contain. Unregistered, the card keeps the backend's own
     Portuguese words -- the examples stay whole and exact. */
};
/* A download's ending, in the person's language when the backend
   coded it (the sizes ride as numbers, so a language switch
   rewords them too); an uncoded or unknown ending keeps the
   backend's own Portuguese words exactly as before. */
function netDownloadErrorText(dl) {
  const key = dl && Object.prototype.hasOwnProperty
    .call(NET_ERROR_KEYS, dl.error_code)
    ? NET_ERROR_KEYS[dl.error_code] : null;
  if (key) return netMsgText({ key,
    args: Array.isArray(dl.error_params)
      ? dl.error_params.filter((a) => typeof a === "number") : [] });
  return String((dl && dl.error) || "");
}
function netErrorState(err) {
  const key = err && Object.prototype.hasOwnProperty
    .call(NET_ERROR_KEYS, err.codigo) ? NET_ERROR_KEYS[err.codigo] : null;
  if (key) return { key, args: Array.isArray(err.parametros)
    ? err.parametros.filter((a) => typeof a === "number") : [] };
  return { text: String((err && err.message) || err || "") };
}
function netFormError(form, err) {
  netFormState[form] = netErrorState(err);
  renderNetFormMsgs();
}
function netApi(path, payload) {
  return fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VOX": "1" },
    body: JSON.stringify(payload || {}),
  }).then((r) => r.json().then((data) => {
    if (!r.ok) {
      const err = new Error(data.erro || r.status);
      err.codigo = data.codigo; err.parametros = data.parametros;
      throw err;
    }
    return data;
  }));
}
let netRefreshFlight = null;
let netRefreshAgain = false;
let netStaleMsg = false;
/* Generous, not impatient: a full shelf's status measured ~0.2-0.9 s
   on a loaded VM, and a cheap device deserves room. The point is
   only that a status that never answers cannot freeze this tab's
   poll forever -- one hung fetch held the flight, and every later
   poll, visibility return and "refresh after my action" queued
   behind it for the life of the tab. */
const NET_STATUS_DEADLINE_MS = 15000;
function netRefresh() {
  if (!NET_LOCAL) return Promise.resolve();
  /* One status at a time: on a slow local server the 5-second poll
     stacked requests, and an older answer landing last repainted
     stale works over fresh ones. A call during a flight queues
     exactly one rerun, and its promise resolves after that rerun,
     so "refresh after my action" still means fresh. */
  if (netRefreshFlight) { netRefreshAgain = true; return netRefreshFlight; }
  let controller = null, deadline = null;
  if (typeof AbortController !== "undefined") {
    controller = new AbortController();
    deadline = setTimeout(() => controller.abort(),
                          NET_STATUS_DEADLINE_MS);
  }
  netRefreshFlight = fetch("/api/rede/status",
      controller ? { signal: controller.signal } : undefined)
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((data) => {
      const first = !netStatus;
      netStatus = data;
      netSettled = true;
      if (netStaleMsg) {
        netStaleMsg = false;
        /* Only our own transient line leaves; a sync or form word
           written since is not ours to erase. */
        const el = $("redeMsg");
        if (el && (el.textContent === STR.pt.redeStale
                   || el.textContent === STR.en.redeStale)) netMsg("");
      }
      if (netPlay) {
        /* A transcript can arrive on this sync while the work plays;
           the control appears by itself, the reading is untouched. */
        const fresh = (data.works || [])
          .find((w) => w.work_id === netPlay.work_id);
        if (fresh) {
          netPlay.trust = fresh.trust;
          netPlay.transcript_chapters = fresh.transcript_chapters;
          netPlay.playable_chapters = fresh.playable_chapters;
          netPlay.chapter_formats = fresh.chapter_formats;
          netPlay.split_parts = !!fresh.split_parts;
          /* A chapter waited on may just have landed: the player
             line turns from waiting to arrived by itself, without
             sound starting unasked. */
          if (chapterWaiting !== null) renderPlayerError();
        }
      }
      syncTranscript(false);
      syncChapterList(); /* a chapter may just have landed */
      $("rede").hidden = false;
      if ($("heroRede")) $("heroRede").hidden = false;
      renderNetwork();
      renderContinue(); /* network rows gain fresh titles, or drop */
      if (first) restorePlace();
      scrollToNetworkAnchor();
    })
    .catch(() => {
      netSettled = true;
      restorePlace();
      if (netStatus) {
        /* This tab already saw the network work: one unanswered
           poll is a hiccup, not an incomplete install. Keep the
           last screen, name its age, and let the poll retry. */
        netStaleMsg = true;
        netMsg(STR[lang].redeStale);
        return;
      }
      /* Local player without the network API (old or incomplete
         install): say so visibly, in Portuguese by default --
         never hide the section in silence. The public site never
         reaches here (NET_LOCAL is loopback-only). The poll keeps
         retrying, so a fixed install recovers by itself. */
      $("rede").hidden = false;
      if ($("heroRede")) $("heroRede").hidden = false;
      $("redeToggle").disabled = true;
      $("redeSync").hidden = true;
      $("redeStatus").textContent = STR[lang].redeUnavailable;
      scrollToNetworkAnchor();
    })
    .then(() => {
      if (deadline !== null) clearTimeout(deadline);
      netRefreshFlight = null;
      if (netRefreshAgain) { netRefreshAgain = false; return netRefresh(); }
    });
  return netRefreshFlight;
}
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
/* Same accent-free, every-word search as the shelf, over what the
   status actually sends: title, author, curator, language, license --
   and the curator's whole key, so the 8-character code printed on
   the card (or the full key, any case) finds the work too. */
function matchesNetQuery(w, raw) {
  /* The curator as signed and as shown, so the words on the card
     find the work in either language. Explicit words let the
     shelf search count network matches without touching the
     network query itself. */
  return netQueryMatches([w.title, w.author, w.curator_name,
                    curatorName(w.curator_name), w.curator,
                    w.language, w.license].join(" "), raw);
}
function netQueryMatches(text, raw) {
  const q = fold((raw === undefined ? netQuery : raw).trim());
  if (!q) return true;
  const hay = fold(text);
  return q.split(/\s+/).every((word) => hay.includes(word));
}
/* The disk, in sight where the person decides: the cap's own
   numbers from the local app (blocks plus the playable copy, room
   held in flight named apart), never a guess from card badges,
   which show the audio alone. An older app sends no such field,
   and anything that is not honest numbers says nothing at all. */
function diskLine(st) {
  const disk = st && st.shelf_disk;
  if (!disk || typeof disk !== "object") return "";
  const honest = (n) => typeof n === "number" && isFinite(n) && n >= 0;
  if (!honest(disk.used_bytes) || !honest(disk.limit_bytes)
      || !disk.limit_bytes) return "";
  const held = honest(disk.reserved_bytes) && disk.reserved_bytes
    ? fmtBytes(disk.reserved_bytes) : "";
  return STR[lang].redeDisk(fmtBytes(disk.used_bytes),
                            fmtBytes(disk.limit_bytes), held);
}
/* The round, in sight and honest. A stamp only proves a round
   ended: with nobody answering it used to read as success, at a
   bare HH:MM that made yesterday look like today, and before the
   first stamp the line claimed "syncing" even when the round had
   already failed. An older app sends neither field and keeps the
   old words, plus the date. New works are only ever said when
   there were some, so a zero-answer round cannot borrow them. */
function syncWhen(seconds) {
  const d = STR[lang];
  const at = new Date(seconds * 1000), now = new Date();
  const locale = lang === "pt" ? "pt-BR" : "en";
  const time = at.toLocaleTimeString(
    locale, { hour: "2-digit", minute: "2-digit" });
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const days = Math.round((day(now) - day(at)) / 86400000);
  if (days === 0) return d.redeAt(time);
  if (days === 1) return d.redeYesterdayAt(time);
  return d.redeOnDateAt(at.toLocaleDateString(locale), time);
}
function syncLine(st) {
  const d = STR[lang];
  let words;
  if (typeof st.last_sync_at === "number" && st.last_sync_at > 0) {
    const when = syncWhen(st.last_sync_at);
    words = st.last_sync_peers === 0 ? d.redeSyncNone(when)
                                     : d.redeSyncLast(when);
  } else if ("syncing" in st) {
    words = d.redeSyncNever;
  } else {
    words = lang === "pt" ? " · sincronizando…" : " · syncing…";
  }
  return words + (st.syncing === true ? d.redeSyncingNote : "");
}
/* A wrong device clock, named only when the local app earned the
   verdict (several signed identities, more than one channel, one
   agreeing moment). An older app sends no field and says nothing;
   anything mangled says nothing either. */
function clockLine(st) {
  const c = st && st.clock_diagnosis;
  if (!c || typeof c !== "object") return "";
  if (c.direction === "behind") return STR[lang].redeClockBehind;
  if (c.direction === "ahead") return STR[lang].redeClockAhead;
  return "";
}
/* Asks whose work is in no list this status carries (a catalog
   was replaced, its curator was blocked, an old ask kept no name):
   identity and reason only, in the queue's own order, the state
   still coming from download_intents. An older app sends no field
   and the screen stays today's; anything mangled says nothing, and
   an id the works list does carry is never drawn twice. */
function waitingAsksOf(st) {
  if (!Array.isArray(st.waiting_asks)) return [];
  const listed = new Set((st.works || []).map((w) => w && w.work_id));
  return st.waiting_asks.filter((a) => a && typeof a === "object"
    && typeof a.work_id === "string" && a.work_id
    && !listed.has(a.work_id)
    && (a.why_hidden === "curator_blocked"
        || a.why_hidden === "not_in_catalogs"
        || a.why_hidden === "unknown"));
}
/* Download pace, measured here and never stored: each render notes
   {when, blocks done} per work still downloading, in memory only,
   and the estimate below exists only while those notes earn it --
   a real earlier sample, at least ten seconds of measured interval,
   progress within the last twenty seconds, and a remaining time
   between 45 seconds and six hours. Anything else says nothing:
   an invented or stale estimate is worse than none. */
const dlRateSamples = new Map();
function noteDownloadSamples(downloads, now) {
  const t = typeof now === "number" ? now : Date.now();
  const live = downloads || {};
  dlRateSamples.forEach((list, id) => {
    const dl = live[id];
    if (!dl || dl.finished || dl.error || dl.cancelled) {
      dlRateSamples.delete(id);
    }
  });
  Object.keys(live).forEach((id) => {
    const dl = live[id] || {};
    if (dl.finished || dl.error || dl.cancelled) return;
    if (!Number.isFinite(dl.done)) return;
    let list = dlRateSamples.get(id);
    if (!list) { list = []; dlRateSamples.set(id, list); }
    const last = list[list.length - 1];
    if (!last || last.done !== dl.done || t - last.t >= 4000) {
      list.push({ t: t, done: dl.done });
    }
    while (list.length && (list.length > 12 || t - list[0].t > 120000)) {
      list.shift();
    }
    if (!list.length) dlRateSamples.delete(id);
  });
  while (dlRateSamples.size > 64) {
    dlRateSamples.delete(dlRateSamples.keys().next().value);
  }
}
function downloadEtaSeconds(workId, dl, now) {
  if (!dl || dl.finished || dl.error || dl.cancelled || dl.cancelling
      || dl.source_waiting) return null;
  if (!(dl.total > 0) || !(dl.done > 0) || dl.done >= dl.total) {
    return null;
  }
  const list = dlRateSamples.get(workId);
  if (!list || list.length < 2) return null;
  const t = typeof now === "number" ? now : Date.now();
  let end = null;
  for (let i = list.length - 1; i > 0 && !end; i--) {
    if (list[i].done > list[i - 1].done) end = list[i];
  }
  if (!end || t - end.t > 20000) return null;
  let base = null;
  for (let i = 0; i < list.length && list[i].t < end.t; i++) {
    if (list[i].done < end.done) { base = list[i]; break; }
  }
  if (!base) return null;
  const span = (end.t - base.t) / 1000;
  if (span < 10) return null;
  const eta = (dl.total - dl.done) / ((end.done - base.done) / span);
  return eta >= 45 && eta <= 21600 ? eta : null;
}
function downloadEtaSuffix(workId, dl, d, now) {
  const eta = downloadEtaSeconds(workId, dl, now);
  return eta === null ? "" : d.redeEta(fmtLong(eta));
}
function renderNetwork() {
  const box = $("rede");
  if (!box || !netStatus) return;
  const d = STR[lang];
  const st = netStatus;
  noteDownloadSamples(st.downloads);
  const toggle = $("redeToggle");
  toggle.disabled = false;
  toggle.textContent = st.enabled ? d.redeDisconnect : d.redeConnect;
  toggle.setAttribute("aria-pressed", String(!!st.enabled));
  const statePill = $("redeState");
  if (statePill) {
    statePill.setAttribute("data-state", st.enabled ? "on" : "off");
    setText($("redeStateText"), st.enabled ? d.redeStateOn : d.redeStateOff);
  }
  const syncBtn = $("redeSync");
  syncBtn.hidden = !st.enabled;
  /* Written every render, like the toggle: the data-i18n pass on a
     language switch would otherwise resurrect "Sync now" mid-round.
     An older app knows no round, so its button is never disabled. */
  syncBtn.disabled = st.syncing === true;
  syncBtn.textContent = st.syncing === true ? d.redeSyncing
                                             : d.redeSyncNow;
  const last = syncLine(st);
  setText($("redeStatus"), !st.enabled ? d.redeOff
    : d.redeOn(st.peers_online, last, st.new_works_last_sync)
      + clockLine(st)
      + (st.seeding ? " " + d.redeSeeding : ""));
  /* Addresses are for copying, not for hearing every poll: their own
     quiet line, outside the live region (cycle 52). */
  setText($("redeAddresses"), st.enabled && st.my_addresses
    && st.my_addresses.length ? st.my_addresses.join(" · ") : "");
  setText($("redeDisk"), diskLine(st));
  if (st.last_error) netMsg(st.last_error);
  renderShelfNameForm(st);
  /* Guarded: older extracted-function harnesses run renderNetwork
     without the cycle-74 form renderer and must not crash. */
  if (typeof renderSyncPolicyForm === "function") {
    renderSyncPolicyForm(st);
  }
  /* An older local app has no bundle door: no form it cannot serve.
     The public site never reaches here at all (loopback only). */
  const bundleBox = $("redeBundleBox");
  if (bundleBox) bundleBox.hidden = !st.bundles;
  renderBundleListen(); /* a poll may have taken the work away */
  st.sharedCuratorKeys = sharedCuratorKeys(st.curators);
  reconcileNetWaits(st); /* before the key: a landed wait repaints */
  /* What may repaint the list, and what may not. The peer count
     itself is header words, already written above: 3 peers
     becoming 4 used to rebuild every card (measured seconds at
     2,000 synthetic works, CPU 4x), so only the fact that someone
     is there -- which chooses the empty-state words -- is in the
     key. A download's moving block count is one line of one card,
     updated in place below; its shape (running, cancelling,
     cancelled, failed, total, and whether this app can cancel at
     all) still repaints, because buttons change with it. */
  const downloads = st.downloads || {};
  /* A remembered ask changes only on a real transition (its place
     in line, its next try, why it waits), never with the moving
     block count, so only the fields the card shows ride the key:
     asked_at, attempts and the last error code would repaint for
     words nobody sees. An older app sends no field at all. */
  const intents = st.download_intents || {};
  const key = JSON.stringify([lang, st.enabled, st.works, st.curators,
    st.shelf_name,
    st.blocked_works,
    Object.keys(downloads).sort().map((id) => {
      const dl = downloads[id] || {};
      return [id, dl.total, dl.error, !!dl.finished, !!dl.cancelling,
              !!dl.cancelled, "cancelled" in dl, !!dl.source_waiting,
              !!dl.deferred];
    }),
    Object.keys(intents).sort().map((id) => {
      const it = intents[id] || {};
      return [id, it.state, it.waiting_reason, it.queue_position,
              it.next_try_at, !!it.active,
              it.last_error_code === "invalid"
                || it.last_error_code === "blocked"
                ? it.last_error_code : null];
    }),
    /* A waiting ask repaints on what its card shows (id, reason,
       resolved name and where that name came from); its state is
       already in the key through the intents above. */
    waitingAsksOf(st).map((a) => [a.work_id, a.why_hidden, a.title,
      a.author, a.name_from, a.saved_kind, a.curator]),
    netCardState, netQuery, netCardCaps, netSortRecent,
    new Date().toDateString(), tracks.length,
    st.bundles, st.bundle_max_bytes, st.work_details,
    Number(st.peers_online) > 0,
    [...netListenWaiting],
    [...netBundleBusy], [...netDetailsBusy],
    Object.keys(netDetailsCache)]);
  if (key === netRenderKey) {
    if (typeof box.querySelectorAll === "function") {
      box.querySelectorAll("[data-net-progress]").forEach((el) => {
        const dl = downloads[el.getAttribute("data-net-progress")];
        if (!dl) return;
        setText(el, dl.cancelled
          ? d.redeDownloadCancelled(dl.done, dl.total)
          : dl.cancelling ? d.redeCancelling
          : dl.source_waiting ? d.redeSourceWaiting(dl.done, dl.total)
          : d.redeDownloading(dl.done, dl.total)
            + downloadEtaSuffix(el.getAttribute("data-net-progress"),
                                dl, d));
      });
    }
    return;
  }
  netRenderKey = key;
  const savedFocus = captureFocus(box);

  const groups = [
    ["own", d.redeOwn, ""],
    ["bundle", d.redeBundleGroup, ""],
    ["followed", d.redeFollowed, ""],
    /* The person's own asks before discovery: a waiting ask is
       theirs, not something the network is offering. */
    ["waiting", d.redeWaiting, ""],
    ["new", d.redeNew, d.redeNewNote],
  ];
  const obras = $("redeObras");
  obras.innerHTML = "";
  const searching = !!netQuery.trim();
  /* The search sees three lists, so the three are filtered before
     any of them speaks: a search that found only a curator used to
     announce "no network work by that name" over the row it had
     found, the count never mentioned curators or blocked works,
     and with zero works the box stayed hidden even when rows were
     there to search. A query left behind when everything vanished
     keeps the field too -- it is the only way to clear it. */
  const curators = (st.curators || []).filter((c) => c.trust !== "own");
  const blockedAll = st.blocked_works || [];
  const shownCurators = curators.filter((c) => netQueryMatches(
    [c.name, curatorName(c.name), c.public_key].join(" ")));
  const blockedWorks = blockedAll.filter((w) =>
    netQueryMatches([w.title, w.author, w.work_id].join(" ")));
  /* Waiting asks are searched and counted too, or the search would
     say "nothing by that name" over an ask standing on screen. */
  const waitingAll = waitingAsksOf(st);
  const waitingAsks = waitingAll.filter((a) =>
    netQueryMatches([a.title, a.author, a.work_id].join(" ")));
  const searchBox = $("redeSearchBox");
  if (searchBox) searchBox.hidden = !((st.works || []).length
    || curators.length || blockedAll.length || waitingAll.length
    || searching);
  const sortRow = $("redeSortRow");
  if (sortRow) {
    sortRow.hidden = !(st.works || []).some((w) => firstSeenWhen(w));
  }
  renderNetSort();
  let shown = 0;
  let anyWork = false;
  const drawn = [];
  groups.forEach(([trust, heading, note]) => {
    if (trust === "waiting") {
      if (!waitingAsks.length) return;
      anyWork = true;
      const section = document.createElement("section");
      section.className = "category";
      section.innerHTML = '<div class="category-head"><h3>' + esc(heading)
        + '</h3><p class="category-meta">'
        + esc(d.redeWaitingWord(waitingAsks.length)) + "</p></div>";
      const list = document.createElement("div");
      list.className = "shelf";
      /* Queue order, as the backend sent it, in the same page of 60
         with the true total as every other group. */
      const page = waitingAsks.slice(0, netCardCaps.waiting || 60);
      page.forEach((a) => { drawn.push(a);
        list.appendChild(waitingAskCard(a, d)); });
      section.appendChild(list);
      if (waitingAsks.length > page.length) {
        const more = document.createElement("button");
        more.type = "button";
        more.className = "btn-dl rede-more";
        more.setAttribute("data-net-more", "waiting");
        more.textContent = d.redeShowMoreWaiting(page.length,
                                                 waitingAsks.length);
        section.appendChild(more);
      }
      obras.appendChild(section);
      return;
    }
    const matched = (st.works || []).filter(
      (w) => w.trust === trust && matchesNetQuery(w));
    /* Ordered before the page of 60 is cut, or yesterday's arrival
       would stay on page three in the order meant to surface it. */
    const works = netSortRecent ? recentFirst(matched) : matched;
    if (!works.length) return;
    anyWork = true;
    shown += works.length;
    const section = document.createElement("section");
    section.className = "category";
    section.innerHTML = '<div class="category-head"><h3>' + esc(heading)
      + '</h3><p class="category-meta">' + esc(d.redeWorksWord(works.length))
      + "</p></div>" + (note ? '<p class="category-note">' + esc(note) + "</p>" : "");
    const list = document.createElement("div");
    list.className = "shelf";
    /* A page of cards, never the whole catalog at once (see
       netCardCaps). The heading and the search count still say
       the true total, and the button says how much of it is on
       screen, so nothing looks smaller than it is. */
    const page = works.slice(0, netCardCaps[trust] || 60);
    page.forEach((w) => { drawn.push(w); list.appendChild(netWorkCard(w, d)); });
    section.appendChild(list);
    if (works.length > page.length) {
      const more = document.createElement("button");
      more.type = "button";
      more.className = "btn-dl rede-more";
      more.setAttribute("data-net-more", trust);
      more.textContent = d.redeShowMore(page.length, works.length);
      section.appendChild(more);
    }
    obras.appendChild(section);
  });
  /* Nothing-found words only when nothing was found, in any list;
     a curator or blocked hit stands below with no denial over it,
     and the count under the field says what each list there is
     gave, zeros included. */
  if (!anyWork && !(searching
        && (shownCurators.length || blockedWorks.length))) {
    const shelfHits = searching
      ? tracks.filter((t) => matchesQuery(t, netQuery)).length : 0;
    obras.innerHTML = '<div class="empty-state"><p class="empty-mark" aria-hidden="true">♪</p><p>'
      + esc(searching ? d.redeSearchNone
            : !st.enabled ? d.redeEmpty
            : !(Number(st.peers_online) > 0) ? d.redeEmptyNoPeers
            : d.redeEmptyNoWorks) + "</p>"
      + (shelfHits
          ? '<p class="empty-action"><button type="button" class="btn-dl" data-search-bridge="prateleira">'
            + esc(d.searchBridgeShelf(shelfHits)) + "</button></p>" : "")
      + "</div>";
    if (shelfHits) {
      obras.querySelectorAll("[data-search-bridge]").forEach((b) =>
        b.addEventListener("click", goToShelfSearch));
    }
  }
  const searchStatus = $("redeSearchStatus");
  if (searchStatus) {
    const parts = [];
    if ((st.works || []).length) parts.push(d.redeWorksWord(shown));
    if (waitingAll.length) parts.push(d.redeWaitingWord(waitingAsks.length));
    if (curators.length) parts.push(d.redeCuratorsWord(shownCurators.length));
    if (blockedAll.length) parts.push(d.redeBlockedWord(blockedWorks.length));
    setText(searchStatus, searching && parts.length
      ? d.redeSearchFound(parts) : "");
  }

  const cur = $("redeCuradores");
  const trustWord = (c) => c.trust === "followed" ? d.redeTrustFollowed
    : c.trust === "blocked" ? d.redeTrustBlocked : d.redeTrustNew;
  const curatorButtons = (c) => {
    if (c.trust === "blocked") {
      return '<button type="button" class="btn-dl" data-curator="'
        + esc(c.public_key) + '" data-acao="desbloquear"'
        + named(d.redeUnblock, curatorName(c.name)) + '>'
        + esc(d.redeUnblock) + "</button>";
    }
    /* A followed curator gets "unfollow", named as what it does --
       the old button said "unblock" for someone never blocked. */
    return '<button type="button" class="btn-dl" data-curator="'
      + esc(c.public_key) + '" data-acao="'
      + (c.trust === "followed" ? "desbloquear" : "seguir") + '"'
      + named(c.trust === "followed" ? d.redeUnfollow : d.redeFollow,
              curatorName(c.name)) + '>'
      + esc(c.trust === "followed" ? d.redeUnfollow : d.redeFollow)
      + '</button> <button type="button" class="btn-dl" data-curator="'
      + esc(c.public_key) + '" data-acao="bloquear"'
      + named(d.redeBlock, curatorName(c.name)) + '>'
      + esc(d.redeBlock) + "</button>";
  };
  /* Rows have the cards' ceiling, for the cards' reason. Measured
     in real Chromium at 360px, CPU 4x, synthetic (no live network
     yet, 20 new curators a round and no total cap in the backend):
     2,000 curators took 2.2s and a 293,000px page on every repaint,
     4.0s at maximum names, 2.4s a search; 2,000 blocked works
     1.2s. Pages of 60, true totals in the headings, and the search
     -- which never looked at these lists at all -- now sees every
     curator (name as signed and as shown, whole key) and blocked
     work, so the last of 2,000 is one search away. */
  const curatorPage = shownCurators.slice(0, netCardCaps.curadores || 60);
  const blockedPage = blockedWorks.slice(0, netCardCaps.bloqueadas || 60);
  const moreRows = (cap, page, total, words) => total > page.length
    ? '<button type="button" class="btn-dl rede-more" data-net-more="'
      + cap + '">' + esc(words(page.length, total)) + "</button>" : "";
  cur.innerHTML =
    (shownCurators.length
      ? '<div class="category-head"><h3>' + esc(d.redeCurators)
        + '</h3><p class="category-meta">'
        + esc(d.redeCuratorsWord(shownCurators.length)) + "</p></div>"
        + '<ul class="curator-list">' + curatorPage.map((c) =>
            '<li class="curator-row"><span class="curator-who"><strong>' + esc(curatorName(c.name)) + "</strong> · "
            + esc(d.redeCuratorKey(String(c.public_key).slice(0, 8))) + " · "
            + esc(d.redeWorksWord(c.works)) + " · " + esc(trustWord(c))
            + '</span><span class="curator-actions">' + curatorButtons(c)
            + "</span>" + netCardMsgHtml("curador:" + c.public_key)
            + "</li>").join("") + "</ul>"
        + moreRows("curadores", curatorPage, shownCurators.length,
                   d.redeShowMoreCurators)
      : "")
    + (blockedWorks.length
      ? '<div class="category-head"><h3>' + esc(d.redeBlockedWorks)
        + '</h3><p class="category-meta">'
        + esc(d.redeWorksWord(blockedWorks.length)) + "</p></div>"
        + '<p class="category-note">' + esc(d.redeBlockedNote) + "</p>"
        + '<ul class="curator-list">' + blockedPage.map((w) =>
            '<li class="curator-row"><span class="curator-who"><strong>'
            + esc(w.title) + "</strong>"
            + (w.author ? " · " + esc(w.author) : "")
            + '</span><span class="curator-actions">'
            + '<button type="button" class="btn-dl" data-net-unblock="'
            + esc(w.work_id) + '"' + named(d.redeUnblock, w.title) + '>'
            + esc(d.redeUnblock)
            + "</button></span>" + netCardMsgHtml("obra:" + w.work_id)
            + "</li>").join("") + "</ul>"
        + moreRows("bloqueadas", blockedPage, blockedWorks.length,
                   d.redeShowMoreBlocked)
      : "");
  /* A message whose card or row this render no longer shows (the
     action removed it, or a sync did) stays readable as a notice
     instead of vanishing with the card. */
  renderNetNotices(new Set([
    /* Drawn, not merely known: a message on a card past the page
       or filtered out by the search would otherwise be nowhere. */
    ...drawn.map((w) => "obra:" + w.work_id),
    ...blockedPage.map((w) => "obra:" + w.work_id),
    ...curatorPage.map((c) => "curador:" + c.public_key),
  ]));
  wireNetworkButtons();
  restoreFocus(box, savedFocus);
}
/* Playable chapters as ranges, never a wall of numbers: 179 of 180
   parts stood 785 characters tall on one card, read out number by
   number by a screen reader on every repaint. Consecutive runs
   collapse, at most six ranges are spelled, and the rest is a count
   -- nothing hidden, the player still lists every chapter. A single
   chapter, and holes like 1, 3, read exactly as before. */
function chapterRanges(list, d) {
  const runs = [];
  for (const n of list) {
    const last = runs[runs.length - 1];
    if (last && n === last[1] + 1) last[1] = n;
    else runs.push([n, n]);
  }
  const shown = runs.slice(0, 6).map(([a, b]) =>
    a === b ? String(a) : d.redeRange(a, b));
  const rest = runs.slice(6).reduce((sum, [a, b]) => sum + b - a + 1, 0);
  return shown.join(", ") + (rest ? ", " + d.redeRangesMore(rest) : "");
}
/* Blocks of an unfinished work already on this device, only when
   the local app sent sane numbers and the work is not whole: an
   older app sends no fields and its card keeps the old shape, and
   anything mangled says nothing. The backend sends null while a
   download runs, so this never fights the moving progress line. */
function partialHeldOf(w) {
  const x = w && w.chunks_held, y = w && w.chunks_total;
  return !w.local && Number.isInteger(x) && Number.isInteger(y)
      && x > 0 && y > x && y <= 10000000 ? [x, y] : null;
}
/* The ask the local app remembered for this work, only when sane:
   an older app sends no download_intents and its card keeps the
   old shape entire, and anything mangled says nothing. A work
   wholly here needs no ask spoken over it. */
function downloadIntentOf(w) {
  const it = !w.local && (netStatus.download_intents || {})[w.work_id];
  return it && (it.state === "wanted" || it.state === "paused")
    ? it : null;
}
/* When the next try falls, in the person's own clock: the hour
   alone today, the short date with it on another day, "shortly"
   when it is already due, and nothing at all for a time no honest
   backoff sends (the line then just says later). */
function intentTryWhen(it, d) {
  const at = it && it.next_try_at;
  if (typeof at !== "number" || !isFinite(at)) return null;
  const now = Date.now();
  const when = at * 1000;
  if (when > now + 7 * 24 * 3600 * 1000) return null;
  if (when <= now) return d.redeIntentSoon;
  const date = new Date(when);
  const pad = (n) => String(n).padStart(2, "0");
  const hour = pad(date.getHours()) + ":" + pad(date.getMinutes());
  const today = new Date(now);
  return date.getFullYear() === today.getFullYear()
      && date.getMonth() === today.getMonth()
      && date.getDate() === today.getDate()
    ? d.redeIntentAt(hour)
    : d.redeIntentOn(d.redeIntentDate(pad(date.getDate()),
                                      pad(date.getMonth() + 1)), hour);
}
/* One calm line for a remembered ask standing still, carrying the
   blocks already here instead of stacking the partial line under
   it (that line tells the person to continue, which a queue or a
   retry is already doing for them). */
function intentLineOf(it, partial, d) {
  const reason = it.state === "paused" ? "paused" : it.waiting_reason;
  const place = Number.isInteger(it.queue_position)
      && it.queue_position > 0 && it.queue_position <= 10000
    ? it.queue_position : null;
  const stopped = it.last_error_code === "invalid"
      || it.last_error_code === "blocked";
  const line = stopped && reason !== "paused" ? d.redeIntentStopped
    : reason === "queue" ? d.redeIntentQueue(place)
    : reason === "network_off" ? d.redeIntentNetworkOff
    : reason === "retry" ? d.redeIntentRetry(intentTryWhen(it, d))
    : reason === "no_space" ? d.redeIntentNoSpace
    : reason === "paused" ? d.redeIntentPaused
    : d.redeIntentWanted;
  return line + (partial ? d.redeIntentHeld(partial[0], partial[1]) : "");
}
/* A waiting ask with no work to stand on: the name the backend
   resolved (a saved catalog name says so; a fallback name is shown
   as it came, never invented here), why it is hidden in closed
   words, the ask's own state line, and only the doors that can
   really work -- no Listen, Details, bundle or pin, because there
   is no work here for them. The doors mirror netWorkCard's intent
   logic and reuse its data-net-* routes entire. A blocked curator
   gets no Continue (the download would be refused) and no state
   line inviting a retry the card cannot offer: the reason already
   says cancel, or unblock -- with that unblock, the curator row's
   own door, when the status lists that curator as blocked. */
function waitingAskCard(a, d) {
  const card = document.createElement("article");
  card.className = "card rede-card";
  const title = String(a.title || "") || a.work_id;
  const author = String(a.author || "");
  const blocked = a.why_hidden === "curator_blocked";
  const dl = (netStatus.downloads || {})[a.work_id];
  const downloading = !blocked && dl && !dl.finished && !dl.error;
  const canCancel = downloading && "cancelled" in dl && !dl.cancelling;
  const raw = (netStatus.download_intents || {})[a.work_id];
  const intent = raw && (raw.state === "wanted" || raw.state === "paused")
    ? raw : null;
  const intentStill = intent && !downloading ? intent : null;
  const curator = blocked && typeof a.curator === "string" && a.curator
    ? (netStatus.curators || []).find((c) => c.public_key === a.curator
                                             && c.trust === "blocked")
    : null;
  const cancel = '<button type="button" class="btn-dl" data-net-cancel="'
    + esc(a.work_id) + '"' + named(d.redeCancelDownload, title) + '>'
    + esc(d.redeCancelDownload) + "</button>";
  card.innerHTML =
    '<div class="card-top"><div class="cover" aria-hidden="true">'
    + esc(initials(author || title)) + '</div><div class="card-head"><h4 title="'
    + esc(title) + '">' + esc(title) + "</h4>"
    + (author ? '<p class="performer" title="' + esc(author) + '">'
        + esc(author) + "</p>" : "")
    + "</div></div>"
    + '<p class="meta" role="status">' + esc(blocked
        ? d.redeWaitingCuratorBlocked
        : a.why_hidden === "unknown" ? d.redeWaitingUnknown
        : d.redeWaitingNotInCatalogs) + "</p>"
    + (a.name_from === "saved" && a.saved_kind === "catalog"
        ? '<p class="meta">' + esc(d.redeWaitingSavedName) + "</p>" : "")
    + (downloading ? '<p class="meta" data-net-progress="'
        + esc(a.work_id) + '">'
        + esc(dl.cancelling ? d.redeCancelling
              : dl.source_waiting ? d.redeSourceWaiting(dl.done, dl.total)
              : d.redeDownloading(dl.done, dl.total)
                + downloadEtaSuffix(a.work_id, dl, d)) + "</p>" : "")
    + (!blocked && intentStill
        ? '<p class="meta" role="status">'
          + esc(intentLineOf(intentStill, null, d)) + "</p>" : "")
    + '<div class="card-actions">'
    + (blocked
        ? cancel
          + (curator ? '<button type="button" class="btn-dl" data-curator="'
              + esc(a.curator) + '" data-acao="desbloquear"'
              + named(d.redeWaitingUnblockCurator,
                      curatorName(curator.name || a.curator_name)) + '>'
              + esc(d.redeWaitingUnblockCurator) + "</button>" : "")
        : downloading && dl.cancelling ? ""
        : intent
        ? (intentStill && (intent.state === "paused"
              || intent.waiting_reason === "no_space"
              || intent.last_error_code === "invalid"
              || intent.last_error_code === "blocked")
            ? '<button type="button" class="btn-dl" data-net-download="'
              + esc(a.work_id) + '"' + named(d.redeContinueDownload, title)
              + '>' + esc(d.redeContinueDownload) + "</button>" : "")
          + (intent.state === "wanted"
            ? '<button type="button" class="btn-dl" data-net-pause="'
              + esc(a.work_id) + '"' + named(d.redePauseDownload, title)
              + '>' + esc(d.redePauseDownload) + "</button>" : "")
          + (!downloading || canCancel ? cancel : "")
        /* No sane intent beside the ask: cancelling, the door that
           forgets it, is the one thing still surely offered. */
        : cancel)
    + "</div>"
    + netCardMsgHtml("obra:" + a.work_id);
  return card;
}
function netWorkCard(w, d) {
  const card = document.createElement("article");
  card.className = "card rede-card";
  const dl = (netStatus.downloads || {})[w.work_id];
  const downloading = dl && !dl.finished && !dl.error;
  /* The cancelled field is the backend saying it knows how to
     cancel. An older local app never sends it, so its card keeps
     the old shape instead of a button that would only meet a 404. */
  const canCancel = downloading && "cancelled" in dl && !dl.cancelling;
  const playable = w.local ? [] : (playableOf(w) || []);
  const partial = downloading ? null : partialHeldOf(w);
  /* A remembered ask: while blocks move the progress line above
     is the whole story, so the ask only speaks standing still --
     and then it outranks the old error, cancel and deferral
     lines, which would frighten beside "I try again by myself". */
  const intent = downloadIntentOf(w);
  const intentStill = intent && !downloading ? intent : null;
  /* A bundle this app would refuse is said on the card, not sold
     as a button that only fails after the tap. Both numbers are
     the local app's own: the ceiling it sent in the status
     ("bundle_max_bytes") and the size its export checks -- the
     hash-proven manifest's, the catalog's word only until that
     exists. No ceiling sent (an older app), or a ceiling that is
     not a sane number, keeps the old card entire; a work at or
     under it keeps its button, and the export stays the judge of
     the last bytes (the bundle's own index and transcripts ride
     the same ceiling, which no card can know). */
  const saneBytes = (n) => typeof n === "number" && isFinite(n) && n > 0
    ? n : 0;
  const bundleSize = saneBytes(w.manifest_size_bytes)
    || saneBytes(w.total_size_bytes);
  const bundleCap = saneBytes(netStatus.bundle_max_bytes);
  const bundleTooLarge = !!w.local && !!netStatus.bundles
    && bundleCap > 0 && bundleSize > bundleCap;
  /* Only what the status sends and only when sane. The duration
     is measured by the backend from the audio held here (null
     for a work known only from a catalog, or not here whole),
     so an absent or absurd one simply shows no badge -- never a
     number invented from the size. Estimated wears its ≈. */
  /* Once the hash-proven manifest is here (a Details tap, a partial
     download, a bundle), its sizes outrank the catalog entry's word
     and its declaration may be shown as one. Session titles only
     when this app said it serves details, so an older app's card
     keeps its old shape entire. */
  const details = netStatus.work_details
    ? netDetailsCache[w.work_id] : null;
  const detailsBusy = !!netStatus.work_details
    && netDetailsBusy.has(w.work_id);
  const chapterCount = Math.floor(Number(
    w.manifest_chapter_count || w.chapter_count));
  /* One chapter is not chapters -- the same rule the shelf card,
     the player and the offline player already keep. Nearly every
     work added through the interface is one file, so "1 chapter"
     was a badge on almost every card saying nothing, crowding the
     row on a cheap phone. Chapters are news from two on. */
  const chaptersBadge = chapterCount >= 2 && chapterCount <= 10000
    ? '<span class="badge">' + esc((w.split_parts ? d.redePartsWord : d.redeChaptersWord)(chapterCount))
      + "</span>" : "";
  const duration = Number(w.duration_seconds);
  const declared = Number(w.declared_duration_seconds);
  /* One number, always the strongest that exists: measured from
     the audio here, else the work's own declaration (the backend
     already refused the physically impossible), marked and said
     declared, never both and never invented from the size. */
  const durationBadge = isFinite(duration) && duration > 0
      && duration < 1e8
    ? '<span class="badge" title="'
      + esc(w.duration_estimated ? d.redeDurationApprox
            : d.redeDuration) + '">'
      + (w.duration_estimated ? "≈ " : "") + fmt(duration)
      + "</span>"
    : isFinite(declared) && declared > 0 && declared < 1e8
      ? '<span class="badge" title="' + esc(d.redeDeclaredDuration)
        + '">≈ ' + fmt(declared) + "</span>" : "";
  const strongTranscript = Array.isArray(w.transcript_chapters)
    && w.transcript_chapters.length;
  const declaredWords = Math.floor(
    Number(w.declared_transcript_chapters));
  /* A stranger's words, escaped like every other: description,
     what the work declares, and the chapter titles one tap bought.
     The strong transcript seal replaces the declaration, as the
     measured length replaced the declared one. */
  const detailChapters = details && Array.isArray(details.chapters)
    ? details.chapters : [];
  const detailsHtml = (w.description || w.declared_duration_mismatch
        || (!strongTranscript && declaredWords > 0)
        || detailChapters.length)
    ? '<div class="rede-details">'
      + (w.description
          ? '<p class="notes" title="' + esc(w.description) + '">'
            + esc(w.description) + "</p>" : "")
      + (w.declared_duration_mismatch && !(duration > 0)
          ? '<p class="meta">' + esc(d.redeDeclaredMismatch) + "</p>"
          : "")
      + (!strongTranscript && declaredWords > 0 && chapterCount > 0
          ? '<p class="meta">' + esc(d.redeDeclaredTranscript(
              declaredWords, chapterCount, w.split_parts)) + "</p>"
          : "")
      + (detailChapters.length
          ? /* 200 chapter titles stood 23 phone screens tall on
               one card (measured). A long list folds behind its
               own count, one tap from whole; a short one stays
               in the open, exactly as before. */
            (detailChapters.length > 8
              ? '<details class="rede-chapters-fold" data-net-chapters="'
                + esc(w.work_id) + '"'
                /* Opened by the person, it stays open: a poll that
                   really repaints (a chapter landed) must not fold
                   away what they are reading. */
                + (details.chapters_open ? " open" : "") + "><summary>"
                + esc(d.redeChapterTitles(detailChapters.length,
                                          w.split_parts))
                + "</summary>" : "")
            + '<ol class="rede-detail-chapters">'
            + detailChapters.map((c) => "<li>" + esc(c.title)
                + (Number(c.declared_duration_seconds) > 0
                    ? " · ≈ " + fmt(Number(c.declared_duration_seconds))
                    : "")
                + " · " + fmtBytes(c.size_bytes)
                + (c.transcript_declared
                    ? " · " + esc(d.redeChapterTranscript) : "")
                + "</li>").join("") + "</ol>"
            + (detailChapters.length > 8 ? "</details>" : "")
            + (details.chapters_truncated
                ? '<p class="meta">' + esc(d.redeDetailsMore(Math.max(
                    1, chapterCount - detailChapters.length)))
                  + "</p>" : "")
            + (details.stored === false
                ? '<p class="meta">' + esc(d.redeDetailsSession)
                  + "</p>" : "")
          : "")
      + "</div>" : "";
  const transcriptBadge = Array.isArray(w.transcript_chapters)
      && w.transcript_chapters.length
    ? '<span class="badge">' + esc(d.redeWithTranscript) + "</span>" : "";
  const arrival = arrivedWords(w, d);
  card.innerHTML =
    '<div class="card-top"><div class="cover" aria-hidden="true">'
    + esc(initials(w.author)) + '</div><div class="card-head"><h4 title="'
    + esc(w.title) + '">' + esc(w.title) + "</h4>"
    + '<p class="performer" title="' + esc(w.author) + '">'
    + esc(w.author) + "</p></div></div>"
    + '<p class="badge-row"><span class="badge rede-badge">'
    + esc(w.local ? d.redeLocal : d.redeAvailable) + "</span>"
    + (arrival ? '<span class="badge">' + esc(arrival) + "</span>" : "")
    + '<span class="badge">'
    + fmtBytes(w.manifest_size_bytes || w.total_size_bytes) + "</span>"
    + '<span class="badge">' + esc(licenseWord(w.license)) + "</span>"
    + durationBadge + chaptersBadge + transcriptBadge + "</p>"
    /* Whose curation brought it, said as such -- a bare name under
       the badges read as a second author. Your own work needs no
       line at all: the badge already says it is here, and the name
       was your node's own generated key fragment. */
    + (w.curator_name && w.trust !== "own"
        ? '<p class="meta">' + esc(d.redeCuratedBy(curatorName(w.curator_name))
            /* The key always rides the card: words anyone may
               pick -- or disguise -- never stand alone where the
               person decides to listen. */
            + (w.curator
                ? " · " + d.redeCuratorKey(String(w.curator).slice(0, 8))
                : ""))
          + "</p>" : "")
    + (downloading ? '<p class="meta" data-net-progress="'
        + esc(w.work_id) + '">'
        + esc(dl.cancelling ? d.redeCancelling
              : dl.source_waiting ? d.redeSourceWaiting(dl.done, dl.total)
              : d.redeDownloading(dl.done, dl.total)
                + downloadEtaSuffix(w.work_id, dl, d)) + "</p>" : "")
    /* Stopped by choice is backend state, re-rendered with every
       poll like the progress line: it neither vanishes before it
       is read nor wears an error's clothes, and the Download
       button below is already back for whenever. */
    + (intentStill
        ? '<p class="meta" role="status">'
          + esc(intentLineOf(intentStill, partial, d)) + "</p>" : "")
    + (!intentStill && dl && dl.cancelled && !w.local
        ? '<p class="meta" role="status" data-net-progress="'
          + esc(w.work_id) + '">'
        + esc(d.redeDownloadCancelled(dl.done, dl.total)) + "</p>" : "")
    /* Deferred by the automatic wall is neither an error nor the
       person's cancel, and an older app never sends the field. */
    + (!intentStill && dl && dl.deferred && !w.local
        ? '<p class="meta" role="status">'
        + esc(d.redeDownloadDeferred(dl.done, dl.total)) + "</p>" : "")
    + (!intentStill && dl && dl.error ? '<p class="meta" role="alert">'
        + esc(netDownloadErrorText(dl)) + "</p>" : "")
    /* What a bad connection already brought, still here after
       closing the app -- unless a cancel or a deferral line above
       already counts the same blocks. An error keeps this line:
       it says what failed, this says what survived. */
    + (partial && !intentStill && !(dl && (dl.cancelled || dl.deferred))
        ? '<p class="meta" role="status">'
          + esc(d.redePartialHeld(partial[0], partial[1])) + "</p>"
        : "")
    + (playable.length ? '<p class="meta" role="status">'
        + esc((w.split_parts ? d.redePlayableNowParts : d.redePlayableNow)(chapterRanges(playable.map((i) => i + 1), d), playable.length,
                                chaptersOf(w) || playable.length,
                                !!downloading && !dl.cancelling))
        + "</p>" : "")
    + detailsHtml
    + '<div class="card-actions">'
    + '<button type="button" class="btn-play"'
    + (netListenWaiting.has(w.work_id) ? " disabled" : "")
    + ' data-net-listen="'
    + esc(w.work_id) + '"' + named(d.redeListen, w.title)
    + '><span>' + esc(d.redeListen) + "</span></button>"
    /* Giving up the wait is not canceling the download: the only
       door out of a wait used to be stopping the download itself
       (reproduced, total=0 and nobody holding the work). This one
       only says "do not start by yourself, do not warn me"; the
       download, the player and Cancel beside it are untouched. */
    + (netListenWaiting.has(w.work_id)
        ? '<button type="button" class="btn-dl" data-net-unwait="'
          + esc(w.work_id) + '"' + named(d.redeStopWaiting, w.title) + '>'
          + esc(d.redeStopWaiting) + "</button>"
        : "")
    /* While it downloads, Cancel takes Download's place beside the
       progress -- one real button, no extra width on a small phone,
       and no second Download tap to wonder about. While the cancel
       lands, neither is offered: the line above already answers. */
    + (w.local ? ""
        : downloading && dl.cancelling ? ""
        : intent
        ? /* A remembered ask gets its real doors, short words that
             wrap on a 360 px phone instead of squeezing: Pause
             while it moves or waits (never a cancel in disguise),
             Continue when the person paused it or space stopped
             it, and Cancel always -- cancelling is what forgets
             the ask. No Download beside a queue or a retry: the
             ask is already standing. */
          (intentStill && (intent.state === "paused"
              || intent.waiting_reason === "no_space"
              || intent.last_error_code === "invalid"
              || intent.last_error_code === "blocked")
            ? '<button type="button" class="btn-dl" data-net-download="'
              + esc(w.work_id) + '"' + named(d.redeContinueDownload, w.title)
              + '>' + esc(d.redeContinueDownload) + "</button>" : "")
          + (intent.state === "wanted"
            ? '<button type="button" class="btn-dl" data-net-pause="'
              + esc(w.work_id) + '"' + named(d.redePauseDownload, w.title)
              + '>' + esc(d.redePauseDownload) + "</button>" : "")
          + (!downloading || canCancel
            ? '<button type="button" class="btn-dl" data-net-cancel="'
              + esc(w.work_id) + '"' + named(d.redeCancelDownload, w.title)
              + '>' + esc(d.redeCancelDownload) + "</button>" : "")
        : canCancel ? '<button type="button" class="btn-dl" data-net-cancel="'
          + esc(w.work_id) + '"' + named(d.redeCancelDownload, w.title)
          + '>' + esc(d.redeCancelDownload) + "</button>"
        : '<button type="button" class="btn-dl" data-net-download="'
          + esc(w.work_id) + '"'
          + named(partial ? d.redeResumeDownload : d.redeDownloadWork, w.title)
          + '>' + esc(partial ? d.redeResumeDownload : d.redeDownloadWork)
          + "</button>")
    /* Before the audio, for kilobytes: what the work itself
       declares. Gone once the titles are here, absent on an app
       that cannot serve it, held while the tap is in flight. */
    + (!w.local && netStatus.work_details && !details
        ? '<button type="button" class="btn-dl"'
          + (detailsBusy ? " disabled" : "")
          + ' data-net-details="' + esc(w.work_id) + '"'
          + named(detailsBusy ? d.redeDetailsBusy : d.redeDetails, w.title)
          + '>' + esc(detailsBusy ? d.redeDetailsBusy : d.redeDetails)
          + "</button>" : "")
    + (w.local && w.trust !== "own"
        ? '<button type="button" class="btn-dl" data-net-pin="'
          + esc(w.work_id) + '" data-pinned="' + (w.pinned ? "1" : "0") + '"'
          + named(w.pinned ? d.redeUnpin : d.redePin, w.title) + '>'
          + esc(w.pinned ? d.redeUnpin : d.redePin) + "</button>"
        : "")
    /* A partial is removable too: abandoned blocks on a bad
       connection used to lock the shelf with no door at all. The
       tap asks first, naming the blocks (see the handler). */
    + (w.local || partial
        ? '<button type="button" class="btn-dl" data-net-remove="'
          + esc(w.work_id) + '"' + named(d.redeRemove, w.title) + '>'
          + esc(d.redeRemove) + "</button>"
        : "")
    + (w.trust !== "own"
        ? '<button type="button" class="btn-dl" data-net-block="'
          + esc(w.work_id) + '"' + named(d.redeBlockWork, w.title) + '>'
          + esc(d.redeBlockWork) + "</button>"
        : "")
    /* The bundle door, on a work wholly here: the size said before
       the tap (about the audio; the exact file is told when ready),
       and only when this local app says it can build one. Its
       own row: squeezed beside Listen it stood 77 px tall on a
       360 px phone (measured in Chromium). */
    + (bundleTooLarge
        ? '<p class="rede-bundle-note">'
          + esc(d.redeBundleTooLargeCard(bundleSize, bundleCap)) + "</p>"
        : w.local && netStatus.bundles
        ? '<button type="button" class="btn-dl rede-bundle-btn"'
          + (netBundleBusy.has(w.work_id) ? " disabled" : "")
          + ' data-net-bundle="' + esc(w.work_id) + '"'
          + named(d.redeBundleBtn(w.manifest_size_bytes || w.total_size_bytes), w.title)
          + '>' + esc(d.redeBundleBtn(w.manifest_size_bytes || w.total_size_bytes)) + "</button>"
        : "")
    + "</div>"
    + netCardMsgHtml("obra:" + w.work_id);
  return card;
}
/* Where a removed work could come back from, honestly: your own,
   a catalog still naming it (a curator key on the card), or only
   here -- a bundle work, or one whose catalog aged out. The old
   words promised the catalog to all three (hidden clients, 45). */
function removalKind(work) {
  if (!work) return "catalog";
  if (work.trust === "own") return "own";
  if (work.trust === "bundle" || !work.curator) return "local";
  return "catalog";
}
function netWorkById(id) {
  return (netStatus.works || []).find((w) => w.work_id === id);
}
function playNetChapter(chapter, startAt, onBeyondEnd) {
  if (!netPlay) return false;
  playbackGeneration++;
  if (!netChapterPlayable(chapter)) {
    /* Never a partial chapter, never a silent 404: the player
       itself says what is still travelling. */
    chapterWaiting = chapter;
    audioErrorShown = false;
    /* The travelling chapter is the truth now: a stale "tap play"
       or format line from whatever held the player before must not
       outrank it (reproduced: stepping past a NotAllowedError kept
       promising one tap would play a chapter not here yet). */
    audioTapNeeded = false;
    audioFormatRefused = null;
    renderPlayerError();
    return false;
  }
  placeUnloaded = false;
  netPlay.chapter = chapter;
  netPlay.finished = false;
  renderStepControls();
  const d = STR[lang];
  $("nowTitle").textContent = netPlay.title;
  $("nowSub").textContent = netPlay.author
    + (netPlay.chapters > 1
        ? " · " + (netPlay.split_parts ? d.redePart : d.redeChapter)(chapter + 1, netPlay.chapters) : "");
  $("playerInitials").textContent = initials(netPlay.author);
  current = -1;
  pendingStart = null; pendingFraction = null;
  unplayedLink = false;
  shareState = null;
  updateShareControl();
  clearAudioError();
  const refused = refusedFormat(Array.isArray(netPlay.chapter_formats)
    ? netPlay.chapter_formats[chapter] : null);
  if (refused) {
    /* Measured here, refused by this browser: the chapter still
       takes the player -- title, transcript, and its file to
       download -- but no dead src is loaded to be misreported as
       broken, no clock of whatever sounded before stays up, and
       the saved place is left exactly as it was. Stepping to a
       chapter in another format plays normally. */
    audioFormatRefused = refused[1]; /* before the pause can save */
    audio.pause();
    if (audio.removeAttribute) audio.removeAttribute("src");
    try { audio.currentTime = 0; } catch (e) {}
    $("curTime").textContent = fmt(0);
    $("totTime").textContent = fmt(0);
    $("seek").value = "0";
    renderSeekAria(0, 0);
    renderNetDownload();
    updateMediaMetadata();
    syncTranscript(true);
    syncChapterList();
    setAudioLoading(false);
    setPlayingUI(false);
    renderPlayerError();
    return false;
  }
  $("downloadNow").hidden = true;
  audio.src = "/api/rede/audio/" + netPlay.work_id + "/" + chapter;
  try { audio.volume = 1; } catch (e) {} /* no measured gain off the shelf */
  audio.playbackRate = Number($("speed").value);
  updateMediaMetadata();
  if (typeof startAt === "number" && isFinite(startAt) && startAt > 0) {
    seekWhenReady(startAt, onBeyondEnd);
  }
  syncTranscript(true);
  syncChapterList();
  audio.play().catch(showAudioError);
  return true;
}

/* ---- The chapter list of a long work, in the player -----------------
   The shelf card always had tappable chapters; the forty-chapter
   work, where they matter, had only previous/next, one loaded
   chapter at a time, and inert titles in Details (hidden clients,
   cycle 44, the top flaw). The door is where the person listens: a
   sheet like the transcript's, opened from the player. Titles come
   from the details route that already exists -- and only when the
   status proves the manifest is on this device (the work is local
   or a chapter is playable), so opening the list never dials a peer
   or downloads anything in silence; an older local app, a refused
   answer or no answer at all simply leaves the numbers, which are
   always true. Only a chapter the backend named complete, hash-
   proven and real audio ("playable_chapters") is a button; one
   still travelling is a plain row saying so, never a dead button
   and never a silent download. An older app sends no field, and
   then the old behaviour stands, exactly as stepping does. Sixty
   rows are drawn at once, in a window around the chapter being
   heard -- a work may legally hold 10,000 -- and the buttons that
   widen it say the true totals. Titles are untrusted: textContent
   only, and a legal 1,024-character title is shown bounded, with
   the whole of it one hover away, so sixty hostile titles cannot
   bury a phone. Tapping a chapter writes no place of its own: the
   saved place moves only when listening really records it, so a
   tap that fails, or a format this browser refuses, leaves the old
   place standing (recovering the place before an accidental step
   is its own named slice; this does not make it worse). */
const CHAPTER_PAGE = 60;
const CHAPTER_TITLE_SHOWN = 240;
let chapterListState = null;
let chapterListKey = "";

function chapterWindow(current, total) {
  const from = Math.max(0, Math.min(
    Math.floor(Math.max(0, current) / CHAPTER_PAGE) * CHAPTER_PAGE,
    Math.max(0, total - 1)));
  return { from, to: Math.min(total, from + CHAPTER_PAGE) };
}
function chapterRows(work, details, from, to, playable) {
  if (playable === undefined) playable = playableOf(work);
  /* null: an older app, as before */
  const here = playable ? new Set(playable) : null;
  const titles = details && Array.isArray(details.chapters)
    ? details.chapters : [];
  const rows = [];
  for (let i = from; i < to; i++) {
    const raw = titles[i] && typeof titles[i].title === "string"
      ? titles[i].title.trim() : "";
    rows.push({ chapter: i, title: raw,
      shown: raw.length > CHAPTER_TITLE_SHOWN
        ? raw.slice(0, CHAPTER_TITLE_SHOWN) + "…" : raw,
      current: i === work.chapter,
      here: !here || here.has(i),
      refused: !!refusedFormat(Array.isArray(work.chapter_formats)
        ? work.chapter_formats[i] : null) });
  }
  return rows;
}
function syncChapterList() {
  const btn = $("chapterBtn"), panel = $("chapterPanel");
  if (!btn || !panel) return;
  if (!netPlay || !(netPlay.chapters > 1)) {
    chapterListState = null; chapterListKey = "";
    btn.hidden = true; panel.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    return;
  }
  const d = STR[lang];
  btn.hidden = false;
  btn.textContent = d.chapterList(!!netPlay.split_parts);
  btn.setAttribute("aria-label", d.chapterListLabel(!!netPlay.split_parts));
  if (!chapterListState || chapterListState.work_id !== netPlay.work_id) {
    chapterListState = { work_id: netPlay.work_id, open: false,
      tried: false, ...chapterWindow(netPlay.chapter, netPlay.chapters) };
    chapterListKey = "";
  }
  const st = chapterListState;
  st.to = Math.min(st.to, netPlay.chapters);
  if (st.open && (netPlay.chapter < st.from || netPlay.chapter >= st.to)) {
    /* The audio walked out of the window (auto-advance, a step):
       the list follows the listening instead of marking nothing. */
    Object.assign(st, chapterWindow(netPlay.chapter, netPlay.chapters));
  }
  if (st.open) fetchChapterTitles(st);
  renderChapterList();
}
function fetchChapterTitles(st) {
  if (st.tried || netDetailsCache[st.work_id] || netDetailsBusy.has(st.work_id)
      || !netStatus || !netStatus.work_details) return;
  const work = netWorkById(st.work_id);
  /* Local manifest only: a work with a playable chapter has its
     manifest here, and the route answers offline. Anything else
     keeps its numbers rather than dialing anyone unasked. */
  if (!work || !(work.local || (playableOf(work) || []).length)) return;
  st.tried = true;
  netDetailsBusy.add(st.work_id);
  netApi("/api/rede/detalhes", { work_id: st.work_id })
    .then((data) => { if (data && data.details) {
      netDetailsCache[st.work_id] = data.details; } })
    .catch(() => { /* numbers are always true; nothing to announce */ })
    .then(() => { netDetailsBusy.delete(st.work_id); renderChapterList(true); });
}
function renderChapterList(force) {
  const panel = $("chapterPanel"), st = chapterListState;
  if (!panel) return;
  const btn = $("chapterBtn");
  if (btn) btn.setAttribute("aria-expanded", String(!!(st && st.open)));
  panel.hidden = !(st && st.open && netPlay);
  if (!st || !st.open || !netPlay) return;
  const details = netDetailsCache[st.work_id] || null;
  const playable = playableOf(netPlay);
  const key = [lang, st.work_id, st.from, st.to, netPlay.chapter,
    netPlay.chapters, !!netPlay.split_parts,
    /* Count and a cheap fold, never 10,000 numbers joined per poll. */
    playable ? playable.length + ":" + playable.reduce(
      (a, i) => (a * 31 + i + 1) >>> 0, 0) : "old",
    details ? (details.chapters || []).length : "-",
    Array.isArray(netPlay.chapter_formats)
      ? netPlay.chapter_formats.slice(st.from, st.to).join(",") : "-",
  ].join("|");
  if (!force && key === chapterListKey) return; /* the poll rebuilds nothing */
  chapterListKey = key;
  const d = STR[lang], parts = !!netPlay.split_parts;
  $("chapterTitle").textContent = d.chapterList(parts);
  $("chapterSub").textContent = d.chapterListSub(
    netPlay.chapter + 1, netPlay.chapters, parts)
    + (details && details.chapters_truncated
        ? " · " + d.chapterTitlesBounded((details.chapters || []).length) : "");
  $("chapterClose").textContent = d.transcriptClose;
  const list = $("chapterList");
  /* A chapter landing mid-download rebuilds this list on the poll;
     keyboard focus must not fall to the body each time (the cards
     learned this cycles ago). */
  const hadFocus = [...list.children].includes(document.activeElement)
    ? document.activeElement._chapterKey : null;
  list.innerHTML = "";
  const widen = (label, act, keyName) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn-dl chapter-more";
    b._chapterKey = keyName;
    b.textContent = label;
    b.addEventListener("click", () => { act(); renderChapterList(true); });
    return b;
  };
  if (st.from > 0) list.appendChild(widen(
    d.chapterShowEarlier(st.from + 1, st.to, netPlay.chapters, parts),
    () => { st.from = Math.max(0, st.from - CHAPTER_PAGE); }, "earlier"));
  chapterRows(netPlay, details, st.from, st.to, playable).forEach((row) => {
    const tappable = row.here && !row.current;
    const el = document.createElement(tappable ? "button" : "div");
    if (tappable) { el.type = "button"; el._chapterKey = "c" + row.chapter; }
    el.className = "chapter-row" + (row.current ? " is-active" : "")
      + (row.here ? "" : " is-missing");
    if (row.current) el.setAttribute("aria-current", "true");
    const num = document.createElement("span");
    num.className = "chapter-num";
    num.textContent = String(row.chapter + 1);
    const words = document.createElement("span");
    words.className = "chapter-words";
    words.textContent = row.shown
      || (parts ? d.partN : d.chapterN)(row.chapter + 1);
    if (row.title && row.title !== row.shown) el.title = row.title;
    el.appendChild(num); el.appendChild(words);
    const note = row.current ? d.chapterHere
      : !row.here ? d.chapterMissing
      : row.refused ? d.chapterRefusedHere : "";
    if (note) {
      const tag = document.createElement("span");
      tag.className = "chapter-note"; tag.textContent = note;
      el.appendChild(tag);
    }
    if (tappable) el.addEventListener("click", () => {
      if (!netPlay || netPlay.work_id !== st.work_id) return;
      /* No place written here (see above); a chapter that left the
         device since the poll answers in the player, as a step does. */
      if (playNetChapter(row.chapter, 0)) netPlay.placeHeld = false;
      renderChapterList(true);
    });
    list.appendChild(el);
  });
  if (st.to < netPlay.chapters) list.appendChild(widen(
    d.chapterShowMore(st.from + 1, st.to, netPlay.chapters, parts),
    () => { st.to = Math.min(netPlay.chapters, st.to + CHAPTER_PAGE); }, "more"));
  if (hadFocus) {
    const back = [...list.children].find((e) => e._chapterKey === hadFocus)
      || $("chapterClose");
    if (back && typeof back.focus === "function") {
      back.focus({ preventScroll: true });
    }
  }
  syncPlayerSpace();
}
function closeChapterList() {
  if (!chapterListState || !chapterListState.open) return;
  chapterListState.open = false;
  renderChapterList();
  const btn = $("chapterBtn");
  if (btn && !btn.hidden && typeof btn.focus === "function") btn.focus();
}
$("chapterBtn").addEventListener("click", () => {
  if (!chapterListState || !netPlay) return;
  const st = chapterListState;
  st.open = !st.open;
  if (st.open) {
    /* One sheet at a time over the player, and the window opens
       around the chapter being heard, not where it was left. */
    if (transcriptState && transcriptState.open) {
      transcriptState.open = false; renderTranscript();
    }
    Object.assign(st, chapterWindow(netPlay.chapter, netPlay.chapters));
    fetchChapterTitles(st);
  }
  renderChapterList(true);
});
$("chapterClose").addEventListener("click", closeChapterList);
/* ---- Searchable transcript of a network work -------------------------
   The transcripts always replicated and verified with the work, but
   the person listening had no way to reach one: no words, no search,
   no jump to the minute. The local status now names the chapters
   whose verified transcript is on this device
   ("transcript_chapters", sorted 0-based indexes) and
   GET /api/rede/transcricao/<work>/<chapter> serves that WebVTT, or
   a Portuguese 404 when absent. An older local app without the field
   simply shows no control, and a shelf track never promises a
   transcript it does not have.

   Which chapter: the control shows whenever any chapter has one, and
   opens the playing chapter when it does, otherwise the first
   transcribed one -- a transcript two chapters ahead is still the
   way to find a word. Chips offer every transcribed chapter, the
   panel always says which chapter is being read and which is
   playing, and tapping a passage in another chapter switches the
   chapter and lands on that second. While the panel is open it
   follows the audio into transcribed chapters, and a bare chapter
   never throws the reading away. Cue words are untrusted: they reach
   the page through textContent only, never as markup. */
/* Cues drawn at once; search sees them all. A thousand buttons
   took most of a second a keystroke on a cheap phone emulated at
   CPU 4x, and nobody reads a thousand passages without searching
   -- the line above the list says the true total either way. */
const TRANSCRIPT_CAP = 250;
let transcriptState = null;
let transcriptHeadKey = "";

function transcriptChapters() {
  const raw = netPlay && Array.isArray(netPlay.transcript_chapters)
    ? netPlay.transcript_chapters : [];
  return [...new Set(raw.filter((i) => Number.isInteger(i)
    && i >= 0 && i < netPlay.chapters))].sort((a, b) => a - b);
}
function transcriptPick(chapters) {
  return chapters.includes(netPlay.chapter) ? netPlay.chapter : chapters[0];
}
function syncTranscript(follow) {
  const btn = $("transcriptBtn");
  const panel = $("transcriptPanel");
  if (!btn || !panel) return;
  const chapters = netPlay ? transcriptChapters() : [];
  if (!chapters.length) {
    transcriptState = null;
    transcriptHeadKey = "";
    btn.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    panel.hidden = true;
    return;
  }
  btn.hidden = false;
  btn.textContent = STR[lang].transcript;
  btn.setAttribute("aria-label", STR[lang].transcriptOpenLabel);
  if (!transcriptState || transcriptState.work_id !== netPlay.work_id) {
    transcriptState = { work_id: netPlay.work_id, open: false,
      chapter: transcriptPick(chapters), cues: null, loading: false,
      error: "", query: "", request: 0, active: -1, windowStart: 0,
      els: new Map() };
    $("transcriptSearch").value = "";
    renderTranscript();
    return;
  }
  const st = transcriptState;
  if (!chapters.includes(st.chapter)) {
    /* The chapter being read left the device (or the work changed
       shape): land on a chapter that is really here. */
    st.chapter = transcriptPick(chapters);
    st.cues = null; st.error = ""; st.query = "";
    $("transcriptSearch").value = "";
    if (st.open) loadTranscript(st.chapter); else renderTranscript();
    return;
  }
  if (follow && st.open && chapters.includes(netPlay.chapter)
      && st.chapter !== netPlay.chapter) {
    loadTranscript(netPlay.chapter);
    return;
  }
  btn.setAttribute("aria-expanded", String(st.open));
  renderTranscriptHead(); /* signature-guarded: the poll rebuilds nothing */
}
function loadTranscript(chapter) {
  const st = transcriptState;
  if (!st) return;
  st.chapter = chapter;
  st.cues = null; st.error = ""; st.notice = null; st.loading = true;
  st.query = ""; st.active = -1; st.windowStart = 0;
  $("transcriptSearch").value = "";
  const request = ++st.request;
  const stale = () => !transcriptState || transcriptState !== st
    || st.request !== request;
  renderTranscript();
  fetch("/api/rede/transcricao/" + encodeURIComponent(st.work_id)
        + "/" + chapter)
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
    .then((text) => {
      if (stale()) return;
      st.loading = false;
      try { st.cues = parseTranscriptVtt(text); }
      catch (e) { st.error = "format"; }
      renderTranscript();
      scrollTranscriptToActive();
    })
    .catch(() => {
      if (stale()) return;
      st.loading = false;
      st.error = "load";
      renderTranscript();
    });
}
function renderTranscript() {
  const panel = $("transcriptPanel");
  const st = transcriptState;
  if (!panel) return;
  $("transcriptBtn").setAttribute("aria-expanded",
                                  String(!!(st && st.open)));
  panel.hidden = !(st && st.open);
  renderSearchClears(); /* a chapter change emptied the field itself */
  if (!st || !st.open) return;
  renderTranscriptHead();
  renderTranscriptList();
  syncPlayerSpace(); /* the sheet sits exactly above the player */
}
function renderTranscriptHead() {
  const st = transcriptState;
  if (!st || !st.open || !netPlay) return;
  const chapters = transcriptChapters();
  const key = [lang, st.work_id, st.chapter, netPlay.chapter,
               netPlay.chapters, netPlay.title, !!netPlay.split_parts,
               chapters.join(",")].join("|");
  if (key === transcriptHeadKey) return;
  transcriptHeadKey = key;
  const d = STR[lang];
  $("transcriptTitle").textContent = d.transcript;
  $("transcriptSub").textContent = netPlay.title
    + (netPlay.chapters > 1
        ? " · " + (netPlay.split_parts ? d.redePart : d.redeChapter)(st.chapter + 1, netPlay.chapters) : "")
    + (st.chapter !== netPlay.chapter
        ? " · " + (netPlay.split_parts ? d.transcriptPlayingOtherPart : d.transcriptPlayingOther)(netPlay.chapter + 1) : "");
  $("transcriptClose").textContent = d.transcriptClose;
  $("transcriptSearchLabel").textContent = d.transcriptSearchLabel;
  $("transcriptSearch").setAttribute("placeholder",
                                     d.transcriptSearchPlaceholder);
  $("transcriptRetry").textContent = d.transcriptRetry;
  const box = $("transcriptChapters");
  box.setAttribute("aria-label", netPlay.split_parts ? d.transcriptPartsLabel : d.transcriptChaptersLabel);
  box.replaceChildren(...(chapters.length > 1 ? chapters.map((i) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip" + (i === st.chapter ? " is-active" : "");
    chip.setAttribute("aria-pressed", String(i === st.chapter));
    chip.textContent = (netPlay.split_parts ? d.partN : d.chapterN)(i + 1);
    chip.setAttribute("data-transcript-chapter", String(i));
    chip.addEventListener("click", () => {
      if (!transcriptState || transcriptState.chapter === i) return;
      const hadFocus = document.activeElement === chip;
      loadTranscript(i); /* rebuilds this row: focus fell to BODY */
      if (hadFocus) {
        const again = box.querySelector(
          '[data-transcript-chapter="' + i + '"]');
        if (again) again.focus({ preventScroll: true });
      }
    });
    return chip;
  }) : []));
  /* 180 parts are a wall of chips: the box scrolls on its own (CSS
     cap) and the active chip is brought inside it by arithmetic,
     never scrollIntoView, which would move the whole page too. */
  const active = box.querySelector(".chip.is-active");
  if (active) {
    box.scrollTop = Math.max(0, active.offsetTop - box.offsetTop
      - (box.clientHeight - active.offsetHeight) / 2);
  }
}
function renderTranscriptList() {
  const st = transcriptState;
  if (!st) return;
  const d = STR[lang];
  const list = $("transcriptList");
  const error = $("transcriptError");
  st.els = new Map();
  st.active = -1;
  error.hidden = !st.error && !st.notice;
  error.textContent = st.error === "format" ? d.transcriptBadFormat
    : st.error ? d.transcriptError
    : st.notice ? d.transcriptBeyondEnd(fmt(st.notice[0]), fmt(st.notice[1]))
    : "";
  $("transcriptRetry").hidden = !st.error;
  if (st.loading || st.error || !st.cues) {
    $("transcriptStatus").textContent = st.loading ? d.transcriptLoading : "";
    list.replaceChildren();
    return;
  }
  if (!st.cues.length) {
    $("transcriptStatus").textContent = d.transcriptEmpty;
    list.replaceChildren();
    return;
  }
  const words = fold(st.query.trim()).split(/\s+/).filter(Boolean);
  const matched = st.cues
    .map((cue, i) => [cue, i])
    .filter(([cue]) => words.every((w) => cue.hay.includes(w)));
  let shown = matched.slice(0, TRANSCRIPT_CAP);
  if (!words.length && matched.length > TRANSCRIPT_CAP) {
    /* No search: the drawn rows are a window of TRANSCRIPT_CAP cues
       that follows the passage being heard, so the later cues of a
       long chapter are reached by listening, not only by searching.
       The window starts at the top; when the active cue sits outside
       it, the window re-anchors with that cue about 60 cues in. A
       different chapter being read, or no active cue, starts at the
       top. With a search, the first matches are drawn, as before. */
    const total = matched.length;
    let start = Number.isInteger(st.windowStart) ? st.windowStart : 0;
    start = Math.min(Math.max(start, 0), total - TRANSCRIPT_CAP);
    /* The cue being heard, by the same binary search the active
       mark uses; -1 when the chapter read is not the one playing
       or no cue covers this second. Kept inside this function:
       tests lift renderTranscriptList out of the file on its own. */
    let active = -1;
    if (netPlay && st.chapter === netPlay.chapter) {
      const t = audio.currentTime || 0;
      let lo = 0, hi = st.cues.length - 1, found = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (st.cues[mid].start <= t) { found = mid; lo = mid + 1; }
        else hi = mid - 1;
      }
      if (found >= 0 && t < st.cues[found].end) active = found;
    }
    if (active < 0) start = 0;
    else if (active < start || active >= start + TRANSCRIPT_CAP) {
      start = Math.min(Math.max(active - 60, 0),
                       total - TRANSCRIPT_CAP);
    }
    st.windowStart = start;
    shown = matched.slice(start, start + TRANSCRIPT_CAP);
    $("transcriptStatus").textContent = d.transcriptWindow(
      start + 1, start + shown.length, total);
  } else {
    $("transcriptStatus").textContent = !matched.length ? d.transcriptNone
      : matched.length > TRANSCRIPT_CAP
        ? d.transcriptBounded(TRANSCRIPT_CAP, matched.length)
        : words.length ? d.transcriptFound(matched.length)
        : d.transcriptCues(matched.length);
  }
  list.replaceChildren(...shown.map(([cue, i]) => {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "transcript-cue";
    const at = document.createElement("span");
    at.className = "transcript-time";
    at.textContent = fmt(cue.start);
    const said = document.createElement("span");
    said.className = "transcript-words";
    if (cue.speaker) {
      const who = document.createElement("span");
      who.className = "transcript-who";
      who.textContent = cue.speaker + ": ";
      said.appendChild(who);
    }
    const wordsSpan = document.createElement("span");
    wordsSpan.textContent = cue.text; /* words, never markup */
    said.appendChild(wordsSpan);
    row.append(at, said);
    row.addEventListener("click", () => seekToCue(cue));
    st.els.set(i, row);
    return row;
  }));
  updateTranscriptActive(true);
}
function tellCueBeyondEnd(st, cue, dur) {
  st.notice = [cue.start, dur];
  const error = $("transcriptError");
  error.hidden = false;
  error.textContent = STR[lang].transcriptBeyondEnd(fmt(cue.start), fmt(dur));
}
function seekToCue(cue) {
  const st = transcriptState;
  if (!st || !netPlay) return;
  st.notice = null;
  $("transcriptError").hidden = !st.error;
  /* A transcript is never proof the text matches the audio, so a
     passage can sit past the end (a longer edition, a wrong file).
     Tapping it used to clamp to the last second in silence. Now
     nothing pretends: the panel says where the passage claims to
     be and where the audio really ends. Sound this tap started is
     stopped again; listening already under way is left alone. */
  const wasPlaying = !audio.paused;
  const switching = st.chapter !== netPlay.chapter;
  const beyond = (dur) => {
    if (!wasPlaying || switching) audio.pause();
    tellCueBeyondEnd(st, cue, dur);
  };
  if (switching || placeUnloaded) {
    if (playNetChapter(st.chapter, cue.start, beyond)) {
      netPlay.placeHeld = false; /* a passage chosen by hand */
    }
    return;
  }
  if (seekWhenReady(cue.start, beyond)) {
    netPlay.placeHeld = false;
    audio.play().catch(showAudioError);
  }
}
/* The passage being heard, marked without jank: a binary search on
   the cue starts, and the page is touched only when the passage
   actually changes. No auto-scroll while the passage stays inside
   the drawn window -- the sheet is for reading, and reading must
   not be dragged around; only when listening carries the passage
   out of the window does the window (and the list's own scroll)
   follow it, once. */
function updateTranscriptActive(force) {
  const st = transcriptState;
  if (!st || !st.open || !st.cues) return;
  let index = -1;
  if (netPlay && st.chapter === netPlay.chapter) {
    const t = audio.currentTime || 0;
    let lo = 0, hi = st.cues.length - 1, found = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (st.cues[mid].start <= t) { found = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    if (found >= 0 && t < st.cues[found].end) index = found;
  }
  if (!force && index === st.active) return;
  if (index >= 0 && st.cues.length > TRANSCRIPT_CAP
      && !fold(st.query.trim()).split(/\s+/).filter(Boolean).length) {
    const start = Number.isInteger(st.windowStart) ? st.windowStart : 0;
    if (index < start || index >= start + TRANSCRIPT_CAP) {
      /* The passage being heard left the drawn window: redraw the
         window around it and bring its row into the list's own
         view (the list scrolls, never the page). The redraw ends
         by calling this again with the active cue inside the new
         window, so it marks the cue there and cannot loop. */
      renderTranscriptList();
      scrollTranscriptToActive();
      return;
    }
  }
  const old = st.els.get(st.active);
  if (old) { old.classList.remove("is-active"); old.removeAttribute("aria-current"); }
  st.active = index;
  const row = st.els.get(index);
  if (row) { row.classList.add("is-active"); row.setAttribute("aria-current", "true"); }
}
function scrollTranscriptToActive() {
  const st = transcriptState;
  const list = $("transcriptList");
  const row = st && st.els.get(st.active);
  if (row && list && typeof row.offsetTop === "number"
      && typeof list.clientHeight === "number") {
    list.scrollTop = Math.max(0, row.offsetTop - list.clientHeight / 3);
  }
}
/* WebVTT as the backend verified it: header required, NOTE/STYLE/
   REGION skipped, cue settings ignored, voice tags named, other tags
   dropped and entities decoded after, so an escaped tag stays the
   literal words the speaker's file carried. A block that does not
   parse is skipped, never guessed into a jump target. */
function vttSeconds(token) {
  /* The app's own gate, mirrored exactly: hours take two digits or
     more ("1:02:03.000" passed here and was refused only after the
     whole upload), crafted fields and a jump past thirty days are
     refused on both sides. Nothing is loosened -- the browser only
     stops promising what the app will not keep. */
  const m = /^(?:(\d{2,}):)?(\d{2,}):([0-5]\d)\.(\d{3})$/.exec(token);
  if (!m || (m[1] && Number(m[2]) > 59)) return null;
  if ((m[1] || "").length > 6 || m[2].length > 6) return null;
  const total = Number(m[1] || 0) * 3600 + Number(m[2]) * 60
    + Number(m[3]) + Number(m[4]) / 1000;
  return total <= 30 * 24 * 60 * 60 ? total : null;
}
function vttWords(lines) {
  const raw = lines.map((l) => l.trim()).join(" ");
  /* Linear, like the backend: the voice regex and <[^>]+> rescan a
     cue from every opener when no ">" closes it (80,000 "<" measured
     past 20 s in Node), and one crafted transcript must not freeze
     the player. A match crosses no ">" and ends at one, so each
     segment holds at most one voice, and the tail past the last ">"
     can hold no tag at all. Same speaker, same words. */
  const voice = (() => {
    const segments = raw.split(">");
    for (const segment of segments.slice(0, -1)) {
      if (!segment.includes("<v")) continue;
      const size = segment.length;
      const spaces = [...segment.matchAll(/\s/g)].map((m) => m.index);
      let at = segment.indexOf("<v");
      while (at >= 0) {
        const start = at + 2;
        let rest = -1, matched = false;
        if (start === size) matched = true;
        else if (segment[start] === ".") {
          let lo = 0, hi = spaces.length;
          while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (spaces[mid] < start + 1) lo = mid + 1; else hi = mid;
          }
          const first = spaces[lo];
          if (start + 1 < size && first !== start + 1) {
            if (first === undefined) matched = true;
            else if (size - first >= 2) { matched = true; rest = first; }
          }
        } else if (/\s/.test(segment[start]) && size - start >= 2) {
          matched = true; rest = start;
        }
        if (matched) {
          if (rest < 0) return null;
          const end = rest + /^\s+/.exec(segment.slice(rest))[0].length;
          return [null, end < size ? segment.slice(end)
                                    : segment.slice(-1)];
        }
        at = segment.indexOf("<v", at + 1);
      }
    }
    return null;
  })();
  const toLast = (text, pattern, repl) => {
    const cut = text.lastIndexOf(">") + 1;
    return cut ? text.slice(0, cut).replace(pattern, repl)
      + text.slice(cut) : text;
  };
  const named = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'",
                  nbsp: " ", lrm: "", rlm: "" };
  const text = toLast(raw, /<[^>]+>/g, "")
    .replace(/&(#\d+|#x[0-9a-fA-F]+|[a-z]+);/g, (whole, name) => {
      if (name[0] !== "#") return name in named ? named[name] : whole;
      const code = name[1] === "x"
        ? parseInt(name.slice(2), 16) : Number(name.slice(1));
      return code > 31 && code < 1114112 ? String.fromCodePoint(code) : "";
    })
    .replace(/\s+/g, " ").trim();
  return { text, speaker: voice && voice[1] ? voice[1].trim() : "" };
}
function parseTranscriptVtt(text) {
  const lines = String(text || "").replace(/^\uFEFF/, "")
    .replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let block = [];
  lines.forEach((line) => {
    if (line.trim()) block.push(line);
    else if (block.length) { blocks.push(block); block = []; }
  });
  if (block.length) blocks.push(block);
  if (!blocks.length || !/^WEBVTT($|[ \t-])/.test(blocks[0][0].trim())) {
    throw new Error("not WebVTT");
  }
  const cues = [];
  blocks.forEach((b, n) => {
    const head = b[0].trim();
    if (n > 0 && (head === "NOTE" || /^NOTE[ \t]/.test(head)
        || head === "STYLE" || head === "REGION")) return;
    const at = b.findIndex((l) => l.includes("-->"));
    if (at < 0) return;
    const parts = b[at].split("-->");
    if (parts.length !== 2) return;
    const start = vttSeconds(parts[0].trim());
    const end = vttSeconds((parts[1].trim().split(/\s+/)[0]) || "");
    if (start === null || end === null || end < start) return;
    const { text: words, speaker } = vttWords(b.slice(at + 1));
    if (!words) return;
    cues.push({ start, end, text: words, speaker,
                hay: fold(speaker + " " + words) });
  });
  return cues.sort((a, b) => a.start - b.start || a.end - b.end);
}
/* The add-audio transcript, checked HERE before a byte is sent, so
   the common mistakes -- a plain text, a header with no speech, a
   broken or backwards timing, a file too large -- cost a plain
   word beside the form, never a whole audio upload. WebVTT and
   SRT are both welcome, read from the content: this only mirrors
   the app's own gate (which keeps a .vtt byte for byte and
   converts a .srt to WebVTT before any hash exists); the app
   checks again and its word is the one that counts. The chosen
   bytes go on exactly as chosen, and no hash ever proves the text
   matches the audio. */
const TRANSCRIPT_MAX_BYTES = 4 * 1024 * 1024;
let netTranscriptChecking = false;
function transcriptVttOk(text) {
  let cues;
  try { cues = parseTranscriptVtt(text); } catch (e) { return false; }
  if (!cues.length) return false;
  /* The player skips a block it cannot parse; a work being born
     must not quietly carry one, so every block after the header
     is a comment or a cue with a real timing line. */
  const blocks = [];
  let block = [];
  String(text).replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n")
    .split("\n").forEach((line) => {
      if (line.trim()) block.push(line);
      else if (block.length) { blocks.push(block); block = []; }
    });
  if (block.length) blocks.push(block);
  return blocks.slice(1).every((b) => {
    const head = b[0].trim();
    if (head === "NOTE" || /^NOTE[ \t]/.test(head)
        || head === "STYLE" || head === "REGION") return true;
    const at = b[0].includes("-->") ? 0
      : b.length > 1 && b[1].includes("-->") ? 1 : -1;
    if (at < 0) return false;
    const parts = b[at].split("-->");
    if (parts.length !== 2) return false;
    const start = vttSeconds(parts[0].trim());
    const end = vttSeconds((parts[1].trim().split(/\s+/)[0]) || "");
    return start !== null && end !== null && end >= start;
  });
}
function srtSeconds(token) {
  const m = /^(?:(\d+):)?(\d{1,2}):([0-5]\d),(\d{1,3})$/.exec(token);
  if (!m || (m[1] && (m[1].length > 6 || Number(m[2]) > 59))) return null;
  const total = Number(m[1] || 0) * 3600 + Number(m[2]) * 60
    + Number(m[3]) + Number((m[4] + "000").slice(0, 3)) / 1000;
  return total <= 30 * 24 * 60 * 60 ? total : null;
}
function srtTiming(line) {
  const parts = String(line).trim().split("-->");
  if (parts.length !== 2 || parts[0].trim().split(/\s+/).length !== 1) {
    return null;
  }
  const start = srtSeconds(parts[0].trim());
  const end = srtSeconds((parts[1].trim().split(/\s+/)[0]) || "");
  return start !== null && end !== null && end >= start
    ? [start, end] : null;
}
/* SRT as the app reads it: index lines optional or numbered wrong,
   one-digit or omitted hours, positioning after the end time
   ignored, formatting tags dropped, a missing blank line forgiven
   only when the next cue is unmistakable. A malformed or backwards
   timing, or words where a cue should begin, refuse -- never a
   guessed jump target. At least one cue must carry words. */
function transcriptSrtOk(text) {
  const lines = String(text).replace(/^\uFEFF/, "")
    .replace(/\r\n?/g, "\n").split("\n");
  let at = 0, spoken = 0, cues = 0;
  while (at < lines.length) {
    while (at < lines.length && !lines[at].trim()) at++;
    if (at >= lines.length) break;
    if (/^\p{Nd}+$/u.test(lines[at].trim()) && at + 1 < lines.length
        && lines[at + 1].includes("-->")) at++;
    if (!lines[at].includes("-->") || !srtTiming(lines[at])) return false;
    at++; cues++;
    if (cues > 500000) return false;
    const payload = [];
    while (at < lines.length && lines[at].trim()) {
      if (srtTiming(lines[at])) break;
      if (/^\p{Nd}+$/u.test(lines[at].trim()) && at + 1 < lines.length
          && srtTiming(lines[at + 1])) break;
      payload.push(lines[at]); at++;
    }
    /* Bounded at the last closer, as in vttWords: override openers
       with no "}" must not rescan the line from every opener. */
    const words = vttWords(payload.map((l) => {
      const cut = l.lastIndexOf("}") + 1;
      const bare = cut ? l.slice(0, cut).replace(/\{\\[^}]*\}/g, "")
        + l.slice(cut) : l;
      const gt = bare.lastIndexOf(">") + 1;
      return gt ? bare.slice(0, gt).replace(/<br\s*\/?>/gi, " ")
        + bare.slice(gt) : bare;
    })).text;
    if (words.length > 10000) return false;
    if (words) spoken++;
  }
  return spoken > 0;
}
function transcriptKindOk(text) {
  const first = String(text).replace(/^\uFEFF/, "")
    .replace(/\r\n?/g, "\n").split("\n")
    .map((l) => l.trim()).find((l) => l) || "";
  if (/^WEBVTT($|[ \t-])/.test(first)) {
    return transcriptVttOk(text) ? "webvtt" : null;
  }
  return transcriptSrtOk(text) ? "srt" : null;
}
/* Transcript bytes as text, the app's decode_transcript mirrored
   exactly: valid UTF-8 always wins; only plausible Windows-1252
   text falls back (no BOM promising another encoding, no control
   or undefined byte, stray high bytes outnumbering valid UTF-8
   sequences, so damaged UTF-8 is refused, never mojibaked).
   Null means unreadable. The ORIGINAL bytes are what get sent --
   the app is the gate that normalizes before any hash. */
function decodeTranscriptBytes(buffer) {
  const raw = new Uint8Array(buffer);
  try { return new TextDecoder("utf-8", { fatal: true }).decode(raw); }
  catch (e) { /* not UTF-8; the Windows-1252 reading gets its turn */ }
  const bom = (a) => a.every((b, i) => raw[i] === b);
  if (bom([0xef, 0xbb, 0xbf]) || bom([0xff, 0xfe]) || bom([0xfe, 0xff])) {
    return null;
  }
  let valid = 0, stray = 0;
  const utf8 = new TextDecoder("utf-8", { fatal: true });
  for (let at = 0; at < raw.length;) {
    const b = raw[at];
    if (b <= 0x08 || b === 0x0b || b === 0x0c
        || (b >= 0x0e && b <= 0x1f) || b === 0x7f
        || [0x81, 0x8d, 0x8f, 0x90, 0x9d].includes(b)) return null;
    if (b < 0x80) { at++; continue; }
    let end = at;
    while (end < raw.length && raw[end] >= 0x80) {
      if ([0x81, 0x8d, 0x8f, 0x90, 0x9d].includes(raw[end])) return null;
      end++;
    }
    while (at < end) {
      const lead = raw[at];
      const size = lead >= 0xc2 && lead <= 0xdf ? 2
        : lead >= 0xe0 && lead <= 0xef ? 3
        : lead >= 0xf0 && lead <= 0xf4 ? 4 : 0;
      let ok = false;
      if (size && at + size <= end) {
        try { utf8.decode(raw.subarray(at, at + size)); ok = true; }
        catch (e) { ok = false; }
      }
      if (ok) { valid++; at += size; } else { stray++; at++; }
    }
  }
  if (stray <= valid) return null;
  return new TextDecoder("windows-1252").decode(raw);
}
function readCheckedTranscript(file) {
  if (!file.size) return Promise.reject("redeAddTranscriptInvalid");
  if (file.size > TRANSCRIPT_MAX_BYTES) {
    return Promise.reject("redeAddTranscriptLarge");
  }
  return file.arrayBuffer().then((bytes) => {
    const text = decodeTranscriptBytes(bytes);
    if (text === null) throw "redeAddTranscriptInvalid";
    const kind = transcriptKindOk(text);
    if (!kind) throw "redeAddTranscriptInvalid";
    return { bytes, kind };
  }, () => { throw "redeAddTranscriptInvalid"; });
}
$("transcriptBtn").addEventListener("click", () => {
  const st = transcriptState;
  if (!st) return;
  if (!st.open && chapterListState) chapterListState.open = false;
  st.open = !st.open;
  renderChapterList();
  if (st.open && !st.cues && !st.loading) { loadTranscript(st.chapter); return; }
  renderTranscript();
  if (st.open) scrollTranscriptToActive();
});
function closeTranscript() {
  if (!transcriptState || !transcriptState.open) return;
  transcriptState.open = false;
  renderTranscript();
  /* Focus was inside the sheet that just hid, so it fell to the
     body and a keyboard person restarted from the top of the page
     (reproduced). It goes back to the control that opened it. */
  const btn = $("transcriptBtn");
  if (btn && !btn.hidden && typeof btn.focus === "function") btn.focus();
}
$("transcriptClose").addEventListener("click", closeTranscript);
$("transcriptRetry").addEventListener("click", () => {
  if (transcriptState) loadTranscript(transcriptState.chapter);
});
let transcriptSearchTimer = null;
$("transcriptSearch").addEventListener("input", (e) => {
  renderSearchClears();
  clearTimeout(transcriptSearchTimer);
  /* Same 150ms pause as the network search: a common word in a
     long transcript redrew a thousand passages per keystroke.
     The field as it stands is what fires, so no keystroke is
     lost, and clearing answers at once. */
  const apply = () => {
    if (!transcriptState) return;
    transcriptState.query = e.target.value;
    renderTranscriptList();
  };
  if (!e.target.value) apply();
  else transcriptSearchTimer = setTimeout(apply, 150);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeTranscript(); closeChapterList(); }
});

/* The saved place of a network work, clamped to the work as it is
   now (a re-added edition may have fewer chapters). */
function netSavedPlace(workId, chapters) {
  const entry = loadResume()[netResumeKey(workId)];
  if (!entry) return { chapter: 0, pos: 0 };
  return { chapter: Math.min(entry.chapter, Math.max(0, chapters - 1)),
           pos: entry.pos };
}
/* Continue row tapped before the local status answered: the audio
   of a downloaded work is served locally either way, and a missing
   file fails visibly through the normal audio error. */
function resumeNetEntry(workId, entry) {
  recordPosition();
  const known = netStatus ? netWorkById(workId) : null;
  netPlay = { work_id: workId, title: entry.title, author: entry.author,
              chapters: entry.chapters, chapter: entry.chapter,
              trust: known && known.trust,
              transcript_chapters: known && known.transcript_chapters,
              playable_chapters: known && known.playable_chapters,
              chapter_formats: known && known.chapter_formats,
              split_parts: !!(known && known.split_parts) };
  playNetChapter(entry.chapter, entry.pos);
}
function listenNetWork(workId) {
  const work = netWorkById(workId);
  if (!work) return;
  const start = () => {
    forgetNetWait(workId); /* hearing it is the answer; no notice */
    delete netCardState["obra:" + workId]; /* no stale card word */
    renderNetwork();
    recordPosition(); /* keep the shelf place before leaving it */
    flushResumeMemory();
    /* Fresh, not the card's copy: a download that just landed may
       have brought the transcript with it. */
    const fresh = netWorkById(workId) || work;
    const chapters = chaptersOf(fresh) || 1;
    const place = netSavedPlace(workId, chapters);
    const playable = playableOf(fresh);
    /* The saved place when that chapter is really here, else the
       first chapter that is -- never a chapter still travelling. */
    const chapter = !playable || playable.includes(place.chapter)
      ? place.chapter : playable[0];
    /* A substitute chapter is listening, not a new place: the
       saved chapter 12 used to be overwritten by the first pause
       in chapter 1. The place is held until the person chooses a
       chapter themselves (a step, the list, a passage) or the
       saved one is here -- auto-advance and finishing the
       substitute never move or erase it. */
    const held = !!loadResume()[netResumeKey(workId)] && !!playable
      && !playable.includes(place.chapter);
    netPlay = { work_id: workId, title: fresh.title, author: fresh.author,
                chapters, chapter,
                trust: fresh.trust,
                transcript_chapters: fresh.transcript_chapters,
                playable_chapters: fresh.playable_chapters,
                chapter_formats: fresh.chapter_formats,
                split_parts: !!fresh.split_parts, placeHeld: held };
    playNetChapter(chapter, chapter === place.chapter ? place.pos : 0);
  };
  /* A verified chapter already here plays now, download running or
     not: tapping Listen never restarts a download the person
     cancelled -- the Download button beside it is that choice. */
  if (work.local || (playableOf(work) || []).length) { start(); return; }
  if (netListenWaiting.has(workId)) return; /* already waiting */
  netListenWaiting.add(workId);
  /* Asking is itself the newest intent: of several waits only the
     last asked may start by itself, and anything played, paused
     or loaded after this tap outranks it. */
  const generation = ++playbackGeneration;
  netListenWaitTokens[workId] = generation;
  rememberNetWait(workId, "waiting"); /* a reload keeps the ask */
  /* The wait speaks on the card that was tapped: a remote listen
     used to be silence until the play started, and a refusal went
     to the panel screens above. */
  netCardMsg("obra:" + workId, "redeListenWaiting");
  renderNetwork();
  const endWait = () => {
    netListenWaiting.delete(workId);
    if (netListenWaitTokens[workId] === generation) {
      delete netListenWaitTokens[workId];
    }
  };
  /* The ask remembers it came from Listen; an older local app
     simply ignores a field it does not know. */
  netApi("/api/rede/baixar", { work_id: workId, origin: "listen" })
    .then(() => {
      /* Given up while the request travelled: the download was
         still asked for and keeps going, but no loop watches it. */
      if (netListenWaitTokens[workId] !== generation) return;
      const wait = () => netRefresh().then(() => {
        if (netListenWaitTokens[workId] !== generation) return;
        const fresh = netWorkById(workId);
        const dl = (netStatus.downloads || {})[workId];
        if (fresh && (fresh.local || (playableOf(fresh) || []).length)) {
          /* One whole verified chapter is enough: the rest keeps
             downloading under the listening. But the wait starts
             the player only if nothing has touched it since the
             tap and nothing is sounding: a chapter landing
             minutes later used to cut off other music, undo a
             deliberate pause and let the last of three downloads
             win (all reproduced). Otherwise the card says it
             arrived, in keyed state a language switch rewords,
             and one tap on Listen hears it. */
          endWait();
          if (generation === playbackGeneration && audio.paused) {
            forgetNetWait(workId); /* before the render can notice it */
            delete netCardState["obra:" + workId];
            renderNetwork();
            start();
          } else {
            /* Remembered, named, closeable: polls, a language
               switch and a reload all keep it standing. */
            rememberNetWait(workId, "arrived");
            netCardMsg("obra:" + workId, "redeListenArrived",
                       [fresh.title]);
            renderNetwork();
          }
          return;
        }
        if (!fresh) {
          /* Removed or blocked while waiting: the wait ends with
             the card, never a poll (or a held button) forever. */
          endWait();
          forgetNetWait(workId);
          delete netCardState["obra:" + workId];
          renderNetwork();
          return;
        }
        const asked = (netStatus.download_intents || {})[workId];
        if ((dl && (dl.error || dl.cancelled))
            /* Paused, retrying later, out of room, network off, or
               forgotten while waiting: the card's own line speaks,
               the remembered ask still notices the arrival, and no
               1.2-second poll runs for hours over an ask standing
               still. A queue keeps waiting: it really moves. */
            || (asked && (asked.state === "paused"
                || ["retry", "no_space", "network_off"]
                     .includes(asked.waiting_reason)))
            || ("download_intents" in netStatus && !asked
                && !(dl && !dl.finished && !dl.error))) {
          /* The card already carries the download's own error or
             cancelled line; the waiting word just steps aside for
             it -- and the wait really ends, instead of polling
             forever for a download the person stopped. */
          endWait();
          if (!(asked && asked.state === "wanted")) forgetNetWait(workId);
          delete netCardState["obra:" + workId];
          renderNetwork();
          return;
        }
        window.setTimeout(wait, 1200);
      });
      wait();
    })
    .catch((e) => {
      /* A newer wait owns the card now; otherwise the refusal is
         said even to someone who gave up meanwhile -- "the download
         keeps going" must never stand over a download never asked. */
      if (netListenWaitTokens[workId] != null
          && netListenWaitTokens[workId] !== generation) return;
      endWait();
      forgetNetWait(workId);
      netCardError("obra:" + workId, e);
      renderNetwork();
    });
}
/* "Do not start by yourself, do not warn me" -- nothing else. The
   poll loop is retired by token, the remembered ask is dropped, the
   download and the player are not touched, and focus falls back to
   this work's Listen button, which the render just gave back. */
function giveUpNetWait(workId) {
  if (!netListenWaiting.has(workId)) return; /* double tap contained */
  netListenWaiting.delete(workId);
  delete netListenWaitTokens[workId];
  forgetNetWait(workId);
  netCardMsg("obra:" + workId, "redeListenGaveUp");
  renderNetwork();
}
/* One card action, answered on that card: the success word is
   state set before the refresh re-renders the cards, a refusal is
   state too, so the 5-second poll keeps both standing. */
function netCardAction(id, request, done) {
  return request
    .then((r) => { if (done) done(r); return netRefresh(); })
    .catch((e) => { netCardError(id, e); renderNetwork(); });
}
/* A work removed or blocked while it plays must stop being the
   player. It used to keep sounding from the browser's buffer, and
   pausing it afterwards resurrected a resume place for a work no
   longer on the device. netPlay goes first, so the pause handler
   has nothing to save; the player returns to its empty state. */
function stopNetPlayback(workId) {
  if (!netPlay || netPlay.work_id !== workId) return;
  playbackGeneration++;
  netPlay = null;
  current = -1;
  placeUnloaded = false;
  pendingStart = null; pendingFraction = null;
  audio.pause();
  if (audio.removeAttribute) audio.removeAttribute("src");
  $("curTime").textContent = fmt(0);
  $("totTime").textContent = fmt(0);
  $("seek").value = "0";
  syncTranscript(false);
  clearAudioError(); /* nothing is ready, refused or waiting now */
  updateNow();
  setPlayingUI(false);
}
/* Device-to-device bundles, the installed app's door. Export is a
   POST under the same gate as every mutation, never a bare link, so
   a refusal (incomplete, too large, blocked) answers on the card in
   words instead of downloading as a broken file; the verified file
   the app answers with is saved here under the name it chose. Import
   sends the raw file and the app proves everything before shelving;
   neither direction touches the network switch. The file cap mirrors
   the backend's (the format's contents plus its zip coat), checked
   here so a huge wrong file is refused before it travels, and the
   backend still has the last word. */
const BUNDLE_FILE_MAX_BYTES = 512000000 + 4 * 1024 * 1024;
const DIR_FILE_MAX_BYTES = 3 * 1024 * 1024;
function bundleRefusal(data, status) {
  const err = new Error((data && data.erro) || status);
  if (data) { err.codigo = data.codigo; err.parametros = data.parametros; }
  return err;
}
function exportNetBundle(workId) {
  if (netBundleBusy.has(workId)) return;
  netBundleBusy.add(workId);
  const id = "obra:" + workId;
  netCardMsg(id, "redeBundleMaking");
  renderNetwork();
  fetch("/api/rede/exportar-pacote", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VOX": "1" },
    body: JSON.stringify({ work_id: workId }),
  }).then((r) => {
    if (!r.ok) return r.json().catch(() => ({})).then((data) => {
      throw bundleRefusal(data, r.status);
    });
    const named = /filename="([^"]+)"/.exec(
      r.headers.get("Content-Disposition") || "");
    const missing = Math.max(0, Math.floor(Number(
      r.headers.get("X-VOX-Missing-Transcripts"))) || 0);
    return r.blob().then((blob) => ({ blob, missing,
      name: named ? named[1] : "vox-pacote.zip" }));
  }).then(({ blob, name, missing }) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    netCardMsg(id, "redeBundleDone", [blob.size, missing]);
  }).catch((e) => netCardError(id,
    e && (e.codigo || e.message) && e.message !== "Failed to fetch"
      ? e : new Error(STR[lang].redeBundleSendFail)))
    .then(() => { netBundleBusy.delete(workId); renderNetwork(); });
}
let netBundleImporting = false;
/* Bundle import progress, the same honest shape as add-audio: only
   the browser knows how much of the file has been sent, so the bar
   numbers exactly that (XMLHttpRequest upload events). Sent is not
   shelved: the app then proves every block before storing anything
   and exposes no inner phase, so the bar goes indeterminate and
   the words say so -- never an invented percentage for the check,
   which alone measured seconds on a large bundle. Cancelling
   aborts for real, by phase: an interrupted body is refused and
   its temporary file deleted by the backend, except a file that
   had already arrived whole at the instant of the tap, which the
   word names; once sent, an abort only stops the waiting and the
   import may still land or be refused unseen. The phase is taken
   at the tap, the button held at once, stray events change nothing. */
let netBundleState = null; /* {phase, pct, size} */
let netBundleXhr = null;
let netBundleCancelled = null; /* phase the tap landed in, or null */
function cancelBundleImport() {
  if (!netBundleXhr || !netBundleState || netBundleCancelled) return;
  netBundleCancelled = netBundleState.phase;
  renderNetBundleProgress(); /* the word and the held button first */
  netBundleXhr.abort();
}
function renderNetBundleProgress() {
  const box = $("redeBundleProgress");
  if (!box) return;
  box.hidden = !netBundleState;
  if (!netBundleState) return;
  const bar = $("redeBundleBar");
  const d = STR[lang];
  if (netBundleState.phase === "checking") {
    bar.removeAttribute("value"); /* indeterminate: not ours to number */
    $("redeBundleProgressText").textContent = d.redeBundleChecking;
  } else if (netBundleState.pct == null) {
    bar.removeAttribute("value");
    $("redeBundleProgressText").textContent =
      d.redeBundleSendingPlain(netBundleState.size);
  } else {
    bar.setAttribute("value", String(netBundleState.pct));
    $("redeBundleProgressText").textContent =
      d.redeBundleSending(netBundleState.pct, netBundleState.size);
  }
  const cancel = $("redeBundleCancel");
  if (cancel) cancel.disabled = !!netBundleCancelled;
  if (netBundleCancelled) {
    $("redeBundleProgressText").textContent = d.redeBundleCancelling;
  }
}
function sendBundleFile(file, token) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/rede/importar-pacote"
      + (token ? "?previa=" + encodeURIComponent(token) : ""));
    xhr.setRequestHeader("X-VOX", "1");
    xhr.setRequestHeader("Content-Type", "application/zip");
    xhr.upload.onprogress = (e) => {
      if (netBundleCancelled) return; /* nothing resurrects a cancel */
      netBundleState = { phase: "sending", size: file.size,
        pct: e.lengthComputable && e.total
          ? Math.min(100, Math.round(100 * e.loaded / e.total)) : null };
      renderNetBundleProgress();
    };
    xhr.upload.onload = () => {
      if (netBundleCancelled) return;
      netBundleState = { phase: "checking", size: file.size };
      renderNetBundleProgress();
    };
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText || "{}"); } catch (e) { /* below */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(bundleRefusal(data, xhr.status));
    };
    xhr.onerror = () => reject(new Error(STR[lang].redeBundleSendFail));
    xhr.onabort = () => {
      if (!netBundleCancelled) {
        reject(new Error(STR[lang].redeBundleSendFail));
        return;
      }
      const err = new Error("import canceled");
      err.bundleCancelled = netBundleCancelled;
      reject(err);
    };
    netBundleXhr = xhr;
    netBundleCancelled = null;
    netBundleState = { phase: "sending", pct: null, size: file.size };
    renderNetBundleProgress();
    xhr.send(file);
  });
}
/* A work just imported must be where the success word points. An
   active search that did not match it, or the page of 60, used to
   hide it under "ready in the list above" (hidden clients, cycle
   43). Success clears the search -- field, state and the pending
   debounce, caps back to pages -- and, once the fresh status is
   here, opens the work's own group far enough to hold it. Called
   before and after the refresh; each call does what it can. */
function revealImportedNetWork(workId) {
  const field = $("redeSearch");
  if (netQuery || (field && field.value)) {
    clearTimeout(netSearchTimer);
    netQuery = "";
    netCardCaps = {};
    if (field) field.value = "";
    renderSearchClears();
  }
  const work = workId && netStatus ? netWorkById(workId) : null;
  if (!work) return;
  const group = (netStatus.works || []).filter((w) => w.trust === work.trust);
  const at = group.findIndex((w) => w.work_id === workId);
  if (at >= (netCardCaps[work.trust] || 60)) {
    netCardCaps[work.trust] = Math.ceil((at + 1) / 60) * 60;
    renderNetwork();
  }
}
function importNetBundle(file, token) {
  if (!file || netBundleImporting) return;
  const input = $("redeBundleFile");
  if (file.size > BUNDLE_FILE_MAX_BYTES) {
    netFormMsg("bundle", "redeBundleErrTooLarge");
    /* The field is cleared too: choosing the same file again used
       to fire no change at all -- a tap into silence. */
    if (input) input.value = "";
    return;
  }
  netBundleImported = null; /* a new file retires the old offer */
  netBundleImporting = true;
  if (input) input.disabled = true;
  delete netFormState.bundle; /* the progress box speaks now */
  renderNetFormMsgs();
  sendBundleFile(file, token).then((data) => {
    const got = (data && data.result) || {};
    /* The title is hostile data and stays data: keyed state rendered
       as text beside the form, never markup. */
    netFormMsg("bundle",
      got.state === "already" ? "redeBundleAlready"
        : got.state === "completed" ? "redeBundleCompleted"
        : "redeBundleImported",
      [String(got.title || ""),
       Number.isInteger(got.missing_transcripts)
         ? got.missing_transcripts : 0]);
    if (typeof got.work_id === "string" && got.work_id) {
      netBundleImported = { work_id: got.work_id, seen: false };
    }
    revealImportedNetWork(got.work_id);
    return netRefresh().then(() => {
      revealImportedNetWork(got.work_id);
      renderBundleListen();
    });
  }).catch((e) => {
    if (e && e.bundleCancelled) {
      netFormMsg("bundle", e.bundleCancelled === "checking"
        ? "redeBundleCancelledChecking" : "redeBundleCancelledSending");
      netRefresh(); /* the list the word points at, not awaited */
      return;
    }
    netFormError("bundle",
      e && e.codigo ? e
        : new Error(e && e.message && e.message !== "Failed to fetch"
            ? e.message : STR[lang].redeBundleSendFail));
  }).then(() => {
      netBundleImporting = false;
      netBundleState = null;
      netBundleXhr = null;
      netBundleCancelled = null;
      renderNetBundleProgress();
      if (input) { input.disabled = false; input.value = ""; }
    });
}
/* Preview and consent (hidden clients, cycle 43: a 2.4 KB zip
   materialized 394 MB and could evict unpinned works in silence).
   Choosing a file only previews: the backend proves structure, caps
   and sizes from headers, stores and prunes nothing, and names the
   work, its real size, and exactly which unpinned works would
   leave. The same File object stays held here and the backend token
   binds its sha256 to that eviction list, so a swapped file or a
   moved shelf refuses instead of importing something else or
   evicting more than was consented to. An older backend without the
   preview imports nothing blind. Hostile titles render as text. */
let netBundlePending = null; /* {file, preview} awaiting the person */
function renderBundlePreview() {
  const box = $("redeBundlePreview");
  if (!box) return;
  box.hidden = !netBundlePending;
  if (!netBundlePending) return;
  const d = STR[lang];
  const p = netBundlePending.preview;
  $("redeBundlePreviewText").textContent =
    d.redeBundlePreviewLines(p).join("\n");
  const go = $("redeBundleImport");
  go.textContent = d.redeBundleImport;
  go.hidden = !p.fits;
  go.disabled = false;
  $("redeBundlePreviewCancel").textContent = d.redeBundlePreviewCancel;
}
function closeBundlePreview(word) {
  netBundlePending = null;
  renderBundlePreview();
  const input = $("redeBundleFile");
  if (input) { input.disabled = false; input.value = ""; }
  if (word) netFormMsg("bundle", word);
}
function previewNetBundle(file) {
  if (!file || netBundleImporting || netBundlePending) return;
  const input = $("redeBundleFile");
  if (file.size > BUNDLE_FILE_MAX_BYTES) {
    netFormMsg("bundle", "redeBundleErrTooLarge");
    if (input) input.value = "";
    return;
  }
  if (!netStatus || !netStatus.bundle_preview) {
    netFormMsg("bundle", "redeBundlePreviewOld");
    if (input) input.value = "";
    return;
  }
  netBundleImported = null;
  netBundleImporting = true; /* held while the preview travels */
  if (input) input.disabled = true;
  netFormMsg("bundle", "redeBundlePreviewing");
  fetch("/api/rede/previa-pacote", { method: "POST",
    headers: { "X-VOX": "1", "Content-Type": "application/zip" },
    body: file,
  }).then((r) => r.json().catch(() => ({})).then((data) => {
    if (!r.ok) throw bundleRefusal(data, r.status);
    return data.preview;
  })).then((preview) => {
    netBundleImporting = false;
    delete netFormState.bundle;
    renderNetFormMsgs();
    netBundlePending = { file, preview };
    renderBundlePreview();
    const go = $("redeBundleImport");
    if (preview.fits && go && go.focus) go.focus();
  }).catch((e) => {
    netBundleImporting = false;
    if (input) { input.disabled = false; input.value = ""; }
    netFormError("bundle", e && e.codigo ? e
      : new Error(STR[lang].redeBundleSendFail));
  });
}
function confirmBundlePreview() {
  if (!netBundlePending || netBundleImporting) return;
  const { file, preview } = netBundlePending;
  if (!preview.fits) return;
  netBundlePending = null; /* one consent, one import: no double tap */
  renderBundlePreview();
  importNetBundle(file, preview.token);
}
function wireNetworkButtons() {
  document.querySelectorAll("[data-net-chapters]").forEach((el) =>
    el.addEventListener("toggle", () => {
      const kept = netDetailsCache[el.getAttribute("data-net-chapters")];
      if (kept) kept.chapters_open = !!el.open;
    }));
  document.querySelectorAll("[data-net-more]").forEach((b) =>
    b.addEventListener("click", () => {
      const trust = b.getAttribute("data-net-more");
      netCardCaps[trust] = (netCardCaps[trust] || 60) + 60;
      renderNetwork();
    }));
  document.querySelectorAll("[data-net-listen]").forEach((b) =>
    b.addEventListener("click", () =>
      listenNetWork(b.getAttribute("data-net-listen"))));
  document.querySelectorAll("[data-net-download]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-download");
      const id = "obra:" + workId;
      netApi("/api/rede/baixar", { work_id: workId })
        .then(netRefresh)
        .then(() => {
          /* The card's own progress and error lines speak when the
             download is really running or really failed; a word is
             added only for the two states that would be silence. */
          const fresh = netWorkById(workId);
          const dl = (netStatus.downloads || {})[workId];
          if (fresh && fresh.local) netCardMsg(id, "redeDownloadHere");
          else if (!dl && !(netStatus.download_intents || {})[workId]) {
            netCardMsg(id, "redeDownloadAsked");
          }
          else delete netCardState[id];
          renderNetwork();
        })
        .catch((e) => { netCardError(id, e); renderNetwork(); });
    }));
  document.querySelectorAll("[data-net-cancel]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-cancel");
      const id = "obra:" + workId;
      /* Held at once, so an impatient second tap cannot send the
         cancel twice; the refresh then shows the backend's own
         cancelling/cancelled state, which every later poll keeps
         standing -- no local word that a poll could erase. A stale
         card word ("downloading to play") steps aside for it. */
      b.disabled = true;
      netRenderKey = ""; /* never skip past a held button */
      delete netCardState[id];
      netApi("/api/rede/cancelar-download", { work_id: workId })
        .then(netRefresh)
        .catch((e) => { netCardError(id, e); renderNetwork(); });
    }));
  document.querySelectorAll("[data-net-pause]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-pause");
      const id = "obra:" + workId;
      /* Held at once like Cancel; the refresh shows the backend's
         own paused state, which every later poll -- and closing
         and reopening the app -- keeps standing. */
      b.disabled = true;
      netRenderKey = "";
      delete netCardState[id];
      netApi("/api/rede/pausar-download", { work_id: workId })
        .then(netRefresh)
        .catch((e) => { netCardError(id, e); renderNetwork(); });
    }));
  document.querySelectorAll("[data-net-pin]").forEach((b) =>
    b.addEventListener("click", () => {
      const pinning = b.getAttribute("data-pinned") !== "1";
      const id = "obra:" + b.getAttribute("data-net-pin");
      netCardAction(id, netApi("/api/rede/fixar", {
        work_id: b.getAttribute("data-net-pin"), fixado: pinning,
      }), () => netCardMsg(id, pinning ? "redePinned" : "redeUnpinned"));
    }));
  document.querySelectorAll("[data-net-remove]").forEach((b) =>
    b.addEventListener("click", () => {
      /* One tap only when a catalog still names it and it can come
         back. Your own work, and a work only here (a bundle may be
         the sole copy on this device), ask first, with the truth. */
      const workId = b.getAttribute("data-net-remove");
      const work = netWorkById(workId);
      const kind = removalKind(work);
      const held = work && !work.local
        && Number.isInteger(work.chunks_held)
        && Number.isInteger(work.chunks_total)
        && work.chunks_held > 0 && work.chunks_total > work.chunks_held
        ? work : null;
      if (held && typeof window !== "undefined"
          && typeof window.confirm === "function"
          && !window.confirm(STR[lang].redeRemovePartialConfirm(
              work.title, held.chunks_held, held.chunks_total))) {
        return;
      }
      if (work && !held && kind !== "catalog" && typeof window !== "undefined"
          && typeof window.confirm === "function"
          && !window.confirm(STR[lang][kind === "own"
              ? "redeRemoveOwnConfirm" : "redeRemoveLocalConfirm"](work.title))) {
        return;
      }
      const id = "obra:" + workId;
      netCardAction(id, netApi("/api/rede/remover", { work_id: workId }),
        () => {
          stopNetPlayback(workId);
          forgetResume(netResumeKey(workId));
          netCardMsg(id,
            kind === "own" ? "redeRemovedOwn"
              : kind === "local" ? "redeRemovedLocal" : "redeRemoved",
            [(work && work.title) || ""]);
        });
    }));
  document.querySelectorAll("[data-net-block]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-block");
      const work = netWorkById(workId);
      const id = "obra:" + workId;
      netCardAction(id,
        netApi("/api/rede/bloquear-obra", { work_id: workId }),
        () => {
          stopNetPlayback(workId);
          /* Blocking hides, it does not forget: unblocking must
             find the saved place still standing (hidden clients, 45). */
          netCardMsg(id, "redeBlockedDone", [(work && work.title) || ""]);
        });
    }));
  document.querySelectorAll("[data-net-unblock]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-unblock");
      const blocked = (netStatus.blocked_works || [])
        .find((w) => w.work_id === workId);
      const id = "obra:" + workId;
      netCardAction(id,
        netApi("/api/rede/desbloquear-obra", { work_id: workId }),
        () => netCardMsg(id, "redeUnblockedDone",
                         [(blocked && blocked.title) || ""]));
    }));
  document.querySelectorAll("[data-curator]").forEach((b) =>
    b.addEventListener("click", () => {
      const key = b.getAttribute("data-curator");
      const action = b.getAttribute("data-acao");
      const curator = (netStatus.curators || [])
        .find((c) => c.public_key === key);
      const id = "curador:" + key;
      /* "desbloquear" is two different taps -- unfollow someone
         followed, unblock someone blocked -- and each is
         confirmed as what the person actually did. */
      const done = action === "seguir" ? "redeFollowedDone"
        : action === "bloquear" ? "redeCuratorBlockedDone"
        : curator && curator.trust === "followed"
          ? "redeUnfollowedDone" : "redeCuratorUnblockedDone";
      netCardAction(id, netApi("/api/rede/curador", {
        public_key: key, acao: action,
      }), () => netCardMsg(id, done, [(curator && curator.name) || ""]));
    }));
  document.querySelectorAll("[data-net-details]").forEach((b) =>
    b.addEventListener("click", () => {
      const workId = b.getAttribute("data-net-details");
      const id = "obra:" + workId;
      if (netDetailsBusy.has(workId)) return;
      netDetailsBusy.add(workId);
      delete netCardState[id];
      renderNetwork();
      netApi("/api/rede/detalhes", { work_id: workId })
        .then((data) => {
          netDetailsCache[workId] = data.details;
          if (data.status) netStatus = data.status;
        })
        .catch((e) => netCardError(id, e))
        .then(() => { netDetailsBusy.delete(workId); renderNetwork(); });
    }));
  document.querySelectorAll("[data-net-bundle]").forEach((b) =>
    b.addEventListener("click", () =>
      exportNetBundle(b.getAttribute("data-net-bundle"))));
  document.querySelectorAll("[data-net-unwait]").forEach((b) =>
    b.addEventListener("click", () =>
      giveUpNetWait(b.getAttribute("data-net-unwait"))));
  document.querySelectorAll("[data-net-dismiss]").forEach((b) =>
    b.addEventListener("click", () => {
      const id = b.getAttribute("data-net-dismiss");
      const msg = netCardState[id];
      /* Closing the arrival closes it for good: the remembered ask
         goes too, or the next render would draw it right back. */
      if (msg && msg.key === "redeListenArrived"
          && id.startsWith("obra:")) {
        forgetNetWait(id.slice(5));
      }
      delete netCardState[id];
      renderNetwork();
    }));
}
/* Add-audio progress, honest about what is known. The file goes to
   the VOX app on this same device, and only the browser knows how
   much of it has been sent -- that real percentage is what the bar
   shows (XMLHttpRequest upload events; fetch cannot report them).
   Sent is not saved: the app then checks and stores the audio and
   exposes no progress for that, so the bar goes indeterminate and
   the words say exactly that, never an invented stage or number.
   The button is held meanwhile, so a large file cannot be sent
   twice by an impatient second tap. */
let netUploadState = null; /* {phase:"sending", pct} | {phase:"saving"} */
/* Stopping it, honestly by phase. Cancel aborts the request for
   real, and what that may promise is the backend's to decide:
   while the file is still sending, an interrupted body is thrown
   away and never added -- except a file that had already arrived
   whole at the instant of the tap, which throttled progress events
   on loopback cannot rule out, so the word names it. Once the file
   is sent and the app is checking and storing, an abort only stops
   the waiting: the add keeps running and may land, or be refused
   where nobody is listening. Never "nothing was added" there.
   The phase is taken at the tap, the button is held at once, and a
   second tap or a stray progress event changes nothing. */
let netUploadXhr = null;
let netUploadCancelled = null; /* phase the tap landed in, or null */
function cancelAudioUpload() {
  if (!netUploadXhr || !netUploadState || netUploadCancelled) return;
  netUploadCancelled = netUploadState.phase;
  renderNetUpload(); /* the word and the held button, before the abort */
  netUploadXhr.abort();
}
function renderNetUpload() {
  const box = $("redeAddProgress");
  if (!box) return;
  box.hidden = !netUploadState;
  if (!netUploadState) return;
  const bar = $("redeAddBar");
  const d = STR[lang];
  if (netUploadState.phase === "saving") {
    bar.removeAttribute("value"); /* indeterminate: not ours to number */
    $("redeAddProgressText").textContent = d.redeAddSaving;
  } else if (netUploadState.pct == null) {
    bar.removeAttribute("value");
    $("redeAddProgressText").textContent = d.redeAddSendingPlain;
  } else {
    bar.setAttribute("value", String(netUploadState.pct));
    $("redeAddProgressText").textContent =
      d.redeAddSending(netUploadState.pct);
  }
  const cancel = $("redeAddCancel");
  if (cancel) cancel.disabled = !!netUploadCancelled;
  if (netUploadCancelled) {
    $("redeAddProgressText").textContent = d.redeAddCancelling;
  }
}
function sendAudioFile(file, query) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/rede/adicionar-audio" + query);
    xhr.setRequestHeader("X-VOX", "1");
    xhr.setRequestHeader("Content-Type",
                         file.type || "application/octet-stream");
    xhr.upload.onprogress = (e) => {
      if (netUploadCancelled) return; /* nothing resurrects a cancel */
      netUploadState = { phase: "sending",
        pct: e.lengthComputable && e.total
          ? Math.min(100, Math.round(100 * e.loaded / e.total)) : null };
      renderNetUpload();
    };
    xhr.upload.onload = () => {
      if (netUploadCancelled) return;
      netUploadState = { phase: "saving" };
      renderNetUpload();
    };
    xhr.onload = () => {
      let data = {};
      try { data = JSON.parse(xhr.responseText || "{}"); } catch (e) { /* below */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(data.erro || STR[lang].redeAddSendFail));
    };
    xhr.onerror = () => reject(new Error(STR[lang].redeAddSendFail));
    xhr.onabort = () => {
      if (!netUploadCancelled) {
        reject(new Error(STR[lang].redeAddSendFail));
        return;
      }
      /* Tagged, not worded here: the form renders the phase's own
         message as state, so the poll keeps it and a language
         switch re-renders it. */
      const err = new Error("upload canceled");
      err.uploadCancelled = netUploadCancelled;
      reject(err);
    };
    netUploadXhr = xhr;
    netUploadCancelled = null;
    netUploadState = { phase: "sending", pct: null };
    renderNetUpload();
    xhr.send(file);
  });
}
/* The add-audio form, between one work and the next. It used to keep
   everything after a success -- the old file, the old transcript,
   the old title -- so adding a second work meant retyping over the
   first, and one careless tap could marry the previous transcript
   to new audio or send the same work again. Success now empties the
   form and puts the license back on the safe own-work default (the
   next file never inherits a public-domain claim); a refusal or a
   cancel keeps every choice, exactly as before. Choosing a file
   suggests its name as the title, but only into an empty box or
   over a suggestion of ours -- words the person typed always win. */
let addTitleSuggested = "";
function titleFromFileName(name) {
  return String(name || "").replace(/\.[^.]+$/, "")
    .replace(/_+/g, " ").replace(/\s+/g, " ").trim().slice(0, 500);
}
function suggestAddTitle(file) {
  const box = $("redeAddTitleInput");
  if (!file || (box.value.trim() && box.value !== addTitleSuggested)) return;
  addTitleSuggested = titleFromFileName(file.name);
  box.value = addTitleSuggested;
}
function clearAddForm() {
  /* Author and license stay for the next file of the same shelf --
     retyping them per chapter was amnesia (hidden clients, 45);
     the form says to check they fit the next one. */
  ["redeAddFile", "redeAddTranscriptFile", "redeAddTitleInput",
  ].forEach((id) => { $(id).value = ""; });
  addTitleSuggested = "";
  $("redeAddSplit").checked = true; /* the next large file starts ticked */
  renderAddSplit();
}
/* "Escolha o arquivo e preencha título e autor" left focus on the
   button, screens below the empty field on a phone. The first
   missing field gets the focus (and the scroll that comes with
   it), in the order the form shows them. */
function focusFirstMissingAddField(file, title, author) {
  const id = !file ? "redeAddFile"
    : !title ? "redeAddTitleInput"
    : !author ? "redeAddAuthorInput" : null;
  if (id) {
    const el = $(id);
    if (el && typeof el.focus === "function") el.focus();
  }
  return id;
}
/* A long single file is one chapter, and a chapter only plays
   whole -- so the form offers, ticked, to be born in parts that
   each play alone, price in the same sentence: the work keeps the
   parts, not the single original. Duration decides, as in the
   backend: the old 16 MiB weight line hid the box from exactly an
   hour of speech in Opus (some 10 MiB), so now bytes are only the
   backend's low floor and the browser reads the chosen file's own
   clock to show the box for what is truly long -- a three-minute
   song never sees it. A clock the browser cannot read (or has not
   read yet, if the person is faster than the metadata) falls back
   to asking the backend, which counts samples and says truly what
   it did. A chosen transcript is cut along, and the note under the
   box says what survives the cut. */
const SPLIT_MIN_BYTES = 2 * 1024 * 1024;
const SPLIT_MIN_SECONDS = 1500;
function renderAddSplit() {
  const row = $("redeAddSplitRow");
  if (!row) return;
  const file = $("redeAddFile").files[0];
  const transcript = $("redeAddTranscriptFile").files[0];
  if (file && file.size > SPLIT_MIN_BYTES
      && renderAddSplit._file !== file) {
    renderAddSplit._file = file;
    renderAddSplit._seconds = null;   /* null: not known (yet) */
    renderAddSplit._pending = false;
    if (typeof document !== "undefined" && document.createElement
        && typeof URL !== "undefined" && URL.createObjectURL) {
      renderAddSplit._pending = true;
      const probe = document.createElement("audio");
      const url = URL.createObjectURL(file);
      let answered = false;
      const done = (seconds) => {
        if (answered) return;   /* the clock or the deadline, once */
        answered = true; clearTimeout(deadline);
        URL.revokeObjectURL(url);
        if (renderAddSplit._file !== file) return;  /* file changed */
        renderAddSplit._pending = false;
        renderAddSplit._seconds = seconds;
        renderAddSplit();
      };
      probe.addEventListener("loadedmetadata", () => done(
        Number.isFinite(probe.duration) && probe.duration > 0
          ? probe.duration : null));
      probe.addEventListener("error", () => done(null));
      /* A clock that never answers must not hide the choice
         forever while the split is still asked for unseen: after a
         short deadline the box shows and the backend decides. */
      const deadline = setTimeout(() => done(null), 2500);
      probe.preload = "metadata";
      probe.src = url;
    }
  }
  const known = file && renderAddSplit._file === file
    ? renderAddSplit._seconds : null;
  row.hidden = !(file && file.size > SPLIT_MIN_BYTES
    && !(file && renderAddSplit._file === file
         && renderAddSplit._pending)
    && (known === null || known > SPLIT_MIN_SECONDS));
  $("redeAddSplitLabel").hidden = false;
  $("redeAddSplitNote").hidden = !transcript;
  $("redeAddSplit").disabled = false;
}
function addSplitWanted(file, transcriptFile) {
  const box = $("redeAddSplit");
  /* A transcript no longer vetoes the split: it is cut with the
     parts, so transcriptFile changes nothing here. A clock already
     read as short asks nothing; unknown or still reading asks, and
     the backend's counted samples have the last word. */
  const known = file && renderAddSplit._file === file
    ? renderAddSplit._seconds : null;
  return !!(file && file.size > SPLIT_MIN_BYTES
            && (known === null || known > SPLIT_MIN_SECONDS)
            && box && box.checked && !box.disabled);
}
function initNetwork() {
  if (!NET_LOCAL) return;
  /* A file dropped on the app window must not navigate it away
     from VOX (no address bar to come back by). Importing by
     dropping is its own slice; until then, nothing is lost. */
  ["dragover", "drop"].forEach((kind) =>
    document.addEventListener(kind, (e) => e.preventDefault()));
  $("redeToggle").addEventListener("click", () => {
    const turnOn = !(netStatus && netStatus.enabled);
    netApi("/api/rede/ligar", { ligado: turnOn })
      .then((data) => { netStatus = data.status; renderNetwork(); netRefresh(); })
      .catch((e) => netMsg(e.message));
  });
  $("redeSync").addEventListener("click", () =>
    netApi("/api/rede/sincronizar", {})
      .then(() => window.setTimeout(netRefresh, 800))
      .catch((e) => netMsg(e.message)));
  $("redePeerBtn").addEventListener("click", () =>
    netApi("/api/rede/par", { endereco: $("redePeerInput").value.trim() })
      .then(() => {
        $("redePeerInput").value = "";
        netFormMsg("peer", "redePeerDone");
        return netRefresh();
      })
      .catch((e) => netFormError("peer", e)));
  $("redePointBtn").addEventListener("click", () =>
    netApi("/api/rede/ponto-encontro",
           { endereco: $("redePointInput").value.trim() })
      .then(() => {
        $("redePointInput").value = "";
        netFormMsg("point", "redePointDone");
        return netRefresh();
      })
      .catch((e) => netFormError("point", e)));
  /* Enter saves, as every keyboard promises -- on a phone the
     "go" key used to do nothing and say nothing. A disabled
     button (a save already flying) stays respected. */
  [["redePeerInput", "redePeerBtn"], ["redePointInput", "redePointBtn"],
   ["redeShelfNameInput", "redeShelfBtn"]].forEach(([field, btn]) =>
    $(field).addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !$(btn).disabled) {
        e.preventDefault(); $(btn).click();
      }
    }));
  $("redeShelfNameInput").addEventListener("input", () => {
    netShelfNameDirty = true;
  });
  ["redeSyncPolLangInput", "redeSyncPolMaxWorkInput",
   "redeSyncPolMaxTotalInput", "redeSyncPolOrderInput"].forEach((id) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("input", () => { netSyncPolDirty = true; });
    el.addEventListener("change", () => { netSyncPolDirty = true; });
  });
  const syncPolBtn = $("redeSyncPolBtn");
  if (syncPolBtn) syncPolBtn.addEventListener("click", () => {
    saveSyncPolicy();
  });
  $("redeShelfBtn").addEventListener("click", () => {
    const input = $("redeShelfNameInput");
    $("redeShelfBtn").disabled = true;
    netApi("/api/rede/nome-prateleira", { nome: input.value })
      .then((data) => {
        netShelfNameDirty = false;
        /* What the backend truly kept, normalized -- never the raw
           typing dressed as the result. */
        input.value = data.shelf_name || "";
        netFormMsg("shelf", data.shelf_name ? "redeShelfDone"
                                            : "redeShelfCleared",
                   data.shelf_name ? [data.shelf_name] : undefined);
        return netRefresh();
      })
      .catch((e) => netFormError("shelf", e))
      .then(() => { $("redeShelfBtn").disabled = false; });
  });
  $("redeDirFile").addEventListener("change", (e) => {
    const input = e.target;
    const file = input.files[0];
    /* Cleared in every path, like the bundle box: choosing the same
       file again used to fire no change at all -- a tap into
       silence. */
    input.value = "";
    if (!file) return;
    /* The cap before the read: a wrong file of hundreds of MB used
       to become text plus escaped JSON in a cheap machine's memory,
       and the server's refusal (a 4 MiB body it never reads) never
       arrived as words. 3 MiB of file leaves room for the escaping
       inside that body. */
    if (file.size > DIR_FILE_MAX_BYTES) {
      netFormMsg("dir", "redeDirTooLarge",
                 [file.size, DIR_FILE_MAX_BYTES]);
      return;
    }
    file.text().then((text) =>
      netApi("/api/rede/diretorio", { texto: text }))
      .then((data) => {
        if (data.result && data.result.queued) {
          netFormMsg("dir", "redeDirQueued");
        } else {
          netFormMsg("dir", "redeDirDone",
                     [data.result.announcements, data.result.catalogs]);
        }
        return netRefresh();
      })
      .catch((err) => netFormError("dir", err));
  });
  const bundleListen = $("redeBundleListen");
  if (bundleListen) bundleListen.addEventListener("click", () => {
    const got = netBundleImported;
    const work = got && netStatus ? netWorkById(got.work_id) : null;
    if (!work || !(work.local || (playableOf(work) || []).length)) {
      renderBundleListen(); /* gone since the render: say it */
      return;
    }
    listenNetWork(got.work_id);
  });
  const bundleFile = $("redeBundleFile");
  if (bundleFile) bundleFile.addEventListener("change", (e) =>
    previewNetBundle(e.target.files[0]));
  const bundleGo = $("redeBundleImport");
  if (bundleGo) bundleGo.addEventListener("click", confirmBundlePreview);
  const bundlePreviewCancel = $("redeBundlePreviewCancel");
  if (bundlePreviewCancel) bundlePreviewCancel.addEventListener(
    "click", () => closeBundlePreview("redeBundlePreviewCancelled"));
  const bundleCancel = $("redeBundleCancel");
  if (bundleCancel) bundleCancel.addEventListener("click", cancelBundleImport);
  $("redeAddCancel").addEventListener("click", cancelAudioUpload);
  $("redeAddFile").addEventListener("change", (e) => {
    suggestAddTitle(e.target.files[0]);
    $("redeAddSplit").checked = true; /* recommended, each new file */
    renderAddSplit();
  });
  $("redeAddTranscriptFile").addEventListener("change", renderAddSplit);
  $("redeAddBtn").addEventListener("click", () => {
    const file = $("redeAddFile").files[0];
    const title = $("redeAddTitleInput").value.trim();
    const author = $("redeAddAuthorInput").value.trim();
    if (!file || !title || !author) {
      netFormMsg("add", "redeAddMissing");
      focusFirstMissingAddField(file, title, author);
      return;
    }
    if (netUploadState) return; /* one file at a time */
    if (netTranscriptChecking) return;
    const transcriptFile = $("redeAddTranscriptFile").files[0];
    const query = "?titulo=" + encodeURIComponent(title)
      + "&autor=" + encodeURIComponent(author)
      + "&licenca=" + encodeURIComponent($("redeAddLicenseInput").value)
      + "&idioma=" + encodeURIComponent(lang === "pt" ? "pt-BR" : "en")
      + (addSplitWanted(file, transcriptFile) ? "&dividir=1" : "");
    const send = (body, fullQuery, done) => {
      $("redeAddBtn").disabled = true;
      sendAudioFile(body, fullQuery)
        .then((data) => {
          clearAddForm(); /* only success empties it; see above */
          netFormMsg("add", done, undefined, data && data.split);
          return netRefresh();
        })
        .catch((err) => {
          if (err && err.uploadCancelled) {
            netFormMsg("add", err.uploadCancelled === "saving"
              ? "redeAddCancelledSaving" : "redeAddCancelledSending");
            /* Re-read the list the word points at; the poll keeps it
               fresh if the app is still storing the file. Not awaited:
               the form must be usable again at once. The transcript,
               when there is one, rides in this same single request,
               so cancelling stops the whole thing the same way. */
            netRefresh();
          } else netFormError("add", err);
        })
        .then(() => {
          netUploadState = null;
          netUploadXhr = null;
          netUploadCancelled = null;
          renderNetUpload();
          $("redeAddBtn").disabled = false;
        });
    };
    if (!transcriptFile) { send(file, query, "redeAddDone"); return; }
    /* Checked before anything is sent: a bad transcript is a plain word
       here, with every choice still in the form. A good one rides
       first in the same request, its byte count declared, so the
       real sent percentage still covers the whole thing. */
    netTranscriptChecking = true;
    $("redeAddBtn").disabled = true;
    readCheckedTranscript(transcriptFile).then((checked) => {
      netTranscriptChecking = false;
      send(new Blob([checked.bytes, file]),
           query + "&transcricao_bytes=" + checked.bytes.byteLength,
           checked.kind === "srt" ? "redeAddDoneTranscriptSrt"
                                  : "redeAddDoneTranscript");
    }, (key) => {
      netTranscriptChecking = false;
      $("redeAddBtn").disabled = false;
      netFormMsg("add", key);
    });
  });
  netRefresh();
  window.setInterval(() => {
    /* A pocketed phone owes no poll: hidden hours of status
       requests were battery for a screen nobody saw. */
    if (!$("rede").hidden && !document.hidden) netRefresh();
  }, 5000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !$("rede").hidden) netRefresh();
  });
}
initNetwork();
