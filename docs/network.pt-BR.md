# A rede do VOX (malha com opt-in)

English: [`network.md`](network.md)

O VOX instalado pode se conectar a uma malha de pares para que os
áudios colocados por outras pessoas nas prateleiras delas apareçam
no seu catálogo, para ouvir e baixar. Ela vem **desligada por
padrão** — nenhuma atualização liga a rede sozinha — e o botão no
aplicativo ("Conectar à rede") explica, antes de você apertar, que
sua prateleira fica visível para outros nós, seu endereço de
internet (IP) fica visível para pares e pontos de encontro, o
catálogo sincroniza sozinho e seu VOX serve seus áudios dentro de
limites de disco e banda. Sem conta, sem dado pessoal. Desligar
para de anunciar, servir e sincronizar; a escolha persiste entre
aberturas.

## Como a malha converge

É propagação de nó em nó (gossip), não todos-com-todos (que não
escala):

- Cada nó conectado tem uma identidade Ed25519 gerada no próprio
  aparelho. Ele publica um **anúncio assinado e com validade**
  (onde a prateleira dele é alcançável, até quando) e um **catálogo
  assinado** das próprias obras. Catálogo é só metadado.
- A cada 5 minutos (e ao conectar, e no botão "sincronizar agora")
  um nó sincroniza com até 8 pares conhecidos em rodízio, começando
  pelos sincronizados há mais tempo. De cada par ele aprende o
  anúncio e o catálogo daquele par, **os catálogos de terceiros que
  aquele par conhece e os anúncios que ele conhece** — e re-serve
  tudo adiante.
- Assim, uma obra colocada por A chega a C passando por B, mesmo
  depois que A desliga. C baixa o áudio de quem estiver online
  segurando os blocos verificados (B, se B baixou/fixou a obra).
  **O catálogo pode convergir enquanto o áudio espera um detentor
  voltar**; o aplicativo diz isso em português simples em vez de
  falhar em silêncio.
- O áudio em si nunca baixa em massa: ele se move sob demanda (você
  aperta ouvir/baixar) ou automaticamente só de curadores que você
  segue, com teto de bytes por sessão. Todo download verifica cada
  bloco por hash, retoma de onde parou, tenta vários pares por
  bloco e cai para um retransmissor de ponto de encontro se preciso.
- Nenhuma rodada fica refém. Uma rodada de catálogos termina por um
  orçamento de parede de três minutos (a descoberta tem teto
  próprio primeiro, um par no máximo metade da rodada); um par que
  o relógio cortou gastou a vez dele, mas não ganha falha, e pares
  que a rodada não alcançou são os primeiros da próxima. O áudio
  de quem você segue viaja depois da rodada, fora da trava dela,
  então sincronizar responde enquanto ele baixa: uma sessão não
  começa obra nova depois da parede dela, uma obra sem progresso
  verificado por três minutos é adiada e o card diz isso (cada
  bloco verificado, e a pausa de uma fonte ocupada, renovam essa
  parede), e uma obra que falhou espera, dobrando, antes de o
  caminho automático pedir de novo. Um download que você pediu não
  tem nenhuma dessas paredes.
- Um relógio errado do aparelho é nomeado, nunca obedecido. A
  janela de uma hora dos anúncios não se move, mas um anúncio ao
  vivo válido em tudo, menos no tempo (assinatura e política de
  endereços incluídas, reconferido pelo validador real no momento
  dele), é evidência: pelo menos três identidades distintas, por
  pelo menos dois canais distintos de entrega, concordando em mais
  ou menos um momento só, e o card diz que o relógio parece
  atrasado ou adiantado. Um par inventando identidades nunca acusa
  sozinho, arquivo de diretório nunca é evidência, a evidência
  decai em meia hora num relógio monotônico e é rejulgada contra o
  relógio atual, e as conferências de assinatura das recusas têm
  orçamento. Limites: um canal só alcançável pode nunca merecer o
  aviso, canais combinados podem levantar um aviso falso (ele não
  aceita nada), e catálogos ainda não são evidência.

## Descoberta sem dono

Não existe servidor central nosso, e nenhum ponto é indispensável:

1. **Mesma rede de casa**: descoberta por broadcast UDP encontra
   prateleiras VOX no seu Wi-Fi sem infraestrutura nenhuma.
2. **Rede distribuída pública (tabela hash)**: vários endereços
   públicos de bootstrap substituíveis (na configuração) apresentam
   nós pela internet. Qualquer parte deles pode cair ou ser
   removida; a descoberta degrada, nada quebra.
3. **Pontos de encontro**: serviços HTTP pequenos que qualquer
   pessoa pode rodar (`python3 -m cypheraudio rendezvous`), que
   carregam anúncios assinados e retransmitem buscas para nós atrás
   de NAT de operadora. Nenhum vem configurado por padrão e nenhum
   é nosso; adicione vários, se pessoas em quem você confia os
   rodarem — cada um é substituível, e um ponto de encontro não
   consegue forjar anúncios nem trocar áudio (assinaturas e hashes
   são conferidos de ponta a ponta).
4. **Reserva manual**: digite o endereço de um par, ou importe/
   exporte um arquivo de diretório com anúncios e catálogos (pen
   drive, e-mail, conversa — o arquivo não carrega dado pessoal).

Alcance, com honestidade: atrás de um roteador doméstico, o
aplicativo pede ao roteador para encaminhar a porta dele (UPnP,
melhor esforço; o Windows pode pedir para você permitir a conexão
em redes privadas na primeira vez). Atrás de NAT de operadora,
nenhuma conexão de entrada é possível; aí o retransmissor de um
ponto de encontro é o caminho para ser alcançado, e sem ele o nó
continua sincronizando e baixando para fora — só não pode ser
discado diretamente. Não há uma rede viva de voluntários para
prometer hoje: a malha vive dos nós que as pessoas ligarem.

## Confiança e política anti-spam

- Catálogos e anúncios precisam ser assinados e recentes; um
  catálogo mais novo substitui o mais velho do mesmo curador, nunca
  o contrário (sem retrocesso). Contagens, itens e bytes têm tetos.
- **Curadores novos são diferidos**: as obras deles aparecem num
  grupo separado, "Novos na rede (aguardando sua confiança)", nada
  baixa deles automaticamente, e você escolhe seguir ou bloquear.
  Curador bloqueado é descartado e nunca re-servido adiante.
- Obras podem ser bloqueadas uma a uma. Uma obra que você baixa
  pelo nome, coloca ou importa fica fixada (guardada e servida)
  até você desfixar ou remover; uma obra que chega sozinha de um
  curador que você segue nasce não fixada, então as mais antigas
  assim abrem espaço primeiro, em vez de encher a prateleira de
  intocáveis que ninguém escolheu — fixe as que você quer guardar.
  O painel da rede diz quanto da prateleira você usa, contando os
  blocos e manifestos guardados mais as cópias que tocam (cerca do
  dobro do áudio de uma obra, que é tudo o que o selo do card
  mostra), com o espaço reservado pelo que está chegando nomeado à
  parte; catálogos, estado e provas ao lado dos capítulos são
  metadados com tetos próprios, fora desse teto e desses números.
  Com o programa aberto, a obra da qual o tocador pediu um capítulo
  por último nunca sai para abrir espaço, capítulo já carregado e
  pausa longa incluídos; esse abrigo vale só dentro do programa
  aberto (reiniciar, ou ouvir outra obra, passa o abrigo adiante) e
  não finge fixação no seu nome.
  Bloquear uma obra diretamente vence sempre: ela sai da sua
  lista, para de ser servida e anunciada adiante e não pode ser
  baixada, ofereça quem oferecer. Bloquear um curador é mais
  fraco de propósito: uma obra que outro curador, não bloqueado,
  também oferece continua disponível.
- Servir tem tetos: concorrência, taxa de pedidos por endereço e
  ritmo agregado de envio; a prateleira da rede tem teto de disco
  de 2 GB numa conta única compartilhada — quem escreve (blocos
  de áudio e de transcrição de um download, manifesto baixado,
  áudio que você coloca, prateleira inicial, a cópia que toca de
  um capítulo refeito e o temporário do envio enquanto ele
  existe) reserva o espaço antes de escrever, então escritas ao
  mesmo tempo que caberiam sozinhas nunca estouram o teto juntas,
  e um cancelamento ou uma falha devolve o espaço. Um download
  reserva os blocos que faltam e a cópia que toca juntos, antes
  do primeiro bloco: uma obra que não cabe inteira é recusada com
  zero bytes baixados, com os tamanhos nomeados, sem remover
  ninguém — nunca baixada inteira para falhar no fim — e um
  capítulo que você ouve no meio do download usa esse mesmo
  espaço reservado. Downloads não
  fixados são removidos antes de ele apertar; catálogos, estado e
  provas ao lado dos capítulos são metadados com tetos próprios,
  fora deste, e a conta vale dentro do programa aberto — um
  segundo processo na mesma pasta de dados fica fora dela. O teto
  de pedidos é um que obra longa sempre encontra (cerca de 60 MB
  de blocos por minuto de um aparelho só), então a recusa nomeia a
  própria pausa e quem baixa espera ela passar — podendo cancelar,
  dentro de tetos declarados por bloco, com o cartão dizendo que o
  outro aparelho pediu uma pausa curta — e continua sozinho pelo
  que ainda falta. Ocupado nunca é dito como ninguém ligado, e o
  teto em si nunca afrouxa.
  Pares não conseguem enviar nada para o seu nó — a prateleira é
  só leitura para eles. Todo servidor também derruba um pedido
  cujos cabeçalhos não chegam completos em 10 segundos, inclusive
  pingando byte a byte, então uma enxurrada de conexões
  incompletas ocupa o teto de conexões por no máximo esse tempo;
  o limite honesto é que uma enxurrada local contínua ainda pode
  atrasar a interface enquanto durar, mas não consegue travá-la
  — as vagas voltam sozinhas.
- As provas do retransmissor são de uso único. Uma prateleira que
  consulta um ponto de encontro assina um nonce aleatório novo em
  cada consulta, e o ponto gasta esse nonce no primeiro uso, então
  uma consulta capturada no caminho não pode ser repetida para
  drenar a fila da prateleira e deixar quem pediu esperando; o
  status da resposta também é assinado, e a primeira resposta a
  um pedido vence. Nós e pontos de encontro de antes dos nonces
  continuam funcionando com os atuais, honestamente mais fracos:
  num ponto legado (ou vinda de um nó legado), uma consulta
  capturada continua repetível durante a janela de cinco minutos
  de validade, e é por isso que atualizar os dois lados é a
  correção. Um ponto que já viu uma consulta com nonce de uma
  identidade recusa provas legadas dela por uma hora. O nome da
  execução do próprio ponto também é assinado, então uma consulta
  capturada não serve em nenhum outro ponto de encontro, e
  reiniciar o ponto aposenta essa consulta junto com as filas.
  HTTPS na frente de um ponto de encontro remove de vez a posição
  de quem observa o caminho.
- Anúncios vindos da rede aberta não podem apontar para endereços
  locais ou privados, para um anúncio hostil não transformar seu
  nó numa sonda da sua rede de casa. Endereços privados só são
  aceitos da descoberta na mesma rede ou do endereço exato que
  você digitou: o anúncio de um par digitado não redireciona seu
  nó para nenhum outro endereço privado ou local, e endereços
  extras que ele nomear só são aceitos se forem públicos. Um
  retransmissor só é discado se tiver endereço público ou for um
  ponto de encontro que você configurou.

- **Nome de prateleira é rótulo, nunca identidade.** Você pode dar
  um nome à sua prateleira (opcional, até 64 caracteres visíveis;
  vazio volta ao nome automático, com o código da chave). Ele vai
  só no seu catálogo assinado — anúncios não carregam nome —, então,
  com a rede ligada, os pares o veem ao sincronizar, e quem já
  tinha um catálogo antigo pode ver o nome velho até sincronizar de
  novo. Qualquer pessoa pode escolher as mesmas palavras, sem conta
  e sem registro, e os formatos automáticos não podem ser digitados
  à mão para vestir o código de outra chave. Quem identifica a
  prateleira é a chave: seguir e bloquear funcionam por ela, a
  lista de curadores sempre mostra o código dela, e um card cujo
  nome outra chave também usa diz de qual chave é. Letras parecidas
  de outros alfabetos ainda podem imitar um nome; a conferência é o
  código, não as palavras.

## Testar com outra pessoa

1. Os dois instalam o VOX e abrem o aplicativo.
2. Os dois apertam **"Conectar à rede"** e leem a explicação.
3. No mesmo Wi-Fi, cada um deve ver a prateleira do outro dentro de
   uma rodada de sincronização (ou aperte "Sincronizar agora").
   Pela internet, a descoberta usa a rede distribuída pública; se
   um roteador ou operadora bloquear conexões de entrada, troquem
   um endereço de par manualmente (ele aparece na seção da rede) ou
   adicionem o mesmo ponto de encontro dos dois lados.
4. Uma pessoa coloca um áudio na prateleira dela ("Colocar um
   áudio na minha prateleira": arquivo, título, autor, licença).
   Na sincronização seguinte ele aparece do outro lado em "Novos
   na rede"; aperte **Ouvir** ou **Baixar** — os blocos são
   verificados por hash ao chegar, e a reprodução começa do
   arquivo baixado, com busca na faixa.
5. Siga o curador se quiser que as próximas obras dele cheguem (e
   baixem) sozinhas.
