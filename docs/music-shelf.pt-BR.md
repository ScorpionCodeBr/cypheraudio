# A prateleira de música do VOX

*Conhecimento que ninguém pode calar — e música que qualquer pessoa pode compartilhar.*

A prateleira de música é uma pequena coleção inicial de gravações que
qualquer pessoa pode copiar, compartilhar e espelhar sem pedir
permissão: pelo menos oito faixas, cada uma pequena o bastante para
um celular barato (nenhum arquivo passa de 10 MiB), cada uma
identificada pelo seu hash SHA-256, para que qualquer cópia possa ser
conferida com o catálogo.

A prateleira existe para o VOX ser útil desde o primeiro minuto. Você
não precisa de conta, não precisa encontrar seu próprio áudio antes, e
não precisa se perguntar se compartilhar uma faixa é permitido: toda
faixa da prateleira é livre para compartilhar, com a proveniência e a
licença escritas ao lado dela.

O catálogo fica em `data/music_shelf.json`. A página lê o espelho
dele, `site/shelf.json`, e os arquivos de áudio ficam em
`site/audio/`. Para cada faixa, o catálogo registra, entre outros
campos: um `id`, os títulos em português e em inglês (`title_pt`,
`title_en`), o `composer` (compositor) e o `composer_death_year`
(ano da morte do compositor), o `performer` (intérprete), de onde a
gravação veio (`source_page` e `source_file_url`), a `license`
(licença) e a `license_url`, o texto de atribuição nos dois idiomas
(`attribution_pt`, `attribution_en`), o caminho do arquivo (`file`),
o tamanho em `bytes`, o `sha256`, a duração (`duration_seconds`), o
`format` (formato) e os `chapters` (capítulos), se houver.

## A regra de licença: composição antiga não basta

Só duas licenças podem entrar na prateleira:

- **CC0** (por exemplo, "CC0 1.0"), e
- **Domínio público pleno** — com os direitos de intérprete,
  orquestra e gravação extintos ou expressamente renunciados.

Qualquer outra coisa fica de fora — inclusive CC BY, mesmo com
atribuição, licenças com condições de uso não comercial, sem obras
derivadas ou de compartilhamento pela mesma licença, e qualquer
gravação cuja licença não esteja clara. A prateleira não carrega
direito nenhum de intérprete ou orquestra: ninguém precisa pagar
ninguém.

O ponto importante: **uma composição antiga não torna a gravação
livre.** Uma peça escrita há séculos pode estar em domínio público
como composição, enquanto uma gravação moderna dela ainda pertence ao
intérprete ou a quem produziu a gravação. O mesmo vale para um arranjo
ou uma edição moderna de uma peça antiga. Então a pergunta nunca é só
"quando o compositor morreu?" — é "sob qual licença *esta gravação*
foi liberada?". Uma faixa só entra na prateleira quando a gravação em
si é CC0 ou domínio público pleno, e o catálogo aponta para a página
de origem que diz isso.

## Como ouvir no site e baixar

Abra a página da prateleira, `site/index.html`, em um navegador. Cada
faixa pode ser tocada ali mesmo e baixada como arquivo para ouvir sem
internet. A página não carrega nada de fora: nenhum script, estilo,
fonte ou imagem externa, então ela funciona em conexão lenta, em
celular barato, e a partir de uma cópia local da pasta, sem conexão
nenhuma. Os únicos links para fora são links de texto simples para as
páginas de origem e de licença de cada faixa, e eles só são acessados
se você escolher clicar.

No site público, depois de uma visita com internet a página da
prateleira abre sem conexão (a música não vem junto). A rede
continua sendo perguntada primeiro: com uma cópia guardada, ela tem
três segundos para começar a responder; se nada começa nesse prazo,
a cópia da sua última visita abre em vez de uma página em branco —
mas se a resposta começa e depois vem devagar, a página espera a
rede, não a cópia — e a cópia se atualiza sozinha quando a rede
responde. A primeira visita
espera a rede, por lenta que seja, e um arquivo que o site tirou
continua tirado.

Depois de baixar, a faixa é sua para guardar, copiar para outro
aparelho e passar adiante — esse é o sentido da prateleira. O texto de
atribuição fica como proveniência e gentileza, nunca como condição de
licença.

As gravações foram feitas a décadas e continentes de distância, e os
volumes delas diferem em quase 20 dB: o tocador nivela entre as
faixas só atenuando, com uma medição de volume de cada arquivo exato
guardada no registro da prateleira (`gain_db`, gerada por
`tools/build_shelf_gains.py`), para a próxima faixa não começar com
um salto que assusta. Nada é amplificado, e os arquivos nunca são
alterados — a faixa baixada soa exatamente como foi gravada.

## Como verificar o hash de um arquivo

Cada faixa do catálogo traz o hash SHA-256 e o tamanho exato do seu
arquivo. Para conferir se uma cópia está íntegra e é mesmo a gravação
catalogada, compare os dois.

No Linux:

```sh
sha256sum site/audio/<arquivo>
ls -l site/audio/<arquivo>
```

No macOS:

```sh
shasum -a 256 site/audio/<arquivo>
```

No Windows:

```bat
certutil -hashfile site\audio\<arquivo> SHA256
```

O hash exibido precisa ser exatamente igual ao campo `sha256` da
faixa em `data/music_shelf.json`, e o tamanho precisa ser igual ao
campo `bytes`. Se qualquer um dos dois for diferente, a cópia está
danificada ou não é a gravação catalogada — baixe de novo de uma cópia
em que você confie. Os testes automáticos da prateleira
(`tests/test_music_shelf.py`) conferem as mesmas coisas para todas as
faixas: licença, tamanho, hash, duração, títulos e atribuição.

## Como propor uma nova faixa

Faixas novas são bem-vindas, mas a proveniência não é opcional. Uma
proposta precisa trazer tudo o que o catálogo exige, para que qualquer
pessoa possa refazer o caminho de onde a gravação veio e por que ela
pode ser compartilhada:

1. **A licença da gravação, com prova.** Um link para a página de
   origem (`source_page`) que declare a licença da gravação em si, o
   link direto do arquivo de onde ela veio (`source_file_url`), o nome
   da licença (`license`) e o texto dela (`license_url`). Só CC0,
   domínio público pleno ou CC0. Se a página de origem não libera a
   gravação com clareza, a faixa não entra — sem exceção para peça
   famosa ou compositor antigo.
2. **Quem fez.** O `composer`, o `composer_death_year` e o
   `performer` desta gravação. Se houver um arranjo ou uma edição
   moderna envolvida, diga isso e mostre que essa camada também é
   livre.
3. **A atribuição, como proveniência.** `attribution_pt` e
   `attribution_en`, prontos para exibir ao lado da faixa como
   proveniência e gentileza.
4. **Os títulos nos dois idiomas.** `title_pt` e `title_en`.
5. **O arquivo em si.** Um arquivo de áudio de no máximo 10 MiB, com
   o `format`, a `duration_seconds`, o tamanho em `bytes`, o hash
   `sha256` e os `chapters`, se a gravação tiver partes naturais.
   Prefira um formato que toque em qualquer aparelho e continue
   pequeno; se o arquivo de origem passar do limite, diga o que foi
   convertido e como, e mantenha o link de origem para o original
   continuar acessível.

Se qualquer um desses itens não puder ser mostrado, a resposta honesta
é deixar a faixa de fora até que possa. Uma prateleira curta e
certamente livre vale mais do que uma longa e provavelmente certa.
